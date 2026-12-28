// Native port of engine/ (ruleset 2, default scoring) for large-scale self-play.
// The Python engine stays the reference: tests/ai/test_native.py replays hands on both.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <omp.h>
#include <vector>

typedef uint8_t u8;
typedef uint64_t u64;
enum { A_KONG = 34, A_PON = 68, A_CHI = 69, A_HU = 72, A_PASS = 73, A_TING = 74, NA = 108 };
enum { PH_DISCARD, PH_RESPONSE, PH_ROB, PH_ENDED };
enum { SRC_DEAL, SRC_WALL, SRC_FLOWER, SRC_KONG, SRC_MING };
enum { M_CHI, M_PON, M_MING, M_ADD, M_AN };
enum { FW_NONE, FW_EIGHT, FW_HELD, FW_DREW };
static const int CHI_OFF[3][2] = {{-2, -1}, {-1, 1}, {1, 2}};

struct Rng {  // splitmix64
    u64 s;
    u64 next() { u64 z = (s += 0x9E3779B97F4A7C15ull);
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull; z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return z ^ (z >> 31); }
    int below(int n) { return (int)(((__uint128_t)next() * n) >> 64); }
};

// ---------------------------------------------------------------- shanten tables
static std::vector<u8> T_SUIT, T_HONOR;
static const int POW5[9] = {1, 5, 25, 125, 625, 3125, 15625, 78125, 390625};
struct Vec { u8 a[6], b[6]; };  // cost without / with the pair for m = 0..need

static inline Vec part(int k, int idx) {
    const u8* p = (k == 3 ? T_HONOR.data() : T_SUIT.data()) + (size_t)idx * 12;
    Vec v; for (int i = 0; i < 6; i++) { v.a[i] = p[2 * i]; v.b[i] = p[2 * i + 1]; } return v;
}
static inline Vec combine(const Vec& x, const Vec& y, int need) {
    Vec c; memset(&c, 99, sizeof c);
    for (int i = 0; i <= need; i++) for (int j = 0; j + i <= need; j++) {
        u8 v = x.a[i] + y.a[j]; if (v < c.a[i + j]) c.a[i + j] = v;
        v = std::min<u8>(x.a[i] + y.b[j], x.b[i] + y.a[j]); if (v < c.b[i + j]) c.b[i + j] = v;
    }
    return c;
}
static inline int finish(const Vec& x, const Vec& y, int need) {
    int best = 99;
    for (int i = 0; i <= need; i++)
        best = std::min(best, std::min(x.a[i] + y.b[need - i], x.b[i] + y.a[need - i]));
    return best;
}
static inline int partof(int t) { return t < 27 ? t / 9 : 3; }
static inline int posof(int t) { return t < 27 ? t % 9 : t - 27; }

struct Hand {
    const u8* c; int need, idx[4]; Vec p[4], r1[4], r2[4][4];
    Hand(const u8* counts, int nm, bool pairs = false) : c(counts), need(5 - nm) {
        for (int k = 0; k < 4; k++) {
            idx[k] = 0; int s = k * 9, n = k == 3 ? 7 : 9;
            for (int i = 0; i < n; i++) idx[k] += c[s + i] * POW5[i];
            p[k] = part(k, idx[k]);
        }
        Vec a = combine(p[0], p[1], need), b = combine(p[2], p[3], need);
        r1[3] = combine(a, p[2], need); r1[2] = combine(a, p[3], need);
        r1[1] = combine(b, p[0], need); r1[0] = combine(b, p[1], need);
        if (pairs) {
            r2[2][3] = r2[3][2] = a; r2[0][1] = r2[1][0] = b;
            r2[0][2] = r2[2][0] = combine(p[1], p[3], need);
            r2[0][3] = r2[3][0] = combine(p[1], p[2], need);
            r2[1][2] = r2[2][1] = combine(p[0], p[3], need);
            r2[1][3] = r2[3][1] = combine(p[0], p[2], need);
        }
    }
    int cost() const { return finish(r1[3], p[3], need); }
    int with(int t, int d) const {
        int k = partof(t); return finish(r1[k], part(k, idx[k] + d * POW5[posof(t)]), need);
    }
};
static int shanten(const u8* c, int nm) { return Hand(c, nm).cost() - 1; }
static bool complete(const u8* c, int nm) { return shanten(c, nm) == -1; }
static u64 uke(const u8* c, int nm) {
    Hand h(c, nm); int b = h.cost(); u64 m = 0;
    for (int t = 0; t < 34; t++) if (c[t] < 4 && h.with(t, 1) < b) m |= 1ull << t;
    return m;
}
static u64 waits(const u8* c, int nm) { return shanten(c, nm) != 0 ? 0 : uke(c, nm); }

struct Table { int8_t sh[34]; u64 uke[34]; };
static void discard_table(const u8* c, int nm, Table& T, bool want_uke = true) {
    Hand h(c, nm, want_uke);
    for (int d = 0; d < 34; d++) {
        T.sh[d] = 99; T.uke[d] = 0;
        if (!c[d]) continue;
        int j = partof(d), di = h.idx[j] - POW5[posof(d)];
        Vec pd = part(j, di);
        int after = finish(h.r1[j], pd, h.need);
        T.sh[d] = after - 1;
        if (!want_uke) continue;
        for (int k = 0; k < 4; k++) {
            Vec rest = k == j ? h.r1[j] : combine(h.r2[j][k], pd, h.need);
            int base = k == j ? di : h.idx[k], s = k * 9, n = k == 3 ? 7 : 9;
            for (int i = 0; i < n; i++) {
                int t = s + i; if (c[t] - (t == d) >= 4) continue;
                if (finish(rest, part(k, base + POW5[i]), h.need) < after) T.uke[d] |= 1ull << t;
            }
        }
    }
}

// ---------------------------------------------------------------- state
struct Meld { u8 type, tile, called, from; };  // tile = lowest tile of a chow
struct State {
    u8 hand[4][34]; Meld meld[4][5]; u8 nm[4];
    u8 fl[4][8], nf[4]; u8 riv[4][48], nr[4];
    u8 wall[144]; int lo, hi, reserve;
    int round_wind, dealer, streak, turn, phase;
    bool ting[4], pass_lock[4], pon_lock[4], earth[4], passed[4], any_call, no_self, haidi_draw, haidi_dis;
    int last_draw, src, call_kind, call_tile;  // call_kind: 0 none, 1 pon, 2.. chi low/mid/high
    int nd[4], ndis[4], ld_p, ld_t, rob_p, rob_t, def_w, def_k, def_r;
    int resp[4]; u8 pend[4];  // pend: bit0 HU 1 PON 2 KONG 3-5 CHI
    u64 safe[4];  // tiles nobody won on since this seat's hand last changed
    int pay[4], winner, loser, self_draw, tai;
    int drawable() const { return hi - lo - reserve; }
    int seat_wind(int p) const { return (p - dealer + 4) & 3; }
};

struct Ctx { int winner, win_tile, loser; bool self_draw, other, rob, kongf, last, heav, earthly, human; int fw; bool dealf; int robbed; };

struct Grp { u8 kind, tile; };
struct Scorer {
    const State& s; const Ctx& x; u8 c[34]; int need, best; bool single; Grp g[5]; bool any;
    Scorer(const State& s_, const Ctx& x_) : s(s_), x(x_), best(-1), any(false) {
        memcpy(c, s.hand[x.winner], 34); need = 5 - s.nm[x.winner];
        int n = 0; for (int i = 0; i < 34; i++) n += c[i];
        if (n != 3 * need + 2) return;
        c[x.win_tile]--; single = waits(c, 5 - need) == (1ull << x.win_tile); c[x.win_tile]++;
        for (int p = 0; p < 34; p++) if (c[p] >= 2) { c[p] -= 2; split(0, 0, p); c[p] += 2; }
    }
    void split(int i, int n, int pair) {
        while (i < 34 && !c[i]) i++;
        if (i == 34) { if (n == need) eval(pair); return; }
        if (n == need) return;
        if (c[i] >= 3) { c[i] -= 3; g[n] = {1, (u8)i}; split(i, n + 1, pair); c[i] += 3; }
        if (i < 27 && i % 9 <= 6 && c[i + 1] && c[i + 2]) {
            c[i]--; c[i + 1]--; c[i + 2]--; g[n] = {0, (u8)i}; split(i, n + 1, pair);
            c[i]++; c[i + 1]++; c[i + 2]++;
        }
    }
    void eval(int pair) {
        any = true; int w = x.winner, W = x.win_tile, base = 0;
        int seq = 0, exposed = 0, tri_c = 0, winds = 0, dragons = 0, suits = 0; bool honor = false;
        auto tri = [&](int t) { if (t >= 27 && t < 31) winds |= 1 << (t - 27); if (t >= 31) dragons++; };
        for (int t = 0; t < 34; t++) if (s.hand[w][t]) { if (t < 27) suits |= 1 << (t / 9); else honor = true; }
        for (int i = 0; i < s.nm[w]; i++) {
            const Meld& m = s.meld[w][i];
            if (m.tile < 27) suits |= 1 << (m.tile / 9); else honor = true;
            if (m.type == M_CHI) seq++; else tri(m.tile);
            if (m.type != M_AN) exposed++; else tri_c++;
        }
        for (int i = 0; i < need; i++) if (g[i].kind) { tri(g[i].tile); tri_c++; } else seq++;
        if (x.heav) base += 24;
        if (x.earthly) base += 16;
        if (x.human) base += 8;
        bool men = !exposed;
        if (s.earth[w] && !s.passed[w] && !x.human) base += 4 + (x.self_draw ? 2 : 0);
        else {
            if (s.ting[w]) base += 1;
            if (men && x.self_draw) base += 3; else if (men || x.self_draw) base += 1;
        }
        int nw = __builtin_popcount(winds); bool wp = pair >= 27 && pair < 31;
        if (nw == 4) base += 16;
        else {
            if (nw == 3 && wp) base += 8;
            if (winds >> s.round_wind & 1) base += 1;
            if (winds >> s.seat_wind(w) & 1) base += 1;
        }
        if (dragons == 3) base += 8; else if (dragons == 2 && pair >= 31) base += 4; else base += dragons;
        int ns = __builtin_popcount(suits);
        if (!ns) base += 8; else if (ns == 1) base += honor ? 4 : 8;
        if (!seq && ns) base += 4;
        bool all_exp = exposed == 5;
        if (all_exp) base += x.self_draw ? 1 : 2;
        if (x.rob) base++; if (x.kongf) base++; if (x.last) base++;
        // roles of the winning tile: 0 ryanmen 1 kanchan 2 penchan 3 tanki 4 shanpon
        int roles[6], nroles = 0; bool allry = true;
        if (pair == W) { roles[nroles++] = 3; allry = false; }
        for (int i = 0; i < need; i++) {
            int q = g[i].tile, sh;
            if (g[i].kind) { if (q != W) continue; sh = 4; }
            else {
                int pos = W - q; if (pos < 0 || pos > 2) continue;
                int r = q % 9 + 1;
                sh = pos == 1 ? 1 : pos == 0 ? (r == 7 ? 2 : 0) : (r == 1 ? 2 : 0);
            }
            roles[nroles++] = sh; if (sh) allry = false;
        }
        if (seq == 5 && pair < 27 && !s.nf[w] && !x.self_draw && allry) base += 2;
        for (int i = 0; i < nroles; i++) {
            int v = base, ct = tri_c - (x.other && roles[i] == 4);
            v += ct >= 5 ? 8 : ct == 4 ? 5 : ct == 3 ? 2 : 0;
            if (single && (roles[i] == 1 || roles[i] == 2 || (roles[i] == 3 && !all_exp))) v++;
            best = std::max(best, v);
        }
    }
};
static int flower_tai(const u8* f, int n, int wind) {
    int own = 0, out = 0; for (int i = 0; i < n; i++) own |= 1 << (f[i] - 34);
    for (int g = 0; g < 2; g++) {
        int m = own >> (4 * g) & 15; if (m == 15) out += 2; else if (m >> wind & 1) out++;
    }
    return out;
}

static void finish_win(State& s, const Ctx& x) {
    int w = x.winner, hand = 0; bool comp = false;
    if (x.win_tile >= 0) { Scorer sc(s, x); if (sc.any) { comp = true; hand = sc.best; } }
    int ft = x.fw == FW_NONE ? flower_tai(s.fl[w], s.nf[w], s.seat_wind(w)) : 8 + (x.dealf ? 4 : 0);
    int dt = 1 + 2 * s.streak, extra[4] = {0, 0, 0, 0}; u8 payers = 0, others = 15 & ~(1 << w);
    int tai = hand + ft;
    if (x.fw == FW_EIGHT) payers = others;
    else if (x.fw == FW_HELD) payers = 1 << x.robbed;
    else if (x.fw == FW_DREW) {
        if (comp) {
            payers = others; tai = hand;
            for (int p = 0; p < 4; p++) extra[p] = p == x.robbed ? ft : flower_tai(s.fl[w], s.nf[w] - 1, s.seat_wind(w));
        } else payers = 1 << x.robbed;
    } else payers = x.self_draw ? others : 1 << x.loser;
    for (int p = 0; p < 4; p++) s.pay[p] = 0;
    for (int p = 0; p < 4; p++) if (payers >> p & 1) {
        int t = tai + extra[p] + ((s.dealer == w || s.dealer == p) ? dt : 0), a = 100 + 50 * t;
        s.pay[p] -= a; s.pay[w] += a;
    }
    s.tai = hand + ft; s.winner = w; s.self_draw = x.self_draw; s.loser = x.self_draw ? -1 : x.loser;
    s.phase = PH_ENDED;
}
static Ctx ctx0(int w) { Ctx x; memset(&x, 0, sizeof x); x.winner = w; x.win_tile = x.loser = x.robbed = -1; return x; }

static void exhaustive(State& s) { s.phase = PH_ENDED; s.winner = s.loser = -1; s.self_draw = 0; s.tai = 0; memset(s.pay, 0, sizeof s.pay); }

static bool can_self(const State& s, int p) {
    return !s.call_kind && !s.no_self && !s.pass_lock[p] && complete(s.hand[p], s.nm[p]);
}
static void flower_win(State& s, int w, int kind, int robbed, bool bonus, bool replace) {
    if (robbed >= 0) s.fl[w][s.nf[w]++] = s.fl[robbed][--s.nf[robbed]];
    int wt = -1;
    if (replace && s.drawable() > 0) { wt = s.wall[--s.hi]; s.hand[w][wt]++; }
    else if (!replace) wt = s.last_draw;
    bool ok = wt >= 0 && complete(s.hand[w], s.nm[w]), held = kind == FW_HELD;
    Ctx x = ctx0(w); x.win_tile = ok ? wt : -1; x.self_draw = ok && !held; x.loser = held ? robbed : -1;
    x.kongf = ok && replace; x.fw = kind; x.dealf = bonus; x.robbed = robbed;
    finish_win(s, x);
}
static void resolve_deferred(State& s) { int w = s.def_w; s.def_w = -1; flower_win(s, w, s.def_k, s.def_r, true, false); }
static void win_discard(State& s, int w, int l, int t, bool rob) {
    if (!rob) s.nr[l]--;
    s.hand[w][t]++;
    Ctx x = ctx0(w); x.win_tile = t; x.loser = l; x.other = true; x.rob = rob;
    x.last = !rob && s.haidi_dis; x.human = !rob && s.ndis[l] == 1 && !s.any_call;
    finish_win(s, x);
}
static void draw(State& s, int p, int src);
static void lift(State& s, int p, int t) {
    if (s.pass_lock[p] && !(waits(s.hand[p], s.nm[p]) >> t & 1)) s.pass_lock[p] = false;
}
static void finish_added(State& s, int p, int t) {
    s.hand[p][t]--;
    for (int i = 0; i < s.nm[p]; i++) if (s.meld[p][i].type == M_PON && s.meld[p][i].tile == t) s.meld[p][i].type = M_ADD;
    lift(s, p, t); s.phase = PH_DISCARD; s.turn = p; s.reserve++; draw(s, p, SRC_KONG);
}
static void start_added(State& s, int p, int t) {
    bool any = false;
    for (int q = 0; q < 4; q++) {
        s.pend[q] = 0; s.resp[q] = -1; if (q == p || s.pass_lock[q]) continue;
        s.hand[q][t]++; if (complete(s.hand[q], s.nm[q])) { s.pend[q] = 1; any = true; } s.hand[q][t]--;
    }
    if (any) { s.phase = PH_ROB; s.rob_p = p; s.rob_t = t; } else finish_added(s, p, t);
}
static void draw(State& s, int p, int src) {
    for (;;) {
        if (s.drawable() <= 0) { exhaustive(s); return; }
        int t = src == SRC_WALL ? s.wall[s.lo++] : s.wall[--s.hi];
        bool last = s.drawable() == 0;
        if (src == SRC_WALL) s.nd[p]++;
        if (t >= 34) {
            s.fl[p][s.nf[p]++] = t; int n = s.nf[p];
            if (n == 8) { flower_win(s, p, FW_EIGHT, -1, false, true); return; }
            if (n == 7) for (int q = 0; q < 4; q++) if (q != p && s.nf[q]) { flower_win(s, p, FW_DREW, q, false, true); return; }
            if (n == 1) for (int q = 0; q < 4; q++) if (q != p && s.nf[q] == 7) { flower_win(s, q, FW_HELD, p, false, true); return; }
            if (last) { exhaustive(s); return; }
            if (src != SRC_MING) src = SRC_FLOWER;
            continue;
        }
        s.hand[p][t]++; s.last_draw = t; s.src = src; s.haidi_draw = last; s.turn = p; s.phase = PH_DISCARD;
        if (s.def_w == p) { resolve_deferred(s); return; }
        if (s.ting[p] && s.drawable() >= 2 && !can_self(s, p))
            for (int i = 0; i < s.nm[p]; i++) if (s.meld[p][i].type == M_PON && s.meld[p][i].tile == t) { start_added(s, p, t); return; }
        return;
    }
}
static void next_turn(State& s, int p) { s.pon_lock[p] = false; s.turn = p; s.phase = PH_DISCARD; draw(s, p, SRC_WALL); }

static void init(State& s, const u8* wall, int dealer, int rw, int streak) {
    memset(&s, 0, sizeof s); memcpy(s.wall, wall, 144);
    s.hi = 144; s.reserve = 16; s.dealer = s.turn = dealer; s.round_wind = rw; s.streak = streak;
    s.last_draw = s.ld_p = s.ld_t = s.rob_p = s.def_w = s.winner = s.loser = -1; s.src = SRC_DEAL;
    std::vector<int> raw[4];
    for (int r = 0; r < 4; r++) for (int k = 0; k < 4; k++) for (int i = 0; i < 4; i++) raw[(dealer + k) & 3].push_back(wall[s.lo++]);
    raw[dealer].push_back(wall[s.lo++]);
    for (;;) {
        bool rep = false;
        for (int k = 0; k < 4; k++) {
            int p = (dealer + k) & 3; std::vector<int>& h = raw[p]; std::sort(h.begin(), h.end());
            int n = 0; for (int t : h) if (t >= 34) { s.fl[p][s.nf[p]++] = t; n++; }
            if (!n) continue;
            rep = true; h.erase(std::remove_if(h.begin(), h.end(), [](int t) { return t >= 34; }), h.end());
            while (n--) h.push_back(s.wall[--s.hi]);
        }
        if (!rep) break;
    }
    for (int p = 0; p < 4; p++) for (int t : raw[p]) s.hand[p][t]++;
    for (int p = 0; p < 4; p++) {
        if (s.nf[p] == 8) { s.def_w = p; s.def_k = FW_EIGHT; s.def_r = -1; break; }
        if (s.nf[p] == 7) { int o = -1; for (int q = 0; q < 4 && o < 0; q++) if (q != p && s.nf[q]) o = q;
            if (o >= 0) { s.def_w = p; s.def_k = FW_HELD; s.def_r = o; break; } }
    }
    if (s.def_w == dealer) resolve_deferred(s);
}

static int actor(const State& s) {
    if (s.phase == PH_DISCARD) return s.turn;
    if (s.phase == PH_ENDED) return -1;
    for (int p = 0; p < 4; p++) if (s.pend[p] && s.resp[p] < 0) return p;
    return -1;
}
static void legal(const State& s, int p, u8* m, Table* tab = nullptr) {
    memset(m, 0, NA);
    const u8* c = s.hand[p];
    if (s.phase != PH_DISCARD) {
        int o = s.pend[p]; m[A_PASS] = 1;
        if (o & 1) m[A_HU] = 1;
        if (o & 2) m[A_PON] = 1;
        if (o & 4) m[A_KONG + s.ld_t] = 1;
        for (int i = 0; i < 3; i++) if (o >> (3 + i) & 1) m[A_CHI + i] = 1;
        return;
    }
    Table own; if (!tab) { tab = &own; discard_table(c, s.nm[p], own, false); }
    if (can_self(s, p)) m[A_HU] = 1;
    bool ck = !s.call_kind && s.drawable() >= 2;
    if (s.ting[p]) {
        if (s.last_draw >= 0) m[s.last_draw] = 1;
        if (ck && s.last_draw >= 0) for (int t = 0; t < 34; t++) if (c[t] == 4) {
            u8 a[34], b[34]; memcpy(a, c, 34); memcpy(b, c, 34); a[s.last_draw]--; b[t] -= 4;
            if (waits(a, s.nm[p]) == waits(b, s.nm[p] + 1)) m[A_KONG + t] = 1;
        }
        return;
    }
    u64 forb = 0;
    if (s.call_kind) {
        int t = s.call_tile; forb |= 1ull << t;
        if (s.call_kind == 2 && t % 9 >= 3) forb |= 1ull << (t - 3);
        if (s.call_kind == 4 && t % 9 <= 5) forb |= 1ull << (t + 3);
    }
    bool any = false; for (int t = 0; t < 34; t++) if (c[t] && !(forb >> t & 1)) any = true;
    if (!any) forb = 0;
    for (int t = 0; t < 34; t++) if (c[t] && !(forb >> t & 1)) { m[t] = 1; if (tab->sh[t] == 0) m[A_TING + t] = 1; }
    if (ck) {
        for (int t = 0; t < 34; t++) if (c[t] == 4) m[A_KONG + t] = 1;
        for (int i = 0; i < s.nm[p]; i++) if (s.meld[p][i].type == M_PON && c[s.meld[p][i].tile]) m[A_KONG + s.meld[p][i].tile] = 1;
    }
}
static void discard(State& s, int p, int t, bool decl) {
    s.hand[p][t]--; s.riv[p][s.nr[p]++] = t; s.ndis[p]++;
    if (!s.ting[p]) s.safe[p] = 0;
    if (decl) { s.ting[p] = true; s.earth[p] = s.ndis[p] == 1 && !s.nm[p]; }
    for (int q = 0; q < 4; q++) s.safe[q] |= 1ull << t;
    lift(s, p, t); s.call_kind = 0; s.no_self = false; s.last_draw = -1; s.ld_p = p; s.ld_t = t;
    int dr = s.drawable(); s.haidi_dis = dr <= 0; bool any = false;
    for (int q = 0; q < 4; q++) { s.pend[q] = 0; s.resp[q] = -1; }
    for (int k = 1; k < 4; k++) {
        int q = (p + k) & 3; u8* c = s.hand[q]; int o = 0;
        c[t]++; if (!s.pass_lock[q] && complete(c, s.nm[q])) o |= 1; c[t]--;
        if (dr > 3 && !s.ting[q]) {
            if (c[t] >= 2 && !s.pon_lock[q]) o |= 2;
            if (c[t] == 3 && k != 1) o |= 4;
            if (k == 1 && t < 27) for (int i = 0; i < 3; i++) {
                int a = t + CHI_OFF[i][0], b = t + CHI_OFF[i][1];
                if (a >= 0 && b < 27 && a / 9 == t / 9 && b / 9 == t / 9 && c[a] && c[b]) o |= 8 << i;
            }
        }
        s.pend[q] = o; any |= o != 0;
    }
    if (any) s.phase = PH_RESPONSE; else next_turn(s, (p + 1) & 3);
}
static void resolve(State& s) {
    int d = s.ld_p, t = s.ld_t;
    for (int k = 1; k < 4; k++) { int q = (d + k) & 3; if (s.pend[q] && s.resp[q] == A_HU) { win_discard(s, q, d, t, false); return; } }
    int cl = -1;
    for (int q = 0; q < 4; q++) if (s.pend[q]) {
        if (s.pend[q] & 1) s.pass_lock[q] = s.passed[q] = true;
        if ((s.pend[q] & 2) && s.resp[q] == A_PASS) s.pon_lock[q] = true;
        if (s.resp[q] == A_PON || (s.resp[q] >= A_KONG && s.resp[q] < A_PON)) cl = q;
    }
    if (cl < 0) for (int q = 0; q < 4; q++) if (s.pend[q] && s.resp[q] >= A_CHI && s.resp[q] < A_HU) cl = q;
    if (cl < 0) { next_turn(s, (d + 1) & 3); return; }
    int a = s.resp[cl]; s.nr[d]--; s.any_call = true; s.turn = cl; s.phase = PH_DISCARD; s.last_draw = -1;
    Meld& m = s.meld[cl][s.nm[cl]++]; m.called = t; m.from = d; m.tile = t;
    if (a == A_PON) { s.hand[cl][t] -= 2; m.type = M_PON; s.call_kind = 1; s.call_tile = t; }
    else if (a < A_PON) { s.hand[cl][t] -= 3; m.type = M_MING; s.call_kind = 0; s.reserve++; s.no_self = true; draw(s, cl, SRC_MING); }
    else {
        const int* o = CHI_OFF[a - A_CHI]; s.hand[cl][t + o[0]]--; s.hand[cl][t + o[1]]--;
        m.type = M_CHI; m.tile = std::min(t, t + o[0]); s.call_kind = 2 + a - A_CHI; s.call_tile = t;
    }
}
static void apply(State& s, int p, int a) {
    if (s.phase == PH_DISCARD) {
        bool cw = can_self(s, p);
        if (a == A_HU) {
            Ctx x = ctx0(p); x.self_draw = true; x.kongf = s.src == SRC_FLOWER || s.src == SRC_KONG; x.last = s.haidi_draw;
            x.heav = p == s.dealer && !s.ndis[p] && !s.nm[p]; x.earthly = p != s.dealer && s.nd[p] == 1 && !s.ndis[p];
            if (s.last_draw >= 0) x.win_tile = s.last_draw;
            else { int b = -1; for (int t = 0; t < 34; t++) if (s.hand[p][t]) { Ctx y = x; y.win_tile = t; int v = Scorer(s, y).best; if (v > b) { b = v; x.win_tile = t; } } }
            finish_win(s, x); return;
        }
        if (cw) s.pass_lock[p] = s.passed[p] = true;
        if (a < 34) discard(s, p, a, false);
        else if (a >= A_TING) discard(s, p, a - A_TING, true);
        else {
            int t = a - A_KONG;
            if (s.hand[p][t] == 4) { s.hand[p][t] = 0; s.meld[p][s.nm[p]++] = {M_AN, (u8)t, 0, 0}; s.reserve++; draw(s, p, SRC_KONG); }
            else start_added(s, p, t);
        }
        return;
    }
    s.resp[p] = a;
    if (actor(s) >= 0) return;
    if (s.phase == PH_RESPONSE) { resolve(s); return; }
    int kp = s.rob_p, t = s.rob_t; s.rob_p = -1;
    for (int k = 1; k < 4; k++) { int q = (kp + k) & 3; if (s.pend[q] && s.resp[q] == A_HU) { s.hand[kp][t]--; win_discard(s, q, kp, t, true); return; } }
    for (int q = 0; q < 4; q++) if (s.pend[q]) s.pass_lock[q] = s.passed[q] = true;
    finish_added(s, kp, t);
}

// ---------------------------------------------------------------- rule agent (ai/agents/rule_agent.py)
struct Rule { double w_sh, w_live, honor, ting, vpon, f_ready, f_one, f_far, late, l_near, l_far, t_turn, t_scale; int decl_min, near; };
static Rule RULES[8];
static void seen_counts(const State& s, int p, int* seen) {
    for (int t = 0; t < 34; t++) seen[t] = s.hand[p][t];
    for (int q = 0; q < 4; q++) {
        for (int i = 0; i < s.nr[q]; i++) seen[s.riv[q][i]]++;
        for (int i = 0; i < s.nm[q]; i++) { const Meld& m = s.meld[q][i];
            if (m.type == M_AN) { if (q == p) seen[m.tile] += 4; }
            else if (m.type == M_CHI) for (int j = 0; j < 3; j++) seen[m.tile + j]++;
            else seen[m.tile] += m.type == M_PON ? 3 : 4; }
    }
}
static double shape_danger(int t, int rem) {
    if (t >= 27) return rem <= 1 ? 0.15 : 0.35;
    int r = t % 9 + 1; double b = (r == 1 || r == 9) ? 0.4 : (r == 2 || r == 8) ? 0.55 : 0.7;
    return rem <= 1 ? b * 0.6 : b;
}
static int best_after(const u8* c, int nm) { Table T; discard_table(c, nm, T, false); int b = 99; for (int t = 0; t < 34; t++) if (c[t]) b = std::min<int>(b, T.sh[t]); return b; }
static void rule_scores(const State& s, int p, const Rule& P, const u8* m, double* out) {
    const u8* c = s.hand[p]; int nm = s.nm[p];
    for (int a = 0; a < NA; a++) out[a] = -1e18;
    if (s.phase != PH_DISCARD) {
        int base = shanten(c, nm), t = s.ld_t;
        for (int a = 0; a < NA; a++) if (m[a]) {
            if (a == A_HU) { out[a] = 1000; continue; } if (a == A_PASS) { out[a] = 0; continue; }
            u8 k[34]; memcpy(k, c, 34);
            if (a < A_PON) { k[t] -= 3; out[a] = shanten(k, nm + 1) <= base ? 1 : -1; continue; }
            if (a == A_PON) k[t] -= 2; else { k[t + CHI_OFF[a - A_CHI][0]]--; k[t + CHI_OFF[a - A_CHI][1]]--; }
            int af = best_after(k, nm + 1);
            bool val = t >= 31 || t == 27 + s.seat_wind(p) || t == 27 + s.round_wind;
            if (P.vpon != 0 && a == A_PON && val && af <= base) out[a] = 2.0 + P.vpon;
            else out[a] = af < base && (!P.near || af <= 1) ? 2 : -1;
        }
        return;
    }
    int seen[34]; seen_counts(s, p, seen); Table T; discard_table(c, nm, T);
    int cur = 99; for (int t = 0; t < 34; t++) if (c[t]) cur = std::min<int>(cur, T.sh[t]);
    double fold = 0; std::vector<int> sus, thr;
    double f = cur == 0 ? P.f_ready : cur == 1 ? P.f_one : P.f_far;
    for (int q = 0; q < 4; q++) if (q != p) { if (s.ting[q]) thr.push_back(q); else if (P.t_turn > 0 && s.nr[q] >= P.t_turn) sus.push_back(q); }
    if (!thr.empty()) { fold = f; sus.clear(); }
    else if (!sus.empty()) fold = P.t_scale * f;
    else if (s.drawable() < P.late) fold = cur <= 1 ? P.l_near : P.l_far;
    for (int a = 0; a < NA; a++) if (m[a]) {
        if (a == A_HU) { out[a] = 1000; continue; }
        if (a >= A_KONG && a < A_PON) {
            int t = a - A_KONG; u8 k[34]; memcpy(k, c, 34); bool an = k[t] == 4; k[t] -= an ? 4 : 1;
            out[a] = shanten(k, an ? nm + 1 : nm) <= cur ? 50 : -50; continue;
        }
        int t = a < 34 ? a : a - A_TING, live = 0;
        for (u64 u = T.uke[t]; u; u &= u - 1) live += 4 - seen[__builtin_ctzll(u)];
        double sc = -P.w_sh * T.sh[t] + P.w_live * live;
        if (t >= 27) sc += P.honor;
        if (a >= A_TING) sc += live >= P.decl_min ? P.ting : -P.ting;
        if (fold != 0) {
            double d = 0; int rem = 4 - seen[t];
            if (!sus.empty()) {
                if (rem > 0) { double b = shape_danger(t, rem);
                    if (t < 27) { bool hit = false; for (int q : sus) for (int i = 0; i < s.nm[q]; i++) if (s.meld[q][i].type != M_AN && s.meld[q][i].tile < 27 && s.meld[q][i].tile / 9 == t / 9) hit = true; if (hit) b *= 1.3; }
                    d = std::min(1.0, b * (1 + 0.15 * ((int)sus.size() - 1))); }
            } else if (!thr.empty() || s.drawable() < 24) {
                bool safe = !thr.empty(); for (int q : thr) if (!(s.safe[q] >> t & 1)) safe = false;
                if (!safe) { double b = rem <= 0 ? 0 : shape_danger(t, rem);
                    d = std::min(1.0, b * (thr.empty() ? 0.35 : 1.0) * (1 + 0.15 * std::max(0, (int)thr.size() - 1))); }
            }
            sc -= fold * d;
        }
        out[a] = sc;
    }
}
static int rule_act(const State& s, int p, const Rule& P, const u8* m, Rng& r) {
    double o[NA]; rule_scores(s, p, P, m, o); double b = -1e18; int top[NA], n = 0;
    for (int a = 0; a < NA; a++) if (m[a]) { if (o[a] > b) { b = o[a]; n = 0; } if (o[a] == b) top[n++] = a; }
    return top[n == 1 ? 0 : r.below(n)];
}

// ---------------------------------------------------------------- features (public information only)
enum { NP = 45, NS = 72, NO = 11, NOS = 12 };
static inline u8 cap(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }
static void encode(const State& s, int p, u8* x, u8* v, u8* m) {
    memset(x, 0, NP * 34); memset(v, 0, NS);
    auto X = [&](int c) { return x + c * 34; };
    const u8* c = s.hand[p]; int nm = s.nm[p], seen[34]; seen_counts(s, p, seen);
    bool disc = s.phase == PH_DISCARD; Table T; int best = 99, blive = -1; u64 eff = 0;
    if (disc) {
        discard_table(c, nm, T);
        for (int t = 0; t < 34; t++) if (c[t]) best = std::min<int>(best, T.sh[t]);
        for (int t = 0; t < 34; t++) if (c[t]) {
            int live = 0; for (u64 u = T.uke[t]; u; u &= u - 1) live += 4 - seen[__builtin_ctzll(u)];
            X(5)[t] = T.sh[t] == best ? 255 : 0; X(6)[t] = T.sh[t] == best + 1 ? 255 : 0; X(7)[t] = cap(live * 5);
            if (T.sh[t] == best && live > blive) { blive = live; eff = T.uke[t]; }
        }
    } else { best = shanten(c, nm); eff = uke(c, nm); }
    legal(s, p, m, disc ? &T : nullptr);
    for (int t = 0; t < 34; t++) {
        for (int k = 0; k < 4; k++) X(k)[t] = c[t] > k ? 255 : 0;
        X(8)[t] = eff >> t & 1 ? 255 : 0;
        if (disc) { X(9)[t] = m[t] * 255; X(10)[t] = m[A_TING + t] * 255; }
        X(11)[t] = m[A_KONG + t] * 255; X(12)[t] = cap((4 - seen[t]) * 63);
    }
    if (disc && s.last_draw >= 0) X(4)[s.last_draw] = 255;
    if (s.phase == PH_RESPONSE) X(13)[s.ld_t] = 255;
    if (s.phase == PH_ROB) X(14)[s.rob_t] = 255;
    X(15)[27 + s.seat_wind(p)] = 255; X(16)[27 + s.round_wind] = 255;
    int k = 0;
    for (int r = 0; r < 4; r++) {
        int q = (p + r) & 3, b = 17 + 7 * r, an = 0;
        for (int i = 0; i < s.nm[q]; i++) { const Meld& e = s.meld[q][i];
            if (e.type == M_AN) { an++; if (q != p) continue; }
            if (e.type == M_CHI) for (int j = 0; j < 3; j++) X(b)[e.tile + j] += 63;
            else { X(b + 1)[e.tile] = 255; if (e.type != M_PON) X(b + 2)[e.tile] = 255; } }
        int n = s.nr[q];
        for (int i = 0; i < n; i++) { int t = s.riv[q][i]; X(b + 3)[t] += 63;
            if (!X(b + 4)[t]) X(b + 4)[t] = cap(255 - 9 * i); X(b + 5)[t] = cap(255 - 14 * (n - 1 - i)); }
        for (int t = 0; t < 34; t++) X(b + 6)[t] = s.safe[q] >> t & 1 ? 255 : 0;
        v[k++] = s.ting[q] * 255; v[k++] = s.nm[q] * 50; v[k++] = an * 80; v[k++] = s.nf[q] * 31;
        v[k++] = n * 8; v[k++] = s.dealer == q ? 255 : 0; v[k++] = flower_tai(s.fl[q], s.nf[q], s.seat_wind(q)) * 60;
        v[k++] = disc ? (s.turn == q) * 255 : (s.phase == PH_ROB ? s.rob_p : s.ld_p) == q ? 255 : 0;
    }  // 32
    int dr = s.drawable(); v[k++] = cap(dr * 3); v[k++] = dr <= 3 ? 255 : 0; v[k++] = dr <= 16 ? 255 : 0;
    v[k++] = disc * 255; v[k++] = (s.phase == PH_RESPONSE) * 255; v[k++] = (s.phase == PH_ROB) * 255;
    for (int i = 0; i < 7; i++) v[k++] = best + 1 == i ? 255 : 0;
    v[k++] = cap(best * 32); v[k++] = cap(blive * 5);
    v[k++] = s.pass_lock[p] * 255; v[k++] = s.pon_lock[p] * 255; v[k++] = (disc && s.no_self) * 255;
    v[k++] = cap(s.streak * 28); v[k++] = (disc && s.call_kind) * 255; v[k++] = m[A_HU] * 255;
    v[k++] = s.any_call * 255; v[k++] = (s.earth[p] && !s.passed[p]) * 255;  // 53
    if (s.phase == PH_RESPONSE) for (int i = 0; i < 4; i++) if (m[A_PON + i]) {
        u8 h[34]; memcpy(h, c, 34);
        if (!i) h[s.ld_t] -= 2; else { h[s.ld_t + CHI_OFF[i - 1][0]]--; h[s.ld_t + CHI_OFF[i - 1][1]]--; }
        int af = best_after(h, nm + 1);
        v[k + 3 * i] = 255; v[k + 3 * i + 1] = af < best ? 255 : 0; v[k + 3 * i + 2] = af == best ? 255 : 0;
    }
    k += 12;  // 65
    static_assert(NS >= 65, "scalars");
}
// Hidden information for the critic only: other hands, their waits, and the order of the wall.
static void oracle(const State& s, int p, u8* x, u8* v) {
    memset(x, 0, NO * 34); memset(v, 0, NOS);
    for (int r = 1; r < 4; r++) {
        int q = (p + r) & 3; const u8* c = s.hand[q]; int n = 0;
        for (int t = 0; t < 34; t++) { x[(r - 1) * 34 + t] = c[t] * 63; n += c[t]; }
        if (n % 3 == 1) { int sh = shanten(c, s.nm[q]); v[r - 1] = cap(sh * 32); v[2 + r] = sh == 0 ? 255 : 0;
            if (!sh) { u64 u = uke(c, s.nm[q]); for (int t = 0; t < 34; t++) if (u >> t & 1) x[(2 + r) * 34 + t] = 255; } }
        v[5 + r] = s.pass_lock[q] * 255;
    }
    int nx = ((s.phase == PH_DISCARD ? s.turn : s.phase == PH_ROB ? s.rob_p : s.ld_p) + 1) & 3, d = s.drawable();
    for (int i = d - 1; i >= 0; i--) { int t = s.wall[s.lo + i]; if (t < 34) x[(6 + ((nx + i - p + 4) & 3)) * 34 + t] = cap(255 - (i / 4) * 14); }
    for (int i = 0; i < 4 && i < s.hi - s.lo; i++) { int t = s.wall[s.hi - 1 - i]; if (t < 34) x[10 * 34 + t] = 255 - 50 * i; else v[9] = 255; }
}

// ---------------------------------------------------------------- vectorised pool
// Deals are numbered. Deal d uses table row d % K for who sits where, and its wall comes from
// seed + d / group, so rows of one group replay the same tiles (duplicate evaluation).
// Controllers below 100 are external policies; 100 + i is RULES[i].
struct Env { State s; Rng r; int64_t deal; int nact; bool active; int who[4]; };
struct Pool {
    std::vector<Env> e; int64_t next, total; u64 seed; int group, K, threads; std::vector<int> table; bool vary;
    std::vector<int> results;  // 7 per deal when the number of deals is fixed: pay x4, winner, loser, tai
};
static void deal(Pool& P, Env& e) {
    int64_t d;
#pragma omp atomic capture
    d = P.next++;
    if (P.total >= 0 && d >= P.total) { e.active = false; return; }
    e.active = true; e.deal = d;
    Rng w{(P.seed + (u64)(d / P.group)) * 0xD1342543DE82EF95ull + 0x632BE59BD9B4E019ull}; w.next();
    u8 wall[144]; for (int i = 0; i < 144; i++) wall[i] = i < 136 ? i / 4 : i - 102;
    for (int i = 143; i > 0; i--) std::swap(wall[i], wall[w.below(i + 1)]);
    int dealer = 0, rw = 0, st = 0;
    if (P.vary) { dealer = w.below(4); if (w.below(2)) rw = w.below(4); if (!w.below(4)) while (st < 9 && w.below(3) == 0) st++; }
    init(e.s, wall, dealer, rw, st); e.nact = 0; e.r.s = w.next();
    for (int i = 0; i < 4; i++) e.who[i] = P.table[(d % P.K) * 4 + i];
}
static void record(Pool& P, const Env& e) {
    if (P.results.empty()) return;
    int* r = &P.results[e.deal * 7]; memcpy(r, e.s.pay, 16); r[4] = e.s.winner; r[5] = e.s.loser; r[6] = e.s.tai;
}
// Advance until an external policy has a real choice or the hand ends.
static bool settle_env(Env& e, u8* m) {
    for (;;) {
        int p = actor(e.s); if (p < 0) return false;
        legal(e.s, p, m); int n = 0, a = -1; for (int i = 0; i < NA; i++) if (m[i]) { n++; a = i; }
        if (n > 1) { if (e.who[p] < 100) return true; a = rule_act(e.s, p, RULES[e.who[p] - 100], m, e.r); }
        apply(e.s, p, a);
    }
}

extern "C" {
void mj_init(const u8* suit, long ns, const u8* honor, long nh, const double* rules, int nr) {
    T_SUIT.assign(suit, suit + ns); T_HONOR.assign(honor, honor + nh);
    for (int i = 0; i < nr; i++) { const double* r = rules + 15 * i;
        RULES[i] = {r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11], r[12], (int)r[13], (int)r[14]}; }
}
void mj_dims(int* d) { d[0] = NP; d[1] = NS; d[2] = NO; d[3] = NOS; d[4] = sizeof(State); }
void* mj_pool(int n, u64 seed, int threads, const int* table, int K, int group, int64_t total, int vary) {
    Pool* P = new Pool; P->e.resize(n); P->next = 0; P->total = total; P->seed = seed; P->group = group; P->K = K;
    P->threads = threads; P->table.assign(table, table + 4 * K); P->vary = vary;
    if (total > 0) P->results.assign(total * 7, 0);
    return P;
}
void mj_free(void* h) { delete (Pool*)h; }
// act == nullptr starts the pool. For each env: applies the action, and on a finished hand writes
// done/pay/info (deal, winner, loser, self_draw, tai) then deals again. who = -1: env is idle.
void mj_step(void* h, const int* act, u8* x, u8* v, u8* ox, u8* ov, u8* mask, int* seat, int* who, u8* done, float* pay, int64_t* info) {
    Pool& P = *(Pool*)h; int n = P.e.size();
#pragma omp parallel for schedule(dynamic, 16) num_threads(P.threads)
    for (int i = 0; i < n; i++) {
        Env& e = P.e[i]; done[i] = 0; u8* m = mask + (size_t)i * NA; bool live;
        if (!act) { for (;;) { deal(P, e); if (!e.active || settle_env(e, m)) break; record(P, e); } }  // hands decided before a choice are skipped
        else if (e.active) {
            apply(e.s, actor(e.s), act[i]); live = settle_env(e, m);
            if (!live) {
                record(P, e); done[i] = 1; for (int p = 0; p < 4; p++) pay[4 * i + p] = e.s.pay[p];
                int64_t* f = info + 5 * i; f[0] = e.deal; f[1] = e.s.winner; f[2] = e.s.loser; f[3] = e.s.self_draw; f[4] = e.s.tai;
                for (;;) { deal(P, e); if (!e.active || settle_env(e, m)) break; record(P, e); }
            }
        }
        if (!e.active) { who[i] = -1; seat[i] = 0; memset(m, 0, NA); m[A_PASS] = 1; continue; }
        int p = actor(e.s); seat[i] = p; who[i] = e.who[p];
        encode(e.s, p, x + (size_t)i * NP * 34, v + (size_t)i * NS, m);
        if (ox) oracle(e.s, p, ox + (size_t)i * NO * 34, ov + (size_t)i * NOS);
    }
}
// Per-seat GAE (gamma 1; the only reward is the payment at the end of the hand).
// Steps whose seat has no later step or result in the rollout get weight 0.
void mj_gae(int T, int N, const int* seat, const int* who, const u8* done, const float* pay, const float* val, float lam, float* adv, float* ret, u8* ok, int threads) {
#pragma omp parallel for num_threads(threads)
    for (int i = 0; i < N; i++) {
        float nv[4], na[4]; bool have[4] = {false, false, false, false};
        for (int t = T - 1; t >= 0; t--) {
            size_t k = (size_t)t * N + i;
            if (done[k]) for (int p = 0; p < 4; p++) { nv[p] = pay[4 * k + p]; na[p] = 0; have[p] = true; }
            int p = seat[k]; ok[k] = have[p] && who[k] == 0;
            float a = have[p] ? nv[p] - val[k] + lam * na[p] : 0;
            adv[k] = a; ret[k] = a + val[k]; nv[p] = val[k]; na[p] = a; have[p] = true;
        }
    }
}
void mj_results(void* h, int* out) { Pool& P = *(Pool*)h; memcpy(out, P.results.data(), P.results.size() * 4); }
// Label observations with a rule agent (behaviour cloning).
void mj_rule_actions(void* h, int rule, int* out) {
    Pool& P = *(Pool*)h;
#pragma omp parallel for schedule(dynamic, 16) num_threads(P.threads)
    for (int i = 0; i < (int)P.e.size(); i++) { Env& e = P.e[i]; out[i] = A_PASS; if (!e.active) continue;
        u8 m[NA]; int p = actor(e.s); legal(e.s, p, m); out[i] = rule_act(e.s, p, RULES[rule], m, e.r); }
}
// Single-hand interface used by the parity tests and the Python agent.
void* mj_new(const u8* wall, int dealer, int rw, int streak) { State* s = new State; init(*s, wall, dealer, rw, streak); return s; }
void mj_del(void* s) { delete (State*)s; }
int mj_actor(void* s) { return actor(*(State*)s); }
void mj_legal(void* s, int p, u8* m) { legal(*(State*)s, p, m); }
void mj_apply(void* s, int p, int a) { apply(*(State*)s, p, a); }
void mj_pay(void* s, int* out) { State& S = *(State*)s; memcpy(out, S.pay, 16); out[4] = S.winner; out[5] = S.loser; out[6] = S.tai; }
void mj_scores(void* s, int p, int rule, double* o) { u8 m[NA]; legal(*(State*)s, p, m); rule_scores(*(State*)s, p, RULES[rule], m, o); }
// Features from one seat's public view, laid out as in ai/native/agent.py.
void mj_encode_view(const int* a, const u64* safe, u8* x, u8* v, u8* m) {
    State s; memset(&s, 0, sizeof s); int p = *a++;
    s.phase = *a++; s.turn = *a++; s.dealer = *a++; s.round_wind = *a++; s.streak = *a++;
    s.last_draw = *a++; s.ld_p = *a++; s.ld_t = *a++; s.rob_p = *a++; s.rob_t = *a++;
    s.call_kind = *a++; s.call_tile = *a++; s.no_self = *a++; s.any_call = *a++; s.pass_lock[p] = *a++;
    s.pon_lock[p] = *a++; s.earth[p] = *a++; s.passed[p] = *a++; s.pend[p] = *a++; s.hi = *a++;  // drawable tiles
    for (int t = 0; t < 34; t++) s.hand[p][t] = *a++;
    for (int q = 0; q < 4; q++) {
        s.ting[q] = *a++; s.safe[q] = safe[q];
        s.nr[q] = *a++; for (int i = 0; i < s.nr[q]; i++) s.riv[q][i] = *a++;
        s.nf[q] = *a++; for (int i = 0; i < s.nf[q]; i++) s.fl[q][i] = *a++;
        s.nm[q] = *a++; for (int i = 0; i < s.nm[q]; i++) { s.meld[q][i].type = *a++; s.meld[q][i].tile = *a++; }
    }
    encode(s, p, x, v, m);
}
void mj_encode(void* s, int p, u8* x, u8* v, u8* m) { encode(*(State*)s, p, x, v, m); }
}
