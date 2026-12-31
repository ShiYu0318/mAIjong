"""Large-scale PPO self-play on the native engine, one process per GPU.

    uv run torchrun --nproc-per-node 4 -m ai.native.train --run sp1 --hours 6

All four seats learn. The first `--bc` iterations imitate the Lv5 rule agent (and train the
critic on its games); then PPO maximises the points won per hand. A share of the tables seats
rule agents or earlier versions of the policy, so it also meets styles it does not play itself.

`--init run/last.pt` continues from another run with auxiliary targets added: from public
information the policy also predicts every opponent's waits and tiles and the final result.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.distributed as dist
from torch import nn
from torch.nn import functional as F

from ai.native import Pool, dims, gae
from ai.native.evaluate import CEM, NEAR, NEVER, OPPONENTS, RULE, duplicate, summarise
from ai.native.net import Critic, Policy

SCALE = 400.0  # points per unit of value
# who sits where in training; 0 is the learner
TABLE = [[0, 0, 0, 0]] * 6 + [[0, CEM, 0, CEM], [CEM, 0, RULE, 0], [0, CEM, NEAR, NEVER],
                             [CEM, RULE, CEM, 0]]
# with a league, controller 1 is an earlier version of the learner, redrawn every iteration
LEAGUE = [[0, 0, 0, 0]] * 6 + [[0, 1, 0, 1], [1, 0, 1, 0], [0, CEM, 1, 0], [1, CEM, 0, CEM],
                              [0, CEM, NEAR, NEVER], [CEM, 0, RULE, 0]]


def sync_grads(params: list[nn.Parameter], world: int) -> None:
    if world == 1:
        return
    flat = torch.cat([p.grad.flatten() for p in params if p.grad is not None])
    dist.all_reduce(flat)
    flat /= world
    i = 0
    for p in params:
        if p.grad is not None:
            p.grad.copy_(flat[i:i + p.numel()].view_as(p))
            i += p.numel()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--hours", type=float, default=1.0)
    ap.add_argument("--bc", type=int, default=60, help="imitation iterations first")
    ap.add_argument("--warm", type=int, default=5, help="critic-only iterations after them")
    ap.add_argument("--envs", type=int, default=8192)
    ap.add_argument("--steps", type=int, default=64)
    ap.add_argument("--batch", type=int, default=16384, help="per GPU")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--clip", type=float, default=0.15)
    ap.add_argument("--ent", type=float, default=0.01)
    ap.add_argument("--ent-end", type=float, default=0.001)
    ap.add_argument("--lam", type=float, default=0.95)
    ap.add_argument("--width", type=int, default=256)
    ap.add_argument("--layers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=36, help="engine threads per GPU")
    ap.add_argument("--eval-every", type=int, default=40)
    ap.add_argument("--eval-walls", type=int, default=12_000, help="per GPU")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max-kl", type=float, default=0.02,
                    help="stop the policy epoch above this step KL; undo the iteration above 2x")
    ap.add_argument("--max-drop", type=float, default=6.0,
                    help="return to the best checkpoint when it leads by this many points")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--init", type=Path, help="start from another run's last.pt")
    ap.add_argument("--aux", type=float, default=0.0, help="weight of the auxiliary targets")
    ap.add_argument("--no-oracle", action="store_true", help="hide the oracle input (ablation)")
    a = ap.parse_args()

    rank, world = int(os.environ.get("RANK", 0)), int(os.environ.get("WORLD_SIZE", 1))
    dev = f"cuda:{os.environ.get('LOCAL_RANK', 0)}"
    torch.cuda.set_device(dev)
    if world > 1:
        dist.init_process_group("nccl")
    torch.manual_seed(a.seed)
    torch.set_float32_matmul_precision("high")
    out = Path("runs/native") / a.run
    out.mkdir(parents=True, exist_ok=True)

    planes, scalars, oplanes, oscalars = dims()
    pi = Policy(planes, scalars, a.width, a.layers, aux=a.aux > 0).to(dev)
    vf = Critic(planes + oplanes, scalars + oscalars, a.width, max(2, a.layers - 2)).to(dev)
    ppi, pvf = list(pi.parameters()), list(vf.parameters())
    opt = torch.optim.AdamW([{"params": ppi}, {"params": pvf}], lr=a.lr, betas=(0.9, 0.999),
                            weight_decay=1e-4, fused=True)
    start, spent = 0, 0.0
    if a.resume:
        ck = torch.load(out / "last.pt", map_location="cpu", weights_only=True)
        pi.load_state_dict(ck["policy"])
        vf.load_state_dict(ck["critic"])
        opt.load_state_dict(ck["opt"])
        start, spent = ck["iter"], ck["spent"]
    league: list[dict[str, torch.Tensor]] = []
    past = init_net = None
    if a.init:
        ck = torch.load(a.init, map_location="cpu", weights_only=True)
        if not a.resume:
            missing, extra = pi.load_state_dict(ck["policy"], strict=False)
            assert not extra and all(k.startswith("aux_") for k in missing), (missing, extra)
            vf.load_state_dict(ck["critic"])
        plain = {**ck["policy_config"], "aux": False}
        past = Policy(**plain).to(dev).eval()
        init_net = Policy(**plain).to(dev).eval()
        init_net.load_state_dict({k: w for k, w in ck["policy"].items()
                                  if not k.startswith("aux_")})
        files = sorted(a.init.parent.glob("it*.pt"))[1:]
        files += sorted(out.glob("it*.pt")) if a.resume else []
        league = [torch.load(f, map_location="cpu", weights_only=True)["policy"] for f in files]
        league.append(ck["policy"])
    # one bad update can wreck the policy, and self-play then feeds it its own bad games
    def snapshot() -> dict[str, Any]:
        return copy.deepcopy({"pi": pi.state_dict(), "vf": vf.state_dict(),
                              "opt": opt.state_dict()})

    def restore(state: dict[str, Any]) -> None:
        pi.load_state_dict(state["pi"])
        vf.load_state_dict(state["vf"])
        opt.load_state_dict(copy.deepcopy(state["opt"]))

    best, best_score, undone, reverted = snapshot(), -math.inf, 0, 0
    if a.resume and (out / "best.pt").exists():
        ck = torch.load(out / "best.pt", map_location=dev, weights_only=True)
        best, best_score = {"pi": ck["policy"], "vf": ck["critic"], "opt": ck["opt"]}, ck["score"]
    pick = np.random.default_rng(a.seed * 1000 + rank + start)
    torch.manual_seed(a.seed * 1000 + rank + start * 7919)
    fpi, fvf = torch.compile(pi), torch.compile(vf)

    T, N = a.steps, a.envs
    pool = Pool(N, (a.seed * 1000 + rank) * 10**10 + start * 10**7, a.threads,
                LEAGUE if league else TABLE, vary=True)
    pool.step()

    def buf(shape: tuple[int, ...], dt: torch.dtype) -> torch.Tensor:
        return torch.zeros((T, N, *shape), dtype=dt, device=dev)

    u8 = torch.uint8
    B = {"x": buf((planes, 34), u8), "v": buf((scalars,), u8), "ox": buf((oplanes, 34), u8),
         "ov": buf((oscalars,), u8), "m": buf((108,), u8), "a": buf((), torch.long),
         "lp": buf((), torch.float), "val": buf((), torch.float)}
    # the engine writes into its own arrays; page-locking them makes the copies fast
    src = {"x": pool.x, "v": pool.v, "ox": pool.ox, "ov": pool.ov, "m": pool.mask}
    pins = {k: torch.from_numpy(arr) for k, arr in src.items()}
    for t in pins.values():
        torch.cuda.cudart().cudaHostRegister(t.data_ptr(), t.numel(), 0)  # type: ignore[attr-defined]
    seat, who = np.zeros((T, N), np.int32), np.zeros((T, N), np.int32)
    done, pay = np.zeros((T, N), np.uint8), np.zeros((T, N, 4), np.float32)
    t0, it = time.time() - spent, start
    log = (out / "log.jsonl").open("a") if rank == 0 else None
    if rank == 0 and not a.resume:
        (out / "config.json").write_text(json.dumps(vars(a), indent=1, default=str))

    def amp() -> Any:
        return torch.autocast("cuda", torch.bfloat16)

    def save(name: str, **kw: Any) -> None:
        tmp = out / f"{name}.tmp"
        torch.save({"policy_config": pi.config, "policy": pi.state_dict(), "iter": it,
                    "spent": time.time() - t0, **kw}, tmp)
        tmp.replace(out / f"{name}.pt")

    while True:
        clock = torch.tensor([(time.time() - t0) / 3600 / a.hours], device=dev)
        if world > 1:
            dist.broadcast(clock, 0)
        frac = float(clock)
        if frac >= 1:
            break
        it += 1
        bc, warm = it <= a.bc, it <= a.bc + a.warm
        lr = a.lr * min(1, it / 10) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(1, frac))))
        ent_c = a.ent * (a.ent_end / a.ent) ** frac
        for g in opt.param_groups:
            g["lr"] = lr
        tick = time.time()
        if past is not None:  # half recent, half any earlier version
            lo = max(0, len(league) - 5) if pick.random() < 0.5 else 0
            chosen = league[int(pick.integers(lo, len(league)))]
            past.load_state_dict({k: w for k, w in chosen.items() if not k.startswith("aux_")})
        # ---- rollout
        with torch.no_grad(), amp():
            for t in range(T):
                for k, p in pins.items():
                    B[k][t].copy_(p, non_blocking=True)
                if a.no_oracle:
                    B["ox"][t].zero_()
                    B["ov"][t].zero_()
                seat[t], who[t] = pool.seat, pool.who
                if bc:
                    act_np = pool.rule_actions(0)
                    act = torch.from_numpy(act_np).to(dev).long()
                else:
                    logp = F.log_softmax(fpi(B["x"][t], B["v"][t], B["m"][t]), -1)
                    gumbel = -torch.empty_like(logp).exponential_().log()
                    act = (logp + gumbel).argmax(-1)
                    B["lp"][t] = logp.gather(1, act[:, None])[:, 0]
                    theirs = np.flatnonzero(pool.who == 1)
                    if past is not None and len(theirs):
                        j = torch.from_numpy(theirs).to(dev)
                        lg = past(B["x"][t][j], B["v"][t][j], B["m"][t][j])
                        act[j] = (lg - torch.empty_like(lg).exponential_().log()).argmax(-1)
                    act_np = act.cpu().numpy()
                B["a"][t] = act
                torch.cuda.current_stream().synchronize()
                # queued now, so the GPU works while the engine plays the actions
                B["val"][t] = fvf(B["x"][t], B["v"][t], B["ox"][t], B["ov"][t])
                pool.step(act_np)
                done[t], pay[t] = pool.done, pool.pay / SCALE
        val = B["val"].cpu().numpy()
        adv_np, ret_np, ok = gae(seat, who, done, pay, val, a.lam, a.threads)
        t_roll = time.time() - tick
        idx = torch.from_numpy(np.flatnonzero(ok)).to(dev)
        adv = torch.from_numpy(adv_np).to(dev).flatten()
        ret = torch.from_numpy(ret_np).to(dev).flatten()
        # how much of the outcome the critic explains: against real results, not bootstraps
        mc, _, mok = gae(seat, who, done, pay, val * 0, 1.0, a.threads)
        keep = mok & (np.flip(np.cumsum(np.flip(done, 0), 0), 0) > 0)
        ev = 1 - (mc[keep] - val[keep]).var() / mc[keep].var()
        stat = torch.tensor([adv[idx].mean(), (adv[idx] ** 2).mean(), float(len(idx))], device=dev)
        if world > 1:
            dist.all_reduce(stat[:2])
            stat[:2] /= world
            n_ = stat[2:].clone()
            dist.all_reduce(n_, dist.ReduceOp.MIN)
            stat[2] = n_[0]
        mean, std = stat[0], (stat[1] - stat[0] ** 2).clamp_min(1e-8).sqrt()
        flat = {k: v.flatten(0, 1) for k, v in B.items()}
        n_batch = int(stat[2]) // a.batch
        sums = torch.zeros(9, device=dev)
        count = 0
        before, halted, worst = snapshot(), False, 0.0
        # ---- learn
        for _ in range(1 if bc else a.epochs):
            perm = idx[torch.randperm(len(idx), device=dev)]
            if halted:
                break
            for i in range(n_batch):
                j = perm[i * a.batch:(i + 1) * a.batch]
                x, v = flat["x"][j], flat["v"][j]
                with amp():
                    value = fvf(x, v, flat["ox"][j], flat["ov"][j])
                    lg = at = ag = None
                    if a.aux > 0 and (bc or not warm):
                        lg, at, ag = fpi(x, v, flat["m"][j], True)
                    elif bc or not warm:
                        lg = fpi(x, v, flat["m"][j])
                v_loss = F.mse_loss(value, ret[j])
                loss, kl, ent, clipped = v_loss, v_loss * 0, v_loss * 0, v_loss * 0
                if lg is not None:
                    logp = F.log_softmax(lg, -1)
                    lp = logp.gather(1, flat["a"][j][:, None])[:, 0]
                    ent = -(logp.exp() * logp.clamp_min(-50)).sum(-1).mean()
                    if bc:
                        loss = loss - lp.mean()
                    else:
                        diff = lp - flat["lp"][j]
                        r, g = diff.exp(), (adv[j] - mean) / std
                        pg = -torch.min(r * g, r.clamp(1 - a.clip, 1 + a.clip) * g).mean()
                        loss = loss + pg - ent_c * ent
                        kl = (r - 1 - diff).mean()
                        clipped = ((r - 1).abs() > a.clip).float().mean()
                aux = torch.zeros(3, device=dev)
                if at is not None and ag is not None:
                    hid = flat["ox"][j][:, :6].transpose(1, 2).float()
                    is_wait = (hid[..., 3:] > 0).float()
                    wait = F.binary_cross_entropy_with_logits(at[..., :3], is_wait)
                    held = F.mse_loss(at[..., 3:], hid[..., :3] / 252)
                    ready = F.binary_cross_entropy_with_logits(
                        ag[:, :3], (flat["ov"][j][:, 3:6] > 0).float())
                    result = F.mse_loss(ag[:, 3], ret[j])
                    loss = loss + a.aux * (5 * wait + 5 * held + ready + result)
                    p = is_wait.mean().clamp(1e-6, 1 - 1e-6)
                    base = -(p * p.log() + (1 - p) * (1 - p).log())
                    aux = torch.stack([1 - wait / base, ready, 1 - result / ret[j].var()])
                opt.zero_grad(set_to_none=True)
                loss.backward()  # before the check: this also frees the graph
                if lg is not None and not bc:
                    step_kl = kl.detach().clone()
                    if world > 1:
                        dist.all_reduce(step_kl)
                        step_kl /= world
                    if not float(step_kl) < a.max_kl:  # also catches NaN
                        halted = True
                        worst = float(step_kl)
                        break
                sync_grads(ppi + pvf, world)
                if lg is not None:
                    nn.utils.clip_grad_norm_(ppi, 1.0)
                nn.utils.clip_grad_norm_(pvf, 1.0)
                opt.step()
                acc = (lg.argmax(-1) == flat["a"][j]).float().mean() if lg is not None else kl * 0
                main_stats = torch.stack([v_loss, kl, ent, clipped, acc, loss])
                sums += torch.cat([main_stats, aux]).detach()
                count += 1
        if halted and not worst < 2 * a.max_kl:
            restore(before)
            undone += 1
        s = (sums / max(1, count)).tolist()
        rec: dict[str, Any] = {
            "iter": it, "hours": round((time.time() - t0) / 3600, 3), "phase":
            "bc" if bc else "warm" if warm else "ppo", "v_loss": s[0], "kl": s[1], "ent": s[2],
            "clip": s[3], "acc": s[4], "critic_ev": float(ev), "lr": lr,
            "read_waits": s[6], "ready_loss": s[7], "public_ev": s[8],
            "halted": halted, "undone": undone, "reverted": reverted,
            "draws": float((pool.info[:, 1] < 0).mean()), "t_roll": t_roll,
            "sps": T * N * world / (time.time() - tick)}
        if not math.isfinite(s[5]):
            raise SystemExit(f"loss is not finite at iteration {it}")
        # ---- measure (fixed validation walls, never used in training or for final claims)
        if it % a.eval_every == 0 or it == a.bc:
            for name in ("cem", "mixed") + (("init",) if init_net is not None else ()):
                vs = name == "init"  # against the policy this run started from
                d = duplicate(fpi, (1, 1, 1) if vs else OPPONENTS[name],
                              a.eval_walls // 3 if vs else a.eval_walls,
                              500_000_000 + rank * 10**6, dev, a.threads, 1 if vs else CEM,
                              init_net if vs else None)
                all_d = [np.zeros(0)] * world
                if world > 1:
                    dist.all_gather_object(all_d, d)
                else:
                    all_d = [d]
                r_ = summarise(np.concatenate(all_d))
                rec[name] = {k: round(float(z), 4) for k, z in r_.items()}
            score = min(rec["cem"]["diff"], rec["mixed"]["diff"])  # identical on every rank
            good = score > best_score - a.max_drop
            if score > best_score:
                best, best_score = snapshot(), score
                if rank == 0:
                    save("best", critic=vf.state_dict(), critic_config=vf.config,
                         opt=opt.state_dict(), score=score)
            elif not good:
                restore(best)
                reverted += 1
            if past is not None and good:
                league.append({k: w.detach().cpu().clone() for k, w in pi.state_dict().items()})
            if rank == 0:
                save(f"it{it:06d}")
                save("last", critic=vf.state_dict(), critic_config=vf.config,
                     opt=opt.state_dict())
        if log:
            log.write(json.dumps(rec) + "\n")
            log.flush()
            if it % 10 == 0 or it < 4 or "cem" in rec:
                print(json.dumps({k: round(z, 4) if isinstance(z, float) else z
                                  for k, z in rec.items()}), flush=True)
    if rank == 0:
        save("last", critic=vf.state_dict(), critic_config=vf.config, opt=opt.state_dict())
        print("finished", it, flush=True)
    if world > 1:
        dist.destroy_process_group()


if __name__ == "__main__":
    main()
