// T3boii's rebuilt model and rig (RIG_CONTRACT §6.2): the GLB's skeleton, axes, morphs, IdleRest,
// materials and weights; his rest pose against the constants t3boii.js keeps; the maths in
// t3boii-rig.js; and the body end to end: no clamp, arms never in his ball, no step in fingers or toes.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';
import { readFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { installFakeDom } from './fake-dom.mjs';

register('./three-hooks.mjs', import.meta.url);
installFakeDom();
const THREE = await import('three');
const { GLTFLoader } = await import('../../Resources/Pet/vendor/three/examples/jsm/loaders/GLTFLoader.js');
const RIG = await import('../../Resources/Pet/bodies/t3boii-rig.js');
const { COLLISION } = await import('../../Resources/Pet/bodies/t3boii-collision.js');
const T3BOII = (await import('../../Resources/Pet/bodies/t3boii.js')).default;
const { assembleForTests } = await import('../../Resources/Pet/bodies/t3boii.js');

const DEG = Math.PI / 180;
const finite = (...values) => values.every((v) => typeof v === 'number' && Number.isFinite(v));

// ------------------------------------------------------------ the GLB, raw

const GLB = readFileSync(new URL('../../Resources/Pet/T3-rigged.glb', import.meta.url));
const JSON_LENGTH = GLB.readUInt32LE(12);
const GLTF = JSON.parse(GLB.subarray(20, 20 + JSON_LENGTH).toString());
const BIN = GLB.subarray(20 + JSON_LENGTH + 8);
const nodeIndex = Object.fromEntries(GLTF.nodes.map((n, i) => [n.name, i]));

const COMPONENT = { 5126: [4, 'readFloatLE', 1], 5125: [4, 'readUInt32LE', 1], 5123: [2, 'readUInt16LE', 65535], 5121: [1, 'readUInt8', 255] };
const WIDTH = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };

/// Reads `count` elements of `width` components from a buffer view (normalized integers as 0..1).
function readView(viewIndex, byteOffset, count, width, componentType, normalized) {
  const view = GLTF.bufferViews[viewIndex], [size, read, scale] = COMPONENT[componentType];
  const stride = view.byteStride || size * width, base = (view.byteOffset ?? 0) + (byteOffset ?? 0);
  const out = new Float64Array(count * width);
  for (let i = 0; i < count; i += 1) {
    for (let k = 0; k < width; k += 1) {
      const v = BIN[read](base + i * stride + k * size);
      out[i * width + k] = normalized ? v / scale : v;
    }
  }
  return out;
}

/// An accessor as a flat Float64Array, sparse ones included.
function accessor(index) {
  const a = GLTF.accessors[index], width = WIDTH[a.type];
  const out = a.bufferView === undefined ? new Float64Array(a.count * width)
    : readView(a.bufferView, a.byteOffset, a.count, width, a.componentType, a.normalized);
  if (a.sparse) {
    const { count, indices, values } = a.sparse;
    const at = readView(indices.bufferView, indices.byteOffset, count, 1, indices.componentType, false);
    const vals = readView(values.bufferView, values.byteOffset, count, width, a.componentType, a.normalized);
    at.forEach((i, n) => { for (let k = 0; k < width; k += 1) out[i * width + k] = vals[n * width + k]; });
  }
  return out;
}

// §2.1: names and parents.
function expectedSkeleton() {
  const order = [['Root', null], ['Hips', 'Root'], ['Spine', 'Hips'], ['Chest', 'Spine'], ['Head', 'Chest']];
  for (const S of 'LR') order.push([`EyeSocket_${S}`, 'Head'], [`Eye_${S}`, `EyeSocket_${S}`]);
  for (const S of 'LR') {
    order.push([`Clavicle_${S}`, 'Chest'], [`UpperArm_${S}`, `Clavicle_${S}`], [`UpperArmTwist_${S}`, `UpperArm_${S}`],
      [`Forearm_${S}`, `UpperArm_${S}`], [`ForearmTwist_${S}`, `Forearm_${S}`], [`Hand_${S}`, `Forearm_${S}`]);
    for (const f of RIG.DIGITS) order.push([`${f}_01_${S}`, `Hand_${S}`], [`${f}_02_${S}`, `${f}_01_${S}`], [`${f}_03_${S}`, `${f}_02_${S}`]);
  }
  for (const S of 'LR') {
    order.push([`Thigh_${S}`, 'Hips'], [`Shin_${S}`, `Thigh_${S}`], [`Foot_${S}`, `Shin_${S}`], [`ToeBase_${S}`, `Foot_${S}`]);
    for (const t of RIG.TOES) order.push([`${t}_01_${S}`, `ToeBase_${S}`], [`${t}_02_${S}`, `${t}_01_${S}`]);
  }
  return order;
}

// Bind world matrices: the inverses of the inverse bind matrices.
const SKIN = GLTF.skins[0];
const IBM = accessor(SKIN.inverseBindMatrices);
const JOINT_NAMES = SKIN.joints.map((j) => GLTF.nodes[j].name);
const BIND = Object.fromEntries(JOINT_NAMES.map((name, i) => [name, new THREE.Matrix4().fromArray(IBM, i * 16).invert()]));
const axesOf = (m) => { const x = new THREE.Vector3(), y = new THREE.Vector3(), z = new THREE.Vector3(); m.extractBasis(x, y, z); return { x, y, z }; };
const headOf = (name) => new THREE.Vector3().setFromMatrixPosition(BIND[name]);

// The body mesh's primitives by material, with their bind positions and skin weights.
const BODY = GLTF.meshes.find((m) => m.name === 'T3_Body_Face');
const MATERIAL = (p) => GLTF.materials[p.material].name;
const prims = Object.fromEntries(BODY.primitives.map((p) => [MATERIAL(p), p]));
function skinOf(primitive) {
  const P = accessor(primitive.attributes.POSITION), J = accessor(primitive.attributes.JOINTS_0), W = accessor(primitive.attributes.WEIGHTS_0);
  return { P, J, W, count: P.length / 3, weight: (i, name) => { let w = 0; for (let k = 0; k < 4; k += 1) if (JOINT_NAMES[J[i * 4 + k]] === name) w += W[i * 4 + k]; return w; } };
}
const skinPrim = skinOf(prims.Material_0);

test('his skeleton is the 79 bones of the contract, parented as drawn, in one skin every skinned mesh uses', () => {
  const expected = expectedSkeleton();
  assert.equal(expected.length, 79);
  assert.deepEqual([...JOINT_NAMES].sort(), expected.map(([n]) => n).sort());
  const parentOf = {};
  GLTF.nodes.forEach((n) => (n.children ?? []).forEach((c) => { parentOf[GLTF.nodes[c].name] = n.name; }));
  for (const [name, parent] of expected) {
    assert.match(name, /^[A-Z][A-Za-z0-9]*(_0[1-3])?(_[LR])?$/);
    assert.equal(parent === null ? 'T3boii' : parent, parentOf[name], `${name}'s parent`);
  }
  assert.equal(GLTF.skins.length, 1);
  for (const node of GLTF.nodes.filter((n) => n.mesh !== undefined)) assert.equal(node.skin, 0, `${node.name} uses the one skin`);
  // Root and the eye sockets carry no weight.
  const nodeless = new Set(['Root', 'EyeSocket_L', 'EyeSocket_R']);
  for (const mesh of GLTF.meshes) for (const p of mesh.primitives) {
    const J = accessor(p.attributes.JOINTS_0), W = accessor(p.attributes.WEIGHTS_0);
    for (let i = 0; i < J.length; i += 1) if (W[i] > 0) assert.ok(!nodeless.has(JOINT_NAMES[J[i]]), `${mesh.name} weights ${JOINT_NAMES[J[i]]}`);
  }
});

test('every bone\'s bind axes follow the contract: Y to its child, Z toward its flexion, and node TRS equals bind', () => {
  const children = {};
  for (const [name, parent] of expectedSkeleton()) if (parent) (children[parent] ||= []).push(name);
  const world = {};
  const walk = (index, parent) => {
    const n = GLTF.nodes[index];
    const m = new THREE.Matrix4().compose(new THREE.Vector3().fromArray(n.translation ?? [0, 0, 0]),
      new THREE.Quaternion().fromArray(n.rotation ?? [0, 0, 0, 1]), new THREE.Vector3().fromArray(n.scale ?? [1, 1, 1]));
    world[n.name] = parent ? parent.clone().multiply(m) : m;
    for (const c of n.children ?? []) walk(c, world[n.name]);
  };
  walk(nodeIndex.T3boii, null);
  JOINT_NAMES.forEach((name, i) => {
    const product = world[name].clone().multiply(new THREE.Matrix4().fromArray(IBM, i * 16));
    product.elements.forEach((v, k) => assert.ok(Math.abs(v - (k % 5 === 0 ? 1 : 0)) < 1e-5, `${name}: world · IBM = I`));
    const { x, y, z } = axesOf(BIND[name]);
    for (const axis of [x, y, z]) assert.ok(Math.abs(axis.length() - 1) < 1e-4, `${name}'s axes are unit`);
    assert.ok(x.clone().cross(y).dot(z) > 0, `${name} is right-handed`);
    const kids = (children[name] ?? []).filter((c) => !/Twist/.test(c));
    if (kids.length === 1 && headOf(kids[0]).distanceTo(headOf(name)) > 1e-4) {
      const toChild = headOf(kids[0]).sub(headOf(name)).normalize();
      assert.ok(toChild.angleTo(y) < 2 * DEG, `${name}'s Y points to ${kids[0]} (${(toChild.angleTo(y) / DEG).toFixed(2)}°)`);
    }
  });
  const Z = new THREE.Vector3(0, 0, 1);
  for (const S of 'LR') {
    for (const b of ['UpperArm', 'UpperArmTwist', 'Forearm', 'ForearmTwist']) assert.ok(axesOf(BIND[`${b}_${S}`]).z.dot(Z) > 0.9, `${b}_${S} flexes forward`);
    assert.ok(axesOf(BIND[`Thigh_${S}`]).z.dot(Z) > 0.9, `Thigh_${S} flexes forward`);
    assert.ok(axesOf(BIND[`Shin_${S}`]).z.dot(Z) < -0.9, `Shin_${S} flexes backward`);
    const hand = axesOf(BIND[`Hand_${S}`]).z;
    for (const d of ['Index', 'Middle', 'Ring', 'Pinky']) for (const k of ['01', '02', '03']) {
      assert.ok(axesOf(BIND[`${d}_${k}_${S}`]).z.dot(hand) > 0.94, `${d}_${k}_${S} curls toward the palm`);
    }
  }
});

test('each eye bone sits at the centre of its eyeball', () => {
  for (const S of 'LR') {
    // The eyeball: the vertices skinned wholly to the eye bone; their best-fit sphere.
    const pts = [];
    for (let i = 0; i < skinPrim.count; i += 1) if (skinPrim.weight(i, `Eye_${S}`) > 0.999) pts.push(new THREE.Vector3().fromArray(skinPrim.P, i * 3));
    assert.ok(pts.length > 100, `eye ${S} has its eyeball`);
    const { centre } = fitSphere(pts);
    assert.ok(centre.distanceTo(headOf(`Eye_${S}`)) < 0.001, `Eye_${S} is ${(centre.distanceTo(headOf(`Eye_${S}`)) * 1000).toFixed(2)} mm from its eyeball's centre`);
  }
});

/// Least-squares sphere through points: |p|² = 2 c·p + (r² - |c|²).
function fitSphere(points) {
  const A = [], b = [];
  for (const p of points) { A.push([2 * p.x, 2 * p.y, 2 * p.z, 1]); b.push(p.lengthSq()); }
  const AtA = Array.from({ length: 4 }, () => new Array(4).fill(0)), Atb = new Array(4).fill(0);
  A.forEach((row, n) => row.forEach((v, i) => { Atb[i] += v * b[n]; row.forEach((u, j) => { AtA[i][j] += v * u; }); }));
  // Gaussian elimination.
  for (let i = 0; i < 4; i += 1) {
    for (let k = i + 1; k < 4; k += 1) {
      const f = AtA[k][i] / AtA[i][i];
      for (let j = i; j < 4; j += 1) AtA[k][j] -= f * AtA[i][j];
      Atb[k] -= f * Atb[i];
    }
  }
  const x = new Array(4).fill(0);
  for (let i = 3; i >= 0; i -= 1) { let s = Atb[i]; for (let j = i + 1; j < 4; j += 1) s -= AtA[i][j] * x[j]; x[i] = s / AtA[i][i]; }
  const centre = new THREE.Vector3(x[0], x[1], x[2]);
  return { centre, r: Math.sqrt(x[3] + centre.lengthSq()) };
}

const BODY_TARGETS = ['Mouth_Open', 'Smile', 'Frown', 'Pucker', 'Smirk_L', 'Smirk_R', 'ArmUp_L', 'ArmUp_R', 'ArmDown_L', 'ArmDown_R',
  'ArmFwd_L', 'ArmFwd_R', 'ArmSide_L', 'ArmSide_R', 'ArmHigh_L', 'ArmHigh_R', 'ArmRaise_L', 'ArmRaise_R', 'LegFwd_L', 'LegFwd_R',
  'ArmBack_L', 'ArmBack_R', 'LegHalf_L', 'LegHalf_R', 'ArmFwdHalf_L', 'ArmFwdHalf_R', 'ArmBackHalf_L', 'ArmBackHalf_R',
  'ArmFwdMid_L', 'ArmFwdMid_R', 'ArmBackFar_L', 'ArmBackFar_R', 'ArmFwdLow_L', 'ArmFwdLow_R'];

test('his morphs: the body\'s targets in order on every primitive, the lids\' blinks, no default weights, correctives only round their joints', () => {
  assert.deepEqual(BODY.extras.targetNames, BODY_TARGETS);
  // SRC's Repaired_back_skin patch is not carried: build.fill_back_hole closes his back in the skin itself
  assert.deepEqual(BODY.primitives.map(MATERIAL), ['Material_0', 'T3_Mouth_Void']);
  for (const p of BODY.primitives) assert.equal(p.targets.length, BODY_TARGETS.length);
  for (const S of 'LR') {
    const lid = GLTF.meshes.find((m) => m.name === `Lid_${S}`);
    assert.deepEqual(lid.extras.targetNames, [`Blink_${S}_25`, `Blink_${S}_50`, `Blink_${S}_75`, `Blink_${S}`]);
    assert.equal(lid.primitives.length, 1);
  }
  for (const mesh of GLTF.meshes) assert.ok((mesh.weights ?? []).every((w) => w === 0), `${mesh.name} has no default weight`);
  // A corrective moves nothing on his face, nor on the other side of him; LegFwd nothing above his hips.
  const P = skinPrim.P;
  BODY_TARGETS.slice(6).forEach((name, k) => {
    const delta = accessor(prims.Material_0.targets[6 + k].POSITION);
    const side = name.endsWith('_L') ? 1 : -1;
    let moved = 0;
    for (let i = 0; i < skinPrim.count; i += 1) {
      const x = P[i * 3], y = P[i * 3 + 1], z = P[i * 3 + 2];
      const d = Math.hypot(delta[i * 3], delta[i * 3 + 1], delta[i * 3 + 2]);
      if (d === 0) continue;
      moved += 1;
      assert.ok(!(y > 0.70 && z > 0.30) || name.startsWith('Leg'), `${name} leaves his face alone`);
      assert.ok(side * x > -0.05, `${name} stays on its own side (x ${x.toFixed(3)})`);
      if (name.startsWith('Leg')) assert.ok(y < 0.6, `${name} stays below his middle`);
    }
    assert.ok(moved > 0, `${name} moves something`);
  });
});

test('IdleRest is the one animation: one quaternion key per bone, lowering both arms to where the scan had them', () => {
  assert.equal(GLTF.animations.length, 1);
  const clip = GLTF.animations[0];
  assert.equal(clip.name, 'IdleRest');
  const targets = clip.channels.map((c) => GLTF.nodes[c.target.node].name);
  assert.ok(targets.includes('UpperArm_L') && targets.includes('UpperArm_R'));
  for (const c of clip.channels) {
    assert.equal(c.target.path, 'rotation');
    assert.equal(GLTF.accessors[clip.samplers[c.sampler].input].count, 1);
  }
});

test('materials: the three names, the shipped textures byte for byte, a matte black mouth hollow, nothing private', () => {
  assert.deepEqual(GLTF.materials.map((m) => m.name).sort(), ['Material_0', 'Soft_skin_eyelids', 'T3_Mouth_Void']);
  const sha = GLTF.images.map((img) => {
    const v = GLTF.bufferViews[img.bufferView];
    return createHash('sha256').update(BIN.subarray(v.byteOffset ?? 0, (v.byteOffset ?? 0) + v.byteLength)).digest('hex');
  });
  assert.deepEqual(sha.sort(), ['14dc10c28fe25403f6370f9226c47a4c402742fdf0d4e756621adc8d80f65b33',
    '24dee765b617e7c16ddc908fa190600115fbd6b9946581d2d162cd255304e395', '79a1f94873e098b44781ef733b4c320b26a1382256e6ce4732a24122656806ad']);
  const hollow = GLTF.materials.find((m) => m.name === 'T3_Mouth_Void');
  const [r, g, b] = hollow.pbrMetallicRoughness.baseColorFactor;
  assert.ok(0.2126 * r + 0.7152 * g + 0.0722 * b < 0.02);
  assert.equal(hollow.pbrMetallicRoughness.baseColorTexture, undefined);
  assert.ok(!hollow.doubleSided);
  assert.equal(GLTF.extensionsUsed, undefined);
  assert.ok(!GLB.subarray(20, 20 + JSON_LENGTH).toString().includes('/Users/'));
});

test('weights: at most four, summing to 1; his face, lids and mouth hollow all Head, his eyeballs their eye; clavicles only round the shoulder', () => {
  for (const mesh of GLTF.meshes) for (const p of mesh.primitives) {
    assert.equal(p.attributes.JOINTS_1, undefined, `${mesh.name}: at most four influences`);
    const s = skinOf(p);
    for (let i = 0; i < s.count; i += 1) {
      const sum = s.W[i * 4] + s.W[i * 4 + 1] + s.W[i * 4 + 2] + s.W[i * 4 + 3];
      assert.ok(Math.abs(sum - 1) < 2e-3, `${mesh.name} vertex ${i} sums to ${sum}`);
    }
    if (mesh.name.startsWith('Lid') || MATERIAL(p) === 'T3_Mouth_Void') {
      for (let i = 0; i < s.count; i += 1) assert.ok(s.weight(i, 'Head') > 0.999, `${mesh.name} ${MATERIAL(p)} is all Head`);
    }
  }
  const s = skinPrim, shoulder = { L: headOf('UpperArm_L'), R: headOf('UpperArm_R') };
  for (let i = 0; i < s.count; i += 1) {
    const p = new THREE.Vector3().fromArray(s.P, i * 3);
    const eye = s.weight(i, 'Eye_L') + s.weight(i, 'Eye_R');
    if (p.y > 0.7 && p.z > 0.3) assert.ok(s.weight(i, 'Head') + eye > 0.999, `face vertex ${i} is all Head`);
    if (eye > 0) assert.ok(eye > 0.999 || s.weight(i, 'Head') + eye > 0.999, `eyeball vertex ${i}`);
    for (const S of 'LR') if (s.weight(i, `Clavicle_${S}`) > 0) assert.ok(p.distanceTo(shoulder[S]) < 0.16 + 1e-3, `Clavicle_${S} weight ${p.distanceTo(shoulder[S]).toFixed(3)} m from the shoulder`);
  }
});

// ------------------------------------------------------------ t3boii-rig.js

const frontal = (e, s) => new THREE.Vector3(s * Math.sin(e), -Math.cos(e), 0);
const eA = 50 * DEG, eI = 11.6 * DEG;

test('the arm correctives: none at bind, ArmDown at rest, each raise key whole at its own elevation, forward when reaching ahead, back when swung behind', () => {
  const NONE = { down: 0, side: 0, up: 0, high: 0, raise: 0, fwdLow: 0, fwdHalf: 0, fwdMid: 0, fwd: 0, backHalf: 0, back: 0, backFar: 0 };
  const RAISE = ['side', 'up', 'high', 'raise'], FWD = ['fwdLow', 'fwdHalf', 'fwdMid', 'fwd'], BACK = ['backHalf', 'back', 'backFar'];
  const sum = (w, ks) => ks.reduce((a, k) => a + w[k], 0);
  for (const s of [1, -1]) {
    const at = (e) => RIG.armCorrectives(frontal(e, s), s, { eA, eI });
    assert.deepEqual(at(eA), NONE);
    assert.ok(Math.abs(at(eI).down - 1) < 1e-12);
    assert.equal(sum(at(eI), BACK), 0);
    const sag = (f) => RIG.armCorrectives(new THREE.Vector3(0, -Math.cos(f), Math.sin(f)), s, { eA, eI });
    // the back keys, each whole at its own backward angle and alone among them there
    RIG.BACK_KEYS.forEach((k, i) => {
      const w = sag(-k);
      BACK.forEach((name, j) => assert.ok(Math.abs(w[name] - (i === j ? 1 : 0)) < 1e-9, `${BACK[i]} alone at ${k} rad back`));
    });
    assert.equal(sag(-1.4).backFar, 1);
    assert.equal(sum(sag(0.4), BACK), 0);
    assert.equal(sum(sag(-0.4), FWD), 0);
    // the forward keys over the elevation (straight ahead it equals the forward angle)
    for (const [deg, w0] of [[25, [1, 0, 0, 0]], [45, [0, 1, 0, 0]], [64, [0, 0, 1, 0]], [83, [0, 0, 0, 1]], [90, [0, 0, 0, 1]],
      [54.5, [0, 0.5, 0.5, 0]], [35, [0.5, 0.5, 0, 0]], [12.5, [0.5, 0, 0, 0]]]) {
      const w = sag(deg * DEG);
      FWD.forEach((name, j) => assert.ok(Math.abs(w[name] - w0[j]) < 1e-9, `${name} at ${deg}° ahead`));
      assert.equal(sum(w, RAISE), 0, `no raise key on an arm straight ahead at ${deg}°`);
    }
    for (const [name, deg] of [['side', 95], ['up', 122], ['high', 143], ['raise', 165]]) {
      const w = at(deg * DEG);
      for (const k of RAISE) assert.ok(Math.abs(w[k] - (k === name ? 1 : 0)) < 1e-9, `${name} alone at ${deg}°`);
      assert.equal(sum(w, FWD) + sum(w, BACK), 0, `nothing forward or back at ${deg}° out to the side`);
    }
    assert.equal(RIG.armCorrectives(new THREE.Vector3(0, 0, 1), s, { eA, eI }).fwd, 1);
    // 500 steps (the contract says 400, but its keys 122° and 143° are 21° apart, so a 0.45° step
    // moves those hats by 0.021): no weight jumps by more than its knots' slope gives.
    let last = null;
    for (let i = 0; i <= 500; i += 1) {
      const e = Math.PI * i / 500, w = at(e);
      if (e >= 95 * DEG) assert.ok(Math.abs(sum(w, RAISE) - 1) < 1e-9, `the raise keys sum to 1 at ${(e / DEG).toFixed(1)}°`);
      assert.ok(!(w.down > 0 && sum(w, RAISE) > 0), 'ArmDown and a raise key are never both on');
      if (last) for (const k of Object.keys(w)) assert.ok(Math.abs(w[k] - last[k]) <= 0.02, `${k} steps at ${(e / DEG).toFixed(1)}°`);
      last = w;
    }
    // straight ahead and behind: 0.45° steps, the forward keys 19-20° apart and the back ones 17°
    // (0.3 rad), 0.026 a step
    last = null;
    for (let i = 0; i <= 400; i += 1) {
      const f = -Math.PI / 2 + Math.PI * i / 400, w = sag(f);
      if (last) for (const k of Object.keys(w)) assert.ok(Math.abs(w[k] - last[k]) <= 0.03, `${k} steps sweeping forward at ${(f / DEG).toFixed(1)}°`);
      last = w;
    }
    // round the vertical at several elevations, through his side, front, back and across his
    // body: the split by heading is smoothstepped over 35° (steepest 1.5/35° a degree), so a 0.9°
    // step moves it 0.04, and the back keys' 0.3 rad hats follow the backward angle (0.9° of it at
    // most a step), 0.052
    for (const deg of [30, 70, 90, 110, 130]) {
      const e = deg * DEG;
      last = null;
      for (let i = 0; i <= 400; i += 1) {
        const az = -Math.PI + 2 * Math.PI * i / 400;
        const d = new THREE.Vector3(s * Math.sin(e) * Math.cos(az), -Math.cos(e), Math.sin(e) * Math.sin(az));
        const w = RIG.armCorrectives(d, s, { eA, eI }), share = RIG.sagittalShare(d, s, e);
        if (e >= 95 * DEG) assert.ok(Math.abs(sum(w, RAISE) - (1 - share.fwd - share.back)) < 1e-9, `the raise keys keep what the heading leaves at ${deg}°`);
        if (last) for (const k of Object.keys(w)) assert.ok(Math.abs(w[k] - last[k]) <= 0.055, `${k} steps round the vertical at ${deg}°, heading ${(az / DEG).toFixed(1)}°`);
        last = w;
      }
    }
  }
  const d0 = new THREE.Vector3(0, -1, 0), flexed = (a) => RIG.legCorrectives(new THREE.Vector3(0, -Math.cos(a), Math.sin(a)), d0);
  assert.deepEqual(RIG.legCorrectives(d0, d0), { half: 0, fwd: 0 });
  for (const [a, half, fwd] of [[0.6, 1, 0], [1.2, 0, 1], [0.9, 0.5, 0.5], [1.5, 0, 1], [-0.5, 0, 0]]) {
    const w = flexed(a);
    assert.ok(Math.abs(w.half - half) < 1e-9 && Math.abs(w.fwd - fwd) < 1e-9, `the hip's keys at ${a} rad`);
  }
  let last = null;
  for (let i = 0; i <= 400; i += 1) {
    const w = flexed(-0.6 + 2.4 * i / 400);
    if (last) for (const k of Object.keys(w)) assert.ok(Math.abs(w[k] - last[k]) <= 0.02, `${k} steps flexing the hip`);
    last = w;
  }
});

test('the shrug: soft ramps with no kink, no clavicle below level, a 0.28 share of the raise overhead', () => {
  for (const k of [0.15, 0.2, 0.25]) {
    for (const v of [0, k]) {
      const h = 1e-6, left = (RIG.softRamp(v, k) - RIG.softRamp(v - h, k)) / h, right = (RIG.softRamp(v + h, k) - RIG.softRamp(v, k)) / h;
      assert.ok(Math.abs(left - right) < 1e-4, `softRamp is C¹ at ${v}`);
    }
  }
  for (const s of [1, -1]) {
    for (let e = 0; e <= Math.PI / 2; e += 0.05) assert.equal(RIG.clavicleShrug(frontal(e, s), s).elevate, 0);
    assert.ok(Math.abs(RIG.clavicleShrug(new THREE.Vector3(0, 1, 0), s).elevate - 0.28 * (Math.PI / 2 - 0.125)) < 1e-9);
  }
});

test('twistAngle recovers the twist from any swing · twist', () => {
  const Y = new THREE.Vector3(0, 1, 0);
  for (const twist of [-2.5, -1.2, -0.3, 0, 0.4, 1.4, 2.9]) {
    for (const swing of [new THREE.Vector3(1, 0, 0), new THREE.Vector3(0.3, 0, -0.7).normalize()]) {
      const q = new THREE.Quaternion().setFromAxisAngle(swing, 0.8).multiply(new THREE.Quaternion().setFromAxisAngle(Y, twist));
      assert.ok(Math.abs(RIG.twistAngle(q) - twist) < 1e-6, `twist ${twist}`);
    }
  }
});

/// A calm frame's pose, as pet.js hands it to the body (Appendix A), with `extra` on top.
function calm(t = 1, extra = {}) {
  return {
    t, dt: 1 / 60, amp: 1, reduced: false, look: { arms: 0, head: 0, lean: 0, smile: 0, lid: 0, float: 0, breath: 1, breathDepth: 1 },
    p: 0, psy: 0, open: 0, L: 0, S: 0, startle: 0, odd: 0, busy: 0, spinning: 0, dizzy: 0, flinch: 0, nod: 0, frown: 0, burst: 0,
    sad: 0, sob: 0, shudder: 0, stretch: 0, yawn: 0, hop: 0, actU: 0, D: 0, beat: 0, breath: 0, headDip: 0, drift: 0, swell: 1,
    held: false, ax: 0, ay: 0, gaze: { x: 0, y: 0 }, lid: 0.1, dozy: 0, focused: 0, fretful: 0, satisfied: 0, settle: 0,
    face: { smile: 0.04, open: 0, pucker: 0, smirk: 0, frown: 0 }, glow: { psy: 0, flare: 0, eyes: 0, mouth: 0, blush: 0 }, eyeLight: 0, mouthLight: 0,
    ...extra,
  };
}
// The signals the hands and feet read, each of which pet.js runs from 0 to 1.
const SIGNALS = ['breath', 'stretch', 'spinning', 'D', 'p', 'held', 'sad', 'sob', 'shudder', 'L', 'S', 'fretful', 'startle', 'dizzy', 'hop'];

test('fingers and toes: finite and inside their clamps for every signal, and no step as any signal ramps in', () => {
  const run = (P, s, states) => [RIG.handPose(P, s, states.hand), RIG.footPose(P, s, states.foot)];
  const fresh = () => ({ hand: RIG.handState(), foot: RIG.footState() });
  const check = ([hand, foot]) => {
    assert.ok(hand.c >= -0.25 && hand.c <= 1 && hand.w >= -0.2 && hand.w <= 1, `hand c ${hand.c} w ${hand.w}`);
    assert.ok(foot.tc >= -0.5 && foot.tc <= 1 && foot.ts >= 0 && foot.ts <= 1, `foot tc ${foot.tc} ts ${foot.ts}`);
    for (const [, x, y, z] of [...hand.bones, ...foot.bones]) assert.ok(finite(x, y, z) && Math.abs(x) < 1.5 && Math.abs(z) < 1.5);
  };
  for (const s of [1, -1]) {
    for (const v of [0, 1]) check(run(calm(2, Object.fromEntries(SIGNALS.map((k) => [k, v]))), s, fresh()));
    let seed = 7;
    const random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    for (let n = 0; n < 200; n += 1) check(run(calm(random() * 100, Object.fromEntries(SIGNALS.map((k) => [k, random()]))), s, fresh()));
    for (const signal of SIGNALS) {
      const states = fresh();
      let last = null;
      for (let i = 0; i <= 50; i += 1) {
        const out = run(calm(3, { [signal]: i / 50 }), s, states);
        const angles = [...out[0].bones, ...out[1].bones].flatMap(([, x, , z]) => [x, z]);
        if (last) angles.forEach((a, k) => assert.ok(Math.abs(a - last[k]) <= 0.05, `${signal} steps a joint by ${Math.abs(a - last[k]).toFixed(3)}`));
        last = angles;
      }
    }
  }
  // pet.js steps some signals (dizzy is 1 the moment a spin ends): the hand eases into them.
  for (const s of [1, -1]) {
    const state = RIG.handState();
    let last = null;
    for (let f = 0; f < 30; f += 1) {
      const angles = RIG.handPose(calm(5, { dizzy: f < 10 ? 0 : 1, startle: f < 20 ? 0 : 1 }), s, state).bones.flatMap(([, x, , z]) => [x, z]);
      if (last) angles.forEach((a, k) => assert.ok(Math.abs(a - last[k]) <= 0.06, `a stepped signal moves a finger ${Math.abs(a - last[k]).toFixed(3)} in a frame`));
      last = angles;
    }
  }
  // c = 1 makes the fist the contract measured; c < 0 only opens the knuckles.
  const fist = RIG.digitFlex(1, 0, RIG.HAND_TABLE.Middle).flex;
  assert.deepEqual(fist, [1.01, 1.11, 0.77]);
  assert.deepEqual(RIG.digitFlex(-0.2, 0, RIG.HAND_TABLE.Index).flex.map((v) => +v.toFixed(6)), [-0.1, -0.02, -0.03]);
  // Reduce Motion: no fidget, no tap.
  const twitch = (P) => RIG.handPose(P, 1, RIG.handState()).bones.find(([n]) => n === 'Thumb_03')[1] - RIG.handPose({ ...P, fretful: 0 }, 1, RIG.handState()).bones.find(([n]) => n === 'Thumb_03')[1];
  assert.ok(Math.abs(twitch(calm(0.4, { fretful: 1, reduced: true }))) < 0.31, 'reduced motion: the thumb only curls with the mood');
});

test('minRotation finds the smallest turn that meets every row, and none when none is needed', () => {
  const rows = [{ a: new THREE.Vector3(1, 0, 0), b: 0.2 }, { a: new THREE.Vector3(0, 1, 0), b: 0.1 }, { a: new THREE.Vector3(1, 1, 0), b: 0.1 }];
  const w = RIG.minRotation(rows);
  assert.ok(Math.abs(w.x - 0.2) < 1e-6 && Math.abs(w.y - 0.1) < 1e-6 && Math.abs(w.z) < 1e-9);
  assert.ok(RIG.minRotation([{ a: new THREE.Vector3(1, 0, 0), b: -0.1 }]).length() < 1e-12);
});

// ------------------------------------------------------------ the body, end to end

/// The GLB without its textures (Node has no image decoder), loaded and readied as the page does.
async function loadBody() {
  const gltf = JSON.parse(JSON.stringify(GLTF));
  delete gltf.images; delete gltf.textures; delete gltf.samplers;
  for (const m of gltf.materials) {
    for (const key of ['normalTexture', 'occlusionTexture', 'emissiveTexture']) delete m[key];
    if (m.pbrMetallicRoughness) { delete m.pbrMetallicRoughness.baseColorTexture; delete m.pbrMetallicRoughness.metallicRoughnessTexture; }
  }
  let json = Buffer.from(JSON.stringify(gltf));
  json = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, 0x20)]);
  const bin = GLB.subarray(20 + JSON_LENGTH);
  const header = Buffer.alloc(20);
  header.writeUInt32LE(0x46546c67, 0); header.writeUInt32LE(2, 4); header.writeUInt32LE(20 + json.length + bin.length, 8);
  header.writeUInt32LE(json.length, 12); header.writeUInt32LE(0x4e4f534a, 16);
  const glb = Buffer.concat([header, json, bin]);
  const loaded = await new GLTFLoader().parseAsync(glb.buffer.slice(glb.byteOffset, glb.byteOffset + glb.length), '');
  const scene = new THREE.Scene(), rig = new THREE.Group();
  scene.add(rig); rig.add(loaded.scene);
  const body = assembleForTests({ character: loaded.scene, animations: loaded.animations, renderer: { capabilities: { getMaxAnisotropy: () => 1 } }, scene });
  return { body, scene, gltf: loaded };
}
const { body, scene } = await loadBody();
const { bones, morphs, rest, debug } = body.internals;
const influence = (name) => { const m = morphs[name]; return m.meshes[0].morphTargetInfluences[m.index]; };
const Yv = new THREE.Vector3(0, 1, 0);
const own = (bone) => { const q = new THREE.Quaternion(); for (let o = bone; o && o !== body.character; o = o.parent) q.premultiply(o.quaternion); return q; };
const ownDir = (name) => Yv.clone().applyQuaternion(own(bones[name]));
const frame = (P) => { body.restPose(); body.pose(P); };

test('load ends in IdleRest with ArmDown on, the arms lowered from the bind pose to the scan\'s', () => {
  const clip = GLTF.animations[0];
  for (const c of clip.channels) {
    const name = GLTF.nodes[c.target.node].name, q = accessor(clip.samplers[c.sampler].output);
    assert.ok(Math.abs(Math.abs(bones[name].quaternion.dot(new THREE.Quaternion(q[0], q[1], q[2], q[3]))) - 1) < 1e-6, `${name} is in IdleRest`);
  }
  assert.equal(influence('ArmDown_L'), 1);
  assert.equal(influence('ArmDown_R'), 1);
  for (const S of 'LR') {
    assert.ok(Math.abs(body.internals.eA[S] - 50 * DEG) < 0.5 * DEG, `bound at 50° (${(body.internals.eA[S] / DEG).toFixed(2)})`);
    assert.ok(body.internals.eI[S] > 5 * DEG && body.internals.eI[S] < 15 * DEG, `hanging at ${(body.internals.eI[S] / DEG).toFixed(2)}°`);
  }
  // IdleRest puts the elbows and wrists back where the scan has them (RIG_CONTRACT §2.2, ±15 mm).
  scene.updateMatrixWorld(true);
  const at = (name) => bones[name].getWorldPosition(new THREE.Vector3());
  for (const [name, x, y, z] of [['Forearm_L', 0.641, 0.667, 0.01], ['Forearm_R', -0.628, 0.667, 0.03], ['Hand_L', 0.621, 0.428, 0.07], ['Hand_R', -0.608, 0.428, 0.09]]) {
    assert.ok(at(name).distanceTo(new THREE.Vector3(x, y, z)) < 0.015, `${name} at rest is ${(at(name).distanceTo(new THREE.Vector3(x, y, z)) * 1000).toFixed(1)} mm from the scan's`);
  }
});

test('at rest he keeps the ball, top, soles and anchors t3boii.js has always placed things by', () => {
  scene.updateMatrixWorld(true);
  const skin = body.character.getObjectByProperty('isSkinnedMesh', true) && (() => { let m; body.character.traverse((o) => { if (o.isSkinnedMesh && o.material?.name === 'Material_0') m = o; }); return m; })();
  const p = new THREE.Vector3(), ballPts = [];
  let top = -Infinity, low = Infinity;
  const skinIdx = skin.geometry.attributes.skinIndex, skinW = skin.geometry.attributes.skinWeight;
  const limbs = new Set(skin.skeleton.bones.map((b, i) => (/Arm|Forearm|Hand|Thumb|Index|Middle|Ring|Pinky|Thigh|Shin|Foot|Toe|Clavicle/.test(b.name) ? i : -1)).filter((i) => i >= 0));
  for (let i = 0; i < skin.geometry.attributes.position.count; i += 1) {
    skin.getVertexPosition(i, p).applyMatrix4(skin.matrixWorld);
    top = Math.max(top, p.y); low = Math.min(low, p.y);
    let limb = 0;
    for (const k of ['x', 'y', 'z', 'w']) if (limbs.has(skinIdx[`get${k.toUpperCase()}`](i))) limb += skinW[`get${k.toUpperCase()}`](i);
    if (p.y > 0.55 && p.y < 1.65 && limb === 0 && i % 3 === 0) ballPts.push(p.clone());
  }
  // The scan's own best-fit ball (Stage 2 QA, the same fit on SRC): the rebuild must not move it.
  // (T3BOII.ball is where the rings hug him, a little larger than the fit; it stays as it was.)
  const { centre, r } = fitSphere(ballPts);
  const SRC_BALL = { x: -0.0042, y: 1.0245, r: 0.6427 };
  assert.ok(Math.abs(centre.x - SRC_BALL.x) < 0.005 && Math.abs(centre.y - SRC_BALL.y) < 0.005, `ball centre (${centre.x.toFixed(4)}, ${centre.y.toFixed(4)})`);
  assert.ok(Math.abs(r - SRC_BALL.r) < 0.005, `ball radius ${r.toFixed(4)}`);
  assert.ok(top <= T3BOII.top && Math.abs(top - 1.7) < 0.001, `top ${top.toFixed(4)}`);
  assert.ok(Math.abs(low - (T3BOII.ball.y - T3BOII.soles * T3BOII.ball.r)) < 0.002, `soles ${low.toFixed(4)}`);
  for (const a of [T3BOII.anchors.forehead, T3BOII.anchors.mouth, { x: 0.36, y: 0.86 }, { x: -0.36, y: 0.86 }]) {
    const hit = new THREE.Raycaster(new THREE.Vector3(a.x, a.y, 5), new THREE.Vector3(0, 0, -1)).intersectObject(body.character, true)
      .find((h) => h.object.isSkinnedMesh && !h.object.name.startsWith('Lid'));
    assert.equal(hit?.object.material.name, 'Material_0', `the ray at (${a.x}, ${a.y}) lands on his skin`);
  }
});

test('no clamp: held overhead, his arm goes up past 146° and the shoulder shrugs under it', () => {
  debug.arms = { L: { abduct: 2.6 } };
  frame(calm());
  const e = Math.acos(-ownDir('UpperArm_L').y);
  debug.arms = null;
  // Asked for 149°; the solver may lay it along the ball, never stop it short of the raise.
  assert.ok(e >= 2.55, `the arm reaches ${(e / DEG).toFixed(1)}°`);
  assert.ok(influence('ArmRaise_L') + influence('ArmHigh_L') > 0.999, 'the raised keys carry the shoulder');
  const clavicle = rest.Clavicle_L.q.clone().invert().multiply(bones.Clavicle_L.quaternion);
  assert.ok(2 * Math.acos(Math.min(1, Math.abs(clavicle.w))) > 0.2, 'the clavicle lifts');
});

test('a held reach goes where it was asked when that is clear of his ball, and is turned out of it when not', () => {
  const reached = (S, s) => RIG.armAngles(Yv.clone().applyQuaternion(rest[`Clavicle_${S}`].wq.clone().multiply(rest[`Clavicle_${S}`].q.clone().invert())
    .multiply(bones[`Clavicle_${S}`].quaternion).multiply(bones[`UpperArm_${S}`].quaternion)), s);
  for (const [S, s] of [['L', 1], ['R', -1]]) {
    // Forward and a little out: clear of him, so exactly where it was asked.
    debug.arms = { [S]: { flex: 0.9, across: -0.4 } };
    frame(calm());
    let { f, x } = reached(S, s);
    assert.ok(Math.abs(f - 0.9) < 0.02 && Math.abs(x + 0.4) < 0.02, `${S}: forward ${f.toFixed(3)}, across ${x.toFixed(3)}`);
    assert.equal(body.internals.arms[S].pushed, 0);
    // Across the front of him: his arms are too short to cross his ball, so the arm is turned out
    // of it, still reaching forward.
    debug.arms = { [S]: { flex: 1.2, across: 0.3 } };
    frame(calm());
    ({ f, x } = reached(S, s));
    assert.ok(body.internals.arms[S].pushed > 0.3 && body.internals.arms[S].depth <= 0.003, `${S}: turned ${body.internals.arms[S].pushed.toFixed(2)} rad out of his ball`);
    assert.ok(f > 0.9, `${S}: still reaching forward (${f.toFixed(2)})`);
  }
  debug.arms = null;
});

const MOODS = {
  calm: {}, stretch: { stretch: 1 }, spinning: { spinning: 1 }, dance: { D: 1 }, power: { p: 1 }, held: { held: true, ay: 900, ax: -600 },
  crying: { sad: 1, sob: 1, shudder: 0.6 }, petted: { L: 1 }, asleep: { S: 1, headDip: 0.15 }, fretful: { fretful: 1 }, startled: { startle: 1 },
  everything: { stretch: 1, p: 1, D: 1, spinning: 1 },
};

test('across every mood and a dance\'s beats, his arms stay out of his ball, every bone and shape finite', () => {
  for (const [mood, extra] of Object.entries(MOODS)) {
    for (let k = 0; k < 24; k += 1) {
      const t = 1 + k * 0.37;
      frame(calm(t, { ...extra, beat: t * 13.2, drift: Math.sin(t), breath: Math.sin(t * 1.4) }));
      for (const b of Object.values(bones)) assert.ok(finite(...b.quaternion.toArray()), `${mood}: ${b.name}`);
      for (const [name, m] of Object.entries(morphs)) { const v = m.meshes[0].morphTargetInfluences[m.index]; assert.ok(v >= 0 && v <= 1, `${mood}: ${name} ${v}`); }
      for (const S of 'LR') assert.ok(body.internals.arms[S].depth <= 0.003, `${mood} at ${t.toFixed(2)}: arm ${S} ${(body.internals.arms[S].depth * 1000).toFixed(1)} mm in his ball`);
    }
  }
});

test('the collision is stable and monotonic: a slower raise only ever lifts the arm, and the same pose twice gives the same arm', () => {
  for (const [S, s] of [['L', 1], ['R', -1]]) {
    let last = -1, lastDir = null, top = 0;
    for (let i = 0; i <= 120; i += 1) {
      const asked = (20 + 150 * i / 120) * DEG;
      debug.arms = { [S]: { abduct: asked } };
      frame(calm());
      const dir = ownDir(`UpperArm_${S}`), e = Math.acos(-dir.y);
      // Up to where his arm meets the top of his ball, it goes as high as asked; past that, the least
      // turn out of the ball tips it out a little rather than up.
      if (asked <= 160 * DEG) assert.ok(e >= last - 1e-4, `${S}: asked ${(asked / DEG).toFixed(1)}°, reached ${(e / DEG).toFixed(2)}° after ${(last / DEG).toFixed(2)}°`);
      top = Math.max(top, e);
      assert.ok(e >= top - 1.5 * DEG, `${S}: asked ${(asked / DEG).toFixed(1)}°, reached ${(e / DEG).toFixed(2)}°, ${(top / DEG).toFixed(2)}° at most`);
      if (lastDir) assert.ok(dir.angleTo(lastDir) < 3 * DEG, `${S}: no jump at ${(asked / DEG).toFixed(1)}°`);
      assert.ok(body.internals.arms[S].depth <= 0.003, `${S}: out of his ball at ${(asked / DEG).toFixed(1)}°`);
      last = e; lastDir = dir;
    }
    assert.ok(top > 160 * DEG, `${S} reaches ${(top / DEG).toFixed(1)}° overhead`);
    debug.arms = { [S]: { abduct: 0.52, flex: 0.5, across: 0.13, twist: -0.6, elbow: 1.2, wrist: 0.8 } };
    for (let k = 0; k < 600; k += 1) frame(calm());   // let the springs of earlier poses settle
    const once = bones[`UpperArm_${S}`].quaternion.clone();
    frame(calm());
    once.toArray().forEach((v, k) => assert.ok(Math.abs(v - bones[`UpperArm_${S}`].quaternion.toArray()[k]) < 1e-12, `${S}: the hug is the same twice`));
    assert.ok(body.internals.arms[S].depth <= 0.003, `${S}: the hug keeps the arm out of his ball`);
  }
  debug.arms = null;
});

test('the twist bones carry half of each segment\'s twist', () => {
  debug.arms = { L: { abduct: 0.8, twist: 0.9, wrist: 0.3 }, R: { abduct: 0.6, twist: -0.7 } };
  frame(calm());
  debug.arms = null;
  for (const S of 'LR') {
    bones[`Hand_${S}`].quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(Yv, 0.6));
    const hand = RIG.twistAngle(rest[`Hand_${S}`].q.clone().invert().multiply(bones[`Hand_${S}`].quaternion));
    // pose() set ForearmTwist from the hand before this extra turn; set it again the same way.
    body.pose(calm());
    const handNow = RIG.twistAngle(rest[`Hand_${S}`].q.clone().invert().multiply(bones[`Hand_${S}`].quaternion));
    const fore = RIG.twistAngle(rest[`ForearmTwist_${S}`].q.clone().invert().multiply(bones[`ForearmTwist_${S}`].quaternion));
    assert.ok(Math.abs(fore - handNow / 2) < 1e-4, `${S}: forearm twist ${fore} of hand ${handNow} (${hand})`);
    const upper = RIG.twistAngle(rest[`UpperArm_${S}`].q.clone().invert().multiply(bones[`UpperArm_${S}`].quaternion));
    const upperTwist = RIG.twistAngle(rest[`UpperArmTwist_${S}`].q.clone().invert().multiply(bones[`UpperArmTwist_${S}`].quaternion));
    assert.ok(Math.abs(upperTwist + upper / 2) < 1e-4, `${S}: the upper twist bone undoes half the arm's twist`);
  }
});

test('the source: no shoulder clamp, no skinning.js, no lip shader', () => {
  const source = readFileSync(new URL('../../Resources/Pet/bodies/t3boii.js', import.meta.url), 'utf8');
  for (const gone of ['SHOULDERS', 'skinning.js', 'uPucker', 'uSmirk', 'uFrown', 'uMouthRest', 'Bone_0']) assert.ok(!source.includes(gone), `no ${gone}`);
  assert.ok(!existsSync(new URL('../../Resources/Pet/skinning.js', import.meta.url)));
  // The collision table names only bones the model has, with the lengths its joints give.
  const skeleton = expectedSkeleton();
  for (const S of 'LR') for (const st of COLLISION.stations[S]) {
    assert.ok(BIND[st.bone], st.bone);
    const kids = skeleton.filter(([n, parent]) => parent === st.bone && !/Twist/.test(n));
    if (kids.length === 1) assert.ok(Math.abs(headOf(kids[0][0]).distanceTo(headOf(st.bone)) - st.len) < 0.001, `${st.bone}'s length`);
  }
});
