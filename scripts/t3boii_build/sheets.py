"""QA render sheets (RIG_CONTRACT §6.1 renders plus the Stage 2 inspection sheets)."""
import os

import bpy
import numpy as np

from . import render as RD
from .blend_qa import QA_ARM_POSES, arm_dir, arm_intent, hand_sign, qa_arm_kw
from .build import SIDES, log
from .geom import unit

Y = np.array([0, 1.0, 0])


def _visible(objs, which):
    new = [objs['body'], objs['lids']['L'], objs['lids']['R']]
    for o in new:
        o.hide_render = which != 'new'
    for o in objs['src']:
        o.hide_render = which != 'src'
    return new if which == 'new' else objs['src']


def render_sheets(m, poser, objs, qa_dir, only=()):
    st = RD.Studio(700)
    sheets = {'qa_compare_idle': compare_idle, 'qa_bind_apose': bind_apose, 'qa_arms_extreme': arms_extreme,
              'qa_hands': hands, 'qa_feet': feet, 'qa_hips': hips, 'qa_mouth': mouth, 'qa_twist': twist}
    want = {('qa_' + o) if not o.startswith('qa_') else o for o in only}
    unknown = want - set(sheets)
    if unknown:
        raise SystemExit('unknown QA sheet(s): %s (have %s)' % (', '.join(sorted(unknown)), ', '.join(n[3:] for n in sheets)))
    for name, fn in sheets.items():
        if want and name not in want:
            continue
        img = fn(m, poser, objs, st)
        RD.save_png(img, os.path.join(qa_dir, name + '.png'))
        log('sheet', name, img.shape[1], 'x', img.shape[0])


def shot(st, objs, which, mode, target, direction, scale, res=None, up=(0, 1, 0), dist=6.0, clip=0.001, thick=0.0006):
    if res:
        st.sc.render.resolution_x = st.sc.render.resolution_y = res
    obs = _visible(objs, which)
    st.aim(target, direction, scale=scale, up=up, dist=dist, clip=clip)
    return st.render(mode, obs, thick=thick)


def silhouette(st, objs, which, target, direction, scale):
    st.sc.render.film_transparent = True
    im = shot(st, objs, which, 'clay', target, direction, scale)
    st.sc.render.film_transparent = False
    return im[..., 3]


def overlay(a_src, a_new):
    img = np.zeros(a_src.shape + (4,), np.float32)
    img[..., 0] = 0.12 + 0.85 * a_src
    img[..., 1] = 0.12 + 0.75 * a_new
    img[..., 2] = 0.14 + 0.80 * a_new
    img[..., 3] = 1
    return img


def idle_pose(poser):
    return poser.finish(poser.base())


# ----------------------------------------------------------------------------- sheets
def compare_idle(m, poser, objs, st):
    poser.apply(objs, idle_pose(poser))
    rows = []; labels = []
    st.sc.render.resolution_x = st.sc.render.resolution_y = 640
    T = (0, 0.85, 0)
    r = []; lb = []
    for dname, d in (('FRONT', (0, 0, 1)), ('SIDE', (1, 0, 0))):
        a = shot(st, objs, 'src', 'tex', T, d, 1.95); b = shot(st, objs, 'new', 'tex', T, d, 1.95)
        sa = silhouette(st, objs, 'src', T, d, 1.95); sb = silhouette(st, objs, 'new', T, d, 1.95)
        diff = np.abs(sa - sb) > 0.5
        r += [a, b, overlay(sa, sb)]
        lb += ['SRC ' + dname, 'REBUILT IDLEREST ' + dname, 'OVERLAY %s: RED SRC ONLY, CYAN NEW ONLY (%d PX)' % (dname, int(diff.sum()))]
    rows.append(r); labels.append(lb)
    r = []; lb = []
    st.sc.render.resolution_x = st.sc.render.resolution_y = 640
    for nm, tgt, d, sc in (('FACE', (0, 1.08, 0.5), (0, 0, 1), 0.95), ('HAND L', (0.605, 0.345, 0.075), (0, 0, 1), 0.27),
                           ('HAND L OUT', (0.605, 0.345, 0.075), (1, 0, 0), 0.27)):
        r += [shot(st, objs, 'src', 'tex', tgt, d, sc), shot(st, objs, 'new', 'tex', tgt, d, sc)]
        lb += ['SRC ' + nm, 'NEW ' + nm]
    rows.append(r); labels.append(lb)
    r = []; lb = []
    for nm, tgt, d, sc in (('FOOT L OUT', (0.22, 0.07, 0.05), (1, 0, 0), 0.34), ('FOOT L FRONT', (0.22, 0.07, 0.05), (0.35, 0.25, 1), 0.34),
                           ('SHOULDER L', (0.6, 0.78, 0.0), (0.6, 0, 0.8), 0.6)):
        r += [shot(st, objs, 'src', 'tex', tgt, d, sc), shot(st, objs, 'new', 'tex', tgt, d, sc)]
        lb += ['SRC ' + nm, 'NEW ' + nm]
    rows.append(r); labels.append(lb)
    return RD.grid(rows, labels, 'IDLEREST + ARMDOWN = 1 VS SOURCE')


def bind_apose(m, poser, objs, st):
    p = dict(local={}, keys={}, lids={})
    poser.apply(objs, p)
    st.sc.render.resolution_x = st.sc.render.resolution_y = 700
    T = (0, 0.85, 0)
    rows = [[shot(st, objs, 'new', 'clay', T, (0, 0, 1), 2.3), shot(st, objs, 'new', 'clay', T, (1, 0, 0), 2.3),
             shot(st, objs, 'new', 'clay', T, (0, 0, -1), 2.3), shot(st, objs, 'new', 'wire', T, (0, 0, 1), 2.3, thick=0.0008)]]
    labels = [['BIND FRONT', 'BIND SIDE', 'BIND BACK', 'BIND WIRE']]
    J = m.sk.head['UpperArm_L']; H = m.sk.head['Thigh_L']
    rows.append([shot(st, objs, 'new', 'wire', J, (0.25, 0.1, 1), 0.62, thick=0.0005),
                 shot(st, objs, 'new', 'wire', J, (1, -0.2, 0.15), 0.62, thick=0.0005),
                 shot(st, objs, 'new', 'wire', J + np.array([-0.05, -0.05, 0]), (0.35, -0.75, 0.4), 0.62, thick=0.0005),
                 shot(st, objs, 'new', 'wire', H + np.array([0.0, -0.08, 0]), (0.5, -0.6, 0.6), 0.55, thick=0.0005)])
    labels.append(['SHOULDER L FRONT', 'SHOULDER L SIDE', 'ARMPIT L FROM BELOW', 'HIP L FROM BELOW'])
    W = m.sk.head['Hand_L']; A = m.sk.head['Foot_L']
    rows.append([shot(st, objs, 'new', 'wire', m.sk.head['Forearm_L'], (0, 0, 1), 0.45, thick=0.0004),
                 shot(st, objs, 'new', 'wire', W + np.array([0.04, -0.05, 0]), (0, 0, 1), 0.26, thick=0.00025),
                 shot(st, objs, 'new', 'wire', W + np.array([0.04, -0.05, 0]), (0.2, -0.3, -1), 0.26, thick=0.00025),
                 shot(st, objs, 'new', 'wire', A + np.array([0.01, -0.03, 0.05]), (1, 0.4, 0.5), 0.32, thick=0.0003)])
    labels.append(['ELBOW L', 'HAND L', 'HAND L PALM', 'FOOT L'])
    return RD.grid(rows, labels, 'BIND (A-POSE 50 DEG): COLLAR LOOPS AND LIMB TOPOLOGY')


def arm_pose(poser, **kw):
    p = poser.base()
    for S in 'LR':
        dkw = {}
        if 'e' in kw:
            dkw['e'] = kw['e']
        if 'vec' in kw:
            dkw['vec'] = kw['vec'](S)
        if 'f' in kw:
            dkw['f'] = kw['f']
        poser.arm(p, S, direction=arm_dir(S, **dkw) if dkw else None, elbow=kw.get('elbow', 0), twist=kw.get('twist', 0),
                  pron=kw.get('pron', 0), wrist=kw.get('wrist', 0))
    return poser.finish(p)


def named_pose(poser, name):
    p = poser.base()
    for S in 'LR':
        kw = qa_arm_kw(name, S)
        dkw = {k: kw[k] for k in ('e', 'f', 'vec') if k in kw}
        poser.arm(p, S, direction=arm_dir(S, **dkw), elbow=kw.get('elbow', 0), twist=kw.get('twist', 0),
                  pron=kw.get('pron', 0), wrist=kw.get('wrist', 0))
    return poser.finish(p)


ARM_SHEET = (('OVERHEAD, ASKED 165', 'OVERHEAD'), ('UP, ASKED 143', 'UP'), ('T-POSE 90', 'TPOSE'),
             ('FORWARD: ARMS AHEAD', 'FORWARD'), ('HUG: HANDS ON BELLY', 'HUG'),
             ('IDLEREST (ARMDOWN)', None))


def arms_extreme(m, poser, objs, st):
    rows = []; labels = []
    st.sc.render.resolution_x = st.sc.render.resolution_y = 520
    for name, key in ARM_SHEET:
        p = named_pose(poser, key) if key else idle_pose(poser)
        poser.apply(objs, p)
        Wp = poser.sk.pose_world(p['local'])
        J = Wp['UpperArm_L'][:3, 3]
        k = p['keys']
        it = arm_intent(m, Wp, 'L')
        keys = 'S%.2f U%.2f H%.2f R%.2f F%.2f D%.2f' % tuple(k[n + '_L'] for n in ('ArmSide', 'ArmUp', 'ArmHigh', 'ArmRaise', 'ArmFwd', 'ArmDown'))
        r = [shot(st, objs, 'new', 'tex', (0, 0.95, 0.1), (0, 0, 1), 2.6),
             shot(st, objs, 'new', 'clay', (0, 0.95, 0.1), (1, 0, 0), 2.6),
             shot(st, objs, 'new', 'clay', (0, 0.9, 0.1), (0, 1, 0.0001), 2.6, up=(0, 0, -1)),
             shot(st, objs, 'new', 'wire', J, (0.3, 0.05, 1), 0.6, thick=0.0005),
             shot(st, objs, 'new', 'clay', J, (0.9, -0.35, -0.25), 0.6),
             shot(st, objs, 'new', 'clay', J, (0.6, 0.8, 0.2), 0.6)]
        rows.append(r); labels.append([name, 'SIDE: L ARM REAL %.0f DEG' % it['elev_deg'], 'TOP: L FINGERTIP Y %.2f' % it['fingertip'][1],
                                       'L WIRE ' + keys, 'ARMPIT L FROM BEHIND-BELOW', 'SHOULDER L FROM ABOVE'])
    return RD.grid(rows, labels, 'ARMS: OVERHEAD, UP, T, FORWARD, HUG, DOWN (SHRUG, COLLISION AND CORRECTIVES DRIVEN)')


def hand_views(poser, objs, st, p, S='L'):
    Wp = poser.sk.pose_world(p['local'])
    W = Wp['Hand_' + S][:3, 3]; mc = Wp['Hand_' + S] @ np.array([0, poser.sk.length('Hand_' + S), 0, 1])
    c = 0.5 * (W + mc[:3]) + (mc[:3] - W) * 0.5
    s = 1 if S == 'L' else -1
    return [shot(st, objs, 'new', 'tex', c, (0, 0, 1), 0.24),
            shot(st, objs, 'new', 'wire', c, (s, 0, 0), 0.24, thick=0.0002),
            shot(st, objs, 'new', 'clay', c, (-s, 0, 0), 0.24, dist=0.16),
            shot(st, objs, 'new', 'clay', c, (0.3 * s, -1, 0.4), 0.24, up=(0, 0, 1), dist=0.35)]


def hands(m, poser, objs, st):
    st.sc.render.resolution_x = st.sc.render.resolution_y = 520
    rows = []; labels = []
    cases = [('RELAXED REST (C=0)', dict(c=0.0)), ('FIST (C=1)', dict(c=1.0)), ('WIDE SPLAY (C=-0.25 W=1)', dict(c=-0.25, w=1.0)),
             ('PEACE (THUMB OVER RING + PINKY)', dict(per=hand_sign('PEACE'))),
             ('POINT (THUMB OVER CURLED FINGERS)', dict(per=hand_sign('POINT')))]
    for name, kw in cases:
        p = poser.base()
        for S in 'LR':
            poser.hand(p, S, **kw)
        p = poser.finish(p)
        poser.apply(objs, p)
        rows.append(hand_views(poser, objs, st, p))
        labels.append([name + ' FRONT', 'BACK OF HAND', 'PALM SIDE', 'FROM BELOW'])
    # the source hand for reference
    p = idle_pose(poser); poser.apply(objs, p)
    c = (0.60, 0.33, 0.07)
    rows.append([shot(st, objs, 'src', 'tex', c, (0, 0, 1), 0.24), shot(st, objs, 'src', 'wire', c, (1, 0, 0), 0.24, thick=0.0002),
                 shot(st, objs, 'src', 'clay', c, (-1, 0, 0), 0.24, dist=0.16), shot(st, objs, 'src', 'clay', c, (0.3, -1, 0.4), 0.24, up=(0, 0, 1), dist=0.35)])
    labels.append(['SOURCE HAND FRONT', 'SOURCE BACK', 'SOURCE PALM', 'SOURCE BELOW'])
    return RD.grid(rows, labels, 'HANDS (LEFT): FIVE ARTICULATED DIGITS')


def feet(m, poser, objs, st):
    st.sc.render.resolution_x = st.sc.render.resolution_y = 520
    rows = []; labels = []
    cases = [('FLAT REST', dict()), ('TIPTOE', dict(ankle=0.25, ball=-0.6, tc=-0.5)), ('TOES CURLED', dict(tc=1.0)),
             ('TOES SPLAYED + LIFTED', dict(tc=-0.5, ts=1.0))]
    for name, kw in cases:
        p = poser.base()
        for S in 'LR':
            poser.foot(p, S, **kw)
        p = poser.finish(p)
        poser.apply(objs, p)
        c = np.array([0.225, 0.05, 0.06])
        rows.append([shot(st, objs, 'new', 'tex', c, (1, 0, 0), 0.32),
                     shot(st, objs, 'new', 'wire', c, (0.45, 0.35, 1), 0.32, thick=0.0003),
                     shot(st, objs, 'new', 'clay', c, (0, 1, 0), 0.32, up=(0, 0, -1), dist=0.2),
                     shot(st, objs, 'new', 'clay', c, (-1, 0.1, 0.2), 0.32, dist=0.18)])
        labels.append([name + ' OUTER', 'FRONT 3/4 WIRE', 'TOP', 'INNER'])
    p = idle_pose(poser); poser.apply(objs, p)
    c = np.array([0.225, 0.05, 0.06])
    rows.append([shot(st, objs, 'src', 'tex', c, (1, 0, 0), 0.32), shot(st, objs, 'src', 'wire', c, (0.45, 0.35, 1), 0.32, thick=0.0003),
                 shot(st, objs, 'src', 'clay', c, (0, 1, 0), 0.32, up=(0, 0, -1), dist=0.2), shot(st, objs, 'src', 'clay', c, (-1, 0.1, 0.2), 0.32, dist=0.18)])
    labels.append(['SOURCE OUTER', 'SOURCE FRONT 3/4', 'SOURCE TOP', 'SOURCE INNER'])
    # Stage 5: each foot beside SRC's at rest, from its outer side and from the front 3/4 (the
    # instep and the front of the ankle, where the rebuild used to dip and waist)
    for S, s in SIDES:
        c = np.array([0.225 * s, 0.09, 0.04])
        side = (s, 0, 0); q34 = (0.55 * s, 0.25, 1)
        rows.append([shot(st, objs, 'src', 'clay', c, side, 0.34), shot(st, objs, 'new', 'clay', c, side, 0.34),
                     shot(st, objs, 'src', 'clay', c, q34, 0.34), shot(st, objs, 'new', 'clay', c, q34, 0.34)])
        labels.append(['SRC FOOT %s OUT' % S, 'NEW FOOT %s OUT' % S, 'SRC FOOT %s 3/4' % S, 'NEW FOOT %s 3/4' % S])
    return RD.grid(rows, labels, 'FEET: FIVE ARTICULATED TOES (LEFT), AND BOTH FEET AGAINST SRC AT REST')


def hips(m, poser, objs, st):
    """The hip collar (left) through the leg's range, LegHalf and LegFwd driven."""
    st.sc.render.resolution_x = st.sc.render.resolution_y = 520
    rows = []; labels = []
    for name, kw in (('REST', dict()), ('FLEX 1.2 + KNEE 1.6 (Q12)', dict(flex=1.2, knee=1.6)), ('FLEX 0.8', dict(flex=0.8)), ('FLEX 0.6 (LEGHALF)', dict(flex=0.6)),
                     ('ABDUCT 0.5', dict(abduct=0.5)), ('EXTEND 0.5', dict(flex=-0.5))):
        p = poser.base()
        for S in 'LR':
            poser.leg(p, S, **kw)
        p = poser.finish(p)
        poser.apply(objs, p)
        c = np.array([0.20, 0.36, 0.06])
        rows.append([shot(st, objs, 'new', 'clay', c, (1, 0, 0), 0.62),
                     shot(st, objs, 'new', 'wire', c, (0.5, -0.45, 1), 0.5, thick=0.0004),
                     shot(st, objs, 'new', 'clay', c, (0.15, -0.6, 1), 0.5),
                     shot(st, objs, 'new', 'tex', c, (0.7, 0.1, 1), 0.62)])
        labels.append([name + ' SIDE', 'FRONT-BELOW WIRE', 'FRONT-BELOW', 'TEXTURED 3/4'])
    return RD.grid(rows, labels, 'HIPS (LEFT): THE HIP COLLAR, LEGHALF AND LEGFWD DRIVEN')


def mouth(m, poser, objs, st):
    st.sc.render.resolution_x = st.sc.render.resolution_y = 520
    MC = (0.02, 0.765, 0.6)
    rows = []; labels = []
    for name, keys in (('REST', {}), ('MOUTH_OPEN 1', {'Mouth_Open': 1})):
        p = idle_pose(poser); p['keys'].update(keys); poser.apply(objs, p)
        rows.append([shot(st, objs, 'new', 'tex', MC, (0, 0, 1), 0.42), shot(st, objs, 'new', 'tex', MC, (0.6, 0.15, 0.785), 0.42),
                     shot(st, objs, 'new', 'tex', MC, (1, 0, 0), 0.34, dist=0.578, clip=0.5),
                     shot(st, objs, 'new', 'wire', MC, (1, 0, 0), 0.34, dist=0.578, clip=0.5, thick=0.0003)])
        labels.append([name + ' FRONT', name + ' 3/4', name + ' SAGITTAL CUT X=0.022', 'CUT WIRE'])
    r = []; lb = []
    for name in ('Smile', 'Frown', 'Pucker', 'Smirk_L', 'Smirk_R'):
        p = idle_pose(poser); p['keys'][name] = 1.0; poser.apply(objs, p)
        r.append(shot(st, objs, 'new', 'tex', MC, (0, 0, 1), 0.42)); lb.append(name.upper())
    rows.append(r[:4]); labels.append(lb[:4])
    p = idle_pose(poser); p['keys'].update({'Mouth_Open': 1, 'Smile': 1}); poser.apply(objs, p)
    r2 = [r[4], shot(st, objs, 'new', 'tex', MC, (0, 0, 1), 0.42)]
    p = idle_pose(poser); p['keys'].update({'Mouth_Open': 1, 'Pucker': 1}); poser.apply(objs, p)
    r2.append(shot(st, objs, 'new', 'tex', MC, (0, 0, 1), 0.42))
    p = idle_pose(poser); p['keys'].update({'Mouth_Open': 1}); poser.apply(objs, p)
    r2.append(shot(st, objs, 'new', 'tex', MC, (0, 0.05, 1), 0.42, dist=0.6, clip=0.12))
    rows.append(r2); labels.append(['SMIRK_R', 'OPEN + SMILE', 'OPEN + PUCKER', 'OPEN, LIPS CLIPPED: VOID'])
    # the corners close up, 12 cm across: each should close into a soft commissure, void only between the lips
    r3 = []; lb3 = []
    for name, keys, c, d in (('OPEN', {'Mouth_Open': 1}, (0.13, 0.77, 0.58), (0, 0, 1)), ('OPEN', {'Mouth_Open': 1}, (-0.09, 0.77, 0.58), (0, 0, 1)),
                             ('OPEN + SMILE', {'Mouth_Open': 1, 'Smile': 1}, (-0.09, 0.77, 0.58), (0, 0, 1)),
                             ('OPEN + PUCKER', {'Mouth_Open': 1, 'Pucker': 1}, (-0.06, 0.77, 0.58), (0.6, 0.15, 0.785))):
        p = idle_pose(poser); p['keys'].update(keys); poser.apply(objs, p)
        r3.append(shot(st, objs, 'new', 'tex', c, d, 0.12)); lb3.append('%s CORNER %s%s' % (name, '+X' if c[0] > 0 else '-X', ' 3/4' if d[0] else ''))
    rows.append(r3); labels.append(lb3)
    r4 = []
    for name, keys in (('OPEN', {'Mouth_Open': 1}), ('OPEN + SMILE', {'Mouth_Open': 1, 'Smile': 1}), ('OPEN + PUCKER', {'Mouth_Open': 1, 'Pucker': 1}), ('SMILE', {'Smile': 1})):
        p = idle_pose(poser); p['keys'].update(keys); poser.apply(objs, p)
        r4.append(shot(st, objs, 'new', 'tex', MC, (0.6, 0.15, 0.785), 0.42))
    rows.append(r4); labels.append(['OPEN 3/4', 'OPEN + SMILE 3/4', 'OPEN + PUCKER 3/4', 'SMILE 3/4'])
    # Stage 4: the corners at rest, 7 cm across, front and 3/4: the line between the lips dark to
    # its ends, no pale fleck or flap in the pockets (mouth_qa's gate measures the same)
    r5 = []; lb5 = []
    for c, d, lab in (((-0.09, 0.77, 0.58), (0, 0, 1), '-X'), ((0.13, 0.77, 0.58), (0, 0, 1), '+X'),
                      ((-0.09, 0.77, 0.58), (-0.6, 0.15, 0.785), '-X 3/4'), ((0.13, 0.77, 0.58), (0.6, 0.15, 0.785), '+X 3/4')):
        p = idle_pose(poser); poser.apply(objs, p)
        r5.append(shot(st, objs, 'new', 'tex', c, d, 0.07)); lb5.append('REST CORNER ' + lab)
    rows.append(r5); labels.append(lb5)
    return RD.grid(rows, labels, 'MOUTH: SEALED T3_MOUTH_VOID, FACE MORPHS, CORNERS SEALED WHEN OPEN')


def twist(m, poser, objs, st):
    st.sc.render.resolution_x = st.sc.render.resolution_y = 520
    rows = []; labels = []
    for name, kw in (('REST', dict()), ('UPPER ARM TWIST +1.2', dict(twist=1.2)), ('UPPER ARM TWIST -1.2', dict(twist=-1.2)),
                     ('PRONATION +1.4', dict(pron=1.4)), ('SUPINATION -1.4', dict(pron=-1.4))):
        p = arm_pose(poser, e=np.radians(70), **kw)
        poser.apply(objs, p)
        Wp = poser.sk.pose_world(p['local'])
        E = Wp['Forearm_L'][:3, 3]
        rows.append([shot(st, objs, 'new', 'wire', E, (0, 0, 1), 0.62, thick=0.0004),
                     shot(st, objs, 'new', 'clay', E, (0, 0, 1), 0.62),
                     shot(st, objs, 'new', 'clay', E, (0.2, 1, 0.2), 0.62, up=(0, 0, -1)),
                     shot(st, objs, 'new', 'tex', E, (0.5, -0.3, 0.8), 0.62)])
        labels.append([name, 'CLAY FRONT', 'FROM ABOVE', 'TEXTURED 3/4'])
    return RD.grid(rows, labels, 'TWIST: UPPERARMTWIST AND FOREARMTWIST CARRY HALF')
