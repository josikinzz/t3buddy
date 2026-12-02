"""Assemble T3boii: SRC's egg and face kept, new collars, limbs and mouth void, the skeleton,
weights, morphs and correctives. Everything here is numpy; blend_qa.py does the Blender side."""
import io
import os
import tempfile

import numpy as np

from . import collide, limbs
from .body import Shell
from .collar import BallProbe, Socket, band_quads, conform_band, padded_neighbours, stitch, stitch_angle
from .geom import (KD, boundary_loops, rot_axis, smootherstep, smoothstep, triangulate, unit,
                   vertex_neighbors, vertex_normals, weld_key)
from .morphs import face_morphs, ray_hit
from .mouth import LipRoll, Void, fill_notches, relax_corners, seal_corners, smooth_rim

SEALED = ('Mouth_Open',)      # morphs whose corners are sealed and notches filled (mouth.py)
FILL = True
OPEN_ENVELOPE = (0.005, 0.0015)   # their lip roll's envelope in x and depth (rest keeps LipRoll's own)
# the lip roll's ink: the copy of the rim at most this albedo luminance (linear), then each ring
# this share of it (SRC's own skin behind the rim was about 0.0015)
ROLL_INK = (0.006, 0.4, 0.25)
from .rig import (ARM_KEYS as ARM_KEYS_, IDLE_CURL, Rx, Ry, Rz, Skeleton, arm_correctives, solve_arm)
from .src import Src
from .weights import R_C, body_mix, chain_blend, chain_param, pack

Y = np.array([0, 1.0, 0]); Zv = np.array([0, 0, 1.0])
E_A = np.radians(50.0)
K_ARM = 5          # interior collar rings, shoulder
K_LEG = 5          # interior collar rings, hip
# the arm socket on the ball: its centre's height and its angular extent (rad) up, down and to the
# sides. The collar above the joint needs room: raising the arm crowds the top of the arm's root
# toward the rim
ARM_SOCKET_Y = 0.84
ARM_ANG_UP = 0.23
ARM_ANG_DOWN = 0.24
ARM_ANG_SIDE = 0.22
# the hip socket's angular extent forward, back and to the sides (rad). Flexed, the thigh's front
# comes up under the belly: the socket reaches far enough forward that the thigh's top ring stays
# inside its rim (a smaller socket folds the collar over the thigh), and a little wider at the sides
LEG_ANG_FWD = 0.45
LEG_ANG_BACK = 0.15
LEG_ANG_SIDE = 0.22
RIM_MIX = 0.25     # how much the rim's spacing follows the arm's top ring (vs even)
REST_LOFT = dict(l0=0.45, l1=0.40, kappa=0.3)   # rings spread over the armpit's U, not bunched at its top
# the upper arm's root against the ball. SRC's hanging arm is fused to the ball's side, and the new
# arm's inner side would pass through it: at rest (pR, which ArmDown restores) the upper arm's
# inner side is pressed onto the ball, REST_MARGIN outside its skin, fading out down the forearm.
# Raised or reaching, contact_target presses it out of the ball instead
REST_MARGIN = 0.016
REST_BAND_U = (0.55, 1.5)        # rest push full below 0.55 of the upper arm, fading out half-way down the forearm
# rounds the rest push spreads over the arm's skin: 30 left it ending in a crease where the hanging
# arm leaves the ball, by the elbow, a ridge across the arm whenever ArmDown is part on (arms out).
# 100 or more spreads it onto the armpit, which then shows from behind (QA's back0.20, app reach)
REST_SPREAD = 60
# where the skin hands over from the upper arm to the forearm, in upper-arm lengths from the
# shoulder: from 0.85 down to 0.65 past the elbow. The hinge itself is kept; a hand-over of +-0.15
# round the elbow folded the forearm's sideways bend (the dance, arms out) into a step on the arm's
# outer edge. Reaching further up the upper arm folds the armpit in QA's elbow-bent stress pose (Q6b)
ELBOW_BLEND_U = (0.85, 1.65)
ROOT_STATION_U = 0.78           # upper-arm stations above this are the root's (Stage 2B's solver started here)
# how deep a raised arm's stations may sit in the body envelope (collide.raise_share): all of the
# upper arm (at 160 deg it lies along the ball's side, its centreline 2-4 cm into the envelope with
# the shrug), and the forearm's first stations by up to RAISE_ALLOW_FA, fading out by 40 % of it
RAISE_ALLOW_UA = 0.12
ROOT_ALLOW = 0.035
# the ball giving way under a raised arm (dent_ball): clearance left, how many rounds the push
# spreads over the ball's skin (about 1 cm a round) and how much of it each round passes on, and
# how far from the shoulder the ball may move at all
DENT_MARGIN = 0.004
DENT_SPREAD = 6
DENT_DECAY = 0.75
DENT_R = 0.34
ZONE_R = 0.50     # the ball an arm corrective may move: the dent, and the socket's slide (slide_socket)
DENT_SHARE = 0.5     # the ball's share of the overlap under the arm; the arm's skin presses flat for the rest
# contact_target: how far the arm's skin is pressed out of the dented ball (SRC's cut round the
# socket is jagged by about this much), how many passes relax the collar's ring grid between
# pressings, and the thigh's margin in leg_contact_target
CONTACT_MARGIN = 0.008
COLLAR_RELAX = 20
ROOT_RELAX = (8, 0.10)    # passes, and reach from the shoulder joint (m), of the arm root's relax
LEG_MARGIN = 0.004
LEG_TUCK = True
LEG_RELAX = 8
GRAPH_LEG = True        # the hip collar too: slide_socket, then graph_collar (Stage 4)
# and keeps the loft's heights there: flexed, the hip's crease runs under the thigh into the socket
# (hidden), and pressed out of the ball (whose nearest skin by direction is the belly's bulge
# across the socket's hole) or relaxed round the ring it rose through the thigh
GRAPH_LEG_PRESS = 'behind'
GRAPH_PRESS_SIDE = (-0.2, 0.4)   # cos of a column's angle from the lean: pressed below the first, free above the second
GRAPH_LEG_RELAX = 20
LEG_ROOT_RELAX = (24, 0.17, 0.7)   # root_relax at the hip: passes, reach from the hip joint (m), strength
LEG_CONFORM = (0.10, 20)  # reach past the thigh's top ring (m) and rounds of its press out of the socket's sphere (0: off)
RAISE_ALLOW_FA = 0.03
RAISE_REACH_TOL = 0.002   # the raised stations' allowance over the straight key arm's own depth (collision_setup)
# where the new limb skin samples the atlas: a uniform patch of Image_0 (pixels)
PATCH = (1352, 472, 1432, 552)
LIMB_SRGB = np.array([224.0, 219.0, 222.0])      # SRC arm skin (median of the old arm's texels)
SIDES = (('L', 1), ('R', -1))
# hip zone (contract 2.4): Thigh share 1 within HIP_R[0] of the hip joint, 0 beyond HIP_R[1]; the
# collar's rings take the thigh by HIP_RING of their ring parameter (rim 0, leg 1)
HIP_R = (0.03, 0.10)
HIP_Y = 0.38    # the hip joint (contract 2.2: 0.395 +- 0.015). Lower, the flexed thigh swings less of the collar up into the belly
HIP_RING = lambda u: u          # linear: flexion's turn spread evenly over the rings
TAG = dict(ball=0, eye=1, collar=2, arm=3, hipcollar=4, leg=5, lip=6, socket=7)
BACK_HOLE = np.array([0.347, 1.026, -0.528])    # SRC's hole in his back (fill_back_hole)


def log(*a):
    print('[t3boii]', *a, flush=True)


def _first(wk):
    """The first buffer id of each welded vertex."""
    rep = np.zeros(wk.max() + 1, int); rep[wk[::-1]] = np.arange(len(wk))[::-1]
    return rep


def srgb_to_lin(c):
    c = np.asarray(c, float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def decode_jpeg(raw):
    try:
        from PIL import Image
        return np.asarray(Image.open(io.BytesIO(raw)).convert('RGB')).astype(np.float64)
    except ImportError:
        import bpy
        fd, p = tempfile.mkstemp(suffix='.jpg'); os.write(fd, raw); os.close(fd)
        im = bpy.data.images.load(p)
        a = np.array(im.pixels[:], np.float64).reshape(im.size[1], im.size[0], 4)[::-1, :, :3] * 255.0
        bpy.data.images.remove(im); os.remove(p)
        return a


def patch_uv(P):
    x0, y0, x1, y1 = PATCH
    P = np.asarray(P, float)
    a = 0.5 + 0.5 * np.sin(7.1 * P[:, 0] + 3.3 * P[:, 1] + 1.7 * P[:, 2])
    b = 0.5 + 0.5 * np.sin(2.3 * P[:, 0] + 6.1 * P[:, 1] + 4.9 * P[:, 2] + 0.6)
    return np.stack([(x0 + a * (x1 - x0)) / 2048.0, (y0 + b * (y1 - y0)) / 2048.0], 1).astype(np.float32)


def eye_sphere(P):
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    s = np.linalg.lstsq(A, b, rcond=None)[0]; c = s[:3]
    return c, float(np.sqrt(s[3] + c @ c))


class Model:
    pass


def build(src_path):
    m = Model()
    src = m.src = Src(src_path)
    shell = m.shell = Shell(src)
    C = shell.C
    log('ball centre', np.round(C, 4), 'r', round(shell.r, 4))

    # ------------------------------------------------------------ sockets and cut
    socks = {}
    for S, s in SIDES:
        u = unit(np.array([0.635 * s, ARM_SOCKET_Y, 0.0]) - C)
        socks['arm' + S] = dict(u=u, e_up=unit(Y - (Y @ u) * u), ang_up=ARM_ANG_UP, ang_down=ARM_ANG_DOWN, ang_side=ARM_ANG_SIDE)
        u = unit(np.array([0.212 * s if s > 0 else -0.220, 0.355, -0.005]) - C)
        socks['leg' + S] = dict(u=u, e_up=unit(Zv - (Zv @ u) * u), ang_up=LEG_ANG_FWD, ang_down=LEG_ANG_BACK, ang_side=LEG_ANG_SIDE)
    keepT = shell.cut(list(socks.values()))
    from .body import make_star_shaped
    for k, sk_ in socks.items():
        ctr = C + 0.6 * sk_['u']
        keepT = make_star_shaped(shell, keepT, ctr, sk_['u'], sk_['e_up'],
                                 lambda hs, c=ctr: min([h for h in hs if h['n'] >= 30], key=lambda h: np.linalg.norm(h['c'] - c)))
    # SRC's back hole twists through itself at a 3 mm waist: open it to a simple rim first
    from . import fill as FL

    def back_loop(TT):
        return min(boundary_loops(shell.wk[TT].tolist()),
                   key=lambda lp: np.linalg.norm(src.pos[_first(shell.wk)[lp]].mean(0) - BACK_HOLE))
    keepT = keepT[FL.widen_hole(keepT, shell.wk, src.pos, back_loop)]
    shell.keepT = keepT
    holes = shell.holes(keepT)

    def nearest_hole(p, minn=0):
        cands = [h for h in holes if h['n'] >= minn]
        return min(cands, key=lambda h: np.linalg.norm(h['c'] - p))
    m.holes = {}
    for k, sk in socks.items():
        m.holes[k] = nearest_hole(C + 0.64 * sk['u'], 30)
    m.holes['mouth'] = nearest_hole(np.array([0.0, 0.76, 0.57]), 60)
    corner = nearest_hole(np.array([-0.057, 0.798, 0.614]))
    assert corner['n'] <= 12
    m.holes['corner'] = corner
    back = nearest_hole(BACK_HOLE)
    assert np.linalg.norm(back['c'] - BACK_HOLE) < 0.02
    m.holes['back'] = back
    log('holes', {k: h['n'] for k, h in m.holes.items()})

    # ------------------------------------------------------------ skeleton (SRC pose first)
    sk = m.sk = Skeleton()
    joints_src = {}
    sk.set('Root', (0, 0, 0), (0, 0.15, 0), Zv)
    sk.set('Hips', (0, 0.39, 0), (0, 0.508, 0), Zv)
    sk.set('Spine', (0, 0.508, 0), (0, 0.760, 0), Zv)
    sk.set('Chest', (0, 0.760, 0), (0, 0.953, 0), Zv)
    sk.set('Head', (0, 0.953, 0), (0, 1.70, 0), Zv)
    m.eye_c = {}
    for S in 'LR':
        c, r = eye_sphere(src.pos[shell.eye[S]])
        m.eye_c[S] = (c, r)
        sk.set('EyeSocket_' + S, c, c + np.array([0, 0, r]), Y)
        sk.set('Eye_' + S, c, c + np.array([0, 0, r]), Y)
    log('eyes', {S: (np.round(c, 4).tolist(), round(r, 4)) for S, (c, r) in m.eye_c.items()})

    # ------------------------------------------------------------ arms
    m.arm = {}
    for S, s in SIDES:
        sock = socks['arm' + S]; hole = m.holes['arm' + S]
        r_loc = np.linalg.norm(hole['P'] - C, axis=1).mean()
        Sp = C + r_loc * sock['u']
        J = Sp - 0.018 * sock['u']
        E = np.array([0.641, 0.667, 0.010]) if s > 0 else np.array([-0.628, 0.667, 0.030])
        W = np.array([0.621, 0.428, 0.070]) if s > 0 else np.array([-0.608, 0.428, 0.090])
        zc = 0.5 * (J[2] + E[2]); J[2] = zc; E[2] = zc
        mcp = W + np.array([0.000 * s, -0.098, -0.016])
        hand = limbs.default_hand(s, W, E, mcp)
        cg, top, jts, tips = limbs.build_arm(s, J, E, W, hand, fit=arm_section_fit(src, C, shell.r, s))
        V, L, Q = limbs.subdivide(cg)
        lab = np.array(limbs.ARM_LABELS)[np.argmax(L, 1)]
        # top ring and the next ring in
        loops = boundary_loops(Q)
        A0 = max(loops, key=len)
        nb = vertex_neighbors(len(V), Q)
        Aset = set(A0)
        A1 = [int([x for x in nb[a] if x not in Aset][0]) for a in A0]
        e_src = np.arccos(np.clip(-unit(E - J)[1], -1, 1))
        delta = E_A - e_src
        Rb = rot_axis(Zv, s * delta)          # SRC -> BIND about world Z through J
        VB = J + (V - J) @ Rb.T
        socket = Socket(shell, sock, hole, J, 'arm' + S)
        Hp = socket.make_rim(VB[A0], mix=RIM_MIX)
        m.arm[S] = dict(s=s, J=J, E=E, W=W, hand=hand, jts=jts, tips=tips, V_S=V, V_B=VB, Q=Q, lab=lab,
                        A0=np.array(A0), A1=np.array(A1), e_src=e_src, delta=delta, Rb=Rb, socket=socket)
        log('arm', S, 'J', np.round(J, 4), 'e_src %.2f deg, delta %.2f deg' % (np.degrees(e_src), np.degrees(delta)),
            'verts', len(V))

    # ------------------------------------------------------------ legs
    m.leg = {}
    for S, s in SIDES:
        sock = socks['leg' + S]; hole = m.holes['leg' + S]
        x = 0.209 if s > 0 else -0.222
        H = np.array([x, HIP_Y, -0.010]); K = np.array([x, 0.216, 0.003]); A = np.array([x - 0.004 * s, 0.076, 0.0])
        V, L, Q, foot, jts, tips = fit_foot(src.pos, s, H, K, A)
        lab = np.array(limbs.LEG_LABELS)[np.argmax(L, 1)]
        Vm = V                                     # the modelled skin, for blend_qa's shin_fade_bend
        V = conform_foot(V, Q, lab, src, s, foot)
        loops = boundary_loops(Q)
        A0 = max(loops, key=len)
        nb = vertex_neighbors(len(V), Q); Aset = set(A0)
        A1 = [int([y for y in nb[a] if y not in Aset][0]) for a in A0]
        socket = Socket(shell, sock, hole, H, 'leg' + S)
        socket.make_rim(V[A0])
        m.leg[S] = dict(s=s, H=H, K=K, A=A, foot=foot, jts=jts, tips=tips, V=V, V_model=Vm, Q=Q, lab=lab,
                        A0=np.array(A0), A1=np.array(A1), socket=socket)
        log('leg', S, 'verts', len(V))

    place_bones(m)
    assemble(m)
    m.weights = skin_weights(m)
    collision_setup(m)
    mouth_and_face_morphs(m)
    correctives(m)
    leg_correctives_fit(m)
    normals_and_targets(m)
    return m


def fit_foot(P_src, s, H, K, A, rounds=5):
    """Build the leg and foot, then nudge the foot's rings (centre, width, top, sole, heel) until
    the subdivided foot's slices match SRC's own foot: plain Catmull-Clark pulls a cage inward,
    so the cage is drawn a little proud of the shape it should make."""
    prof = lambda P, z: limbs.foot_profile(P, s, z)
    foot = limbs.default_foot(s, A, lambda z: prof(P_src, z)[:3])
    first = [tuple(r) for r in foot['rings']]
    srcF = P_src[(s * P_src[:, 0] > 0.08) & (P_src[:, 1] < 0.2)]
    zmin_src = float(srcF[srcF[:, 1] < 0.03, 2].min())
    for it in range(rounds + 1):
        cg, top, jts, tips = limbs.build_leg(s, H, K, A, foot)
        V, L, Q = limbs.subdivide(cg)
        if it == rounds:
            break
        F = V[V[:, 1] < 0.2]
        rings = [list(r) for r in foot['rings']]
        for j, r in enumerate(rings[2:], 2):
            ang, cy, cz, cx, hw, th, bh = r
            c_s, hw_s, t_s, b_s = prof(P_src, cz)
            c_n, hw_n, t_n, b_n = prof(F, cz)
            r[3] = cx + s * (c_s - c_n); r[4] = hw * hw_s / hw_n
            r[6] = float(np.clip(bh + (b_n - b_s), 0.6 * first[j][6], 1.6 * first[j][6]))
            # the slice's top is the foot's instep only in front of the ankle; behind it, the shin
            if cz > 0.05:
                r[5] = float(np.clip(th + (t_s - t_n), 0.6 * first[j][5], 1.6 * first[j][5]))
        # the heel: its back reaches SRC's, its underside rests on the floor
        zmin_new = float(F[F[:, 1] < 0.03, 2].min())
        rings[1][6] = float(np.clip(rings[1][6] + (zmin_new - zmin_src) / 0.57, 0.06, 0.09))
        b_heel = float(F[F[:, 2] < 0.0, 1].min())
        dy = float(np.clip(b_heel - 0.0005, -0.01, 0.01))
        rings[1][1] -= dy; rings[0][1] -= 0.5 * dy
        foot['rings'] = [tuple(r) for r in rings]
    V[:, 1] -= V[:, 1].min() - 0.0003               # sole on the floor (soles plane 0.0008)
    return V, L, Q, foot, jts, tips


# the foot's own skin, ankle and lower shin conformed onto SRC's (conform_foot): fully below
# FOOT_CONFORM_Y[0], fading out by FOOT_CONFORM_Y[1]; fully from FOOT_TOE_FADE[0] behind each toe's
# root ring, none from FOOT_TOE_FADE[1] behind it (the toes keep their own shape)
FOOT_CONFORM_Y = (0.16, 0.30)
FOOT_TOE_FADE = (0.030, 0.006)
FOOT_CONFORM_ROUNDS = 12


def foot_conform_weight(V, lab, foot):
    toe = np.char.startswith(lab.astype(str), 'toe')
    xs = np.asarray(foot['toe_x'], float); zb = np.asarray(foot['toe_base_z'], float)
    o = np.argsort(xs)
    zr = np.interp(V[:, 0], xs[o], zb[o])
    w = smoothstep(zr - FOOT_TOE_FADE[1], zr - FOOT_TOE_FADE[0], V[:, 2])
    w = w * smoothstep(FOOT_CONFORM_Y[1], FOOT_CONFORM_Y[0], V[:, 1])
    w[toe] = 0.0
    return w


def conform_foot(V, Q, lab, src, s, foot):
    """The modelled foot's cage leaves its ankle and instep up to 14 mm off SRC's (Stage 5: a
    dent at the front of the ankle and a waist round it). Each round (1) pulls the skin out to the
    SRC points it misses (a crest or the heel's round that no vertex landed on: each such point's
    shortfall shared out to the corners of the new triangle nearest it), (2) moves every vertex to
    its closest point on SRC's leg, each move smoothed over the mesh first so the skin stays even,
    everywhere the weight above is not zero; then the result is faded into the modelled skin by
    that weight, once (applied each round, a fade compounds into a step: a band round the shin).
    The toes and the shin above are untouched."""
    from .geom import MeshProbe, triangulate
    P, T = src.pos, src.idx0
    selT = (s * P[T][:, :, 0] > 0.06).all(1) & (s * P[T][:, :, 0] < 0.42).all(1) & (P[T][:, :, 1] < 0.36).all(1)
    probe = MeshProbe(P, T[selT])
    w = foot_conform_weight(V, lab, foot)
    wi = (w > 0).astype(float)                    # the rounds' own weight
    nb = vertex_neighbors(len(V), Q)
    deg = np.array([len(x) for x in nb])
    flat = np.concatenate(nb); owner = np.repeat(np.arange(len(V)), deg)
    TV = triangulate(Q)
    ids = np.unique(T[selT])
    def smooth(D, k=3):
        for _ in range(k):
            Dn = np.zeros_like(D); np.add.at(Dn, owner, D[flat])
            D = 0.5 * D + 0.5 * Dn / deg[:, None]
        return D
    V0 = V; V = V.copy()
    for r in range(FOOT_CONFORM_ROUNDS):
        if r >= 2:
            # SRC's points in the zone, against the new skin
            near = MeshProbe(V, TV)
            Sp = P[ids]
            X, d, ti = near.closest(Sp)
            tw = foot_conform_weight(V[TV[ti]].reshape(-1, 3), np.repeat(lab[TV[ti]].reshape(-1), 1), foot).reshape(-1, 3).min(1)
            miss = (d < -1e-4) & (tw > 0.999)            # SRC outside the new skin, fully in the zone
            if miss.any():
                acc = np.zeros_like(V); cnt = np.zeros(len(V))
                for k in range(3):
                    vi = TV[ti[miss], k]
                    np.add.at(acc, vi, Sp[miss] - X[miss]); np.add.at(cnt, vi, 1)
                D = np.where(cnt[:, None] > 0, acc / np.maximum(cnt, 1)[:, None], 0.0)
                V = V + wi[:, None] * smooth(D, 1)
        X, _, _ = probe.closest(V)
        V = V + wi[:, None] * smooth(X - V)
    X, _, _ = probe.closest(V)
    V = V + wi[:, None] * (X - V)                 # the last round exact
    return V0 + w[:, None] * (V - V0)


# ==================================================================== skeleton
def arm_section_fit(src, C, r_ball, s):
    """Measure SRC's arm at a station: the extents of SRC's skin within 8 mm of the station's
    plane, near the arm's axis and off the ball, in the station's (front, out) frame."""
    P = src.pos
    side = (s * P[:, 0] > 0.45)
    off_ball = np.linalg.norm(P - C, axis=1) > r_ball + 0.004

    def fit(c, t, f, o, a_r, a_o, inner):
        d = P - c
        near = side & (np.abs(d @ t) < 0.008) & (np.linalg.norm(d - np.outer(d @ t, t), axis=1) < 0.12)
        if inner:
            sel = near
        else:
            sel = near & (off_ball | ((d @ o) > 0))
        if sel.sum() < 12:
            return None
        df = d[sel] @ f; do = d[sel] @ o
        f_lo, f_hi = df.min(), df.max()
        o_hi = do.max()
        o_lo = do.min() if inner else -a_o
        # depth (front-back) has no silhouette to answer to and picks up ball skin near the
        # shoulder: it may grow at most 8 % over the design, about the measured middle
        half_f = min(0.5 * (f_hi - f_lo), 1.08 * a_r)
        cn = c + 0.5 * (f_lo + f_hi) * f + 0.5 * (o_lo + o_hi) * o
        return cn, half_f, 0.5 * (o_hi - o_lo)
    return fit


def place_bones(m):
    sk = m.sk
    for S, s in SIDES:
        a = m.arm[S]
        J, E, W, Rb = a['J'], a['E'], a['W'], a['Rb']
        bind = lambda p: J + Rb @ (np.asarray(p) - J)
        EB, WB = bind(E), bind(W)
        h = a['hand']
        palmar = Rb @ (-h['o'])
        cl_head = np.array([0.25 * s, 0.86, -0.02])
        sk.set('Clavicle_' + S, cl_head, J, Y)
        sk.set('UpperArm_' + S, J, EB, Zv)
        sk.set('UpperArmTwist_' + S, J, J + 0.5 * (EB - J), Zv)
        sk.set('Forearm_' + S, EB, WB, Zv)
        sk.set('ForearmTwist_' + S, EB + 0.5 * (WB - EB), WB, Zv)
        mcps = [bind(a['jts'][f][0]) for f in limbs.FINGERS]
        mc = np.mean(mcps, 0)
        sk.set('Hand_' + S, WB, mc, palmar)
        for f, F in zip(['thumb'] + limbs.FINGERS, ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky']):
            P = [bind(p) for p in a['jts'][f]]
            tipdir = unit(P[3] - P[2])
            tip = P[3] - 0.0015 * tipdir
            ends = [P[0], P[1], P[2], tip]
            if f == 'thumb':
                pc = np.mean(mcps[:2], 0) + 0.25 * (mc - WB)
                z = [pc - (ends[i] + ends[i + 1]) / 2 for i in range(3)]
            else:
                z = [palmar] * 3
            for i in range(3):
                sk.set('%s_0%d_%s' % (F, i + 1, S), ends[i], ends[i + 1], z[i])
        a['bindf'] = bind
    for S, s in SIDES:
        g = m.leg[S]
        H, K, A = g['H'], g['K'], g['A']
        tj = g['jts']
        roots = [tj['toe%d' % i][0] for i in range(1, 6)]
        rootc = np.mean(roots, 0)
        ball = rootc - np.array([0, 0, 0.022]); ball[1] = 0.024
        g['ball'] = ball
        sk.set('Thigh_' + S, H, K, Zv)
        sk.set('Shin_' + S, K, A, -Zv)
        d = unit(ball - A)
        sk.set('Foot_' + S, A, ball, unit(np.array([0, -1.0, -0.4])))
        sk.set('ToeBase_' + S, ball, rootc, -Y)
        for i in range(1, 6):
            P = tj['toe%d' % i]
            tip = P[2] - 0.0015 * unit(P[2] - P[1])
            sk.set('Toe%d_01_%s' % (i, S), P[0], P[1], -Y)
            sk.set('Toe%d_02_%s' % (i, S), P[1], tip, -Y)
    sk.finalize()
    # IdleRest: UpperArm local = q_BIND . R_Z(-s delta)
    m.idle_local = {}
    for S, s in SIDES:
        n = 'UpperArm_' + S
        m.idle_local[n] = sk.local[n][:3, :3] @ Rz(-s * m.arm[S]['delta'])
        for F, curl in IDLE_CURL.items():
            for i, a in enumerate(curl):
                b = '%s_0%d_%s' % (F, i + 1, S)
                m.idle_local[b] = sk.local[b][:3, :3] @ Rx(a)
    W_I = sk.pose_world(m.idle_local)
    m.W_I = W_I
    m.eI = {}
    for S, s in SIDES:
        d = W_I['UpperArm_' + S][:3, :3] @ Y
        m.eI[S] = float(np.arccos(np.clip(-d[1], -1, 1)))
        dB = sk.W['UpperArm_' + S][:3, :3] @ Y
        m.eA = float(np.arccos(np.clip(-dB[1], -1, 1)))
    log('e_A %.3f deg, e_I' % np.degrees(m.eA), {k: round(np.degrees(v), 3) for k, v in m.eI.items()})


# ==================================================================== mesh assembly
class Block:
    def __init__(self):
        self.cols = {k: [] for k in ('pB', 'pR', 'uv', 'col', 'nrm', 'tag', 'side', 'lab', 'u', 'src')}

    def add(self, **kw):
        n = len(kw['pB'])
        start = sum(len(x) for x in self.cols['pB'])
        for k in self.cols:
            v = kw.get(k)
            if v is None:
                v = {'nrm': np.zeros((n, 3)), 'u': np.full(n, -1.0), 'src': np.full(n, -1), 'lab': np.array(['-'] * n),
                     'side': np.zeros(n), 'col': np.ones((n, 3)), 'uv': np.zeros((n, 2))}[k]
            elif np.ndim(v) == 0 and k in ('tag', 'side'):
                v = np.full(n, v)
            self.cols[k].append(np.asarray(v))
        return np.arange(start, start + n)

    def arrays(self):
        return {k: np.concatenate(v) for k, v in self.cols.items()}


def assemble(m):
    src, shell = m.src, m.shell
    keepT = shell.keepT
    used = np.unique(keepT)
    blk = Block()
    tag = np.zeros(len(used), int); side = np.zeros(len(used))
    for S, sg in SIDES:
        e = np.isin(used, shell.eye[S]); tag[e] = TAG['eye']; side[e] = sg
    # the inner lip line, re-topologised smooth (mouth.py); everything else is SRC's own
    h = m.holes['mouth']
    pos = src.pos.astype(float).copy()
    cand = np.nonzero(np.abs(pos[:, 1] - 0.76) < 0.08)[0]
    cand = cand[(np.abs(pos[cand, 0]) < 0.18) & (pos[cand, 2] > 0.45)]
    newp, moved = smooth_rim(pos[cand], np.searchsorted(cand, h['ids']), h['P'])
    pos[cand] = newp
    band = np.zeros(len(pos), bool); band[cand[moved]] = True; band[h['ids']] = True
    m.rim_P = pos[h['ids']]
    log('lip line smoothed: %d SRC points moved, max %.2f mm' % (band.sum(), np.linalg.norm(pos - src.pos, axis=1).max() * 1e3))
    unf = unfold_scan_folds(pos, keepT, shell.wk, band)
    ids = blk.add(pB=pos[used], pR=pos[used], uv=src.uv[used], col=src.col[used], nrm=src.nrm[used],
                  tag=tag, side=side, src=used)
    m.lip_band = np.zeros(len(used), bool); m.lip_band[band[used]] = True
    m.unfold_band = np.zeros(len(used), bool); m.unfold_band[unf[used]] = True
    remap = -np.ones(len(src.pos), int); remap[used] = ids
    tris = [remap[keepT]]
    m.n_src = len(used)

    # atlas colour of the skin where the collars start, for seamless vertex colours
    img = decode_jpeg(next(i['bytes'] for i in src.images if i['name'] == 'Image_0'))
    x0, y0, x1, y1 = PATCH
    patch_lin = srgb_to_lin(img[y0:y1, x0:x1].reshape(-1, 3).mean(0))
    limb_col = srgb_to_lin(LIMB_SRGB) / patch_lin
    m.patch_lin = patch_lin

    def atlas_col(buf_ids):
        uv = src.uv[buf_ids].astype(float)
        px = np.clip((uv * 2048).astype(int), 0, 2047)
        c = srgb_to_lin(img[px[:, 1], px[:, 0]]) * src.col[buf_ids]
        return c / patch_lin

    # corner hole: fan from its own vertices (ear clip in its plane)
    h = m.holes['corner']
    loopw = h['w']; P = h['P']
    bufs = []
    wk = shell.wk
    for wv in loopw:
        cand = np.nonzero(wk == wv)[0]
        cand = cand[np.isin(cand, used)]
        bufs.append(cand[0])
    bufs = np.array(bufs)
    uvspread = np.ptp(src.uv[bufs], 0).max()
    m.corner_uv_spread = float(uvspread)
    fill = ear_clip(P)
    tris.append(remap[bufs][fill])
    tris.append(fill_back_hole(m, blk, remap, keepT, img))
    tris.append(line_eye_sockets(m, blk, remap, keepT, used, img))

    m.blocks = {}
    m.probe = BallProbe(shell.C, pos[used][tag == TAG['ball']])
    for S, sg in SIDES:
        a = m.arm[S]
        L_ua = np.linalg.norm(a['E'] - a['J'])
        a['u_S'] = (a['V_S'] - a['J']) @ unit(a['E'] - a['J']) / L_ua
        band = np.nonzero((a['lab'] == 'arm') & (a['u_S'] < REST_BAND_U[1]))[0]
        nbr, cnt = padded_neighbours(band, a['Q'])
        taper = smootherstep(REST_BAND_U[1], REST_BAND_U[0], a['u_S'][band])
        a['V_R'] = a['V_S'].copy()
        a['V_R'][band] = conform_band(m.probe, a['V_S'][band], nbr, cnt, taper, REST_MARGIN, rounds=REST_SPREAD)
        log('arm', S, 'rest: root pressed onto the ball, max %.1f mm' % (np.linalg.norm(a['V_R'] - a['V_S'], axis=1).max() * 1e3))
    for S, sg in SIDES:
        a = m.arm[S]; so = a['socket']; hole = m.holes['arm' + S]
        Hb = hole['ids']
        Hd = blk.add(pB=hole['P'], pR=hole['P'], uv=patch_uv(hole['P']), col=atlas_col(Hb), tag=TAG['collar'], side=sg,
                     u=np.zeros(len(Hb)))
        n0 = len(a['A0'])
        Hp = so.Hp
        # rim + loft rings in BIND and SRC pose
        rings_B = loft_rings(so, Hp, a['V_B'], a['A0'], a['A1'], K_ARM)
        rings_R = loft_rings(so, Hp, a['V_R'], a['A0'], a['A1'], K_ARM, **REST_LOFT)
        Hcol = atlas_col(Hb)
        kd = KD(hole['P'])
        _, near = kd.query(Hp)
        rim_col = Hcol[near]
        ring_ids = []
        uu = np.linspace(0, 1, K_ARM + 2)
        for r in range(K_ARM + 1):
            pB = Hp if r == 0 else rings_B[r - 1]; pR = Hp if r == 0 else rings_R[r - 1]
            t = smoothstep(0, 1, uu[r])
            col = (1 - t) * rim_col + t * limb_col
            ring_ids.append(blk.add(pB=pB, pR=pR, uv=patch_uv(pR), col=col, tag=TAG['collar'], side=sg, u=np.full(n0, uu[r])))
        nV = len(a['V_S'])
        arm_ids = blk.add(pB=a['V_B'], pR=a['V_R'], uv=patch_uv(a['V_S']), col=np.tile(limb_col, (nV, 1)),
                          tag=TAG['arm'], side=sg, lab=a['lab'])
        A0g = arm_ids[a['A0']]
        rings = ring_ids + [A0g]
        F = band_quads(rings)
        F += [list(arm_ids[np.array(q)]) for q in a['Q']]
        st = stitch_angle(Hd, hole['P'], ring_ids[0], Hp, hole['P'].mean(0), so.u, so.e_up)
        tris.append(np.array(st)); tris.append(triangulate(F))
        m.blocks['arm' + S] = dict(H=Hd, rings=ring_ids, arm=arm_ids, A0=A0g, A1=arm_ids[a['A1']])
    for S, sg in SIDES:
        g = m.leg[S]; so = g['socket']; hole = m.holes['leg' + S]
        Hb = hole['ids']
        Hd = blk.add(pB=hole['P'], pR=hole['P'], uv=patch_uv(hole['P']), col=atlas_col(Hb), tag=TAG['hipcollar'], side=sg,
                     u=np.zeros(len(Hb)))
        n0 = len(g['A0'])
        Hp = so.Hp
        rings_B = loft_rings(so, Hp, g['V'], g['A0'], g['A1'], K_LEG, l0=0.5, l1=0.45)
        Hcol = atlas_col(Hb); kd = KD(hole['P']); _, near = kd.query(Hp); rim_col = Hcol[near]
        ring_ids = []; uu = np.linspace(0, 1, K_LEG + 2)
        for r in range(K_LEG + 1):
            pB = Hp if r == 0 else rings_B[r - 1]
            t = smoothstep(0, 1, uu[r]); col = (1 - t) * rim_col + t * limb_col
            ring_ids.append(blk.add(pB=pB, pR=pB, uv=patch_uv(pB), col=col, tag=TAG['hipcollar'], side=sg, u=np.full(n0, uu[r])))
        nV = len(g['V'])
        leg_ids = blk.add(pB=g['V'], pR=g['V'], uv=patch_uv(g['V']), col=np.tile(limb_col, (nV, 1)), tag=TAG['leg'],
                          side=sg, lab=g['lab'])
        rings = ring_ids + [leg_ids[g['A0']]]
        F = band_quads(rings) + [list(leg_ids[np.array(q)]) for q in g['Q']]
        st = stitch_angle(Hd, hole['P'], ring_ids[0], Hp, hole['P'].mean(0), so.u, so.e_up)
        tris.append(np.array(st)); tris.append(triangulate(F))
        m.blocks['leg' + S] = dict(H=Hd, rings=ring_ids, leg=leg_ids)
    # lip roll: two smooth rings of skin turning in past SRC's rim (mouth.py)
    hm = m.holes['mouth']
    m.rim_buf = hm['ids']                      # SRC buffer ids of the rim (one per welded vertex)
    m.lip = LipRoll(m.rim_P)
    # the roll hangs from a copy of the rim (same positions, so it welds), and all of it samples
    # one lip texel: the rim's own UVs jump between atlas islands at seams. COLOR_0 gives it SRC's
    # own ink: the rim is where SRC's lip turns dark, so the copy takes the rim's albedo (the
    # darker of each point's own and its smoothed neighbours', so a texel off a seam cannot lift
    # it) and the rings fall to the black SRC had behind the rim (ROLL_INK). Stage 4: the roll
    # used to take the lip's tone 5 mm outside the rim, and at rest it filled SRC's corner pockets
    # with pale pink-grey flaps
    kd = KD(pos[used])
    _, c0 = kd.query(np.array([[0.022, 0.732, 0.585]]), k=1)       # the lower lip's middle
    uv0 = src.uv[used[int(np.asarray(c0).ravel()[0])]]

    def texel(uv):
        px = np.clip((np.atleast_2d(uv).astype(float) * 2048).astype(int), 0, 2047)
        return srgb_to_lin(img[px[:, 1], px[:, 0]])
    rim_alb = texel(src.uv[m.rim_buf]) * src.col[m.rim_buf]
    want = np.minimum(rim_alb, m.lip.Ks @ rim_alb)
    lum = want @ np.array([0.2126, 0.7152, 0.0722])
    want = want * np.minimum(1.0, ROLL_INK[0] / np.maximum(lum, 1e-9))[:, None]
    base = np.maximum(texel(uv0), 1e-4)
    nr = len(m.rim_P)
    m.lip_copy = blk.add(pB=m.rim_P, pR=m.rim_P, uv=np.tile(uv0, (nr, 1)), col=np.clip(want / base, 0, 1), tag=TAG['lip'])
    prev = m.lip_copy; m.lip_ids = []
    for k, R in enumerate(m.lip.rings):
        ids = blk.add(pB=R, pR=R, uv=np.tile(uv0, (nr, 1)), col=np.clip(want * ROLL_INK[1 + k] / base, 0, 1), tag=TAG['lip'])
        nn = len(R)
        tris.append(np.array([(prev[i], prev[(i + 1) % nn], ids[(i + 1) % nn]) for i in range(nn)] +
                             [(prev[i], ids[(i + 1) % nn], ids[i]) for i in range(nn)]))
        m.lip_ids.append(ids); prev = ids
    m.V = blk.arrays()
    T = np.concatenate([np.asarray(t, np.int64).reshape(-1, 3) for t in tris])
    m.T = orient_consistently(m.V['pB'], T, n_fixed=len(tris[0]))
    log('body prim0: verts', len(m.V['pB']), 'tris', len(m.T))

    # ------------------------------------------------------------ mouth void
    m.void = Void(m.lip.rings[-1])
    VV, VT = m.void.mesh()
    m.void_V, m.void_T = VV, VT
    log('void: verts', len(VV), 'tris', len(VT), 'deepest z %.3f' % VV[:, 2].min())

    # SRC's primitive 1 (`Repaired_back_skin`, its patch over the hole in his back) is not carried:
    # fill_back_hole fills that hole in the skin


UNFOLD_STEP = 0.1        # each round moves a folded triangle's corners this share toward their neighbours' mean
UNFOLD_ROUNDS = 2000


def unfold_scan_folds(pos, keepT, wk, exclude):
    """SRC's scan has pleats: skin doubled back on itself (untangle.folds), a slit on the side of
    his head, a crumple beside his right eye's inner corner that shows its back from three
    quarters. Each round eases every folded triangle's corners a little toward their neighbours'
    mean until none is left; the mouth's own corners (`exclude`, and its region, which
    mouth.py rebuilds) are not touched. Moves `pos` in place (every welded copy alike) and returns
    the moved buffer ids as a mask."""
    from .untangle import folds
    W = wk.max() + 1
    rep = np.zeros(W, int); rep[wk[::-1]] = np.arange(len(wk))[::-1]
    TW = wk[keepT]
    nb = vertex_neighbors(W, TW.tolist())
    X = pos[rep].copy(); X0 = X.copy()
    cen = X[TW].mean(1)
    frozen = np.zeros(W, bool); frozen[wk[np.nonzero(exclude)[0]]] = True
    mouth = (np.abs(cen[:, 0]) < 0.17) & (cen[:, 1] > 0.70) & (cen[:, 1] < 0.86) & (cen[:, 2] > 0.45)
    ok = ~mouth & ~frozen[TW].any(1)
    for it in range(UNFOLD_ROUNDS):
        fl = folds(X, TW, ok)
        if not fl.any():
            break
        mv = np.unique(TW[fl])
        mean = np.array([X[nb[v]].mean(0) for v in mv])
        X[mv] = (1 - UNFOLD_STEP) * X[mv] + UNFOLD_STEP * mean
    else:
        raise ValueError('scan folds left after %d rounds' % UNFOLD_ROUNDS)
    d = np.linalg.norm(X - X0, axis=1)
    moved = d > 1e-9
    pos[:] = X[wk]
    log('scan folds unfolded: %d points moved, max %.2f mm, %d rounds' % (moved.sum(), d.max() * 1e3, it))
    return moved[wk]


def fill_back_hole(m, blk, remap, keepT, img):
    """SRC's hole in his back (fill.py): triangulated about as finely as the skin round it, lifted
    onto that skin's surface, UVs from the affine map of the atlas island the ring's own triangles
    use. A ring vertex whose copy lies on that map is shared; the others get a copy at the same
    place with the map's UV (a seam the welds keep shut, as SRC's own are). Returns the triangles."""
    from . import fill as FL
    src, shell = m.src, m.shell
    h = m.holes['back']
    loop_w, Pl = h['w'], h['P']
    n = len(loop_w)
    cps = FL.edge_copies(keepT, shell.wk, loop_w)
    c_in = [cps[k - 1][1] for k in range(n)]
    c_out = [cps[k][0] for k in range(n)]
    for name in ('Mouth_Open', 'Smile'):       # the copies below take no face delta: SRC has none here
        assert np.abs(src.targets[name][np.r_[c_in, c_out]]).max() == 0.0
    # the ring: SRC's skin within two triangles of the hole
    TW = shell.wk[keepT]
    near = np.isin(TW, loop_w).any(1)
    ring_w = np.unique(TW[near])
    near2 = np.isin(TW, ring_w).any(1)
    ring_b = np.unique(keepT[near2])
    E = keepT[near]
    hlen = float(np.median(np.linalg.norm(src.pos[E] - src.pos[np.roll(E, 1, 1)], axis=2)))
    Q, T, frame = FL.triangulate_hole(Pl, hlen)
    X, lift_res = FL.lift(Q, frame, src.pos[ring_b])
    X[:n] = Pl
    # the island: the longest run of loop edges whose triangles share each vertex's copy
    same = [bool(np.abs(src.uv[c_in[k]].astype(float) - src.uv[c_out[k]]).max() < 1e-7) for k in range(n)]
    best = []
    for s0 in range(n):
        if same[s0]:
            continue                              # a run starts where the copy changes
        run = [s0]
        k = (s0 + 1) % n
        while same[k] and k != s0:
            run.append(k); k = (k + 1) % n
        run.append(k)                             # the run's last edge ends at k
        if len(run) > len(best):
            best = run
    if not best:
        best = list(range(n))                     # one island all round
    chain = [(k, c_out[k] if i < len(best) - 1 else c_in[k]) for i, k in enumerate(best)]
    # the map: the longest stretch of that run the atlas lays out without distortion (SRC's UVs
    # stretch hard where seams meet the hole), the lowest residual among equals
    fit = None
    for L in range(len(chain), 2, -1):
        for a in range(len(chain) - L + 1):
            win = chain[a:a + L]
            if len({k for k, _ in win}) < L:
                continue
            M_, r_ = FL.island_map(Q[[k for k, _ in win]], src.uv[[c for _, c in win]].astype(float))
            if r_ < FL.MAP_TOL and (fit is None or r_ < fit[1]):
                fit = (M_, r_, win)
        if fit:
            break
    M, map_res, win = fit
    uvQ = np.c_[Q, np.ones(len(Q))] @ M
    # the atlas under the hole is the island's edge: a baked shadow and the padding past it. The
    # fill samples the nearest clean patch of the same island instead (the map moved by the least
    # offset whose texels all lie in the ring's own range, FL.TX_TOL wider), and then meets the
    # ring at a UV seam all round, as SRC's own islands meet
    ring_tx = FL.texels(img, FL.sample_tris(src.uv.astype(float), keepT[near2]))
    lo, hi, mu = ring_tx.min(0) - FL.TX_TOL, ring_tx.max(0) + FL.TX_TOL, ring_tx.mean(0)
    best = None
    for du in np.arange(-FL.TX_SEARCH, FL.TX_SEARCH + 1e-9, FL.TX_STEP):
        for dv in np.arange(-FL.TX_SEARCH, FL.TX_SEARCH + 1e-9, FL.TX_STEP):
            tx = FL.texels(img, FL.sample_tris(uvQ + (du, dv), T, k=6))
            if (tx.min(0) < lo).any() or (tx.max(0) > hi).any():
                continue
            score = (np.hypot(du, dv), float(np.abs(tx.mean(0) - mu).max()))
            if best is None or score < best[0]:
                best = (score, np.array([du, dv]))
    assert best is not None, 'no clean patch for the back fill'
    shift = best[1]
    uvQ = uvQ + shift
    ids = np.empty(len(Q), np.int64)
    new_copy = []
    for k in range(n):
        hit = [c for c in (c_in[k], c_out[k]) if np.abs(src.uv[c] - uvQ[k]).max() < FL.UV_TOL]
        if hit:
            ids[k] = remap[hit[0]]
        else:
            new_copy.append(k)
    col_ring = src.col[np.r_[c_in, c_out]].astype(float).mean(0)
    if new_copy:
        nc = np.array(new_copy)
        ids[nc] = blk.add(pB=Pl[nc], pR=Pl[nc], uv=uvQ[nc].astype(np.float32), col=src.col[np.array(c_out)[nc]],
                          tag=TAG['ball'])
    inner = np.arange(n, len(Q))
    ids[inner] = blk.add(pB=X[inner], pR=X[inner], uv=uvQ[inner].astype(np.float32),
                         col=np.tile(col_ring, (len(inner), 1)), tag=TAG['ball'])
    # the fill's texels against the ring's (all three images are SRC's bytes)
    fill_tx = FL.texels(img, FL.sample_tris(uvQ, T))
    m.back_fill = dict(verts=len(Q), tris=len(T), new_copies=len(new_copy), edge_mm=round(hlen * 1e3, 1),
                       lift_residual_mm=round(lift_res * 1e3, 2), uv_map_residual=round(map_res, 5),
                       uv_shift=np.round(shift, 4).tolist(),
                       texel_fill_mean=np.round(fill_tx.mean(0), 1).tolist(), texel_ring_mean=np.round(ring_tx.mean(0), 1).tolist(),
                       texel_fill_range=[np.round(fill_tx.min(0), 1).tolist(), np.round(fill_tx.max(0), 1).tolist()],
                       texel_ring_range=[np.round(ring_tx.min(0), 1).tolist(), np.round(ring_tx.max(0), 1).tolist()],
                       uv=uvQ, T=T)
    log('back hole filled:', {k: v for k, v in m.back_fill.items() if k not in ('uv', 'T')})
    return ids[T]


# Stage 5: the socket lining. SRC's skin stops at each eye's opening, and where the opening's rim
# stands off the eyeball (up to 3.4 mm, at the inner corners and under the lower lid) a grazing
# look passes between them into the head and sees the inside of its far wall. The lining carries
# the skin on from the rim, along the ray to the eye's centre, to SOCKET_BEHIND inside the
# eyeball's innermost point (its scan is off its sphere by EYE_DEV_MIN at worst, so however the
# eye turns, its shell crosses the lining before the lining ends): any line through the opening
# meets the skin, the lining or the eyeball. Rings at these shares of the way in
SOCKET_BEHIND = 0.003
SOCKET_MIN_LEN = 0.002
SOCKET_RINGS = (0.5, 1.0)


def line_eye_sockets(m, blk, remap, keepT, used, img):
    """The lining for each eye's opening (see SOCKET_BEHIND): a copy of the rim (the same places,
    so it welds and its seam stays shut) and SOCKET_RINGS rings in toward the eye's centre. One
    texel for all of it, as the lip roll does (the rim's own UVs jump between atlas islands), and
    COLOR_0 the rim's own albedo over that texel, smoothed along the rim. Returns the triangles."""
    from .geom import boundary_loops
    src, shell = m.src, m.shell
    TW = shell.wk[keepT]
    rep = {}
    for b in used[::-1]:
        rep[int(shell.wk[b])] = int(b)
    loops = boundary_loops(TW.tolist())

    def texel(uv):
        px = np.clip((np.atleast_2d(uv).astype(float) * 2048).astype(int), 0, 2047)
        return srgb_to_lin(img[px[:, 1], px[:, 0]])
    tris = []
    m.socket = {}
    for S, sg in SIDES:
        ec, er = m.eye_c[S]
        eye = set(map(int, shell.eye[S]))
        found = []
        for lp in loops:
            b = np.array([rep[int(w)] for w in lp])
            if not any(int(x) in eye for x in b) and np.linalg.norm(src.pos[b].mean(0) - ec) < er:
                found.append(b)
        assert len(found) == 1, 'eye %s: %d openings' % (S, len(found))
        rim_b = found[0]
        P = src.pos[rim_b].astype(float)
        dev_min = float((np.linalg.norm(src.pos[shell.eye[S]] - ec, axis=1) - er).min())
        r0 = np.linalg.norm(P - ec, axis=1)
        r_end = np.minimum(r0 - SOCKET_MIN_LEN, er + dev_min - SOCKET_BEHIND)
        d = (P - ec) / r0[:, None]
        n = len(P)
        alb = texel(src.uv[rim_b]) * src.col[rim_b]
        alb = (np.roll(alb, 1, 0) + 2 * alb + np.roll(alb, -1, 0)) / 4
        lum = alb @ np.array([0.2126, 0.7152, 0.0722])
        uv0 = src.uv[rim_b[int(np.argsort(lum)[n // 2])]]
        col = np.clip(alb / np.maximum(texel(uv0), 1e-4), 0, 1)
        uvs = np.tile(uv0, (n, 1))
        rings = [blk.add(pB=P, pR=P, uv=uvs, col=col, tag=TAG['socket'], side=sg)]
        for t in SOCKET_RINGS:
            R = ec + d * (r0 + t * (r_end - r0))[:, None]
            rings.append(blk.add(pB=R, pR=R, uv=uvs, col=col, tag=TAG['socket'], side=sg))
        for a, b in zip(rings[:-1], rings[1:]):
            for i in range(n):
                j = (i + 1) % n
                tris += [(a[i], a[j], b[j]), (a[i], b[j], b[i])]
        m.socket[S] = dict(rings=rings, rim=remap[rim_b], depth_mm=np.round((r0 - r_end) * 1e3, 2),
                           behind_eyeball_mm=round(float((er + dev_min - r_end).min()) * 1e3, 2))
        log('eye socket', S, 'lined: rim points %d, depth %.1f-%.1f mm, end %.1f mm inside the eyeball\'s innermost point'
            % (n, (r0 - r_end).min() * 1e3, (r0 - r_end).max() * 1e3, m.socket[S]['behind_eyeball_mm']))
    return np.array(tris, np.int64)


def loft_rings(so, Hp, V, A0, A1, K, **kw):
    A0p = V[A0]; A1p = V[A1]
    Ht = rim_tangent(Hp, A0p, so.Cl)
    return so.loft(Hp, Ht, A0p, A1p, K, **kw)


def rim_tangent(Hp, A0p, C):
    """Surface tangent at each rim point toward where the limb leaves the ball (C: the local
    sphere's centre, so the tangent lies in the ball skin around the hole)."""
    n = unit(Hp - C)
    t = A0p.mean(0) - Hp
    t = t - (t * n).sum(1)[:, None] * n
    return unit(t)


def ear_clip(P):
    P = np.asarray(P, float)
    c = P.mean(0)
    n = np.zeros(3)
    for i in range(len(P)):
        n += np.cross(P[i] - c, P[(i + 1) % len(P)] - c)
    n = unit(n); u = unit(P[0] - c - np.dot(P[0] - c, n) * n); v = np.cross(n, u)
    Q = np.stack([(P - c) @ u, (P - c) @ v], 1)
    idx = list(range(len(P))); out = []
    def area(a, b, cc):
        return (Q[b, 0] - Q[a, 0]) * (Q[cc, 1] - Q[a, 1]) - (Q[cc, 0] - Q[a, 0]) * (Q[b, 1] - Q[a, 1])
    guard = 0
    while len(idx) > 3 and guard < 100:
        guard += 1
        for k in range(len(idx)):
            a, b, cc = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            if area(a, b, cc) <= 0:
                continue
            ok = True
            for o in idx:
                if o in (a, b, cc):
                    continue
                w1 = area(a, b, o); w2 = area(b, cc, o); w3 = area(cc, a, o)
                if w1 > 0 and w2 > 0 and w3 > 0:
                    ok = False; break
            if ok:
                out.append((a, b, cc)); idx.pop(k); break
    out.append(tuple(idx))
    return np.array(out)


def orient_consistently(V, T, n_fixed):
    """Flip new triangles so every shared edge is traversed in opposite directions, starting
    from SRC's own (fixed) triangles. Works on welded positions."""
    wk = weld_key(V, 1e-7)
    TW = wk[T]
    from collections import defaultdict, deque
    edge_tris = defaultdict(list)
    for i, t in enumerate(TW):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edge_tris[(min(a, b), max(a, b))].append(i)
    state = np.zeros(len(T), int)          # 0 unknown, 1 keep, -1 flip
    state[:n_fixed] = 1
    q = deque(range(n_fixed))
    def directed(i):
        t = TW[i] if state[i] == 1 else TW[i][::-1]
        return {(t[0], t[1]), (t[1], t[2]), (t[2], t[0])}
    while q:
        i = q.popleft(); de = directed(i)
        for a, b in de:
            for j in edge_tris[(min(a, b), max(a, b))]:
                if state[j] != 0:
                    continue
                t = TW[j]
                fw = {(t[0], t[1]), (t[1], t[2]), (t[2], t[0])}
                state[j] = -1 if (a, b) in fw else 1
                q.append(j)
    unreached = (state == 0).sum()
    if unreached:
        log('orientation: %d triangles not reached (left as built)' % unreached)
        state[state == 0] = 1
    T = T.copy(); T[state == -1] = T[state == -1][:, ::-1]
    return T


# ==================================================================== weights
def skin_weights(m):
    sk = m.sk; V = m.V; P = V['pB']; n = len(P)
    W = {}                     # bone -> weights (n,)
    def add(b, w):
        W[b] = W.get(b, np.zeros(n)) + w
    tag = V['tag']; side = V['side']; lab = V['lab']
    # 1) the ball's own mix everywhere first (scaled later where limbs take a share)
    body = body_mix(P[:, 1])
    limb_share = np.zeros(n)
    limb = {}
    # eyes
    for S, sg in SIDES:
        e = (tag == TAG['eye']) & (side == sg)
        limb_share[e] = 1.0
        limb.setdefault('Eye_' + S, np.zeros(n))[e] = 1.0
    # 2) arms
    for S, sg in SIDES:
        a = m.arm[S]
        J = sk.head['UpperArm_' + S]; EB = sk.head['Forearm_' + S]; WB = sk.head['Hand_' + S]
        mc = sk.tail['Hand_' + S]
        L_ua = np.linalg.norm(EB - J); L_fa = np.linalg.norm(WB - EB)
        arm = (tag == TAG['arm']) & (side == sg)
        Pa = P[arm]
        s_, dist, knots = chain_param(Pa, [J, EB, WB, mc])
        u = np.clip(s_ / L_ua, 0, None)
        # the arm's top ring sits at u0 along the upper arm; the collar maps onto [0, u0]
        u0 = float(np.median(chain_param(P[m.blocks['arm' + S]['A0']], [J, EB])[0])) / L_ua
        m.arm[S]['u0'] = u0
        # collar: the ball, the stitch and the rim stay with the body; the rings between the rim
        # and the arm's top ring take the arm by smootherstep of their ring parameter (C1 at both
        # ends), the clavicle a little in the middle (the shrug lifts the collar with the arm)
        col = (tag == TAG['collar']) & (side == sg)
        uc = np.clip(V['u'][col], 0, 1)
        share = smootherstep(0.0, 1.0, uc)
        d = np.linalg.norm(P[col] - J, axis=1)
        clav = 0.30 * np.sin(np.pi * uc) ** 2 * (1 - share) * (d < R_C)
        # twist: the share of the arm weight on UpperArm (full twist) against UpperArmTwist (half)
        # rises smoothly from mid-collar to the elbow band, so the net twist runs 0 (rim) -> theta/2
        # (arm top) -> theta (elbow) with no step anywhere
        tw = lambda t: smoothstep(0.5 * u0, 0.85, t)
        a_c = tw(uc * u0)
        for b, w in (('UpperArmTwist_' + S, share * (1 - a_c)), ('UpperArm_' + S, share * a_c), ('Clavicle_' + S, clav)):
            limb.setdefault(b, np.zeros(n))[col] += w
        limb_share[col] += share + clav
        # the arm itself: J -> E -> W -> hand
        eb_mid, eb_half = 0.5 * (ELBOW_BLEND_U[0] + ELBOW_BLEND_U[1]) * L_ua, 0.5 * (ELBOW_BLEND_U[1] - ELBOW_BLEND_U[0]) * L_ua
        ws = chain_blend(s_, knots[:3], ['UA', 'FA', 'HAND'], [0, eb_half, 0.15 * L_fa],
                         centre_shift=[0, eb_mid - L_ua, 0])
        wd = dict(ws)
        a_u = tw(u)
        v = np.clip((s_ - L_ua) / L_fa, 0, 1)
        phi = smoothstep(0.25, 0.75, v)
        contrib = {'UpperArm_' + S: wd['UA'] * a_u, 'UpperArmTwist_' + S: wd['UA'] * (1 - a_u),
                   'Forearm_' + S: wd['FA'] * (1 - phi), 'ForearmTwist_' + S: wd['FA'] * phi}
        hand_w = wd['HAND']
        # split the hand share among the palm and digits
        labs = lab[arm]
        digit_chains = {}
        for f, F in zip(['thumb'] + limbs.FINGERS, ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky']):
            pts = [sk.head['%s_01_%s' % (F, S)], sk.head['%s_02_%s' % (F, S)], sk.head['%s_03_%s' % (F, S)],
                   sk.tail['%s_03_%s' % (F, S)]]
            digit_chains[f] = (F, pts)
        # which digit: label for digit verts; nearest chain for palm verts
        dsel = np.array(labs, dtype=object)
        palm = (labs == 'palm') | (labs == 'arm')
        if palm.any():
            best = np.full(palm.sum(), np.inf); which = np.array(['index'] * palm.sum(), dtype=object)
            for f, (F, pts) in digit_chains.items():
                _, dd, _ = chain_param(Pa[palm], pts)
                b = dd < best; best[b] = dd[b]; which[b] = f
            dsel[palm] = which
        for f, (F, pts) in digit_chains.items():
            sel = dsel == f
            if not sel.any():
                continue
            ss_, _, kn = chain_param(Pa[sel], pts)
            Ls = np.diff(kn)
            if f == 'thumb':
                half = [0.30 * Ls[0], 0.25 * min(Ls[0], Ls[1]), 0.25 * min(Ls[1], Ls[2])]
                shift = [0.30 * Ls[0], 0, 0]
            else:
                hmin = 0.25 * min(Ls[0], Ls[1])
                half = [hmin, 0.25 * min(Ls[0], Ls[1]), 0.25 * min(Ls[1], Ls[2])]
                shift = [0, 0, 0]
            bl = chain_blend(ss_, kn[:3], ['%s_01_%s' % (F, S), '%s_02_%s' % (F, S), '%s_03_%s' % (F, S)], half,
                             parent='Hand_' + S, centre_shift=shift)
            for b, w in bl:
                full = np.zeros(arm.sum()); full[sel] = w
                contrib[b] = contrib.get(b, 0) + full * hand_w
        for b, w in contrib.items():
            limb.setdefault(b, np.zeros(n))[arm] += w
        limb_share[arm] = 1.0
    # 3) legs
    for S, sg in SIDES:
        g = m.leg[S]
        Hj = sk.head['Thigh_' + S]; Kj = sk.head['Shin_' + S]; Aj = sk.head['Foot_' + S]; ball = sk.head['ToeBase_' + S]
        d = np.linalg.norm(P - Hj, axis=1)
        hz = (tag == TAG['ball']) & (d < HIP_R[1])
        share = np.where(hz, smootherstep(HIP_R[1], HIP_R[0], d), 0.0)
        hc = (tag == TAG['hipcollar']) & (side == sg)
        uc = np.clip(V['u'][hc], 0, 1)
        share[hc] = HIP_RING(uc)
        limb.setdefault('Thigh_' + S, np.zeros(n))
        limb['Thigh_' + S] += share
        limb_share += share
        leg = (tag == TAG['leg']) & (side == sg)
        Pl = P[leg]; labs = lab[leg]
        s_, _, kn = chain_param(Pl, [Hj, Kj, Aj, Aj + np.array([0, -0.06, 0])])
        bl = dict(chain_blend(s_, kn[:3], ['T', 'S', 'F'], [0, 0.03, 0.025]))
        contrib = {'Thigh_' + S: bl['T'], 'Shin_' + S: bl['S']}
        footw = bl['F']
        # foot -> ToeBase across the ball line, which slants back from the big toe to the little
        # toe like the toes' own roots; a wide blend so tiptoe folds the top of the foot softly
        rx = np.array([sk.head['Toe%d_01_%s' % (i, S)][0] for i in range(1, 6)])
        rz = np.array([sk.head['Toe%d_01_%s' % (i, S)][2] for i in range(1, 6)]) - 0.022
        o = np.argsort(rx)
        zb = np.interp(Pl[:, 0], rx[o], rz[o])
        tb = smoothstep(zb - 0.020, zb + 0.016, Pl[:, 2])
        contrib['Foot_' + S] = footw * (1 - tb)
        toebase = footw * tb
        dsel = np.array(labs, dtype=object)
        nonToe = ~np.char.startswith(labs.astype(str), 'toe')
        if nonToe.any():
            xs = [sk.head['Toe%d_01_%s' % (i, S)][0] for i in range(1, 6)]
            dsel[nonToe] = np.array(['toe%d' % (1 + int(np.argmin([abs(x - px) for x in xs]))) for px in Pl[nonToe, 0]], dtype=object)
        for i in range(1, 6):
            sel = dsel == 'toe%d' % i
            if not sel.any():
                continue
            pts = [sk.head['Toe%d_01_%s' % (i, S)], sk.head['Toe%d_02_%s' % (i, S)], sk.tail['Toe%d_02_%s' % (i, S)]]
            ss_, _, k2 = chain_param(Pl[sel], pts)
            Ls = np.diff(k2); hm = 0.25 * min(Ls)
            bl2 = chain_blend(ss_, k2[:2], ['Toe%d_01_%s' % (i, S), 'Toe%d_02_%s' % (i, S)], [hm, hm], parent='ToeBase_' + S)
            for b, w in bl2:
                full = np.zeros(leg.sum()); full[sel] = w
                contrib[b] = contrib.get(b, 0) + full * toebase
        for b, w in contrib.items():
            limb.setdefault(b, np.zeros(n))[leg] += w
        limb_share[leg] = 1.0
    limb_share = np.clip(limb_share, 0, 1)
    for b, w in body:
        W[b] = w * (1 - limb_share)
    for b, w in limb.items():
        W[b] = W.get(b, 0) + w
    m.W_dict = W
    J, Wt = pack(n, W, sk.index)
    # every welded copy of a point skins the same (else the seam opens when posed)
    wk = weld_key(V['pB'], 1e-7)
    first = np.full(wk.max() + 1, -1); first[wk[::-1]] = np.arange(n)[::-1]
    J, Wt = J[first[wk]], Wt[first[wk]]
    log('weights packed; max influences used', int((Wt > 0).sum(1).max()))
    return J, Wt


# ==================================================================== morphs
def mouth_and_face_morphs(m):
    src = m.src; V = m.V; sk = m.sk
    n = len(V['pB'])
    D = {}
    for name in ('Mouth_Open', 'Smile'):
        d = np.zeros((n, 3))
        s = V['src'] >= 0
        d[s] = src.targets[name][V['src'][s]]
        D[name] = d
    # mouth rest point M: ray from (0.022, 0.797, 5) toward -Z on the skin primitive
    t, ti = ray_hit(V['pB'], m.T, (0.022, 0.797, 5.0), (0, 0, -1.0))
    M = np.array([0.022, 0.797, 5.0 - t])
    m.mouth_M = M
    fm = face_morphs(V['pB'], M)
    D.update(fm)
    m.D = D
    # the void
    # the lip roll's rings carry a smoothed copy of the rim's own delta; the void hangs from the
    # inner ring, so its rim delta is that ring's
    vd = {}
    # the corners move as one piece (mouth.relax_corners), over the skin and the rim's copy; the
    # roll's rings are refitted to the relaxed rim below
    on_ring = np.zeros(n, bool)
    for ids in m.lip_ids:
        on_ring[ids] = True
    Tskin = m.T[~on_ring[m.T].any(1)]
    corners = m.rim_P[[m.rim_P[:, 0].argmin(), m.rim_P[:, 0].argmax()]]
    m.mouth_relaxed = np.zeros(n, bool)
    for k in ('Mouth_Open', 'Smile'):
        D[k][m.lip_copy] = src.targets[k][m.rim_buf]     # the rim's copy moves with the rim
        before = D[k].copy()
        D[k] = relax_corners(V['pB'], Tskin, D[k], corners)
        if k in SEALED:
            D[k][~on_ring] = seal_corners(V['pB'][~on_ring], D[k][~on_ring], corners)
            if FILL:
                D[k][~on_ring] = fill_notches(V['pB'][~on_ring], D[k][~on_ring], m.rim_P, m.lip.up)
        m.mouth_relaxed |= np.abs(D[k] - before).max(1) > 1e-9
        dl = m.lip.deltas(D[k][m.lip_copy], *(OPEN_ENVELOPE if k in SEALED else (0.012, 0.006)))
        for ids, d in zip(m.lip_ids, dl):
            D[k][ids] = d
        vd[k] = m.void.morph(dl[-1], k)
    # the face morphs, from their own value at the rim, carried down each column of the pocket
    vd.update({k: m.void.follow(d) for k, d in face_morphs(m.void.rim, M).items()})
    # the socket lining rides its rim (each ring the delta of the rim point it hangs from)
    for so in m.socket.values():
        for ids in so['rings']:
            for k in D:
                D[k][ids] = D[k][so['rim']]
    m.void_D = vd
    log('mouth point', np.round(M, 4))


# ==================================================================== correctives
def arm_zone(m, S):
    """(collar, root): the collar rings that bend between the body and the arm (the rim excluded,
    it stays on the ball), and the arm's own first 40 % (rigid with the arm; measured only)."""
    sk = m.sk; V = m.V; P = V['pB']
    J = sk.head['UpperArm_' + S]; sg = 1 if S == 'L' else -1
    tag = V['tag']
    collar = (tag == TAG['collar']) & (V['side'] == sg) & (V['u'] > 1e-9)
    EB = sk.head['Forearm_' + S]
    u = (P - J) @ unit(EB - J) / np.linalg.norm(EB - J)
    root = (tag == TAG['arm']) & (V['side'] == sg) & (u < 0.4)
    return collar, root


def arm_u(m, S):
    """Each vertex's place along the upper arm, shoulder 0 to elbow 1 (BIND)."""
    sk = m.sk; J = sk.head['UpperArm_' + S]; EB = sk.head['Forearm_' + S]
    return (m.V['pB'] - J) @ unit(EB - J) / np.linalg.norm(EB - J)


def arm_band(m, S, u_max):
    """The arm's own skin from its top ring (the collar's end) to u_max along the upper arm."""
    V = m.V; sg = 1 if S == 'L' else -1
    return np.nonzero((V['tag'] == TAG['arm']) & (V['side'] == sg) & (V['lab'] == 'arm') & (arm_u(m, S) < u_max))[0]


def pose_mats(m, local):
    Wp = m.sk.pose_world(local)
    return m.sk.skin_mats(Wp), Wp


def blended(m, mats):
    J, Wt = m.weights
    return np.einsum('nk,nkij->nij', Wt, mats[J.astype(int)])


def fillet_collar(m, S, Pp, kind='arm', tuck=True):
    """The collar as a fillet at a pose: a fresh loft from the posed rim into the posed limb's top
    ring. Each column leaves its rim point along the ball's surface toward its own top-ring point
    where that point lies inside the rim (seen along the ball's normal), so the skin rolls off the
    ball and up into the limb with no moat; where the limb's root has come over the rim (the side
    it folds against, raised or flexed), toward the socket's centre, so the skin tucks under the
    root instead of turning inside out. The two blend by how far the point lies inside.
    tuck=False: always toward the top-ring point (contact_target, where the collar may then lie
    over the dented ball under the root, pressed out of it, rather than fold)."""
    blk = m.blocks[kind + S]
    if kind == 'arm':
        so = m.arm[S]['socket']; A0 = blk['A0']; A1 = blk['A1']
    else:
        g = m.leg[S]; so = g['socket']; A0 = blk['leg'][g['A0']]; A1 = blk['leg'][g['A1']]
    rim = blk['rings'][0]
    Hp = Pp[rim]
    # the local sphere rides with the rim (the rim is skinned like the ball round it)
    shift = Hp.mean(0) - so.Hp.mean(0)
    n = unit(Hp - (so.Cl + shift))
    A0p = Pp[A0]; A1p = Pp[A1]
    v = A0p - Hp; v = v - (v * n).sum(1)[:, None] * n
    inward = so.Ht - (so.Ht * n).sum(1)[:, None] * n
    inward = unit(inward)
    # inside the rim: the top-ring point lies toward the socket's centre from its rim point
    ins = (unit(v) * inward).sum(1)
    w = smoothstep(-0.1, 0.5, ins)[:, None] if tuck else np.ones((len(ins), 1))
    Ht = unit(w * unit(v) + (1 - w) * inward)
    if tuck:
        kw = dict(l0=0.45, l1=0.40, kappa=0.6, dmin=0.04) if kind == 'arm' else dict(l0=0.5, l1=0.45, kappa=0.6, dmin=0.03)
    else:
        # where the top-ring point has come over the rim the column runs nearly straight (short
        # handles), so it lies flat over the ball beyond the rim instead of folding into an S
        inside = smoothstep(-0.2, 0.4, ins)[:, None]
        l0 = 0.08 + 0.37 * inside; l1 = 0.08 + 0.32 * inside
        # a fillet never dips past the corner where the ball's surface and the limb meet (reaching
        # forward, the ball runs down to the arm's top at about 90 deg and long handles overshoot
        # into a V groove): each handle at most 2/3 of the way to the corner, the closest approach
        # of the rim's tangent line and the limb's axis line, as a quadratic with its control
        # point there (the curve then stays inside the corner's triangle)
        a = unit(A1p - A0p)
        dist = np.maximum(np.linalg.norm(A0p - Hp, axis=1), 1e-9)[:, None]
        d = A0p - Hp
        g = (Ht * a).sum(1)
        den = np.maximum(1 - g * g, 1e-6)
        ta = ((d * Ht).sum(1) - g * (d * a).sum(1)) / den             # along Ht from the rim
        tb = ((d * a).sum(1) - g * (d * Ht).sum(1)) / den             # back along -a from the top ring
        ok = (ta > 0) & (tb > 0) & (1 - g * g > 0.05)
        cap0 = np.where(ok, (2 / 3) * ta / dist[:, 0], np.inf)[:, None]
        cap1 = np.where(ok, (2 / 3) * tb / dist[:, 0], np.inf)[:, None]
        kw = dict(l0=np.minimum(l0, cap0), l1=np.minimum(l1, cap1), kappa=0.6, dmin=0.0)
    rings = so.loft(Hp, Ht, A0p, A1p, K_ARM if kind == 'arm' else K_LEG, **kw)
    out = Pp.copy()
    for r, ids in enumerate(blk['rings'][1:]):
        out[ids] = rings[r]
    return out


def dent_ball(m, S, Pp, Wp, margin=DENT_MARGIN, spread=DENT_SPREAD, share=None):
    """Where the posed arm lies against the ball (raised, it runs along the ball's side), the
    ball's skin under it (inward of the arm's axis) gives way by `share` of their overlap: each
    such point sinks in along the ball's normal toward `margin` outside the arm's skin
    (collide.arm_sdf, the root included), and the sink spreads to its neighbours (rounds of the
    larger of its own and DENT_DECAY x their mean), so the dent's edge rounds into a fillet. Skin
    over the arm's root (outward of its axis) stays: the arm is pressed out of it instead
    (contact_target). The face zone never moves. Returns the positions and the moved vertices."""
    share = DENT_SHARE if share is None else share
    V = m.V; tag = V['tag']
    J = Wp['UpperArm_' + S][:3, 3]
    Mh = Wp['Head'] @ np.linalg.inv(m.sk.W['Head'])
    C = Mh[:3, :3] @ m.shell.C + Mh[:3, 3]
    blk = m.blocks['arm' + S]
    ok = (tag == TAG['ball']) | np.isin(np.arange(len(tag)), np.r_[blk['H'], blk['rings'][0]])
    face = (V['pB'][:, 1] > 0.66) & (V['pB'][:, 2] > 0.22)
    cand = np.nonzero(ok & ~face & (np.linalg.norm(Pp - J, axis=1) < DENT_R))[0]
    P = Pp[cand].copy()
    nb = unit(P - C)
    need = np.zeros(len(cand))
    for _ in range(4):
        sd, u = collide.arm_sdf(Wp, m.sk, m.stations[S], P - nb * need[:, None], S, from_root=True)
        go = np.isfinite(sd) & (sd < margin)
        facing = np.maximum(-(nb * np.where(go[:, None], u, 0)).sum(1), 0.35)
        need = need + np.where(go, (margin - np.where(go, sd, 0)) / facing, 0.0)
    sd, u = collide.arm_sdf(Wp, m.sk, m.stations[S], P, S, from_root=True)
    under = smoothstep(0.1, 0.45, -np.where(np.isfinite(sd), (nb * u).sum(1), 0.0))
    need = share * need * under
    from .collar import padded_neighbours
    nbr, cnt = padded_neighbours(cand, m.T)
    disp = need.copy()
    for _ in range(spread):
        ext = np.r_[disp, 0.0]
        disp = np.maximum(need, DENT_DECAY * ext[nbr].sum(1) / np.maximum(cnt, 1))
    for _ in range(spread // 2):
        ext = np.r_[disp, 0.0]
        disp = np.maximum(need, 0.5 * disp + 0.5 * ext[nbr].sum(1) / np.maximum(cnt, 1))
    out = Pp.copy()
    out[cand] = P - nb * disp[:, None]
    return out, cand[disp > 1e-5]


SLIDE = True
SLIDE_ADAPT = True       # contact_target tries SLIDE_STEPS (below), gentlest first
SLIDE_BOUND = True       # also slide by the ring's reach toward its offset against the rim's (a bound the exact test does not need)
SLIDE_MARGIN = 0.045     # the limb's top ring kept this far inside the rim (m)
SLIDE_FACE_FADE = 0.20     # toward the face zone (contract: y > 0.70, z > 0.30), which never moves
SLIDE_FALL = 0.10        # the slide fades out over at least this much ball beyond the rim (m), and twice the slide


def slide_socket(m, kind, S, Pp, Wp, rounds=4):
    """The socket follows its limb along the ball (Stage 4). The limb's top ring sits 9 cm (arm) out
    from its joint, so a raised arm swings it 15 cm round the joint, and the shrug lifts it 11 cm
    more: at 165 deg its centre is 21 cm from the rim's, which is only 14 cm across. Lofted from a
    rim it has left, the collar doubles back over itself and folds (shards seen from above). So the
    rim, the stitch and the ball round them slide along the ball's own surface toward the ring, just
    enough to keep the ring SLIDE_MARGIN inside the rim, fading out over SLIDE_FALL beyond the rim
    (skin pulled up by the raised arm). Each point is turned about the ball's centre, then put
    back at its own height over the ball's skin, so the egg's outline does not change. The face
    zone never moves. The test is exact (every ring point inside the rim's own reach at its angle
    round the ring's centre, seen along the socket's normal), so it runs a few rounds.
    Returns the positions."""
    for _ in range(rounds):
        Pn = _slide_once(m, kind, S, Pp, Wp)
        if Pn is None:
            break
        Pp = Pn
    return Pp


def _ring_deficit(rim, ring, n):
    """How far (m) the ring's worst point lies outside the rim (plus SLIDE_MARGIN), both seen
    along n round the ring's centre."""
    gc = ring.mean(0)
    e1 = unit(np.cross(n, [0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.cross(n, [1.0, 0.0, 0.0])); e2 = np.cross(n, e1)
    def polar(P):
        Y2 = P - gc
        return np.hypot(Y2 @ e1, Y2 @ e2), np.arctan2(Y2 @ e2, Y2 @ e1)
    rR, tR = polar(rim); rA, tA = polar(ring)
    o = np.argsort(tR)
    reach = np.interp(tA, tR[o], rR[o], period=2 * np.pi)
    return float(np.max(rA - reach + SLIDE_MARGIN))


def _slide_once(m, kind, S, Pp, Wp):
    from .collar import BallProbe, BallSurface
    V = m.V; tag = V['tag']; PB = V['pB']
    if kind == 'arm':
        blk = m.blocks['arm' + S]; A0 = blk['A0']; bone = 'Head'
    else:
        blk = m.blocks['leg' + S]; A0 = blk['leg'][m.leg[S]['A0']]; bone = 'Hips'
    Mh = Wp[bone] @ np.linalg.inv(m.sk.W[bone])
    C = Mh[:3, :3] @ m.shell.C + Mh[:3, 3]
    rim = blk['rings'][0]
    rc = Pp[rim].mean(0); gc = Pp[A0].mean(0)
    n = unit(rc - C)
    tv = (gc - rc) - ((gc - rc) @ n) * n
    off = float(np.linalg.norm(tv))
    if off < 1e-6:
        return None
    t = tv / off
    d = Pp[rim] - rc; d = d - np.outer(d @ n, n)
    rimr = float(np.max(d @ t))                                     # the rim's reach that way
    g = Pp[A0] - gc; g = g - np.outer(g @ n, n)
    ringr = float(np.max(g @ t))                                    # the ring's reach that way, flat on the ball
    need = _ring_deficit(Pp[rim], Pp[A0], n)
    if SLIDE_BOUND:
        need = max(need, off + ringr + SLIDE_MARGIN - rimr)
    if need <= 1e-4 or not SLIDE:
        return None
    body = (tag == TAG['ball']) | (tag == TAG['collar' if kind == 'arm' else 'hipcollar']) & (V['side'] == (1 if S == 'L' else -1))
    body |= np.isin(np.arange(len(tag)), blk['H'])
    # the face never moves; the slide fades out toward it over SLIDE_FACE_FADE, long enough that
    # skin pushed toward it is never overtaken by the skin behind
    face = smoothstep(0.30 - SLIDE_FACE_FADE, 0.30, PB[:, 2]) * smoothstep(0.62, 0.70, PB[:, 1])
    dist = np.linalg.norm(Pp - rc, axis=1)
    rmax = float(np.linalg.norm(d, axis=1).max())
    # the fade must be longer than 1.5x the slide (smoothstep's steepest slope), or the skin ahead
    # of the rim is overtaken by the skin behind it and folds
    fall = max(SLIDE_FALL, 2.0 * need)
    w = (1 - smoothstep(rmax, rmax + fall, dist)) * (1 - face) * body
    w *= ~((PB[:, 1] > 0.70) & (PB[:, 2] > 0.30))
    ids = np.nonzero(w > 1e-9)[0]
    probe = BallProbe(C, Pp[tag == TAG['ball']], k=6)
    h0 = -probe.depth(Pp[ids])[0]                                   # height over the skin
    R = np.linalg.norm(rc - C)
    ax = unit(np.cross(n, t))
    out = Pp.copy()
    for i, (p, wi) in enumerate(zip(Pp[ids], w[ids])):
        Rm = rot_axis(ax, wi * need / R)
        out[ids[i]] = C + Rm @ (p - C)
    dpt, u = probe.depth(out[ids])
    rs = np.linalg.norm(out[ids] - C, axis=1) + dpt                 # the skin's radius that way
    out[ids] = C + u * (rs + h0)[:, None]
    # the ball's own vertices slide over its skin as it is, not carrying their relief with them:
    # each lands on the posed ball's triangles where its new direction meets them. The slide
    # squeezes the skin ahead of it (up to 4x over the fade), and carried relief would pile the
    # scan's bumps into ridges there, streaks in the light
    isb = tag[ids] == TAG['ball']
    if isb.any():
        surf = BallSurface(C, Pp, m.T, tag == TAG['ball'])
        bid = ids[isb]
        r0 = np.linalg.norm(Pp[bid] - C, axis=1)
        hb = r0 - surf.radius((Pp[bid] - C) / r0[:, None])          # 0 on the skin, by construction
        ub = unit(out[bid] - C)
        out[bid] = C + ub * (surf.radius(ub) + hb)[:, None]
    return out


GRAPH = True
GRAPH_RELAX = 20         # passes of the collar's height relax
GRAPH_TILT = 0.0         # the height axis: the socket's normal, tilted this much toward the limb
GRAPH_BALL_MARGIN = 0.002   # the collar over the ball's skin; the limb's skin is pressed further out
GRAPH_LIMB_GAP = 0.002      # and under the limb's root, where it lies over the collar (the crease)
GRAPH_ROOT_RELAX = (24, 0.20, 0.7)   # passes, reach from the shoulder joint (m) and strength of the root's relax after it
GRAPH_LIFT = False
GRAPH_TUCK_DOWN = True      # the tuck goes down along -q only (limb_tuck_down)
GRAPH_TUCK_FADE = 2.0       # rows before the top ring over which that tuck fades out


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def graph_collar(m, kind, S, Pt, Wp, probe, margin, relax=None, press=True):
    """The collar at a pose as a height field (Stage 4), so it cannot fold or pass through itself.
    The loft (fillet_collar) is made column by column, and where the limb has turned far from its
    socket neighbouring columns cross: triangles turn over and the collar's rows pass through
    each other. Here every collar vertex keeps only its height from the loft, along the axis q
    halfway between the socket's normal and the limb's direction, over which the rim and the
    limb's top ring both project as star-shaped loops round the ring's centre (slide_socket keeps
    the ring inside the rim). Across q each ring is the polar blend of the two loops, angle and
    radius each linear in the ring's place, so the rows nest and the columns keep their order: a
    one-to-one grid, and a graph over it has no fold and no overlap. The heights are then relaxed
    (both ways along the grid) and pressed out of the ball along q. Returns the positions."""
    relax = GRAPH_RELAX if relax is None else relax
    blk = m.blocks[kind + S]
    if kind == 'arm':
        so = m.arm[S]['socket']; A0 = blk['A0']; bone = 'UpperArm_' + S
    else:
        so = m.leg[S]['socket']; A0 = blk['leg'][m.leg[S]['A0']]; bone = 'Thigh_' + S
    G = np.array(list(blk['rings']) + [A0])
    X = Pt[G].copy()
    rim, ring = X[0], X[-1]
    shift = rim.mean(0) - so.Hp.mean(0)
    n = unit(rim.mean(0) - (so.Cl + shift))
    d = unit(Wp[bone][:3, :3] @ Y)
    q = unit(n + GRAPH_TILT * d)
    e1 = unit(np.cross(q, [0.0, 0.0, 1.0]) if abs(q[2]) < 0.9 else np.cross(q, [1.0, 0.0, 0.0])); e2 = np.cross(q, e1)
    c3 = ring.mean(0)
    def polar(P):
        Y2 = P - c3
        return np.hypot(Y2 @ e1, Y2 @ e2), np.arctan2(Y2 @ e2, Y2 @ e1), Y2 @ q
    rR, tR, _ = polar(rim); rA, tA, _ = polar(ring)
    tR = np.unwrap(tR)
    tA = tR + _wrap(tA - tR)
    # each loop's radius as a function of angle round the ring's centre (both star-shaped there)
    def radial(t, r):
        o = np.argsort(np.mod(t, 2 * np.pi))
        return lambda th: np.interp(np.mod(th, 2 * np.pi), np.mod(t, 2 * np.pi)[o], r[o], period=2 * np.pi)
    Rf = radial(tR, rR); Af = radial(tA, rA)
    K = len(G) - 2
    out = X.copy()
    for r in range(1, K + 1):
        sr = r / (K + 1)
        # nested rows: row s is the curve (1 - s) rim(th) + s ring(th), so each lies inside the last;
        # its vertices at their column's angle, blended from the rim's to the ring's (in order)
        th = (1 - sr) * tR + sr * tA
        rho = (1 - sr) * Rf(th) + sr * Af(th)
        z = (X[r] - c3) @ q
        out[r] = c3 + rho[:, None] * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2) + z[:, None] * q
    zz = (out - c3) @ q
    base = out - zz[..., None] * q
    # the limb's own skin past its top ring: where its root lies over the collar (the side it
    # turns toward) the collar tucks under it, GRAPH_LIMB_GAP clear
    from .geom import KD, vertex_normals
    V = m.V; sg = 1 if S == 'L' else -1
    Jb = m.sk.head[bone]
    dJ = np.linalg.norm(V['pB'] - Jb, axis=1)
    d0 = float(np.median(dJ[A0]))
    limb = np.nonzero((V['tag'] == TAG[kind if kind == 'arm' else 'leg']) & (V['side'] == sg) & (dJ > d0 + 0.008) & (dJ < d0 + 0.20))[0]
    Tl = m.T[np.isin(m.T, limb).all(1)]
    Nl = vertex_normals(Pt, Tl)[limb]
    kd = KD(Pt[limb])
    def limb_push(P):
        if GRAPH_TUCK_DOWN:
            return limb_tuck_down(P)
        dd, ii = kd.query(P)
        ii = np.asarray(ii).ravel()
        nv = Nl[ii]
        sd = ((P - Pt[limb][ii]) * nv).sum(1)
        nq = nv @ q
        nq = np.where(np.abs(nq) < 0.25, np.where(nq < 0, -0.25, 0.25), nq)
        near = np.asarray(dd).ravel() < 0.03
        out = np.where(near & (sd < GRAPH_LIMB_GAP), (GRAPH_LIMB_GAP - sd) / nq, 0.0)
        if kind == 'arm':
            # deep inside the tube the nearest skin can be its far wall: the arm's own cross-section
            # stations know inside from outside
            ss, uu = collide.arm_sdf(Wp, m.sk, m.stations[S], P, S, from_root=True)
            uq = uu @ q
            uq = np.where(np.abs(uq) < 0.25, np.where(uq < 0, -0.25, 0.25), uq)
            dj = np.linalg.norm(P - Wp[bone][:3, 3], axis=1)
            deep = np.isfinite(ss) & (ss < -0.004) & (dj > d0 + 0.005)
            out = np.where(deep, (GRAPH_LIMB_GAP - ss) / uq, out)
        return out
    if kind == 'leg':
        # the thigh as a tube round its axis, its radius by place along it (the median of its
        # posed skin's in 1 cm bins), from the hip joint to the knee
        ha = Wp[bone][:3, 3]; ax = unit(Wp['Shin_' + S][:3, 3] - ha)
        Lp = Pt[limb]; tl = (Lp - ha) @ ax; rl_ = np.linalg.norm(Lp - ha - tl[:, None] * ax, axis=1)
        edges = np.arange(tl.min(), tl.max() + 0.01, 0.01)
        mids = 0.5 * (edges[:-1] + edges[1:])
        prof = np.array([np.median(rl_[(tl >= a) & (tl < b)]) if ((tl >= a) & (tl < b)).sum() > 3 else np.nan
                         for a, b in zip(edges[:-1], edges[1:])])
        ok_ = np.isfinite(prof); mids, prof = mids[ok_], prof[ok_]

        def thigh_sdf(X):
            t = (X - ha) @ ax
            rr = np.linalg.norm(X - ha - t[:, None] * ax, axis=1)
            inside_span = (t > mids[0]) & (t < mids[-1])
            return np.where(inside_span, rr - np.interp(t, mids, prof), 1.0)

    def limb_tuck_down(P):
        # a collar point inside the limb (or within GRAPH_LIMB_GAP of its skin) goes down along
        # -q, under the limb, never up through it: sphere-traced on the limb's distance (the arm's
        # cross-section stations; the leg's nearest skin), which never overshoots its surface
        X = P.copy()
        for _ in range(12):
            if kind == 'arm':
                ss, _ = collide.arm_sdf(Wp, m.sk, m.stations[S], X, S, from_root=True)
                ss = np.where(np.isfinite(ss), ss, 1.0)
            else:
                ss = thigh_sdf(X)
            dj = np.linalg.norm(X - Wp[bone][:3, 3], axis=1)
            inside = (ss < GRAPH_LIMB_GAP) & (dj > d0 + 0.005)
            if not inside.any():
                break
            X[inside] -= (GRAPH_LIMB_GAP - ss[inside] + 1e-4)[:, None] * q
        return (X - P) @ q
    # how much each column is pressed out of the ball: all of it (press=True), or (press='behind')
    # only behind the limb, fading out toward the side it leans to: there the crease runs under
    # the limb into the socket, and the ball's skin across the socket's hole would lift it into
    # the limb
    pw = np.ones(np.shape(zz[1:-1])[1])
    if press == 'behind':
        lv = d - (d @ q) * q
        if np.linalg.norm(lv) > 1e-6:
            side = np.cos(tR) * (e1 @ unit(lv)) + np.sin(tR) * (e2 @ unit(lv))
            pw = 1 - smoothstep(GRAPH_PRESS_SIDE[0], GRAPH_PRESS_SIDE[1], side)
    # the tuck fades out over the last rows, so the collar meets the top ring without turning back
    tuck = np.clip((K - np.arange(1, K + 1)) / GRAPH_TUCK_FADE, 0, 1)
    for it in range(relax + 1):
        P = base + zz[..., None] * q
        for _ in range(4):
            zz[1:-1] += tuck[:, None] * limb_push(P[1:-1].reshape(-1, 3)).reshape(K, -1)
            P = base + zz[..., None] * q
            if press:
                dep, u = probe.depth(P[1:-1].reshape(-1, 3))
                push = np.maximum(dep + margin, 0) / np.maximum(u @ q, 0.25)
                zz[1:-1] += pw * push.reshape(K, -1)
            P = base + zz[..., None] * q
        if it == relax:
            break
        lap = 0.25 * (np.roll(zz, 1, 1) + np.roll(zz, -1, 1) + np.roll(zz, 1, 0) + np.roll(zz, -1, 0)) - zz
        zz[1:-1] += 0.5 * lap[1:-1]
    Pt = Pt.copy()
    Pt[G[1:-1].ravel()] = (base + zz[..., None] * q)[1:-1].reshape(-1, 3)
    # and the limb's root lifted over the collar wherever it lies above it: where the collar is
    # the grid's height at that place, the root's skin stays GRAPH_LIMB_GAP over it
    if GRAPH_LIFT:
        g2 = np.stack([(base[1:-1] - c3) @ e1, (base[1:-1] - c3) @ e2], -1).reshape(-1, 2)
        gz = zz[1:-1].ravel()
        kd2 = KD(np.c_[g2, np.zeros(len(g2))])
        L = Pt[limb]
        l2 = np.c_[(L - c3) @ e1, (L - c3) @ e2, np.zeros(len(L))]
        lz = (L - c3) @ q
        dd, ii = kd2.query(l2, k=4)
        dd = np.asarray(dd); ii = np.asarray(ii)
        wgt = 1 / np.maximum(dd, 1e-4)
        cz = (gz[ii] * wgt).sum(1) / wgt.sum(1)
        over = dd[:, 0] < 0.012
        fade = 1 - smoothstep(d0 + 0.04, d0 + 0.12, dJ[limb])
        lift = np.where(over, np.maximum(cz + GRAPH_LIMB_GAP - lz, 0), 0) * fade
        Pt[limb] = L + lift[:, None] * q
    B2 = np.stack([(base - c3) @ e1, (base - c3) @ e2], -1)
    a = B2[:-1]; b = np.roll(B2[:-1], -1, 1); c = np.roll(B2[1:], -1, 1); d = B2[1:]
    cr = lambda p, q_, r: (q_[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q_[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
    sa = np.concatenate([cr(a, b, c).ravel(), cr(a, c, d).ravel()])
    folded2d = int(min((sa > 0).sum(), (sa < 0).sum()))
    m.graph_dbg = dict(B2=B2, sa=sa)
    m.graph_info = dict(folded2d=folded2d, rim_monotone=bool((np.diff(tR) > 0).all() or (np.diff(tR) < 0).all()),
                        ring_monotone=bool((np.diff(np.unwrap(tA)) > 0).all() or (np.diff(np.unwrap(tA)) < 0).all()),
                        ring_inside=bool((rA < np.interp(tA, np.sort(tR), rR[np.argsort(tR)], period=2 * np.pi)).all()))
    return Pt


def weld_groups(m):
    """Each vertex's weld group (vertices at one place in BIND: UV and part seams, the stitch's
    copies of the ball's hole boundary), cached on the model."""
    if getattr(m, '_weld', None) is None or len(m._weld) != len(m.V['pB']):
        m._weld = weld_key(m.V['pB'], 1e-7)
    return m._weld


def weld_together(m, X):
    """X with every weld group at its mean: a target that moves one copy of a seam vertex and not
    the other opens a crack there (Stage 4: the shoulder's slide moved the ball's hole boundary
    one way and the stitch's copy of it another, up to 14 mm apart overhead)."""
    wk = weld_groups(m)
    n = wk.max() + 1
    cnt = np.bincount(wk, minlength=n).astype(float)
    if cnt.max() < 2:
        return X
    acc = np.zeros((n, 3))
    for c in range(3):
        acc[:, c] = np.bincount(wk, X[:, c], minlength=n)
    return acc[wk] / cnt[wk][:, None]


def weld_zone(m, Z):
    """Z grown to whole weld groups (a corrective moves both copies of a seam vertex or neither)."""
    wk = weld_groups(m)
    hit = np.zeros(wk.max() + 1, bool); hit[wk[Z]] = True
    return hit[wk]


# contact_target tries the socket's slide in these steps, gentlest first, and keeps the first whose
# shoulder is clean (no fold, no exposed hollow over SLIDE_HOLLOW_MAX; under Blender also no collar
# triangle through another): (slide, margin, bound). Low raises need little or none, and a slide they do not need resamples the ball
# round the socket for nothing (a soft halo round the root in the light)
SLIDE_STEPS = ((False, 0.0, False), (True, 0.015, False), (True, 0.045, False), (True, 0.03, True), (True, 0.035, True),
               (True, 0.04, True), (True, 0.045, True), (True, 0.055, True))
SLIDE_HOLLOW_MAX = 0.010   # and no socket hollow deeper than this (blend_qa.socket_hollow, exposed) at the step taken


def _shoulder_clean(m, S, Pt, local):
    from .untangle import folds
    zc, root = arm_zone(m, S)
    T = m.T
    if folds(Pt, T, (zc | root)[T].all(1)).any():
        return False
    try:
        from .blend_qa import socket_hollow     # imports bpy: the build runs in Blender
    except ImportError:
        return True
    if socket_hollow(m, Pt, blended(m, pose_mats(m, local)[0]), S, 'arm')['exposed_mm'] > SLIDE_HOLLOW_MAX * 1000:
        return False
    try:
        from mathutils.bvhtree import BVHTree
    except ImportError:
        return True
    V = m.V; tag = V['tag']; PB = V['pB']; sg = 1 if S == 'L' else -1
    J = m.sk.head['UpperArm_' + S]
    dJ = np.linalg.norm(PB[T].mean(1) - J, axis=1)
    tg = tag[T].max(1)
    sel = np.nonzero(((tg == TAG['collar']) | (tg == TAG['ball']) | (tg == TAG['arm'])) & (dJ < 0.3) & (V['side'][T].max(1) * sg >= 0))[0]
    bvh = BVHTree.FromPolygons([tuple(map(float, p)) for p in Pt], [tuple(map(int, t)) for t in T[sel]], epsilon=0.0)
    pairs = np.array(bvh.overlap(bvh), int).reshape(-1, 2)
    pairs = pairs[pairs[:, 0] < pairs[:, 1]]
    wk = weld_groups(m)
    TW = wk[T[sel]]
    pairs = pairs[~(TW[pairs[:, 0], :, None] == TW[pairs[:, 1], None, :]).any((1, 2))]
    a, b = sel[pairs[:, 0]], sel[pairs[:, 1]]
    other = lambda o: (tg[o] != TAG['arm']) | (dJ[o] < 0.22)
    return not (((tg[a] == TAG['collar']) & other(b)) | ((tg[b] == TAG['collar']) & other(a))).any()


def contact_target(m, S, local, Pp):
    """contact_target_at with the gentlest slide (SLIDE_STEPS) that leaves the shoulder clean;
    the last step if none does. The step taken is kept in m.slide_step."""
    global SLIDE, SLIDE_MARGIN, SLIDE_BOUND
    saved = (SLIDE, SLIDE_MARGIN, SLIDE_BOUND)
    steps = SLIDE_STEPS if SLIDE_ADAPT else (saved,)
    try:
        for i, st in enumerate(steps):
            SLIDE, SLIDE_MARGIN, SLIDE_BOUND = st
            Pt = contact_target_at(m, S, local, Pp)
            if i == len(steps) - 1 or _shoulder_clean(m, S, Pt, local):
                break
    finally:
        SLIDE, SLIDE_MARGIN, SLIDE_BOUND = saved
    m.slide_step = st
    return Pt


def contact_target_at(m, S, local, Pp):
    """What the shoulder should look like at a pose (posed space): the ball dented under the arm
    by its share of their overlap (dent_ball); the arm's skin, from its top ring to the elbow and
    fading out down the forearm, pressed out of the dented ball (conform_band); then the collar
    lofted as a fillet from the rim into the pressed arm (fillet_collar, never tucking) and
    itself pressed out of the ball, so the two soft bodies meet in a soft crease, neither passing
    into the other. (Raised past about 140 deg the upper arm's axis runs inside the ball just
    above the socket, since the shoulder joint is inside it: the arm's inner side then lies
    flattened on the ball.)"""
    from .collar import BallProbe, conform_band, padded_neighbours
    sk = m.sk; V = m.V; sg = 1 if S == 'L' else -1
    Wp = sk.pose_world(local)
    # the ball gives way only under a raised arm, lying along its side (collide.raise_share);
    # reaching forward or down the arm is pressed out of the ball instead, or the dent would sink
    # the socket's rim where the arm's root crosses it, a groove between the ball and the arm
    from .collide import raise_share
    share = DENT_SHARE * raise_share(Wp, S)
    Pp = slide_socket(m, 'arm', S, Pp, Wp)
    Pd = dent_ball(m, S, Pp, Wp, share=share)[0] if share > 1e-6 else Pp.copy()
    Mh = Wp['Head'] @ np.linalg.inv(sk.W['Head'])
    C = Mh[:3, :3] @ m.shell.C + Mh[:3, 3]
    probe = BallProbe(C, Pd[(V['tag'] == TAG['ball']) | np.isin(np.arange(len(V['tag'])), m.blocks['arm' + S]['H'])], k=10, reduce='max')
    blk = m.blocks['arm' + S]
    J = sk.head['UpperArm_' + S]; E = sk.head['Forearm_' + S]; Wr = sk.head['Hand_' + S]
    from .weights import chain_param
    arm = np.nonzero((V['tag'] == TAG['arm']) & (V['side'] == sg) & (V['lab'] == 'arm'))[0]
    s_, _, kn = chain_param(V['pB'][arm], [J, E, Wr])
    keep = s_ < kn[1] + 0.45 * (kn[2] - kn[1])
    arm = arm[keep]; s_ = s_[keep]
    taper = smootherstep(kn[1] + 0.45 * (kn[2] - kn[1]), kn[1], s_)
    nbr, cnt = padded_neighbours(arm, m.T)
    Pt = Pd.copy()
    Pt[arm] = conform_band(probe, Pd[arm], nbr, cnt, taper, CONTACT_MARGIN, rounds=12)
    Pt = fillet_collar(m, S, Pt, tuck=False)
    if GRAPH:
        Pt = graph_collar(m, 'arm', S, Pt, Wp, probe, GRAPH_BALL_MARGIN)
        Pt = root_relax(m, S, Pt, probe, GRAPH_ROOT_RELAX) if GRAPH_ROOT_RELAX[0] else Pt
        return weld_together(m, Pt)
    ring_ids = np.concatenate(blk['rings'][1:])
    nbr, cnt = padded_neighbours(ring_ids, m.T)
    # the collar's ring grid relaxed (the rim and the arm's top ring fixed), each pass pressed out
    # of the ball again: a fold where the root has come over the rim rounds into a soft tuck
    G = np.array(list(blk['rings']) + [blk['A0']])
    for it in range(COLLAR_RELAX + 1):
        Pt[ring_ids] = conform_band(probe, Pt[ring_ids], nbr, cnt, np.ones(len(ring_ids)), CONTACT_MARGIN, rounds=6)
        if it == COLLAR_RELAX:
            break
        X = Pt[G]
        lap = 0.25 * (np.roll(X, 1, 1) + np.roll(X, -1, 1) + np.roll(X, 1, 0) + np.roll(X, -1, 0)) - X
        X[1:-1] += 0.5 * lap[1:-1]
        Pt[G[1:-1].ravel()] = X[1:-1].reshape(-1, 3)
    # the arm's top ring and the skin just below it relaxed with the collar (the rim fixed, the
    # relax fading out by ROOT_RELAX[1] from the shoulder joint), each pass pressed out of the
    # ball: reaching forward, the root's upper side swings into the ball about the joint and the
    # fixed top ring would leave a V groove between the ball and the arm
    rounds, reach = ROOT_RELAX
    if rounds:
        dJ = np.linalg.norm(V['pB'] - J, axis=1)
        d0 = float(np.median(dJ[blk['A0']]))
        root = np.nonzero((V['tag'] == TAG['arm']) & (V['side'] == sg) & (dJ < reach))[0]
        Z = np.unique(np.r_[ring_ids, root])
        w = np.ones(len(Z))
        isr = np.isin(Z, root)
        w[isr] = 1 - smoothstep(d0, reach, dJ[Z[isr]])
        nb_all, nb_cnt = vertex_neighbours(Z, m.T, len(Pt))
        nbz, cz = padded_neighbours(Z, m.T)
        for _ in range(rounds):
            ext = np.r_[Pt, np.zeros((1, 3))]
            avg = ext[nb_all].sum(1) / np.maximum(nb_cnt, 1)[:, None]
            Pt[Z] += (0.5 * w)[:, None] * (avg - Pt[Z])
            Pt[Z] = conform_band(probe, Pt[Z], nbz, cz, w, CONTACT_MARGIN, rounds=4)
    return Pt


def root_relax(m, S, Pt, probe, cfg, kind='arm', margin=None):
    """The limb's top ring and the skin just past it relaxed together with the last collar rows
    (the rim and the collar's outer rows fixed), each pass pressed out of the ball (`probe`): the
    collar meets the limb's root in a round, not a ridge."""
    rounds, reach, k = cfg
    margin = GRAPH_BALL_MARGIN if margin is None else margin
    V = m.V; sg = 1 if S == 'L' else -1; blk = m.blocks[kind + S]
    J = m.sk.head[('UpperArm_' if kind == 'arm' else 'Thigh_') + S]
    A0 = blk['A0'] if kind == 'arm' else blk['leg'][m.leg[S]['A0']]
    dJ = np.linalg.norm(V['pB'] - J, axis=1)
    d0 = float(np.median(dJ[A0]))
    root = np.nonzero((V['tag'] == TAG['arm' if kind == 'arm' else 'leg']) & (V['side'] == sg) & (dJ < reach))[0]
    last = np.concatenate(blk['rings'][-2:])
    Z = np.unique(np.r_[last, root])
    w = np.ones(len(Z))
    isr = np.isin(Z, root)
    w[isr] = 1 - smoothstep(d0, reach, dJ[Z[isr]])
    nb_all, nb_cnt = vertex_neighbours(Z, m.T, len(Pt))
    from .collar import conform_band, padded_neighbours
    nbz, cz = padded_neighbours(Z, m.T)
    Pt = Pt.copy()
    for _ in range(rounds):
        ext = np.r_[Pt, np.zeros((1, 3))]
        avg = ext[nb_all].sum(1) / np.maximum(nb_cnt, 1)[:, None]
        Pt[Z] += (k * w)[:, None] * (avg - Pt[Z])
        Pt[Z] = conform_band(probe, Pt[Z], nbz, cz, w, margin, rounds=4)
    return Pt


def vertex_neighbours(ids, T, n):
    """Each listed vertex's neighbours over the whole mesh, padded with index n (the arm and
    collar have no welded copies, so plain mesh edges are enough)."""
    E = np.r_[T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]
    E = np.unique(np.r_[E, E[:, ::-1]], axis=0)
    pos = -np.ones(n, int); pos[ids] = np.arange(len(ids))
    E = E[pos[E[:, 0]] >= 0]
    rows = pos[E[:, 0]]
    cnt = np.bincount(rows, minlength=len(ids))
    width = int(cnt.max()) if len(cnt) else 1
    out = np.full((len(ids), width), n)
    order = np.argsort(rows, kind='stable')
    rows = rows[order]; cols = E[order, 1]
    start = np.r_[0, np.cumsum(cnt)[:-1]]
    out[rows, np.arange(len(rows)) - start[rows]] = cols
    return out, cnt


def leg_contact_target(m, S, local, Pp):
    """The hip at a pose (posed space): the hip collar lofted as a fillet from its rim into the
    posed thigh's top ring (fillet_collar, tucking where the flexed thigh's front has come over
    the rim), then its ring grid relaxed and pressed out of the ball, so the flexed thigh leaves
    the egg in a shallow crease, not a socket."""
    from .collar import BallProbe, conform_band, padded_neighbours
    sk = m.sk; V = m.V
    Wp = sk.pose_world(local)
    Mh = Wp['Hips'] @ np.linalg.inv(sk.W['Hips'])
    C = Mh[:3, :3] @ m.shell.C + Mh[:3, 3]
    blk = m.blocks['leg' + S]
    if GRAPH_LEG:
        Pp = slide_socket(m, 'leg', S, Pp, Wp)
    probe = BallProbe(C, Pp[(V['tag'] == TAG['ball']) | np.isin(np.arange(len(V['tag'])), blk['H'])], k=10, reduce='max')
    from .collar import SphereProbe
    so = m.leg[S]['socket']
    Mr = blended(m, pose_mats(m, local)[0])[blk['rings'][0]].mean(0)
    sphere = SphereProbe(Mr[:3, :3] @ so.Cl + Mr[:3, 3], so.rl)
    if GRAPH_LEG and LEG_CONFORM[0] > 0:
        # flexed, the thigh's top ring turns into the socket under the belly and leaves a pocket
        # above it: the thigh's root pressed out first (as the arm's is out of the ball,
        # contact_target), fading out down the thigh
        reach, rounds = LEG_CONFORM
        Hj = sk.head['Thigh_' + S]
        dJ = np.linalg.norm(V['pB'] - Hj, axis=1)
        leg_ids = blk['leg']
        d0 = float(np.median(dJ[leg_ids[m.leg[S]['A0']]]))
        root = leg_ids[dJ[leg_ids] < d0 + reach]
        taper = 1 - smoothstep(d0 + 0.3 * reach, d0 + reach, dJ[root])
        nbr, cnt = padded_neighbours(root, m.T)
        Pp = Pp.copy()
        # against the socket's local sphere (carried by the rim's skinning, as blend_qa's socket_hollow
        # measures), which spans the socket's hole where the ball has no skin
        Pp[root] = conform_band(sphere, Pp[root], nbr, cnt, taper, LEG_MARGIN, rounds=rounds)
    Pt = fillet_collar(m, S, Pp, kind='leg', tuck=LEG_TUCK and not GRAPH_LEG)
    if GRAPH_LEG:
        Pt = graph_collar(m, 'leg', S, Pt, Wp, probe, LEG_MARGIN, relax=GRAPH_LEG_RELAX, press=GRAPH_LEG_PRESS)
        if LEG_ROOT_RELAX[0]:
            Pt = root_relax(m, S, Pt, sphere, LEG_ROOT_RELAX, kind='leg', margin=0.0)
        return weld_together(m, Pt)
    g = m.leg[S]
    G = np.array(list(blk['rings']) + [blk['leg'][g['A0']]])
    ring_ids = np.concatenate(blk['rings'][1:])
    nbr, cnt = padded_neighbours(ring_ids, m.T)
    for it in range(LEG_RELAX + 1):
        Pt[ring_ids] = conform_band(probe, Pt[ring_ids], nbr, cnt, np.ones(len(ring_ids)), LEG_MARGIN, rounds=6)
        if it == LEG_RELAX:
            break
        X = Pt[G]
        lap = 0.25 * (np.roll(X, 1, 1) + np.roll(X, -1, 1) + np.roll(X, 1, 0) + np.roll(X, -1, 0)) - X
        X[1:-1] += 0.5 * lap[1:-1]
        Pt[G[1:-1].ravel()] = X[1:-1].reshape(-1, 3)
    return Pt


def thigh_dirs(m, S, local):
    """The thigh's direction in the Hips frame at a pose, and in BIND."""
    Wp = m.sk.pose_world(local); W0 = m.sk.W
    d = Wp['Hips'][:3, :3].T @ Wp['Thigh_' + S][:3, :3] @ Y
    d0 = W0['Hips'][:3, :3].T @ W0['Thigh_' + S][:3, :3] @ Y
    return d, d0


def leg_correctives_fit(m):
    """LegHalf_X and LegFwd_X: each exact at its key flexion (rig.LEG_HALF_KEY, rig.LEG_FWD_KEY,
    knee straight), where its hat is 1 and the other 0, by inverse skinning onto
    leg_contact_target over the hip collar (rings, not the rim) and the thigh's top."""
    from .rig import LEG_FWD_KEY, LEG_HALF_KEY, leg_correctives
    from .weights import chain_param
    sk = m.sk; V = m.V; PB = V['pB']
    for S, s in SIDES:
        blk = m.blocks['leg' + S]
        leg = blk['leg']
        s_, _, kn = chain_param(PB[leg], [sk.head['Thigh_' + S], sk.head['Shin_' + S]])
        Z = np.zeros(len(PB), bool); Z[np.concatenate(blk['rings'][1:])] = True; Z[leg[s_ < 0.5 * kn[1]]] = True
        # and as far down the thigh as leg_contact_target moves it (its press and root relax)
        dJ = np.linalg.norm(PB[leg] - sk.head['Thigh_' + S], axis=1)
        d0 = float(np.median(dJ[m.leg[S]['A0']]))
        Z[leg[dJ < max(d0 + LEG_CONFORM[0], LEG_ROOT_RELAX[1]) + 0.005]] = True
        Z = weld_zone(m, Z)
        for name, key in (('LegHalf', LEG_HALF_KEY), ('LegFwd', LEG_FWD_KEY)):
            local = dict(m.idle_local); local['Thigh_' + S] = sk.local['Thigh_' + S][:3, :3] @ Rx(key)
            Mb = blended(m, pose_mats(m, local)[0]); A = Mb[:, :3, :3]; t = Mb[:, :3, 3]
            Pp = np.einsum('nij,nj->ni', A, PB) + t
            Pt = leg_contact_target(m, S, local, Pp)
            c = leg_correctives(*thigh_dirs(m, S, local))[name]
            dl = np.zeros_like(PB)
            dl[Z] = np.linalg.solve(c * A[Z], (Pt - Pp)[Z][..., None])[..., 0]
            dl[np.abs(dl).max(1) < 1e-7] = 0
            m.C_D[name + '_' + S] = dl
            log('corrective', name, S, round(float(np.abs(dl).max()), 4), 'driver', round(c, 3))


def arm_pose_at(m, S, dir_):
    """Local rotations with UpperArm_S pointing along dir_ (rest-body frame), shrug included,
    and swung out of the body where the arm would pass into it."""
    from .geom import rot_between
    sk = m.sk; s = 1 if S == 'L' else -1
    local = dict(m.idle_local)
    rest_wq = m.W_I['UpperArm_' + S][:3, :3]
    Qt = rot_between(rest_wq @ Y, unit(dir_)) @ rest_wq
    Qt, sol, info = collide.solve(sk, s, Qt, local, m.body, m.stations[S], solve_arm)
    local.update(sol)
    # the twist bone carries half the upper arm's twist, as the runtime and blend_qa's Poser set
    # it: a key baked without it would play back in another frame wherever the arm is twisted
    from .gltf_io import mat_to_quat
    from .rig import twist_angle
    ua = 'UpperArm_' + S
    th = twist_angle(mat_to_quat(m.idle_local[ua].T @ local[ua]))
    local['UpperArmTwist_' + S] = sk.local['UpperArmTwist_' + S][:3, :3] @ Ry(-0.5 * th)
    return local, info


def collision_setup(m):
    """The body ellipsoid (an envelope of the egg wherever the arms can reach it) and each arm's
    cross-section stations (collide.py)."""
    V = m.V; P = V['pB']; tag = V['tag']
    ball = P[tag == TAG['ball']]
    az = np.degrees(np.arctan2(ball[:, 0], ball[:, 2]))
    # left out: the seat (the lower back's bulge, behind and below the arms' reach) and the face's
    # relief (lips, cheeks, sockets), which would inflate the whole egg by its few centimetres
    face = (ball[:, 2] > 0.25) & (ball[:, 1] > 0.66) & (ball[:, 1] < 1.30) & (np.abs(ball[:, 0]) < 0.45)
    reach = (ball[:, 1] > 0.40) & ~((np.abs(az) > 115) & (ball[:, 1] < 0.80)) & ~face
    c, r = collide.fit_ellipsoid(ball[reach])
    m.body = dict(c=c, r=r, eA=m.eA, eI=dict(m.eI))
    d, _ = collide.ellipsoid_distance(c, r, ball)
    m.body_fit = dict(outside_max_mm=float(d[reach].max() * 1e3), inside_p50_mm=float(-np.median(d[reach]) * 1e3),
                      inside_p95_mm=float(-np.percentile(d[reach], 5) * 1e3),
                      face_outside_max_mm=float(d[face].max() * 1e3),
                      seat_outside_max_mm=float(d[~reach & ~face].max() * 1e3))
    m.stations = {}
    Wi = m.sk.pose_world(m.idle_local)
    for S, sg in SIDES:
        arm = (tag == TAG['arm']) & (V['side'] == sg)
        st = collide.measure_stations(m.sk, S, P, lambda lab: arm & (V['lab'] == lab))
        pen, _, _ = collide.penetration(Wi, m.sk, st, m.body)
        # the arm's root grows out of the ball, and the ellipsoid stands off the skin around the
        # socket by this much (median over the ball within R_C of the joint): the root's stations
        # may go that deep at any pose, or the envelope's own slack would push the arm about
        J = m.sk.head['UpperArm_' + S]
        near = np.linalg.norm(ball - J, axis=1) < R_C
        slack = float(-np.median(collide.ellipsoid_distance(c, r, ball[near])[0]))
        for x, p in zip(st, pen):
            x['rest_allow'] = float(max(0.0, p))
            # the root and socket are the collar's and the correctives' to shape, not the clamp's:
            # the upper arm may overlap the envelope by ROOT_ALLOW at its top station, fading to 0
            # at the elbow (a root station's short lever would otherwise swing the whole arm away)
            if x['bone'] == 'UpperArm_' + S:
                x['root_allow'] = round(float(max(slack if x['t'] < ROOT_STATION_U else 0.0,
                                                  ROOT_ALLOW * np.clip((1 - x['t']) / (1 - collide.UA_T0), 0, 1))), 5)
            # raised (collide.raise_share), the upper arm lies along the ball's side and the elbow
            # against it: ArmRaise dents the ball for them, so they may go this deep
            if x['bone'] == 'UpperArm_' + S:
                x['raise_allow'] = RAISE_ALLOW_UA
            elif x['bone'] == 'Forearm_' + S:
                x['raise_allow'] = round(float(RAISE_ALLOW_FA * np.clip(1 - (x['t'] - 0.1) / 0.3, 0, 1)), 5)
        m.stations[S] = st
    # Stage 4: both arms reach ArmRaise's key, and stop there. SRC is a scan and its right shoulder
    # sits 1 cm further forward, so the straight right arm's forearm root lies 15 mm deeper in the
    # envelope than the left's and the solver stopped it at 160 deg (the left at 165). Each raised
    # station may go as deep as its own straight arm at the key elevation puts it (RAISE_REACH_TOL
    # more), so both sides top out at the key; ArmRaise dents the ball under it and presses the arm
    # out
    from .rig import RAISE_KEYS as RK
    e_top = dict(RK)['ArmRaise']
    need = {}
    for S, sg in SIDES:
        local = dict(m.idle_local)
        rest_wq = Wi['UpperArm_' + S][:3, :3]
        from .geom import rot_between
        Qt = rot_between(rest_wq @ Y, np.array([sg * np.sin(e_top), -np.cos(e_top), 0.0])) @ rest_wq
        sol, _ = solve_arm(m.sk, sg, Qt)
        local.update(sol)
        pen, _, _ = collide.penetration(m.sk.pose_world(local), m.sk, m.stations[S], m.body)
        need[S] = pen
    for i in range(len(m.stations['L'])):
        for S in ('L', 'R'):
            x = m.stations[S][i]
            if 'raise_allow' in x and x['bone'].startswith(('UpperArm', 'Forearm')):
                deep = float(need[S][i]) + RAISE_REACH_TOL
                x['raise_allow'] = round(max(x['raise_allow'], deep), 5)
    log('body ellipsoid c', np.round(c, 4), 'r', np.round(r, 4), {k: round(v, 1) for k, v in m.body_fit.items()},
        'stations', {S: len(v) for S, v in m.stations.items()})


def arm_corrective_zone(m, S):
    """Every vertex an arm corrective may move: the collar (rim and rings) and the stitch, the
    arm's skin to half-way down the forearm, and the ball within ZONE_R of the shoulder outside the
    face zone (dent_ball). Everything else holds exactly zero."""
    V = m.V; sg = 1 if S == 'L' else -1; tag = V['tag']; P = V['pB']
    blk = m.blocks['arm' + S]
    sk = m.sk; J = sk.head['UpperArm_' + S]; E = sk.head['Forearm_' + S]; Wr = sk.head['Hand_' + S]
    from .weights import chain_param
    z = np.zeros(len(P), bool)
    z[np.concatenate(blk['rings'])] = True; z[blk['H']] = True
    arm = np.nonzero((tag == TAG['arm']) & (V['side'] == sg))[0]
    s_, _, kn = chain_param(P[arm], [J, E, Wr])
    z[arm[s_ < kn[1] + 0.5 * (kn[2] - kn[1])]] = True
    face = (P[:, 1] > 0.70) & (P[:, 2] > 0.30)
    z |= (tag == TAG['ball']) & ~face & (np.linalg.norm(P - J, axis=1) < ZONE_R)
    return weld_zone(m, z)


def correctives(m):
    """ArmDown is exact (IdleRest reproduces SRC, and the modelled rest arm). ArmSide, ArmUp and
    ArmHigh and ArmRaise are pose-space keys, each exact at its own frontal-plane elevation
    (rig.RAISE_KEYS), where its hat driver is 1 and the others 0: inverse skinning puts the zone
    on contact_target there (the ball dented under the arm, the collar a fillet, the arm pressed
    out of the ball). ArmFwdLow, ArmFwdHalf, ArmFwdMid and ArmFwd are exact at 25, 45, 64 and 83 deg of
    elevation forward,
    ArmBackHalf, ArmBack and ArmBackFar at 0.3, 0.6 and 0.95 rad back (as the arm reaches them, after the collision
    solver swings it out of the body), the keys baked before each at their driven values
    (contract §3.3 bake order). (Stage 3's ArmFwd was one delta fitted by least squares over the
    sagittal sweep: its residue folded the collar reaching forward.)"""
    from .rig import RAISE_KEYS
    sk = m.sk; V = m.V; PB = V['pB']; n = len(PB)
    m.C_D = {}; m.key_info = {}

    def pose_at(S, d):
        local, info = arm_pose_at(m, S, d)
        cw = arm_correctives(info['dir'], 1 if S == 'L' else -1, m.eA, m.eI[S])
        Mb = blended(m, pose_mats(m, local)[0])
        base = PB.copy()
        for name in ARM_KEYS_:
            key = name + '_' + S
            if key in m.C_D and cw[name]:
                base = base + cw[name] * m.C_D[key]
        A = Mb[:, :3, :3]; t = Mb[:, :3, 3]
        Pp = np.einsum('nij,nj->ni', A, base) + t
        return local, cw, A, t, base, Pp

    def sagittal(S, goal, by):
        # the direction to ask for, in the sagittal plane, so the arm, swung out of the body by
        # the collision solver, reaches `goal`: an elevation forward (by 'e') or a forward angle,
        # negative back (by 'f'). Asked straight, the solver swings the arm out (asked 90 deg
        # forward it reaches 65-69 deg of forward angle), and a key baked there would play at a
        # fraction of its weight, its neighbour still on
        sg = 1.0 if goal >= 0 else -1.0

        def reached(a):
            local, _ = arm_pose_at(m, S, np.array([0.0, -np.cos(a), sg * np.sin(a)]))
            d = local_dir(m, S, local)
            return float(np.arccos(np.clip(-d[1], -1, 1))) if by == 'e' else sg * float(np.arcsin(np.clip(d[2], -1, 1)))
        lo, hi = 0.0, np.radians(89.5)
        if reached(hi) <= abs(goal):
            lo = hi
        for _ in range(24):
            if hi - lo < 1e-5:
                break
            mid = 0.5 * (lo + hi)
            if reached(mid) < abs(goal):
                lo = mid
            else:
                hi = mid
        a = 0.5 * (lo + hi)
        return np.array([0.0, -np.cos(a), sg * np.sin(a)])

    def bare(A, t):
        # the pose's skin with no corrective on: contact_target builds on it (a key baked before
        # would already have slid and dented the ball, and the target would slide it again); the
        # keys baked before are then taken out of the solve, so the shape at the key is exact
        return np.einsum('nij,nj->ni', A, PB) + t

    for S, s in SIDES:
        zone, root = arm_zone(m, S)
        rest_band = np.zeros(n, bool); rest_band[arm_band(m, S, REST_BAND_U[1])] = True
        # ArmDown: IdleRest must give REST (pR) exactly
        mats, _ = pose_mats(m, m.idle_local)
        rest = sk.unskin(V['pR'], blended(m, mats))
        dd = np.where((zone | root | rest_band)[:, None], rest - PB, 0.0)
        dd[np.abs(dd).max(1) < 1e-7] = 0
        m.C_D['ArmDown_' + S] = dd
        Z = arm_corrective_zone(m, S)
        for name, e in RAISE_KEYS:
            k = name
            local, cw, A, t, base, Pp = pose_at(S, np.array([s * np.sin(e), -np.cos(e), 0.0]))
            Pt = contact_target(m, S, local, bare(A, t))
            c = max(cw[k], 0.05)                  # the solver may stop short of the key: fitted at the weight it plays at
            dl = np.zeros_like(PB)
            dl[Z] = np.linalg.solve(c * A[Z], (Pt - Pp)[Z][..., None])[..., 0]
            dl[np.abs(dl).max(1) < 1e-7] = 0
            m.C_D[name + '_' + S] = dl
            m.key_info[name + '_' + S] = dict(e_deg=round(float(np.degrees(np.arccos(-local_dir(m, S, local)[1]))), 2), driver=round(c, 4), slide=m.slide_step)
        # the forward keys and the back keys: each exact at its key in the sagittal
        # plane, as the arm reaches it (rig.FWD_KEYS elevations forward, rig.BACK_KEYS angles
        # back), where its hat is 1, its family's other key 0 and the raise keys 0 (rig.
        # sagittal_share), ArmDown at its driven value
        from .rig import BACK_KEYS, FWD_KEYS
        for name, goal, by in (('ArmFwdLow', FWD_KEYS[0], 'e'), ('ArmFwdHalf', FWD_KEYS[1], 'e'), ('ArmFwdMid', FWD_KEYS[2], 'e'),
                               ('ArmFwd', FWD_KEYS[3], 'e'),
                               ('ArmBackHalf', -BACK_KEYS[0], 'f'), ('ArmBack', -BACK_KEYS[1], 'f'), ('ArmBackFar', -BACK_KEYS[2], 'f')):
            local, cw, A, t, base, Pp = pose_at(S, sagittal(S, goal, by))
            Pt = contact_target(m, S, local, bare(A, t))
            c = max(cw[name], 0.05)
            df = np.zeros_like(PB)
            df[Z] = np.linalg.solve(c * A[Z], (Pt - Pp)[Z][..., None])[..., 0]
            df[np.abs(df).max(1) < 1e-7] = 0
            m.C_D[name + '_' + S] = df
            d = local_dir(m, S, local)
            m.key_info[name + '_' + S] = dict(e_deg=round(float(np.degrees(np.arccos(np.clip(-d[1], -1, 1)))), 2),
                                              f_deg=round(float(np.degrees(np.arcsin(np.clip(d[2], -1, 1)))), 2),
                                              driver=round(c, 4), weights={k: round(v, 3) for k, v in cw.items() if v},
                                              slide=m.slide_step)
        log('correctives', S, {k: round(float(np.abs(m.C_D[k + '_' + S]).max()), 4) for k in ARM_KEYS_})


def local_dir(m, S, local):
    return m.sk.pose_world(local)['UpperArm_' + S][:3, :3] @ Y


# ==================================================================== normals
def normals_and_targets(m):
    V = m.V; T = m.T; PB = V['pB']
    wk = weld_key(PB, 1e-7)
    N = vertex_normals(PB, T, wk)
    # SRC normals where the surface is SRC's own; recomputed on new skin and one ring around it
    keep_src = (V['src'] >= 0) & ~np.r_[m.lip_band | m.unfold_band, np.zeros(len(V['src']) - len(m.lip_band), bool)]
    new = ~keep_src
    # the socket lining turns in at the rim, a crease: its own normals, and the rim keeps SRC's
    sock = V['tag'] == TAG['socket']
    Ts = T[sock[T].all(1)]
    near = np.zeros(len(PB), bool)
    tn = (new & ~sock)[T].any(1)
    near[T[tn].ravel()] = True
    # SRC verts sharing a position with the stitch also take the recomputed normal
    nearw = np.zeros(wk.max() + 1, bool); nearw[wk[near]] = True
    near = nearw[wk]
    Nout = V['nrm'].copy()
    Nout[near | new] = N[near | new]
    Nout[sock] = vertex_normals(PB, Ts)[sock]
    m.N = Nout
    m.wk = wk
    D = dict(m.D); D.update(m.C_D)
    m.targets = {}
    for name, d in D.items():
        if not np.any(d):
            m.targets[name] = (np.zeros_like(PB), np.zeros_like(PB)); continue
        if name in ('Mouth_Open', 'Smile'):
            dn = np.zeros_like(PB)
            s = V['src'] >= 0
            dn[s] = m.src.target_nrm[name][V['src'][s]]
            moved = np.abs(d).max(1) > 0
            Nm = vertex_normals(PB + d, T, wk)
            # SRC's own normal deltas, except where the skin no longer moves as SRC's does
            fix = (new | m.mouth_relaxed) & moved
            dn[fix] = Nm[fix] - Nout[fix]
        else:
            Nm = vertex_normals(PB + d, T, wk)
            moved = np.zeros(len(PB), bool)
            mv = np.abs(d).max(1) > 0
            # a moved vertex changes the normals of its neighbours too
            tm = mv[T].any(1); moved[T[tm].ravel()] = True
            dn = np.where(moved[:, None], Nm - N, 0.0)
        if np.abs(d[sock]).max() > 0:
            dn[sock] = (vertex_normals(PB + d, Ts) - vertex_normals(PB, Ts))[sock]
        else:
            dn[sock] = 0.0
        m.targets[name] = (d, dn)
    # void
    VV, VT = m.void_V, m.void_T
    Nv = vertex_normals(VV, VT)
    # normals face into the pocket (the triangles are wound that way)
    m.void_N = Nv
    m.void_targets = {}
    for name in m.targets:
        d = m.void_D.get(name)
        if d is None or not np.any(d):
            m.void_targets[name] = (np.zeros_like(VV), np.zeros_like(VV)); continue
        Nm = vertex_normals(VV + d, VT)
        m.void_targets[name] = (d, Nm - Nv)


# ==================================================================== export
def export(m, path):
    from .export import BODY_TARGETS, write_glb
    src = m.src; sk = m.sk
    J, Wt = m.weights
    head = sk.index['Head']
    p0 = dict(material='Material_0', pos=m.V['pB'], nrm=m.N, uv=m.V['uv'], col=m.V['col'], joints=J, weights=Wt,
              idx=m.T, targets={k: m.targets[k] for k in BODY_TARGETS})
    nv = len(m.void_V)
    vj = np.zeros((nv, 4), np.uint16); vj[:, 0] = head
    vw = np.zeros((nv, 4), np.float32); vw[:, 0] = 1
    p2 = dict(material='T3_Mouth_Void', pos=m.void_V, nrm=m.void_N, joints=vj, weights=vw, idx=m.void_T,
              targets={k: m.void_targets[k] for k in BODY_TARGETS})
    lids = {}
    for S in 'LR':
        L = dict(src.lids[S])
        n = len(L['pos'])
        L['joints'] = np.zeros((n, 4), np.uint16); L['joints'][:, 0] = head
        L['weights'] = np.zeros((n, 4), np.float32); L['weights'][:, 0] = 1
        L['pos'] = L['pos32']; L['col'] = L['col']
        lids[S] = L
    from .gltf_io import mat_to_quat
    idle = {n: mat_to_quat(R) for n, R in m.idle_local.items()}
    m.idle_q = idle
    size, jnode = write_glb(path, src, sk, [p0, p2], lids, idle)
    log('wrote', path, '%.2f MB' % (size / 1e6))
    return size
