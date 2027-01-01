"""Bake a smoothed MediaPipe track to an FK character in an isolated Blender process.

points are world metres (+X to the dancer's left, Z up, facing -Y).
--map takes optional overrides from canonical roles to exact target bone names.
Only trusted models should be passed to Blender's importers.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion

SIDES = ("Left", "Right")
LIMBS = ("Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot")
REQUIRED = {"Hips", *(s + role for s in SIDES for role in LIMBS)}
SPINE = ("Spine", "Spine1", "Spine2")
ROLES = REQUIRED | {*SPINE, "Head", "Neck", *(s + r for s in SIDES for r in ("Shoulder", "ToeBase"))}
UP = np.array([0., 0., 1.])
LEFT = np.array([1., 0., 0.])
FRONT = np.array([0., -1., 0.])
I = np.eye(3)


def read_track(path):
    with np.load(path, allow_pickle=False) as data:
        points = data["points"].astype(np.float64)
        contacts = data["contacts"]
        fps = float(data["fps"].item())
        visibility = data["visibility"] if "visibility" in data else None
    if points.ndim != 3 or points.shape[1:] != (33, 3) or len(points) < 2:
        raise ValueError("Expected points of shape [N, 33, 3], at least two frames")
    if contacts.shape != (len(points), 2) or not np.isin(contacts, [0, 1]).all():
        raise ValueError("Expected [N, 2] contact flags in Left, Right order")
    if not np.isfinite(points).all() or not 1 <= fps <= 240:
        raise ValueError("Need finite landmarks and a frame rate in [1, 240]")
    if visibility is not None and visibility.shape == points.shape[:2]:
        # A wrist or elbow behind the torso can be reported on the wrong side
        # of the camera plane. Bridge short confidence holes in chest space.
        for j in (0, 1):
            valid = np.minimum(visibility[:, 13+j], visibility[:, 15+j]) > .3
            for a, b in np.flatnonzero(np.diff(np.r_[False, ~valid, False])).reshape(-1, 2):
                if a and b < len(points) and b-a <= fps*.25:
                    t = np.linspace(0., 1., b-a+2)[1:-1, None]
                    for i in (13, 15, 17, 19, 21):
                        v = points[:, i+j] - points[:, 11+j]
                        points[a:b, i+j] = points[a:b, 11+j] + (1.-t)*v[a-1] + t*v[b]
    return points, contacts.astype(bool), fps


def bone_map(rig, overrides):
    """Match exact names first, then unambiguous namespace/prefix suffixes."""
    if not isinstance(overrides, dict) or set(overrides) - ROLES:
        raise ValueError("Use a JSON object mapping canonical roles (e.g. LeftArm) to bone names")
    if not all(isinstance(v, str) and v for v in overrides.values()):
        raise ValueError("Each mapped bone must have a nonempty name")
    names = rig.data.bones.keys()
    normalized = {n: re.sub("[^a-z0-9]", "", n.lower()) for n in names}
    result = dict(overrides)
    for role in sorted(ROLES - result.keys()):
        matches = [n for n, key in normalized.items() if key.endswith(role.lower())]
        if role in names:
            result[role] = role
        elif len(matches) == 1:
            result[role] = matches[0]
    missing = (REQUIRED - result.keys()) | {r for r, n in result.items() if n not in names}
    if missing:
        raise ValueError(f"Missing/ambiguous roles on {rig.name}: {sorted(missing)}. Supply --map")
    if len(set(result.values())) != len(result):
        raise ValueError("A bone cannot serve multiple roles")
    return result


def import_character(path, overrides):
    # Append only objects into an empty file. Never load the original UI,
    # playback scene, text blocks or render settings into the working scene.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    ext = path.suffix.lower()
    if ext == ".blend":
        with bpy.data.libraries.load(str(path), link=False) as (source, dest):
            dest.objects = source.objects
        for ob in dest.objects:
            if ob:
                scene.collection.objects.link(ob)
    elif ext in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path), use_anim=False)
    else:
        raise ValueError("Expected a .blend, .glb, .gltf or .fbx model")
    rigs = [o for o in scene.objects if o.type == "ARMATURE"]
    if len(rigs) != 1:
        raise ValueError(f"Expected one character armature, found {len(rigs)}")
    rig = rigs[0]
    mapping = bone_map(rig, overrides)
    meshes = [o for o in scene.objects if o.type == "MESH" and (
        o.parent == rig or any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers))]
    keep = {rig, *meshes}
    for ob in list(keep):
        parent = ob.parent
        while parent:
            keep.add(parent)
            parent = parent.parent
    for ob in keep:
        ob.animation_data_clear()
        if ob.data:
            ob.data.animation_data_clear()
        ob.constraints.clear()
        ob.hide_viewport = ob.hide_render = ob.hide_select = False
        ob.hide_set(False)
        if ob.type == "MESH" and (keys := ob.data.shape_keys):
            # Leave static customization alone. Reset animated shapes and
            # the workout rig's expression bank, then bake its shoulder fixes.
            if keys.animation_data or "Axilla | Left" in keys.key_blocks:
                keys.animation_data_clear()
                for key in list(keys.key_blocks)[1:]:
                    key.value = 0.
    rig.data.pose_position = "POSE"
    for pb in rig.pose.bones:
        for constraint in list(pb.constraints):
            pb.constraints.remove(constraint)
        pb.custom_shape = None
        pb.matrix_basis = Matrix.Identity(4)
    for ob in list(scene.objects):
        if ob not in keep:
            bpy.data.objects.remove(ob, do_unlink=True)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.view_layer.update()
    print(f"Rig {rig.name}: {len(rig.data.bones)} bones, {len(meshes)} meshes. Map {mapping}", flush=True)
    return rig, meshes, mapping


def length(v):
    return np.linalg.norm(v, axis=-1)


def unit(v, fallback=UP):
    d = length(v)[..., None]
    return np.where(d > 1e-8, v / np.maximum(d, 1e-8), fallback)


def dot(a, b):
    return np.sum(a * b, axis=-1, keepdims=True)


def project(v, axis):
    return v - dot(v, axis) * axis


def rotate(m, v):
    return (m @ v[..., None])[..., 0]


def inv(m):
    return m.swapaxes(-1, -2)


def frame(x, z):
    z = unit(z)
    y = unit(np.cross(z, x), -FRONT)
    x = unit(np.cross(y, z), LEFT)
    return np.stack((x, np.cross(z, x), z), axis=-1)


def turn(axis, angle):
    """Batched Rodrigues rotations."""
    x, y, z = np.moveaxis(unit(axis), -1, 0)
    zero = np.zeros_like(x)
    k = np.stack((zero, -z, y, z, zero, -x, -y, x, zero), axis=-1).reshape(x.shape + (3, 3))
    a = np.asarray(angle)[..., None, None]
    return I + np.sin(a) * k + (1 - np.cos(a)) * (k @ k)


def swing(a, b, weight=1.):
    a, b = unit(a), unit(b)
    cross = np.cross(a, b)
    return turn(unit(cross, unit(np.cross(a, LEFT), FRONT)),
                np.arctan2(length(cross), dot(a, b)[..., 0]) * weight)


def smooth(v, radius):
    if radius <= 0:
        return v
    x = np.arange(-radius, radius+1)
    w = np.exp(-2 * (x / radius)**2)
    a = np.pad(v, [(radius, radius)] + [(0, 0)] * (v.ndim - 1), mode="edge")
    return sum(k * a[j:j+len(v)] for j, k in enumerate(w / w.sum()))


def stabilize(v, contact, radius):
    """One anchor per stance with eased entry and exit during swing."""
    output = v.copy()
    starts, ends = np.flatnonzero(np.diff(np.r_[False, contact, False])).reshape(-1, 2).T
    for start, end in zip(starts, ends):
        output[start:end] = np.median(v[start:end], axis=0)
    # Interpolate just the correction across short gaps, not the trajectory.
    ends = np.r_[0, ends]
    starts = np.r_[starts, len(v)]
    for a, b in zip(ends, starts):
        if b <= a:
            continue
        dt = np.arange(1, b-a+1)
        for k, dist in ((a-1, dt), (b, b-a+1-dt)):
            if 0 <= k < len(v):
                t = np.maximum(0, 1 - dist / min(radius+1, b-a+1))
                output[a:b] += (t*t*(3-2*t))[:, None] * (output[k]-v[k])
    return output


class Skeleton:
    """World-space rest geometry and rigid deltas. Unmapped bones inherit FK."""

    def __init__(self, rig, meshes, mapping):
        self.rig, self.names = rig, mapping
        world = rig.matrix_world
        self.scale = np.mean(world.to_scale())
        if world.to_3x3().determinant() <= 0 or not np.allclose(world.to_scale(), self.scale, rtol=1e-4):
            raise ValueError("Apply negative/non-uniform armature object scale before retargeting")
        self.bones = {r: rig.data.bones[n] for r, n in mapping.items()}
        self.head = {r: np.array(world @ b.head_local) for r, b in self.bones.items()}
        self.tail = {r: np.array(world @ b.tail_local) for r, b in self.bones.items()}
        self.basis = {r: np.array((world @ b.matrix_local).to_quaternion().to_matrix()) for r, b in self.bones.items()}
        roles = {v: k for k, v in mapping.items()}
        self.parent = {}
        for role, bone in self.bones.items():
            parent = bone.parent
            while parent and parent.name not in roles:
                parent = parent.parent
            self.parent[role] = roles.get(parent.name) if parent else None
            if role != "Hips" and not self.parent[role]:
                raise ValueError(f"{role} must descend from Hips on an FK rig")
        h = self.head
        self.rest = frame(h["LeftUpLeg"] - h["RightUpLeg"], UP)
        self.length = np.mean([length(h[s+"Leg"] - h[s+"UpLeg"]) + length(h[s+"Foot"] - h[s+"Leg"]) for s in SIDES])
        if self.length < 1e-6:
            raise ValueError("Zero-length leg chain")
        self.ground = self.floor(meshes)
        self.rotation, self.origin = {}, {}

    def floor(self, meshes):
        """Use rest mesh near the ankles, ignoring stray scenery."""
        floor = np.inf
        for mesh in meshes:
            co = np.empty(3 * len(mesh.data.vertices), dtype="f")
            mesh.data.vertices.foreach_get("co", co)
            m = np.array(mesh.matrix_world)
            co = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
            for side in SIDES:
                ankle = self.head[side + "Foot"]
                near = length(co - ankle) < self.length * .46
                if near.any():
                    floor = min(floor, co[near, 2].min())
        return floor if np.isfinite(floor) else min(self.tail[s+"Foot"][2] for s in SIDES)

    def start(self, role):
        par = self.parent[role]
        return self.origin[par] + rotate(self.rotation[par], self.head[role] - self.head[par])

    def set(self, role, delta):
        if role in self.names:
            self.rotation[role] = delta
            self.origin[role] = self.start(role)


def two_bone(upper, lower, target, bend):
    """Solve a fixed-length leg with a reliable forward knee pole."""
    d = np.clip(length(target), abs(upper-lower)+1e-6, (upper+lower)*.99999)
    axis = unit(target, -UP)
    axial = (d*d + upper*upper - lower*lower) / (2*d)
    height = np.sqrt(np.maximum(0., upper*upper - axial*axial))
    knee = axial[:, None]*axis + height[:, None]*unit(project(bend, axis), LEFT)
    return knee, axis*d[:, None] - knee


def solve_legs(sk, p, contact, pelvis, root, radius):
    h = sk.head
    n = len(p)
    legs = []
    for j, s in enumerate(SIDES):
        a, b, foot = (s + key for key in ("UpLeg", "Leg", "Foot"))
        upper, lower = h[b]-h[a], h[foot]-h[b]
        u = unit(p[:, 25+j]-p[:, 23+j], -UP)
        v = unit(p[:, 27+j]-p[:, 25+j], -UP)
        base = root + rotate(pelvis, h[a] - h["Hips"])
        fk = base + length(upper)*u + length(lower)*v
        target = stabilize(fk, contact[:, j], radius)
        forward = rotate(pelvis @ sk.rest, FRONT)
        toe = h.get(s+"ToeBase", sk.tail[foot]) - h[foot]
        source = p[:, 31+j] - p[:, 29+j]
        heading = unit(project(source, UP), unit(project(forward, UP), FRONT))
        yaw = unit(stabilize(heading, contact[:, j], radius), FRONT)
        pitch = np.clip(np.arctan2(source[:, 2], length(project(source, UP))), -.95, .6)
        # MediaPipe heels often sit above the toes by 25-35 degrees even
        # on a flat sole. Measure the baseline instead of adding that bias
        # as soon as the foot leaves the floor.
        mask = contact[:, j]
        if mask.any():
            pitch -= np.median(pitch[mask])
        free = np.ones(n)
        for k in range(1, radius+1):
            t = k/(radius+1)
            w = t*t*(3.-2*t)
            free[k:] = np.minimum(free[k:], np.where(mask[:-k], w, 1.))
            free[:-k] = np.minimum(free[:-k], np.where(mask[k:], w, 1.))
        free[mask] = 0.
        pitch = smooth(pitch, max(1, radius//2)) * free
        yaw = unit((1.-free[:, None])*yaw + free[:, None]*smooth(yaw, radius//2), yaw)
        rot = swing(unit(project(toe, UP), FRONT), yaw)
        rot = turn(np.cross(yaw, UP), np.where(contact[:, j], 0., pitch)) @ rot
        # The lowest heel or toe, including the ankle-to-sole offset.
        height = h[foot][2] - sk.ground
        tip = sk.tail.get(s+"ToeBase", sk.tail[foot]) - h[foot]
        height = height + np.maximum(0., -rotate(rot, tip)[:, 2] + tip[2])
        legs.append((a, b, foot, upper, lower, u, v, base, target, rot, height, forward))
    # Align support in world space. Interpolate the offset over flight to
    # retain the measured jump height, then limit height by leg reach.
    lift = np.stack([leg[10] - leg[8][:, 2] for leg in legs], axis=-1)
    supports = contact.any(axis=1)
    if supports.any():
        correction = np.interp(np.arange(n), np.flatnonzero(supports),
                               np.max(np.where(contact, lift, -np.inf), axis=1)[supports])
    else:
        correction = np.full(n, np.percentile(lift.max(axis=1), 95))
    for j, leg in enumerate(legs):
        _, _, _, upper, lower, _, _, base, target, _, height, _ = leg
        target[:, 2] = np.where(contact[:, j], height, np.maximum(height, target[:, 2]+correction))
    for j, leg in enumerate(legs):
        _, _, _, upper, lower, _, _, base, target, _, _, _ = leg
        reach = (length(upper) + length(lower)) * .99999
        dz = np.sqrt(np.maximum(0., reach**2 - length(target[:, :2]-base[:, :2])**2))
        limit = target[:, 2] + dz - base[:, 2]
        correction = np.minimum(correction, np.where(contact[:, j], limit, np.inf))
    root[:, 2] += correction
    for j, (a, b, foot, upper, lower, u, v, base, target, rot, height, forward) in enumerate(legs):
        base[:, 2] += correction
        pole = smooth(u-v, radius//2) + .10 * forward
        thigh, shin = two_bone(length(upper), length(lower), target-base, pole)
        normal = unit(np.cross(unit(thigh), pole), rotate(pelvis @ sk.rest, -LEFT))
        for role, rest, vec in ((a, upper, thigh), (b, lower, shin)):
            sk.set(role, frame(normal, -vec) @ inv(frame(-sk.rest[:, 0], -rest)))
        sk.set(foot, rot)
        sk.set(SIDES[j]+"ToeBase", rot)


def transport(axis, reference, fallback, radius):
    """Project the previous roll into the next tangent plane then smooth in time."""
    pole = unit(project(fallback, axis), LEFT)
    cue = smooth(reference, radius)
    for k in range(len(axis)):
        prev = pole[max(0, k-1)]
        carried = prev - axis[k] * (axis[k] @ prev)
        strength = min(1., np.linalg.norm(cue[k]) / .5)
        vec = carried + (1.-strength)*.15*pole[k] + strength*cue[k]
        vec -= axis[k] * (axis[k] @ vec)
        norm = np.linalg.norm(vec)
        if norm > 1e-6:
            pole[k] = vec / norm
    return unit(project(smooth(pole, radius), axis), pole)


def solve_arms(sk, p, chest, radius):
    h = sk.head
    body = chest @ sk.rest
    for j, side in enumerate(SIDES):
        sign = 1 - 2*j
        clav, arm, fore, hand = (side + r for r in ("Shoulder", "Arm", "ForeArm", "Hand"))
        upper, lower = h[fore] - h[arm], h[hand] - h[fore]
        blur = max(1, round(radius*.75))
        a = unit(smooth(p[:, 13+j] - p[:, 11+j], blur), -UP)
        b = unit(smooth(p[:, 15+j] - p[:, 13+j], blur), -UP)
        # Keep a credible elbow even through partial occlusions.
        angle = np.arccos(np.clip(dot(a, b)[:, 0], -1., 1.))
        half = np.maximum(0., angle - np.deg2rad(144.))*.5
        adjust = turn(np.cross(a, b), half)
        a, b = rotate(adjust, a), rotate(inv(adjust), b)
        local = rotate(inv(body), a)
        # Elevation and protraction share the reach with the humerus.
        lift = .36 * np.clip(local[:, 2]+.45, 0., 1.45)
        reach = .26 * np.clip(-local[:, 1]+.6*np.maximum(-sign*local[:, 0], 0.), -.5, 1.3)
        sk.set(clav, body @ turn(UP, -sign * reach) @ turn(-FRONT, -sign * lift) @ sk.rest.T)
        # The elbow plane defines upper arm roll only when bent. Use a
        # transported reference through near-extension to avoid 180° flips.
        ref = rotate(chest, -sk.rest[:, 1])
        pole = transport(a, project(b, a), ref, radius)
        upper_rot = frame(pole, a) @ inv(frame(-sk.rest[:, 1], upper))
        # Transport the forearm independently: the shortest-arc rotation
        # from upper to lower is singular at deep elbow flexion.
        twist = transport(b, project(-a, b), rotate(upper_rot, -sk.rest[:, 1]), blur)
        lower_rot = frame(twist, b) @ inv(frame(-sk.rest[:, 1], lower))
        sk.set(arm, upper_rot)
        sk.set(fore, lower_rot)
        fingers = (p[:, 17+j] + p[:, 19+j])*.5 - p[:, 15+j]
        hand_dir = unit(smooth(fingers, blur), b)
        # Suppress spurious wrist reversals from occluded finger landmarks.
        weight = np.clip(dot(hand_dir, b)[:, 0]+.1, 0., .72)
        sk.set(hand, swing(b, hand_dir, weight) @ lower_rot)


def solve(sk, p, contacts, fps):
    h = sk.head
    hips = (p[:, 23]+p[:, 24])*.5
    shoulders = (p[:, 11]+p[:, 12])*.5
    torso = unit(shoulders - hips)
    pelvis = frame(p[:, 23]-p[:, 24], .76*UP + .24*torso) @ sk.rest.T
    chest = frame(p[:, 11]-p[:, 12], torso) @ sk.rest.T
    stride = np.median(length(p[:, 25:27]-p[:, 23:25]) + length(p[:, 27:29]-p[:, 25:27]))
    if stride < 1e-5:
        raise ValueError("The track has no usable leg lengths")
    root = hips * (sk.length/stride) + rotate(pelvis, h["Hips"] - .5*(h["LeftUpLeg"] + h["RightUpLeg"]))
    sk.rotation["Hips"], sk.origin["Hips"] = pelvis, root
    radius = max(1, round(fps*.10))
    solve_legs(sk, p, contacts, pelvis, root, radius)
    for role, t in zip(SPINE, (.55, .82, 1.)):
        m = pelvis*(1.-t)+chest*t
        sk.set(role, frame(m[:, :, 0], m[:, :, 2]))
    ears = .5*(p[:, 7]+p[:, 8])
    front = unit(p[:, 0] - ears, -chest[:, :, 1])
    ear_axis = unit(p[:, 7] - p[:, 8], chest[:, :, 0])
    look = frame(ear_axis, np.cross(front, ear_axis))
    for role, t in (("Neck", .27), ("Head", .75)):
        m = (1.-t)*chest + t*look @ sk.rest.T
        sk.set(role, frame(m[:, :, 0], m[:, :, 2]))
    solve_arms(sk, p, chest, radius)


def add_action(obj, id_type, label):
    action = bpy.data.actions.new(label)
    slot = action.slots.new(id_type, obj.name)
    bag = action.layers.new("Performance").strips.new(type="KEYFRAME").channelbag(slot, ensure=True)
    data = obj.animation_data_create()
    data.action = action
    data.action_slot = slot
    return bag


def keys(bag, path, values, group):
    n = len(values)
    linear = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    for j, col in enumerate(values.T):
        curve = bag.fcurves.new(path, index=j, group_name=group)
        take = np.arange(n) if np.ptp(col) > 1.e-7 else np.array([0, n-1])
        points = curve.keyframe_points
        points.add(len(take))
        points.foreach_set("co", np.column_stack((take+1, col[take])).astype("f").ravel())
        points.foreach_set("interpolation", np.full(len(take), linear, dtype="i"))
        curve.update()


def garment_keys(sk, bag):
    """Approximate drape on the optional radial tunic rig, without simulation.

    Each panel swings about its own waist attachment. Its response depends
    on the nearer thigh's elevation and how far around the waist it lies.
    """
    rig, hips, rest = sk.rig, sk.head["Hips"], sk.rest
    if "Tunic.Hem.01" not in rig.pose.bones:
        return
    lifts = []
    for side in SIDES:
        thigh = sk.origin[side+"Leg"] - sk.origin[side+"UpLeg"]
        local = rotate(inv(sk.rotation["Hips"] @ rest), unit(thigh))
        # Follow the forward and lateral components separately. Leave a
        # small dead band for the natural splay of a standing leg.
        pitch = np.maximum(0., np.arctan2(-local[:, 1], -local[:, 2]) - .09)
        lateral = np.arcsin(np.clip(local[:, 0], -1., 1.))
        lifts.append((smooth(pitch, 1), smooth(lateral, 1)))
    for pb in rig.pose.bones:
        if not re.fullmatch(r"(?:Tunic\.(?:Fold|Hem)|Leather)\.\d+", pb.name):
            continue
        bone = pb.bone
        if bone.parent != sk.bones["Hips"] or bone.use_connect:
            continue
        world = rig.matrix_world @ bone.matrix_local
        basis = np.array(world.to_quaternion().to_matrix())
        offset = rest.T @ (np.array(world.translation)-hips)
        x, y, z = offset/sk.length
        front = np.clip((.008-y)/.123, 0., 1.)
        tilt = 0.
        spread = 0.
        for sign, (pitch, lateral) in zip((1, -1), lifts):
            share = np.clip(1.+sign*x/.14, 0., 1.)
            tilt = np.maximum(tilt, pitch*share)
            spread += sign*np.maximum(0., sign*lateral-.10)*share
        angle = tilt * front * (.91 if pb.name.startswith("Leather") else .83)
        delta = turn(LEFT, -angle) @ turn(-FRONT, -spread * min(1., abs(x)*5.))
        delta = rest @ delta @ rest.T
        # The garment bones are independent children of Hips. Convert the
        # virtual waist pivot into the corresponding editable translation.
        pivot = rest @ (np.array([x, y*.20, .04])*sk.length)
        lever = rest @ offset - pivot
        translation = rotate(basis.T, rotate(delta, lever)-lever) / sk.scale
        write_rotation(bag, pb, basis.T @ delta @ basis)
        keys(bag, pb.path_from_id("location"), translation, pb.name)


def write_rotation(bag, bone, local):
    bone.rotation_mode = "QUATERNION"
    q = np.array([Matrix(m.tolist()).to_quaternion()[:] for m in local])
    q[1:] *= np.cumprod(np.where(dot(q[1:], q[:-1]) < 0, -1., 1.), axis=0)
    keys(bag, bone.path_from_id("rotation_quaternion"), q, bone.name)


def bake(sk, meshes):
    bag = add_action(sk.rig, "OBJECT", "Dance")
    for role, delta in sk.rotation.items():
        bone = sk.rig.pose.bones[sk.names[role]]
        basis = sk.basis[role]
        parent = sk.rotation.get(sk.parent[role], I)
        local = basis.T @ inv(parent) @ delta @ basis
        write_rotation(bag, bone, local)
        if role == "Hips":
            if bone.bone.use_connect:
                raise ValueError("Hips must be able to translate. Disconnect it from its parent first.")
            loc = rotate(basis.T, sk.origin[role]-sk.head[role]) / sk.scale
            keys(bag, bone.path_from_id("location"), loc, bone.name)
    garment_keys(sk, bag)
    for mesh in meshes:
        shapes = mesh.data.shape_keys
        if not shapes or not all("Axilla | "+side in shapes.key_blocks for side in SIDES):
            continue
        shape_bag = add_action(shapes, "KEY", "Shoulder correctives")
        torso = sk.rotation.get("Spine2", sk.rotation["Hips"])
        for side in SIDES:
            key = shapes.key_blocks["Axilla | "+side]
            arm = sk.origin[side+"ForeArm"] - sk.origin[side+"Arm"]
            z = rotate(inv(torso), arm)[:, 2:3]
            t = np.clip((z+.075)/.296, 0., 1.)
            keys(shape_bag, key.path_from_id("value"), t*t*(3.-2*t), key.name)


def landmarks(sk):
    """World-space joint heads plus approximate nose, heel and toe tips."""
    out = np.zeros((len(sk.origin["Hips"]), 33, 3), dtype="f")
    for j, side in enumerate(SIDES):
        for i, role in zip((11, 13, 15, 23, 25, 27), LIMBS):
            out[:, i+j] = sk.origin[side+role]
        foot = side+"Foot"
        toe = side+"ToeBase" if side+"ToeBase" in sk.names else foot
        out[:, 31+j] = sk.origin[toe] + rotate(sk.rotation[toe], sk.tail[toe] - sk.head[toe])
        heel = sk.rest[:, 1]*.055*sk.length + UP*(sk.ground-sk.head[foot][2])
        out[:, 29+j] = sk.origin[foot] + rotate(sk.rotation[foot], heel)
    if "Head" in sk.names:
        out[:, 0] = sk.origin["Head"] + rotate(sk.rotation["Head"] @ sk.rest,
                                               (UP*.13 + FRONT*.14)*sk.length)
    else:
        out[:, 0] = .5*(out[:, 11]+out[:, 12]) + .26*sk.length*UP
    return out


def deliver(sk, out, points, fps):
    scene = bpy.context.scene
    scene.render.fps = round(fps)
    scene.render.fps_base = round(fps)/fps
    scene.frame_start, scene.frame_end = 1, len(points)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    # Check actual FK evaluation against the solved track before exporting.
    for index in {0, len(points)//2, len(points)-1}:
        scene.frame_set(index+1)
        for role, name in sk.names.items():
            pos = np.array(sk.rig.matrix_world @ sk.rig.pose.bones[name].head)
            if length(pos - sk.origin[role][index]) > sk.length*.0005:
                raise RuntimeError(f"FK mismatch at {name}, frame {index+1}. Check rig inheritance.")
    scene.frame_set(1)
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.shading.color_type = "TEXTURE"
            view.region_3d.view_distance = sk.length * 3.8
            view.region_3d.view_location = sk.origin["Hips"][0]
            view.region_3d.view_rotation = Quaternion((1, 0, 0), np.deg2rad(83.))
    bpy.context.preferences.filepaths.file_preview_type = "NONE"
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"dance.blend"), compress=True)
    # Blender 5.3's glTF sampler divides frame indices by fps * fps_base.
    # Invert the base only after saving the correctly timed Blender scene.
    if bpy.app.version[:2] == (5, 3):
        scene.render.fps_base = fps / round(fps)
    result = bpy.ops.export_scene.gltf(
        filepath=str(out/"dance.glb"), export_format="GLB",
        export_animations=True, export_animation_mode="ACTIVE_ACTIONS",
        export_nla_strips_merged_animation_name="Dance",
        export_frame_range=True, export_anim_slide_to_zero=True, export_force_sampling=True,
        export_morph_normal=False, export_all_influences=True)
    if "FINISHED" not in result:
        raise RuntimeError("GLB export failed")
    np.savez(out/"target.npz", points=points, fps=fps)
    print(f"Dance delivered: {len(points)} frames at {fps:g} fps", flush=True)


def main():
    if not bpy.app.background:
        raise RuntimeError("Use a new Blender process in background mode (-b)")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "motion", "out", "map"):
        parser.add_argument("--"+name, type=Path, required=name != "map")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    model, motion, out = (x.expanduser().resolve() for x in (args.model, args.motion, args.out))
    out.mkdir(parents=True, exist_ok=True)
    for name in ("dance.blend", "dance.glb", "target.npz"):
        dest = out / name
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Choose a fresh output folder, found {dest}")
    track, contacts, fps = read_track(motion)
    overrides = json.loads(args.map.expanduser().read_text(encoding="utf-8")) if args.map else {}
    rig, meshes, mapping = import_character(model, overrides)
    sk = Skeleton(rig, meshes, mapping)
    solve(sk, track, contacts, fps)
    bake(sk, meshes)
    deliver(sk, out, landmarks(sk), fps)


if __name__ == "__main__":
    main()
