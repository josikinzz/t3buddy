"""Blender side: the inspectable .blend (armature, meshes, vertex groups, shape keys, the
IdleRest action, materials with SRC's images) and the QA metrics and sheets."""
import json
import os
import tempfile

import bpy
import mathutils
import numpy as np

from . import render as RD
from .build import SIDES, TAG, log
from .export import BODY_TARGETS
from .geom import rot_axis, rot_between, unit
from .gltf_io import GLB, mat_to_quat, quat_to_mat
from .rig import ARM_KEYS, HAND_TABLE, Rx, hand_flex, Ry, Rz, arm_correctives, solve_arm, twist_angle

Y = np.array([0, 1.0, 0]); Zv = np.array([0, 0, 1.0])
# arm_into_ball_mm covers the upper arm from here down, shoulder_band_into_ball_mm the band from
# u = 0.4 to here. Stage 2B split them at its solver's first station (0.78); the split stays there
# so reports compare across stages, though the solver now starts at the arm's top ring (collide.UA_T0)
BAND_SPLIT_U = 0.78


def Bv(g):
    return mathutils.Vector((g[0], -g[2], g[1]))


# ============================================================ scene
def load_images(src):
    imgs = {}
    for im in src.images:
        fd, p = tempfile.mkstemp(suffix='.jpg'); os.write(fd, im['bytes']); os.close(fd)
        b = bpy.data.images.load(p); b.name = im['name']; b.pack(); os.remove(p)
        if im['name'] != 'Image_0':
            b.colorspace_settings.name = 'Non-Color'
        imgs[im['name']] = b
    return imgs


def make_materials(imgs):
    mats = {}
    m = bpy.data.materials.new('Material_0'); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; Lk = nt.links
    bsdf = N['Principled BSDF']
    t0 = N.new('ShaderNodeTexImage'); t0.image = imgs['Image_0']
    t1 = N.new('ShaderNodeTexImage'); t1.image = imgs['Image_1']
    t2 = N.new('ShaderNodeTexImage'); t2.image = imgs['Image_2']
    vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'
    mul = N.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 1
    Lk.new(t0.outputs['Color'], mul.inputs[6]); Lk.new(vc.outputs['Color'], mul.inputs[7])
    Lk.new(mul.outputs[2], bsdf.inputs['Base Color'])
    sep = N.new('ShaderNodeSeparateColor'); Lk.new(t1.outputs['Color'], sep.inputs[0])
    Lk.new(sep.outputs[1], bsdf.inputs['Roughness']); Lk.new(sep.outputs[2], bsdf.inputs['Metallic'])
    nm = N.new('ShaderNodeNormalMap'); Lk.new(t2.outputs['Color'], nm.inputs['Color']); Lk.new(nm.outputs[0], bsdf.inputs['Normal'])
    mats['Material_0'] = m
    for name, col, rough in (('Repaired_back_skin', (0.783538, 0.768151, 0.806952), 0.62), ('Soft_skin_eyelids', (1, 1, 1), 0.62)):
        m = bpy.data.materials.new(name); m.use_nodes = True
        nt = m.node_tree; bsdf = nt.nodes['Principled BSDF']
        vc = nt.nodes.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'
        mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 1
        mul.inputs[6].default_value = (*col, 1)
        nt.links.new(vc.outputs['Color'], mul.inputs[7]); nt.links.new(mul.outputs[2], bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = rough; bsdf.inputs['Metallic'].default_value = 0
        mats[name] = m
    m = bpy.data.materials.new('T3_Mouth_Void'); m.use_nodes = True
    bsdf = m.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.008, 0.006, 0.009, 1); bsdf.inputs['Roughness'].default_value = 1.0
    bsdf.inputs['Metallic'].default_value = 0
    m.use_backface_culling = True
    mats['T3_Mouth_Void'] = m
    return mats


def build_armature(sk):
    arm = bpy.data.armatures.new('T3boii'); ob = bpy.data.objects.new('T3boii', arm)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    eb = {}
    for n in sk.names:
        b = arm.edit_bones.new(n)
        b.head = Bv(sk.head[n]); b.tail = Bv(sk.tail[n])
        b.align_roll(Bv(sk.zdir[n]))
        b.use_deform = n not in sk.no_deform
        eb[n] = b
    for n in sk.names:
        p = sk.parent[n]
        if p:
            eb[n].parent = eb[p]; eb[n].use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    # check frames against ours
    worst = 0.0
    G = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]])        # glTF -> Blender axes
    for n in sk.names:
        Rb = np.array(arm.bones[n].matrix_local)[:3, :3]
        worst = max(worst, np.abs(Rb - G @ sk.R[n]).max())
    for pb in ob.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    log('armature built; worst frame difference vs contract frames %.2e' % worst)
    return ob, worst


def body_mesh_arrays(m):
    """Concatenate the two body primitives (skin, void) for one Blender object."""
    P0 = m.V['pB']; T0 = m.T
    P2 = m.void_V; T2 = m.void_T + len(P0)
    P = np.concatenate([P0, P2]); T = np.concatenate([T0, T2])
    mi = np.concatenate([np.zeros(len(T0), int), np.ones(len(T2), int)])
    uv = np.concatenate([m.V['uv'], np.zeros((len(P2), 2))])
    col = np.concatenate([m.V['col'], np.ones((len(P2), 3))])
    return P, T, mi, uv, col


def make_mesh_object(name, P, T, uv=None, col=None, mat_idx=None, materials=()):
    me = bpy.data.meshes.new(name)
    Pb = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)
    me.vertices.add(len(Pb)); me.vertices.foreach_set('co', Pb.ravel())
    me.loops.add(len(T) * 3); me.loops.foreach_set('vertex_index', T.ravel().astype(np.int32))
    me.polygons.add(len(T))
    me.polygons.foreach_set('loop_start', (np.arange(len(T)) * 3).astype(np.int32))
    me.polygons.foreach_set('loop_total', np.full(len(T), 3, np.int32))
    if mat_idx is not None:
        me.polygons.foreach_set('material_index', mat_idx.astype(np.int32))
    me.update(calc_edges=True)
    if uv is not None:
        lay = me.uv_layers.new(name='UVMap')
        u = np.asarray(uv, float)[T.ravel()]
        lay.data.foreach_set('uv', np.stack([u[:, 0], 1 - u[:, 1]], 1).ravel())
    if col is not None:
        ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        c4 = np.ones((len(P), 4)); c4[:, :3] = col
        ca.data.foreach_set('color', c4.ravel())
    me.polygons.foreach_set('use_smooth', np.ones(len(T), bool))
    for mt in materials:
        me.materials.append(mt)
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def add_skin(ob, arm_ob, sk, J, Wt):
    for n in sk.names:
        ob.vertex_groups.new(name=n)
    groups = {}
    for k in range(4):
        for b in np.unique(J[:, k]):
            sel = np.nonzero((J[:, k] == b) & (Wt[:, k] > 0))[0]
            if len(sel):
                groups.setdefault(int(b), []).append((sel, Wt[sel, k]))
    for b, lst in groups.items():
        vg = ob.vertex_groups[sk.names[b]]
        for sel, w in lst:
            for wv in np.unique(np.round(w, 6)):
                ii = sel[np.round(w, 6) == wv]
                vg.add(ii.tolist(), float(wv), 'REPLACE')
    mod = ob.modifiers.new('Armature', 'ARMATURE'); mod.object = arm_ob
    ob.parent = arm_ob


def add_shape_keys(ob, names, deltas, P):
    ob.shape_key_add(name='Basis', from_mix=False)
    for n in names:
        kb = ob.shape_key_add(name=n, from_mix=False)
        d = deltas[n]
        Q = P + d
        kb.data.foreach_set('co', np.stack([Q[:, 0], -Q[:, 2], Q[:, 1]], 1).ravel())
        kb.value = 0.0


def build_scene(m, glb_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 30
    imgs = load_images(m.src)
    mats = make_materials(imgs)
    arm_ob, worst = build_armature(m.sk)
    # body: weights from the packed arrays (prim1 and the void are 100 % Head)
    P, T, mi, uv, col = body_mesh_arrays(m)
    J, Wt = m.weights
    head = m.sk.index['Head']
    n1 = len(P) - len(J)
    Jall = np.concatenate([J, np.tile([head, 0, 0, 0], (n1, 1))]).astype(int)
    Wall = np.concatenate([Wt, np.tile([1.0, 0, 0, 0], (n1, 1))])
    body = make_mesh_object('T3_Body_Face', P, T, uv, col, mi, [mats['Material_0'], mats['T3_Mouth_Void']])
    add_skin(body, arm_ob, m.sk, Jall, Wall)
    deltas = {}
    for k in BODY_TARGETS:
        deltas[k] = np.concatenate([m.targets[k][0], m.void_targets[k][0]])
    add_shape_keys(body, BODY_TARGETS, deltas, P)
    lids = {}
    for S in 'LR':
        L = m.src.lids[S]
        ob = make_mesh_object('Lid_' + S, L['pos'], L['idx'], None, L['col'], None, [mats['Soft_skin_eyelids']])
        n = len(L['pos'])
        add_skin(ob, arm_ob, m.sk, np.tile([head, 0, 0, 0], (n, 1)), np.tile([1.0, 0, 0, 0], (n, 1)))
        add_shape_keys(ob, L['target_names'], {k: d for k, d in zip(L['target_names'], L['targets'])}, L['pos'])
        lids[S] = ob
    # IdleRest action, stored on the armature (fake user), the armature itself left in BIND
    act = bpy.data.actions.new('IdleRest'); act.use_fake_user = True
    arm_ob.animation_data_create()
    arm_ob.animation_data.action = act
    for n, R in m.idle_local.items():
        basis = m.sk.local[n][:3, :3].T @ R
        q = mat_to_quat(basis)
        pb = arm_ob.pose.bones[n]
        pb.rotation_quaternion = (q[3], q[0], q[1], q[2])
        pb.keyframe_insert('rotation_quaternion', frame=0)
    arm_ob.animation_data.action = None
    for pb in arm_ob.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
    body['t3boii_note'] = ('Bound in the A-pose. Action IdleRest holds his natural arms-down rest; '
                           'set ArmDown_L/R = 1 with it. Correctives are driven by the arm direction (RIG_CONTRACT 5.4).')
    return dict(arm=arm_ob, body=body, lids=lids, mats=mats, imgs=imgs, frame_worst=worst)


def build_src_objects(m, mats):
    """SRC itself, for side-by-side renders (raw positions = what three.js shows)."""
    src = m.src
    P = src.pos; T = np.concatenate([src.idx0, src.idx1])
    mi = np.concatenate([np.zeros(len(src.idx0), int), np.ones(len(src.idx1), int)])
    ob = make_mesh_object('SRC_Body', P, T, src.uv, src.col, mi, [mats['Material_0'], mats['Repaired_back_skin']])
    out = [ob]
    for S in 'LR':
        L = src.lids[S]
        out.append(make_mesh_object('SRC_Lid_' + S, L['pos'], L['idx'], None, L['col'], None, [mats['Soft_skin_eyelids']]))
    return out


# ============================================================ posing
class Poser:
    """Builds full poses in our local-rotation convention, drives the shrug, twist and
    correctives with the RIG_CONTRACT §5 maths, and applies them to Blender and to numpy LBS."""

    def __init__(self, m, scene):
        self.m = m; self.sc = scene; self.sk = m.sk

    def base(self):
        return dict(local=dict(self.m.idle_local), keys={}, lids={})

    def arm(self, pose, S, direction=None, twist=0.0, elbow=0.0, wrist=0.0, pron=0.0, collide=True):
        """The arm toward `direction` (rest-body frame; None keeps IdleRest's), twisted, elbow and
        wrist bent, then the shrug and the self-collision swing (collide.py), as t3boii-rig.js does."""
        from . import collide as CO
        m = self.m; sk = self.sk; s = 1 if S == 'L' else -1
        ua = 'UpperArm_' + S
        L = pose['local']
        L['Forearm_' + S] = sk.local['Forearm_' + S][:3, :3] @ Rx(elbow)
        L['Hand_' + S] = sk.local['Hand_' + S][:3, :3] @ Rx(wrist) @ Ry(-s * pron)
        rest_wq = m.W_I[ua][:3, :3]
        Qt = rest_wq if direction is None else rot_between(rest_wq @ Y, unit(direction)) @ rest_wq
        Qt = Qt @ Ry(-s * twist)
        if collide:
            Qt, sol, info = CO.solve(sk, s, Qt, L, m.body, m.stations[S], solve_arm)
        else:
            sol, info = solve_arm(sk, s, Qt)
            info = dict(info, collision_push_rad=0.0)
        L.update(sol)
        pose.setdefault('shrug', {})[S] = dict(elevate=float(info['elevate']), protract=float(info['protract']))
        pose.setdefault('collision_push_rad', {})[S] = round(float(info['collision_push_rad']), 4)
        return pose

    def hand(self, pose, S, c=0.0, w=0.0, per=None):
        """§5.6 hand curl and spread; per overrides (flex01, flex02, flex03, spread) per digit."""
        s = 1 if S == 'L' else -1
        for F, row in HAND_TABLE.items():
            if per and F in per:
                fl = per[F][:3]; spread = per[F][3]
            else:
                fl, spread = hand_flex(c, w, row)
            for i in range(3):
                n = '%s_0%d_%s' % (F, i + 1, S)
                R = Rx(fl[i])
                if i == 0:
                    R = Rz(s * spread) @ R
                pose['local'][n] = self.m.idle_local.get(n, self.sk.local[n][:3, :3]) @ R
        return pose

    def foot(self, pose, S, ankle=0.0, ball=0.0, tc=0.0, ts=0.0):
        s = 1 if S == 'L' else -1
        L = pose['local']; sk = self.sk
        L['Foot_' + S] = sk.local['Foot_' + S][:3, :3] @ Rx(ankle)
        L['ToeBase_' + S] = sk.local['ToeBase_' + S][:3, :3] @ Rx(ball)
        spread = {1: 0.15, 2: 0.05, 3: 0.0, 4: -0.08, 5: -0.15}
        for i in range(1, 6):
            L['Toe%d_01_%s' % (i, S)] = sk.local['Toe%d_01_%s' % (i, S)][:3, :3] @ Rz(s * spread[i] * ts) @ Rx(0.6 * tc)
            L['Toe%d_02_%s' % (i, S)] = sk.local['Toe%d_02_%s' % (i, S)][:3, :3] @ Rx(0.8 * tc)
        return pose

    def leg(self, pose, S, flex=0.0, knee=0.0, abduct=0.0):
        s = 1 if S == 'L' else -1
        L = pose['local']; sk = self.sk
        L['Thigh_' + S] = sk.local['Thigh_' + S][:3, :3] @ Rz(s * abduct) @ Rx(flex)
        L['Shin_' + S] = sk.local['Shin_' + S][:3, :3] @ Rx(knee)
        return pose

    def finish(self, pose):
        """Twist bones and correctives from the final rotations."""
        m = self.m; sk = self.sk; L = pose['local']
        Wp = sk.pose_world(L)
        for S, s in SIDES:
            ua = 'UpperArm_' + S
            restq = mat_to_quat(m.idle_local[ua])
            q = mat_to_quat(m.idle_local[ua].T @ L.get(ua, m.idle_local[ua]))
            th = twist_angle(q)
            L['UpperArmTwist_' + S] = sk.local['UpperArmTwist_' + S][:3, :3] @ Ry(-0.5 * th)
            hq = mat_to_quat(sk.local['Hand_' + S][:3, :3].T @ L.get('Hand_' + S, sk.local['Hand_' + S][:3, :3]))
            th = twist_angle(hq)
            L['ForearmTwist_' + S] = sk.local['ForearmTwist_' + S][:3, :3] @ Ry(0.5 * th)
            d = Wp[ua][:3, :3] @ Y
            cw = arm_correctives(d, s, m.eA, m.eI[S])
            for name in ARM_KEYS:
                pose['keys'][name + '_' + S] = cw[name]
            from .build import thigh_dirs
            from .rig import leg_correctives
            for k, v in leg_correctives(*thigh_dirs(m, S, L)).items():
                pose['keys'][k + '_' + S] = v
            pose.setdefault('info', {})[S] = dict(cw, dir=d.tolist())
        return pose

    # ---- numpy evaluation of the body primitive 0 (and the void)
    def evaluate(self, pose):
        m = self.m; sk = self.sk
        Wp = sk.pose_world(pose['local'])
        mats = sk.skin_mats(Wp)
        J, Wt = m.weights
        base = m.V['pB'].copy()
        for k, v in pose['keys'].items():
            if v and k in m.targets:
                base += v * m.targets[k][0]
        Pp, M = sk.lbs(base, J.astype(int), Wt, mats)
        vb = m.void_V.copy()
        for k, v in pose['keys'].items():
            if v and k in m.void_targets:
                vb += v * m.void_targets[k][0]
        Mh = mats[sk.index['Head']]
        Vp = vb @ Mh[:3, :3].T + Mh[:3, 3]
        return Pp, M, Vp, Wp

    # ---- Blender
    def apply(self, objs, pose):
        arm = objs['arm']; sk = self.sk
        for pb in arm.pose.bones:
            n = pb.name
            if n in pose['local']:
                basis = sk.local[n][:3, :3].T @ pose['local'][n]
                q = mat_to_quat(basis)
                pb.rotation_quaternion = (q[3], q[0], q[1], q[2])
            else:
                pb.rotation_quaternion = (1, 0, 0, 0)
        kb = objs['body'].data.shape_keys.key_blocks
        for k in BODY_TARGETS:
            kb[k].value = float(pose['keys'].get(k, 0.0))
        for S in 'LR':
            lk = objs['lids'][S].data.shape_keys.key_blocks
            for k in lk[1:]:
                k.value = float(pose['lids'].get(k.name, 0.0))
        bpy.context.view_layer.update()

    def blender_positions(self, ob):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        co = np.zeros(len(me.vertices) * 3); me.vertices.foreach_get('co', co)
        ev.to_mesh_clear()
        co = co.reshape(-1, 3)
        return np.stack([co[:, 0], co[:, 2], -co[:, 1]], 1)


# ============================================================ metrics
def edges_of_T(T):
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.sort(E, 1)
    return np.unique(E, axis=0)


class Metrics:
    def __init__(self, m, poser):
        self.m = m; self.p = poser; sk = m.sk
        V = m.V; self.PB = V['pB']; self.T = m.T
        self.E = edges_of_T(m.T)
        self.face = (self.PB[:, 1] > 0.70) & (self.PB[:, 2] > 0.30) & (V['tag'] != TAG['eye'])
        self.zone = {}
        from .build import arm_zone
        for S, s in SIDES:
            b, a = arm_zone(m, S)
            self.zone['arm' + S] = b | a
            Hj = sk.head['Thigh_' + S]
            d = np.linalg.norm(self.PB - Hj, axis=1)
            self.zone['hip' + S] = ((V['tag'] == TAG['hipcollar']) & (V['side'] == s)) | ((V['tag'] == TAG['ball']) & (d < 0.12)) \
                | ((V['tag'] == TAG['leg']) & (V['side'] == s) & (self.PB[:, 1] > 0.26))
        self.rest_n = self.tri_normals(self.PB)
        self.C = m.shell.C
        # ball radius by direction, from the kept SRC shell (for penetration)
        ball = (V['tag'] == TAG['ball'])
        d = self.PB[ball] - self.C
        self.ball_dir = unit(d); self.ball_r = np.linalg.norm(d, axis=1)
        # each arm vertex's place along the upper arm (u, BIND): the solver's stations cover
        # u >= UA_T0; above that the arm is the shoulder, part of the collar's junction
        from .weights import chain_param
        self.ua_t0 = BAND_SPLIT_U
        self.arm_u = np.full(len(self.PB), np.nan)
        for S, s in SIDES:
            a = (V['tag'] == TAG['arm']) & (V['side'] == s)
            J = sk.head['UpperArm_' + S]; E = sk.head['Forearm_' + S]
            sp, _, _ = chain_param(self.PB[a], [J, E, sk.head['Hand_' + S], sk.tail['Hand_' + S]])
            self.arm_u[a] = sp / np.linalg.norm(E - J)

    def tri_normals(self, P):
        T = self.T
        return np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])

    def collar(self, Pp, M, zone):
        """M2 edge stretch and M3 flips in a zone."""
        E = self.E
        ez = zone[E[:, 0]] & zone[E[:, 1]]
        l0 = np.linalg.norm(self.PB[E[ez, 0]] - self.PB[E[ez, 1]], axis=1)
        l1 = np.linalg.norm(Pp[E[ez, 0]] - Pp[E[ez, 1]], axis=1)
        r = l1 / np.maximum(l0, 1e-9)
        tz = zone[self.T].all(1)
        n1 = self.tri_normals(Pp)[tz]
        Mt = M[self.T[tz]].mean(1)[:, :3, :3]
        n0 = np.einsum('nij,nj->ni', Mt, self.rest_n[tz])
        dots = (unit(n1) * unit(n0)).sum(1)
        from .untangle import folds
        return dict(stretch_min=round(float(r.min()), 3), stretch_max=round(float(r.max()), 3),
                    M2=bool((r >= 0.6).all() and (r <= 1.6).all()), flips=int((dots <= 0).sum()), M3=bool((dots > 0).all()),
                    folds=int(folds(Pp, self.T, tz).sum()))

    def face_frame(self, Pp, Wp):
        Hw = Wp['Head']; Hb = self.m.sk.W['Head']
        loc = (Pp[self.face] - Hw[:3, 3]) @ Hw[:3, :3]
        loc0 = (self.PB[self.face] - Hb[:3, 3]) @ Hb[:3, :3]
        dmax = float(np.linalg.norm(loc - loc0, axis=1).max())
        return dict(face_max_mm=round(dmax * 1000, 4), M4=dmax <= 1e-4)

    def penetration(self, Pp, mask):
        """How far vertices under `mask` sit inside the ball (m), by direction from C."""
        from .geom import KD
        d = Pp[mask] - self.C
        r = np.linalg.norm(d, axis=1); u = d / r[:, None]
        kd = KD(self.ball_dir)
        _, i = kd.query(u, k=6)
        rb = self.ball_r[i].mean(1)
        return float(max(0.0, (rb - r).max()))


def arm_penetration(met, Pp):
    """How deep each arm sits in the ball (mm, measured on the mesh against the ball's own skin):
    the arm from u = BAND_SPLIT_U down (upper arm, forearm, hand, digits), and the shoulder band
    above it (u 0.4 .. BAND_SPLIT_U, from the collar's end ring)."""
    V = met.m.V
    out = {'arm_into_ball_mm': {}, 'shoulder_band_into_ball_mm': {}}
    for S, s in SIDES:
        a = (V['tag'] == TAG['arm']) & (V['side'] == s)
        u = np.nan_to_num(met.arm_u, nan=-1)
        out['arm_into_ball_mm'][S] = round(met.penetration(Pp, a & (u >= met.ua_t0)) * 1000, 2)
        out['shoulder_band_into_ball_mm'][S] = round(met.penetration(Pp, a & (u >= 0.4) & (u < met.ua_t0)) * 1000, 2)
    return out


def socket_hollow(m, Pp, mats, S, kind='arm'):
    """How far the socket's skin sinks below the ball around a limb's root (mm): every collar
    vertex (rim, rings) and the limb's own skin near its root, against the socket's local sphere
    (collar.Socket.Cl/rl, carried by the body bone the rim is skinned to). A fillet never goes below
    it; a moat or crater does. Each point counts below its own BIND depth. `exposed` counts only points whose way out along the sphere's
    normal is not covered by the limb itself within 0.3 m (the crease under a limb lying against
    the body is hidden; a ring of hollow round its root is not)."""
    from .morphs import ray_hit
    V = m.V; sg = 1 if S == 'L' else -1
    so = (m.arm if kind == 'arm' else m.leg)[S]['socket']
    blk = m.blocks[kind + S]
    tag = V['tag']
    ring_ids = np.concatenate(blk['rings'])
    limb_tag = TAG['arm'] if kind == 'arm' else TAG['leg']
    J = m.sk.head[('UpperArm_' if kind == 'arm' else 'Thigh_') + S]
    near_root = (tag == limb_tag) & (V['side'] == sg) & (np.linalg.norm(V['pB'] - J, axis=1) < (0.12 if kind == 'arm' else 0.10))
    ids = np.unique(np.r_[ring_ids, np.nonzero(near_root)[0]])
    # the rim's own skinning carries the local sphere (it is skinned like the ball around it)
    rim = blk['rings'][0]
    Mr = mats[rim].mean(0)
    c = Mr[:3, :3] @ so.Cl + Mr[:3, 3]
    d = Pp[ids] - c; r = np.linalg.norm(d, axis=1)
    # against each point's own depth in BIND, where the collar is the clean loft (the rim itself
    # sits up to a centimetre under the fitted sphere where the ball dips; that is not a hollow)
    depth = so.rl - r - np.maximum(so.rl - np.linalg.norm(V['pB'][ids] - so.Cl, axis=1), 0.0)
    # and no deeper than below the posed ball's own skin round it (BallProbe: its skin by direction
    # from its centre, spanning the socket): where a raised arm dents the ball under it (Stage 4:
    # the collar slides into that dent with the socket), the dent is the ball's, not a moat
    from .collar import BallProbe
    Cb = Mr[:3, :3] @ m.shell.C + Mr[:3, 3]           # carried like the rim, as the sphere is
    C0 = m.shell.C
    ballm = tag == TAG['ball']
    memb = BallProbe(Cb, Pp[ballm], k=10).depth(Pp[ids])[0]
    memb0 = BallProbe(C0, V['pB'][ballm], k=10).depth(V['pB'][ids])[0]
    depth = np.minimum(depth, memb - np.maximum(memb0, 0.0))
    n = d / r[:, None]
    out = dict(raw_mm=round(float(max(0.0, depth.max())) * 1000, 2))
    # exposure: rays along the sphere normal against the limb and its collar's outer half
    Tl = m.T[((tag[m.T] == limb_tag) & (V['side'][m.T] == sg)).all(1)]
    cand = np.nonzero(depth > 0.002)[0]
    worst = 0.0; worst_p = None; n_exposed = 0
    for i in cand[np.argsort(-depth[cand])][:400]:
        o = Pp[ids[i]] + 0.004 * n[i]
        t, _ = ray_hit(Pp, Tl, o, n[i])
        if t is None or t > 0.3:
            n_exposed += 1
            if depth[i] > worst:
                worst = float(depth[i]); worst_p = Pp[ids[i]]
    out['exposed_mm'] = round(worst * 1000, 2)
    out['exposed_points_over_2mm'] = n_exposed
    if worst_p is not None:
        out['worst_at'] = np.round(worst_p, 3).tolist()
    return out


def tri_overlaps(PA, TA, PB=None, TB=None, weld=1e-6):
    """Triangle pairs that intersect (mathutils BVH overlap). Within one mesh, pairs sharing a
    welded vertex are adjacent and dropped. Returns an (n, 2) array of triangle indices."""
    from mathutils.bvhtree import BVHTree
    from .geom import weld_key
    A = BVHTree.FromPolygons([tuple(map(float, p)) for p in PA], [tuple(map(int, t)) for t in TA], epsilon=0.0)
    if PB is None:
        pairs = np.array(A.overlap(A), int).reshape(-1, 2)
        pairs = pairs[pairs[:, 0] < pairs[:, 1]]
        wk = weld_key(PA, weld)
        TW = wk[np.asarray(TA)]
        share = (TW[pairs[:, 0], :, None] == TW[pairs[:, 1], None, :]).any((1, 2))
        return pairs[~share]
    B = BVHTree.FromPolygons([tuple(map(float, p)) for p in PB], [tuple(map(int, t)) for t in TB], epsilon=0.0)
    return np.array(A.overlap(B), int).reshape(-1, 2)


def self_intersections(m, Pp, Tmask=None):
    """Intersecting triangle pairs of the body, counted by (tag, tag) of the two triangles."""
    import collections
    T = m.T
    tag = m.V['tag'][T].max(1)
    pairs = tri_overlaps(Pp, T)
    cnt = collections.Counter()
    for a, b in pairs:
        k = tuple(sorted((int(tag[a]), int(tag[b]))))
        cnt['%d-%d' % k] += 1
    return dict(sorted(cnt.items()))


def seam_split_mm(m, Pp):
    """The widest a weld group (one place in BIND: UV and part seams, the stitch's copies of the
    ball's hole boundary) has come apart at a pose, in mm: a crack in the skin."""
    from .geom import weld_key
    wk = weld_key(m.V['pB'], 1e-7)
    n = wk.max() + 1
    cnt = np.bincount(wk, minlength=n)
    mean = np.stack([np.bincount(wk, Pp[:, c], minlength=n) for c in range(3)], 1) / np.maximum(cnt, 1)[:, None]
    return round(float(np.linalg.norm(Pp - mean[wk], axis=1).max()) * 2000, 3)


ROOT_REACH = {'arm': 0.22, 'hip': 0.20}      # m from the joint in BIND: the limb's root (the elbow is 0.27 m out)


RAY_SLIP_CHECK = 3e-5    # m: visible_tris' second ray, this far beside the first


def visible_tris(Pp, T, ids, bvh=None):
    """Which of the triangles `ids` can be seen from outside: a ray from the centroid along one of
    26 directions (the cube's faces, edges and corners) leaves the posed body without meeting it,
    and so does one beside it (RAY_SLIP_CHECK).
    A fold or overlap tucked in the crease between a limb and the ball is not seen."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    if bvh is None:
        bvh = BVHTree.FromPolygons([tuple(map(float, p)) for p in Pp], [tuple(map(int, t)) for t in T], epsilon=0.0)
    D = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)], float)
    D /= np.linalg.norm(D, axis=1, keepdims=True)
    # Stage 5: a ray that leaves only along an exact line slips between two triangles of the
    # closed skin at their shared edge or corner (the back fill's triangles let a few through);
    # one leaving the body also leaves from a point beside it (RAY_SLIP_CHECK across the ray)
    side = np.cross(D, np.where(np.abs(D[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]]))
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    out = []
    for t in ids:
        c = Pp[T[t]].mean(0)
        for d, e in zip(D, side):
            o = c + 2e-4 * d
            if bvh.ray_cast(Vector(o), Vector(d), 2.0)[0] is None and \
                    bvh.ray_cast(Vector(o + RAY_SLIP_CHECK * e), Vector(d), 2.0)[0] is None:
                out.append(int(t)); break
    return out


def collar_overlaps(m, Pp, kind, pairs_out=None):
    """Intersecting pairs with a collar triangle (arm or hip) and, on the other side, the ball, a
    collar, or the limb's own root (BIND within ROOT_REACH of its joint): the shoulder's or hip's
    skin through itself. A forearm or hand pressed into the shoulder (Q9's elbow bent 2.3 rad) is
    a contact between distant parts, not counted here (self_intersections lists it)."""
    T = m.T; V = m.V; PB = V['pB']
    tg = V['tag'][T].max(1)
    ctag = TAG['collar'] if kind == 'arm' else TAG['hipcollar']
    ltag = TAG['arm'] if kind == 'arm' else TAG['leg']
    bone = 'UpperArm_' if kind == 'arm' else 'Thigh_'
    c = PB[T].mean(1)
    dJ = np.minimum(np.linalg.norm(c - m.sk.head[bone + 'L'], axis=1), np.linalg.norm(c - m.sk.head[bone + 'R'], axis=1))
    near = dJ < 0.35
    sel = np.nonzero(((tg == ctag) | (tg == TAG['ball']) | (tg == ltag)) & near)[0]
    pairs = tri_overlaps(Pp, T[sel])
    if not len(pairs):
        return 0
    a, b = sel[pairs[:, 0]], sel[pairs[:, 1]]
    ok_other = lambda o: (tg[o] == ctag) | (tg[o] == TAG['ball']) | ((tg[o] == ltag) & (dJ[o] < ROOT_REACH[kind]))
    hit = ((tg[a] == ctag) & ok_other(b)) | ((tg[b] == ctag) & ok_other(a))
    if pairs_out is not None:
        pairs_out.extend(np.unique(np.r_[a[hit], b[hit]]).tolist())
    return int(hit.sum())


def open_boundary(m):
    """Every open boundary loop of the body (skin and void, one mesh in three) and of each lid,
    classified. Welds count only where the copies stay together in every pose: the same place,
    the same skin weights and the same delta in every morph (otherwise a morph or a bone pulls
    them apart and the "closed" seam opens). Each loop is one of:
      eye_socket_X   the end of the lining that carries the skin from that eye's opening in
                     toward the eye's centre (build.line_eye_sockets). Proved covered: every end
                     point at least SOCKET_BEHIND_MIN inside the eyeball's innermost point (so
                     however the eye turns, its shell crosses the lining first), and the
                     eyeball's own cap reaching past the opening by more than the eye turns
                     (EYE_TURN, Q15's 0.3 rad) in every direction round its axis
      eyeball_rim_X  the eyeball's open back, deep inside the head (proved: every point at least
                     INSIDE_MIN inside the ball's skin, by its distance from the ball's centre)
      lid_edge       a lid is a sheet: its one rim (morph-aware welds make it manifold)
    Anything else is a hole, and the gate wants none."""
    import collections
    from .geom import weld_key, boundary_loops
    out = {}
    J, Wt = m.weights
    n0 = len(m.V['pB'])
    P = np.concatenate([m.V['pB'], m.void_V])
    T = np.concatenate([m.T, m.void_T + n0])
    head = m.sk.index['Head']
    Jall = np.concatenate([J, np.tile([head, 0, 0, 0], (len(m.void_V), 1))])
    Wall = np.concatenate([Wt, np.tile([1.0, 0, 0, 0], (len(m.void_V), 1))])
    D = np.concatenate([np.concatenate([m.targets[k][0], m.void_targets[k][0]]) for k in BODY_TARGETS], 1)
    tag = np.concatenate([m.V['tag'], np.full(len(m.void_V), -1)])
    side = np.concatenate([m.V['side'], np.zeros(len(m.void_V))])
    # dense weights so two copies compare by bone, not by slot order
    Wd = np.zeros((len(P), len(m.sk.names)))
    np.add.at(Wd, (np.repeat(np.arange(len(P)), 4), Jall.ravel()), Wall.ravel())
    wkp = weld_key(P, 1e-6)
    split = dict(delta_mm=0.0, weight=0.0)
    first = np.full(wkp.max() + 1, -1); first[wkp[::-1]] = np.arange(len(P))[::-1]
    split['delta_mm'] = round(float(np.abs(D - D[first[wkp]]).max()) * 1e3, 6)
    split['weight'] = round(float(np.abs(Wd - Wd[first[wkp]]).max()), 6)
    wk = weld_key(np.concatenate([P, D, Wd], 1), 1e-6)
    rep = np.zeros(wk.max() + 1, int); rep[wk[::-1]] = np.arange(len(wk))[::-1]
    TW = wk[T]
    c = collections.Counter()
    for t in TW:
        for a_, b_ in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            c[(min(a_, b_), max(a_, b_))] += 1
    border = [e for e, k in c.items() if k == 1]
    nonman = [e for e, k in c.items() if k > 2]
    loops = boundary_loops(TW.tolist()) if not nonman else []
    ball_C, ball_r = m.shell.C, m.shell.r
    classified = []
    unintended = 0
    for lp in loops:
        ids = rep[np.array(lp)]; Q = P[ids]
        kind = None; proof = {}
        tg = tag[ids]
        for S, (ec, er) in m.eye_c.items():
            sg = 1 if S == 'L' else -1
            if (tg == TAG['eye']).all() and (side[ids] == sg).all():
                inside = ball_r - np.linalg.norm(Q - ball_C, axis=1)
                kind = 'eyeball_rim_' + S; proof = dict(min_inside_skin_mm=round(float(inside.min()) * 1e3, 1))
                ok = inside.min() > EYE_INSIDE_MIN
            elif (tg == TAG['socket']).all() and (side[ids] == sg).all():
                er_ids = np.nonzero((m.V['tag'] == TAG['eye']) & (m.V['side'] == sg))[0]
                Pe = m.V['pB'][er_ids]
                inner = float((np.linalg.norm(Pe - ec, axis=1)).min())
                behind = inner - np.linalg.norm(Q - ec, axis=1)
                # the cap against the opening, by direction round the eye's axis: the eyeball's
                # open back (its own boundary loop) is further from the axis than the lining's end
                # by more than the eye turns, all round
                ax = unit(Q.mean(0) - ec)
                e1 = unit(np.cross(ax, [0.0, 1.0, 0.0])); e2 = np.cross(ax, e1)
                def polar(X):
                    d = unit(X - ec)
                    return np.arccos(np.clip(d @ ax, -1, 1)), np.arctan2(d @ e2, d @ e1)
                back = [P[rep[np.array(l)]] for l in loops if (tag[rep[np.array(l)]] == TAG['eye']).all()
                        and (side[rep[np.array(l)]] == sg).all()][0]
                thb, azb = polar(back); o = np.argsort(azb)
                tho, azo = polar(Q)
                margin = np.interp(azo, azb[o], thb[o], period=2 * np.pi) - tho - EYE_TURN
                kind = 'eye_socket_' + S
                proof = dict(behind_eyeball_mm=round(float(behind.min()) * 1e3, 2),
                             opening_half_angle_deg=round(float(np.degrees(tho.max())), 1),
                             turn_margin_deg=round(float(np.degrees(margin.min())), 1))
                ok = behind.min() >= SOCKET_BEHIND_MIN and margin.min() > 0
            else:
                continue
            break
        if kind is None:
            kind = 'hole'; ok = False
        if not ok:
            unintended += len(lp)
        classified.append(dict(kind=kind, ok=bool(ok), edges=len(lp), centre=np.round(Q.mean(0), 3).tolist(), **proof))
    out['body'] = dict(open_edges=len(border), non_manifold_edges=len(nonman), unintended_open_edges=int(unintended if loops else len(border)),
                       weld_split=split, loops=classified,
                       note='skin + void welded where position, skin weights and every morph delta agree; '
                            'the mouth seam (skin rim to void rim) is closed that way at every pose')
    for S in 'LR':
        L = m.src.lids[S]
        X = np.concatenate([L['pos']] + [L['pos'] + d for d in L['targets']], 1)
        wl = weld_key(X, 1e-6); TL = wl[L['idx']]
        deg = np.array([len(set(t)) < 3 for t in TL])
        cl = collections.Counter()
        for t in TL[~deg]:
            for a_, b_ in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                cl[(min(a_, b_), max(a_, b_))] += 1
        bl = [e for e, k in cl.items() if k == 1]; nm = [e for e, k in cl.items() if k > 2]
        lps = boundary_loops(TL[~deg].tolist()) if not nm else []
        out['Lid_' + S] = dict(open_edges=len(bl), non_manifold_edges=len(nm), degenerate_tris=int(deg.sum()),
                               loops=[dict(kind='lid_edge', edges=len(lp)) for lp in lps],
                               unintended_open_edges=int(sum(len(lp) for lp in lps[1:]) if lps else len(bl)),
                               note='welded where position and every blink delta agree: SRC pinches each '
                                    'corner of the lid to one point at rest and opens it in a blink')
    return out


SOCKET_BEHIND_MIN = 0.002     # the socket lining's end at least this far inside the eyeball's innermost point (m)
EYE_TURN = 0.30               # how far an eye turns (Q15, rad): the eyeball's cap reaches past the opening by more
EYE_INSIDE_MIN = 0.05         # the eyeball's open back at least this far inside the ball's skin (m)


def cross_section_area(P, centre, axis, idx):
    """Area of the polygon formed by vertices idx near a plane, projected on it."""
    a = unit(axis)
    Q = P[idx] - centre
    u = unit(np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0])); v = np.cross(a, u)
    x = Q @ u; y = Q @ v
    pts = sorted(set(zip(np.round(x, 7), np.round(y, 7))))
    if len(pts) < 3:
        return float('nan')
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo = []; hi = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    h = np.array(lo[:-1] + hi[:-1])
    return 0.5 * abs(np.dot(h[:, 0], np.roll(h[:, 1], -1)) - np.dot(h[:, 1], np.roll(h[:, 0], -1)))


def eye_report(m):
    """Per eye: the true eyeball (sphere fitted to SRC's eyeball, which Eye_X sits at) and the
    visible opening, the skin's own boundary loop around it, as an ellipse fitted in its plane
    (short semi-axis about vertical) and as the cap it bounds on the eyeball."""
    from .geom import boundary_loops, weld_key
    P = m.V['pB']; wk = weld_key(P, 1e-6)
    rep = np.zeros(wk.max() + 1, int); rep[wk[::-1]] = np.arange(len(wk))[::-1]
    skin = m.T[(m.V['tag'][m.T] != TAG['eye']).all(1)]
    loops = [rep[np.array(lp)] for lp in boundary_loops(wk[skin].tolist())]
    out = {}
    for S, (c, r) in m.eye_c.items():
        best = min(loops, key=lambda lp: np.linalg.norm(P[lp].mean(0) - c))
        Q = P[best]; q0 = Q.mean(0)
        _, _, vt = np.linalg.svd(Q - q0); n = vt[2]
        u, v = vt[0], vt[1]
        x = (Q - q0) @ u; y = (Q - q0) @ v
        # the opening is an ellipse in its plane: a x^2 + b xy + c y^2 + d x + e y = 1
        co = np.linalg.lstsq(np.c_[x * x, x * y, y * y, x, y], np.ones(len(x)), rcond=None)[0]
        Mq = np.array([[co[0], co[1] / 2], [co[1] / 2, co[2]]])
        x0 = np.linalg.solve(2 * Mq, -co[3:5])
        k = 1 + x0 @ Mq @ x0
        ev, evec = np.linalg.eigh(Mq)
        semi = np.sqrt(k / ev)                                   # semi-axes along evec columns
        dirs = [evec[0, j] * u + evec[1, j] * v for j in range(2)]
        ctr = q0 + x0[0] * u + x0[1] * v
        # the same rim seen on the eyeball: each loop point's angle off the opening's axis
        ax = unit(ctr - c); th = np.arccos(np.clip(((Q - c) / np.linalg.norm(Q - c, axis=1)[:, None]) @ ax, -1, 1))
        order = np.argsort(semi)
        out[S] = dict(eyeball_centre=np.round(c, 5).tolist(), eyeball_radius_m=round(float(r), 5),
                      opening_centre=np.round(ctr, 5).tolist(), opening_normal=np.round(ax, 4).tolist(),
                      opening_semi_axes_m=[round(float(semi[j]), 5) for j in order],
                      opening_semi_axis_dirs=[np.round(dirs[j], 4).tolist() for j in order],
                      opening_equal_area_radius_m=round(float(np.sqrt(semi[0] * semi[1])), 5),
                      opening_on_eyeball_cap_radius_m=dict(min=round(float(r * np.sin(th).min()), 5),
                                                           mean=round(float(r * np.sin(th).mean()), 5),
                                                           max=round(float(r * np.sin(th).max()), 5)),
                      opening_points=int(len(best)),
                      note='the eyeball is a full sphere of this radius; only the cap inside the opening shows')
    return out


def run(m, glb_path, blend_path, qa_dir, qa=True, renders=True, only=()):
    os.makedirs(qa_dir, exist_ok=True)
    objs = build_scene(m, glb_path)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True)
    log('saved', blend_path)
    if not qa:
        return
    poser = Poser(m, bpy.context.scene)
    R = {}
    R['frames_vs_contract_max'] = objs['frame_worst']
    R.update(static_checks(m, glb_path))
    R.update(pose_checks(m, poser, objs))
    from . import collide as CO
    R['self_collision'] = CO.report(m)
    R['eyes'] = eye_report(m)
    with open(os.path.join(qa_dir, 'qa.json'), 'w') as f:
        json.dump(R, f, indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))
    log('qa.json written')
    failed = R.get('gates_2d_failed', [])
    for k in failed:
        log('GATE FAILED', k, R['gates_2d'][k])
    if renders:
        from .sheets import render_sheets
        objs['src'] = build_src_objects(m, objs['mats'])
        for o in objs['src']:
            o.hide_render = True
        render_sheets(m, poser, objs, qa_dir, only)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if failed:
        raise SystemExit('QA gates failed: ' + ', '.join(failed))


def static_checks(m, glb_path):
    """Checks on the written GLB itself (contract §4, §6.2) and the BIND weights (Q2)."""
    import hashlib
    g = GLB(glb_path)
    j = g.json
    R = {}
    names = [n['name'] for n in j['nodes']]
    joints = [j['nodes'][i]['name'] for i in j['skins'][0]['joints']]
    R['joint_count'] = len(joints)
    R['joint_names_ok'] = joints == m.sk.names
    import re
    R['joint_regex_ok'] = all(re.match(r'^[A-Z][A-Za-z0-9]*(_0[1-3])?(_[LR])?$', n) for n in joints)
    R['images_sha256_equal_src'] = {im['name']: hashlib.sha256(g.view_bytes(im['bufferView'])).hexdigest() ==
                                    next(s['sha256'] for s in m.src.images if s['name'] == im['name']) for im in j['images']}
    R['extensionsUsed'] = j.get('extensionsUsed', [])
    raw = json.dumps(j)
    R['json_has_users_path'] = '/Users/' in raw
    R['materials'] = [mt['name'] for mt in j['materials']]
    body = j['meshes'][0]
    R['body_prim_materials'] = [j['materials'][p['material']]['name'] for p in body['primitives']]
    R['body_targetNames'] = body['extras']['targetNames']
    R['animations'] = [(a['name'], len(a['channels'])) for a in j['animations']]
    R['glb_bytes'] = os.path.getsize(glb_path)
    # world . IBM = I
    from .gltf_io import node_local
    parent = {}
    for i, n in enumerate(j['nodes']):
        for c in n.get('children', []):
            parent[c] = i
    ibm = g.accessor(j['skins'][0]['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
    worst = 0
    scale_dev = 0
    for k, ji in enumerate(j['skins'][0]['joints']):
        M = node_local(j['nodes'][ji]); i = ji
        while i in parent:
            i = parent[i]; M = node_local(j['nodes'][i]) @ M
        worst = max(worst, np.abs(M @ ibm[k] - np.eye(4)).max())
        scale_dev = max(scale_dev, np.abs(np.linalg.norm(M[:3, :3], axis=0) - 1).max())
    R['world_ibm_identity_max_dev'] = float(worst)
    R['bone_scale_max_dev'] = float(scale_dev)
    # weights
    J, Wt = m.weights
    sk = m.sk
    R['weights_max_influences'] = int((Wt > 0).sum(1).max())
    R['weights_sum_dev'] = float(np.abs(Wt.sum(1) - 1).max())
    R['weights_min_nonzero'] = float(Wt[Wt > 0].min())
    face = (m.V['pB'][:, 1] > 0.70) & (m.V['pB'][:, 2] > 0.30) & (m.V['tag'] != TAG['eye'])
    head = sk.index['Head']
    R['Q2_face_zone_verts'] = int(face.sum())
    R['Q2_face_zone_all_head'] = bool(((J[face, 0] == head) & (Wt[face, 0] > 0.9999)).all())
    for S in 'LR':
        e = (m.V['tag'] == TAG['eye']) & (m.V['side'] == (1 if S == 'L' else -1))
        R['eyeball_%s_all_eye_bone' % S] = bool(((J[e, 0] == sk.index['Eye_' + S]) & (Wt[e, 0] > 0.9999)).all())
        cl = sk.index['Clavicle_' + S]
        has = (J == cl) & (Wt > 0)
        d = np.linalg.norm(m.V['pB'] - sk.head['UpperArm_' + S], axis=1)
        R['clavicle_%s_max_weight' % S] = float(Wt[has].max()) if has.any() else 0.0
        R['clavicle_%s_beyond_RC' % S] = int((has.any(1) & (d > 0.16)).sum())
    nz = [n for n in sk.no_deform if ((J == sk.index[n]) & (Wt > 0)).any()]
    R['no_deform_bones_with_weight'] = nz
    # bone axes (contract 6.2 #2)
    ax = {}
    for S, s in SIDES:
        Zh = sk.R['Hand_' + S][:, 2]
        worst_f = min(float(sk.R['%s_0%d_%s' % (F, i, S)][:, 2] @ Zh) for F in ('Index', 'Middle', 'Ring', 'Pinky') for i in (1, 2, 3))
        ax['finger_Z_dot_hand_Z_min_' + S] = round(worst_f, 4)
        ax['arm_Z_dot_fwd_min_' + S] = round(min(float(sk.R[n + S][:, 2] @ Zv) for n in ('UpperArm_', 'UpperArmTwist_', 'Forearm_', 'ForearmTwist_')), 4)
        ax['thigh_Z_fwd_' + S] = round(float(sk.R['Thigh_' + S][:, 2] @ Zv), 4)
        ax['shin_Z_back_' + S] = round(float(sk.R['Shin_' + S][:, 2] @ -Zv), 4)
        ax['eye_head_to_sphere_mm_' + S] = round(float(np.linalg.norm(sk.head['Eye_' + S] - m.eye_c[S][0])) * 1000, 3)
        d = sk.W['UpperArm_' + S][:3, :3] @ Y
        ax['bind_upperarm_elevation_deg_' + S] = round(float(np.degrees(np.arccos(-d[1]))), 3)
        ax['bind_upperarm_dir_z_' + S] = round(float(d[2]), 5)
    R['axes'] = ax
    R['e_A_deg'] = float(np.degrees(m.eA)); R['e_I_deg'] = {k: float(np.degrees(v)) for k, v in m.eI.items()}
    R['corner_hole_uv_spread'] = m.corner_uv_spread
    return R


def sphere_fit(P):
    A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    s = np.linalg.lstsq(A, b, rcond=None)[0]; c = s[:3]
    return c, float(np.sqrt(s[3] + c @ c))


def arm_dir(S, e=None, f=None, vec=None):
    s = 1 if S == 'L' else -1
    if vec is not None:
        return unit(np.array(vec, float))
    if f is not None:
        return np.array([0, -np.cos(f), np.sin(f)])
    return np.array([s * np.sin(e), -np.cos(e), 0.0])


# The named arm poses of QA and the sheets (left arm; the right mirrors x). OVERHEAD asks for
# 165 deg, ArmRaise's own key; the collision solver stops each arm where it lies on the ball (the
# body is not symmetric: the left reaches 165, the right about 160) and the checks read the
# elevation he really reaches. HUG replaces a crossed-arms pose: his 0.6 m arms cannot cross the
# front of a 1.3 m ball (the hands reach about 45 deg from the front mid-line), so the arms hang
# 30 deg forward and in, the elbows bent and the wrists flexed, hands on the belly's front-sides
_H = np.radians(30); _A = np.radians(105)
QA_ARM_POSES = {
    'OVERHEAD': dict(e=np.radians(165)),
    'UP': dict(e=np.radians(143)),
    'TPOSE': dict(e=np.radians(90)),
    'FORWARD': dict(vec=(0.0, 0.0, 1.0)),
    'HUG': dict(vec=(np.sin(_H) * np.cos(_A), -np.cos(_H), np.sin(_H) * np.sin(_A)), twist=-0.6, elbow=1.2, wrist=0.8),
}
FOREHEAD_LOGO_Y = 1.355       # the T3 logo's middle: the "head line" a raised hand must clear
# 2D gates: limits that fail the build (blend_qa.run raises after writing qa.json and the sheets)
GATES = dict(overhead_min_elev_deg=160.0, overhead_fingertip_min_y=FOREHEAD_LOGO_Y, socket_exposed_max_mm=10.0,
             forward_min_dir_z=0.85, forward_max_splay_deg=25.0, forward_max_forearm_angle_deg=15.0,
             hug_hand_min_z=0.30, hug_tip_to_ball_max_mm=40.0, hug_max_into_ball_mm=3.0,
             hip_exposed_max_mm=10.0, corner_back_px_max=0, corner_band_ratio_max=1.3,
             thumb_tip_to_fingers_max_mm=4.0, thumb_pen_max_mm=1.0,
             # Stage 4 (mouth_qa): per 70 mm window of 300 px, pixels paler than SRC at rest (Stage 3
             # had 2 000-5 000, the roll's pale flaps; what is left are sub-millimetre slivers of the
             # smoothed lip line), and the lip roll's brightest albedo under any face shape (jelly
             # paints from 0.02)
             mouth_pale_px_max=20, mouth_roll_lum_max=0.02,
             # Stage 4 (untangle.folds, tri_overlaps, seam_split_mm): at every arm and hip pose QA
             # makes. Stage 3 had 186 collar/collar and 76 collar/arm pairs overhead, 199 at the hip
             shoulder_folds_max=0, shoulder_collar_overlaps_max=0, hip_folds_max=0, hip_collar_overlaps_max=0,
             seam_split_max_mm=0.01,
             # the arm swept forward (asked 30-90 deg) and back (0.1-1.1 rad) through every forward
             # and back key and between them: no collar triangle through another and nothing
             # folded that can be seen (a 3-triangle fold tucked in the crease 0.1-0.2 rad back is
             # not seen)
             shoulder_sagittal_visible_max=0, shoulder_sagittal_overlaps_max=0,
             # Ratchets, not targets (RIG_CONTRACT §6.1): what is left where no key reaches. The
             # stress poses' shoulder directions are clean untwisted (Q6b reaches the direction
             # of the 75 deg forward sweep, Q9p that of the 0.3 rad back one); their 29-48 deg
             # of upper-arm twist is not keyed. The app's own arm offsets (app_reach_grid, world
             # Euler on IdleRest as bodies/t3boii.js aims an arm) fold where the arm is raised past
             # 100 deg and tilted 20-60 deg forward or back, which no key covers (the raise keys
             # are baked in the frontal plane, the forward ones fade out above 95 deg)
             shoulder_stress_visible_max=31, app_reach_visible_sum_max=609,
             # Stage 5 (see_through): back-facing pixels of skin or void, whole body from twelve
             # sides and close up where SRC had its hole and pleats. SRC itself shows 12-19 from
             # behind (its back patch) and 740 close up
             see_through_back_px_max=0,
             # Stage 5 (foot_checks): the foot's top, instep and ankle on SRC's skin at rest, its
             # instep no deeper below its own hull than SRC's, and posed no dip and no waist
             foot_src_dist_max_mm=1.5, foot_dip_excess_max_mm=0.5, foot_posed_dip_max_mm=2.0,
             foot_ankle_area_min_ratio=0.93,
             # and up the shin where that conform fades out, no band (shin_fade_bend)
             shin_fade_bend_max_mm=0.5)


def qa_arm_kw(name, S):
    kw = dict(QA_ARM_POSES[name])
    if 'vec' in kw:
        v = kw['vec']; kw['vec'] = (v[0] * (1 if S == 'L' else -1), v[1], v[2])
    return kw


def fingertip(m, Wp, S, F='Middle'):
    n = '%s_03_%s' % (F, S)
    return (Wp[n] @ np.array([0, m.sk.length(n), 0, 1]))[:3]


def arm_intent(m, Wp, S):
    """Where an arm really points: upper arm and forearm directions, real elevation (deg from
    straight down), splay (deg off straight forward in the horizontal plane), hand and fingertip."""
    J = Wp['UpperArm_' + S][:3, 3]; E = Wp['Forearm_' + S][:3, 3]; H = Wp['Hand_' + S][:3, 3]
    dua = unit(E - J); dfa = unit(H - E)
    tip = fingertip(m, Wp, S)
    return dict(ua_dir=np.round(dua, 3).tolist(), fa_dir=np.round(dfa, 3).tolist(),
                elev_deg=round(float(np.degrees(np.arccos(np.clip(-dua[1], -1, 1)))), 2),
                splay_deg=round(float(np.degrees(np.arctan2(abs(dfa[0]), dfa[2]))), 2),
                hand=np.round(H, 3).tolist(), fingertip=np.round(tip, 3).tolist())


def corner_raster(X, T, part, c, view, half=0.03, N=300):
    """Orthographic z-buffer of the triangles around c seen along -view: (part id per pixel,
    back-facing mask). The body is wound counter-clockwise seen from outside."""
    f = unit(np.asarray(view, float)); r = unit(np.cross((0, 1, 0), f)); u = np.cross(f, r)
    Y = X - c
    sx = (Y @ r / half * 0.5 + 0.5) * N; sy = (0.5 - Y @ u / half * 0.5) * N; dz = Y @ f
    sel = (np.abs(Y[T] @ r) < half * 1.2).any(1) & (np.abs(Y[T] @ u) < half * 1.2).any(1) & (np.abs(dz[T]) < 0.15).all(1)
    zb = np.full((N, N), -np.inf); pid = -np.ones((N, N), int); back = np.zeros((N, N), bool)
    for (a, b, cc), pt in zip(T[sel], part[sel]):
        xa, xb, xc = sx[[a, b, cc]]; ya, yb, yc = sy[[a, b, cc]]
        x0, x1 = int(max(min(xa, xb, xc), 0)), int(min(max(xa, xb, xc) + 1, N))
        y0, y1 = int(max(min(ya, yb, yc), 0)), int(min(max(ya, yb, yc) + 1, N))
        den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if x1 <= x0 or y1 <= y0 or abs(den) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        l1 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / den
        l2 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / den
        l3 = 1 - l1 - l2
        z = l1 * dz[a] + l2 * dz[b] + l3 * dz[cc]
        sub = zb[y0:y1, x0:x1]
        w = (l1 >= 0) & (l2 >= 0) & (l3 >= 0) & (z > sub)
        sub[w] = z[w]
        pid[y0:y1, x0:x1][w] = pt
        back[y0:y1, x0:x1][w] = float(np.cross(X[b] - X[a], X[cc] - X[a]) @ f) < 0
    return pid, back


def body_raster(X, T, view, centre, half, N):
    """Orthographic z-buffer of the whole mesh seen along -view over a square window: (hit mask,
    back-facing mask, triangle id). Vectorised over triangles by their pixel footprint size."""
    f = unit(np.asarray(view, float)); up = (0, 1, 0) if abs(f[1]) < 0.95 else (0, 0, 1)
    r = unit(np.cross(up, f)); u = np.cross(f, r)
    Y = X - centre
    sx = (Y @ r / half * 0.5 + 0.5) * N; sy = (0.5 - Y @ u / half * 0.5) * N; dz = Y @ f
    zb = np.full(N * N, -np.inf); tid = -np.ones(N * N, int)
    xa, xb, xc = sx[T[:, 0]], sx[T[:, 1]], sx[T[:, 2]]
    ya, yb, yc = sy[T[:, 0]], sy[T[:, 1]], sy[T[:, 2]]
    x0 = np.floor(np.minimum(np.minimum(xa, xb), xc)).astype(int); x1 = np.ceil(np.maximum(np.maximum(xa, xb), xc)).astype(int)
    y0 = np.floor(np.minimum(np.minimum(ya, yb), yc)).astype(int); y1 = np.ceil(np.maximum(np.maximum(ya, yb), yc)).astype(int)
    den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
    keep = (x1 > 0) & (y1 > 0) & (x0 < N) & (y0 < N) & (np.abs(den) > 1e-12)
    span = np.maximum(x1 - x0, y1 - y0)
    for size in np.unique(span[keep]):
        ids = np.nonzero(keep & (span == size))[0]
        g = np.arange(size + 1)
        gx = x0[ids, None, None] + g[None, None, :] + 0.5
        gy = y0[ids, None, None] + g[None, :, None] + 0.5
        d = den[ids, None, None]
        l1 = ((yb[ids, None, None] - yc[ids, None, None]) * (gx - xc[ids, None, None]) + (xc[ids, None, None] - xb[ids, None, None]) * (gy - yc[ids, None, None])) / d
        l2 = ((yc[ids, None, None] - ya[ids, None, None]) * (gx - xc[ids, None, None]) + (xa[ids, None, None] - xc[ids, None, None]) * (gy - yc[ids, None, None])) / d
        l3 = 1 - l1 - l2
        z = l1 * dz[T[ids, 0], None, None] + l2 * dz[T[ids, 1], None, None] + l3 * dz[T[ids, 2], None, None]
        ix = (gx - 0.5).astype(int); iy = (gy - 0.5).astype(int)
        ok = (l1 >= 0) & (l2 >= 0) & (l3 >= 0) & (ix >= 0) & (ix < N) & (iy >= 0) & (iy < N)
        tt = np.broadcast_to(ids[:, None, None], ok.shape)[ok]
        pix = (iy * N + ix)[ok]; zz = z[ok]
        if not len(pix):
            continue
        o = np.lexsort((-zz, pix))                 # nearest (largest dz toward the eye) first per pixel
        pix, zz, tt = pix[o], zz[o], tt[o]
        firsts = np.r_[True, pix[1:] != pix[:-1]]
        pix, zz, tt = pix[firsts], zz[firsts], tt[firsts]
        better = zz > zb[pix]
        zb[pix[better]] = zz[better]; tid[pix[better]] = tt[better]
    fn = unit(np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]))
    hit = tid >= 0
    back = np.zeros(N * N, bool)
    back[hit] = (fn[tid[hit]] @ f) < -BACK_COS      # turned away, not grazing the silhouette
    return hit.reshape(N, N), back.reshape(N, N), tid.reshape(N, N)


BACK_COS = 0.15     # a pixel counts as a back face when its triangle turns away by more than this cosine


SEE_VIEWS = {'back': (0, 0, -1), 'back_L': (0.7, 0, -0.7), 'back_R': (-0.7, 0, -0.7), 'back_high': (0, 0.6, -0.8),
             'back_low': (0, -0.5, -0.87), 'side_L': (1, 0, 0), 'side_R': (-1, 0, 0), 'front': (0, 0, 1),
             'front_L': (0.7, 0, 0.7), 'front_R': (-0.7, 0, 0.7), 'top': (0, 1, 0.001), 'under': (0, -1, 0.001)}


def see_through(X, T, close=(), skin=None):
    """Holes and dark gaps from every side: pixels whose nearest surface turns away from the eye.
    The body is closed (open_boundary), so a hole shows the inside of its far wall, and a pleat
    or a turned-over triangle shows its back. Whole body at about 3.4 mm a pixel from SEE_VIEWS,
    then each `close` window (centre, view, half) at 0.5 mm a pixel. `skin` (len(T) bool): the
    triangles counted (others, the lids, only hide what is behind them)."""
    out = {}
    c = 0.5 * (X.min(0) + X.max(0)); half = 0.5 * float(np.ptp(X, 0).max()) * 1.05
    shots = [(k, v, c, half, 640) for k, v in SEE_VIEWS.items()]
    shots += [('close_%d' % i, v, np.asarray(cc, float), hh, int(2 * hh / 0.0005)) for i, (cc, v, hh) in enumerate(close)]
    for name, v, cc, hh, N in shots:
        hit, back, tid = body_raster(X, T, v, cc, hh, N)
        if skin is not None:
            back &= skin[np.maximum(tid, 0)]
        out[name] = int(back.sum())
    return out


# where SRC had a hole (its back) or pleats (the side of his head, beside his right eye): close up
SEE_CLOSE = (((0.347, 1.026, -0.528), (0.5, 0.0, -0.87), 0.08), ((0.347, 1.026, -0.528), (0.0, 0.0, -1.0), 0.08),
             ((-0.62, 1.12, -0.14), (-0.9, 0.1, -0.3), 0.06), ((-0.143, 1.012, 0.562), (-0.71, 0.0, 0.71), 0.04),
             ((-0.143, 1.012, 0.562), (-0.58, 0.3, 0.76), 0.04), ((0.143, 1.012, 0.562), (0.71, 0.0, 0.71), 0.04))


def posed_surface(m, poser, pose):
    """Skin, void and lids posed (the lids are 100 % Head), and which triangles are skin or void."""
    Pp, M, Vp, Wp = poser.evaluate(pose)
    Mh = m.sk.skin_mats(Wp)[m.sk.index['Head']]
    X = [Pp, Vp]; T = [m.T, m.void_T + len(Pp)]; o = len(Pp) + len(Vp)
    for S in 'LR':
        L = m.src.lids[S]
        X.append(L['pos'] @ Mh[:3, :3].T + Mh[:3, 3]); T.append(L['idx'] + o); o += len(L['pos'])
    T = np.concatenate(T)
    skin = np.zeros(len(T), bool); skin[:len(m.T) + len(m.void_T)] = True
    return np.concatenate(X), T, skin


def see_through_poses(m, poser, named):
    out = {}
    poses = {'IdleRest': poser.finish(poser.base()), 'OVERHEAD': named('OVERHEAD'), 'HUG': named('HUG'),
             'FORWARD': named('FORWARD')}
    p = poser.base()
    for S in 'LR':
        poser.leg(p, S, flex=1.2, knee=1.6); poser.foot(p, S, ankle=0.25, ball=-0.6, tc=-0.5)
    poses['hip_flex_tiptoe'] = poser.finish(p)
    for name, pose in poses.items():
        X, T, skin = posed_surface(m, poser, pose)
        out[name] = see_through(X, T, SEE_CLOSE if name == 'IdleRest' else (), skin)
    return out


def slice_points(X, T, o, n):
    """Points where the mesh's edges cross the plane through o with normal n."""
    d = (X - o) @ n
    D = d[T]
    pts = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        da, db = D[:, a], D[:, b]
        cut = (da * db) < 0
        t = da[cut] / (da[cut] - db[cut])
        pa, pb = X[T[cut, a]], X[T[cut, b]]
        pts.append(pa + t[:, None] * (pb - pa))
    return np.concatenate(pts) if pts else np.zeros((0, 3))


FOOT_PX = 0.00025       # the foot's silhouettes: a quarter millimetre a pixel
FOOT_GATE_Y0 = 0.045    # the foot gate's window starts this high (m): the sole and the heel's round below it


def leg_silhouette(X, T, S, view, A):
    """Side or front silhouette of one lower leg (triangles T of mesh X, nothing else drawn), a
    0.3 m window round the ankle A: the hit mask, and the window's (x0, y0) corner in its axes."""
    half = 0.15
    c = np.array([A[0], A[1] + 0.074, A[2] + 0.05]) if view != 'front' else np.array([A[0], A[1] + 0.074, A[2]])
    v = (1.0, 0, 0) if view == 'side' else (0, 0, 1.0)      # only this leg is drawn: one side serves both
    N = int(2 * half / FOOT_PX)
    hit, _, _ = body_raster(X, T, v, c, half, N)
    return hit, c, half, N


SHIN_FADE_H = 0.01      # shin_fade_bend's step (m)


def shin_fade_bend(Pn, Tn, refs, A, y0, y1):
    """Where the foot's conform fades out up the shin (y0..y1, m), how much more the new leg's
    outline bends than either shape it fades between (refs: [(X, T)], SRC's leg and the modelled
    one before the conform): from the side and from the front, each edge (smoothed over 5 mm), its
    second difference over SHIN_FADE_H (mm), less the larger of the refs' at that height. A fade
    that steps from one shin to the other shows as a band; a smooth one bends no more than they
    do. Returns {view: mm}."""
    half = 0.15
    N = int(2 * half / FOOT_PX)
    c = np.array([A[0], 0.5 * (y0 + y1), A[2]])
    row = lambda y: int((0.5 - (y - c[1]) / half * 0.5) * N)
    r0, r1 = row(y1 + 2 * SHIN_FADE_H), row(y0 - 2 * SHIN_FADE_H)
    h = int(round(SHIN_FADE_H / FOOT_PX)); k = int(round(0.005 / FOOT_PX))
    ker = np.ones(k) / k
    out = {}
    for view, v in (('side', (1.0, 0, 0)), ('front', (0, 0, 1.0))):
        bends = []
        for X, T in [(Pn, Tn)] + list(refs):
            hit = body_raster(X, T, v, c, half, N)[0][r0:r1]
            cols = np.arange(N)
            lo = np.where(hit.any(1), np.where(hit, cols, N).min(1), np.nan)
            hi = np.where(hit.any(1), np.where(hit, cols, -1).max(1), np.nan)
            e = np.stack([lo, hi], 1) * FOOT_PX * 1e3
            e = np.stack([np.convolve(e[:, j], ker, 'same') for j in range(2)], 1)[k:-k]
            bends.append(np.abs(e[2 * h:] - 2 * e[h:-h] + e[:-2 * h]))
        excess = bends[0] - np.maximum.reduce(bends[1:])
        out[view] = round(float(max(np.nanmax(excess), 0.0)), 2)
    return out


def polar_outline(hit, cpx, th0, th1, n=240):
    """The silhouette's edge round a centre inside it (pixel (col, row)): along each ray from
    angle th0 to th1 (0 straight up, positive toward screen right), the distance (pixels) to the
    first empty pixel. Returns (angles, radii); a ray that leaves the window gives nan."""
    th = np.linspace(th0, th1, n)
    R = np.full(n, np.nan)
    H, W = hit.shape
    for i, t in enumerate(th):
        d = np.array([np.sin(t), -np.cos(t)])
        for k in range(1, 4 * max(H, W)):
            x, y = cpx + k * 0.5 * d
            xi, yi = int(x), int(y)
            if not (0 <= xi < W and 0 <= yi < H):
                break
            if not hit[yi, xi]:
                R[i] = k * 0.5
                break
    return th, R


def band_depth(extra):
    """The thickest part of a band of pixels (a mask): each pixel's shorter run across it,
    horizontally or vertically, the largest of those (pixels)."""
    def runs(a):
        out = np.zeros(a.shape, int)
        for i, row in enumerate(a):
            k = np.nonzero(np.diff(np.r_[0, row.astype(int), 0]))[0]
            for s0, s1 in zip(k[::2], k[1::2]):
                out[i, s0:s1] = s1 - s0
        return out
    if not extra.any():
        return 0
    return int(np.minimum(runs(extra), runs(extra.T).T)[extra].max())


def outline_points(th, R):
    return np.stack([R * np.sin(th), R * np.cos(th)], 1)


def outline_dip(th, R, half_px):
    """How far each point of a polar outline sits inside a quadratic fitted to the outline
    within half_px (arc length) either side of it: the deepest local dent (pixels)."""
    ok = np.isfinite(R)
    P = outline_points(th[ok], R[ok])
    if len(P) < 5:
        return 0.0
    sl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    dip = 0.0
    for i in range(len(P)):
        k = np.abs(sl - sl[i]) <= half_px
        if sl[i] < half_px or sl[i] > sl[-1] - half_px or k.sum() < 6:
            continue
        Q = P[k]; t = unit(Q[-1] - Q[0]); nrm = np.array([-t[1], t[0]])
        if P[i] @ nrm < 0:
            nrm = -nrm                                  # outward, away from the centre
        x = (Q - P[i]) @ t; y = (Q - P[i]) @ nrm
        dip = max(dip, float(np.polyval(np.polyfit(x, y, 2), 0.0)))
    return dip


FOOT_POSES = {'tiptoe': dict(foot=dict(ankle=0.25, ball=-0.6, tc=-0.5)), 'toes_curled': dict(foot=dict(tc=1.0)),
              'toes_splayed': dict(foot=dict(ts=1.0, tc=-0.5)), 'pointed': dict(foot=dict(ankle=0.55, tc=0.2)),
              'hip_flex': dict(leg=dict(flex=1.2, knee=1.6)), 'kick': dict(leg=dict(flex=0.6), foot=dict(ankle=0.3, tc=-0.2)),
              'hop': dict(foot=dict(ankle=0.2, ball=-0.3))}


def foot_checks(m, poser):
    """Defect 7 (Stage 5): the foot, its instep and the ankle against SRC's. At rest: the distance
    from SRC over the conformed zone (build.conform_foot's full weight, off the sole), and the
    instep's dip below its own convex hull in three sagittal slices (centre and 1 cm either side),
    against SRC's own dip there. Posed (FOOT_POSES): the same dip measured in the foot's frame, and
    the leg's cross-section area round the ankle (perpendicular to the shin) against rest."""
    from .build import foot_conform_weight, FOOT_CONFORM_Y, FOOT_TOE_FADE
    from .geom import MeshProbe
    src = m.src
    out = {}
    rest = poser.finish(poser.base())
    Pr, Mr, _, Wr = poser.evaluate(rest)
    for S, s in SIDES:
        g = m.leg[S]; blk = m.blocks['leg' + S]['leg']
        lab = g['lab']
        w = foot_conform_weight(g['V'], lab, g['foot'])
        zone = (w > 0.999) & (g['V'][:, 1] > 0.012)
        Ps, Ts = src.pos, src.idx0
        selT = (s * Ps[Ts][:, :, 0] > 0.06).all(1) & (s * Ps[Ts][:, :, 0] < 0.42).all(1) & (Ps[Ts][:, :, 1] < 0.36).all(1)
        probe = MeshProbe(Ps, Ts[selT])
        _, d, _ = probe.closest(Pr[blk[zone]])
        ad = np.abs(d) * 1e3
        rep = dict(zone_points=int(zone.sum()), src_dist_max_mm=round(float(ad.max()), 3),
                   src_dist_p95_mm=round(float(np.percentile(ad, 95)), 3))
        # silhouettes, rest, new against SRC, traced round the ankle joint: from the side the
        # shin's front, the ankle and the instep (0-100 deg from straight up toward the toes);
        # from the front both sides of the ankle (the width, no waist)
        legT = m.T[np.isin(m.T, blk).all(1)]
        A = m.sk.head['Foot_' + S]
        srcT = Ts[selT]
        sil = {}
        hf = 0.015 / FOOT_PX
        for view, ranges in (('side', [(np.radians(25), np.radians(95))]), ('front', [(np.radians(-150), np.radians(-30)), (np.radians(30), np.radians(150))])):
            hn, c, half, N = leg_silhouette(Pr, legT, S, view, A)
            hs, _, _, _ = leg_silhouette(Ps, srcT, S, view, A)
            if view == 'side':
                hn, hs = hn[:, ::-1], hs[:, ::-1]                    # forward runs right
                cpx = np.array([N * 0.5 + 0.5 * (A[2] - c[2]) / half * N, (0.5 - (A[1] - c[1]) / half * 0.5) * N])
            else:
                cpx = np.array([N * 0.5, (0.5 - (A[1] + 0.03 - c[1]) / half * 0.5) * N])
            # the conformed zone's window: under the shin's fade, behind the toes' fade, above the
            # heel's and the sole's round (FOOT_GATE_Y0; the gate is the top, the instep and the ankle)
            row = lambda y: int((0.5 - (y - c[1]) / half * 0.5) * N)
            win = np.zeros_like(hn); win[row(FOOT_CONFORM_Y[0]):row(FOOT_GATE_Y0)] = True
            if view == 'side':
                win[:, int(N * 0.5 + 0.5 * (min(g['foot']['toe_base_z']) - FOOT_TOE_FADE[0] - c[2]) / half * N):] = False
            inside = band_depth(hs & ~hn & win)
            dn, ds = 0.0, 0.0
            for th0, th1 in ranges:
                th, Rn = polar_outline(hn, cpx, th0, th1)
                _, Rs = polar_outline(hs, cpx, th0, th1)
                dn = max(dn, outline_dip(th, Rn, hf)); ds = max(ds, outline_dip(th, Rs, hf))
            sil[view] = dict(inside_src_mm=round(inside * FOOT_PX * 1e3, 2), dip_new_mm=round(dn * FOOT_PX * 1e3, 2),
                             dip_src_mm=round(ds * FOOT_PX * 1e3, 2))
        rep['silhouette'] = sil
        # up the shin, where the conform fades out: no band (no more bend than SRC's leg or the
        # modelled one shows at that height)
        Pm = Pr.copy(); Pm[blk] = g['V_model']
        rep['shin_fade_bend_mm'] = shin_fade_bend(Pr, legT, [(Ps, srcT), (Pm, legT)], A, *FOOT_CONFORM_Y)
        rep['silhouette_inside_src_mm'] = max(v['inside_src_mm'] for v in sil.values())
        rep['silhouette_dip_excess_mm'] = round(max(v['dip_new_mm'] - v['dip_src_mm'] for v in sil.values()), 2)
        # posed
        shin = m.sk.head['Shin_' + S]
        def ankle_areas(P, W):
            M = W['Shin_' + S]; ax = M[:3, :3] @ Y; a0 = M[:3, 3]
            L = np.linalg.norm(m.sk.head['Foot_' + S] - shin)
            res = []
            for f in np.linspace(0.55, 0.92, 8):
                c = a0 + f * L * ax
                q = slice_points(P, legT, c, ax)
                q = q[np.linalg.norm(q - c, axis=1) < 0.09]
                if len(q) < 8:
                    res.append(np.nan); continue
                e1 = unit(np.cross(ax, [1.0, 0, 0])); e2 = np.cross(ax, e1)
                ang = np.arctan2((q - c) @ e2, (q - c) @ e1); o_ = np.argsort(ang)
                x, y = ((q - c) @ e1)[o_], ((q - c) @ e2)[o_]
                res.append(0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
            return np.array(res)
        a_rest = ankle_areas(Pr, Wr)
        posed = {}
        for name, kw in FOOT_POSES.items():
            p = poser.base()
            if 'leg' in kw:
                poser.leg(p, S, **kw['leg'])
            if 'foot' in kw:
                poser.foot(p, S, **kw['foot'])
            p = poser.finish(p)
            P, M, _, W = poser.evaluate(p)
            Ap = W['Foot_' + S][:3, 3]                               # the ankle, posed
            hn, c, half, N = leg_silhouette(P, legT, S, 'side', Ap)
            cpx = np.array([N * 0.5 + 0.5 * (Ap[2] - c[2]) / half * N, (0.5 - (Ap[1] - c[1]) / half * 0.5) * N])
            th, Rn = polar_outline(hn[:, ::-1], cpx, np.radians(25), np.radians(95))
            dn = outline_dip(th, Rn, hf) * FOOT_PX * 1e3
            ar = ankle_areas(P, W)
            posed[name] = dict(instep_dip_mm=round(dn, 2), ankle_area_min_ratio=round(float(np.nanmin(ar / a_rest)), 3))
        rep['posed'] = posed
        rep['posed_dip_max_mm'] = max(v['instep_dip_mm'] for v in posed.values())
        rep['rest_dip_mm'] = sil['side']['dip_new_mm']   # the posed dips are measured against this
        rep['posed_area_min_ratio'] = min(v['ankle_area_min_ratio'] for v in posed.values())
        out[S] = rep
    return out


def corner_checks(m, poser):
    """The mouth's corners under the opening shapes, front and 3/4, 60 mm windows: visible
    back-facing pixels of the skin and lip roll (a flap turned over), and the lip roll's visible
    area against the closed mouth's (a pale wedge of roll filling an opened corner notch)."""
    n0 = len(m.V['pB'])
    part = np.zeros(n0, int)
    for ids in m.lip_ids:
        part[ids] = 1                                            # the lip roll's rings
    T = np.concatenate([m.T, m.void_T + n0])
    tp = np.r_[part[m.T].max(1), np.full(len(m.void_T), 2)]      # 0 skin, 1 lip roll band, 2 void
    combos = {'rest': {}, 'open': {'Mouth_Open': 1}, 'open+Smile': {'Mouth_Open': 1, 'Smile': 1},
              'open+Pucker': {'Mouth_Open': 1, 'Pucker': 1}}
    ic = {'+X': int(m.rim_P[:, 0].argmax()), '-X': int(m.rim_P[:, 0].argmin())}
    out = {}; ref = {}
    for name, keys in combos.items():
        p = poser.finish(poser.base()); p['keys'].update(keys)
        Pp, M, Vp, Wp = poser.evaluate(p)
        X = np.concatenate([Pp, Vp])
        res = {}
        for cn, i in ic.items():
            c = Pp[m.lip_copy[i]]
            sg = 1 if cn == '+X' else -1
            for vn, view in (('front', (0, 0, 1)), ('3/4', (0.6 * sg, 0.15, 0.785))):
                pid, back = corner_raster(X, T, tp, c, view)
                bpx = int((back & (pid >= 0) & (pid != 2)).sum()); band = int((pid == 1).sum())
                key = cn + ' ' + vn
                if name == 'rest':
                    ref[key] = max(band, 1)
                res[key] = dict(back_px=bpx, band_px=band, band_ratio=round(band / ref[key], 3))
        out[name] = res
    return out


def thumb_tuck(m, Pp, Wp, S, curled):
    """The thumb over curled fingers: its tip's distance to their skin and how deep any of it
    sits inside a finger (mm)."""
    from .weights import chain_param
    from .geom import KD
    V = m.V; s = 1 if S == 'L' else -1
    arm = (V['tag'] == TAG['arm']) & (V['side'] == s); lab = V['lab']
    th = Pp[arm & (lab == 'thumb')]
    tip = fingertip(m, Wp, S, 'Thumb')
    fing = Pp[arm & np.isin(lab, [f.lower() for f in curled])]
    d, _ = KD(fing).query(tip[None])
    pen = 0.0
    for F in ('Index', 'Middle', 'Ring', 'Pinky'):
        pts = np.array([Wp['%s_0%d_%s' % (F, i, S)][:3, 3] for i in (1, 2, 3)] + [fingertip(m, Wp, S, F)])
        sel = arm & (lab == F.lower())
        _, rb, _ = chain_param(Pp[sel], pts)
        sa, da, kn = chain_param(th, pts)
        ins = (sa > kn[0] + 0.004) & (sa < kn[-1] - 0.002)
        if ins.any():
            pen = max(pen, float((np.percentile(rb, 30) - da[ins]).max()))
    return dict(tip_to_curled_fingers_mm=round(float(np.asarray(d).ravel()[0]) * 1000, 2), max_into_finger_mm=round(pen * 1000, 2))


# PEACE and POINT, from BIND (flex _01/_02/_03, spread); the thumb lies over the curled fingers as
# in the fist, its tip on the ring finger's middle phalanx
HAND_SIGNS = {
    'PEACE': {'Index': (-0.1, 0, 0, 0.25), 'Middle': (-0.1, 0, 0, -0.12), 'Ring': (1.5, 1.8, 1.0, 0),
              'Pinky': (1.5, 1.8, 1.0, 0), 'Thumb': (-0.26, 0.82, 0.93, 1.0)},
    'POINT': {'Index': (-0.1, 0, 0, 0), 'Middle': (1.5, 1.8, 1.0, 0), 'Ring': (1.5, 1.8, 1.0, 0),
              'Pinky': (1.5, 1.8, 1.0, 0), 'Thumb': (-0.26, 0.82, 0.93, 1.0)},
}


def hand_sign(name):
    """Poser.hand(per=...) for a sign: its BIND flexes less IdleRest's curl."""
    from .rig import IDLE_CURL
    return {F: tuple(v - a for v, a in zip(t[:3], IDLE_CURL[F])) + (t[3],) for F, t in HAND_SIGNS[name].items()}


def pose_checks(m, poser, objs):
    from .morphs import ray_hit
    R = {}
    met = Metrics(m, poser)
    V = m.V; src = m.src
    # M1 is over SRC's own surface: the re-topologised lip line (mouth.smooth_rim) is left out,
    # as RIG_CONTRACT §6.1 allows
    isrc = (V['src'] >= 0) & ~np.r_[m.lip_band | m.unfold_band, np.zeros(len(V['src']) - len(m.lip_band), bool)]
    # ---------------- Q1 IdleRest
    pose = poser.finish(poser.base())
    Pp, M, Vp, Wp = poser.evaluate(pose)
    d = np.linalg.norm(Pp[isrc] - src.pos[V['src'][isrc]], axis=1)
    dn = np.linalg.norm(Pp - V['pR'], axis=1)
    R['Q1'] = dict(keys={k: round(v, 4) for k, v in pose['keys'].items()}, lip_line_points_excluded=int(m.lip_band.sum()),
                   scan_fold_points_excluded=int(m.unfold_band.sum()),
                   M1_src_p95_mm=round(float(np.percentile(d, 95)) * 1000, 4), M1_src_max_mm=round(float(d.max()) * 1000, 4),
                   all_vs_modelled_rest_max_mm=round(float(dn.max()) * 1000, 4))
    R['Q1']['M1'] = R['Q1']['M1_src_p95_mm'] <= 0.3 and R['Q1']['M1_src_max_mm'] <= 1.0
    R['Q1'].update(arm_penetration(met, Pp))
    # Blender agrees with numpy?
    poser.apply(objs, pose)
    Pbl = poser.blender_positions(objs['body'])[:len(Pp)]
    R['Q1']['blender_vs_numpy_max_mm'] = round(float(np.linalg.norm(Pbl - Pp, axis=1).max()) * 1000, 4)
    # §1.2 invariants
    sel_new = (V['tag'] == TAG['ball']) & (Pp[:, 1] > 0.55) & (Pp[:, 1] < 1.65)
    c1, r1 = sphere_fit(Pp[sel_new])
    S0 = src.pos
    selS = met_src_ball_mask(m)
    c0, r0 = sphere_fit(S0[selS])
    allP = np.concatenate([Pp, Vp])
    lidP = np.concatenate([src.lids['L']['pos'], src.lids['R']['pos']])
    bbN = np.concatenate([allP, lidP]); bbS = np.concatenate([S0, lidP])
    inv = dict(ball_fit_new=dict(c=np.round(c1, 4).tolist(), r=round(r1, 4)), ball_fit_src=dict(c=np.round(c0, 4).tolist(), r=round(r0, 4)),
               ball_centre_diff_mm=round(float(np.linalg.norm(c1 - c0)) * 1000, 3), ball_r_diff_mm=round(abs(r1 - r0) * 1000, 3),
               top_y=round(float(bbN[:, 1].max()), 5), src_top_y=round(float(bbS[:, 1].max()), 5),
               min_y=round(float(bbN[:, 1].min()), 5), src_min_y=round(float(bbS[:, 1].min()), 5),
               bbox_new=[np.round(bbN.min(0), 4).tolist(), np.round(bbN.max(0), 4).tolist()],
               bbox_src=[np.round(bbS.min(0), 4).tolist(), np.round(bbS.max(0), 4).tolist()])
    rays = {'forehead': (-0.03, 1.355), 'mouth': (0.022, 0.797), 'cheek_L': (0.36, 0.86), 'cheek_R': (-0.36, 0.86)}
    for k, (x, y) in rays.items():
        t1, i1 = ray_hit(Pp, m.T, (x, y, 5.0), (0, 0, -1.0))
        t0, i0 = ray_hit(S0, src.idx0, (x, y, 5.0), (0, 0, -1.0))
        tv, _ = ray_hit(Vp, m.void_T, (x, y, 5.0), (0, 0, -1.0))
        inv['ray_' + k] = dict(hit_z=round(5 - t1, 5), src_z=round(5 - t0, 5), diff_mm=round(abs(t1 - t0) * 1000, 3),
                               void_first=bool(tv is not None and tv < t1))
    R['invariants_idle'] = inv
    R['open_boundary'] = open_boundary(m)
    R['self_intersections_bind'] = self_intersections(m, V['pB'])
    R['self_intersections_idle'] = self_intersections(m, Pp)
    R['self_intersections_src'] = {'note': 'SRC body, for comparison', 'pairs': int(len(tri_overlaps(src.pos, src.idx0)))}
    # ---------------- arm poses
    def arm_pose(S_list, **kw):
        p = poser.base()
        for S in S_list:
            dkw = {k: kw[k] for k in ('e', 'f', 'vec') if k in kw}
            if 'vec' in dkw and callable(dkw['vec']):
                dkw['vec'] = dkw['vec'](S)
            poser.arm(p, S, direction=arm_dir(S, **dkw) if dkw else None, twist=kw.get('twist', 0), elbow=kw.get('elbow', 0),
                      wrist=kw.get('wrist', 0), pron=kw.get('pron', 0))
        return poser.finish(p)

    def collar_report(pose, zones, pen=None, self_x=True):
        Pp, M, Vp, Wp = poser.evaluate(pose)
        out = dict(keys={k: round(v, 3) for k, v in pose['keys'].items() if v}, **met.face_frame(Pp, Wp))
        for z in zones:
            out[z] = met.collar(Pp, M, met.zone[z])
        if pen is not None:
            out.update(arm_penetration(met, Pp))
            out['collision_push_rad'] = pose.get('collision_push_rad', {})
        kind = 'hip' if zones[0].startswith('hip') else 'arm'
        bad = []
        if self_x:
            out['self_intersections'] = self_intersections(m, Pp)
            out['collar_overlaps'] = collar_overlaps(m, Pp, kind, bad)
        out['folds'] = sum(out[z]['folds'] for z in zones)
        from .untangle import folds as _folds
        for z in zones:
            bad += np.nonzero(_folds(Pp, m.T, met.zone[z][m.T].all(1)))[0].tolist()
        out['bad_visible'] = len(visible_tris(Pp, m.T, sorted(set(bad)))) if bad else 0
        out['seam_split_mm'] = seam_split_mm(m, Pp)
        if 'shrug' in pose:
            out['clavicle_shrug_rad'] = {S: {k: round(v, 4) for k, v in d.items()} for S, d in pose['shrug'].items()}
        return out
    def named(name, S_list='LR'):
        p = poser.base()
        for S in S_list:
            kw = qa_arm_kw(name, S)
            dkw = {k: kw[k] for k in ('e', 'f', 'vec') if k in kw}
            poser.arm(p, S, direction=arm_dir(S, **dkw), twist=kw.get('twist', 0), elbow=kw.get('elbow', 0),
                      wrist=kw.get('wrist', 0), pron=kw.get('pron', 0))
        return poser.finish(p)

    def intent(pose, sockets=True):
        Pp, M, Vp, Wp = poser.evaluate(pose)
        out = {S: arm_intent(m, Wp, S) for S in 'LR'}
        if sockets:
            out['socket_hollow'] = {S: socket_hollow(m, Pp, M, S, 'arm') for S in 'LR'}
        return out, Pp, Wp
    G = {}
    R['Q3_overhead_165'] = collar_report(named('OVERHEAD'), ['armL', 'armR'], pen=True)
    it, Pp, Wp = intent(named('OVERHEAD'))
    R['Q3_overhead_165']['intent'] = it
    G['overhead_real_elevation'] = dict(value=min(it[S]['elev_deg'] for S in 'LR'), min=GATES['overhead_min_elev_deg'])
    G['overhead_fingertip_above_logo'] = dict(value=min(it[S]['fingertip'][1] for S in 'LR'), min=GATES['overhead_fingertip_min_y'],
                                              note='the ball top is %.3f; his arms are too short to reach it' % float(Pp[:, 1].max()))
    R['Q3b_up_143'] = collar_report(named('UP'), ['armL', 'armR'], pen=True)
    R['Q3b_up_143']['intent'] = intent(named('UP'))[0]
    R['Q3c_overhead_150'] = collar_report(arm_pose('LR', e=np.radians(150)), ['armL', 'armR'], pen=True)
    R['Q3d_asked_170'] = collar_report(arm_pose('LR', e=np.radians(170)), ['armL', 'armR'], pen=True)
    R['Q3d_asked_170']['intent'] = {S: arm_intent(m, poser.evaluate(arm_pose('LR', e=np.radians(170)))[3], S) for S in 'LR'}
    R['Q4_tpose_90'] = collar_report(named('TPOSE'), ['armL', 'armR'], pen=True)
    R['Q4_tpose_90']['intent'] = intent(named('TPOSE'))[0]
    R['Q5_forward'] = collar_report(named('FORWARD'), ['armL', 'armR'], pen=True)
    it, Pp, Wp = intent(named('FORWARD'))
    R['Q5_forward']['intent'] = it
    G['forward_dir_z'] = dict(value=min(min(it[S]['ua_dir'][2], it[S]['fa_dir'][2]) for S in 'LR'), min=GATES['forward_min_dir_z'])
    G['forward_splay'] = dict(value=max(it[S]['splay_deg'] for S in 'LR'), max=GATES['forward_max_splay_deg'])
    G['forward_forearms_parallel'] = dict(value=round(float(np.degrees(np.arccos(np.clip(np.dot(it['L']['fa_dir'], it['R']['fa_dir']), -1, 1)))), 2),
                                          max=GATES['forward_max_forearm_angle_deg'])
    R['Q6_hug'] = collar_report(named('HUG'), ['armL', 'armR'], pen=True)
    it, Pp, Wp = intent(named('HUG'))
    from .geom import KD
    ball = Pp[m.V['tag'] == TAG['ball']]
    kdb = KD(ball)
    for S in 'LR':
        d, _ = kdb.query(np.array([it[S]['fingertip']]))
        it[S]['fingertip_to_ball_mm'] = round(float(np.asarray(d).ravel()[0]) * 1000, 1)
    R['Q6_hug']['intent'] = it
    G['hug_hands_in_front'] = dict(value=min(it[S]['hand'][2] for S in 'LR'), min=GATES['hug_hand_min_z'])
    G['hug_fingertips_on_belly'] = dict(value=max(it[S]['fingertip_to_ball_mm'] for S in 'LR'), max=GATES['hug_tip_to_ball_max_mm'])
    G['hug_no_penetration'] = dict(value=max(R['Q6_hug']['arm_into_ball_mm'].values()), max=GATES['hug_max_into_ball_mm'])
    # the old cross-body stress pose, kept for the collision solver's robustness
    R['Q6b_crossbody_stress'] = collar_report(arm_pose('LR', vec=lambda S: ((-0.6 if S == 'L' else 0.6), -0.1, 0.8), elbow=1.6), ['armL', 'armR'], pen=True)
    # socket hollow round the arm root, every named pose and IdleRest
    sh = {}
    for name in ('IDLEREST', 'OVERHEAD', 'UP', 'TPOSE', 'FORWARD', 'HUG'):
        pose = poser.finish(poser.base()) if name == 'IDLEREST' else named(name)
        Pp, M, Vp, Wp = poser.evaluate(pose)
        sh[name] = {S: socket_hollow(m, Pp, M, S, 'arm') for S in 'LR'}
    R['socket_hollow_arm'] = sh
    G['arm_socket_exposed'] = dict(value=max(v[S]['exposed_mm'] for v in sh.values() for S in 'LR'), max=GATES['socket_exposed_max_mm'],
                                   worst=max(((v[S]['exposed_mm'], k + ' ' + S) for k, v in sh.items() for S in 'LR'))[1])
    R['Q7_back'] = collar_report(arm_pose('LR', f=-0.6), ['armL', 'armR'])
    R['Q9_elbow_wrist'] = {k: collar_report(arm_pose('LR', elbow=2.3, wrist=w), ['armL', 'armR']) for k, w in (('palmar', 0.9), ('dorsal', -0.9))}
    # Stage 4: the shoulder's skin at every arm pose QA makes, not folded over on itself (an edge
    # turned past 120 deg), no collar triangle through another, no seam opened
    named_reps = dict(Q3=R['Q3_overhead_165'], Q3b=R['Q3b_up_143'], Q3c=R['Q3c_overhead_150'], Q3d=R['Q3d_asked_170'],
                      Q4=R['Q4_tpose_90'], Q5=R['Q5_forward'], Q6=R['Q6_hug'], Q7=R['Q7_back'])
    # the stress poses (the cross-body reach the solver swings out, the elbow bent 2.3 rad with the
    # wrist flexed, whose hand the solver swings the arm back to keep out of the belly) blend keys
    # far from any of them: what folds or overlaps there must at least lie hidden in the crease
    stress_reps = dict(Q6b=R['Q6b_crossbody_stress'], Q9p=R['Q9_elbow_wrist']['palmar'], Q9d=R['Q9_elbow_wrist']['dorsal'])
    arm_reps = dict(named_reps, **stress_reps)
    for key, gate in (('folds', 'shoulder_folds'), ('collar_overlaps', 'shoulder_collar_overlaps')):
        G[gate] = dict(value=max(v[key] for v in named_reps.values()), max=GATES[gate + '_max'],
                       per_pose={k: v[key] for k, v in named_reps.items()})
    # Stage 4: the sagittal sweeps (rig.FWD_KEYS, rig.BACK_KEYS and between them)
    sag = {}
    for k, kw in [('fwd%d' % a, dict(f=np.radians(a))) for a in (30, 45, 55, 65, 75, 85, 90)] + \
                 [('back%.2f' % b, dict(f=-b)) for b in (0.1, 0.2, 0.3, 0.45, 0.6, 0.7, 0.8, 0.95, 1.1)]:
        r = collar_report(arm_pose('LR', **kw), ['armL', 'armR'])
        sag[k] = dict(folds=r['folds'], collar_overlaps=r['collar_overlaps'], visible=r['bad_visible'], keys=r['keys'])
    R['shoulder_sagittal'] = sag
    G['shoulder_sagittal_visible'] = dict(value=max(v['visible'] for v in sag.values()), max=GATES['shoulder_sagittal_visible_max'],
                                          worst=max((v['visible'], k) for k, v in sag.items())[1])
    G['shoulder_sagittal_overlaps'] = dict(value=max(v['collar_overlaps'] for v in sag.values()), max=GATES['shoulder_sagittal_overlaps_max'],
                                           worst=max((v['collar_overlaps'], k) for k, v in sag.items())[1])
    # the app's own arm offsets: world Euler XYZ (x, 0, z) on IdleRest (z mirrored on the right),
    # as bodies/t3boii.js aims an arm the animation and the ragdoll move (x up to 1.25 rad either
    # way, z from -0.5 to the stretch, spin and ragdoll's sum), swung out of the body by collide
    grid = {}
    from . import collide as CO
    for gx in (-1.25, -0.75, -0.25, 0.25, 0.75, 1.25):
        for gz in (-0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 2.6):
            p = poser.base(); L = p['local']
            for S, s in SIDES:
                Qt = Rx(gx) @ Rz(s * gz) @ m.W_I['UpperArm_' + S][:3, :3]
                Qt, sol, info = CO.solve(m.sk, s, Qt, L, m.body, m.stations[S], solve_arm)
                L.update(sol)
            r = collar_report(poser.finish(p), ['armL', 'armR'])
            grid['x%+.2f z%+.2f' % (gx, gz)] = dict(folds=r['folds'], collar_overlaps=r['collar_overlaps'], visible=r['bad_visible'])
    R['app_reach_grid'] = grid
    G['app_reach_visible_sum'] = dict(value=sum(v['visible'] for v in grid.values()), max=GATES['app_reach_visible_sum_max'],
                                      clean=sum(1 for v in grid.values() if not v['visible'] and not v['collar_overlaps']), cells=len(grid),
                                      worst=max((v['visible'], k) for k, v in grid.items())[1])
    G['shoulder_stress_visible'] = dict(value=max(v['bad_visible'] for v in stress_reps.values()), max=GATES['shoulder_stress_visible_max'],
                                        per_pose={k: dict(folds=v['folds'], collar_overlaps=v['collar_overlaps'], visible=v['bad_visible'])
                                                  for k, v in stress_reps.items()})
    # ---------------- Q8 twist
    q8 = {}
    base = poser.finish(poser.base())
    P0, _, _, W0 = poser.evaluate(base)
    for name, kw in (('ua+1.2', dict(twist=1.2)), ('ua-1.2', dict(twist=-1.2)), ('pron+1.4', dict(pron=1.4)), ('pron-1.4', dict(pron=-1.4))):
        p = arm_pose('LR', **kw)
        Pp, _, _, Wp = poser.evaluate(p)
        res = {}
        for S, s in SIDES:
            for seg, a, b in (('upper', 'UpperArm_', 'Forearm_'), ('fore', 'Forearm_', 'Hand_')):
                def area(P, W):
                    h = W[a + S][:3, 3]; t = W[b + S][:3, 3]; c = 0.5 * (h + t); ax = unit(t - h)
                    sel = (V['tag'] == TAG['arm']) & (V['side'] == s) & (np.abs((P - c) @ ax) < 0.006)
                    return cross_section_area(P, c, ax, np.nonzero(sel)[0])
                res['%s_%s_area_ratio' % (S, seg)] = round(area(Pp, Wp) / area(P0, W0), 4)
        res['M5'] = all(v >= 0.85 for k, v in res.items() if k.endswith('ratio'))
        q8[name] = res
    R['Q8_twist'] = q8
    # ---------------- Q10 hands
    R['Q10_hands'] = hand_checks(m, poser)
    # ---------------- Q11 feet
    q11 = {}
    for name, kw in (('curl', dict(tc=1.0)), ('tiptoe', dict(ankle=0.25, ball=-0.6, tc=-0.5)), ('spread', dict(ts=1.0))):
        p = poser.base()
        for S in 'LR':
            poser.foot(p, S, **kw)
        p = poser.finish(p)
        Pp, M, Vp, Wp = poser.evaluate(p)
        q11[name] = met.face_frame(Pp, Wp)
    R['Q11_feet'] = q11
    # ---------------- Q12 hips, and the crater round the leg root
    hip = {}
    for name, kw in (('flex1.2_knee1.6', dict(flex=1.2, knee=1.6)), ('flex0.8', dict(flex=0.8)), ('abduct0.5', dict(abduct=0.5)),
                     ('extend0.5', dict(flex=-0.5))):
        p = poser.base()
        for S in 'LR':
            poser.leg(p, S, **kw)
        p = poser.finish(p)
        rep = collar_report(p, ['hipL', 'hipR'])
        Pp, M, Vp, Wp = poser.evaluate(p)
        rep['socket_hollow'] = {S: socket_hollow(m, Pp, M, S, 'leg') for S in 'LR'}
        hip[name] = rep
    R['Q12_hip_flex'] = hip['flex1.2_knee1.6']
    R['Q12_hip_abduct'] = hip['abduct0.5']
    R['Q12b_hip_flex0.8'] = hip['flex0.8']
    R['Q12c_hip_extend'] = hip['extend0.5']
    for key, gate in (('folds', 'hip_folds'), ('collar_overlaps', 'hip_collar_overlaps')):
        G[gate] = dict(value=max(v[key] for v in hip.values()), max=GATES[gate + '_max'], per_pose={k: v[key] for k, v in hip.items()})
    reps = dict(arm_reps, **{'Q12 ' + k: v for k, v in hip.items()})
    G['seam_split'] = dict(value=max(v['seam_split_mm'] for v in reps.values()), max=GATES['seam_split_max_mm'],
                           worst=max((v['seam_split_mm'], k) for k, v in reps.items())[1])
    G['hip_crater_exposed'] = dict(value=max(v['socket_hollow'][S]['exposed_mm'] for v in hip.values() for S in 'LR'),
                                   max=GATES['hip_exposed_max_mm'],
                                   worst=max(((v['socket_hollow'][S]['exposed_mm'], k + ' ' + S) for k, v in hip.items() for S in 'LR'))[1])
    # ---------------- Q13 / Q15 by construction (100 % Head lids, 100 % Eye eyeballs); measured anyway
    p = poser.base(); p['local']['Head'] = m.sk.local['Head'][:3, :3] @ Rx(0.3)
    p = poser.finish(p)
    Pp, M, Vp, Wp = poser.evaluate(p)
    R['Q13_head_nod_face'] = met.face_frame(Pp, Wp)
    # ---------------- Q14 mouth
    R['Q14_mouth'] = mouth_checks(m, poser)
    cc = corner_checks(m, poser)
    R['Q14b_mouth_corners'] = cc
    opened = [v for k, v in cc.items() if k != 'rest']
    G['mouth_corner_back_faces'] = dict(value=max(w['back_px'] for v in opened for w in v.values()), max=GATES['corner_back_px_max'])
    G['mouth_corner_roll_area'] = dict(value=max(w['band_ratio'] for v in opened for w in v.values()), max=GATES['corner_band_ratio_max'])
    # Stage 4: the inside of the lips reads as SRC's dark ink, at rest and under every face shape
    from .mouth_qa import ink_checks
    ink = ink_checks(m, poser)
    R['Q14c_mouth_ink'] = ink
    G['mouth_pale_vs_src_rest'] = dict(value=max(ink['pale_vs_src_rest_px'].values()), max=GATES['mouth_pale_px_max'],
                                       worst=max((v, k) for k, v in ink['pale_vs_src_rest_px'].items())[1])
    G['mouth_roll_dark'] = dict(value=max(ink['roll_max_lum'].values()), max=GATES['mouth_roll_lum_max'],
                                worst=max((v, k) for k, v in ink['roll_max_lum'].items())[1])
    # ---------------- Q10b thumb over curled fingers in the signs
    tt = {}
    for name, curled in (('PEACE', ['Ring', 'Pinky']), ('POINT', ['Middle', 'Ring', 'Pinky']), ('FIST', ['Index', 'Middle', 'Ring', 'Pinky'])):
        p = poser.base()
        for S in 'LR':
            poser.hand(p, S, **(dict(c=1.0) if name == 'FIST' else dict(per=hand_sign(name))))
        p = poser.finish(p)
        Pp, M, Vp, Wp = poser.evaluate(p)
        tt[name] = {S: thumb_tuck(m, Pp, Wp, S, curled) for S in 'LR'}
    R['Q10b_thumb_tuck'] = tt
    signs = [tt[k][S] for k in ('PEACE', 'POINT') for S in 'LR']
    G['thumb_tip_on_fingers'] = dict(value=max(v['tip_to_curled_fingers_mm'] for v in signs), max=GATES['thumb_tip_to_fingers_max_mm'])
    G['thumb_no_penetration'] = dict(value=max(v['max_into_finger_mm'] for v in signs), max=GATES['thumb_pen_max_mm'])
    # ---------------- Stage 5: closed skin, and nothing seen through it from any side
    ob = R['open_boundary']
    G['body_unintended_open_edges'] = dict(value=ob['body']['unintended_open_edges'], max=0)
    G['body_non_manifold_edges'] = dict(value=ob['body']['non_manifold_edges'], max=0)
    G['body_weld_split'] = dict(value=max(ob['body']['weld_split']['delta_mm'], ob['body']['weld_split']['weight']), max=0.0)
    G['lid_unintended_open_edges'] = dict(value=max(ob['Lid_' + S]['unintended_open_edges'] for S in 'LR'), max=0)
    G['lid_non_manifold_edges'] = dict(value=max(ob['Lid_' + S]['non_manifold_edges'] for S in 'LR'), max=0)
    fc = foot_checks(m, poser)
    R['Q11b_foot_shape'] = fc
    G['foot_src_distance'] = dict(value=max(fc[S]['src_dist_max_mm'] for S in 'LR'), max=GATES['foot_src_dist_max_mm'])
    G['foot_silhouette_inside_src'] = dict(value=max(fc[S]['silhouette_inside_src_mm'] for S in 'LR'), max=GATES['foot_src_dist_max_mm'])
    G['foot_instep_dip_vs_src'] = dict(value=max(fc[S]['silhouette_dip_excess_mm'] for S in 'LR'), max=GATES['foot_dip_excess_max_mm'])
    G['foot_posed_instep_dip'] = dict(value=max(fc[S]['posed_dip_max_mm'] - fc[S]['rest_dip_mm'] for S in 'LR'),
                                      max=GATES['foot_posed_dip_max_mm'])
    G['shin_fade_bend'] = dict(value=max(max(fc[S]['shin_fade_bend_mm'].values()) for S in 'LR'),
                               max=GATES['shin_fade_bend_max_mm'])
    G['foot_posed_ankle_waist'] = dict(value=min(fc[S]['posed_area_min_ratio'] for S in 'LR'), min=GATES['foot_ankle_area_min_ratio'])
    st = see_through_poses(m, poser, named)
    R['see_through'] = st
    G['see_through_back_px'] = dict(value=sum(sum(v.values()) for v in st.values()), max=GATES['see_through_back_px_max'],
                                    worst=max(((px, pose + ' ' + view) for pose, v in st.items() for view, px in v.items()))[1])
    for g in G.values():
        g['ok'] = bool(('min' not in g or g['value'] >= g['min']) and ('max' not in g or g['value'] <= g['max']))
    R['gates_2d'] = G
    R['gates_2d_failed'] = [k for k, g in G.items() if not g['ok']]
    return R


def met_src_ball_mask(m):
    src = m.src; P = src.pos
    keep = np.zeros(len(P), bool); keep[m.V['src'][(m.V['tag'] == TAG['ball'])]] = True
    return keep & (P[:, 1] > 0.55) & (P[:, 1] < 1.65)


def hand_checks(m, poser):
    sk = m.sk; V = m.V
    out = {}
    poses = {'fist': dict(c=1.0, w=0.0), 'splay': dict(c=-0.25, w=1.0),
             'opposition': dict(per={'Thumb': (0.6, 0.6, 0.6, 0.9)}, c=0.0)}
    for name, kw in poses.items():
        p = poser.base()
        for S in 'LR':
            poser.hand(p, S, **kw)
        p = poser.finish(p)
        Pp, M, Vp, Wp = poser.evaluate(p)
        res = {}
        for S, s in SIDES:
            arm = (V['tag'] == TAG['arm']) & (V['side'] == s)
            lab = V['lab']
            caps = {}
            for f, F in zip(['thumb', 'index', 'middle', 'ring', 'pinky'], ['Thumb', 'Index', 'Middle', 'Ring', 'Pinky']):
                sel = arm & (lab == f)
                pts = [Wp['%s_0%d_%s' % (F, i, S)][:3, 3] for i in (1, 2, 3)]
                tail = Wp['%s_03_%s' % (F, S)] @ np.array([0, sk.length('%s_03_%s' % (F, S)), 0, 1])
                pts.append(tail[:3])
                # radius at rest along this digit
                P0 = V['pB'][sel]
                caps[f] = (np.array(pts), sel)
                # fingertip: tail depth below the skin
                dd = np.linalg.norm(Pp[sel] - tail[:3], axis=1).min()
                res['%s_%s_tail_to_skin_mm' % (S, f)] = round(float(dd) * 1000, 2)
            # interpenetration between neighbouring digits: vertices of one inside the other's capsules
            worst = 0.0
            order = ['thumb', 'index', 'middle', 'ring', 'pinky']
            for a in order:
                for b in order:
                    if a == b:
                        continue
                    pa = Pp[caps[a][1]]; pts, selb = caps[b]
                    pb = Pp[selb]
                    # local radius of b: distance of its verts to its chain
                    from .weights import chain_param
                    _, rb, _ = chain_param(pb, pts)
                    sa, da, kn = chain_param(pa, pts)
                    inside = (sa > kn[0] + 0.004) & (sa < kn[-1] - 0.002)
                    if inside.any():
                        rad = np.percentile(rb, 30)
                        worst = max(worst, float((rad - da[inside]).max()))
            res['%s_max_interpenetration_mm' % S] = round(worst * 1000, 2)
        out[name] = res
    return out


def mouth_checks(m, poser):
    from .morphs import ray_hit
    out = {}
    combos = {'open': {'Mouth_Open': 1}}
    for k in ('Pucker', 'Smile', 'Frown', 'Smirk_L'):
        combos['open+' + k] = {'Mouth_Open': 1, k: 1}
        combos[k] = {k: 1}
    for name, keys in combos.items():
        p = poser.base(); p['keys'].update(keys)
        p = poser.finish(p); p['keys'].update(keys)
        Pp, M, Vp, Wp = poser.evaluate(p)
        res = {}
        # the void must not cut through the skin: void triangles off the rim against skin triangles
        # off the lip loop (the two share the rim, so rim-touching triangles are left out)
        near = np.nonzero((np.abs(Pp[:, 0]) < 0.35) & (Pp[:, 1] > 0.5) & (Pp[:, 1] < 1.0) & (Pp[:, 2] > 0.3))[0]
        Tn = m.T[np.isin(m.T, near).all(1)]
        from .geom import KD
        on_rim = np.zeros(len(m.V['pB']), bool); on_rim[m.lip_ids[-1]] = True   # the weld seam
        Tn = Tn[~on_rim[Tn].any(1)]
        Tv = m.void_T[(m.void.s[m.void_T] > 0).all(1)]
        hits = tri_overlaps(Vp, Tv, Pp, Tn)
        res['void_skin_intersections'] = int(len(hits))
        # depth through the lips: from the opening centre straight back to the void
        rim = Vp[:m.void.n]
        cx = 0.022; cy = 0.5 * (rim[:, 1].max() + rim[:, 1].min())
        tv, _ = ray_hit(Vp, m.void_T, (cx, cy, 5.0), (0, 0, -1.0))
        ts, _ = ray_hit(Pp, Tn, (cx, cy, 5.0), (0, 0, -1.0))
        front = rim[:, 2].max()
        res['opening_centre_y'] = round(float(cy), 4)
        res['first_hit'] = 'void' if (tv is not None and (ts is None or tv < ts)) else 'skin'
        res['depth_behind_lips_mm'] = round(float((5 - tv) and (front - (5 - tv))) * 1000, 1) if tv is not None else None
        out[name] = res
    out['void_rim_weld_max_mm'] = round(float(np.abs(m.void_V[:m.void.n] - m.V['pB'][m.lip_ids[-1]]).max()) * 1000, 4)
    out['void_deepest_z'] = round(float(m.void_V[:, 2].min()), 4)
    return out
