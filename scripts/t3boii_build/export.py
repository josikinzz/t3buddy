"""Write the finished GLB directly (no Blender exporter), so names, primitive order, sparse
morphs, the IdleRest clip and the source image bytes are exactly as the contract says."""
import numpy as np

from .gltf_io import Writer, mat_to_quat

BODY_TARGETS = ['Mouth_Open', 'Smile', 'Frown', 'Pucker', 'Smirk_L', 'Smirk_R',
                'ArmUp_L', 'ArmUp_R', 'ArmDown_L', 'ArmDown_R', 'ArmFwd_L', 'ArmFwd_R',
                'ArmSide_L', 'ArmSide_R', 'ArmHigh_L', 'ArmHigh_R', 'ArmRaise_L', 'ArmRaise_R',
                'LegFwd_L', 'LegFwd_R', 'ArmBack_L', 'ArmBack_R', 'LegHalf_L', 'LegHalf_R', 'ArmFwdHalf_L', 'ArmFwdHalf_R',
                'ArmBackHalf_L', 'ArmBackHalf_R', 'ArmFwdMid_L', 'ArmFwdMid_R',
                'ArmBackFar_L', 'ArmBackFar_R', 'ArmFwdLow_L', 'ArmFwdLow_R']


def write_glb(path, src, sk, prims, lids, idle_rest, materials_extra=None):
    """prims: list of dicts {material, pos, nrm, uv?, col?, joints, weights, idx, targets:{name:(dpos,dnrm)}}
    in primitive order. lids: {'L': dict(...), 'R': ...} with SRC-style data plus joints/weights.
    idle_rest: {bone_name: quaternion xyzw}."""
    w = Writer()
    j = w.j
    j['asset'] = {'version': '2.0', 'generator': 'T3boii rebuild (scripts/build_t3boii.py)'}
    # ---- images / textures / samplers: SRC bytes, SRC order
    j['images'] = []
    for im in src.images:
        bv = w.view(im['bytes'])
        j['images'].append({'bufferView': bv, 'mimeType': im['mime'], 'name': im['name']})
    j['samplers'] = [dict(s) for s in src.samplers]
    j['textures'] = [dict(t) for t in src.textures]
    # ---- materials
    srcmat = {m['name']: m for m in src.materials}
    mats = [srcmat['Material_0'], srcmat['Soft_skin_eyelids'],
            {'name': 'T3_Mouth_Void', 'doubleSided': False, 'alphaMode': 'OPAQUE', 'emissiveFactor': [0, 0, 0],
             'pbrMetallicRoughness': {'baseColorFactor': [0.008, 0.006, 0.009, 1.0], 'metallicFactor': 0.0,
                                      'roughnessFactor': 1.0}}]
    j['materials'] = [dict(m) for m in mats]
    mat_index = {m['name']: i for i, m in enumerate(j['materials'])}

    # ---- nodes: armature node 0, joints, meshes
    names = sk.names
    nodes = [{'name': 'T3boii', 'children': []}]
    jnode = {}
    for n in names:
        jnode[n] = len(nodes)
        q = sk.bind_q[n]; t = sk.bind_t[n]
        nd = {'name': n, 'translation': [float(x) for x in t], 'rotation': [float(x) for x in q]}
        nodes.append(nd)
    for n in names:
        p = sk.parent[n]
        if p is not None:
            nodes[jnode[p]].setdefault('children', []).append(jnode[n])
    nodes[0]['children'].append(jnode['Root'])
    # inverse bind matrices
    ibm = np.stack([np.linalg.inv(sk.W[n]) for n in names]).astype(np.float32)
    ibm_acc = w.accessor(ibm.transpose(0, 2, 1).reshape(-1, 16))
    j['skins'] = [{'name': 'T3boiiSkin', 'joints': [jnode[n] for n in names], 'inverseBindMatrices': ibm_acc,
                   'skeleton': jnode['Root']}]

    def prim_json(p, target_names):
        a = {}
        a['POSITION'] = w.accessor(np.asarray(p['pos'], np.float32), target=34962, minmax=True)
        a['NORMAL'] = w.accessor(np.asarray(p['nrm'], np.float32), target=34962)
        if p.get('uv') is not None:
            a['TEXCOORD_0'] = w.accessor(np.asarray(p['uv'], np.float32), target=34962)
        if p.get('col') is not None:
            a['COLOR_0'] = w.accessor(np.asarray(p['col'], np.float32), target=34962)
        a['JOINTS_0'] = w.accessor(np.asarray(p['joints'], np.uint16), target=34962)
        a['WEIGHTS_0'] = w.accessor(np.asarray(p['weights'], np.float32), target=34962)
        idx = np.asarray(p['idx'], np.uint32).ravel()
        pj = {'attributes': a, 'indices': w.accessor(idx, target=34963), 'material': mat_index[p['material']], 'mode': 4}
        tg = []
        for tn in target_names:
            dp, dn = p['targets'][tn]
            tg.append({'POSITION': w.sparse_accessor(dp), 'NORMAL': w.sparse_accessor(dn, minmax=False)})
        if tg:
            pj['targets'] = tg
        return pj

    meshes = []
    body = {'name': 'T3_Body_Face', 'primitives': [prim_json(p, BODY_TARGETS) for p in prims],
            'weights': [0.0] * len(BODY_TARGETS), 'extras': {'targetNames': list(BODY_TARGETS)}}
    meshes.append(body)
    nodes.append({'name': 'T3_Body', 'mesh': 0, 'skin': 0}); nodes[0]['children'].append(len(nodes) - 1)
    for S in 'LR':
        L = lids[S]
        tn = L['target_names']
        pj = prim_json(dict(material='Soft_skin_eyelids', **{k: L[k] for k in ('pos', 'nrm', 'col', 'joints', 'weights', 'idx')},
                            targets={n: (d, dn) for n, d, dn in zip(tn, L['targets'], L['target_nrm'])}), tn)
        meshes.append({'name': 'Lid_' + S, 'primitives': [pj], 'weights': [0.0] * len(tn), 'extras': {'targetNames': list(tn)}})
        nodes.append({'name': 'Lid_' + S, 'mesh': len(meshes) - 1, 'skin': 0}); nodes[0]['children'].append(len(nodes) - 1)
    j['meshes'] = meshes
    j['nodes'] = nodes
    j['scenes'] = [{'name': 'Scene', 'nodes': [0]}]
    j['scene'] = 0
    # ---- IdleRest: one key at t = 0, rotations only
    tin = w.accessor(np.array([0.0], np.float32), minmax=True)
    samplers = []; channels = []
    for n in names:
        if n not in idle_rest:
            continue
        q = np.asarray(idle_rest[n], np.float32)[None]
        samplers.append({'input': tin, 'output': w.accessor(q), 'interpolation': 'STEP'})
        channels.append({'sampler': len(samplers) - 1, 'target': {'node': jnode[n], 'path': 'rotation'}})
    j['animations'] = [{'name': 'IdleRest', 'samplers': samplers, 'channels': channels}]
    size = w.to_glb(path)
    return size, jnode
