"""Fold detection on posed skin (blend_qa's fold gates and contact_target's clean test)."""
import numpy as np


def folds(X, T, tri_mask, cos_max=-0.5):
    """Triangles under tri_mask that meet an edge-neighbour turned more than acos(cos_max) from
    them (120 deg by default): skin folded over on itself. A fillet, a crease or a tuck turns far
    less; only a fold that doubles the skin back makes a near-180 deg edge. Reference-free: it
    needs no rest normal carried by the bones (blend_qa's M3 compares with that, and at a full
    raise the carried normal itself points into the body in the crease). Returns a bool mask."""
    from .geom import weld_key
    wk = weld_key(X, 1e-9)
    TW = wk[T]
    idx = np.nonzero(tri_mask)[0]
    n = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    E = np.r_[TW[idx][:, [0, 1]], TW[idx][:, [1, 2]], TW[idx][:, [2, 0]]]
    owner = np.r_[idx, idx, idx]
    key = np.sort(E, 1)
    # every triangle on those edges (in the whole mesh)
    Eall = np.r_[TW[:, [0, 1]], TW[:, [1, 2]], TW[:, [2, 0]]]
    oall = np.r_[np.arange(len(T)), np.arange(len(T)), np.arange(len(T))]
    kall = np.sort(Eall, 1)
    order = np.lexsort((kall[:, 1], kall[:, 0]))
    ks = kall[order]; os_ = oall[order]
    lo = np.searchsorted(ks[:, 0] * (wk.max() + 1) + ks[:, 1], key[:, 0] * (wk.max() + 1) + key[:, 1], 'left')
    hi = np.searchsorted(ks[:, 0] * (wk.max() + 1) + ks[:, 1], key[:, 0] * (wk.max() + 1) + key[:, 1], 'right')
    bad = np.zeros(len(T), bool)
    for i in range(len(key)):
        a = owner[i]
        for j in os_[lo[i]:hi[i]]:
            if j != a and float(n[a] @ n[j]) < cos_max:
                bad[a] = True
    return bad
