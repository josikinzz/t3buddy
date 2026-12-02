"""A small polygon-cage builder: rings, bridges, face extrusion along a path, interpolating
Catmull-Clark (the cage is solved so the subdivided surface passes through the designed points)."""
import numpy as np

from .geom import catmull_clark, rot_between, unit


class Cage:
    def __init__(self, nlabels):
        self.V = []          # designed surface points
        self.L = []          # one-hot part labels
        self.F = []
        self.nl = nlabels

    def add(self, p, label):
        self.V.append(np.asarray(p, float))
        lab = np.zeros(self.nl); lab[label] = 1.0
        self.L.append(lab)
        return len(self.V) - 1

    def ring(self, pts, label):
        return [self.add(p, label) for p in pts]

    def bridge(self, A, B):
        """Quads between rings A and B of equal length (B is further along)."""
        n = len(A)
        for k in range(n):
            self.F.append([A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]])

    def cap(self, ring, reverse=False):
        f = list(ring)
        self.F.append(f[::-1] if reverse else f)

    def extrude_path(self, base, centers, dirs, scales, label, base_frame):
        """Extrude the face `base` (vertex ids) through rings centred at `centers` with
        directions `dirs`. Each ring is the base face's corner offsets, scaled per axis of
        base_frame (u, v, normal) by scales[j] = (su, sv), and rotated by the minimal-twist
        transport from the base normal to dirs[j]. Returns the list of rings (last is the tip)."""
        P = np.array([self.V[i] for i in base])
        c0 = P.mean(0)
        u, v, nrm = base_frame
        off = P - c0
        ou = off @ u; ov = off @ v
        rings = [list(base)]
        R = np.eye(3); prev = nrm
        for c, d, (su, sv) in zip(centers, dirs, scales):
            R = rot_between(prev, d) @ R; prev = unit(d)
            pts = c + (np.outer(ou * su, R @ u) + np.outer(ov * sv, R @ v))
            r = self.ring(pts, label)
            self.bridge(rings[-1], r)
            rings.append(r)
        return rings

    def arrays(self):
        return np.array(self.V), np.array(self.L), [list(f) for f in self.F]


def solve_interpolating(V, L, F, levels=2, iters=12, damp=0.9, fixed=None, free_labels=None):
    """Find control points whose Catmull-Clark subdivision puts each original vertex on its
    designed point. Returns (subdivided positions, subdivided labels, quads, control cage)."""
    target = np.asarray(V, float)
    C = target.copy()
    n = len(C)
    for _ in range(iters):
        S, _ = catmull_clark(C, F, levels)
        err = target - S[:n]
        if fixed is not None:
            err[fixed] = 0
        if free_labels is not None:
            err[np.asarray(L)[:, free_labels].sum(1) > 0.5] = 0
        C = C + damp * err
    S, Q = catmull_clark(np.concatenate([C, L], 1), F, levels)
    return S[:, :3], S[:, 3:], Q, C


def orient_outward(V, Q):
    """Flip all faces if the closed-ish surface has negative signed volume."""
    V = np.asarray(V)
    vol = 0.0
    for f in Q:
        for i in range(1, len(f) - 1):
            vol += np.dot(V[f[0]], np.cross(V[f[i]], V[f[i + 1]]))
    if vol < 0:
        return [list(reversed(f)) for f in Q], True
    return Q, False
