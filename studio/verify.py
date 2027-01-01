"""Independently reopen both exports and compare the skinned armature with the solve."""
import json
from pathlib import Path
import sys
import bpy
import numpy as np

if not bpy.app.background:
    raise RuntimeError("Run as a separate background process")
sys.path.insert(0,str(Path(__file__).resolve().parent))
import retarget

args = sys.argv[sys.argv.index('--')+1:]
root = Path(args[0]).resolve()
mapping = json.loads(Path(args[1]).read_text()) if len(args)>1 else {}
with np.load(root/'target.npz') as data:
    positions, fps = data['points'], float(data['fps'])
count = len(positions)


def check(ext):
    path = str(root/('dance.'+ext))
    if ext == 'blend':
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
        scene = bpy.context.scene
        assert abs(scene.render.fps/scene.render.fps_base-fps)<.001
        assert (scene.frame_start,scene.frame_end) == (1,count)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.render.fps = round(fps)
        scene.render.fps_base = fps/round(fps) if bpy.app.version[:2] == (5,3) else round(fps)/fps
        bpy.ops.import_scene.gltf(filepath=path,import_pack_images=True)
    rig, = (ob for ob in scene.objects if ob.type=='ARMATURE')
    skins = [ob for ob in scene.objects if ob.type=='MESH' and
             any(m.type=='ARMATURE' and m.object==rig for m in ob.modifiers)]
    if not skins:
        raise RuntimeError("No skinned mesh in "+ext)
    bones = retarget.bone_map(rig, mapping)
    action = rig.animation_data.action
    start, end = action.frame_range
    if abs(end-start-(count-1))>.05:
        raise RuntimeError(f"Wrong animation range in {ext}: {start}, {end} for {count} poses")
    roles = [side+part for part in retarget.LIMBS for side in retarget.SIDES]
    reference = positions[:,[11,12,13,14,15,16,23,24,25,26,27,28]]
    # Compare joint heads in world space so a different bone roll after import is fine.
    got = []
    for i in range(count):
        scene.frame_set(round(start)+i)
        got.append([tuple(rig.matrix_world @ rig.pose.bones[bones[role]].head) for role in roles])
    actual = np.asarray(got)
    error = np.linalg.norm(actual-reference,axis=2)
    unit = np.median(np.linalg.norm(reference[:,0]-reference[:,6],axis=1))
    if not np.isfinite(error).all() or error.max() > unit*.005:
        raise RuntimeError(f"{ext} differs from solve by {error.max():.6f} at {np.unravel_index(error.argmax(),error.shape)}")
    if np.max(np.ptp(actual,axis=0)) < unit*.002:
        raise RuntimeError("Animation appears static")
    return dict(bones=len(rig.data.bones), skinned_meshes=len(skins), frames=count,
                fps=fps, start=start,end=end, max_joint_error_units=float(error.max()))


checks = {ext:check(ext) for ext in ('blend','glb')}
(root/'verified.json').write_text(json.dumps(checks,indent=2)+'\n')
print(json.dumps(checks))
