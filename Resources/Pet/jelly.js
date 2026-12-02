// Jelly: how both pets are lit. Their own lit materials keep every patch their body makes (shapes,
// eyes, lids, glows, tint, blush, power) and jelly replaces only how the lit colour is worked out
// from them: a soft wrapped key, a cool sky, light scattered through the thin edges and back
// through the body from the rim light behind, and a wet glint. Dark ink in a texture (T3boii's
// T3 logo, his pupils, the inside of his mouth) is printed on the jelly: no light comes through
// it and it takes no glint. Effects and anything a body keeps out stay lit by the scene's lights.

import * as THREE from 'three';

// Where pet.js puts its key (warm, upper left) and rim (violet, behind right) lights.
export const KEY_AT = [-2.4, 4.4, 3.8];
export const RIM_AT = [2.2, 2.8, -2.6];

const vec3 = (v) => `vec3(${v.map((c) => c.toFixed(4)).join(', ')})`;

const SHADE = `
vec3 jellyShade(vec3 albedo, vec3 n, vec3 sn, vec3 v, vec3 glow) {
  vec3 l = normalize((viewMatrix * vec4(${vec3(KEY_AT)}, 0.0)).xyz);
  vec3 lr = normalize((viewMatrix * vec4(${vec3(RIM_AT)}, 0.0)).xyz);
  float ndv = max(dot(n, v), 0.0);
  float diff = max(0.0, (dot(n, l) + 0.6) / 1.6);
  float thin = pow(1.0 - ndv, 1.6);
  float paint = smoothstep(0.02, 0.25, dot(albedo, vec3(0.2126, 0.7152, 0.0722)));
  vec3 body = albedo * vec3(0.82, 0.9, 1.12);
  vec3 scatter = mix(body, vec3(0.75, 0.35, 0.95), 0.45) * paint;
  float back = pow(max(dot(v, -normalize(lr + n * 0.5)), 0.0), 2.5) * (0.4 + thin);
  float nh = max(dot(sn, normalize(l + v)), 0.0);
  float glint = (pow(nh, 64.0) * 0.26 + pow(nh, 320.0) * 0.5) * paint;
  vec3 sky = mix(vec3(0.16, 0.13, 0.22), vec3(0.9, 0.82, 1.0), inverseTransformDirection(n, viewMatrix).y * 0.5 + 0.5);
  return body * (vec3(1.0, 0.92, 0.85) * diff * 0.95 + sky * 0.3) * (1.0 - 0.35 * thin) + scatter * (thin * 0.55 + back * 1.3) + glint + glow;
}
`;

// A faceted mesh's glint comes off its smoothed normals (turned as the body turns the facet's
// own), with the normal map's detail on top: off the facets themselves, a glint lights a whole
// facet white.
const FACET_VERTEX = `
  vJellySmooth = normalMatrix * jellyTurn(normalize(normal), normalize(objectNormal), jellySmooth);`;
const FACET_HEAD = `attribute vec3 jellySmooth;
varying vec3 vJellySmooth;
vec3 jellyTurn(vec3 a, vec3 b, vec3 x) {
  vec3 k = cross(a, b);
  float c = dot(a, b);
  return c < -0.999 ? -x : x * c + cross(k, x) + k * dot(k, x) / (1.0 + c);
}
`;

/// Shades every lit material under `root` as jelly, once each, except those `keep(material)`
/// leaves lit by the scene's lights. `facets(material)` marks a flat-shaded one: its meshes get
/// smoothed normals for the glint. Returns the materials it shaded.
export function jelly(root, { keep = () => false, facets = () => false } = {}) {
  const shaded = new Map();
  root.traverse((o) => {
    if (!o.isMesh || !o.material?.isMeshStandardMaterial || keep(o.material)) return;
    const flat = facets(o.material);
    if (flat) smoothNormals(o.geometry);
    shaded.set(o.material, flat);
  });
  for (const [material, flat] of shaded) shade(material, flat);
  return [...shaded.keys()];
}

function shade(material, flat) {
  const prior = material.onBeforeCompile;
  const key = material.customProgramCacheKey();
  material.onBeforeCompile = (shader, renderer) => {
    prior.call(material, shader, renderer);
    if (flat) {
      shader.vertexShader = FACET_HEAD + shader.vertexShader.replace('#include <defaultnormal_vertex>', `#include <defaultnormal_vertex>${FACET_VERTEX}`);
    }
    const sn = flat ? 'normalize(normalize(vJellySmooth) * faceDirection + normal - nonPerturbedNormal)' : 'normal';
    shader.fragmentShader = (flat ? 'varying vec3 vJellySmooth;\n' : '') + shader.fragmentShader
      .replace('void main() {', `${SHADE}\nvoid main() {`)
      .replace('#include <opaque_fragment>', `outgoingLight = jellyShade(diffuseColor.rgb, normal, ${sn}, normalize(vViewPosition), totalEmissiveRadiance);\n#include <opaque_fragment>`);
  };
  material.customProgramCacheKey = () => `${key}|jelly${flat ? ':facets' : ''}`;
  material.needsUpdate = true;
}

/// Sets `jellySmooth` on `geometry`: at each vertex, the mean of the normals of every vertex at
/// the same place.
export function smoothNormals(geometry) {
  const position = geometry.attributes.position, normal = geometry.attributes.normal;
  const at = new Map(), keys = [];
  for (let i = 0; i < position.count; i += 1) {
    const k = `${position.getX(i).toFixed(5)},${position.getY(i).toFixed(5)},${position.getZ(i).toFixed(5)}`;
    keys.push(k);
    const sum = at.get(k) ?? at.set(k, new THREE.Vector3()).get(k);
    sum.x += normal.getX(i); sum.y += normal.getY(i); sum.z += normal.getZ(i);
  }
  const smooth = new Float32Array(position.count * 3);
  for (let i = 0; i < position.count; i += 1) {
    const sum = at.get(keys[i]);
    const n = sum.lengthSq() > 1e-12 ? sum.clone().normalize() : new THREE.Vector3().fromBufferAttribute(normal, i);
    smooth.set([n.x, n.y, n.z], i * 3);
  }
  geometry.setAttribute('jellySmooth', new THREE.BufferAttribute(smooth, 3));
}
