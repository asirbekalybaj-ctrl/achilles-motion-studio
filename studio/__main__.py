"""CLI and application entry point."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[1]


def blender(tool, *args, binary=None):
    mac = Path('/Applications/Blender.app/Contents/MacOS/Blender')
    exe = binary or os.getenv('BLENDER') or shutil.which('blender') or mac
    if not shutil.which(str(exe)):
        raise FileNotFoundError('Set BLENDER to the Blender 5.3 executable')
    sp.run([str(exe),'-b','--factory-startup','--disable-autoexec','--python-exit-code','1',
            '-P',str(ROOT/tool),'--',*map(str,args)], check=True)


def convert(video, model, out, *, fps=30, smooth=.038, crop=None, mapping=None,
            preview=False, binary=None, progress=print):
    from .capture import capture
    from .metrics import analyze
    video, model = (Path(f).expanduser().resolve(strict=True) for f in (video,model))
    out = Path(out).expanduser().absolute()
    if video.suffix.lower()!='.mp4' or model.suffix.lower() not in ('.glb','.fbx','.blend'):
        raise ValueError('Supply one MP4 and a trusted GLB, FBX or .blend file')
    if mapping:
        mapping = Path(mapping).expanduser().resolve(strict=True)
    out.mkdir(parents=True,exist_ok=False)
    progress('Reading source timestamps')
    stats = capture(video,out,fps=fps,seconds=smooth,crop=crop,progress=progress)
    progress('Solving motion and baking keyframes')
    blender('studio/retarget.py','--model',model,'--motion',out/'motion.npz','--out',out,
            *(['--map',mapping] if mapping else []), binary=binary)
    progress('Reopening Blender and GLB files')
    blender('studio/verify.py',out,*([mapping] if mapping else []),binary=binary)
    analyze(out)
    if preview:
        from .preview import compose
        progress('Rendering the silent comparison')
        # Bound texture lifetimes and renderer memory on long timelines.
        for start in range(1,stats['frames']+1,80):
            last = min(start+79,stats['frames'])
            progress(f"Rendering frames {start}–{last}")
            blender('studio/render.py',out,1,5,start,last,binary=binary)
        compose(video,out)
    progress('Verified both animations')
    return stats


def main():
    parser = argparse.ArgumentParser(prog='python -m studio')
    cmds = parser.add_subparsers(dest='command',required=True)
    p = cmds.add_parser('convert',help='Track one MP4 and animate a skinned character')
    for key in ('video','model','out'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--fps',type=int,choices=range(1,61),metavar='1..60',default=30)
    p.add_argument('--smooth',type=float,default=.038,help='Gaussian sigma in seconds (0 to .2)')
    p.add_argument('--crop',type=float,nargs=4,metavar=('X','Y','WIDTH','HEIGHT'))
    p.add_argument('--map',dest='mapping',type=Path,help='JSON bone name overrides')
    p.add_argument('--blender',dest='binary')
    p.add_argument('--preview',action='store_true',help='Render a silent split-screen MP4 with Cycles')
    s = cmds.add_parser('serve',help='Launch the local web UI')
    s.add_argument('--port',type=int,default=8756)
    s.add_argument('--runs',type=Path,default=Path('runs'))
    cmd = vars(parser.parse_args())
    try:
        if cmd.pop('command')=='serve':
            from .server import serve
            serve(**cmd)
        else:
            convert(**cmd)
    except (ValueError,OSError,RuntimeError,sp.CalledProcessError) as err:
        sys.exit(f'Could not finish: {err}')


if __name__ == '__main__':
    main()
