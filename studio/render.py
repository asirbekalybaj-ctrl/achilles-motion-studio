"""Light a temporary copy of dance.blend for a contact sheet or silent comparison."""
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

if not bpy.app.background:
    raise RuntimeError("Run as a separate background process")
args = sys.argv[sys.argv.index('--')+1:]
root = Path(args[0]).resolve()
step = int(args[1])
frames = root/'frames'
frames.mkdir(exist_ok=True)
first, last = map(int,args[3:5])
bpy.ops.wm.open_mainfile(filepath=str(root/'dance.blend'),load_ui=False,use_scripts=False)
scene = bpy.context.scene
points = np.load(root/'target.npz')['points'][:,[0,11,12,13,14,15,16,23,24,25,26,27,28,31,32]]
lo = points.min(axis=(0,1))
hi = points.max(axis=(0,1))
height = float(hi[2]-lo[2])
width = float(hi[0]-lo[0])
target = Vector(((hi[0]+lo[0])/2,points[:,:,1].mean(),lo[2]+.535*height))
bpy.ops.object.camera_add(location=target+Vector((0,-4,.28))*height)
camera = scene.camera = bpy.context.object
camera.data.type = 'ORTHO'
camera.data.ortho_scale = max(1.34*height, width+.33*height)
camera.data.clip_start = height*.01
camera.data.clip_end = height*12
camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
for pos,energy,size,color in [((-2,-2.5,3),235,2,(1,.89,.76)),
                              ((2,-1,.85),105,1.9,(.67,.85,1)),
                              ((.8,1.3,1.4),165,1.2,(.76,1,1))]:
    bpy.ops.object.light_add(type='AREA',location=target+Vector(pos)*height)
    ob = bpy.context.object
    ob.data.color = color
    ob.data.energy = energy*height**2
    ob.data.shape = 'DISK'
    ob.data.size = size*height
    ob.rotation_euler = (target-ob.location).to_track_quat('-Z','Y').to_euler()
scene.world = bpy.data.worlds.new('Studio sky')
scene.world.color = (.52,.56,.63)
scene.render.engine = 'CYCLES'
scene.cycles.samples = int(args[2])
scene.cycles.max_bounces = 2
scene.cycles.use_denoising = True
scene.render.use_persistent_data = True
scene.render.film_transparent = True
scene.render.resolution_x = scene.render.resolution_y = 456
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.filepath = str(frames/'pose_####')
scene.frame_step = step
scene.frame_start,scene.frame_end = first,last
scene.render.use_compositing = False
scene.render.use_sequencer = False
for im in bpy.data.images:
    if im.source == 'FILE' and max(im.size)>2048:
        scale = 2048/max(im.size)
        im.scale(*(int(v*scale) for v in im.size))
bpy.ops.render.render(animation=True)
