"""Cut SRC's body shell: drop the old arms, legs and the folded mouth wedge, keep everything
else byte-for-byte (positions, UVs, COLOR_0), fill the small mouth-corner hole."""
import numpy as np

from .geom import KD, boundary_loops, components, unit, weld_key

LUM = np.array([0.2126, 0.7152, 0.0722])


def sphere_fit(P):
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    s = np.linalg.lstsq(A, b, rcond=None)[0]; c = s[:3]
    return c, float(np.sqrt(s[3] + c @ c))


class Shell:
    """SRC body arrays plus the cut. Vertex ids are SRC buffer ids throughout."""

    def __init__(self, src):
        self.src = src
        P = src.pos
        self.wk = weld_key(P, 1e-6)
        T = src.idx0
        self.T = T
        comp = components(self.wk.max() + 1, self.wk[T].tolist())
        cw = comp[self.wk]
        ids, cnt = np.unique(cw, return_counts=True)
        self.shell_comp = ids[np.argmax(cnt)]
        self.is_shell = cw == self.shell_comp
        # eyeballs: the two small components
        self.eye = {}
        for cid in ids[np.argsort(-cnt)][1:3]:
            m = cw == cid
            side = 'L' if P[m, 0].mean() > 0 else 'R'
            self.eye[side] = np.nonzero(m)[0]
        # ball centre and radius (shell, face and limbs excluded)
        sel = self.is_shell & (P[:, 1] > 0.45) & ~((P[:, 2] > 0.3) & (P[:, 1] < 1.25) & (P[:, 1] > 0.6))
        sel &= ~((np.abs(P[:, 0]) > 0.5) & (P[:, 1] < 1.0))
        self.C, self.r = sphere_fit(P[sel])

    def local_radius(self, u, exclude_mask, ang=0.22):
        """Ball radius along direction u from C, from shell vertices within `ang` rad of u."""
        P = self.src.pos
        d = P - self.C; r = np.linalg.norm(d, axis=1); du = d / r[:, None]
        m = self.is_shell & ~exclude_mask & (du @ u > np.cos(ang))
        w = np.maximum(0, du[m] @ u - np.cos(ang))
        return float((r[m] * w).sum() / w.sum())

    def cut(self, sockets, mouth_lum=0.1, mouth_zmax=0.578):
        """sockets: list of dicts with 'u' (unit direction from C) and 'ang' (angular radius) —
        every shell triangle with a vertex inside is removed, and whatever is cut off with it.
        Returns kept triangle array and per-socket boundary loops."""
        src = self.src; P = src.pos; T = self.T
        d = P - self.C; du = d / np.linalg.norm(d, axis=1)[:, None]
        inside = np.zeros(len(P), bool)
        for sk in sockets:
            # elliptical cap: vertical and horizontal angular radii in the socket's tangent frame
            u = sk['u']; e1 = sk['e_up']; e2 = unit(np.cross(u, e1))
            a1 = du @ e1; a2 = du @ e2; a0 = du @ u
            th1 = np.arctan2(a1, a0); th2 = np.arctan2(a2, a0)
            m = (a0 > 0) & ((th1 / sk['ang_up']) ** 2 + (th2 / sk['ang_side']) ** 2 < 1.0)
            if 'ang_down' in sk:
                th1n = np.where(th1 < 0, th1 / sk['ang_down'], th1 / sk['ang_up'])
                m = (a0 > 0) & (th1n ** 2 + (th2 / sk['ang_side']) ** 2 < 1.0)
            inside |= m
        lum = src.col @ LUM
        dark = (lum < mouth_lum) & (P[:, 2] < mouth_zmax) & (np.abs(P[:, 0] - 0.004) < 0.105) & (P[:, 1] > 0.68) & (P[:, 1] < 0.85)
        # the folded inner-lip wedge: darkish triangles inside the lip line whose surface turns
        # away from the front (the outer lips face +Z); opened, its crumples show as shards
        tl = lum[T].mean(1); tn = src.nrm[T].mean(1); tn = tn / np.maximum(np.linalg.norm(tn, axis=1), 1e-9)[:, None]
        tc = P[T].mean(1)
        wedge = (tl < 0.35) & (tn[:, 2] < 0.45) & (np.abs(tc[:, 0] - 0.004) < 0.125) & (tc[:, 1] > 0.70) & (tc[:, 1] < 0.82) & (tc[:, 2] < 0.576)
        self.wedge_dropped = int((wedge & ~dark[T].any(1)).sum())
        drop = inside[T].any(1) | dark[T].any(1) | wedge
        drop = self.smooth_cut(T, drop, inside)
        keepT = T[~drop]
        # drop everything no longer connected to the ball (old arms, legs)
        wk = self.wk
        comp = components(wk.max() + 1, wk[keepT].tolist())
        top = wk[np.argmax(P[:, 1] * self.is_shell)]          # the ball's top vertex
        ball = comp[top]
        eyes = np.concatenate([self.eye['L'], self.eye['R']])
        eyecomps = set(comp[wk[eyes]].tolist())
        keep_comp = keepT_comp = comp[wk[keepT[:, 0]]]
        keepT = keepT[(keepT_comp == ball) | np.isin(keepT_comp, list(eyecomps))]
        self.keepT = keepT
        return keepT

    def smooth_cut(self, T, drop, inside, rounds=4):
        """Round off the socket cut: drop kept triangles that poke into a hole (two edges on
        its rim) and keep dropped ones that notch into the rim, so the boundary loop is smooth."""
        wk = self.wk; TW = wk[T]
        from collections import defaultdict
        e2t = defaultdict(list)
        for i, t in enumerate(TW):
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                e2t[(min(a, b), max(a, b))].append(i)
        E = [[(min(t[0], t[1]), max(t[0], t[1])), (min(t[1], t[2]), max(t[1], t[2])), (min(t[2], t[0]), max(t[2], t[0]))] for t in TW]
        near = np.zeros(len(T), bool)
        for _ in range(rounds):
            changed = 0
            for i in range(len(T)):
                # count edges whose other triangle has the opposite state
                opp = 0
                for e in E[i]:
                    for j in e2t[e]:
                        if j != i and drop[j] != drop[i]:
                            opp += 1
                if opp >= 2:
                    drop[i] = not drop[i]; changed += 1
            if not changed:
                break
        return drop

    def holes(self, keepT):
        """Boundary loops of the kept shell (welded), as SRC buffer-id loops with positions."""
        wk = self.wk; P = self.src.pos
        rep = np.zeros(wk.max() + 1, int); rep[wk[::-1]] = np.arange(len(wk))[::-1]
        loops = boundary_loops(wk[keepT].tolist())
        out = []
        for lp in loops:
            ids = rep[np.array(lp)]
            out.append(dict(w=np.array(lp), ids=ids, P=P[ids], c=P[ids].mean(0), n=len(lp)))
        return out


def make_star_shaped(shell, keepT, centre, axis, e1, pick, iters=30):
    """Drop kept triangles at the rim of one hole until the rim's angle around `axis` only
    increases (a star-shaped rim zips to a round ring without folds). `pick(holes)` picks the hole."""
    axis = unit(axis); e2 = np.cross(axis, e1)
    wk = shell.wk
    for _ in range(iters):
        h = pick(shell.holes(keepT))
        d = h['P'] - h['P'].mean(0)
        a = np.unwrap(np.arctan2(d @ e2, d @ e1))
        sgn = 1 if a[-1] > a[0] else -1
        step = np.diff(np.append(a, a[0] + sgn * 2 * np.pi)) * sgn
        bad = np.nonzero(step < 1e-4)[0]
        if not len(bad):
            break
        badw = set(h['w'][bad].tolist()) | set(h['w'][(bad + 1) % len(a)].tolist())
        TW = wk[keepT]
        hit = np.isin(TW, list(badw)).any(1)
        # only triangles on the rim (with an edge on the hole)
        rimw = set(h['w'].tolist())
        onrim = np.array([sum(v in rimw for v in t) >= 2 for t in TW])
        keepT = keepT[~(hit & onrim)]
    return keepT

