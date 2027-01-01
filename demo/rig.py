"""Build the original Pulse robot in an isolated Blender background process."""
import sys
from pathlib import Path
import bpy
from mathutils import Vector

if not bpy.app.background:
    raise RuntimeError("Run in a separate Blender process with -b")
dst = Path(sys.argv[sys.argv.index('--')+1]).resolve()
dst.mkdir(parents=True, exist_ok=True)
if any((dst/f"pulse.{ext}").exists() for ext in ('blend','fbx','glb')):
    raise FileExistsError("Use a new folder for the character")
bpy.ops.wm.read_factory_settings(use_empty=True)
ctx = bpy.context
rig = bpy.data.objects.new('Pulse', bpy.data.armatures.new('Pulse skeleton'))
ctx.collection.objects.link(rig)
ctx.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')


def bone(role, a, b, parent=None):
    bones = rig.data.edit_bones
    item = bones.new(role)
    item.head, item.tail = a, b
    if parent:
        item.parent = bones[parent]


last = None
for role, lo, hi in [('Hips',.96,1.04), ('Spine',1.04,1.18), ('Spine1',1.18,1.32),
                     ('Spine2',1.32,1.51), ('Neck',1.51,1.59), ('Head',1.59,1.91)]:
    bone(role,(0,0,lo),(0,0,hi),last)
    last = role
sides = [('Left',1), ('Right',-1)]
for side,s in sides:
    a,b,c = (.229*s,0,1.45), (.456*s,0,1.225), (.661*s,-.035,1.024)
    hip,knee,ankle = (.12*s,0,.96), (.12*s,-.032,.528), (.12*s,0,.102)
    toe = (.12*s,-.145,.044)
    bone(side+'Shoulder',(0,0,1.44),a,'Spine2')
    bone(side+'Arm',a,b,side+'Shoulder')
    bone(side+'ForeArm',b,c,side+'Arm')
    bone(side+'Hand',c,(.741*s,-.048,.944),side+'ForeArm')
    bone(side+'UpLeg',hip,knee,'Hips')
    bone(side+'Leg',knee,ankle,side+'UpLeg')
    bone(side+'Foot',ankle,toe,side+'Leg')
    bone(side+'ToeBase',toe,(.12*s,-.213,.034),side+'Foot')
bpy.ops.object.mode_set(mode='OBJECT')


def material(name,color,metallic=.16,light=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color,1)
    m.use_nodes = True
    p = m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (*color,1)
    p.inputs['Roughness'].default_value = .35
    p.inputs['Metallic'].default_value = metallic
    if light:
        p.inputs['Emission Color'].default_value = (*color,1)
        p.inputs['Emission Strength'].default_value = light
    return m


shell = material('Porcelain',(.78,.89,.92))
suit = material('Deep ocean',(.017,.046,.086),.4)
glass = material('Visor',(.004,.012,.034),.28)
trim = material('Tangerine',(1.,.181,.027))
aqua = material('Signal',(.026,.89,.87),.1,2.1)
parts = []


def part(role,center,radii,mat,axis=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=14,location=center)
    ob = ctx.object
    ob.scale = radii
    if axis is not None:
        ob.rotation_euler = axis.to_track_quat('Z','Y').to_euler()
    ob.data.materials.append(mat)
    for f in ob.data.polygons:
        f.use_smooth = True
    ob.vertex_groups.new(name=role).add(list(range(len(ob.data.vertices))),1.,'REPLACE')
    parts.append(ob)


def link(role,t,r,l,mat):
    joint = rig.data.bones[role]
    v = joint.tail_local-joint.head_local
    part(role,joint.head_local+t*v,(r,r,l*v.length),mat,v)


part('Hips',(0,0,.97),(.194,.134,.128),suit)
part('Spine',(0,0,1.08),(.153,.122,.14),trim)
part('Spine1',(0,0,1.21),(.166,.126,.184),suit)
part('Spine2',(0,0,1.357),(.227,.151,.184),shell)
part('Spine2',(0,-.139,1.38),(.087,.024,.065),suit)
part('Spine2',(0,-.161,1.38),(.046,.012,.034),aqua)
link('Neck',.48,.083,1.12,suit)
part('Head',(0,0,1.733),(.205,.179,.178),shell)
part('Head',(0,-.112,1.733),(.188,.099,.123),glass)
for side,s in sides:
    part('Head',(.071*s,-.206,1.745),(.018,.012,.04),aqua)
    part('Head',(.197*s,0,1.722),(.035,.076,.083),trim)
    part('Head',(.220*s,0,1.722),(.017,.05,.055),suit)
    for role,rad in [('Arm',.091),('ForeArm',.069),('Hand',.055),('UpLeg',.08),
                     ('Leg',.084),('Foot',.068)]:
        part(side+role,rig.data.bones[side+role].head_local,(rad,)*3,suit)
    for role,t,r,l,m in [
        ('Arm',.49,.066,.45,shell),('Arm',.15,.095,.33,trim),
        ('ForeArm',.47,.081,.47,shell),('ForeArm',.8,.066,.15,trim),
        ('Hand',.58,.069,.78,suit),('UpLeg',.49,.097,.5,shell),
        ('Leg',.52,.092,.48,shell),('Leg',.76,.085,.14,trim)]:
        link(side+role,t,r,l,m)
    part(side+'Hand',(.682*s,-.099,.97),(.041,.032,.054),trim)
    part(side+'Foot',(.12*s,-.062,.081),(.097,.165,.078),trim)
    part(side+'Foot',(.12*s,-.062,.036),(.101,.168,.036),suit)
bpy.ops.object.select_all(action='DESELECT')
for ob in parts:
    ob.select_set(True)
ctx.view_layer.objects.active = parts[0]
bpy.ops.object.join()
mesh = ctx.object
mesh.name = 'Pulse shell'
bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
mesh.parent = rig
mesh.modifiers.new('Skin','ARMATURE').object = rig
ctx.preferences.filepaths.file_preview_type = 'NONE'
bpy.ops.wm.save_as_mainfile(filepath=str(dst/'pulse.blend'))
bpy.ops.export_scene.gltf(filepath=str(dst/'pulse.glb'),export_animations=False)
bpy.ops.export_scene.fbx(filepath=str(dst/'pulse.fbx'),add_leaf_bones=False,bake_anim=False)
