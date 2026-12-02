"""Face morphs baked from the old vertex-shader lip formula (RIG_CONTRACT §3.2), and rays."""
import numpy as np


def ss(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ray_hit(V, T, origin, direction):
    """First hit (t, triangle index) of a ray against triangles (Moller-Trumbore, vectorised)."""
    o = np.asarray(origin, float); d = np.asarray(direction, float)
    v0 = V[T[:, 0]]; e1 = V[T[:, 1]] - v0; e2 = V[T[:, 2]] - v0
    p = np.cross(d, e2); det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = o - v0
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    v = (q @ d) * inv
    t = (e2 * q).sum(1) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
    if not hit.any():
        return None, None
    i = np.nonzero(hit)[0][np.argmin(t[hit])]
    return float(t[i]), int(i)


def face_morphs(V, M):
    """Frown, Pucker, Smirk_L, Smirk_R deltas for positions V given the mouth rest point M."""
    f = V - M
    m = 1 - ss(0.35, 1.0, np.linalg.norm(np.stack([f[:, 0] / 0.26, f[:, 1] / 0.14, f[:, 2] / 0.30], 1), axis=1))
    z = np.zeros(len(V))
    out = {}
    out['Pucker'] = np.stack([-0.68 * f[:, 0], -0.05 * f[:, 1], np.full(len(V), 0.07)], 1) * m[:, None]
    for name, sx in (('Smirk_L', 1), ('Smirk_R', -1)):
        x = sx * f[:, 0]
        dy = 0.07 * ss(-0.02, 0.14, x) - 0.02 * ss(0.02, -0.14, x)
        out[name] = np.stack([z, dy, z], 1) * m[:, None]
    out['Frown'] = np.stack([z, -(0.055 * ss(0.02, 0.15, np.abs(f[:, 0])) - 0.012), z], 1) * m[:, None]
    return out
