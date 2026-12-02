"""Arms with five-fingered hands and legs with five-toed feet, modelled as cages in the SRC
pose (his arms hanging, his relaxed curl) and subdivided twice.

Every number here is a design target in metres, glTF axes, from GEOMETRY_AUDIT.md §4, §6, §7.
The side sign s is +1 for _L (+X) and -1 for _R. The returned joints are the skeleton's
SRC-pose joint positions for that limb (rig.py rotates the arm into BIND).
"""
import numpy as np

from .cage import Cage, solve_interpolating
from .geom import rot_axis, smoothstep, unit

ARM_LABELS = ['arm', 'palm', 'thumb', 'index', 'middle', 'ring', 'pinky']
LEG_LABELS = ['leg', 'foot', 'toe1', 'toe2', 'toe3', 'toe4', 'toe5']
FINGERS = ['index', 'middle', 'ring', 'pinky']
# where the upper arm's first three rings sit along shoulder -> elbow; the collar lofts from the
# ball into the first, so the further out it starts the gentler the shoulder's flare
ARM_TOP_U = (0.48, 0.66, 0.84)


def oval_ring(c, a_dir, b_dir, a, b, angles, a_off=None):
    """Points c + a cos(phi) a_dir + b sin(phi) b_dir; a_off lets one side extend further."""
    pts = []
    for ph in np.radians(angles):
        ca, sb = np.cos(ph), np.sin(ph)
        aa = a if (a_off is None or ca >= 0) else a_off
        pts.append(c + aa * ca * a_dir + b * sb * b_dir)
    return np.array(pts)


R10 = [18, 54, 90, 126, 162, 198, 234, 270, 306, 342]       # d0..d4, p4..p0
R12 = [15, 45, 75, 105, 135, 165, 195, 225, 255, 285, 315, 345]


def curl_chain(M, d0, bend_axis, lengths, angles):
    """Joint positions of a chain from M: first along d0 rotated by angles[0] about bend_axis,
    then each next segment turns by the next angle. Returns points [M, P1, P2, tip], dirs."""
    pts = [np.asarray(M, float)]; dirs = []
    d = unit(d0)
    for L, a in zip(lengths, angles):
        d = rot_axis(bend_axis, a) @ d
        dirs.append(d)
        pts.append(pts[-1] + L * d)
    return np.array(pts), dirs


def build_arm(s, J, E, W, hand, fit=None):
    """Arm tube from the shoulder socket to the wrist, then the hand. hand: dict of the hand
    frame and digit layout (see default_hand). fit(c, t, f, o, a_r, a_o, inner) may return the
    source's own section at a station: (centre, front half, out half)."""
    cg = Cage(len(ARM_LABELS))
    Z = np.array([0, 0, 1.0])

    def arm_frame(t):
        f = unit(Z - np.dot(Z, t) * t)          # front (radial)
        o = s * unit(np.cross(f, t))             # out (dorsal), +X for L
        return f, o

    # stations along J->E->W: (centre, tangent, front half, out half)
    tJE = unit(E - J); tEW = unit(W - E); tE = unit(tJE + tEW)
    st = []
    for u, a_r, a_o in zip(ARM_TOP_U, (0.080, 0.080, 0.078), (0.049, 0.051, 0.052)):
        st.append((J + u * (E - J), tJE, a_r, a_o))
    st.append((E, tE, 0.076, 0.051))
    out_dir = np.array([s, 0, 0.0])
    for v, a_r, a_o in ((0.15, 0.071, 0.049), (0.40, 0.062, 0.046), (0.65, 0.053, 0.042), (0.86, 0.0465, 0.0375)):
        st.append((E + v * (W - E) + 0.009 * np.sin(np.pi * v) * out_dir, tEW, a_r, a_o))
    rings = []
    for k, (c, t, a_r, a_o) in enumerate(st):
        f, o = arm_frame(t)
        if fit is not None:
            # the upper arm's inner side meets the ball and the slice just past the elbow still
            # cuts the bent upper arm, so only the lower forearm's inner side is measured
            got = fit(c, t, f, o, a_r, a_o, inner=k >= 5)
            if got is not None:
                c, a_r, a_o = got
        rings.append(cg.ring(oval_ring(c, f, o, a_r, a_o, R10), 0))
    for a, b in zip(rings, rings[1:]):
        cg.bridge(a, b)
    top = rings[0]

    # ---- hand frame: y toward the knuckles, r radial (thumb side, front), o dorsal (out)
    hy, hr, ho = hand['y'], hand['r'], hand['o']
    PL = hand['palm_len']
    # wrist ring, in the hand frame
    wr = cg.ring(oval_ring(W, hr, ho, 0.0475, 0.040, R10), 1)
    cg.bridge(rings[-1], wr)
    # palm rings: across (r) half-width, dorsal and palmar half-thickness, thenar shift
    palm = []
    for frac, half_w, t_d, t_p, then in ((0.33, 0.046, 0.034, 0.026, 0.012), (0.68, 0.044, 0.029, 0.022, 0.006)):
        c = W + frac * PL * hy + hand['palm_shift'] * frac
        pts = []
        for ph in np.radians(np.array(R10) - 14):
            x = np.cos(ph); y = np.sin(ph)
            tt = t_d if y >= 0 else t_p + then * max(0.0, x)
            pts.append(c + 1.10 * (half_w * x * hr + tt * y * ho))
        pts = np.array(pts)
        palm.append(cg.ring(pts, 1))
    cg.bridge(wr, palm[0]); cg.bridge(palm[0], palm[1])
    # knuckle ring: flat across the four finger bases
    K = W + PL * hy + hand['palm_shift']
    xs = hand['knuckle_x']                       # 5 boundaries, radial -> ulnar
    kd = []; kp = []
    for k, x in enumerate(xs):
        dy = hand['knuckle_drop'][k]
        kd.append(cg.add(K + 1.06 * x * hr + 0.021 * ho + dy * hy, 1))
        kp.append(cg.add(K + 1.06 * x * hr - 0.019 * ho + dy * hy, 1))
    kring = kd + kp[::-1]
    cg.bridge(palm[1], kring)

    joints = {}
    tips = {}
    # ---- fingers
    for i, name in enumerate(FINGERS):
        lab = ARM_LABELS.index(name)
        dg = hand['digits'][name]
        base = [kd[i], kd[i + 1], kp[i + 1], kp[i]]
        bc = np.mean([cg.V[b] for b in base], 0)
        M = bc - 0.006 * hy                          # knuckle joint just inside the knuckle loop
        pts, dirs = curl_chain(M, hy + dg.get('splay', 0) * hr, unit(np.cross(hy, -ho)), dg['len'], dg['curl'])
        joints[name] = pts
        L1, L2, L3 = dg['len']
        d1, d2, d3 = dirs
        bis = lambda a, b: unit(a + b)
        centers = [M + 0.45 * L1 * d1, M + 0.78 * L1 * d1, pts[1], pts[1] + 0.50 * L2 * d2, pts[2],
                   pts[2] + 0.50 * L3 * d3, pts[3] - 0.10 * L3 * d3]
        ds = [d1, d1, bis(d1, d2), d2, bis(d2, d3), d3, d3]
        # an oval section, wider than deep, narrowing from the knuckle to a rounded tip; the
        # cage's corner offsets come out about 7 % smaller after subdivision
        half_w = abs(xs[i] - xs[i + 1]) / 2
        half_h = 0.5 * (np.dot(cg.V[kd[i]] - cg.V[kp[i]], ho) + np.dot(cg.V[kd[i + 1]] - cg.V[kp[i + 1]], ho)) / 2
        rw, rt = dg['r'], dg['t']
        wid = [1.0, 0.97, 0.93, 0.89, 0.85, 0.80, 0.56]
        dep = [1.0, 0.96, 0.95, 0.90, 0.88, 0.80, 0.56]
        scales = [(rw * wid[j] / 0.93 / half_w, rt * dep[j] / 0.93 / half_h) for j in range(7)]
        rr = cg.extrude_path(base, centers, ds, scales, lab, (hr, ho, hy))
        cg.cap(rr[-1])
        tips[name] = pts[3]
    # ---- thumb, from the palmar-radial face of the palm between the two palm rings (the face
    # centred at 310 deg: in front of the palm plane, as SRC's thumb lies palmward of the hand)
    lab = ARM_LABELS.index('thumb')
    th = hand['thumb']
    base = [palm[1][9], palm[0][9], palm[0][8], palm[1][8]]
    cg.F = [f for f in cg.F if set(f) != set(base)]           # the thumb replaces that palm face
    P = np.array([cg.V[b] for b in base])
    bc = P.mean(0)
    n0 = unit(np.cross(P[1] - P[0], P[3] - P[0]))
    if np.dot(n0, hr - ho) < 0:
        n0 = -n0
    tdir0 = unit(th['dir'])
    C = bc + 0.004 * n0 + 0.006 * tdir0             # CMC joint just under the thenar face
    pts, dirs = curl_chain(C, tdir0, unit(np.cross(tdir0, -ho + 0.3 * hr)), th['len'], th['curl'])
    joints['thumb'] = pts
    L1, L2, L3 = th['len']; d1, d2, d3 = dirs
    # a first ring just off the palm, half-turned, so the thumb grows out of the thenar
    # the base face lies along the thumb, so the first ring is a heel tilted halfway between the
    # face normal and the thumb, its palm-side edge already past the face's distal edge
    centers = [bc + 0.007 * n0 + 0.012 * d1, C + 0.75 * L1 * d1, pts[1] + 0.15 * L2 * d2,
               pts[1] + 0.55 * L2 * d2, pts[2], pts[2] + 0.50 * L3 * d3, pts[3] - 0.10 * L3 * d3]
    ds = [unit(n0 + d1), d1, unit(d1 + d2), d2, unit(d2 + d3), d3, d3]
    # base frame of the side quad
    bu = unit(P[1] - P[0]); bv = unit(np.cross(n0, bu))
    off = P - bc
    hu = np.abs(off @ bu).max(); hv = np.abs(off @ bv).max()
    r = th['r']
    rad = [1.10, 1.0, 0.97, 0.95, 0.88, 0.62]
    scales = [(0.80, 0.80)] + [(r * rad[j] / 0.93 / hu, r * rad[j] / 0.93 / hv) for j in range(6)]
    rr = cg.extrude_path(base, centers, ds, scales, lab, (bu, bv, n0))
    cg.cap(rr[-1])
    tips['thumb'] = pts[3]
    return cg, top, joints, tips


def default_hand(s, W, E, mcp_target):
    """Hand frame and digit layout in the SRC relaxed pose."""
    hy = unit(mcp_target - W)
    o_out = np.array([s, 0, 0.0])
    ho = unit(o_out - np.dot(o_out, hy) * hy)        # dorsal = away from the body
    hr = unit(np.cross(hy, ho)) * 1.0
    if hr[2] < 0:
        hr = -hr                                     # radial = front (thumb side)
    palm_len = np.linalg.norm(mcp_target - W)
    # bind curl (MCP, PIP, DIP) keeps each phalanx within 19 deg of the hand (RIG_CONTRACT 6.2 #2);
    # the cupped palm and the hand's own tilt give the relaxed look
    R = np.radians
    digits = {
        'index':  dict(len=(0.029, 0.019, 0.016), curl=(R(6), R(7), R(5)), r=0.0094, t=0.0083, splay=-0.018),
        'middle': dict(len=(0.031, 0.021, 0.017), curl=(R(6), R(7), R(5)), r=0.0098, t=0.0086, splay=0.0),
        'ring':   dict(len=(0.029, 0.019, 0.016), curl=(R(7), R(7), R(4.5)), r=0.0093, t=0.0081, splay=0.015),
        'pinky':  dict(len=(0.024, 0.016, 0.014), curl=(R(7.5), R(7), R(4)), r=0.0082, t=0.0072, splay=0.035),
    }
    thumb = dict(dir=unit(0.90 * hy + 0.12 * hr - 0.30 * ho), len=(0.022, 0.020, 0.018),
                 curl=(0.0, R(6), R(8)), r=0.0122)
    return dict(y=hy, r=hr, o=ho, palm_len=palm_len, palm_shift=np.zeros(3),
                knuckle_x=[0.041, 0.0205, 0.0, -0.0195, -0.037],
                knuckle_drop=[0.0, 0.004, 0.0, -0.005, -0.013],
                digits=digits, thumb=thumb)


# ------------------------------------------------------------------------------- legs
def build_leg(s, H, K, A, foot):
    """Leg tube from the hip socket down to the ankle, then a bent loft into the foot and five toes.
    H hip joint, K knee, A ankle (SRC pose). foot: layout from default_foot."""
    cg = Cage(len(LEG_LABELS))
    med = np.array([-s, 0, 0.0])                      # medial
    fwd = np.array([0, 0, 1.0])
    down = np.array([0, -1.0, 0])
    xc = H[0]
    st = [((0.325, 0.068, 0.066)), (0.295, 0.061, 0.058), (0.255, 0.054, 0.052), (0.222, 0.051, 0.049),
          (0.192, 0.046, 0.044), (0.160, 0.042, 0.041), (0.125, 0.0385, 0.040)]
    rings = []
    for y, a_m, a_f in st:
        f = (y - A[1]) / (H[1] - A[1])
        c = A + f * (H - A); c[1] = y
        rings.append(cg.ring(oval_ring(c, med, fwd, a_m, a_f, R12), 0))
    for a, b in zip(rings, rings[1:]):
        cg.bridge(a, b)
    top = rings[0]
    # bent loft: rings rotate from facing down to facing forward; plantar side grows into the heel.
    # Each ring has its own centre x: SRC's foot toes out, its forefoot lies outboard of its heel
    rows = foot['rings']
    prev = rings[-1]
    for row in rows:
        ang, cy, cz, cx, half_w, top_h, bot_h = row[:7]
        a = np.radians(ang)
        dors = np.cos(a) * fwd - np.sin(a) * down     # = rotate fwd toward up
        # a ring may lean its dorsal half further forward than its plantar half (the heel ring:
        # its underside runs back into the heel, its top forward into the instep)
        at = np.radians(row[7]) if len(row) > 7 else a
        dtop = np.cos(at) * fwd - np.sin(at) * down
        c = np.array([cx, cy, cz])
        pts = []
        for ph in np.radians(R12):
            m = np.cos(ph); f = np.sin(ph)
            pts.append(c + half_w * m * med + (top_h * f * dtop if f >= 0 else bot_h * f * dors))
        r = cg.ring(np.array(pts), 1)
        cg.bridge(prev, r); prev = r
    # toe-base ring: flat across the five toes
    xs = foot['toe_x']                                # 6 boundaries, medial -> lateral (in x)
    zb = foot['toe_base_z']
    kd = []; kp = []
    for k, x in enumerate(xs):
        kd.append(cg.add(np.array([x, foot['toe_top'][k], zb[k]]), 1))
        kp.append(cg.add(np.array([x, foot['toe_bot'][k], zb[k]]), 1))
    kring = kd + kp[::-1]
    cg.bridge(prev, kring)
    joints = {}
    tips = {}
    for i in range(5):
        lab = 2 + i
        t = foot['toes'][i]
        base = [kd[i], kd[i + 1], kp[i + 1], kp[i]]
        bc = np.mean([cg.V[b] for b in base], 0)
        R0 = bc - np.array([0, 0, 0.008])             # toe root joint, inside the base loop
        tip = np.array(t['tip'])
        L = np.linalg.norm(tip - R0)
        d0 = unit(tip - R0 + np.array([0, 0.25 * L, 0]))
        # two segments bending down so the tip lands on t['tip']
        P1 = R0 + 0.55 * L * d0
        d1 = unit(P1 - R0); d2 = unit(tip - P1)
        joints['toe%d' % (i + 1)] = np.array([R0, P1, tip])
        w, h = t['w'] / 2, t['h'] / 2
        half_w = abs(xs[i] - xs[i + 1]) / 2
        half_h = (foot['toe_top'][i] - foot['toe_bot'][i] + foot['toe_top'][i + 1] - foot['toe_bot'][i + 1]) / 4
        cen = [R0 + 0.45 * (P1 - R0) + np.array([0, 0, 0.004]), P1, P1 + 0.55 * (tip - P1), tip - 0.06 * L * d2]
        ds = [d1, unit(d1 + d2), d2, d2]
        # the first ring fills the toe's slot (neighbours meet at a shallow web, no gap), then
        # each toe narrows to its own width and rounds off at the tip
        sz = [(1.0, 1.0), (0.97, 0.98), (0.93, 0.92), (0.66, 0.64)]
        scales = [(w * a / 0.93 / half_w, h * b / 0.93 / half_h) for a, b in sz]
        scales[0] = (0.97, max(scales[0][1], 0.95))
        rr = cg.extrude_path(base, cen, ds, scales, lab, (np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), fwd))
        cg.cap(rr[-1])
        tips['toe%d' % (i + 1)] = tip
    return cg, top, joints, tips


def default_foot(s, A, prof):
    """Foot layout for side s from SRC's own foot: prof(z) -> (centre |x|, half width, top y) of
    that foot's slice at depth z. The toes keep the audit's left-foot layout (§7: big toe medial
    and longest, little toe lateral), moved and scaled onto this foot's own ball line."""
    X = lambda ax: s * ax
    ax = abs(A[0])
    cH, hwH, _ = prof(-0.03)
    c0, hw0, _ = prof(0.0)
    c1, hw1, _ = prof(0.03)
    c2, hw2, t2 = prof(0.066)
    c3, hw3, t3 = prof(0.105)
    cB, hwB, _ = prof(0.12)
    rings = [
        # angle, centre y, centre z, centre x, half width, dorsal half-height, plantar half-extent
        # (, angle of the dorsal half)
        (30, 0.088, -0.004, X(0.5 * (ax + cH)), 0.042, 0.040, 0.062),
        (55, 0.058, -0.008, X(cH), hw0, 0.055, 0.080, 30),
        (78, 0.040, 0.026, X(c1), hw1, 0.040, 0.052),
        (90, 0.031, 0.066, X(c2), hw2, t2 - 0.031, 0.033),
        (90, 0.025, 0.105, X(c3), hw3, t3 - 0.025, 0.027),
    ]
    L_c, L_hw = 0.238, 0.058                       # the left foot's ball line: centre |x|, half width
    f = lambda x: cB + (x - L_c) * hwB / L_hw
    tx = [X(f(x)) for x in (0.183, 0.224, 0.249, 0.267, 0.282, 0.296)]
    # tips (x, y, z) and widths: each toe nearly fills its slot, so neighbours touch down to a
    # shallow web; the big toe's inner side runs on from the foot's inner edge, the little toe's
    # outer side from its outer edge
    spec = [((0.2045, 0.017, 0.184), 0.037, 0.031), ((0.2375, 0.014, 0.177), 0.0245, 0.023),
            ((0.258, 0.013, 0.166), 0.018, 0.021), ((0.2745, 0.013, 0.154), 0.015, 0.019),
            ((0.289, 0.012, 0.142), 0.014, 0.017)]
    toes = [dict(tip=np.array([X(f(x)), y, z]), w=w, h=h) for (x, y, z), w, h in spec]
    return dict(rings=rings, toe_x=tx, toe_base_z=[0.148, 0.146, 0.141, 0.134, 0.126, 0.118],
                toe_top=[0.040, 0.037, 0.034, 0.030, 0.027, 0.024], toe_bot=[0.002, 0.002, 0.002, 0.003, 0.004, 0.005],
                toes=toes)


def foot_profile(P, s, z, slab=0.005):
    """(centre |x|, half width, top y, sole y) of the foot's slice of points P (side s) at depth z,
    the width taken over the lower 6 cm (the foot, not the ankle above it)."""
    Q = P[(s * P[:, 0] > 0.08) & (P[:, 1] < 0.2) & (np.abs(P[:, 2] - z) < slab)]
    lo = s * Q[Q[:, 1] < 0.06, 0]
    return (0.5 * (lo.min() + lo.max()), 0.5 * (lo.max() - lo.min()), float(Q[:, 1].max()),
            float(Q[:, 1].min()))


def subdivide(cg, levels=2, digit_labels=(1, 2, 3, 4, 5, 6)):
    """The limb tube interpolates its designed rings; the hand or foot and its digits use plain
    Catmull-Clark (their rings are sized for it). Interpolating next to plain verts overshoots
    into a flange, and interpolated digits fold at the tips and crotches."""
    V, L, F = cg.arrays()
    S, SL, Q, C = solve_interpolating(V, L, F, levels=levels, free_labels=list(digit_labels))
    return S, SL, Q
