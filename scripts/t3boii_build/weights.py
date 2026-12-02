"""Skin weights by region (RIG_CONTRACT §2.4). Each function returns a list of
(bone_name, weight_array) pairs; `pack` turns them into the 4-influence JOINTS/WEIGHTS."""
import numpy as np

from .geom import smootherstep, smoothstep

R_C = 0.16


def body_mix(y):
    """Head / Chest / Spine / Hips down the ball."""
    y = np.asarray(y, float)
    head = np.where(y >= 0.62, 1.0, np.where(y >= 0.50, (y - 0.50) / 0.12, 0.0))
    spine = np.where((y < 0.62) & (y >= 0.50), 1 - head, np.where((y < 0.50) & (y >= 0.42), (y - 0.42) / 0.08, 0.0))
    hips = np.where(y < 0.50, np.where(y >= 0.42, 1 - spine, 1.0), 0.0)
    chest = np.where((y < 0.62) & (y > 0.58), 0.25 * (0.62 - y) / 0.04,
                     np.where((y <= 0.58) & (y > 0.50), 0.25 * (y - 0.50) / 0.08, 0.0))
    # take the chest share from head and spine in proportion
    rest = head + spine
    f = np.where(rest > 0, (rest - chest) / np.where(rest > 0, rest, 1), 0)
    return [('Head', head * f), ('Spine', spine * f), ('Chest', chest), ('Hips', hips)]


def chain_param(P, pts):
    """Arc-length parameter of each point's closest point on the polyline pts (extends past
    both ends along the end segments). Returns s, distance, and the knot arc lengths."""
    pts = np.asarray(pts, float)
    seg = np.diff(pts, axis=0); L = np.linalg.norm(seg, axis=1)
    knots = np.concatenate([[0], np.cumsum(L)])
    best_d = np.full(len(P), np.inf); best_s = np.zeros(len(P))
    for i in range(len(seg)):
        d = seg[i] / L[i]
        t = (P - pts[i]) @ d
        lo = -np.inf if i == 0 else 0.0
        hi = np.inf if i == len(seg) - 1 else L[i]
        tc = np.clip(t, lo, hi)
        q = pts[i] + tc[:, None] * d
        dist = np.linalg.norm(P - q, axis=1)
        m = dist < best_d
        best_d[m] = dist[m]; best_s[m] = knots[i] + tc[m]
    return best_s, best_d, knots


def chain_blend(s, knots, bones, half, parent=None, centre_shift=None):
    """Partition of unity along a chain. Transition at knot i (i>=1 between bones[i-1] and
    bones[i]; i=0 between parent and bones[0]) by smoothstep over +-half[i]."""
    n = len(bones)
    cs = centre_shift or [0.0] * (n + 1)
    step = []
    for i in range(n):
        c = knots[i] + cs[i]
        if i == 0 and parent is None:
            step.append(np.ones_like(s))
        else:
            step.append(smoothstep(c - half[i], c + half[i], s))
    out = []
    if parent is not None:
        out.append((parent, 1 - step[0]))
    for i in range(n):
        w = step[i] - (step[i + 1] if i + 1 < n else 0)
        out.append((bones[i], np.clip(w, 0, 1)))
    return out


def combine(groups):
    """Sum a list of (bone, w) lists into a dict."""
    acc = {}
    for b, w in groups:
        acc[b] = acc.get(b, 0) + w
    return acc


def pack(n, contrib, bone_index, max_inf=4, min_w=0.01):
    """contrib: dict bone -> (n,) weights. Keep the 4 largest, drop < min_w, renormalise."""
    names = list(contrib)
    W = np.stack([np.broadcast_to(np.asarray(contrib[b], float), (n,)) for b in names], 1)
    order = np.argsort(-W, 1)[:, :max_inf]
    top = np.take_along_axis(W, order, 1)
    top[top < min_w] = 0
    s = top.sum(1, keepdims=True)
    assert (s > 0).all(), 'vertex with no weight'
    top = top / s
    # second pass: dropping may leave a tiny weight under min_w after renormalising; fine
    J = np.array([[bone_index[names[k]] for k in row] for row in order], np.uint16)
    J[top == 0] = 0
    return J, top.astype(np.float32)
