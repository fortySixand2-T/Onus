"""Build, export (.glb), rig, and animate the Onus Worker harvester drone.

Scale & orientation (art handover §3):
- ~1.12 m tall, ~1.40 m long tracked utility rig (no plinth, no floor)
- solid beveled armored treads grounded at Z = 0.0, front -Y, left +X
- dedicated `team_roof` mesh with obj["layer"] = "team" in neutral light grey
  (#DEDEDE) raised 0.024 m proud on the broad flat cab roof & hood bar
- `attack` clip serves as the continuous gathering/drilling animation!

Outputs:
- assets/models/worker.glb
- assets/art/blender/onus-units/worker_anim.blend
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "../../../.."))
GEN_BUILDERS = os.path.join(REPO, "assets/art/blender/onus-generals/builders")
GEN_ANIM = os.path.join(REPO, "assets/art/blender/onus-generals/anim")
for p in (GEN_BUILDERS, GEN_ANIM):
    if p not in sys.path:
        sys.path.insert(0, p)

import anim_kit
import kit

OUT_GLB = os.path.join(REPO, "assets/models/worker.glb")
OUT_BLEND = os.path.join(HERE, "worker_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "slate": kit.make_mat("Mat_Worker_Slate", "#697078", roughness=0.40, metallic=0.64),
        "iron": kit.make_mat("Mat_Worker_Iron", "#343940", roughness=0.48, metallic=0.78),
        "dark": kit.make_mat("Mat_Worker_Dark", "#1D2126", roughness=0.58, metallic=0.66),
        "brass": kit.make_mat("Mat_Worker_Brass", "#C0923A", roughness=0.30, metallic=0.88),
        "alloy": kit.make_mat(
            "Mat_Worker_Alloy",
            "#F0C43C",
            roughness=0.22,
            metallic=0.92,
            emission_hex="#E6AA24",
            emission_strength=0.45,
        ),
        "lamp": kit.make_mat(
            "Mat_Worker_Lamp",
            "#FFB838",
            roughness=0.20,
            metallic=0.05,
            emission_hex="#FFA524",
            emission_strength=1.25,
        ),
        "weld": kit.make_mat(
            "Mat_Worker_Weld",
            "#8EEBFF",
            roughness=0.18,
            metallic=0.0,
            emission_hex="#4CD9FF",
            emission_strength=1.35,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.44, metallic=0.10),
    }


def make_part(name, col, pivot, layer="base"):
    builder = kit.MultiMatMeshBuilder(name, col)
    builder.pivot = Vector(pivot)
    builder.layer = layer
    return builder


def finalize_part(builder):
    obj = builder.finalize()
    piv = builder.pivot
    for v in obj.data.vertices:
        v.co -= piv
    obj.data.update()
    obj.location = piv
    obj["layer"] = builder.layer
    obj.rotation_mode = "QUATERNION"
    return obj


def build_chassis(col, m):
    piv = (0.0, 0.0, 0.34)
    b = make_part("chassis", col, piv)
    # Wide solid beveled armored treads grounded cleanly at Z = 0.0
    for side in (-1.0, 1.0):
        tx = side * 0.44
        b.box(m["dark"], center=(tx, 0.0, 0.20), size=(0.28, 1.04, 0.34), bevel=0.07, bevel_segs=2)
        b.box(m["iron"], center=(tx, 0.0, 0.20), size=(0.20, 0.88, 0.24), bevel=0.04)
        # Road wheel brass hubs
        for y_off in (-0.34, 0.0, 0.34):
            b.cyl(m["brass"], center=(tx + side * 0.125, y_off, 0.19), r_bot=0.105, r_top=0.105, depth=0.055, rot=(0.0, PI / 2, 0.0), segs=10)
            b.cyl(m["iron"], center=(tx + side * 0.145, y_off, 0.19), r_bot=0.048, r_top=0.048, depth=0.03, rot=(0.0, PI / 2, 0.0), segs=8)
        # Track cleats (subtle chunky bars on top & front)
        for y_off in (-0.42, -0.21, 0.0, 0.21, 0.42):
            b.box(m["iron"], center=(tx, y_off, 0.37), size=(0.29, 0.06, 0.032), bevel=0.005)
        # Side exhaust mufflers
        b.cyl(m["iron"], center=(side * 0.36, 0.14, 0.66), r_bot=0.065, r_top=0.065, depth=0.28, segs=8)
        b.cyl(m["dark"], center=(side * 0.36, 0.14, 0.83), r_bot=0.042, r_top=0.042, depth=0.10, segs=8)

    # Central underframe deck
    b.box(m["iron"], center=(0.0, 0.02, 0.32), size=(0.66, 0.92, 0.22), bevel=0.03)
    # Chunky friendly forward utility cab (-Y)
    b.box(m["slate"], center=(0.0, -0.20, 0.60), size=(0.60, 0.56, 0.40), taper_top=(0.86, 0.88), bevel=0.055, bevel_segs=2)
    # Lower front bumper guard
    b.box(m["iron"], center=(0.0, -0.50, 0.42), size=(0.56, 0.12, 0.16), bevel=0.02)
    # Twin warm amber headlights
    for side in (-1.0, 1.0):
        b.cyl(m["brass"], center=(side * 0.17, -0.49, 0.60), r_bot=0.068, r_top=0.068, depth=0.06, rot=(PI / 2, 0.0, 0.0), segs=10)
        b.cyl(m["lamp"], center=(side * 0.17, -0.525, 0.60), r_bot=0.050, r_top=0.050, depth=0.03, rot=(PI / 2, 0.0, 0.0), segs=8)
    # Shoulder joint drums
    for side in (-1.0, 1.0):
        b.cyl(m["brass"], center=(side * 0.34, -0.22, 0.60), r_bot=0.092, r_top=0.092, depth=0.09, rot=(0.0, PI / 2, 0.0), segs=10)
    return finalize_part(b)


def build_team_roof(col, m):
    """Broad flat cab roof panel & forward hood accent bar raised 0.024 m proud."""
    piv = (0.0, 0.0, 0.34)
    b = make_part("team_roof", col, piv, layer="team")
    b.box(m["team"], center=(0.0, -0.18, 0.825), size=(0.46, 0.40, 0.048), bevel=0.012)
    b.box(m["team"], center=(0.0, -0.42, 0.765), size=(0.38, 0.12, 0.045), rot=(0.40, 0.0, 0.0), bevel=0.010)
    return finalize_part(b)


def build_hopper(col, m):
    piv = (0.0, 0.28, 0.46)
    b = make_part("hopper", col, piv)
    # Wide open rear trapezoidal iron ore bed
    b.box(m["iron"], center=(0.0, 0.34, 0.66), size=(0.74, 0.56, 0.36), taper_top=(1.16, 1.16), bevel=0.032)
    b.box(m["dark"], center=(0.0, 0.34, 0.78), size=(0.66, 0.48, 0.14), bevel=0.015)
    # Faceted gleaming golden metallic Alloy ore nuggets heaped inside the hopper
    nuggets = [
        (0.0, 0.34, 0.90, 0.16, 0.14),
        (-0.18, 0.28, 0.86, 0.13, 0.11),
        (0.18, 0.28, 0.86, 0.13, 0.11),
        (-0.16, 0.42, 0.85, 0.13, 0.10),
        (0.16, 0.42, 0.85, 0.13, 0.10),
        (0.0, 0.20, 0.84, 0.11, 0.095),
        (0.0, 0.46, 0.84, 0.11, 0.095),
    ]
    for nx, ny, nz, length, rad in nuggets:
        b.crystal(m["alloy"], center=(nx, ny, nz), length=length * 2.0, radius=rad, rot=(nx * 2.0, ny * 1.5, nx * 3.0), sides=6)
    return finalize_part(b)


def build_drill_arm(col, m):
    # Right side (-X) articulated rotary mining drill boom
    piv = (-0.36, -0.22, 0.60)
    b = make_part("drill_arm", col, piv)
    elbow = (-0.54, -0.44, 0.78)
    wrist = (-0.54, -0.68, 0.50)
    b.tube(m["slate"], [piv, elbow, wrist], [0.068, 0.062, 0.068], segs=8)
    b.sphere(m["brass"], center=elbow, radii=(0.072, 0.072, 0.072), u_segs=8, v_segs=6)
    b.cyl(m["brass"], center=wrist, r_bot=0.095, r_top=0.095, depth=0.10, rot=(PI / 2, 0.0, 0.0), segs=10)
    # Chunky conical spiral rotary mining drill bit
    b.cyl(m["iron"], center=(-0.54, -0.82, 0.45), r_bot=0.115, r_top=0.078, depth=0.16, rot=(PI / 2 + 0.30, 0.0, 0.0), segs=10)
    b.cyl(m["brass"], center=(-0.54, -0.92, 0.42), r_bot=0.078, r_top=0.036, depth=0.12, rot=(PI / 2 + 0.30, 0.0, 0.0), segs=10)
    b.crystal(m["slate"], center=(-0.54, -0.99, 0.39), length=0.16, radius=0.036, rot=(PI / 2 + 0.30, 0.0, 0.0), sides=6)
    return finalize_part(b)


def build_claw_arm(col, m):
    # Left side (+X) compact welding/builder pincer arm
    piv = (0.36, -0.22, 0.60)
    b = make_part("claw_arm", col, piv)
    elbow = (0.50, -0.44, 0.54)
    wrist = (0.44, -0.68, 0.46)
    b.tube(m["slate"], [piv, elbow, wrist], [0.062, 0.056, 0.058], segs=8)
    b.sphere(m["brass"], center=elbow, radii=(0.065, 0.065, 0.065), u_segs=8, v_segs=6)
    # Twin pincer jaws cradling a glowing cyan weld emitter
    for dx in (-0.07, 0.07):
        b.box(m["iron"], center=(wrist[0] + dx, wrist[1] - 0.14, wrist[2]), size=(0.045, 0.22, 0.07), rot=(0.0, 0.0, -dx * 2.2), bevel=0.01)
    b.sphere(m["weld"], center=(wrist[0], wrist[1] - 0.12, wrist[2]), radii=(0.060, 0.060, 0.060), u_segs=8, v_segs=6)
    return finalize_part(b)


def make_gather_flash(col):
    mat = bpy.data.materials.new("Worker_Flash_Mat")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.96, 1.0, 1.0)
    bsdf.inputs["Emission Color"].default_value = (0.36, 0.88, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.55

    bm = bmesh.new()
    for origin in [Vector((-0.54, -1.04, 0.36)), Vector((0.44, -0.84, 0.46))]:
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.09, matrix=Matrix.Translation(origin))
        for k in range(3):
            m = Matrix.Translation(origin) @ Euler((k * 0.5, k * PI / 3.0, 0.0)).to_matrix().to_4x4()
            anim_kit._add_spindle(bm, m, 0.24, 0.036)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new("flash")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("flash", mesh)
    obj["layer"] = "base"
    col.objects.link(obj)
    return obj


def pose_idle(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    # Gentle engine rumble
    p.parts["chassis"] = anim_kit.trs((0.0, 0.0, 0.015 * abs(s)), (0.8 * s, 0.0, 0.0))
    p.parts["hopper"] = anim_kit.trs((0.0, 0.0, 0.02 * abs(s)))
    p.parts["drill_arm"] = anim_kit.trs((0.0, 0.0, 0.0), (4.0 * s, 0.0, 0.0))
    p.parts["claw_arm"] = anim_kit.trs((0.0, 0.0, 0.0), (-3.0 * s, 0.0, 0.0))
    p.glow = 0.94 + 0.14 * s
    return p


def pose_move(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    c = math.cos(t)
    # Tracked chug + heavy Alloy hopper bounce
    p.parts["chassis"] = anim_kit.trs((0.0, 0.0, 0.032 * abs(s)), (3.0 * c, 2.0 * s, 0.0))
    p.parts["hopper"] = anim_kit.trs((0.0, 0.0, 0.042 * abs(c)), (-2.5 * c, -2.5 * s, 0.0))
    p.parts["drill_arm"] = anim_kit.trs((0.0, 0.0, 0.0), (8.0 + 4.0 * s, 0.0, 0.0))
    p.parts["claw_arm"] = anim_kit.trs((0.0, 0.0, 0.0), (4.0 - 4.0 * s, 0.0, 0.0))
    p.glow = 1.0 + 0.10 * abs(s)
    return p


def pose_attack(i):
    # Used as the Worker's continuous gathering / drilling & welding loop!
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    jiggle = 0.024 * math.sin(2.0 * t)
    p.parts["chassis"] = anim_kit.trs((0.0, -0.02, jiggle), (3.0, 0.0, 0.0))
    p.parts["hopper"] = anim_kit.trs((0.0, 0.0, jiggle * 1.2))
    p.parts["drill_arm"] = anim_kit.trs((0.0, -0.05, -0.04 + 0.03 * s), (-16.0 - 6.0 * s, 0.0, 0.0))
    p.parts["claw_arm"] = anim_kit.trs((0.0, -0.04, 0.02 * math.cos(t)), (-8.0 + 6.0 * s, 0.0, 0.0))
    if i in (2, 3, 4, 6):
        p.flash = 0.90 if i in (3, 4) else 0.50
    p.glow = 1.15 + 0.25 * abs(s)
    return p


def pose_death(i):
    p = anim_kit.Pose()
    t = min(1.0, i / 4.0)
    ease = t * t
    p.glow = max(0.0, 1.0 - i / 3.0)
    p.parts["chassis"] = anim_kit.trs((0.0, 0.0, -0.08 * ease), (6.0 * ease, -14.0 * ease, 8.0 * ease))
    p.parts["hopper"] = anim_kit.trs((0.05 * ease, 0.04 * ease, -0.08 * ease), (-8.0 * ease, -18.0 * ease, 10.0 * ease))
    p.parts["drill_arm"] = anim_kit.trs((0.0, 0.0, -0.08 * ease), (-26.0 * ease, 0.0, 18.0 * ease))
    p.parts["claw_arm"] = anim_kit.trs((0.0, 0.0, -0.06 * ease), (-20.0 * ease, 0.0, -16.0 * ease))
    return p


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    chassis = build_chassis(col, m)
    team = build_team_roof(col, m)
    hopper = build_hopper(col, m)
    drill = build_drill_arm(col, m)
    claw = build_claw_arm(col, m)
    flash_obj = make_gather_flash(col)

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        col.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    parts = {
        "chassis": chassis,
        "team_roof": team,
        "hopper": hopper,
        "drill_arm": drill,
        "claw_arm": claw,
    }
    parent_of = {
        "chassis": "rig",
        "team_roof": "chassis",
        "hopper": "chassis",
        "drill_arm": "chassis",
        "claw_arm": "chassis",
    }
    pivots = {n: tuple(o.location) for n, o in parts.items()}

    for n, o in parts.items():
        pname = parent_of[n]
        if pname == "rig":
            o.parent = rig
            o.location = Vector(pivots[n])
        else:
            o.parent = parts[pname]
            o.location = Vector(pivots[n]) - Vector(pivots[pname])
    flash_obj.parent = rig
    flash_obj.hide_render = flash_obj.hide_viewport = True

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    rig.select_set(True)
    for o in parts.values():
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        use_selection=True,
        export_yup=True,
        export_animations=False,
        export_apply=False,
    )

    emitters = []
    for mat in bpy.data.materials:
        if mat.users and mat.use_nodes and mat.name != "Worker_Flash_Mat":
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED" and node.inputs["Emission Strength"].default_value > 0:
                    glow = node.inputs["Emission Strength"]
                    col_in = node.inputs["Base Color"]
                    emitters.append((glow, glow.default_value, col_in, tuple(col_in.default_value)))

    def key(obj, matrix, frame):
        q_was = obj.rotation_quaternion.copy()
        loc, q, scale = matrix.decompose()
        q.make_compatible(q_was)
        obj.location = loc
        obj.rotation_quaternion = q
        obj.scale = scale
        for path in ("location", "rotation_quaternion", "scale"):
            obj.keyframe_insert(path, frame=frame)

    pose_fns = {"idle": pose_idle, "move": pose_move, "attack": pose_attack, "death": pose_death}
    order = ["chassis", "team_roof", "hopper", "drill_arm", "claw_arm"]
    for c, clip in enumerate(anim_kit.CLIPS):
        first = 1 + c * anim_kit.STRIDE
        scene.timeline_markers.new(clip, frame=first)
        for i in range(anim_kit.FRAMES):
            pose = pose_fns[clip](i)
            frame = first + i
            key(rig, pose.rig, frame)
            for name in order:
                pname = parent_of[name]
                p_piv = Vector((0.0, 0.0, 0.0)) if pname == "rig" else Vector(pivots[pname])
                local = Matrix.Translation(Vector(pivots[name]) - p_piv) @ pose.parts.get(name, anim_kit.trs())
                key(parts[name], local, frame)
            f_scale = max(pose.flash, 0.001)
            key(flash_obj, pose.flash_mat @ Matrix.Scale(f_scale, 4), frame)
            flash_obj.hide_render = flash_obj.hide_viewport = pose.flash <= 0.0
            flash_obj.keyframe_insert("hide_render", frame=frame)
            flash_obj.keyframe_insert("hide_viewport", frame=frame)
            for glow, strength, col_in, lit in emitters:
                glow.default_value = strength * (pose.glow if pose.glow < 1.0 else 1.0 + 0.35 * (pose.glow - 1.0))
                dim = 0.25 + 0.75 * min(1.0, pose.glow)
                col_in.default_value = (lit[0] * dim, lit[1] * dim, lit[2] * dim, 1.0)
                glow.keyframe_insert("default_value", frame=frame)
                col_in.keyframe_insert("default_value", frame=frame)

    scene.frame_start = 1
    scene.frame_end = (len(anim_kit.CLIPS) - 1) * anim_kit.STRIDE + anim_kit.FRAMES
    scene.frame_set(1)
    os.makedirs(HERE, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
    tris = sum(len(p.vertices) - 2 for o in parts.values() for p in o.data.polygons)
    return {"glb": OUT_GLB, "blend": OUT_BLEND, "tris": tris, "parts": sorted(parts.keys())}


if __name__ == "__main__" or True:
    result = main()
    print("BUILT", result)
