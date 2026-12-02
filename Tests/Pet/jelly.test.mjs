import { test } from 'node:test';
import assert from 'node:assert/strict';
import { register } from 'node:module';

register('./three-hooks.mjs', import.meta.url);
const THREE = await import('three');
const { jelly, smoothNormals } = await import('../../Resources/Pet/jelly.js');

/// What three hands a standard material's onBeforeCompile, run through it.
function compile(material) {
  const shader = { vertexShader: THREE.ShaderLib.standard.vertexShader, fragmentShader: THREE.ShaderLib.standard.fragmentShader, uniforms: {} };
  material.onBeforeCompile(shader, {});
  return shader;
}

const count = (text, part) => text.split(part).length - 1;

test('smoothed normals are the mean of every normal at a corner, so a cube\'s point out of its corners', () => {
  const geometry = new THREE.BoxGeometry(2, 2, 2);
  smoothNormals(geometry);
  const position = geometry.attributes.position, smooth = geometry.attributes.jellySmooth;
  for (let i = 0; i < position.count; i += 1) {
    const corner = new THREE.Vector3().fromBufferAttribute(position, i).normalize();
    const n = new THREE.Vector3().fromBufferAttribute(smooth, i);
    assert.ok(n.distanceTo(corner) < 1e-6, `vertex ${i} points out of its corner`);
  }
});

test('jelly shades a body\'s lit materials on top of its own patch, once each, and leaves what it keeps alone', () => {
  const skin = new THREE.MeshStandardMaterial({ name: 'skin' });
  skin.onBeforeCompile = (shader) => { shader.fragmentShader = shader.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n  diffuseColor.rgb *= 0.5;'); };
  const eye = new THREE.MeshStandardMaterial({ name: 'eye' });
  const flat = new THREE.MeshStandardMaterial({ name: 'faceted' });
  const glow = new THREE.MeshBasicMaterial({ name: 'glow' });
  const box = () => new THREE.BoxGeometry();
  const facetGeometry = box();
  const root = new THREE.Group().add(
    new THREE.Mesh(box(), skin), new THREE.Mesh(box(), skin), new THREE.Mesh(box(), eye),
    new THREE.Mesh(facetGeometry, flat), new THREE.Mesh(box(), glow),
  );
  const keys = { skin: skin.customProgramCacheKey(), eye: eye.customProgramCacheKey() };
  const eyeHook = eye.onBeforeCompile;

  const shaded = jelly(root, { keep: (m) => m === eye, facets: (m) => m === flat });

  assert.deepEqual(shaded.map((m) => m.name).sort(), ['faceted', 'skin']);
  const s = compile(skin);
  assert.match(s.fragmentShader, /diffuseColor\.rgb \*= 0\.5;/, 'the body\'s own patch still runs');
  assert.equal(count(s.fragmentShader, 'vec3 jellyShade('), 1, 'shaded once, though two meshes share it');
  assert.match(s.fragmentShader, /outgoingLight = jellyShade\([^;]*\);\s*#include <opaque_fragment>/, 'jelly sets the lit colour');
  assert.notEqual(skin.customProgramCacheKey(), keys.skin, 'a jelly program of its own');
  assert.doesNotMatch(s.vertexShader, /jellySmooth/, 'a smooth mesh needs no smoothed normals');

  assert.equal(eye.onBeforeCompile, eyeHook);
  assert.equal(eye.customProgramCacheKey(), keys.eye);
  assert.doesNotMatch(compile(eye).fragmentShader, /jellyShade/);

  const f = compile(flat);
  assert.ok(facetGeometry.attributes.jellySmooth, 'a faceted mesh gets smoothed normals');
  assert.match(f.vertexShader, /#include <defaultnormal_vertex>\s*vJellySmooth = /, 'turned with the body\'s final normal');
  assert.match(f.fragmentShader, /jellyShade\(diffuseColor\.rgb, normal, normalize\(normalize\(vJellySmooth\)/, 'its glint comes off them');
});
