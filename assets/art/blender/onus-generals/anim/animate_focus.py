"""Split the Ley-Warden (general_focus) into moving parts and animate it.

    blender -b --factory-startup -P animate_focus.py

Reads   assets/models/general_focus.glb   (never written)
Writes  general_focus_anim.blend          (next to this script)

Every moving part becomes its own object with its pivot at the joint, all under
`rig`, which hangs under `root`. The four clips sit on one timeline, 8 frames
each, and a timeline marker names the first frame of each. `bake_sprites.py`
reads those markers, so a clip can be retouched by hand in Blender and rebaked.
Re-running this script overwrites hand edits to the .blend.

Model space: metres, front is -Y, up is +Z, the character's left is +X.
"""
import math
import os

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
GLB = os.path.normpath(os.path.join(HERE, "../../../../models/general_focus.glb"))
OUT = os.path.join(HERE, "general_focus_anim.blend")

CLIPS = ["idle", "move", "attack", "death"]
FRAMES = 8
STRIDE = 10  # timeline frames between clip starts
# The model glows for a render with bloom. A sprite has none, and at full
# strength the violet clips to pink, so the glow is turned down to keep its hue.
GLOW = 0.42
TAU = 2 * math.pi

HALO = Vector((0.0, 0.30, 2.115))
WAIST = Vector((0.0, 0.0, 1.0))
R2_POS = {"r2_right": (-0.46, -0.02, 2.08), "r2_left": (0.46, -0.02, 2.08), "r2_top": (0.0, 0.0, 2.46)}


def side_name(x):
    return "left" if x > 0 else "right"


def classify(source, c):
    """Part name for a loose piece of `source` whose bounding-box centre is `c`."""
    if source.startswith("Mesh_Weapon"):
        return "staff_" + side_name(c.x)
    if source.startswith("Rank1"):
        if abs(c.x) > 0.45:
            return "r1_cuff_" + side_name(c.x)
        return "r1_shard_%s_%s" % ("back" if c.y > 0 else "front", side_name(c.x))
    if source.startswith("Rank2"):
        return "r2_top" if abs(c.x) < 0.2 else "r2_" + side_name(c.x)
    if c.z > 1.4 and c.y > 0.14:
        return "halo_inner" if (c - HALO).length < 0.47 else "halo_" + side_name(c.x + 1e-3)
    if 1.2 < c.z < 1.56 and abs(c.x) > 0.3 and c.y < 0.1:
        return "arm_" + side_name(c.x)
    if c.y > 0.09 and abs(c.x) > 0.2 and c.z < 1.3:
        return "sash_" + side_name(c.x)
    if c.z > 1.88 and abs(c.x) < 0.2:
        return "head"
    return "robe" if c.z < 1.12 else "torso"


def pivot_of(part):
    s = 1 if part.endswith("left") else -1
    if part in R2_POS:
        return Vector(R2_POS[part])
    if part.startswith("staff"):
        return Vector((s * 0.87, -0.10, 1.30))
    if part.startswith("halo"):
        return HALO.copy()
    if part.startswith("arm") or part.startswith("r1_cuff"):
        return Vector((s * 0.24, -0.01, 1.66))
    if part.startswith("sash"):
        return Vector((s * 0.24, 0.10, 1.56))
    if part.startswith("r1_shard"):
        return Vector((s * 0.286, 0.286 if "back" in part else -0.286, 1.245))
    if part == "head":
        return Vector((0.0, 0.03, 1.80))
    if part == "robe":
        return Vector((0.0, 0.0, 1.24))
    return WAIST.copy()


def split(col):
    """Import the GLB and return {part name: object}, each with its joint pivot."""
    bpy.ops.import_scene.gltf(filepath=GLB)
    imported = list(bpy.data.objects)
    faces_of = {}
    for src in [o for o in imported if o.type == "MESH"]:
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        seen = set()
        for f in bm.faces:
            if f in seen:
                continue
            seen.add(f)
            stack, piece = [f], []
            while stack:
                g = stack.pop()
                piece.append(g)
                for v in g.verts:
                    for h in v.link_faces:
                        if h not in seen:
                            seen.add(h)
                            stack.append(h)
            pts = [v.co for g in piece for v in g.verts]
            c = Vector([(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)])
            out = faces_of.setdefault(classify(src.name, c), [])
            for g in piece:
                out.append(([v.co.copy() for v in g.verts], src.data.materials[g.material_index], g.smooth))
        bm.free()

    parts = {}
    for name, faces in sorted(faces_of.items()):
        pivot = pivot_of(name)
        bm, mats, index = bmesh.new(), [], {}
        for cos, mat, smooth in faces:
            vs = []
            for co in cos:
                key = tuple(round(x, 5) for x in co)
                if key not in index:
                    index[key] = bm.verts.new(co - pivot)
                vs.append(index[key])
            if mat not in mats:
                mats.append(mat)
            try:
                nf = bm.faces.new(vs)
            except ValueError:  # two pieces sharing an identical face
                continue
            nf.material_index, nf.smooth = mats.index(mat), smooth
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        for m in mats:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(name, mesh)
        obj["layer"] = name[:2] if name[:2] in ("r1", "r2") else "base"
        col.objects.link(obj)
        parts[name] = obj
    for o in imported:
        bpy.data.objects.remove(o)
    return parts


def add_flash(col):
    """The star of light where the staves cross; shown only on the hit."""
    mat = bpy.data.materials.new("Mat_Focus_Flash")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.9, 0.75, 1.0, 1)
    bsdf.inputs["Emission Color"].default_value = (0.85, 0.6, 1.0, 1)
    bsdf.inputs["Emission Strength"].default_value = 1.3
    bm = bmesh.new()
    for k in range(4):  # four thin crossed spindles, readable from all 8 sides
        m = Euler((0, k * math.pi / 4, 0)).to_matrix().to_4x4()
        long = 0.52 if k % 2 == 0 else 0.30
        ring = [bm.verts.new(m @ Vector((0.05 * math.cos(a), 0.05 * math.sin(a), 0))) for a in (0, TAU / 4, TAU / 2, 3 * TAU / 4)]
        for tip in (long, -long):
            t = bm.verts.new(m @ Vector((0, 0, tip)))
            for i in range(4):
                bm.faces.new((ring[i], ring[(i + 1) % 4], t))
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.15)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new("flash")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("flash", mesh)
    obj["layer"] = "base"
    col.objects.link(obj)
    return obj


def add_cloth_keys(robe):
    """Shape keys for the robe: `trail` streams it back, `sway` swings it sideways."""
    robe.shape_key_add(name="Basis")
    for name, axis, reach in (("trail", 1, 0.55), ("sway", 0, 0.14)):
        key = robe.shape_key_add(name=name)
        key.slider_min, key.slider_max = -1.0, 1.0
        for v, k in zip(robe.data.vertices, key.data):
            down = max(0.0, -v.co.z / 0.88)
            k.co[axis] += reach * down ** 1.7
            if name == "trail":
                k.co.z += 0.12 * down ** 2


# ---- poses ------------------------------------------------------------------


def trs(loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    """A transform from metres and degrees."""
    r = Euler([math.radians(a) for a in rot]).to_matrix().to_4x4()
    return Matrix.Translation(loc) @ r @ Matrix.Diagonal((*scale, 1.0))


def spin(euler_x, degrees):
    """Turn about the axis of a ring that was built tilted by `euler_x`."""
    return Matrix.Rotation(math.radians(degrees), 4, Euler((euler_x, 0, 0)).to_matrix() @ Vector((0, 0, 1)))


OUTER_TILT, INNER_TILT = math.pi / 2 - 0.10, math.pi / 2 + 0.36


def mix(a, b, t):
    return a + (b - a) * t


class Pose:
    def __init__(self):
        self.rig = trs()
        self.parts = {}  # part -> delta about its pivot, inside the rig
        self.free = {}  # part -> model-space transform, ignoring the rig
        self.trail = self.sway = 0.0
        self.glow = 1.0
        self.flash = 0.0


def halo_spin(p, t, outer=90.0, inner=-60.0):
    # The outer ring repeats every quarter turn and the inner every sixth, so
    # both loops close.
    p.parts["halo_left"] = p.parts["halo_right"] = spin(OUTER_TILT, outer * t)
    p.parts["halo_inner"] = spin(INNER_TILT, inner * t)


def floaters(p, t, amp):
    for i, name in enumerate(["r1_shard_front_left", "r1_shard_back_left", "r1_shard_back_right", "r1_shard_front_right"]):
        p.parts[name] = trs((0, 0, amp * math.sin(TAU * (t + i / 4))))
    for i, name in enumerate(R2_POS):
        p.parts[name] = trs((0, 0, amp * math.sin(TAU * (t + i / 3))))


def arms(p, side, rot):
    for name in ("arm_", "r1_cuff_"):
        p.parts[name + side] = trs(rot=rot)


def idle(i):
    p, t = Pose(), i / FRAMES
    wave = math.sin(TAU * t)
    p.rig = trs((0, 0, 0.055 * wave))
    p.parts["head"] = trs(rot=(2.0 * math.sin(TAU * (t - 0.15)), 0, 0))
    for side, s in (("left", 1), ("right", -1)):
        lag = math.sin(TAU * (t - 0.25))
        arms(p, side, (0, -s * 3.5 * lag, 0))
        p.parts["staff_" + side] = trs((0, 0, 0.05 * lag), (0, s * 1.5 * lag, 0))
        p.parts["sash_" + side] = trs(rot=(4 + 4 * lag, 0, 0))
    p.trail = 0.03 + 0.03 * math.sin(TAU * (t - 0.2))
    p.sway = 0.35 * math.sin(TAU * (t - 0.1))
    halo_spin(p, t)
    floaters(p, t, 0.035)
    return p


def move(i):
    p, t = Pose(), i / FRAMES
    wave = math.sin(TAU * t)
    p.rig = trs((0, 0, 0.03 * wave), (11 + 1.5 * wave, 0, 0))
    p.parts["head"] = trs(rot=(-7, 0, 0))
    for side, s in (("left", 1), ("right", -1)):
        lag = math.sin(TAU * (t - 0.25) + (0 if s > 0 else math.pi / 2))
        arms(p, side, (0, s * 6, s * (22 + 3 * lag)))
        p.parts["staff_" + side] = trs((-s * 0.04, 0.20, 0.03 * lag), (6 + 3 * lag, s * 5, 0))
        p.parts["sash_" + side] = trs(rot=(38 + 9 * lag, 0, s * 4 * lag))
    p.trail = 0.52 + 0.09 * math.sin(TAU * (t - 0.3))
    p.sway = 0.55 * math.sin(TAU * (t - 0.15))
    halo_spin(p, t)
    floaters(p, t, 0.03)
    return p


def attack(i):
    p = Pose()
    #        wind-up            HIT   recover
    wind = [0.40, 0.80, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00][i]
    cross = [0.00, 0.00, 0.00, 1.00, 0.95, 0.65, 0.30, 0.08][i]
    p.rig = trs((0, 0.10 * wind - 0.16 * cross, 0.10 * wind), (-9 * wind + 8 * cross, 0, 0))
    p.parts["head"] = trs(rot=(-4 * wind + 5 * cross, 0, 0))
    for side, s in (("left", 1), ("right", -1)):
        arms(p, side, (0, -s * 26 * wind - s * 8 * cross, s * 12 * wind - s * 58 * cross))
        p.parts["staff_" + side] = trs(
            (
                s * (0.06 * wind - 0.55 * cross),
                0.16 * wind - (0.48 + 0.05 * s) * cross,
                0.26 * wind + 0.30 * cross,
            ),
            (-10 * wind - 28 * cross, s * (30 * wind - 42 * cross), 0),
        )
        p.parts["sash_" + side] = trs(rot=(-12 * wind + 34 * cross, 0, 0))
    p.trail = -0.20 * wind + 0.60 * cross
    halo_spin(p, i / FRAMES)
    floaters(p, 0.0, 0.0)
    p.glow = [1.1, 1.3, 1.6, 2.2, 1.7, 1.3, 1.1, 1.0][i]
    p.flash = [0, 0, 0, 1.0, 0.62, 0, 0, 0][i]
    return p


def drop(name, i, start, land, rest, tumble):
    """Free fall from the part's pivot to `rest` (metres), turning to `tumble`."""
    t = min(1.0, max(0.0, (i - start) / (land - start)))
    a = pivot_of(name)
    b = Vector(rest)
    flat = a.lerp(b, t)
    flat.z = mix(a.z, b.z, t * t)
    return trs(flat, [r * t for r in tumble])


def death(i):
    p = Pose()
    fall = [0.0, 0.03, 0.10, 0.26, 0.52, 0.84, 1.0, 1.0][i]
    bounce = [0, 0, 0, 0, 0, 0, 0.05, 0][i]
    # The rig turns about the waist: it topples backwards and settles.
    p.rig = Matrix.Translation(Vector((0, 0.12 * fall, -0.80 * fall + bounce))) @ (
        Matrix.Translation(WAIST) @ trs(rot=(mix(0, -84, fall) - [0, 6, 4, 0, 0, 0, 0, 0][i], 0, 9 * fall)) @ Matrix.Translation(-WAIST)
    )
    p.parts["head"] = trs(rot=([0, -14, -18, -14, -6, 6, 14, 14][i], 0, 12 * fall))
    for side, s in (("left", 1), ("right", -1)):
        arms(p, side, (0, -s * [0, 24, 34, 30, 18, 6, 0, 0][i], s * 8 * fall))
        p.parts["sash_" + side] = trs(rot=([0, 8, 20, 30, 24, 10, 0, 0][i], 0, 0))
        p.free["staff_" + side] = drop(
            "staff_" + side, i, 0, 5, (s * 0.92, -0.42 + 0.24 * s, 0.07), (0, s * 90, s * 38 - 14)
        )
        p.free["halo_" + side] = drop("halo_" + side, i, 1, 6, (s * 0.20, 1.02, 0.05), (-84, s * 4, s * 26))
    p.free["halo_inner"] = drop("halo_inner", i, 1, 5, (-0.12, 0.72, 0.08), (-108, 0, 30))
    rests = {
        "r1_shard_front_left": (0.52, -0.62, 0.05),
        "r1_shard_back_left": (0.74, 0.52, 0.05),
        "r1_shard_back_right": (-0.78, 0.46, 0.05),
        "r1_shard_front_right": (-0.40, -0.70, 0.05),
        "r2_right": (-1.02, 0.12, 0.06),
        "r2_left": (1.00, 0.26, 0.06),
        "r2_top": (0.10, -0.86, 0.07),
    }
    for k, (name, rest) in enumerate(rests.items()):
        p.free[name] = drop(name, i, 1, 5, rest, (78 + 4 * k, 0, 55 * k))
    p.trail = [0, -0.05, -0.12, -0.10, 0.0, 0.05, 0.0, 0.0][i]
    p.glow = [1.8, 1.2, 0.5, 0.9, 0.35, 0.15, 0.04, 0.0][i]
    return p


POSES = {"idle": idle, "move": move, "attack": attack, "death": death}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    parts = split(scene.collection)
    parts["flash"] = add_flash(scene.collection)
    add_cloth_keys(parts["robe"])

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        scene.collection.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root
    for o in parts.values():
        o.parent = rig
        o.rotation_mode = "QUATERNION"

    emitters = []
    for m in bpy.data.materials:
        if m.users and m.use_nodes and not m.name.endswith("Flash"):
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED" and n.inputs["Emission Strength"].default_value > 0 and max(n.inputs["Emission Color"].default_value[:3]) > 0:
                    glow, colour = n.inputs["Emission Strength"], n.inputs["Base Color"]
                    emitters.append((glow, glow.default_value * GLOW, colour, tuple(colour.default_value)))

    def key(obj, matrix, frame):
        q_was = obj.rotation_quaternion.copy()
        loc, q, scale = matrix.decompose()
        q.make_compatible(q_was)
        obj.location, obj.rotation_quaternion, obj.scale = loc, q, scale
        for path in ("location", "rotation_quaternion", "scale"):
            obj.keyframe_insert(path, frame=frame)

    for c, clip in enumerate(CLIPS):
        first = 1 + c * STRIDE
        scene.timeline_markers.new(clip, frame=first)
        for i in range(FRAMES):
            pose, frame = POSES[clip](i), first + i
            key(rig, pose.rig, frame)
            inverse = pose.rig.inverted()
            for name, obj in parts.items():
                if name == "flash":
                    # Just in front of where the staves cross, in the rig's space.
                    at = Matrix.Translation((0, -0.55, 1.94)) @ Matrix.Scale(max(1.2 * pose.flash, 0.001), 4)
                    key(obj, at, frame)
                    obj.hide_render = obj.hide_viewport = pose.flash == 0
                    obj.keyframe_insert("hide_render", frame=frame)
                    obj.keyframe_insert("hide_viewport", frame=frame)
                elif name in pose.free:
                    key(obj, inverse @ pose.free[name], frame)
                else:
                    key(obj, Matrix.Translation(pivot_of(name)) @ pose.parts.get(name, trs()), frame)
            blocks = parts["robe"].data.shape_keys.key_blocks
            for name, value in (("trail", pose.trail), ("sway", pose.sway)):
                blocks[name].value = value
                blocks[name].keyframe_insert("value", frame=frame)
            for glow, strength, colour, lit in emitters:
                # Boosts are softened: past about 1.3 the violet clips to pink.
                glow.default_value = strength * (pose.glow if pose.glow < 1 else 1 + 0.4 * (pose.glow - 1))
                # A dead crystal goes dark, not just unlit.
                dim = 0.25 + 0.75 * min(1.0, pose.glow)
                colour.default_value = (*(c * dim for c in lit[:3]), 1)
                glow.keyframe_insert("default_value", frame=frame)
                colour.keyframe_insert("default_value", frame=frame)
    scene.frame_start, scene.frame_end = 1, (len(CLIPS) - 1) * STRIDE + FRAMES
    scene.frame_set(1)
    print("PARTS", {n: len(o.data.polygons) for n, o in parts.items()}, "EMITTERS", len(emitters))
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)


main()
