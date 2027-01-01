"""End-to-end, including detection on the generated MP4. Run as python -m demo.run."""
import argparse
from pathlib import Path
from studio.__main__ import blender, convert
from .dancer import make


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('out',type=Path)
    cli.add_argument('--all-inputs',action='store_true')
    cli.add_argument('--skip-render',action='store_true')
    args = cli.parse_args()
    base = args.out.expanduser().absolute()
    base.mkdir(exist_ok=False,parents=True)
    make(base/'step.mp4')
    blender('demo/rig.py',base)
    for ext in (('glb','blend','fbx') if args.all_inputs else ('glb',)):
        out = base/ext
        stats = convert(base/'step.mp4',base/('pulse.'+ext),out,fps=24,
                        preview=ext=='glb' and not args.skip_render)
        if stats['frames']!=144 or stats['detected']<135:
            raise RuntimeError("Unexpected tracking result on the demo")
        print('Verified',out)


if __name__=='__main__':
    main()
