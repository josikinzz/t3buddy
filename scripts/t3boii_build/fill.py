"""Fill a hole in SRC's skin the way the skin round it is made: triangles about as big as their
neighbours, lifted onto the surface the hole's ring describes, textured from the atlas island the
ring's own triangles use (the images stay byte-identical; only UVs are chosen).

SRC has one such hole, in his back at (0.35, 1.03, -0.53). SRC "repaired" it with a separate
untextured primitive (`Repaired_back_skin`, 12 triangles), four of them folded back over the others,
which left see-through slivers and two non-manifold edges. The rebuild fills it in the skin itself.
"""
import numpy as np

from .geom import unit

UV_TOL = 0.0008          # a ring copy whose UV is this close to the island's map is shared, not copied
MAP_TOL = 0.0008         # the map's worst residual on the ring copies it is fitted to (about 5 mm of skin)
TX_TOL = 3.0             # the fill's texels lie in the ring's own range, this much wider (sRGB 0-255)
TX_SEARCH, TX_STEP = 0.06, 0.002   # the UV offsets tried for a clean patch of the island


def plane_frame(P):
    c = P.mean(0)
    n = np.zeros(3)
    for i in range(len(P)):
        n += np.cross(P[i] - c, P[(i + 1) % len(P)] - c)
    n = unit(n)
    u = unit(P[0] - c - ((P[0] - c) @ n) * n)
    return c, u, np.cross(n, u), n


def _area2(Q, a, b, c):
    return (Q[b, 0] - Q[a, 0]) * (Q[c, 1] - Q[a, 1]) - (Q[c, 0] - Q[a, 0]) * (Q[b, 1] - Q[a, 1])


def _min_angle(Q, t):
    ang = []
    for k in range(3):
        a, b, c = Q[t[k]], Q[t[(k + 1) % 3]], Q[t[(k + 2) % 3]]
        u, v = b - a, c - a
        ang.append(np.arccos(np.clip(u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-15), -1, 1)))
    return min(ang)


def ear_clip_best(Q):
    """Ear clipping of a simple CCW polygon (2D), taking the fattest ear each time."""
    idx = list(range(len(Q))); out = []
    while len(idx) > 3:
        best = None
        for k in range(len(idx)):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            if _area2(Q, a, b, c) <= 0:
                continue
            if any(_area2(Q, a, b, o) > 0 and _area2(Q, b, c, o) > 0 and _area2(Q, c, a, o) > 0
                   for o in idx if o not in (a, b, c)):
                continue
            q = _min_angle(Q, (a, b, c))
            if best is None or q > best[0]:
                best = (q, k, (a, b, c))
        if best is None:
            raise ValueError('ear clipping failed: the hole is not a simple polygon in its plane')
        out.append(best[2]); idx.pop(best[1])
    out.append(tuple(idx))
    return [list(t) for t in out]


def _in_circle(Q, a, b, c, d):
    m = np.array([[Q[a, 0] - Q[d, 0], Q[a, 1] - Q[d, 1], (Q[a] - Q[d]) @ (Q[a] - Q[d])],
                  [Q[b, 0] - Q[d, 0], Q[b, 1] - Q[d, 1], (Q[b] - Q[d]) @ (Q[b] - Q[d])],
                  [Q[c, 0] - Q[d, 0], Q[c, 1] - Q[d, 1], (Q[c] - Q[d]) @ (Q[c] - Q[d])]])
    return np.linalg.det(m) > 1e-14


def lawson(Q, T, nb):
    """Delaunay edge flips; edges between two boundary vertices that are consecutive on the
    boundary (nb: number of boundary vertices, 0..nb-1 in order) never flip."""
    def is_boundary(a, b):
        return a < nb and b < nb and (abs(a - b) == 1 or abs(a - b) == nb - 1)
    for _ in range(200):
        flipped = False
        emap = {}
        for i, t in enumerate(T):
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                emap.setdefault((min(a, b), max(a, b)), []).append((i, k))
        for (a, b), own in emap.items():
            if len(own) != 2 or is_boundary(a, b):
                continue
            (i, ki), (j, kj) = own
            c = T[i][(ki + 2) % 3]; d = T[j][(kj + 2) % 3]
            p, q = T[i][ki], T[i][(ki + 1) % 3]
            if not _in_circle(Q, p, q, c, d):
                continue
            # the flipped pair must stay convex (both new triangles CCW)
            if _area2(Q, c, p, d) <= 0 or _area2(Q, d, q, c) <= 0:
                continue
            T[i] = [c, p, d]; T[j] = [d, q, c]
            flipped = True
            break
        if not flipped:
            return T
    return T


def is_simple(Q):
    """Whether a closed 2D polygon's edges cross nowhere."""
    n = len(Q)
    d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            p1, p2, p3, p4 = Q[i], Q[(i + 1) % n], Q[j], Q[(j + 1) % n]
            if d(p1, p2, p3) * d(p1, p2, p4) < 0 and d(p3, p4, p1) * d(p3, p4, p2) < 0:
                return False
    return True


def loop_2d(P_loop):
    c, u, v, n = plane_frame(P_loop)
    return np.stack([(P_loop - c) @ u, (P_loop - c) @ v], 1)


def widen_hole(T_buf, wk, pos, find_loop, pinch=0.012, rounds=6):
    """SRC's back hole pinches to a waist 3 mm across where its two sides twist past each other
    (no plane sees it as a simple polygon). Drop SRC's triangles round the two closest
    non-neighbouring rim points until the rim is simple and nowhere narrower than `pinch`.
    find_loop(kept triangles) -> the hole's welded loop. Returns the kept-triangle mask."""
    keep = np.ones(len(T_buf), bool)
    TW = wk[T_buf]
    rep = np.zeros(wk.max() + 1, int); rep[wk[::-1]] = np.arange(len(wk))[::-1]
    for _ in range(rounds):
        lp = find_loop(T_buf[keep])
        Q = loop_2d(pos[rep[np.array(lp)]])
        n = len(lp)
        d = np.linalg.norm(Q[:, None] - Q[None], axis=2) + np.eye(n) * 9
        for k in range(n):
            d[k, (k + 1) % n] = d[(k + 1) % n, k] = 9
        i, j = np.unravel_index(d.argmin(), d.shape)
        if d[i, j] > pinch and is_simple(Q):
            return keep
        keep &= ~np.isin(TW, [lp[i], lp[j]]).any(1)
    raise ValueError('the back hole did not open up to a simple rim')


def _circum(Q, t):
    a, b, c = Q[t[0]], Q[t[1]], Q[t[2]]
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    ux = ((a @ a) * (b[1] - c[1]) + (b @ b) * (c[1] - a[1]) + (c @ c) * (a[1] - b[1])) / d
    uy = ((a @ a) * (c[0] - b[0]) + (b @ b) * (a[0] - c[0]) + (c @ c) * (b[0] - a[0])) / d
    o = np.array([ux, uy])
    return o, float(np.linalg.norm(a - o))


def delaunay(Q):
    """Bowyer-Watson over 2D points (a few dozen): CCW triangles."""
    lo, hi = Q.min(0), Q.max(0); span = float((hi - lo).max()) * 20; mid = 0.5 * (lo + hi)
    X = np.vstack([Q, mid + [-span, -span], mid + [span, -span], mid + [0, span]])
    n = len(Q)
    tris = [(n, n + 1, n + 2)]
    for p in range(n):
        bad = [t for t in tris if np.linalg.norm(X[p] - _circum(X, t)[0]) < _circum(X, t)[1]]
        edges = {}
        for t in bad:
            for k in range(3):
                e = (t[k], t[(k + 1) % 3])
                key = tuple(sorted(e))
                edges[key] = None if key in edges else e
        tris = [t for t in tris if t not in bad]
        for e in edges.values():
            if e is not None:
                tris.append((e[0], e[1], p))
    T = [list(t) for t in tris if max(t) < n]
    return [t if _area2(Q, *t) > 0 else [t[0], t[2], t[1]] for t in T]


def _inside(Q, nb, p):
    c = False
    for i in range(nb):
        a, b = Q[i], Q[(i + 1) % nb]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            c = not c
    return c


def triangulate_hole(P_loop, h):
    """Triangulate a hole bounded by P_loop (3D, ordered, simple in its plane) with triangles of
    edge about h: inner points on a triangular grid of spacing h at least 0.6 h inside the rim,
    Delaunay over rim and inner points, the triangles outside the rim dropped, the inner points
    relaxed. Returns (Q all 2D points, T, frame), the rim points first in loop order."""
    c, u, v, n = plane_frame(P_loop)
    Q = np.stack([(P_loop - c) @ u, (P_loop - c) @ v], 1)
    nb = len(Q)
    if sum(_area2(Q, 0, i, i + 1) for i in range(1, nb - 1)) < 0:     # the loop CCW in the frame
        v, n = -v, -n
        Q[:, 1] *= -1
    assert is_simple(Q), 'the hole is not a simple polygon in its plane'
    lo, hi = Q.min(0), Q.max(0)
    pts = []
    for r, y in enumerate(np.arange(lo[1], hi[1] + h, h * np.sqrt(3) / 2)):
        for x in np.arange(lo[0] + (0.5 * h if r % 2 else 0), hi[0] + h, h):
            p = np.array([x, y])
            if not _inside(Q, nb, p):
                continue
            dmin = min(np.linalg.norm(np.cross(np.append(Q[(i + 1) % nb] - Q[i], 0), np.append(p - Q[i], 0)))
                       / max(np.linalg.norm(Q[(i + 1) % nb] - Q[i]), 1e-12)
                       if 0 <= (p - Q[i]) @ (Q[(i + 1) % nb] - Q[i]) <= (Q[(i + 1) % nb] - Q[i]) @ (Q[(i + 1) % nb] - Q[i])
                       else min(np.linalg.norm(p - Q[i]), np.linalg.norm(p - Q[(i + 1) % nb])) for i in range(nb))
            if dmin > 0.6 * h:
                pts.append(p)
    if not pts:
        pts = [Q.mean(0)]
    Q = np.vstack([Q, pts])
    T = [t for t in delaunay(Q) if _inside(Q, nb, Q[t].mean(0))]
    rim = {(i, (i + 1) % nb) for i in range(nb)}
    have = {(t[k], t[(k + 1) % 3]) for t in T for k in range(3)}
    assert rim <= have, 'the triangulation misses rim edges'
    T = lawson(Q, T, nb)
    inner = np.arange(nb, len(Q))
    for _ in range(30):
        nbrs = {i: set() for i in inner}
        for t in T:
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if a in nbrs: nbrs[a].add(b)
                if b in nbrs: nbrs[b].add(a)
        Qn = Q.copy()
        for i in inner:
            Qn[i] = 0.5 * Q[i] + 0.5 * Q[list(nbrs[i])].mean(0)
        if all(_area2(Qn, *t) > 0 for t in T):
            Q = Qn
        T = lawson(Q, T, nb)
    assert all(_area2(Q, *t) > 0 for t in T), 'the fill folds'
    return Q, np.array(T, np.int64), (c, u, v, n)


def lift(Q, frame, ring_P):
    """3D points over the fill's 2D points: a quadratic height field fitted to the ring's skin."""
    c, u, v, n = frame
    d = ring_P - c
    x, y, z = d @ u, d @ v, d @ n
    A = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], 1)
    coef = np.linalg.lstsq(A, z, rcond=None)[0]
    X, Yy = Q[:, 0], Q[:, 1]
    H = np.stack([np.ones_like(X), X, Yy, X * X, X * Yy, Yy * Yy], 1) @ coef
    res = A @ coef - z
    return c + np.outer(X, u) + np.outer(Yy, v) + np.outer(H, n), float(np.abs(res).max())


def edge_copies(T_buf, wk, loop_w):
    """For each loop edge (k, k+1), the buffer copies its one bordering triangle uses for both ends."""
    TW = wk[T_buf]
    own = {}
    for i, t in enumerate(TW):
        for k in range(3):
            a, b = int(t[k]), int(t[(k + 1) % 3])
            own.setdefault((min(a, b), max(a, b)), []).append((i, k))
    out = []
    n = len(loop_w)
    for k in range(n):
        a, b = int(loop_w[k]), int(loop_w[(k + 1) % n])
        o = own[(min(a, b), max(a, b))]
        assert len(o) == 1, 'loop edge with %d triangles' % len(o)
        i, kk = o[0]
        ba, bb = T_buf[i][kk], T_buf[i][(kk + 1) % 3]
        if wk[ba] != a:
            ba, bb = bb, ba
        out.append((int(ba), int(bb)))
    return out


def island_map(P2, uv, w=None):
    """Affine map from the fill's 2D plane to UV, least squares."""
    A = np.c_[P2, np.ones(len(P2))]
    M = np.linalg.lstsq(A, uv, rcond=None)[0]
    res = np.linalg.norm(A @ M - uv, axis=1)
    return M, float(res.max())


def texels(img, uv):
    px = np.clip((np.atleast_2d(uv).astype(float) * img.shape[1]).astype(int), 0, img.shape[1] - 1)
    py = np.clip((np.atleast_2d(uv)[:, 1].astype(float) * img.shape[0]).astype(int), 0, img.shape[0] - 1)
    return img[py, px[:, 0]]


def sample_tris(uv, T, k=12):
    """Barycentric sample points inside each UV triangle."""
    out = []
    for a in range(k + 1):
        for b in range(k + 1 - a):
            l = np.array([a, b, k - a - b], float) / k
            out.append(l)
    L = np.array(out)
    return np.concatenate([L @ uv[t] for t in T])
