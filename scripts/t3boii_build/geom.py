"""Mesh helpers in numpy: Catmull-Clark, normals, loops, nearest neighbours, small vector maths."""
import collections

import numpy as np


def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n == 0, 1, n)


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smootherstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * t * (t * (t * 6 - 15) + 10)


def rot_axis(axis, ang):
    """Rotation matrix about a unit axis by ang radians (right-handed)."""
    a = unit(axis); x, y, z = a
    c, s = np.cos(ang), np.sin(ang); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def rot_between(a, b):
    a = unit(a); b = unit(b)
    v = np.cross(a, b); c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-12:
        if c > 0:
            return np.eye(3)
        p = unit(np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0]))
        return rot_axis(p, np.pi)
    return rot_axis(v, np.arctan2(np.linalg.norm(v), c))


# ---------------------------------------------------------------- nearest neighbours
class KD:
    """Nearest neighbour over points: scipy when present, else mathutils (inside Blender)."""

    def __init__(self, pts):
        self.pts = np.asarray(pts, float)
        try:
            from scipy.spatial import cKDTree
            self.t = cKDTree(self.pts); self.kind = 'scipy'
        except ImportError:
            from mathutils.kdtree import KDTree
            t = KDTree(len(self.pts))
            for i, p in enumerate(self.pts):
                t.insert(p, i)
            t.balance(); self.t = t; self.kind = 'mu'

    # picklable (a built model can be cached): the tree is rebuilt from the points
    def __getstate__(self):
        return {'pts': self.pts}

    def __setstate__(self, st):
        self.__init__(st['pts'])

    def query(self, q, k=1):
        q = np.atleast_2d(np.asarray(q, float))
        if self.kind == 'scipy':
            d, i = self.t.query(q, k=k)
            return d, i
        if k == 1:
            out = [self.t.find(p) for p in q]
            return np.array([o[2] for o in out]), np.array([o[1] for o in out])
        D = np.zeros((len(q), k)); I = np.zeros((len(q), k), int)
        for r, p in enumerate(q):
            res = self.t.find_n(p, k)
            for c, (co, idx, dist) in enumerate(res):
                D[r, c] = dist; I[r, c] = idx
        return D, I

    def ball(self, p, r):
        if self.kind == 'scipy':
            return np.array(self.t.query_ball_point(p, r), int)
        return np.array([i for (_, i, _) in self.t.find_range(p, r)], int)


def closest_on_triangles(p, a, b, c):
    """Closest points on triangles (a, b, c) to points p, all (..., 3) broadcast (Ericson 5.1.5)."""
    ab = b - a; ac = c - a; ap = p - a
    d1 = (ab * ap).sum(-1); d2 = (ac * ap).sum(-1)
    bp = p - b; d3 = (ab * bp).sum(-1); d4 = (ac * bp).sum(-1)
    cp = p - c; d5 = (ab * cp).sum(-1); d6 = (ac * cp).sum(-1)
    vc = d1 * d4 - d3 * d2; vb = d5 * d2 - d1 * d6; va = d3 * d6 - d5 * d4
    den = va + vb + vc
    den = np.where(np.abs(den) < 1e-30, 1e-30, den)
    v = vb / den; w = vc / den
    out = a + ab * v[..., None] + ac * w[..., None]                       # inside the face
    sel = lambda m, q: np.where(m[..., None], q, out)
    t = np.clip(d1 / np.where(np.abs(d1 - d3) < 1e-30, 1e-30, d1 - d3), 0, 1)
    out = sel((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + ab * t[..., None])          # edge ab
    t = np.clip(d2 / np.where(np.abs(d2 - d6) < 1e-30, 1e-30, d2 - d6), 0, 1)
    out = sel((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + ac * t[..., None])          # edge ac
    t = np.clip((d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) < 1e-30, 1e-30, (d4 - d3) + (d5 - d6)), 0, 1)
    out = sel((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), b + (c - b) * t[..., None])   # edge bc
    out = sel((d1 <= 0) & (d2 <= 0), a)
    out = sel((d3 >= 0) & (d4 <= d3), b)
    out = sel((d6 >= 0) & (d5 <= d6), c)
    return out


class MeshProbe:
    """Closest point on a triangle mesh (P, T): the triangles round each query's K nearest
    vertices are tested exactly. Signed distance: + on the side the triangle's normal faces."""

    K = 10

    def __init__(self, P, T):
        self.P = np.asarray(P, float); self.T = np.asarray(T)
        vid = np.unique(self.T)
        self.vid = vid
        self.kd = KD(self.P[vid])
        inc = [[] for _ in range(len(self.P))]
        for ti, t in enumerate(self.T):
            for v in t:
                inc[v].append(ti)
        k = max(len(inc[v]) for v in vid)
        self.inc = -np.ones((len(self.P), k), int)
        for v in vid:
            self.inc[v, :len(inc[v])] = inc[v]
        fn = np.cross(self.P[self.T[:, 1]] - self.P[self.T[:, 0]], self.P[self.T[:, 2]] - self.P[self.T[:, 0]])
        self.fn = fn / np.maximum(np.linalg.norm(fn, axis=1), 1e-30)[:, None]

    def closest(self, Q):
        Q = np.atleast_2d(np.asarray(Q, float))
        _, i = self.kd.query(Q, k=self.K)
        i = np.asarray(i).reshape(len(Q), -1)
        cand = self.inc[self.vid[i]].reshape(len(Q), -1)
        ok = cand >= 0
        ti = np.where(ok, cand, 0)
        tri = self.T[ti]
        X = closest_on_triangles(Q[:, None, :], self.P[tri[..., 0]], self.P[tri[..., 1]], self.P[tri[..., 2]])
        d = np.linalg.norm(X - Q[:, None, :], axis=-1)
        d = np.where(ok, d, np.inf)
        k = d.argmin(1); r = np.arange(len(Q))
        Xc = X[r, k]; t = ti[r, k]
        sgn = np.sign(((Q - Xc) * self.fn[t]).sum(1))
        return Xc, d[r, k] * np.where(sgn == 0, 1, sgn), t


# ---------------------------------------------------------------- topology
def edges_of(faces):
    E = []
    for f in faces:
        n = len(f)
        for i in range(n):
            a, b = f[i], f[(i + 1) % n]
            E.append((min(a, b), max(a, b)))
    return E


def boundary_loops(faces):
    """Ordered boundary loops (vertex index lists), following face winding."""
    cnt = collections.Counter(edges_of(faces))
    nxt = {}
    pinched = set()
    for f in faces:
        n = len(f)
        for i in range(n):
            a, b = f[i], f[(i + 1) % n]
            if cnt[(min(a, b), max(a, b))] == 1:
                if a in nxt:
                    pinched.add(a)                 # a bowtie: two boundary edges leave one vertex
                nxt[a] = b
    loops = []; seen = set()
    for s in list(nxt):
        if s in seen:
            continue
        loop = [s]; seen.add(s); v = nxt[s]
        while v != s and v not in seen:          # a pinched boundary must not walk forever
            loop.append(v); seen.add(v); v = nxt[v]
        loops.append(loop)
    boundary_loops.pinched = pinched
    return loops


def components(n, faces):
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for f in faces:
        r = find(f[0])
        for v in f[1:]:
            rv = find(v)
            if rv != r:
                parent[rv] = r
    return np.array([find(i) for i in range(n)])


def vertex_neighbors(n, faces):
    nb = [set() for _ in range(n)]
    for f in faces:
        k = len(f)
        for i in range(k):
            a, b = f[i], f[(i + 1) % k]
            nb[a].add(b); nb[b].add(a)
    return [np.array(sorted(s), int) for s in nb]


def triangulate(faces):
    T = []
    for f in faces:
        for i in range(1, len(f) - 1):
            T.append((f[0], f[i], f[i + 1]))
    return np.array(T, np.int64).reshape(-1, 3)


def vertex_normals(V, T, weld_key=None):
    """Area-weighted vertex normals. weld_key (n,) groups coincident vertices so seams share a normal."""
    V = np.asarray(V, float)
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    if weld_key is None:
        weld_key = np.arange(len(V))
    m = weld_key.max() + 1
    acc = np.zeros((m, 3))
    for c in range(3):
        np.add.at(acc, weld_key[T[:, c]], fn)
    return unit(acc[weld_key])


def weld_key(V, tol=1e-6):
    k = np.round(np.asarray(V) / tol).astype(np.int64)
    _, inv = np.unique(k, axis=0, return_inverse=True)
    return inv.ravel()


# ---------------------------------------------------------------- Catmull-Clark
def catmull_clark(V, faces, levels=1, crease_boundary=True):
    """Catmull-Clark on polygons; V may carry extra columns (they subdivide like positions).
    Boundaries follow the cubic B-spline rule. Returns (V, quads)."""
    V = np.asarray(V, float)
    F = [list(f) for f in faces]
    for _ in range(levels):
        V, F = _cc_once(V, F)
    return V, F


def _cc_once(V, F):
    nv = len(V)
    edge_id = {}; edges = []; edge_faces = []
    for fi, f in enumerate(F):
        k = len(f)
        for i in range(k):
            a, b = f[i], f[(i + 1) % k]
            key = (min(a, b), max(a, b))
            if key not in edge_id:
                edge_id[key] = len(edges); edges.append(key); edge_faces.append([])
            edge_faces[edge_id[key]].append(fi)
    fp = np.array([V[f].mean(0) for f in F])
    E = np.array(edges)
    ep = np.zeros((len(edges), V.shape[1]))
    is_b = np.array([len(fs) == 1 for fs in edge_faces])
    for ei, (a, b) in enumerate(edges):
        fs = edge_faces[ei]
        if len(fs) == 1:
            ep[ei] = (V[a] + V[b]) / 2
        else:
            ep[ei] = (V[a] + V[b] + fp[fs].sum(0)) / (2 + len(fs))
    # vertex points
    v_faces = [[] for _ in range(nv)]
    for fi, f in enumerate(F):
        for v in f:
            v_faces[v].append(fi)
    v_edges = [[] for _ in range(nv)]
    for ei, (a, b) in enumerate(edges):
        v_edges[a].append(ei); v_edges[b].append(ei)
    newV = np.zeros_like(V)
    for v in range(nv):
        es = v_edges[v]
        if not es:
            newV[v] = V[v]; continue
        bes = [e for e in es if is_b[e]]
        if bes:
            if len(bes) == 2:
                o = [E[e][0] if E[e][1] == v else E[e][1] for e in bes]
                newV[v] = 0.75 * V[v] + 0.125 * (V[o[0]] + V[o[1]])
            else:
                newV[v] = V[v]
            continue
        n = len(es)
        Fa = fp[v_faces[v]].mean(0)
        R = np.mean([(V[E[e][0]] + V[E[e][1]]) / 2 for e in es], 0)
        newV[v] = (Fa + 2 * R + (n - 3) * V[v]) / n
    out = np.concatenate([newV, ep, fp])
    eoff = nv; foff = nv + len(edges)
    NF = []
    for fi, f in enumerate(F):
        k = len(f)
        for i in range(k):
            a = f[i]; b = f[(i + 1) % k]; p = f[(i - 1) % k]
            e_ab = edge_id[(min(a, b), max(a, b))]; e_pa = edge_id[(min(p, a), max(p, a))]
            NF.append([a, eoff + e_ab, foff + fi, eoff + e_pa])
    return out, NF


# ---------------------------------------------------------------- loops
def zipper(A, B, PA, PB):
    """Triangulate the band between two closed loops A and B (index lists, same orientation,
    roughly aligned starts). PA/PB are their positions. Returns triangles [(i,j,k)] that keep
    A's winding (A is traversed forward, B is the other rim)."""
    na, nb = len(A), len(B)
    # align B's start to A[0]
    s = int(np.argmin(np.linalg.norm(PB - PA[0], axis=1)))
    B = list(B[s:]) + list(B[:s]); PB = np.concatenate([PB[s:], PB[:s]])
    ia = ib = 0; tris = []
    while ia < na or ib < nb:
        a0 = A[ia % na]; b0 = B[ib % nb]
        if ia >= na:
            adv_a = False
        elif ib >= nb:
            adv_a = True
        else:
            da = np.linalg.norm(PA[(ia + 1) % na] - PB[ib % nb])
            db = np.linalg.norm(PB[(ib + 1) % nb] - PA[ia % na])
            adv_a = da < db
        if adv_a:
            a1 = A[(ia + 1) % na]; tris.append((a0, a1, b0)); ia += 1
        else:
            b1 = B[(ib + 1) % nb]; tris.append((a0, b1, b0)); ib += 1
    return tris


def resample_loop(P, n, start=None):
    """Resample a closed polyline to n points evenly by arc length."""
    P = np.asarray(P, float)
    Q = np.concatenate([P, P[:1]])
    seg = np.linalg.norm(np.diff(Q, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    t = np.linspace(0, L, n, endpoint=False) + (0 if start is None else start)
    t = np.mod(t, L)
    out = np.zeros((n, P.shape[1]))
    for c in range(P.shape[1]):
        out[:, c] = np.interp(t, s, Q[:, c])
    return out


def bezier(p0, p1, p2, p3, t):
    t = np.asarray(t, float)[..., None]
    u = 1 - t
    return u ** 3 * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t ** 3 * p3
