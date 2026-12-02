"""Self-collision: the arms against his egg.

The body is one analytical ellipsoid, rigid with `Head` (the whole ball above the hips is 100 %
Head). Each arm is a chain of elliptic cross-sections ("stations") measured from the bind mesh:
a station sits on a bone at a fraction t of its length, offset (ox, oz) in the bone's X/Z, with
half extents (hx, hz) along the bone's X and Z. A station's reach toward the body is the
ellipse's support distance along the body's normal there, so oval arms keep their shape.

The solver (`solve`) is the one Stage 3 ports to `t3boii-rig.js`: each round, every station at
or near the body gives one linear constraint on a small rotation of the upper arm about the
shoulder joint, the smallest rotation meeting them all is taken (`min_rotation`), and the clavicle
shrug is re-solved. A raised upper arm may lie in the ball's side (`raise_share`), so the clamp
keeps the arm out of the body without capping how high it goes. Everything is continuous in the
input pose, so nothing pops."""
import numpy as np

from .geom import rot_axis, unit

# the upper arm's stations start at its top ring (limbs.ARM_TOP_U[0] = 0.48), where the collar ends:
# from there on the arm is a rigid tube, and a root sunk in the ball folds the collar over it
UA_T0 = 0.50
SKIN = 0.0015         # clearance the solver leaves (m)
TOL = 0.0002


# ------------------------------------------------------------------ the ellipsoid
def fit_ellipsoid(P, iters=400):
    """Smallest-misfit axis-aligned ellipsoid that holds every point of P (an envelope): least
    squares on the signed residual, with a steep price on points left outside."""
    A = np.c_[P ** 2, P]
    x = np.linalg.lstsq(A, np.ones(len(P)), rcond=None)[0]
    a, b, c, d, e, f = x
    C = np.array([-d / (2 * a), -e / (2 * b), -f / (2 * c)])
    k = 1 + a * C[0] ** 2 + b * C[1] ** 2 + c * C[2] ** 2
    R = np.sqrt(k / np.array([a, b, c]))

    def resid(p):
        C, R = p[:3], p[3:]
        q = (P - C) / R
        nq = np.linalg.norm(q, axis=1)
        g = np.linalg.norm(q / R, axis=1) / nq
        return (nq - 1) / g                       # first-order signed distance (m)

    def obj(p):
        r = resid(p)
        return float((np.minimum(r, 0) ** 2).mean() + 400.0 * (np.maximum(r, 0) ** 2).mean())
    p = nelder_mead(obj, np.r_[C, R], step=0.01)
    # close the last fraction of a millimetre exactly: scale the radii until nothing is outside
    r = resid(p)
    if r.max() > 0:
        p[3:] *= 1 + r.max() / p[3:].min()
    return p[:3], p[3:]


def nelder_mead(f, x0, step=0.01, iters=6000, tol=1e-14):
    """Plain Nelder-Mead (numpy only: Blender's Python has no scipy). Deterministic."""
    n = len(x0)
    X = np.vstack([x0] + [x0 + step * np.eye(n)[i] for i in range(n)])
    F = np.array([f(x) for x in X])
    for _ in range(iters):
        o = np.argsort(F); X, F = X[o], F[o]
        if F[-1] - F[0] < tol:
            break
        c = X[:-1].mean(0)
        xr = c + (c - X[-1]); fr = f(xr)
        if fr < F[0]:
            xe = c + 2 * (c - X[-1]); fe = f(xe)
            X[-1], F[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < F[-2]:
            X[-1], F[-1] = xr, fr
        else:
            xc = c + 0.5 * (X[-1] - c); fc = f(xc)
            if fc < F[-1]:
                X[-1], F[-1] = xc, fc
            else:
                X[1:] = X[0] + 0.5 * (X[1:] - X[0])
                F[1:] = [f(x) for x in X[1:]]
    return X[np.argmin(F)]


def ellipsoid_distance(c, R, p):
    """First-order signed distance of points p (n,3) to the ellipsoid, and its outward normal."""
    q = (p - c) / R
    nq = np.linalg.norm(q, axis=-1)
    gr = q / R / np.maximum(nq, 1e-12)[..., None]
    g = np.linalg.norm(gr, axis=-1)
    return (nq - 1) / g, gr / g[..., None]


# ------------------------------------------------------------------ the arm's stations
def measure_stations(sk, S, P, sel_by_label, n_ua=6, n_fa=8, n_hand=4):
    """Stations for one arm from bind positions P. sel_by_label(label) -> bool mask of that
    arm's vertices with that part label ('arm', 'palm', 'thumb', 'index', ...)."""
    out = []
    arm = sel_by_label('arm') | sel_by_label('palm')

    def section(bone, t, mask, slab=0.005, reach=0.12):
        W = sk.W[bone]; L = sk.length(bone)
        R = W[:3, :3]; o = W[:3, 3] + t * L * R[:, 1]
        d = P[mask] - o
        y = d @ R[:, 1]; x = d @ R[:, 0]; z = d @ R[:, 2]
        near = (np.abs(y) < slab) & (np.hypot(x, z) < reach)
        if near.sum() < 8:
            return None
        x, z = x[near], z[near]
        ox, oz = 0.5 * (x.max() + x.min()), 0.5 * (z.max() + z.min())
        return dict(bone=bone, t=round(float(t), 4), ox=float(ox), oz=float(oz),
                    hx=float(0.5 * (x.max() - x.min())), hz=float(0.5 * (z.max() - z.min())))
    for t in np.linspace(UA_T0, 1.0, n_ua):
        st = section('UpperArm_' + S, t, arm)
        if st:
            out.append(st)
    for t in np.linspace(0.0, 1.0, n_fa)[1:]:
        st = section('Forearm_' + S, t, arm)
        if st:
            out.append(st)
    for t in np.linspace(0.15, 1.0, n_hand):
        st = section('Hand_' + S, t, sel_by_label('palm'), slab=0.006, reach=0.09)
        if st:
            out.append(st)
    for F, lab in (('Thumb', 'thumb'), ('Index', 'index'), ('Middle', 'middle'), ('Ring', 'ring'), ('Pinky', 'pinky')):
        mask = sel_by_label(lab)
        for i in (1, 2, 3):
            for t in ((0.5, 1.0) if i == 3 else (0.5,)):
                st = section('%s_0%d_%s' % (F, i, S), t, mask, slab=0.003, reach=0.03)
                if st:
                    out.append(st)
    return out


def station_points(Wp, sk, stations):
    """World centres, X and Z axes of every station for a posed skeleton Wp."""
    C = []; X = []; Z = []; H = []
    for st in stations:
        W = Wp[st['bone']]; R = W[:3, :3]
        c = W[:3, 3] + R @ np.array([st['ox'], st['t'] * sk.length(st['bone']), st['oz']])
        C.append(c); X.append(R[:, 0]); Z.append(R[:, 2]); H.append((st['hx'], st['hz']))
    return np.array(C), np.array(X), np.array(Z), np.array(H)


def arm_sdf(Wp, sk, stations, P, S, from_root=False):
    """Signed distance (m, < 0 inside) from points P to a posed arm, from its stations: the arm is
    swept between consecutive station ellipses along the chain upper arm -> forearm -> palm, each
    point measured against the ellipse interpolated at its closest place on the centre line. Points
    whose closest place is before the first station (the root, the collar's) or past the last get
    +inf. from_root: the first station's ellipse is carried back to the shoulder joint, so the root
    counts too. Also returns the outward direction from the centre line."""
    rows = [i for i, st in enumerate(stations) if st['bone'].split('_')[0] in ('UpperArm', 'Forearm', 'Hand')]
    sts = [stations[i] for i in rows]
    if from_root:
        sts = [dict(sts[0], t=0.0)] + sts
    C, X, Z, H = station_points(Wp, sk, sts)
    P = np.atleast_2d(P)
    best = np.full(len(P), np.inf); outdir = np.zeros_like(P)
    for k in range(len(C) - 1):
        a, b = C[k], C[k + 1]; ab = b - a; L2 = ab @ ab
        if L2 < 1e-10:
            continue
        t = ((P - a) @ ab) / L2
        inside = (t >= 0) & (t <= 1)
        tt = np.clip(t, 0, 1)
        c = a + tt[:, None] * ab
        rv = P - c; r = np.linalg.norm(rv, axis=1); u = rv / np.maximum(r, 1e-9)[:, None]
        Xi = unit((1 - tt)[:, None] * X[k] + tt[:, None] * X[k + 1])
        Zi = unit((1 - tt)[:, None] * Z[k] + tt[:, None] * Z[k + 1])
        hx = (1 - tt) * H[k, 0] + tt * H[k + 1, 0]; hz = (1 - tt) * H[k, 1] + tt * H[k + 1, 1]
        # the ellipse's radius toward u (its polar form)
        cx = (u * Xi).sum(1); cz = (u * Zi).sum(1)
        cs = np.hypot(cx, cz) + 1e-9
        rad = 1.0 / np.sqrt((cx / cs / hx) ** 2 + (cz / cs / hz) ** 2)
        sd = r - rad
        # joints between segments: a point just past the end of one is the next one's
        ok = inside | ((k > 0) & (t < 0) & (t > -0.3)) | ((k < len(C) - 2) & (t > 1) & (t < 1.3))
        sd = np.where(ok, sd, np.inf)
        bt = sd < best
        best[bt] = sd[bt]; outdir[bt] = u[bt]
    return best, outdir


def rest_share(Wp, S, body):
    """How much of each station's rest contact is allowed: SRC's hanging arm is fused to the
    ball's side, so at IdleRest the upper arm touches it. The allowance fades with the arm's
    elevation exactly like ArmDown's driver, to 0 at the bind elevation and above."""
    d = Wp['UpperArm_' + S][:3, 1]
    e = np.arccos(np.clip(-d[1], -1, 1))
    eA, eI = body['eA'], body['eI'][S]
    return float(np.clip((eA - e) / (eA - eI), 0, 1))


def raise_share(Wp, S):
    """How raised the upper arm is: 0 at or below RAISE_FROM elevation, 1 at RAISE_FULL and above
    (smoothstep). A raised upper arm lies along the ball's side (at 160 deg it is tangent to the
    ball at the shoulder, so its surface cannot clear the ball at any forward angle): the upper arm and the
    elbow may lie in the ball's side (each station's raise_allow), and the ArmRaise corrective
    dents the ball under them."""
    d = Wp['UpperArm_' + S][:3, 1]
    e = np.arccos(np.clip(-d[1], -1, 1))
    t = np.clip((e - RAISE_FROM) / (RAISE_FULL - RAISE_FROM), 0, 1)
    return float(t * t * (3 - 2 * t))


RAISE_FROM = np.radians(95.0)
RAISE_FULL = np.radians(140.0)


def penetration(Wp, sk, stations, body, S=None):
    """Depth of each station into the body (m, > 0 inside), less its allowances, and the
    body normal there. body: dict(c, r) in BIND world; it rides with Head."""
    Mh = Wp['Head'] @ np.linalg.inv(sk.W['Head'])
    c = Mh[:3, :3] @ body['c'] + Mh[:3, 3]
    C, X, Z, H = station_points(Wp, sk, stations)
    # into the ellipsoid's own frame (its axes turn with the head)
    Rh = Mh[:3, :3]
    d, n = ellipsoid_distance(np.zeros(3), body['r'], (C - c) @ Rh)
    n = n @ Rh.T
    reach = np.sqrt((H[:, 0] * (X * n).sum(1)) ** 2 + (H[:, 1] * (Z * n).sum(1)) ** 2)
    pen = reach + SKIN - d
    if S is not None:
        rest = rest_share(Wp, S, body) * np.array([st.get('rest_allow', 0.0) for st in stations])
        up = raise_share(Wp, S) * np.array([st.get('raise_allow', 0.0) for st in stations])
        pen = pen - np.maximum(np.maximum(rest, up), np.array([st.get('root_allow', 0.0) for st in stations]))
    return pen, n, C


def min_rotation(A, b, sweeps=60):
    """The smallest rotation vector w with A w >= b (rows a_i = lever_i x n_i, b_i = depth_i):
    Hildreth's dual coordinate ascent for min |w|^2 / 2 subject to A w >= b. Deterministic, a few
    lines in JS, and continuous in its input, so the arm never jumps between stations."""
    lam = np.zeros(len(b)); w = np.zeros(3)
    nn = (A * A).sum(1)
    for _ in range(sweeps):
        for i in range(len(b)):
            if nn[i] < 1e-12:
                continue
            new = max(0.0, lam[i] + (b[i] - A[i] @ w) / nn[i])
            w = w + (new - lam[i]) * A[i]
            lam[i] = new
    return w


def solve(sk, s, Qt, local, body, stations, solve_arm, iters=12):
    """Swing the upper arm (world rotation Qt, rest-body frame) out of the body. local: the
    pose's other local rotations (elbow, hand, fingers), kept. Returns (Qt, shrug local rotations,
    info). solve_arm(sk, s, Qt) -> ({Clavicle, UpperArm local}, info) is §5.4's shrug.

    Each round linearises every penetrating station (a station at lever l from the shoulder moves
    by w x l, so along the body normal n by (l x n) . w) and takes the smallest rotation w that
    clears them all at once (min_rotation), so the stations move straight out along the body's
    normal, sliding round its surface, never back and forth between two of them."""
    S = 'L' if s > 0 else 'R'
    pushed = 0.0
    for _ in range(iters):
        sol, info = solve_arm(sk, s, Qt)
        L = dict(local); L.update(sol)
        Wp = sk.pose_world(L)
        pen, n, C = penetration(Wp, sk, stations, body, S)
        if pen.max() <= TOL:
            break
        J = Wp['UpperArm_' + S][:3, 3]
        act = pen > -0.01              # those touching or near: they must not be pushed in
        A = np.cross(C[act] - J, n[act])
        w = min_rotation(A, np.where(pen[act] > 0, pen[act] * 1.02 + TOL, pen[act]))
        ang = float(np.linalg.norm(w))
        if ang < 1e-9:
            break
        Qt = rot_axis(w / ang, ang) @ Qt
        pushed += ang
    sol, info = solve_arm(sk, s, Qt)
    info = dict(info, collision_push_rad=float(pushed))
    return Qt, sol, info


# ------------------------------------------------------------------ the report for Stage 3
def report(m):
    """Everything t3boii-rig.js needs to run `solve`: the ellipsoid in the Head and Chest bind
    frames, every station, each limb segment's capsule radius, and the constants."""
    sk = m.sk; b = m.body
    out = dict(
        solver=('at most %d rounds: re-solve the clavicle shrug (RIG_CONTRACT 5.4) for Qt; pen per station; stop if '
                'max(pen) <= tol. J = UpperArm head; every station with pen > -0.01 m gives a row a_i = (C_i - J) x n_i and '
                'b_i = 1.02 pen_i + tol (pen_i where pen_i <= 0, so a station near the skin is not pushed in); w = the '
                'smallest rotation with A w >= b (Hildreth: lam = 0, w = 0, %d sweeps of, for each row, lam_i\' = '
                'max(0, lam_i + (b_i - a_i.w)/|a_i|^2), w += (lam_i\' - lam_i) a_i); Qt = R(w/|w|, |w|) Qt. '
                'pen = reach + skin - d - max(rest_share * rest_allow, raise_share * raise_allow, root_allow), d the '
                'first-order signed distance (|q| - 1)/|grad| with q = R^-1 (p - c) / r, reach = sqrt((hx X.n)^2 + '
                '(hz Z.n)^2) over the station ellipse (X, Z its bone axes), rest_share = clamp01((e_A - e)/(e_A - e_I)) '
                '(ArmDown\'s driver), raise_share = smoothstep((e - %.0f deg)/(%.0f - %.0f deg)) of the upper arm\'s '
                'elevation e (a raised upper arm lies along the ball\'s side, its stations allowed raise_allow into the '
                'envelope); root_allow (0 where absent) is the root stations\' slack, how far the ellipsoid stands off '
                'the skin round the socket, tapering to 0 by the elbow. The ellipsoid rides with Head.'
                % (12, 60, np.degrees(RAISE_FROM), np.degrees(RAISE_FULL), np.degrees(RAISE_FROM))),
        raise_from_rad=float(RAISE_FROM), raise_full_rad=float(RAISE_FULL), hildreth_sweeps=60, active_within_m=0.01,
        skin_m=SKIN, tol_m=TOL, upper_arm_from_t=UA_T0, iters=12,
        e_A_rad=float(b['eA']), e_I_rad={S: float(v) for S, v in b['eI'].items()},
        fit=dict(m.body_fit))
    for bone in ('Head', 'Chest'):
        W = sk.W[bone]; R = W[:3, :3]
        out['ellipsoid_' + bone + '_local'] = dict(
            centre=np.round(R.T @ (b['c'] - W[:3, 3]), 6).tolist(),
            semi_axes=np.round(b['r'], 6).tolist(),
            axes_in_bone=np.round(R.T, 6).tolist(),
            note='semi_axes lie along the rows of axes_in_bone (world X, Y, Z in this bone\'s bind frame)')
    out['ellipsoid_world_bind'] = dict(centre=np.round(b['c'], 6).tolist(), semi_axes=np.round(b['r'], 6).tolist())
    caps = {}
    for S in ('L', 'R'):
        st = m.stations[S]
        for seg, pre in (('upper_arm', 'UpperArm_'), ('forearm', 'Forearm_'), ('hand', 'Hand_')):
            rows = [x for x in st if x['bone'] == pre + S]
            if not rows:
                continue
            rr = np.array([max(x['hx'], x['hz']) for x in rows])
            caps['%s_%s' % (seg, S)] = dict(bone=pre + S, radius_max=round(float(rr.max()), 5),
                                            radius_mean=round(float(rr.mean()), 5), radius_min=round(float(rr.min()), 5),
                                            t_range=[rows[0]['t'], rows[-1]['t']])
        fing = [x for x in st if not x['bone'].startswith(('UpperArm', 'Forearm', 'Hand_'))]
        if fing:
            rr = np.array([max(x['hx'], x['hz']) for x in fing])
            caps['digits_' + S] = dict(radius_max=round(float(rr.max()), 5), radius_mean=round(float(rr.mean()), 5))
        out['stations_' + S] = [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in x.items()} for x in st]
    out['capsules'] = caps
    return out
