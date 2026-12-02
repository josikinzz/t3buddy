"""Rebuild and rig T3boii from the untouched source GLB.

Run headless:
    /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
        --python scripts/build_t3boii.py -- [--src PATH] [--out DIR] [--no-qa] [--no-renders]

Writes DIR/T3-rigged.glb, DIR/t3boii.blend and DIR/qa/ (qa.json and the QA sheets). A failed QA
gate (qa.json `gates_2d_failed`) raises after everything is written; add Blender's
`--python-exit-code 1` before `--python` so that failure is a non-zero exit.
DIR defaults to .scratch/t3boii-rebuild. The geometry and the GLB are pure numpy
(scripts/t3boii_build/), so `python3 scripts/build_t3boii.py --no-qa` also works outside Blender.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.path.join(ROOT, '.scratch/t3boii-source/T3-rigged.glb'))
    ap.add_argument('--out', default=os.path.join(ROOT, '.scratch/t3boii-rebuild'))
    ap.add_argument('--no-qa', action='store_true')
    ap.add_argument('--no-renders', action='store_true')
    ap.add_argument('--only', default='', help='comma list of QA sheets to render')
    a = ap.parse_args(argv)
    from t3boii_build import build
    m = build.build(a.src)
    os.makedirs(a.out, exist_ok=True)
    glb = os.path.join(a.out, 'T3-rigged.glb')
    build.export(m, glb)
    try:
        import bpy  # noqa: F401
    except ImportError:
        return
    from t3boii_build import blend_qa
    blend_qa.run(m, glb, os.path.join(a.out, 't3boii.blend'), os.path.join(a.out, 'qa'),
                 qa=not a.no_qa, renders=not a.no_renders, only=[s for s in a.only.split(',') if s])


if __name__ == '__main__':
    # under Blender, sys.argv holds Blender's own flags; ours follow '--' (none without it)
    try:
        import bpy  # noqa: F401
        in_blender = True
    except ImportError:
        in_blender = False
    if '--' in sys.argv:
        argv = sys.argv[sys.argv.index('--') + 1:]
    else:
        argv = [] if in_blender else sys.argv[1:]
    main(argv)
