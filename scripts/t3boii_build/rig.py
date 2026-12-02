"""The 79-bone skeleton of RIG_CONTRACT §2: names, parents, head/tail/roll in BIND, the IdleRest
rotation, pose evaluation (forward kinematics) and linear-blend skinning in numpy."""
import numpy as np

from .geom import rot_axis, unit
from .gltf_io import mat_to_quat, quat_to_mat

FINGER_NAMES = ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky']
TOE_NAMES = ['Toe1', 'Toe2', 'Toe3', 'Toe4', 'Toe5']


def bone_order():
    """Names in skin order with parents (parents always come first)."""
    order = [('Root', None), ('Hips', 'Root'), ('Spine', 'Hips'), ('Chest', 'Spine'), ('Head', 'Chest')]
    for S in 'LR':
        order += [('EyeSocket_' + S, 'Head'), ('Eye_' + S, 'EyeSocket_' + S)]
    for S in 'LR':
        order += [('Clavicle_' + S, 'Chest'), ('UpperArm_' + S, 'Clavicle_' + S),
                  ('UpperArmTwist_' + S, 'UpperArm_' + S), ('Forearm_' + S, 'UpperArm_' + S),
                  ('ForearmTwist_' + S, 'Forearm_' + S), ('Hand_' + S, 'Forearm_' + S)]
        for f in FINGER_NAMES:
            order += [('%s_01_%s' % (f, S), 'Hand_' + S), ('%s_02_%s' % (f, S), '%s_01_%s' % (f, S)),
                      ('%s_03_%s' % (f, S), '%s_02_%s' % (f, S))]
    for S in 'LR':
        order += [('Thigh_' + S, 'Hips'), ('Shin_' + S, 'Thigh_' + S), ('Foot_' + S, 'Shin_' + S),
                  ('ToeBase_' + S, 'Foot_' + S)]
        for t in TOE_NAMES:
            order += [('%s_01_%s' % (t, S), 'ToeBase_' + S), ('%s_02_%s' % (t, S), '%s_01_%s' % (t, S))]
    return order


def frame(head, tail, zdir):
    """Blender bone frame: Y head->tail, Z toward zdir made perpendicular (align_roll), X = Y x Z."""
    y = unit(np.asarray(tail, float) - head)
    z = np.asarray(zdir, float); z = unit(z - np.dot(z, y) * y)
    x = np.cross(y, z)
    return np.stack([x, y, z], 1)      # columns


class Skeleton:
    def __init__(self):
        self.order = bone_order()
        self.names = [n for n, _ in self.order]
        self.parent = dict(self.order)
        self.index = {n: i for i, n in enumerate(self.names)}
        self.head = {}; self.tail = {}; self.zdir = {}
        self.no_deform = {'Root', 'EyeSocket_L', 'EyeSocket_R'}

    def set(self, name, head, tail, zdir):
        self.head[name] = np.asarray(head, float); self.tail[name] = np.asarray(tail, float)
        self.zdir[name] = np.asarray(zdir, float)

    def finalize(self):
        """World bind matrices (4x4) and local TRS."""
        missing = [n for n in self.names if n not in self.head]
        assert not missing, missing
        self.R = {}; self.W = {}
        for n in self.names:
            R = frame(self.head[n], self.tail[n], self.zdir[n])
            M = np.eye(4); M[:3, :3] = R; M[:3, 3] = self.head[n]
            self.R[n] = R; self.W[n] = M
        self.local = {}
        for n in self.names:
            p = self.parent[n]
            L = self.W[n] if p is None else np.linalg.inv(self.W[p]) @ self.W[n]
            self.local[n] = L
        self.bind_q = {n: mat_to_quat(self.local[n][:3, :3]) for n in self.names}
        self.bind_t = {n: self.local[n][:3, 3].copy() for n in self.names}

    def length(self, n):
        return float(np.linalg.norm(self.tail[n] - self.head[n]))

    def pose_world(self, local_rot=None):
        """World matrices for a pose given absolute local rotation matrices for some bones
        (others keep their BIND local rotation)."""
        local_rot = local_rot or {}
        Wp = {}
        for n in self.names:
            L = self.local[n].copy()
            if n in local_rot:
                L[:3, :3] = local_rot[n]
            p = self.parent[n]
            Wp[n] = L if p is None else Wp[p] @ L
        return Wp

    def skin_mats(self, Wp):
        return np.stack([Wp[n] @ np.linalg.inv(self.W[n]) for n in self.names])

    def lbs(self, V, J, Wt, mats):
        """Linear blend skinning: V (n,3), J (n,4) joint ids, Wt (n,4) weights, mats (nb,4,4)."""
        M = np.einsum('nk,nkij->nij', Wt, mats[J])
        return np.einsum('nij,nj->ni', M[:, :3, :3], V) + M[:, :3, 3], M

    def unskin(self, P, M):
        """Inverse of lbs for given blended matrices M (n,4,4): rest positions that map to P."""
        A = M[:, :3, :3]; t = M[:, :3, 3]
        return np.linalg.solve(A, (P - t)[..., None])[..., 0]

    # ---------------------------------------------------------------- local-axis helpers
    def rest_local(self, n):
        return self.local[n][:3, :3]

    def local_after(self, n, Rdelta):
        """BIND local rotation post-multiplied by a local-axis rotation."""
        return self.local[n][:3, :3] @ Rdelta


# IdleRest's relaxed curl (flex on local X, rad, per _01/_02/_03). BIND keeps each phalanx within
# 19 deg of its hand (the 0.94 axis check), so the rest of the hanging hand's curl lives here; the
# little finger curls most, like a hand at rest
IDLE_CURL = {'Thumb': (0.04, 0.12, 0.18), 'Index': (0.20, 0.30, 0.16), 'Middle': (0.24, 0.34, 0.18),
             'Ring': (0.28, 0.38, 0.20), 'Pinky': (0.32, 0.42, 0.22)}
# §5.6 per digit: max flex _01/_02/_03 on top of IdleRest, spread at _01 per w, finger factor,
# spread at _01 per c. The finger maxima are the old fist from BIND (c·factor·max clamped to max)
# less IdleRest's curl, so c = 1 makes the same fist. The thumb's metacarpal swings out of the palm
# (negative flex) and abducts as the fingers close, so in a fist it wraps across their front
# instead of lying under them
HAND_TABLE = {'Index': (1.03, 1.12, 0.77, 0.20, 0.9, 0.0), 'Middle': (1.01, 1.11, 0.77, 0.0, 1.0, 0.0),
              'Ring': (0.97, 1.07, 0.75, -0.12, 1.05, 0.0), 'Pinky': (0.93, 1.03, 0.73, -0.28, 1.1, 0.0),
              'Thumb': (-0.44, 0.48, 0.72, 0.35, 1.0, 1.0)}


def hand_flex(c, w, row):
    """§5.6 flex (_01, _02, _03) and _01 spread of one digit for curl c and spread w."""
    m1, m2, m3, sp, fac, spc = row
    # the thumb swings clear first (its _01 and abduction at twice the pace) and folds over the
    # closed fingers last (its _02 and _03 on c squared)
    cp = max(c, 0.0)
    lead, lag = (min(1.0, 2.0 * cp), cp * cp) if spc else (cp, cp)
    if c >= 0:
        fl = [float(np.clip(cc * fac * mx, min(0.0, mx), max(0.0, mx))) for cc, mx in ((lead, m1), (lag, m2), (lag, m3))]
    else:
        fl = [c * 0.5, c * 0.1, c * 0.15]
    return fl, sp * w + spc * lead


def Rx(a): return rot_axis([1, 0, 0], a)
def Ry(a): return rot_axis([0, 1, 0], a)
def Rz(a): return rot_axis([0, 0, 1], a)


# ---------------------------------------------------------------- §5.4 and §5.5 maths (python port)
def soft_ramp(v, k):
    if v <= 0:
        return 0.0
    return v * v / (2 * k) if v < k else v - k / 2


CLAVICLE_RAISE, CLAVICLE_FORWARD, CLAVICLE_ACROSS = 0.28, 0.18, 0.25


def arm_angles(dir_, s):
    e = np.arccos(np.clip(-dir_[1], -1, 1))
    f = np.arcsin(np.clip(dir_[2], -1, 1))
    x = np.arcsin(np.clip(-s * dir_[0], -1, 1))
    return e, f, x


def clavicle_local(dir_, s):
    e, f, x = arm_angles(dir_, s)
    elevate = CLAVICLE_RAISE * soft_ramp(e - np.pi / 2, 0.25)
    protract = CLAVICLE_FORWARD * soft_ramp(f - 0.35, 0.20) + CLAVICLE_ACROSS * soft_ramp(x, 0.15)
    return Rz(-s * protract) @ Rx(elevate), elevate, protract


# the raised arm's pose-space keys (name, elevation in rad): ArmSide at the side, ArmUp just before
# a raised arm meets the ball (122 deg), ArmHigh where it lies along it, ArmRaise overhead. Their
# drivers are hats over the elevation e (a partition of unity from E_SIDE up), so between two keys
# the shoulder is the linear blend of their shapes, and at a key exactly its own. Below E_SIDE,
# ArmSide ramps from 0 at the bind elevation e_A
RAISE_KEYS = (('ArmSide', np.radians(95.0)), ('ArmUp', np.radians(122.0)), ('ArmHigh', np.radians(143.0)),
              ('ArmRaise', np.radians(165.0)))


def raise_hats(e, eA):
    knots = [eA] + [k for _, k in RAISE_KEYS]
    out = {}
    for i, (name, k) in enumerate(RAISE_KEYS):
        lo, hi = knots[i], (knots[i + 2] if i + 2 < len(knots) else None)
        if e <= k:
            w = (e - lo) / (k - lo)
        else:
            w = 1.0 if hi is None else (hi - e) / (hi - k)
        out[name] = float(np.clip(w, 0, 1))
    return out


def arm_azimuth(dir_, s):
    """The arm's heading round the vertical (rad): 0 straight out from his side, +90 deg forward,
    -90 deg back (rest-body frame)."""
    return float(np.arctan2(dir_[2], s * dir_[0]))


def sagittal_share(dir_, s, e):
    """How far the arm has turned from his side (the frontal plane, where the raise keys are
    baked) toward his front or back: (forward, back), each 0 within AZ_SPLIT[0] of his side and 1
    from AZ_SPLIT[1] on to as far past straight ahead (behind), smoothstepped; the forward share fades out as the arm rises from
    FWD_FADE[0] to FWD_FADE[1] (raised that far the arm lies along the ball, whichever way it
    points, and the raise keys hold the shoulder)."""
    az = arm_azimuth(dir_, s)
    a0, a1 = AZ_SPLIT

    def share(toward):
        # by the angle from straight ahead (or behind), so an arm turned on past it, across his
        # body, falls back to the raise keys and the two shares never meet
        d = abs(np.arctan2(np.sin(az - toward), np.cos(az - toward)))
        t = float(np.clip((np.pi / 2 - a0 - d) / (a1 - a0), 0, 1))
        return t * t * (3 - 2 * t)
    t = float(np.clip((e - FWD_FADE[0]) / (FWD_FADE[1] - FWD_FADE[0]), 0, 1))
    return share(np.pi / 2) * (1 - t * t * (3 - 2 * t)), share(-np.pi / 2)


def arm_correctives(dir_, s, eA, eI):
    """{corrective name: weight} for one arm (names without the side suffix). ArmDown over the
    elevation, as the arm comes to rest; the raise keys over the elevation too, weighted by how
    nearly the arm points out from his side; ArmFwdLow, ArmFwdHalf, ArmFwdMid and ArmFwd over the elevation, weighted by
    how nearly it points forward (so a forward arm never takes a raise key's shape on top of its
    own); ArmBackHalf, ArmBack and ArmBackFar over the backward angle."""
    e, f, _ = arm_angles(dir_, s)
    fw, bk = sagittal_share(dir_, s, e)
    out = dict(ArmDown=float(np.clip((eA - e) / (eA - eI), 0, 1)))
    out.update({k: (1 - fw - bk) * w for k, w in raise_hats(e, eA).items()})
    out.update({k: fw * w for k, w in hats(e, (0.0,) + FWD_KEYS, ('ArmFwdLow', 'ArmFwdHalf', 'ArmFwdMid', 'ArmFwd')).items()})
    out.update(hats(-f, (0.0,) + BACK_KEYS, ('ArmBackHalf', 'ArmBack', 'ArmBackFar')))
    return out


def hats(v, knots, names):
    """Hat weights over v on knots (the first is where the first hat starts from 0), one per name
    on knots[1:]: each 1 at its knot, falling to 0 at its neighbours', the last held at 1 beyond."""
    out = {}
    for i, name in enumerate(names):
        lo, k = knots[i], knots[i + 1]
        hi = knots[i + 2] if i + 2 < len(knots) else None
        w = (v - lo) / (k - lo) if v <= k else (1.0 if hi is None else (hi - v) / (hi - k))
        out[name] = float(np.clip(w, 0, 1))
    return out


# the arm reaching forward: ArmFwdLow keyed at 25 deg of elevation, ArmFwdHalf at 45, ArmFwdMid at
# 64, ArmFwd at 83, hats over the elevation on the knots 0, 25, 45, 64, 83 (ArmFwd whole beyond),
# times the forward share (keys 38 deg apart folded the crease between them; so did ArmDown and a
# first key at 45, both half on under the hug's arms at 27). Elevation,
# not the forward angle: the collision solver swings a forward arm out of the body, so asked for
# 90 deg forward it reaches only 65 (right) to 69 (left) deg of forward angle, which stops
# growing while the arm still moves; its elevation keeps rising, to 84-86 deg there
FWD_KEYS = (np.radians(25.0), np.radians(45.0), np.radians(64.0), np.radians(83.0))

# the split between the raise keys and the forward ones by the arm's heading (rad): the forward
# keys' own poses head 66-73 deg forward (swung out of the body), the raise keys' 0
AZ_SPLIT = (np.radians(25.0), np.radians(60.0))
# above this elevation (rad) the forward share fades out to the raise keys
FWD_FADE = (np.radians(95.0), np.radians(122.0))

# the arm swung back: ArmBackHalf keyed at 0.3 rad of backward angle (f = -0.3), ArmBack at 0.6,
# ArmBackFar at 0.95 (the ragdoll swings an arm back to about 1.0); hats on the knots 0, 0.3, 0.6,
# 0.95 (ArmBackFar whole beyond), each as the arm reaches it
BACK_KEYS = (0.3, 0.6, 0.95)


# the hip: LegHalf keyed at LEG_HALF_KEY of forward flexion of the thigh (rad), LegFwd at
# LEG_FWD_KEY; the flexion is measured from the thigh's bind direction in the Hips frame, about its
# X (forward only). Hats on the knots 0, LEG_HALF_KEY, LEG_FWD_KEY: LegHalf ramps in to its key and
# out to LegFwd's, LegFwd ramps in from LegHalf's key and holds at 1 beyond its own
LEG_HALF_KEY = 0.6
LEG_FWD_KEY = 1.2


def leg_flex(thigh_dir_hips, bind_dir_hips):
    f = np.arctan2(thigh_dir_hips[2], -thigh_dir_hips[1])
    f0 = np.arctan2(bind_dir_hips[2], -bind_dir_hips[1])
    return float(f - f0)


def leg_correctives(thigh_dir_hips, bind_dir_hips):
    fl = leg_flex(thigh_dir_hips, bind_dir_hips)
    h, k = LEG_HALF_KEY, LEG_FWD_KEY
    half = fl / h if fl <= h else (k - fl) / (k - h)
    return dict(LegHalf=float(np.clip(half, 0, 1)), LegFwd=float(np.clip((fl - h) / (k - h), 0, 1)))


LEG_KEYS = ('LegHalf', 'LegFwd')


ARM_KEYS = ('ArmDown',) + tuple(n for n, _ in RAISE_KEYS) + ('ArmFwdLow', 'ArmFwdHalf', 'ArmFwdMid', 'ArmFwd', 'ArmBackHalf', 'ArmBack', 'ArmBackFar')


def twist_angle(q):
    x, y, z, w = q
    if np.hypot(y, w) < 1e-6:
        return 0.0
    return 2 * np.arctan2(y, w)


def solve_arm(sk, s, Qt, local_extra=None):
    """§5.4: given the world rotation Qt (3x3, rest-body frame) the animation wants for
    UpperArm_X, return local rotations for Clavicle_X and UpperArm_X with the shrug."""
    S = 'L' if s > 0 else 'R'
    dir_ = Qt @ np.array([0, 1.0, 0])
    Lc, el, pr = clavicle_local(dir_, s)
    cl = 'Clavicle_' + S; ua = 'UpperArm_' + S
    Wrest = sk.pose_world()  # BIND world
    # rest.wq in t3boii.js is IdleRest's world rotation; Clavicle's parents are not in IdleRest,
    # so the clavicle's rest world rotation equals BIND's.
    Rc_rest = Wrest[cl][:3, :3]
    Qc = Rc_rest @ Lc
    clav_local = sk.local[cl][:3, :3] @ Lc
    # UpperArm world = Qt  =>  local = Qc^-1 Qt
    ua_local = Qc.T @ Qt
    return {cl: clav_local, ua: ua_local}, dict(elevate=el, protract=pr, dir=dir_)
