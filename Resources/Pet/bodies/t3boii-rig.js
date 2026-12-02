// T3boii's rig maths (RIG_CONTRACT §5): the arm correctives, the clavicle shrug, the self-collision
// that keeps his arms out of his ball, the twist bones, and his fingers and toes. Pure: numbers and
// three's vectors in, numbers out; the only state is the springs the caller hands in. The Blender
// build (scripts/t3boii_build/rig.py, collide.py) runs the same maths, so what QA checked is what
// he does.
//
// Frames: glTF's, +Y up, +Z forward (toward the camera), +X his left. s = +1 for _L, -1 for _R.
// The rest-body frame is his own frame with every bone's parent at rest (what delta() assumes).
// A bone flexes about its local +X; spread (abduction) is s·Z; twist is about local Y.

import * as THREE from 'three';
import { spring } from '../motion.js';
import { COLLISION } from './t3boii-collision.js';

export const SIDES = [['L', 1], ['R', -1]];
const DEG = Math.PI / 180;
export const clamp01 = (v) => Math.min(1, Math.max(0, v));
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// ------------------------------------------------------------------ the shoulder (§5.4)

export const CLAVICLE_RAISE = 0.28;     // share of the elevation past horizontal the clavicle takes
export const CLAVICLE_FORWARD = 0.18;   // ... of a forward reach past 0.35 rad
export const CLAVICLE_ACROSS = 0.25;    // ... of a reach across the body

/// 0 below 0, a parabola up to k, then a line of slope 1: continuous with its slope (C¹).
export function softRamp(v, k) {
  if (v <= 0) return 0;
  return v < k ? (v * v) / (2 * k) : v - k / 2;
}

/// An upper arm's direction (rest-body frame) as elevation e (0 hanging, π/2 level, π overhead),
/// forward angle f and the angle x across the midline.
export function armAngles(dir, s) {
  return {
    e: Math.acos(clamp(-dir.y, -1, 1)),
    f: Math.asin(clamp(dir.z, -1, 1)),
    x: Math.asin(clamp(-s * dir.x, -1, 1)),
  };
}

/// How far the clavicle lifts (+X) and protracts (-s·Z) under an arm pointing along `dir`.
export function clavicleShrug(dir, s) {
  const { e, f, x } = armAngles(dir, s);
  return {
    elevate: CLAVICLE_RAISE * softRamp(e - Math.PI / 2, 0.25),
    protract: CLAVICLE_FORWARD * softRamp(f - 0.35, 0.2) + CLAVICLE_ACROSS * softRamp(x, 0.15),
  };
}

// The raised arm's keys (§3.3), each a corrective morph `Arm<Name>_X` at its elevation.
export const RAISE_KEYS = [['side', 95 * DEG], ['up', 122 * DEG], ['high', 143 * DEG], ['raise', 165 * DEG]];

/// The raise keys' weights at elevation e: hats on their knots, so from 95° up two neighbours at
/// most are non-zero and they sum to 1; below 95° `side` alone ramps in from the bind elevation eA.
export function raiseHats(e, eA) {
  const knots = [eA, ...RAISE_KEYS.map(([, k]) => k)];
  const out = {};
  RAISE_KEYS.forEach(([name, k], i) => {
    const lo = knots[i], hi = knots[i + 2];
    out[name] = clamp01(e <= k ? (e - lo) / (k - lo) : hi === undefined ? 1 : (hi - e) / (hi - k));
  });
  return out;
}

// The arm reaching forward: `fwdLow`, `fwdHalf`, `fwdMid` and `fwd` keyed at these elevations, as the arm
// reaches them (the collision solver swings a forward arm out of his body, so its forward angle
// stops growing near 65-69° while its elevation still rises). Times the forward share.
export const FWD_KEYS = [25 * DEG, 45 * DEG, 64 * DEG, 83 * DEG];
// The arm swung back: `backHalf`, `back` and `backFar` keyed at these backward angles (rad), as
// the arm reaches them.
export const BACK_KEYS = [0.3, 0.6, 0.95];
// The split between the raise keys and the forward and back ones by the arm's heading round the
// vertical: all raise within AZ_SPLIT[0] of his side, none beyond AZ_SPLIT[1] (smoothstepped).
export const AZ_SPLIT = [25 * DEG, 60 * DEG];
// Raised from FWD_FADE[0] to FWD_FADE[1], the forward share fades back to the raise keys.
export const FWD_FADE = [95 * DEG, 122 * DEG];

const smoothstep01 = (t) => { const c = clamp01(t); return c * c * (3 - 2 * c); };

/// Hat weights over v on `knots` (the first is where the first hat starts from 0), one per name
/// on knots[1..]: each 1 at its knot, 0 at its neighbours', the last held at 1 beyond.
export function hats(v, knots, names) {
  const out = {};
  names.forEach((name, i) => {
    const lo = knots[i], k = knots[i + 1], hi = knots[i + 2];
    out[name] = clamp01(v <= k ? (v - lo) / (k - lo) : hi === undefined ? 1 : (hi - v) / (hi - k));
  });
  return out;
}

/// The arm's heading round the vertical: 0 straight out from his side, +π/2 forward, -π/2 back.
export function armAzimuth(dir, s) { return Math.atan2(dir.z, s * dir.x); }

/// How far the arm has turned from his side toward his front (`fwd`) or back (`back`), each 0 within
/// AZ_SPLIT[0] of his side and 1 from AZ_SPLIT[1] to as far past straight ahead (behind); the
/// forward share fades out as the arm rises past FWD_FADE.
export function sagittalShare(dir, s, e) {
  const az = armAzimuth(dir, s), [a0, a1] = AZ_SPLIT;
  // by the angle from straight ahead (or behind), so an arm turned on past it, across his body,
  // falls back to the raise keys and the two shares never meet
  const share = (toward) => smoothstep01((Math.PI / 2 - a0 - Math.abs(Math.atan2(Math.sin(az - toward), Math.cos(az - toward)))) / (a1 - a0));
  const rise = smoothstep01((e - FWD_FADE[0]) / (FWD_FADE[1] - FWD_FADE[0]));
  return { fwd: share(Math.PI / 2) * (1 - rise), back: share(-Math.PI / 2) };
}

/// The arm's corrective weights for its direction (rest-body frame): `down` from the bind
/// elevation eA to 1 at IdleRest's eI; the raise keys over the elevation, times how nearly the arm
/// points out from his side; `fwdLow`, `fwdHalf`, `fwdMid` and `fwd` over the elevation (knots 0 and
/// FWD_KEYS), times how nearly it points forward, so a forward arm never takes a raise key's shape
/// on top of its own; `backHalf`, `back` and `backFar` over the backward angle (knots 0 and
/// BACK_KEYS). As scripts/t3boii_build/rig.py arm_correctives bakes them.
export function armCorrectives(dir, s, { eA, eI }) {
  const { e, f } = armAngles(dir, s);
  const share = sagittalShare(dir, s, e), frontal = 1 - share.fwd - share.back;
  const out = { down: clamp01((eA - e) / (eA - eI)) };
  for (const [name, w] of Object.entries(raiseHats(e, eA))) out[name] = frontal * w;
  for (const [name, w] of Object.entries(hats(e, [0, ...FWD_KEYS], ['fwdLow', 'fwdHalf', 'fwdMid', 'fwd']))) out[name] = share.fwd * w;
  Object.assign(out, hats(-f, [0, ...BACK_KEYS], ['backHalf', 'back', 'backFar']));
  return out;
}

export const LEG_HALF_KEY = 0.6;  // rad of forward hip flexion LegHalf is keyed at
export const LEG_FWD_KEY = 1.2;   // and LegFwd

/// Forward flexion of a thigh: its direction d (bone +Y in the Hips frame) against its bind d0.
export function legFlex(d, d0) {
  return Math.atan2(d.z, -d.y) - Math.atan2(d0.z, -d0.y);
}

/// The hip's keys: hats on the knots 0, LEG_HALF_KEY and LEG_FWD_KEY, `half` in and out, `fwd`
/// in from `half`'s key and whole beyond its own.
export function legCorrectives(d, d0) {
  const fl = legFlex(d, d0), h = LEG_HALF_KEY, k = LEG_FWD_KEY;
  return { half: clamp01(fl <= h ? fl / h : (k - fl) / (k - h)), fwd: clamp01((fl - h) / (k - h)) };
}

/// The twist about local Y in a quaternion's swing-twist split.
export function twistAngle(q) {
  return Math.hypot(q.y, q.w) < 1e-6 ? 0 : 2 * Math.atan2(q.y, q.w);
}

/// An arm direction (rest-body frame) for the still scenes and checks: elevation `abduct` from
/// hanging, forward angle `flex` (asin of the forward component) and `across` (asin of the
/// component toward the midline), as armAngles measures them. Two of them fix the third; one
/// alone puts the arm in its plane (abduct: out to the side; flex: straight forward; across: level).
export function debugArmDirection({ abduct, flex, across }, s) {
  let x = across != null ? -s * Math.sin(across) : null;
  let y = abduct != null ? -Math.cos(abduct) : null;
  let z = flex != null ? Math.sin(flex) : null;
  const rest = (a, b) => Math.sqrt(Math.max(0, 1 - a * a - b * b));
  if (y != null && x == null && z == null) { x = s * Math.sin(abduct); z = 0; }
  else if (z != null && x == null && y == null) { x = 0; y = -Math.cos(flex); }
  else if (x != null && y == null && z == null) { y = 0; z = Math.cos(across); }
  else if (x == null) x = s * rest(y, z);
  else if (z == null) z = rest(x, y);
  else if (y == null) y = -rest(x, z);
  return new THREE.Vector3(x, y, z).normalize();
}

// ------------------------------------------------------------------ self-collision (§3.3, §5.4)
//
// His ball is an ellipsoid riding his Head; each arm is a chain of elliptic stations
// (t3boii-collision.js). Each round re-solves the shrug, measures how deep every station is in the
// ball (less what it may sink there), and turns the upper arm about the shoulder by the smallest
// rotation that clears every station at once, so the stations slide out along the ball's normal
// together. Continuous in the pose it starts from, so nothing pops; no clamp on where the arm goes.

/// How much of each station's hanging contact is allowed: ArmDown's driver.
export function restShare(e, eA, eI) { return clamp01((eA - e) / (eA - eI)); }

/// How raised the upper arm is: 0 up to 95°, 1 from 140° (smoothstep). A raised arm lies along
/// the ball's side, so its stations may sink into the envelope there (the ArmHigh/ArmRaise keys
/// dent the ball under it).
export function raiseShare(e) {
  const t = clamp01((e - COLLISION.raiseFrom) / (COLLISION.raiseFull - COLLISION.raiseFrom));
  return t * t * (3 - 2 * t);
}

/// First-order signed distance from p to the body ellipsoid (< 0 inside) and the outward normal.
/// body: { centre, axes: [X, Y, Z] unit vectors, semi: [a, b, c] }.
export function ellipsoidDistance(p, body, n = new THREE.Vector3()) {
  const dx = p.x - body.centre.x, dy = p.y - body.centre.y, dz = p.z - body.centre.z;
  const [ax, ay, az] = body.axes, [ra, rb, rc] = body.semi;
  const qx = (dx * ax.x + dy * ax.y + dz * ax.z) / ra;
  const qy = (dx * ay.x + dy * ay.y + dz * ay.z) / rb;
  const qz = (dx * az.x + dy * az.y + dz * az.z) / rc;
  const nq = Math.max(Math.hypot(qx, qy, qz), 1e-12);
  const gx = qx / ra / nq, gy = qy / rb / nq, gz = qz / rc / nq;
  const g = Math.hypot(gx, gy, gz);
  n.set(0, 0, 0).addScaledVector(ax, gx / g).addScaledVector(ay, gy / g).addScaledVector(az, gz / g);
  return { d: (nq - 1) / g, n };
}

/// The smallest rotation vector w with a_i · w ≥ b_i for every row (Hildreth's dual coordinate
/// ascent on min |w|²/2). Deterministic and continuous in its rows.
export function minRotation(rows, sweeps = COLLISION.sweeps) {
  const w = new THREE.Vector3();
  const lam = new Float64Array(rows.length);
  const nn = rows.map(({ a }) => a.lengthSq());
  for (let k = 0; k < sweeps; k += 1) {
    rows.forEach(({ a, b }, i) => {
      if (nn[i] < 1e-12) return;
      const next = Math.max(0, lam[i] + (b - a.dot(w)) / nn[i]);
      w.addScaledVector(a, next - lam[i]);
      lam[i] = next;
    });
  }
  return w;
}

const _lever = new THREE.Vector3();
const _qw = new THREE.Quaternion(), _axis = new THREE.Vector3(), _dir = new THREE.Vector3();

/// Each station's depth into the body (m, > 0 inside, less its allowances), for a posed arm.
/// frames[bone] = { o, x, y, z } (origin and unit axes, his own frame); body as ellipsoidDistance.
export function stationDepths(stations, frames, body, shares) {
  return stations.map((st) => {
    const f = frames[st.bone];
    const c = new THREE.Vector3().copy(f.o).addScaledVector(f.x, st.ox).addScaledVector(f.y, st.t * st.len).addScaledVector(f.z, st.oz);
    const { d, n } = ellipsoidDistance(c, body, new THREE.Vector3());
    const reach = Math.hypot(st.hx * f.x.dot(n), st.hz * f.z.dot(n));
    const allow = Math.max(shares.rest * st.rest, shares.raise * st.raise, st.root);
    return { c, n, pen: reach + COLLISION.skin - d - allow };
  });
}

/// Swings an upper arm out of his body. Qt: the arm's world rotation in the rest-body frame (where
/// the animation wants it). evaluate(Qt) poses the shrug and the arm for Qt and returns
/// { joint, frames, body, turn }: the shoulder joint and the stations' bone frames and the body in
/// his own frame, and `turn`, the rotation from the rest-body frame to his own (his chest's pose).
/// Returns { Qt, pushed (rad turned), rounds, depth (the deepest station left, m) }.
export function solveArm({ s, Qt, evaluate, eA, eI, stations = COLLISION.stations[s > 0 ? 'L' : 'R'] }) {
  Qt = Qt.clone();
  let pushed = 0, rounds = 0, depth = 0;
  const { tol, activeWithin, iters } = COLLISION;
  let joint, turn;
  const measure = (q) => {
    const { e } = armAngles(_dir.set(0, 1, 0).applyQuaternion(q), s);
    const posed = evaluate(q);
    ({ joint, turn } = posed);
    return stationDepths(stations, posed.frames, posed.body, { rest: restShare(e, eA, eI), raise: raiseShare(e) });
  };
  for (; rounds < iters; rounds += 1) {
    const hits = measure(Qt);
    depth = Math.max(...hits.map((h) => h.pen));
    if (depth <= tol) break;
    const rows = hits.filter((h) => h.pen > -activeWithin).map((h) => ({
      a: _lever.copy(h.c).sub(joint).cross(h.n).clone(),
      b: h.pen > 0 ? 1.02 * h.pen + tol : h.pen,
    }));
    const w = minRotation(rows);
    const angle = w.length();
    if (angle < 1e-9) break;
    // w turns the arm in his own frame; carry it into the rest-body frame Qt lives in.
    _qw.setFromAxisAngle(_axis.copy(w).divideScalar(angle), angle);
    if (turn) _qw.premultiply(turn.clone().invert()).multiply(turn);
    Qt.premultiply(_qw).normalize();
    pushed += angle;
  }
  // Out of rounds: measure where the last turn left it.
  if (rounds === iters) depth = Math.max(...measure(Qt).map((h) => h.pen));
  return { Qt, pushed, rounds, depth };
}

// ------------------------------------------------------------------ fingers and toes (§5.6)

export const FINGER_DRIFT_RATE = 1.3;   // rad/s, the idle ripple through his fingers
export const FIDGET_RATE = 3.4;         // rad/s, a fretful thumb
export const TOE_TAP_RATE = 9.4;        // rad/s, a fretful big toe

export const DIGITS = ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky'];
// Per digit: max flex of _01, _02, _03 on top of IdleRest's curl (rad), spread at _01 per unit of
// w, finger factor, and the thumb's abduction as the fingers close (scripts/t3boii_build/rig.py).
export const HAND_TABLE = {
  Thumb: [-0.44, 0.48, 0.72, 0.35, 1.0, 1.0],
  Index: [1.03, 1.12, 0.77, 0.20, 0.9, 0],
  Middle: [1.01, 1.11, 0.77, 0, 1.0, 0],
  Ring: [0.97, 1.07, 0.75, -0.12, 1.05, 0],
  Pinky: [0.93, 1.03, 0.73, -0.28, 1.1, 0],
};
export const TOES = ['Toe1', 'Toe2', 'Toe3', 'Toe4', 'Toe5'];
const TOE_SPREAD = [0.15, 0.05, 0, -0.08, -0.15];

/// One digit's flex (_01, _02, _03) and _01 spread for curl c and spread w. The thumb swings clear
/// first (its _01 and abduction at twice the pace) and folds over the closed fingers last (c²).
export function digitFlex(c, w, [m1, m2, m3, sp, factor, thumb]) {
  const cp = Math.max(c, 0);
  const lead = thumb ? Math.min(1, 2 * cp) : cp, lag = thumb ? cp * cp : cp;
  const within = (v, max) => clamp(v, Math.min(0, max), Math.max(0, max));
  const flex = c >= 0
    ? [within(lead * factor * m1, m1), within(lag * factor * m2, m2), within(lag * factor * m3, m3)]
    : [c * 0.5, c * 0.1, c * 0.15];
  return { flex, spread: sp * w + thumb * lead };
}

export const handState = () => ({ held: { x: 0, v: 0 }, flop: { x: 0, v: 0 }, curl: null, spread: null });
// How quick a hand's curl and spread follow the mood (rad/s, critically damped). Some of pet.js's
// signals step (dizzy is 1 the moment a spin ends) and the thumb doubles its curl, so a hand that
// followed them at once would pop; this still lets the dance's open-and-close through.
export const HAND_EASE = 24;
export const footState = () => ({ held: { x: 0, v: 0 } });

/// Being held, eased: pet.js's `held` is on or off, and a hand that snapped shut would pop.
const easeHeld = (P, state) => spring(state.held, +!!P.held, 12, P.dt ?? 0);

/// A hand's pose from the frame's pose P: curl c in [-0.25, 1] and spread w in [-0.2, 1], and the
/// local rotations of its digits as [bone (no side), flex x, 0, spread z], z carrying the side.
/// `override` ({ c, w }) replaces the curl and spread (the still scenes).
export function handPose(P, s, state, override = null) {
  const n = (v) => v ?? 0;
  const held = easeHeld(P, state);
  const flop = spring(state.flop, held > 0.01 ? clamp(n(P.ay) * 0.0003, -0.35, 0.35) : 0, 14, n(P.dt), 0.35);
  const amp = P.amp ?? 1;
  const base = 0.03 * n(P.breath) - 0.2 * n(P.stretch) - 0.15 * n(P.spinning)
    + 0.3 * n(P.D) * (0.5 + 0.5 * Math.sin(n(P.beat) + s * Math.PI / 2)) - 0.12 * n(P.p)
    + 0.4 * n(P.sad) + 0.15 * n(P.sob) + 0.08 * n(P.shudder) + 0.2 * n(P.L) + 0.35 * n(P.S)
    + 0.3 * n(P.fretful) - 0.25 * n(P.startle) + 0.2 * n(P.dizzy);
  let w = (0.6 * n(P.stretch) + 0.8 * n(P.spinning) + 0.4 * n(P.D) + 0.5 * n(P.p) - 0.1 * n(P.sad) - 0.1 * n(P.S)
    + 0.9 * n(P.startle)) * (1 - 0.5 * held);
  const ease = (key, target) => (state[key] ? spring(state[key], target, HAND_EASE, n(P.dt)) : (state[key] = { x: target, v: 0 }).x);
  const settled = ease('curl', base), settledW = ease('spread', w);
  w = override?.w != null ? override.w : settledW;
  w = clamp(w, -0.2, 1);
  const fidget = P.reduced ? 0 : 0.18 * n(P.fretful) * amp * (0.5 + 0.5 * Math.sin(n(P.t) * FIDGET_RATE));
  const bones = [];
  let mean = 0;
  DIGITS.forEach((digit, k) => {
    const phase = 0.7 * k;
    const drift = 0.025 * amp * Math.sin(n(P.t) * FINGER_DRIFT_RATE + phase);
    let c = override?.c != null ? override.c : (settled + drift) * (1 - held) + 0.3 * held + flop;
    c = clamp(c, -0.25, 1);
    mean += c / DIGITS.length;
    const { flex, spread } = digitFlex(c, w, HAND_TABLE[digit]);
    if (digit === 'Thumb') { flex[1] += fidget; flex[2] += fidget; }
    bones.push([`${digit}_01`, flex[0], 0, s * spread], [`${digit}_02`, flex[1], 0, 0], [`${digit}_03`, flex[2], 0, 0]);
  });
  return { c: mean, w, bones };
}

/// A foot's pose from P: the ankle (plantarflexion), the ball of the foot, toe curl tc in
/// [-0.5, 1] and toe spread ts in [0, 1], as local rotations [bone (no side), x, 0, z].
/// `override` ({ c, w }) replaces the toe curl and spread.
export function footPose(P, s, state, override = null) {
  const n = (v) => v ?? 0;
  const held = easeHeld(P, state);
  const kick = n(P.D) * Math.max(0, -s * Math.sin(n(P.beat) / 2));   // this foot's thigh kicks (dance)
  const ankle = 0.25 * n(P.stretch) + 0.2 * n(P.hop) + 0.3 * held + 0.3 * kick + 0.1 * n(P.S);
  const ball = -0.35 * n(P.stretch) - 0.3 * n(P.hop);
  let tc = -0.1 * n(P.stretch) + 0.2 * held - 0.2 * kick + 0.5 * n(P.L) - 0.3 * n(P.startle) + 0.3 * n(P.sad) + 0.15 * n(P.S);
  let ts = 0.5 * n(P.stretch) + 0.6 * n(P.startle);
  if (override?.c != null) tc = override.c;
  if (override?.w != null) ts = override.w;
  tc = clamp(tc, -0.5, 1);
  ts = clamp(ts, 0, 1);
  const tap = P.reduced ? 0 : 0.25 * n(P.fretful) * (P.amp ?? 1) * Math.max(0, Math.sin(n(P.t) * TOE_TAP_RATE));
  const bones = [['Foot', ankle, 0, 0], ['ToeBase', ball, 0, 0]];
  TOES.forEach((toe, i) => {
    const extra = i === 0 ? tap : 0;
    bones.push([`${toe}_01`, 0.6 * tc + extra, 0, s * TOE_SPREAD[i] * ts], [`${toe}_02`, 0.8 * tc + extra, 0, 0]);
  });
  return { tc, ts, bones };
}
