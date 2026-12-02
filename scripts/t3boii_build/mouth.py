"""The dark void behind the lips: two smooth lip-roll rings of skin inside SRC's cut rim, then a
pocket welded to the inner one.

SRC's rim follows triangle edges where the lip texture turns dark, so it zigzags (most at the
corners, where the lower lip's dark pockets notch it 1-2 cm down). `LipRoll` turns the skin in
past it: two rings, each inside every rim point of its lip (so no notch or tooth shows), the upper
and lower lips meeting at the corners, stepping back 3 and 8 mm. The pocket hangs from the inner
ring, so what the eye sees at the lip line is that ring's smooth curve.

Every rim point owns one column of the pocket. Its angle comes from where it sits on its lip
(upper lip 0..pi, lower lip 0..-pi, from the +X corner to the -X corner), so the upper lip's
columns go up and the lower lip's go down without crossing, however jagged SRC's cut rim is.
Each column first steps straight back behind its rim point (a throat hidden behind the lips), then
joins an explicit pocket profile, wide at the front and closing at the back pole."""
import numpy as np

from .geom import smoothstep, weld_key

# pocket profile behind the lips: (z, half-width, half-height, share of the profile vs the rim)
PROFILE = (
    (0.552, 0.112, 0.026, 0.15),
    (0.540, 0.116, 0.046, 0.45),
    (0.525, 0.117, 0.060, 0.80),
    (0.507, 0.114, 0.069, 1.0),
    (0.488, 0.106, 0.071, 1.0),
    (0.468, 0.093, 0.066, 1.0),
    (0.450, 0.074, 0.054, 1.0),
    (0.436, 0.050, 0.038, 1.0),
    (0.426, 0.025, 0.019, 1.0),
)
POLE_Z = 0.421
# how much of the rim's own morph each ring carries (ring 0 is the rim: all of it)
FOLLOW = (1.0, 1.0, 0.85, 0.6, 0.4, 0.24, 0.13, 0.06, 0.02, 0.0)


def lip_angles(rim):
    """Angle per rim point: 0 at the +X corner, pi at the -X corner, + along the upper lip."""
    n = len(rim)
    x = rim[:, 0]
    # corners: extreme x after a light smoothing along the loop (the corner pockets zigzag)
    xs = np.convolve(np.r_[x[-3:], x, x[:3]], np.ones(7) / 7, mode='valid')
    iR = int(np.argmax(xs)); iL = int(np.argmin(xs))
    seg = np.linalg.norm(np.roll(rim, -1, 0) - rim, axis=1)

    def arc(a, b):
        idx = [a]; L = [0.0]
        i = a
        while i != b:
            L.append(L[-1] + seg[i]); i = (i + 1) % n; idx.append(i)
        return np.array(idx), np.array(L) / L[-1]
    A, fa = arc(iR, iL)
    B, fb = arc(iL, iR)
    upA = rim[A, 1].mean() > rim[B, 1].mean()
    phi = np.zeros(n)
    if upA:
        phi[A] = np.pi * fa; phi[B] = -np.pi * (1 - fb)
    else:
        phi[A] = -np.pi * fa; phi[B] = np.pi * (1 - fb)
    phi[iR] = 0.0
    phi[iL] = np.pi
    return phi


# lip roll rings: (back from the rim, m; toward the mouth's mid-line, m; delta smoothing sigma, m)
LIP_ROLL = ((0.003, 0.0006, 0.003), (0.008, 0.0016, 0.005))   # third value unused


def loop_kernel(P, sigma):
    """Row-normalised Gaussian along a closed loop's arc length: a linear smoother, so a ring
    made with it carries any morph of the loop exactly the same way."""
    seg = np.linalg.norm(np.roll(P, -1, 0) - P, axis=1)
    s = np.r_[0, np.cumsum(seg)[:-1]]; L = seg.sum()
    d = np.abs(s[:, None] - s[None, :]); d = np.minimum(d, L - d)
    K = np.exp(-0.5 * (d / sigma) ** 2)
    return K / K.sum(1, keepdims=True)


RIM_SMOOTH = (0.003, 2)      # sigma (m) and passes of the rim's own smoothing along the loop
BAND = 0.006                 # SRC skin within this of the rim follows the rim's move, fading out


def smooth_rim(P_all, rim_ids, rim):
    """Re-topologise the inner lip line: SRC's rim vertices move onto a smoothed copy of their loop
    (its depth zigzags +-3 mm, which a rotating lip turns into a sawtooth), and the skin within
    BAND of the rim follows, fading out, so no triangle folds. Returns (new positions of all
    points, moved mask)."""
    Rs = rim.copy()
    K = loop_kernel(rim, RIM_SMOOTH[0])
    for _ in range(RIM_SMOOTH[1]):
        Rs = K @ Rs
    # the corners fold back on themselves (a few points recessed 4-6 mm into a pocket): smooth
    # them harder, fading to nothing 15 mm along the lips
    phi = lip_angles(rim)
    corner = np.exp(-0.5 * (np.minimum(np.abs(phi), np.pi - np.abs(phi)) / 0.12) ** 2)
    K2 = loop_kernel(rim, 0.005)
    for _ in range(4):
        Rs = Rs + corner[:, None] * (K2 @ Rs - Rs)
    d_rim = Rs - rim
    D = np.linalg.norm(P_all[:, None, :] - rim[None, :, :], axis=2)     # (n, rim)
    near = D.min(1) < BAND
    out = P_all.copy()
    if near.any():
        Dn = D[near]
        w = np.exp(-0.5 * (Dn / 0.002) ** 2)
        w /= w.sum(1, keepdims=True)
        t = np.clip(Dn.min(1) / BAND, 0, 1)
        f = 1 - t * t * (3 - 2 * t)
        out[near] = P_all[near] + f[:, None] * (w @ d_rim)
    # every copy of a rim point (UV seams) lands exactly where the rim point does
    exact = D.min(1) < 1e-7
    out[exact] = Rs[D[exact].argmin(1)]
    out[rim_ids] = Rs
    return out, near


CORNER_RELAX = (0.010, 0.024, 80)   # full within 10 mm of a corner, none past 24 mm; passes


def relax_corners(P, T, D, corners, r_in=CORNER_RELAX[0], r_out=CORNER_RELAX[1], passes=CORNER_RELAX[2]):
    """A mouth morph's deltas D (n, 3) made harmonic over the skin (P, T) around the corners.
    SRC's corners are a crease folded 4-6 mm into the face; its Mouth_Open lifts the upper side and
    drops the lower one, which tears the crease open into a sharp-walled notch. Relaxed, each
    corner moves as one piece, its upper and lower skin meeting halfway, and the change fades out
    by r_out. Copies of one point (UV seams) are welded, so they keep moving together."""
    key = weld_key(P)
    nk = key.max() + 1
    cnt = np.bincount(key, minlength=nk).astype(float)[:, None]
    Dw = np.zeros((nk, 3)); np.add.at(Dw, key, D); Dw /= cnt
    Pw = np.zeros((nk, 3)); np.add.at(Pw, key, P); Pw /= cnt
    E = key[np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]]
    E = E[E[:, 0] != E[:, 1]]
    E = np.unique(np.sort(E, 1), axis=0); E = np.r_[E, E[:, ::-1]]
    deg = np.bincount(E[:, 0], minlength=nk).astype(float)
    dist = np.min([np.linalg.norm(Pw - c, axis=1) for c in corners], axis=0)
    w = (1 - smoothstep(r_in, r_out, dist)) * (deg > 0)
    w = w[:, None]
    for _ in range(passes):
        avg = np.zeros((nk, 3)); np.add.at(avg, E[:, 0], Dw[E[:, 1]])
        avg /= np.maximum(deg, 1)[:, None]
        Dw = Dw + w * (avg - Dw)
    out = D.copy()
    moved = w[key, 0] > 0
    out[moved] = Dw[key[moved]]
    return out


SEAL = (0.040, 0.025, 0.055)   # taper length along the lips; full within, none past this of a corner


def seal_corners(P, D, corners, taper=SEAL[0], r_in=SEAL[1], r_out=SEAL[2]):
    """An opening morph's deltas D (n, 3) with each corner sealed: a soft closed commissure.
    SRC's corners are a crease diving 2-4 cm back into the face; Mouth_Open lifts its upper wall
    and drops its lower one, so the open mouth ends in a tall notch whose pale walls (and the lip
    roll filling it) face the camera. Sealed, every point near a corner blends toward the corner's
    own move, fully at the corner and not at all `taper` along the lips toward the middle, so the
    opening narrows to the corner like a lens and the crease stays shut. Rest is untouched: only
    the morph's deltas change."""
    D = D.copy()
    cx = 0.5 * sum(c[0] for c in corners)
    for c in corners:
        sg = np.sign(c[0] - cx)
        near = np.linalg.norm(P - c, axis=1) < 0.003
        dc = D[near].mean(0)
        s = sg * (c[0] - P[:, 0])                     # along the lips from the corner, toward the middle
        h = 1 - smoothstep(r_in, r_out, np.linalg.norm(P - c, axis=1))
        w = h * (1 - smoothstep(0.0, taper, s))
        D += w[:, None] * (dc - D)
    return D


NOTCH_FILL = (0.008, 0.012, 12, 0.004, 0.010)
# smoothing sigma along a lip, reach into the skin, passes; the opened line's own smoothing in x and
# depth (sigma), none within this of a corner (the seal owns the corners)


def fill_notches(P, D, rim, up, sigma=NOTCH_FILL[0], reach=NOTCH_FILL[1], passes=NOTCH_FILL[2],
                 sigma_xz=NOTCH_FILL[3], corner_r=NOTCH_FILL[4]):
    """An opening morph's deltas D with the opened rim's notches filled. SRC's lower lip dips
    1-2 cm into pockets near the corners and zigzags in x and depth; closed, the upper lip covers
    it, but opened, the pocket's walls (and the lip roll spanning them) face the camera as pale
    faceted flaps. Each lip's opened line is lifted (the lower lip) or dropped (the upper lip)
    onto a smooth curve that only ever closes the gap, its x and depth smoothed along the lip, and
    the skin within `reach` of the rim follows, fading out. Rest is untouched."""
    D = D.copy()
    dist = np.linalg.norm(P[:, None, :] - rim[None, :, :], axis=2)       # (n, rim)
    at = dist.argmin(1); dmin = dist.min(1)
    on = dmin < 1e-7
    # the rim's own opened positions (every copy of a rim point carries the same delta)
    dr = np.zeros_like(rim)
    for i in range(len(rim)):
        dr[i] = D[on & (at == i)].mean(0)
    Y = rim + dr
    K = loop_kernel(rim, sigma)
    Kxz = loop_kernel(rim, sigma_xz)
    to_corner = np.min([np.linalg.norm(rim - rim[j], axis=1) for j in (rim[:, 0].argmin(), rim[:, 0].argmax())], axis=0)
    keep = smoothstep(corner_r, 2 * corner_r, to_corner)
    corr = np.zeros_like(rim)
    for lip, sg in ((up, -1.0), (~up, 1.0)):
        Kl = np.where(lip[None, :] & lip[:, None], K, 0.0)
        Kl /= np.maximum(Kl.sum(1, keepdims=True), 1e-12)
        y = Y[:, 1].copy()
        t = y.copy()
        for _ in range(passes):
            s = Kl @ t
            t = np.maximum(y, s) if sg > 0 else np.minimum(y, s)
        corr[lip, 1] = (t - y)[lip]
        Kz = np.where(lip[None, :] & lip[:, None], Kxz, 0.0)
        Kz /= np.maximum(Kz.sum(1, keepdims=True), 1e-12)
        for a in (0, 2):
            corr[lip, a] = (keep * (Kz @ Y[:, a] - Y[:, a]))[lip]
    near = dmin < reach
    w = np.exp(-0.5 * (dist[near] / 0.003) ** 2); w /= w.sum(1, keepdims=True)
    f = 1 - smoothstep(0.0, reach, dmin[near])
    D[near] += f[:, None] * (w @ corr)
    D[on] = dr[at[on]] + corr[at[on]]
    return D


class LipRoll:
    """The two lip-roll rings for a rim. Their shape is made from the rim the same way in every
    state (rest, Mouth_Open, Smile), and a morph's ring delta is the difference of those shapes,
    so the open mouth's lip line is as smooth as the closed one's."""

    def __init__(self, rim):
        self.rim = np.asarray(rim, float)
        self.n = len(self.rim)
        self.phi = lip_angles(self.rim)
        self.up = np.sin(self.phi) > 0
        self.Ks = loop_kernel(self.rim, 0.004)
        self.Ky = loop_kernel(self.rim, 0.008)
        self.rings = self.shape(self.rim)

    def shape(self, rim, w=0.012, wz=0.006):
        """Ring positions for rim positions `rim` (same points, any state)."""
        up = self.up; n = self.n
        S = self.Ks @ rim
        # each ring point keeps its own rim point's x, made monotone along its lip so no band quad
        # folds over; points only ever move toward the middle (the corners zigzag, and a point
        # pushed outward past its corner would fold its band over the next)
        x = 0.85 * rim[:, 0] + 0.15 * S[:, 0]
        cx = 0.5 * (rim[:, 0].max() + rim[:, 0].min())
        for lip in (up, ~up):
            idx = np.nonzero(lip)[0]
            idx = idx[np.argsort(self.phi[idx])]
            # along the lip in phi order; flip so x rises from the -X corner to the +X corner
            if lip is up:
                idx = idx[::-1]
            xs = x[idx]
            half = xs > cx
            # -X half: running max from the -X corner; +X half: running min back from the +X corner
            a = np.maximum.accumulate(np.where(half, -np.inf, xs))
            b = np.minimum.accumulate(np.where(half, xs, np.inf)[::-1])[::-1]
            x[idx] = np.where(half, b, a)

        def envelope(y):
            """Each lip's curve pushed inside every rim point of that lip within +-w in x."""
            out = y.copy()
            for i in range(n):
                same = (up == up[i]) & (np.abs(rim[:, 0] - x[i]) < w)
                if same.any():
                    out[i] = min(out[i], rim[same, 1].min()) if up[i] else max(out[i], rim[same, 1].max())
            return out
        # alternate a wide smoothing with the envelope: a smooth curve that stays inside
        y = envelope(S[:, 1])
        for _ in range(10):
            y = envelope(self.Ky @ y)
        # the lips meet at the corners: where the upper curve would dip under the lower one, both
        # take their mid-line
        gx = np.linspace(x.min(), x.max(), 400)

        def curve(sel):
            o = np.argsort(x[sel]); return np.interp(gx, x[sel][o], y[sel][o])
        U, Lo = curve(up), curve(~up)
        mid = 0.5 * (U + Lo)
        cross = U < Lo
        U[cross] = Lo[cross] = mid[cross]
        y = np.where(up, np.interp(x, gx, U), np.interp(x, gx, Lo))
        m_i = np.interp(x, gx, mid)
        # depth: behind every rim point of the same lip nearby, smoothly
        near = (np.abs(rim[:, 0][None, :] - x[:, None]) < wz) & (up[None, :] == up[:, None])
        zmin = np.where(near.any(1), np.where(near, rim[:, 2][None, :], np.inf).min(1), rim[:, 2])
        z0 = self.Ks @ np.minimum(self.Ks @ rim[:, 2], zmin)
        cx = 0.5 * (rim[:, 0].max() + rim[:, 0].min())
        out = []
        for back, inward, _ in LIP_ROLL:
            yy = np.where(up, np.maximum(y - inward, m_i), np.minimum(y + inward, m_i))
            xx = cx + (x - cx) * (1 - inward / 0.13)
            out.append(np.c_[xx, yy, z0 - back])
        return out

    def deltas(self, rim_delta, w=0.012, wz=0.006):
        """Each ring's morph delta: its shape on the morphed rim (inside every rim point of the
        same lip within +-w in x, behind every one within +-wz) less its rest shape."""
        return [b - a for a, b in zip(self.rings, self.shape(self.rim + rim_delta, w, wz))]


class Void:
    def __init__(self, rim_pos):
        self.rim = np.asarray(rim_pos, float)
        rim = self.rim
        n = len(rim)
        self.n = n
        self.phi = lip_angles(rim)
        cx = 0.5 * (rim[:, 0].max() + rim[:, 0].min())
        cy = rim[:, 1].mean()
        self.c = np.array([cx, cy, 0.49])
        rings = [rim.copy()]
        S = [np.zeros(n)]
        zprev = rim[:, 2].copy()
        for j, (z, A, B, a) in enumerate(PROFILE):
            E = np.c_[cx + A * np.cos(self.phi), cy + B * np.sin(self.phi), np.full(n, z)]
            zz = np.minimum(z, zprev - (0.007 if j == 0 else 0.004))   # every column keeps going back
            P = (1 - a) * np.c_[rim[:, :2], zz] + a * np.c_[E[:, :2], zz]
            rings.append(P); S.append(np.full(n, (j + 1) / (len(PROFILE) + 1)))
            zprev = zz
        self.ring_pos = np.stack(rings)                        # (R, n, 3), ring 0 = rim
        self.ring_s = np.stack(S)
        self.pole = np.array([cx, cy, POLE_Z])

    def mesh(self):
        """Vertices (rim ring first) and triangles facing into the pocket."""
        R, n, _ = self.ring_pos.shape
        V = np.concatenate([self.ring_pos.reshape(-1, 3), self.pole[None]])
        s = np.concatenate([self.ring_s.ravel(), [1.0]])
        k = np.concatenate([np.tile(np.arange(n), R), [-1]])
        r = np.concatenate([np.repeat(np.arange(R), n), [R]])
        T = []
        for rr in range(R - 1):
            for i in range(n):
                a = rr * n + i; b = rr * n + (i + 1) % n; c = (rr + 1) * n + (i + 1) % n; d = (rr + 1) * n + i
                T += [(a, b, c), (a, c, d)]
        p = len(V) - 1
        for i in range(n):
            T.append(((R - 1) * n + i, (R - 1) * n + (i + 1) % n, p))
        T = np.array(T)
        # orient: normals toward the pocket's middle (seen from the front through the lips)
        fc = V[T].mean(1)
        fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        inward = ((self.c - fc) * fn).sum(1)
        if (inward < 0).sum() > (inward > 0).sum():
            T = T[:, [0, 2, 1]]
        self.V, self.T, self.s, self.k, self.r = V, T, s, k, r
        return V, T

    def follow(self, rim_delta):
        """Deltas for the pocket from the rim's deltas: each column carries its rim point's
        delta, fading with depth; the rim follows exactly, the pole stays."""
        w = np.array(FOLLOW + (0.0,) * 8)[self.r]
        kk = np.where(self.k < 0, 0, self.k)
        out = rim_delta[kk] * w[:, None]
        out[self.k < 0] = 0
        out[self.r == 0] = rim_delta
        return out

    def morph(self, rim_delta, kind=None):
        out = self.follow(rim_delta)
        if kind == 'Mouth_Open':
            # the lower lip's columns open the pocket downward with it (no lip-seam shelf):
            # the lower half of the pocket carries a share of the drop well past the throat
            low = np.sin(self.phi) < 0
            kk = np.where(self.k < 0, 0, self.k)
            extra = np.where((self.k >= 0) & low[kk] & (self.r > 0), 0.35 * np.clip(1 - self.r / 8, 0, 1), 0)
            drop = np.minimum(rim_delta[kk, 1], 0)
            out[:, 1] += extra * drop * (1 - np.array(FOLLOW + (0.0,) * 8)[self.r])
        return out
