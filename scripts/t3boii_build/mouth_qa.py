"""The mouth's ink, measured on albedo (SRC's atlas x COLOR_0, no lighting), z-buffered in numpy.

`ink_checks` gives two gates (blend_qa.GATES):
- at rest, front and each corner front and 3/4: pixels whose albedo is paler than SRC's own at the
  same pixel (sRGB luminance, by more than PALE_DELTA). SRC's lips end in dark ink; a pale fleck
  or flap in the line or the corner pockets shows up here;
- at rest and under every face morph and opening combination, front and corners: the brightest
  visible pixel of the lip roll (the skin turning in behind the lips) as linear luminance. Jelly
  paints anything over 0.02 (`paint = smoothstep(0.02, 0.25, luminance)`), so the roll stays under
  it and reads as the void."""
import numpy as np

from .geom import unit

LUM = np.array([0.2126, 0.7152, 0.0722])
PALE_DELTA = 0.06
_ATLAS = {}


def _atlas(m):
    if 'a' not in _ATLAS:
        from .build import decode_jpeg
        _ATLAS['a'] = decode_jpeg(next(i['bytes'] for i in m.src.images if i['name'] == 'Image_0'))
    return _ATLAS['a']


def _lin(c255):
    c = np.asarray(c255, float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(lin):
    lin = np.maximum(lin, 0)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)


def albedo_raster(m, X, T, uv, col, part, c, view, half, N=300, void_X=None, void_T=None):
    """Orthographic z-buffer seen along -view, a window 2*half wide round c. Returns (part id per
    pixel, -1 empty and 99 the void; linear albedo per pixel)."""
    f = unit(np.asarray(view, float)); r = unit(np.cross((0, 1, 0), f)); u = np.cross(f, r)
    nT = len(T)
    if void_X is not None:
        X = np.concatenate([X, void_X]); T = np.concatenate([T, void_T + len(X) - len(void_X)])
    Y = X - c
    sx = (Y @ r / half * 0.5 + 0.5) * N; sy = (0.5 - Y @ u / half * 0.5) * N; dz = Y @ f
    sel = np.nonzero((np.abs(Y[T] @ r) < half * 1.3).any(1) & (np.abs(Y[T] @ u) < half * 1.3).any(1) & (np.abs(dz[T]) < 0.3).all(1))[0]
    zb = np.full((N, N), -np.inf); tid = -np.ones((N, N), int); bary = np.zeros((N, N, 3))
    for ti in sel:
        a, b, cc = T[ti]
        xa, xb, xc = sx[[a, b, cc]]; ya, yb, yc = sy[[a, b, cc]]
        x0, x1 = int(max(min(xa, xb, xc), 0)), int(min(max(xa, xb, xc) + 1, N))
        y0, y1 = int(max(min(ya, yb, yc), 0)), int(min(max(ya, yb, yc) + 1, N))
        den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if x1 <= x0 or y1 <= y0 or abs(den) < 1e-14:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        l1 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / den
        l2 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / den
        l3 = 1 - l1 - l2
        z = l1 * dz[a] + l2 * dz[b] + l3 * dz[cc]
        sub = zb[y0:y1, x0:x1]
        w = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9) & (z > sub)
        sub[w] = z[w]
        tid[y0:y1, x0:x1][w] = ti
        bary[y0:y1, x0:x1][w] = np.stack([l1[w], l2[w], l3[w]], 1)
    pid = -np.ones((N, N), int); alb = np.zeros((N, N, 3))
    ok = tid >= 0
    t = tid[ok]; bw = bary[ok]
    isvoid = t >= nT
    out = np.zeros((len(t), 3))
    tri = T[t[~isvoid]]
    uvp = (uv[tri] * bw[~isvoid][..., None]).sum(1)
    px = np.clip((uvp * 2048).astype(int), 0, 2047)
    A = _atlas(m)
    out[~isvoid] = _lin(A[px[:, 1], px[:, 0]]) * (col[tri] * bw[~isvoid][..., None]).sum(1)
    out[isvoid] = 0.0
    alb[ok] = out
    pid[ok] = np.where(isvoid, 99, part[np.minimum(t, nT - 1)])
    return pid, alb


def _views(m, Pp):
    iR = int(m.rim_P[:, 0].argmin()); iL = int(m.rim_P[:, 0].argmax())
    c = np.array([0.0, 0.765, 0.6])
    return (('front', (0, 0, 1), 0.13, c),
            ('-X front', (0, 0, 1), 0.035, Pp[m.lip_copy[iR]]), ('+X front', (0, 0, 1), 0.035, Pp[m.lip_copy[iL]]),
            ('-X 3/4', (-0.6, 0.15, 0.785), 0.035, Pp[m.lip_copy[iR]]), ('+X 3/4', (0.6, 0.15, 0.785), 0.035, Pp[m.lip_copy[iL]]))


COMBOS = {'rest': {}, 'open': {'Mouth_Open': 1}, 'Smile': {'Smile': 1}, 'Frown': {'Frown': 1}, 'Pucker': {'Pucker': 1},
          'Smirk_L': {'Smirk_L': 1}, 'Smirk_R': {'Smirk_R': 1}, 'open+Smile': {'Mouth_Open': 1, 'Smile': 1},
          'open+Pucker': {'Mouth_Open': 1, 'Pucker': 1}, 'open+Frown': {'Mouth_Open': 1, 'Frown': 1},
          'open+Smirk_L': {'Mouth_Open': 1, 'Smirk_L': 1}}


def ink_checks(m, poser):
    roll = np.zeros(len(m.V['pB']), int)
    for ids in [m.lip_copy] + list(m.lip_ids):
        roll[ids] = 1
    part = roll[m.T].max(1)                     # 1: a lip roll triangle
    src = m.src
    out = {'pale_vs_src_rest_px': {}, 'roll_max_lum': {}}
    for name, keys in COMBOS.items():
        p = poser.finish(poser.base()); p['keys'].update(keys)
        Pp, M, Vp, Wp = poser.evaluate(p)
        worst = 0.0
        for vn, view, half, c in _views(m, Pp):
            pid, alb = albedo_raster(m, Pp, m.T, m.V['uv'], m.V['col'], part, c, view, half, void_X=Vp, void_T=m.void_T)
            on = pid == 1
            if on.any():
                worst = max(worst, float((alb[on] @ LUM).max()))
            if name == 'rest':
                ps, als = albedo_raster(m, src.pos.astype(float), src.idx0, src.uv.astype(float), src.col.astype(float),
                                        np.zeros(len(src.idx0), int), c, view, half)
                both = (pid >= 0) & (ps >= 0)
                d = _srgb(alb) @ LUM - _srgb(als) @ LUM
                out['pale_vs_src_rest_px'][vn] = int((both & (d > PALE_DELTA)).sum())
        out['roll_max_lum'][name] = round(worst, 5)
    return out
