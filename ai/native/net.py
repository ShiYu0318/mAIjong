"""Policy and critic for the native engine: a small transformer with one token per tile kind.

The policy sees only public information. The critic is used in training only and also sees
the other hands and the order of the wall, which removes most of the luck from its estimate.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch
from torch import nn
from torch.nn import functional as F

N_TILES = 34


class Block(nn.Module):
    def __init__(self, d: int, heads: int) -> None:
        super().__init__()
        self.heads = heads
        self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.qkv, self.out = nn.Linear(d, 3 * d), nn.Linear(d, d)
        self.up, self.down = nn.Linear(d, 4 * d), nn.Linear(4 * d, d)
        # which tiles look at which: learned per pair, so runs and suits need not be inferred
        self.bias = nn.Parameter(torch.zeros(1, heads, N_TILES + 1, N_TILES + 1))
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.down.weight)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, n, d = x.shape
        q, k, v = self.qkv(self.n1(x)).view(b, n, 3, self.heads, -1).permute(2, 0, 3, 1, 4)
        a = F.scaled_dot_product_attention(q, k, v, attn_mask=self.bias.to(q.dtype))
        x = x + self.out(a.transpose(1, 2).reshape(b, n, d))
        return x + self.down(F.gelu(self.up(self.n2(x))))


class Trunk(nn.Module):
    def __init__(self, planes: int, scalars: int, d: int, layers: int, heads: int) -> None:
        super().__init__()
        self.tile, self.glob = nn.Linear(planes, d), nn.Linear(scalars, d)
        self.pos = nn.Parameter(torch.randn(1, N_TILES + 1, d) * 0.02)
        self.ctx = nn.Linear(scalars, d)
        self.blocks = nn.ModuleList(Block(d, heads) for _ in range(layers))
        self.norm = nn.LayerNorm(d)

    def forward(self, x: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
        t = self.tile(x.transpose(1, 2)) + self.ctx(v)[:, None]
        h = torch.cat([t, self.glob(v)[:, None]], 1) + self.pos
        for blk in self.blocks:
            h = blk(h)
        return self.norm(h)


def _scale(x: torch.Tensor) -> torch.Tensor:
    return x.float().div_(255.0)


class Policy(nn.Module):
    def __init__(self, planes: int, scalars: int, d: int = 256, layers: int = 6,
                 heads: int = 8, aux: bool = False) -> None:
        super().__init__()
        self.config = {"planes": planes, "scalars": scalars, "d": d, "layers": layers,
                       "heads": heads, "aux": aux}
        self.trunk = Trunk(planes, scalars, d, layers, heads)
        if aux:  # training-only predictions about hidden tiles, made from public information
            self.aux_tile, self.aux_glob = nn.Linear(d, 6), nn.Linear(d, 4)
        self.per_tile, self.other = nn.Linear(d, 3), nn.Linear(d, 6)
        nn.init.normal_(self.per_tile.weight, std=0.01)
        nn.init.normal_(self.other.weight, std=0.01)

    def forward(self, x: torch.Tensor, v: torch.Tensor, mask: torch.Tensor,
                with_aux: bool = False) -> Any:
        """uint8 features -> masked logits in the engine's action order. With `with_aux`, also
        per tile (B, 34, 6): each opponent's wait logits and held copies / 4; and (B, 4): each
        opponent's ready logit and the expected result of the hand."""
        h = self.trunk(_scale(x), _scale(v))
        t, o = self.per_tile(h[:, :-1]), self.other(h[:, -1])
        out = torch.cat([t[..., 0], t[..., 1], o, t[..., 2]], 1).float()
        out = out.masked_fill(mask == 0, -1e9)
        if with_aux:
            return out, self.aux_tile(h[:, :-1]).float(), self.aux_glob(h[:, -1]).float()
        return out


class Critic(nn.Module):
    def __init__(self, planes: int, scalars: int, d: int = 256, layers: int = 4,
                 heads: int = 8) -> None:
        super().__init__()
        self.config = {"planes": planes, "scalars": scalars, "d": d, "layers": layers,
                       "heads": heads}
        self.trunk = Trunk(planes, scalars, d, layers, heads)
        self.head = nn.Sequential(nn.Linear(2 * d, d), nn.GELU(), nn.Linear(d, 1))

    def forward(self, x: torch.Tensor, v: torch.Tensor, ox: torch.Tensor,
                ov: torch.Tensor) -> torch.Tensor:
        h = self.trunk(_scale(torch.cat([x, ox], 1)), _scale(torch.cat([v, ov], 1)))
        out: torch.Tensor = self.head(torch.cat([h[:, -1], h[:, :-1].mean(1)], -1))
        return out.float().squeeze(-1)


def load_policy(path: str | Path, device: str = "cpu") -> Policy:
    ck: dict[str, Any] = torch.load(path, map_location="cpu", weights_only=True)
    net = Policy(**ck["policy_config"])
    net.load_state_dict(ck["policy"])
    return net.to(device).eval()
