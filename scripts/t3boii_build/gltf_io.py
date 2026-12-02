"""Minimal GLB reader and writer (numpy only), so the build controls every byte it ships.

The reader returns accessor data as numpy arrays (sparse accessors resolved). The writer packs
buffer views 4-byte aligned, writes min/max on POSITION accessors, and can carry raw image
bytes through untouched, which is how the texture images stay byte-identical to the source.
"""
import json
import struct

import numpy as np

COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
COMP_ID = {np.dtype(v): k for k, v in COMP.items()}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
TYPE_OF = {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3', 4: 'VEC4', 16: 'MAT4'}


class GLB:
    def __init__(self, path):
        data = open(path, 'rb').read()
        magic, version, length = struct.unpack('<4sII', data[:12])
        assert magic == b'glTF' and version == 2
        jlen, jtype = struct.unpack('<I4s', data[12:20])
        self.json = json.loads(data[20:20 + jlen])
        off = 20 + jlen
        blen, btype = struct.unpack('<I4s', data[off:off + 8])
        self.bin = data[off + 8:off + 8 + blen]

    def view_bytes(self, i):
        bv = self.json['bufferViews'][i]
        o = bv.get('byteOffset', 0)
        return self.bin[o:o + bv['byteLength']]

    def accessor(self, i):
        a = self.json['accessors'][i]
        n = NCOMP[a['type']]
        dt = COMP[a['componentType']]
        if 'bufferView' in a:
            bv = self.json['bufferViews'][a['bufferView']]
            stride = bv.get('byteStride')
            base = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
            item = np.dtype(dt).itemsize * n
            if stride and stride != item:
                raw = np.frombuffer(self.bin, np.uint8, a['count'] * stride, base).reshape(a['count'], stride)[:, :item]
                arr = np.ascontiguousarray(raw).view(dt).reshape(a['count'], n)
            else:
                arr = np.frombuffer(self.bin, dt, a['count'] * n, base).reshape(a['count'], n).copy()
        else:
            arr = np.zeros((a['count'], n), dt)
        if 'sparse' in a:
            sp = a['sparse']
            ii = sp['indices']; vv = sp['values']
            ibv = self.json['bufferViews'][ii['bufferView']]
            idx = np.frombuffer(self.bin, COMP[ii['componentType']], sp['count'],
                                ibv.get('byteOffset', 0) + ii.get('byteOffset', 0))
            vbv = self.json['bufferViews'][vv['bufferView']]
            val = np.frombuffer(self.bin, dt, sp['count'] * n, vbv.get('byteOffset', 0) + vv.get('byteOffset', 0)).reshape(-1, n)
            arr = arr.copy(); arr[idx] = val
        if a.get('normalized') and dt != np.float32:
            arr = arr.astype(np.float64) / np.iinfo(dt).max
        return arr


class Writer:
    """Accumulates buffer views and accessors; `to_glb` packs JSON + BIN."""

    def __init__(self):
        self.j = {'asset': {'version': '2.0'}, 'buffers': [], 'bufferViews': [], 'accessors': []}
        self.chunks = []
        self.size = 0

    def view(self, raw, target=None):
        pad = (-self.size) % 4
        if pad:
            self.chunks.append(b'\0' * pad); self.size += pad
        bv = {'buffer': 0, 'byteOffset': self.size, 'byteLength': len(raw)}
        if target:
            bv['target'] = target
        self.chunks.append(raw); self.size += len(raw)
        self.j['bufferViews'].append(bv)
        return len(self.j['bufferViews']) - 1

    def accessor(self, arr, target=None, minmax=False, normalized=False):
        arr = np.ascontiguousarray(arr)
        if arr.ndim == 1:
            arr = arr[:, None]
        n = arr.shape[1]
        acc = {'bufferView': self.view(arr.tobytes(), target), 'componentType': COMP_ID[arr.dtype],
               'count': int(arr.shape[0]), 'type': TYPE_OF[n]}
        if normalized:
            acc['normalized'] = True
        if minmax:
            acc['min'] = [float(x) for x in arr.min(0)]
            acc['max'] = [float(x) for x in arr.max(0)]
        self.j['accessors'].append(acc)
        return len(self.j['accessors']) - 1

    def sparse_accessor(self, arr, minmax=True):
        """A float VEC3 morph delta, stored sparse when that is smaller (zero rows dropped)."""
        arr = np.ascontiguousarray(arr, np.float32)
        nz = np.nonzero(np.any(arr != 0, axis=1))[0].astype(np.uint32)
        if len(nz) * 16 >= arr.nbytes or len(nz) == 0:
            if len(nz) == 0:
                acc = {'componentType': 5126, 'count': int(arr.shape[0]), 'type': 'VEC3',
                       'min': [0.0, 0.0, 0.0], 'max': [0.0, 0.0, 0.0]}
                self.j['accessors'].append(acc)
                return len(self.j['accessors']) - 1
            return self.accessor(arr, minmax=minmax)
        vals = arr[nz]
        iv = self.view(nz.tobytes()); vv = self.view(vals.tobytes())
        acc = {'componentType': 5126, 'count': int(arr.shape[0]), 'type': 'VEC3',
               'sparse': {'count': int(len(nz)), 'indices': {'bufferView': iv, 'componentType': 5125},
                          'values': {'bufferView': vv}}}
        if minmax:
            acc['min'] = [float(min(0.0, x)) for x in vals.min(0)]
            acc['max'] = [float(max(0.0, x)) for x in vals.max(0)]
        self.j['accessors'].append(acc)
        return len(self.j['accessors']) - 1

    def to_glb(self, path):
        binary = b''.join(self.chunks)
        binary += b'\0' * ((-len(binary)) % 4)
        self.j['buffers'] = [{'byteLength': len(binary)}]
        js = json.dumps(self.j, separators=(',', ':'), sort_keys=False).encode()
        js += b' ' * ((-len(js)) % 4)
        total = 12 + 8 + len(js) + 8 + len(binary)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sII', b'glTF', 2, total))
            f.write(struct.pack('<I4s', len(js), b'JSON')); f.write(js)
            f.write(struct.pack('<I4s', len(binary), b'BIN\0')); f.write(binary)
        return total


def node_local(n):
    if 'matrix' in n:
        return np.array(n['matrix'], float).reshape(4, 4).T
    t = n.get('translation', [0, 0, 0]); r = n.get('rotation', [0, 0, 0, 1]); s = n.get('scale', [1, 1, 1])
    M = np.eye(4); M[:3, :3] = quat_to_mat(r) * np.array(s); M[:3, 3] = t
    return M


def quat_to_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def mat_to_quat(R):
    """Rotation matrix -> (x, y, z, w), w >= 0."""
    m = R
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2
        w = 0.25 * s; x = (m[2, 1] - m[1, 2]) / s; y = (m[0, 2] - m[2, 0]) / s; z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        w = (m[2, 1] - m[1, 2]) / s; x = 0.25 * s; y = (m[0, 1] + m[1, 0]) / s; z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        w = (m[0, 2] - m[2, 0]) / s; x = (m[0, 1] + m[1, 0]) / s; y = 0.25 * s; z = (m[1, 2] + m[2, 1]) / s
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        w = (m[1, 0] - m[0, 1]) / s; x = (m[0, 2] + m[2, 0]) / s; y = (m[1, 2] + m[2, 1]) / s; z = 0.25 * s
    q = np.array([x, y, z, w]); q /= np.linalg.norm(q)
    return q if q[3] >= 0 else -q
