"""Blender rendering for QA sheets: a fixed studio, ortho/persp views, clay, wire and textured
modes, and tiling with labels (a small built-in bitmap font, so no extra Python packages)."""
import os

import bpy
import mathutils
import numpy as np


def B(g):
    """glTF (x, y, z) -> Blender (x, -z, y)."""
    return mathutils.Vector((g[0], -g[2], g[1]))


def to_blender(V):
    V = np.asarray(V, float)
    return np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1)


class Studio:
    def __init__(self, res=900):
        sc = self.sc = bpy.context.scene
        sc.render.resolution_x = sc.render.resolution_y = res
        sc.render.film_transparent = False
        sc.view_settings.view_transform = 'AgX'
        sc.render.image_settings.file_format = 'PNG'
        w = bpy.data.worlds.get('QAWorld') or bpy.data.worlds.new('QAWorld')
        sc.world = w; w.use_nodes = True
        bg = w.node_tree.nodes['Background']
        bg.inputs[0].default_value = (0.32, 0.34, 0.38, 1); bg.inputs[1].default_value = 0.6
        self.lights = []
        for name, loc, e, size in (('key', (2.5, -3.5, 3.0), 450, 3), ('fill', (-3, -2.5, 1.5), 160, 4),
                                   ('rim', (0, 3.5, 2.5), 260, 3), ('under', (0, -2, -1.5), 70, 3)):
            if name in bpy.data.objects:
                continue
            ld = bpy.data.lights.new(name, 'AREA'); ld.energy = e; ld.size = size
            ob = bpy.data.objects.new(name, ld); sc.collection.objects.link(ob); ob.location = loc
            d = mathutils.Vector((0, 0, 0.9)) - mathutils.Vector(loc)
            ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        cd = bpy.data.cameras.get('QACam') or bpy.data.cameras.new('QACam')
        cam = bpy.data.objects.get('QACam')
        if cam is None:
            cam = bpy.data.objects.new('QACam', cd); sc.collection.objects.link(cam)
        sc.camera = cam; self.cam = cam; self.cd = cd
        cd.clip_start = 0.001; cd.clip_end = 30
        self.tmp = '/tmp/t3boii_qa'; os.makedirs(self.tmp, exist_ok=True)
        self.n = 0
        self.wire_mat = bpy.data.materials.get('QAWire') or bpy.data.materials.new('QAWire')
        self.wire_mat.diffuse_color = (0.02, 0.02, 0.06, 1)

    def aim(self, target, direction, scale=None, dist=6.0, lens=None, clip=0.001, up=(0, 1, 0)):
        t = B(target); d = B(direction).normalized()
        self.cam.location = t + d * dist
        upv = B(up)
        rot = (-d).to_track_quat('-Z', 'Y')
        # roll so that `up` is up on screen
        m = mathutils.Matrix.Identity(3)
        z = d; x = upv.cross(z)
        if x.length < 1e-6:
            x = mathutils.Vector((1, 0, 0))
        x.normalize(); y = z.cross(x)
        m = mathutils.Matrix((x, y, z)).transposed()
        self.cam.rotation_euler = m.to_euler()
        if scale:
            self.cd.type = 'ORTHO'; self.cd.ortho_scale = scale
        else:
            self.cd.type = 'PERSP'; self.cd.lens = lens or 50
        self.cd.clip_start = clip

    def wire_for(self, objs, thick=0.0006):
        """A wireframe overlay object built from the evaluated meshes of objs."""
        import bmesh
        old = bpy.data.objects.get('QAWireObj')
        if old:
            bpy.data.objects.remove(old)
        bm = bmesh.new()
        dg = bpy.context.evaluated_depsgraph_get()
        for ob in objs:
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            tmp = bmesh.new(); tmp.from_mesh(me); tmp.transform(ob.matrix_world)
            m2 = bpy.data.meshes.new('qa_tmp'); tmp.to_mesh(m2); tmp.free(); ev.to_mesh_clear()
            bm.from_mesh(m2); bpy.data.meshes.remove(m2)
        me = bpy.data.meshes.new('QAWireMesh'); bm.to_mesh(me); bm.free()
        w = bpy.data.objects.new('QAWireObj', me); self.sc.collection.objects.link(w)
        mod = w.modifiers.new('w', 'WIREFRAME'); mod.thickness = thick; mod.use_relative_offset = False
        mod.offset = 1; mod.use_even_offset = False
        me.materials.append(self.wire_mat); w.color = (0.03, 0.03, 0.08, 1)
        return w

    def render(self, mode, objs=(), thick=0.0006, clay=(0.85, 0.85, 0.88, 1)):
        """mode: 'tex' (EEVEE, materials), 'clay' (Workbench), 'wire' (clay + wire overlay)."""
        sc = self.sc
        w = bpy.data.objects.get('QAWireObj')
        if mode == 'wire':
            w = self.wire_for(objs, thick)
        elif w:
            w.hide_render = True
        if mode == 'tex':
            sc.render.engine = 'BLENDER_EEVEE'
            sc.eevee.taa_render_samples = 24
        else:
            sc.render.engine = 'BLENDER_WORKBENCH'
            sh = sc.display.shading
            sh.light = 'STUDIO'; sh.color_type = 'OBJECT'
            sh.show_cavity = True; sh.cavity_type = 'BOTH'; sh.show_shadows = False
            sh.show_specular_highlight = True
            sh.background_type = 'VIEWPORT'; sh.background_color = (0.32, 0.34, 0.38)
            for ob in objs:
                if ob.name != 'QAWireObj' and ob.color[:] == (1.0, 1.0, 1.0, 1.0):
                    ob.color = clay
        p = os.path.join(self.tmp, 'r%04d.png' % self.n); self.n += 1
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        if mode == 'wire' and w:
            bpy.data.objects.remove(w)
        return load_png(p)


def load_png(p):
    im = bpy.data.images.load(p)
    a = np.array(im.pixels[:], np.float32).reshape(im.size[1], im.size[0], 4)[::-1]
    bpy.data.images.remove(im)
    return a


def save_png(a, path):
    h, w = a.shape[:2]
    im = bpy.data.images.new('qa_out', w, h, alpha=True)
    im.pixels = np.ascontiguousarray(a[::-1]).ravel()
    im.filepath_raw = path; im.file_format = 'PNG'; im.save()
    bpy.data.images.remove(im)


# ------------------------------------------------------------------ labels and tiling
_FONT = {
    'A': '01110100011000111111100011000110001', 'B': '11110100011000111110100011000111110',
    'C': '01110100011000010000100001000101110', 'D': '11100100101000110001100011001011100',
    'E': '11111100001000011110100001000011111', 'F': '11111100001000011110100001000010000',
    'G': '01110100011000010111100011000101111', 'H': '10001100011000111111100011000110001',
    'I': '01110001000010000100001000010001110', 'J': '00111000100001000010000101001001100',
    'K': '10001100101010011000101001001010001', 'L': '10000100001000010000100001000011111',
    'M': '10001110111010110101100011000110001', 'N': '10001100011100110101100111000110001',
    'O': '01110100011000110001100011000101110', 'P': '11110100011000111110100001000010000',
    'Q': '01110100011000110001101011001001101', 'R': '11110100011000111110101001001010001',
    'S': '01111100001000001110000010000111110', 'T': '11111001000010000100001000010000100',
    'U': '10001100011000110001100011000101110', 'V': '10001100011000110001100010101000100',
    'W': '10001100011000110101101011010101010', 'X': '10001100010101000100010101000110001',
    'Y': '10001100010101000100001000010000100', 'Z': '11111000010001000100010001000011111',
    '0': '01110100011001110101110011000101110', '1': '00100011000010000100001000010001110',
    '2': '01110100010000100010001000100011111', '3': '11111000100010000010000011000101110',
    '4': '00010001100101010010111110001000010', '5': '11111100001111000001000011000101110',
    '6': '00110010001000011110100011000101110', '7': '11111000010001000100010000100001000',
    '8': '01110100011000101110100011000101110', '9': '01110100011000101111000010001001100',
    ' ': '0' * 35, '.': '00000000000000000000000000110001100', '-': '00000000000000011111000000000000000',
    '+': '00000001000010011111001000010000000', '=': '00000000001111100000111110000000000',
    '(': '00010001000100001000010000010000010', ')': '01000001000001000010000100010001000',
    '/': '00001000010001000100010001000010000', ':': '00000011000110000000011000110000000',
    ',': '00000000000000000000001100010001000', '%': '11001110010001000100010001001110011',
    '_': '00000000000000000000000000000011111', '>': '10000010000010000010001000100010000',
    '<': '00001000100010001000001000001000001', "'": '00100001000100000000000000000000000',
}


def draw_text(img, text, x, y, scale=3, color=(1, 1, 1, 1), bg=(0, 0, 0, 0.55)):
    text = text.upper()
    w = len(text) * 6 * scale + 2 * scale; h = 9 * scale
    H, Wd = img.shape[:2]
    x1 = min(Wd, x + w); y1 = min(H, y + h)
    region = img[y:y1, x:x1]
    region[..., :3] = region[..., :3] * (1 - bg[3]) + np.array(bg[:3]) * bg[3]
    cx = x + scale
    for ch in text:
        g = _FONT.get(ch, _FONT[' '])
        for r in range(7):
            for c in range(5):
                if g[r * 5 + c] == '1':
                    yy = y + scale + r * scale; xx = cx + c * scale
                    img[yy:yy + scale, xx:xx + scale] = color
        cx += 6 * scale
    return img


def grid(rows, labels=None, title=None, pad=6):
    """rows: list of lists of HxWx4 images. Returns one sheet."""
    hs = [max(im.shape[0] for im in r) for r in rows]
    ws = [sum(im.shape[1] for im in r) + pad * (len(r) - 1) for r in rows]
    top = 40 if title else 0
    H = sum(hs) + pad * (len(rows) - 1) + top; W = max(ws)
    sheet = np.zeros((H, W, 4), np.float32); sheet[..., 3] = 1; sheet[..., :3] = 0.12
    y = top
    for ri, r in enumerate(rows):
        x = 0
        for ci, im in enumerate(r):
            sheet[y:y + im.shape[0], x:x + im.shape[1]] = im
            if labels and labels[ri] and ci < len(labels[ri]) and labels[ri][ci]:
                draw_text(sheet, labels[ri][ci], x + 8, y + 8, scale=3)
            x += im.shape[1] + pad
        y += hs[ri] + pad
    if title:
        draw_text(sheet, title, 8, 6, scale=4, bg=(0, 0, 0, 0))
    return sheet


# ------------------------------------------------------------------ objects from arrays
def mesh_object(name, V, faces, uv=None, col=None, material=None, color=(1, 1, 1, 1)):
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old)
    me = bpy.data.meshes.new(name)
    Vb = to_blender(V)
    me.from_pydata(Vb.tolist(), [], [list(map(int, f)) for f in faces])
    if uv is not None:
        lay = me.uv_layers.new(name='UVMap')
        loops = np.array([li for f in faces for li in f])
        uvf = np.asarray(uv, float)[loops]
        uvf = np.stack([uvf[:, 0], 1 - uvf[:, 1]], 1)
        lay.data.foreach_set('uv', uvf.ravel())
    if col is not None:
        ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
        c4 = np.ones((len(V), 4)); c4[:, :3] = np.asarray(col)[:, :3]
        ca.data.foreach_set('color', c4.ravel())
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    if material:
        me.materials.append(material)
    ob.color = color
    return ob
