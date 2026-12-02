"""Read the untouched source GLB (SRC) into plain arrays, in glTF axes (Y up, he faces +Z)."""
import hashlib

import numpy as np

from .gltf_io import GLB, node_local


class Src:
    def __init__(self, path):
        g = self.glb = GLB(path)
        j = g.json
        self.nodes = j['nodes']
        body = j['meshes'][0]
        p0, p1 = body['primitives']
        a = p0['attributes']
        self.pos = g.accessor(a['POSITION']).astype(np.float64)
        self.pos32 = g.accessor(a['POSITION'])
        self.nrm = g.accessor(a['NORMAL']).astype(np.float64)
        self.uv = g.accessor(a['TEXCOORD_0'])            # float32, kept byte-exact
        self.col_raw = g.accessor_raw(a['COLOR_0']) if hasattr(g, 'accessor_raw') else None
        self.col_acc = j['accessors'][a['COLOR_0']]
        self.col = g.accessor(a['COLOR_0'])
        self.joints = g.accessor(a['JOINTS_0']).astype(int)
        self.weights = g.accessor(a['WEIGHTS_0']).astype(np.float64)
        self.idx0 = g.accessor(p0['indices']).reshape(-1, 3).astype(np.int64)
        self.idx1 = g.accessor(p1['indices']).reshape(-1, 3).astype(np.int64)
        self.target_names = body['extras']['targetNames']
        self.targets = {n: g.accessor(t['POSITION']).astype(np.float64) for n, t in zip(self.target_names, p0['targets'])}
        self.target_nrm = {n: g.accessor(t['NORMAL']).astype(np.float64) for n, t in zip(self.target_names, p0['targets'])}
        self.materials = j['materials']
        self.mat_names = [m['name'] for m in j['materials']]
        self.prim_mats = [self.mat_names[p0['material']], self.mat_names[p1['material']]]
        # lids
        self.lids = {}
        for m in j['meshes'][1:]:
            p = m['primitives'][0]; a = p['attributes']
            side = m['name'][-1]
            self.lids[side] = dict(
                name=m['name'],
                pos=g.accessor(a['POSITION']).astype(np.float64), pos32=g.accessor(a['POSITION']),
                nrm=g.accessor(a['NORMAL']).astype(np.float64),
                col=g.accessor(a['COLOR_0']), col_acc=j['accessors'][a['COLOR_0']],
                idx=g.accessor(p['indices']).reshape(-1, 3).astype(np.int64),
                target_names=m['extras']['targetNames'],
                targets=[g.accessor(t['POSITION']).astype(np.float64) for t in p['targets']],
                target_nrm=[g.accessor(t['NORMAL']).astype(np.float64) for t in p['targets']],
                material=j['materials'][p['material']])
        # images, in glTF image order, raw bytes
        self.images = []
        for im in j['images']:
            raw = g.view_bytes(im['bufferView'])
            self.images.append(dict(name=im['name'], mime=im['mimeType'], bytes=raw,
                                    sha256=hashlib.sha256(raw).hexdigest()))
        self.textures = j['textures']; self.samplers = j['samplers']
        # bone world matrices (bind), by name
        parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get('children', []):
                parent[c] = i
        self.world = {}
        for i, n in enumerate(self.nodes):
            M = node_local(n); k = i
            while k in parent:
                k = parent[k]; M = node_local(self.nodes[k]) @ M
            self.world[n.get('name', str(i))] = M
        sk = j['skins'][0]
        self.joint_names = [self.nodes[i]['name'] for i in sk['joints']]
        self.ibm = g.accessor(sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)

    def dominant_joint(self):
        k = np.argmax(self.weights, 1)
        return np.array([self.joint_names[self.joints[i, k[i]]] for i in range(len(k))])
