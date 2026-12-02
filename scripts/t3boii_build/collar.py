"""Socket collars: a clean ring on the ball (H') inside the cut, lofted into the limb's top ring
(A0) through concentric rings, and zipped to SRC's jagged hole boundary (H) by one stitch row.

The loft is a function of the posed rims, so the same topology gives the A-pose collar, the
arms-down collar and the corrective key-pose collars."""
import numpy as np

from .geom import bezier, unit, zipper


class Socket:
    def __init__(self, shell, sock, hole, J, label):
        self.sock = sock; self.J = np.asarray(J, float); self.label = label
        self.C = shell.C
        self.u = sock['u']; self.e_up = sock['e_up']; self.e_side = unit(np.cross(self.u, self.e_up))
        self.hole = hole                                   # dict from Shell.holes
        Hp = hole['P']
        d = Hp - self.C
        self.H_r = np.linalg.norm(d, axis=1)
        du = d / self.H_r[:, None]
        self.H_th = np.arctan2(du @ self.e_side, du @ self.e_up)
        # a local sphere fitted to the ball skin just around the hole: the rim and the loft's
        # starting tangent follow it, so the collar meets the old surface without a step
        P = shell.src.pos
        keep = np.zeros(len(P), bool); keep[np.unique(shell.keepT)] = True
        d = P - self.C; du = d / np.linalg.norm(d, axis=1)[:, None]
        ang = np.arccos(np.clip(du @ self.u, -1, 1))
        a_out = max(sock['ang_up'], sock.get('ang_down', 0), sock['ang_side'])
        ring = keep & shell.is_shell & (ang < a_out + 0.10) & (ang > 0.5 * a_out)
        A = np.c_[2 * P[ring], np.ones(ring.sum())]; b = (P[ring] ** 2).sum(1)
        x = np.linalg.lstsq(A, b, rcond=None)[0]
        self.Cl = x[:3]; self.rl = float(np.sqrt(x[3] + x[:3] @ x[:3]))
        self.S = self.C + self.H_r.mean() * self.u

    def ang_radius(self, th):
        sk = self.sock
        c, s = np.cos(th), np.sin(th)
        a_up = np.where(c >= 0, sk['ang_up'], sk.get('ang_down', sk['ang_up']))
        return 1.0 / np.sqrt((c / a_up) ** 2 + (s / sk['ang_side']) ** 2)

    def surface_point(self, th, frac):
        """Point on the ball skin at angle th around the hole, at `frac` of the hole's own
        (min-filtered) radius there, so the ring always sits inside the jagged SRC rim."""
        c = self.hole['P'].mean(0)
        d = self.hole['P'] - c
        dp = d - (d @ self.u)[:, None] * self.u
        rad = np.linalg.norm(dp, axis=1)
        ah = np.arctan2(d @ self.e_side, d @ self.e_up)
        # angular distance matrix, min over a window
        dd = np.abs((th[:, None] - ah[None, :] + np.pi) % (2 * np.pi) - np.pi)
        rmin = np.where(dd < 0.30, rad[None, :], np.inf).min(1)
        k = np.exp(-dd ** 2 / (2 * 0.25 ** 2))
        rs = (k * np.minimum(rad[None, :], rmin[:, None] + 0.004)).sum(1) / k.sum(1)
        r = np.minimum(rs, rmin) * frac
        q = c + r[:, None] * (np.cos(th)[:, None] * self.e_up + np.sin(th)[:, None] * self.e_side)
        # onto the local sphere along u, then the rim's low-passed radial residual
        q = self.Cl + self.rl * unit(q - self.Cl)
        res = np.linalg.norm(self.hole['P'] - self.Cl, axis=1) - self.rl
        rr = (k * res[None, :]).sum(1) / k.sum(1)
        n = unit(q - self.Cl)
        return q + rr[:, None] * n, n

    def make_rim(self, A0_bind, frac=0.86, mix=0.5):
        """H' ring: one point per A0 point, evenly spaced in angle around the hole, in A0's
        order and starting at A0[0]'s angle (so ring k lofts to A0[k] without twisting)."""
        c = self.hole['P'].mean(0)
        self.hc = c
        # A0's angles about its own centre (an oval ring: nearly even), blended with an even
        # spacing; ring k on the ball then sits at the same angle as A0[k] (no twist)
        d = A0_bind - A0_bind.mean(0)
        a = np.unwrap(np.arctan2(d @ self.e_side, d @ self.e_up))
        n = len(a)
        sgn = 1.0 if a[-1] > a[0] else -1.0
        base = sgn * 2 * np.pi * np.arange(n) / n
        off = np.angle(np.mean(np.exp(1j * (a - base))))
        th = (1 - mix) * (off + base) + mix * a
        self.th = th
        self.Hp, du = self.surface_point(th, frac)
        t = self.S - self.Hp
        t = t - (t * du).sum(1)[:, None] * du
        self.Ht = unit(t)
        self.Hn = du
        return self.Hp

    def loft(self, Hp, Ht, A0, A1, K, l0=0.45, l1=0.40, relax=0, kappa=1.0, dmin=0.0):
        """K interior rings between H' (Hp, surface tangent Ht toward the socket) and A0
        (arriving along A1 - A0). Returns array (K, n, 3). The rings are spaced along each
        column by arc length plus kappa * (rim-to-arm distance) per radian of turning, so where the
        collar turns sharply (the armpit's U-turn) more rings share the turn."""
        a = unit(A1 - A0)
        # dmin: where the arm's root has come over the rim the two ends are close, and a loft
        # scaled by their distance would turn on itself in a crease; at least dmin keeps it round
        dist = np.maximum(np.linalg.norm(A0 - Hp, axis=1), dmin)[:, None]
        P0, P1 = Hp, Hp + l0 * dist * Ht
        P3, P2 = A0, A0 - l1 * dist * a
        ts = np.linspace(0, 1, 64)
        curve = np.stack([bezier(P0, P1, P2, P3, t) for t in ts])    # (64, n, 3)
        dc = np.diff(curve, axis=0)
        seg = np.linalg.norm(dc, axis=2)
        if kappa > 0:
            uu = dc / np.maximum(seg, 1e-12)[..., None]
            turn = np.arccos(np.clip((uu[:-1] * uu[1:]).sum(-1), -1, 1))           # (62, n)
            tw = np.concatenate([turn[:1] * 0.5, 0.5 * (turn[:-1] + turn[1:]), turn[-1:] * 0.5])
            seg = seg + kappa * dist[:, 0][None] * tw
        s = np.concatenate([np.zeros((1, curve.shape[1])), np.cumsum(seg, 0)])
        s /= s[-1]
        want = np.linspace(0, 1, K + 2)[1:-1]
        out = np.zeros((K, curve.shape[1], 3))
        for k in range(curve.shape[1]):
            for c in range(3):
                out[:, k, c] = np.interp(want, s[:, k], curve[:, k, c])
        # relax: even the rings out around and along, ends fixed
        full = np.concatenate([P0[None], out, P3[None]])
        for _ in range(relax):
            lap = 0.25 * (np.roll(full, 1, 1) + np.roll(full, -1, 1)) + 0.25 * (np.roll(full, 1, 0) + np.roll(full, -1, 0))
            full[1:-1] = 0.6 * full[1:-1] + 0.4 * lap[1:-1]
        return full[1:-1]


def band_quads(rings):
    """Quads between consecutive rings (lists of vertex ids of equal length)."""
    F = []
    for A, B in zip(rings, rings[1:]):
        n = len(A)
        for k in range(n):
            F.append([A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]])
    return F


def stitch_angle(H_ids, H_pos, R_ids, R_pos, centre, axis, e1):
    """Zip two loops around `axis` by merging their angular order (no folds)."""
    axis = unit(axis); e2 = np.cross(axis, e1)
    def ang(P):
        d = P - centre
        return np.arctan2(d @ e2, d @ e1)
    def orient(P):
        a = np.unwrap(ang(P))
        return 1 if a[-1] - a[0] > 0 else -1
    H_ids = list(H_ids); R_ids = list(R_ids)
    if orient(H_pos) < 0:
        H_ids = H_ids[::-1]; H_pos = H_pos[::-1]
    if orient(R_pos) < 0:
        R_ids = R_ids[::-1]; R_pos = R_pos[::-1]
    aH = np.mod(ang(H_pos), 2 * np.pi); aR = np.mod(ang(R_pos), 2 * np.pi)
    sH = int(np.argmin(aH)); sR = int(np.argmin(aR))
    H_ids = H_ids[sH:] + H_ids[:sH]; aH = np.roll(aH, -sH)
    R_ids = R_ids[sR:] + R_ids[:sR]; aR = np.roll(aR, -sR)
    aH = np.unwrap(aH); aR = np.unwrap(aR)
    aH = np.append(aH, aH[0] + 2 * np.pi); aR = np.append(aR, aR[0] + 2 * np.pi)
    nH, nR = len(H_ids), len(R_ids)
    i = j = 0; tris = []
    while i < nH or j < nR:
        if j >= nR or (i < nH and aH[i + 1] < aR[j + 1]):
            tris.append((H_ids[i % nH], H_ids[(i + 1) % nH], R_ids[j % nR])); i += 1
        else:
            tris.append((H_ids[i % nH], R_ids[(j + 1) % nR], R_ids[j % nR])); j += 1
    return tris


def stitch(H_ids, H_pos, R_ids, R_pos):
    """Zip SRC's hole loop to the clean rim; both index lists in the final vertex numbering."""
    # orient R like H (both counter-clockwise around the same axis)
    c = H_pos.mean(0)
    nH = np.cross(H_pos[1] - c, H_pos[0] - c)
    def orient(P):
        cc = P.mean(0); n = np.zeros(3)
        for i in range(len(P)):
            n += np.cross(P[i] - cc, P[(i + 1) % len(P)] - cc)
        return n
    if np.dot(orient(H_pos), orient(R_pos)) < 0:
        R_ids = R_ids[::-1]; R_pos = R_pos[::-1]
    return zipper(list(H_ids), list(R_ids), H_pos, R_pos)


# ------------------------------------------------------------------ the arm's root against the ball
class BallProbe:
    """The ball's own skin by direction from its centre: a point is inside by
    (radius of the skin that way) - |p - C|, the skin radius averaged over the 6 nearest kept
    ball points by direction (blend_qa's shoulder_band_into_ball measures the same way). For a
    contact (reduce='max') the highest of the k, so no jagged point of the skin pokes through."""

    def __init__(self, C, ball_pts, k=6, reduce='mean'):
        from .geom import KD
        self.k = k; self.reduce = reduce
        self.C = np.asarray(C, float)
        d = np.asarray(ball_pts, float) - self.C
        self.r = np.linalg.norm(d, axis=1)
        self.kd = KD(d / self.r[:, None])

    def depth(self, P):
        """(depth inside the skin (m, > 0 inside), outward direction from C) for points P."""
        d = np.atleast_2d(P) - self.C
        r = np.linalg.norm(d, axis=1); u = d / r[:, None]
        _, i = self.kd.query(u, k=self.k)
        rr = self.r[np.asarray(i)]
        return (rr.max(1) if self.reduce == 'max' else rr.mean(1)) - r, u


class BallSurface:
    """The ball's skin exactly, by direction from its centre C: the radius at which a ray from C
    along u meets the ball's own triangles (T over the points P). The ball is star-shaped about C
    near the shoulders and hips, so each ray meets it once there. Each ray is tested against the
    triangles round its K nearest ball vertices by direction; a ray that meets none of them (a
    hole, a vertex far from its triangles) falls back to the radius of its nearest vertex."""

    K = 8

    def __init__(self, C, P, T, ball_mask):
        from .geom import KD
        self.C = np.asarray(C, float)
        self.P = np.asarray(P, float)
        T = np.asarray(T)
        self.T = T[ball_mask[T].all(1)]
        vid = np.unique(self.T)
        self.vid = vid
        d = self.P[vid] - self.C
        self.r = np.linalg.norm(d, axis=1)
        self.kd = KD(d / self.r[:, None])
        inc = [[] for _ in range(len(self.P))]
        for ti, t in enumerate(self.T):
            for v in t:
                inc[v].append(ti)
        k = max(len(inc[v]) for v in vid)
        self.inc = -np.ones((len(self.P), k), int)
        for v in vid:
            self.inc[v, :len(inc[v])] = inc[v]

    def radius(self, U, miss=None):
        """Radius of the skin along unit directions U (n, 3); `miss` (e.g. nan) for a ray that
        meets none of the ball's triangles (through a socket's hole), else its nearest vertex's."""
        U = np.atleast_2d(U)
        _, i = self.kd.query(U, k=self.K)
        i = np.asarray(i).reshape(len(U), -1)
        cand = self.inc[self.vid[i]].reshape(len(U), -1)           # (n, K * deg) triangle ids, -1 pad
        ok = cand >= 0
        tri = self.T[np.where(ok, cand, 0)]                           # (n, m, 3)
        a = self.P[tri[..., 0]] - self.C; b = self.P[tri[..., 1]] - self.C; c = self.P[tri[..., 2]] - self.C
        # Moller-Trumbore from the origin along U
        e1 = b - a; e2 = c - a
        u_ = U[:, None, :]
        pv = np.cross(u_, e2)
        det = (e1 * pv).sum(-1)
        inv = 1.0 / np.where(np.abs(det) < 1e-18, 1e-18, det)
        tv = -a
        bu = (tv * pv).sum(-1) * inv
        qv = np.cross(tv, e1)
        bv = (u_ * qv).sum(-1) * inv
        t = (e2 * qv).sum(-1) * inv
        eps = 1e-7
        hit = ok & (bu >= -eps) & (bv >= -eps) & (bu + bv <= 1 + eps) & (t > 0)
        t = np.where(hit, t, np.inf)
        out = t.min(1)
        miss_ = ~np.isfinite(out)
        out[miss_] = self.r[i[miss_, 0]] if miss is None else miss
        return out


class SphereProbe:
    """BallProbe's interface over a sphere (a socket's local sphere, spanning its hole)."""

    def __init__(self, c, r):
        self.c = np.asarray(c, float); self.r = float(r)

    def depth(self, P):
        d = np.atleast_2d(P) - self.c
        r = np.linalg.norm(d, axis=1)
        return self.r - r, d / r[:, None]


def padded_neighbours(ids, faces):
    """For the vertices `ids` (any order), a (len(ids), k) array of each one's neighbours in
    `faces` as indices into ids, -1 where the neighbour is not in ids or the row is short; and
    the count of all its neighbours (inside ids or not)."""
    pos = {int(v): i for i, v in enumerate(ids)}
    nb = [set() for _ in ids]
    for f in faces:
        f = [int(x) for x in f]
        for a, b in zip(f, f[1:] + f[:1]):
            if a in pos:
                nb[pos[a]].add(b)
            if b in pos:
                nb[pos[b]].add(a)
    k = max(len(s) for s in nb)
    out = -np.ones((len(ids), k), int); cnt = np.zeros(len(ids))
    for i, s in enumerate(nb):
        row = [pos.get(x, -1) for x in sorted(s)]
        out[i, :len(row)] = row; cnt[i] = len(row)
    return out, cnt


def conform_band(probe, P, nbr, cnt, taper, margin, rounds=30):
    """Push the vertices P (the arm's root) out of the ball along the ball's normal, to `margin`
    outside its skin. The push spreads to the neighbours (each round a vertex takes the larger of
    its own need and its neighbours' mean, vertices outside the set counting 0), so the arm's
    root rounds over the contact instead of creasing; `taper` (0..1 per vertex) fades it into
    the rigid arm. Returns the pushed positions."""
    depth, n = probe.depth(P)
    want = np.maximum(depth + margin, 0.0)
    disp = want.copy()
    for _ in range(rounds):
        ext = np.r_[disp, 0.0]
        avg = ext[nbr].sum(1) / np.maximum(cnt, 1)
        disp = np.maximum(want, avg)
    return P + (disp * taper)[:, None] * n
