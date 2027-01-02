"""Build, export (.glb), rig, and animate the Onus Machine Foundry.

Scale & orientation (art handover §3 & §5.1):
- Heavy dark-iron hall with brass trim, two thick leaning rear chimneys, glowing
  amber furnace mouth over sloped ramp (-Y), overhead drop hammer, big side gear (+X)
- ~3.4 m wide, ~3.3 m tall, grounded at Z = 0.0, front -Y, left +X
- Dedicated `team_foundry` mesh with obj["layer"] = "team" in neutral #DEDEDE
- Timeline markers: idle(1, 8f), work(11, 8f), damaged(21, 8f), critical(31, 8f), ruin(41, 1f)
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "../../../.."))
GEN_BUILDERS = os.path.join(REPO, "assets/art/blender/onus-generals/builders")
GEN_ANIM = os.path.join(REPO, "assets/art/blender/onus-generals/anim")
for p in (GEN_BUILDERS, GEN_ANIM):
    if p not in sys.path:
        sys.path.insert(0, p)

import anim_kit
import kit

OUT_GLB = os.path.join(REPO, "assets/models/building_foundry.glb")
OUT_BLEND = os.path.join(HERE, "building_foundry_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "iron": kit.make_mat("Mat_Foundry_Iron", "#32363D", roughness=0.45, metallic=0.78),
        "iron_dark": kit.make_mat("Mat_Foundry_IronDark", "#1E2228", roughness=0.54, metallic=0.72),
        "plate": kit.make_mat("Mat_Foundry_Plate", "#4E545D", roughness=0.42, metallic=0.68),
        "brass": kit.make_mat("Mat_Foundry_Brass", "#C0923A", roughness=0.30, metallic=0.88),
        "furnace": kit.make_mat(
            "Mat_Foundry_Furnace",
            "#F5A623",
            roughness=0.22,
            metallic=0.05,
            emission_hex="#FF9418",
            emission_strength=1.35,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.44, metallic=0.10),
    }


def make_part(name, col, pivot, layer="base"):
    b = kit.MultiMatMeshBuilder(name, col)
    b.pivot = Vector(pivot)
    b.layer = layer
    return b


def finalize_part(b):
    obj = b.finalize()
    piv = b.pivot
    for v in obj.data.vertices:
        v.co -= piv
    obj.data.update()
    obj.location = piv
    obj["layer"] = b.layer
    obj.rotation_mode = "QUATERNION"
    return obj


def build_hall(col, m):
    b = make_part("hall", col, (0.0, 0.0, 0.0))
    # Foundation pad
    b.box(m["iron_dark"], center=(0.0, 0.0, 0.14), size=(3.10, 2.74, 0.28), bevel=0.05)
    # Main heavy hall body
    b.box(m["iron"], center=(0.0, 0.14, 0.96), size=(2.68, 2.18, 1.44), taper_top=(0.90, 0.90), bevel=0.08)
    # Brass corner trim pillars
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            b.box(m["brass"], center=(sx * 1.24, 0.14 + sy * 0.98, 0.94), size=(0.20, 0.20, 1.46), bevel=0.025)
    # Sloped front ramp (-Y) leading into glowing amber furnace mouth
    b.box(m["iron_dark"], center=(0.0, -1.24, 0.16), size=(1.54, 0.72, 0.30), rot=(0.24, 0.0, 0.0), bevel=0.03)
    b.box(m["iron_dark"], center=(0.0, -0.96, 0.74), size=(1.36, 0.38, 1.02), bevel=0.04)
    b.box(m["brass"], center=(0.0, -1.12, 1.26), size=(1.44, 0.22, 0.16), bevel=0.025)
    b.box(m["furnace"], center=(0.0, -1.04, 0.68), size=(1.02, 0.16, 0.74), bevel=0.02)
    # Side furnace vent slats (-X)
    for y_off in (-0.32, 0.0, 0.32):
        b.box(m["furnace"], center=(-1.33, 0.14 + y_off, 0.84), size=(0.08, 0.16, 0.44), bevel=0.01)
    # Overhead drop-hammer gantry frame
    for sx in (-0.68, 0.68):
        b.box(m["iron_dark"], center=(sx, -0.78, 1.56), size=(0.20, 0.20, 1.18), bevel=0.02)
    b.box(m["brass"], center=(0.0, -0.78, 2.16), size=(1.62, 0.24, 0.20), bevel=0.03)
    # Left leaning rear chimney (fixed)
    b.cyl(m["iron_dark"], center=(-0.72, 1.02, 2.02), r_bot=0.40, r_top=0.30, depth=1.94, rot=(-0.18, -0.14, 0.0), segs=10)
    b.cyl(m["brass"], center=(-0.86, 1.19, 2.94), r_bot=0.36, r_top=0.34, depth=0.18, rot=(-0.18, -0.14, 0.0), segs=10)
    b.cyl(m["furnace"], center=(-0.87, 1.20, 3.00), r_bot=0.22, r_top=0.22, depth=0.06, rot=(-0.18, -0.14, 0.0), segs=8)
    return finalize_part(b)


def build_right_chimney(col, m):
    piv = (0.72, 1.02, 1.14)
    b = make_part("chimney_right", col, piv)
    b.cyl(m["iron_dark"], center=(0.72, 1.02, 2.02), r_bot=0.40, r_top=0.30, depth=1.94, rot=(-0.18, 0.14, 0.0), segs=10)
    b.cyl(m["brass"], center=(0.86, 1.19, 2.94), r_bot=0.36, r_top=0.34, depth=0.18, rot=(-0.18, 0.14, 0.0), segs=10)
    b.cyl(m["furnace"], center=(0.87, 1.20, 3.00), r_bot=0.22, r_top=0.22, depth=0.06, rot=(-0.18, 0.14, 0.0), segs=8)
    return finalize_part(b)


def build_hammer(col, m):
    piv = (0.0, -0.78, 1.66)
    b = make_part("hammer", col, piv)
    b.box(m["iron"], center=(0.0, -0.78, 1.66), size=(0.82, 0.44, 0.46), bevel=0.04)
    b.box(m["brass"], center=(0.0, -0.78, 1.46), size=(0.72, 0.36, 0.12), bevel=0.02)
    b.cyl(m["plate"], center=(0.0, -0.78, 2.00), r_bot=0.11, r_top=0.11, depth=0.58, segs=8)
    return finalize_part(b)


def build_gear(col, m):
    piv = (1.42, 0.12, 0.94)
    b = make_part("gear", col, piv)
    b.cyl(m["brass"], center=piv, r_bot=0.58, r_top=0.58, depth=0.22, rot=(0.0, PI / 2, 0.0), segs=12)
    b.cyl(m["iron_dark"], center=(piv[0] + 0.05, piv[1], piv[2]), r_bot=0.22, r_top=0.22, depth=0.24, rot=(0.0, PI / 2, 0.0), segs=8)
    for k in range(8):
        a = k * TAU / 8.0
        b.box(
            m["brass"],
            center=(piv[0], piv[1] + math.cos(a) * 0.62, piv[2] + math.sin(a) * 0.62),
            size=(0.20, 0.18, 0.18),
            rot=(-a, 0.0, 0.0),
            bevel=0.02,
        )
    return finalize_part(b)


def build_team_foundry(col, m):
    b = make_part("team_foundry", col, (0.0, 0.0, 0.0), layer="team")
    # Broad flat roof plates raised 0.035 m proud of iron hall roof
    for sx in (-0.56, 0.56):
        b.box(m["team"], center=(sx, 0.12, 1.725), size=(0.94, 1.48, 0.08), bevel=0.02)
    # Bold chimney collar bands
    b.cyl(m["team"], center=(-0.78, 1.10, 2.38), r_bot=0.40, r_top=0.38, depth=0.24, rot=(-0.18, -0.14, 0.0), segs=10)
    b.cyl(m["team"], center=(0.78, 1.10, 2.38), r_bot=0.40, r_top=0.38, depth=0.24, rot=(-0.18, 0.14, 0.0), segs=10)
    return finalize_part(b)


def build_ruin(col, m):
    b = make_part("ruin_rubble", col, (0.0, 0.0, 0.0))
    b.box(m["iron_dark"], center=(0.0, 0.0, 0.14), size=(3.0, 2.6, 0.28), bevel=0.05)
    for x, y, z, sz, rot in [
        (-0.85, -0.25, 0.44, (0.9, 0.9, 0.55), (0.14, 0.20, 0.2)),
        (0.75, 0.25, 0.38, (1.0, 0.8, 0.46), (-0.18, -0.22, -0.3)),
        (-0.1, 0.65, 0.42, (1.1, 0.7, 0.48), (0.24, 0.08, 0.1)),
    ]:
        b.box(m["iron"], center=(x, y, z), size=sz, rot=rot, bevel=0.04)
    b.cyl(m["iron_dark"], center=(-0.45, 0.45, 0.48), r_bot=0.36, r_top=0.26, depth=1.35, rot=(1.25, 0.4, 0.6), segs=10)
    b.cyl(m["brass"], center=(0.95, -0.45, 0.26), r_bot=0.52, r_top=0.52, depth=0.18, rot=(0.45, 0.35, 0.1), segs=10)
    return finalize_part(b)


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    parts = {
        "hall": build_hall(col, m),
        "chimney_right": build_right_chimney(col, m),
        "hammer": build_hammer(col, m),
        "gear": build_gear(col, m),
        "team_foundry": build_team_foundry(col, m),
        "ruin_rubble": build_ruin(col, m),
    }
    pivots = {n: tuple(o.location) for n, o in parts.items()}
    root = bpy.data.objects.new("root", None)
    col.objects.link(root)
    for o in parts.values():
        o.parent = root

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for n, o in parts.items():
        if n != "ruin_rubble":
            o.select_set(True)
    root.select_set(True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, use_selection=True, export_yup=True, export_animations=False)

    emitters = []
    for mat in bpy.data.materials:
        if mat.users and mat.use_nodes:
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED" and node.inputs["Emission Strength"].default_value > 0:
                    glow = node.inputs["Emission Strength"]
                    col_in = node.inputs["Base Color"]
                    emitters.append((glow, glow.default_value, col_in, tuple(col_in.default_value)))

    def key(obj, matrix, frame, hide=False):
        loc, q, scale = matrix.decompose()
        q.make_compatible(obj.rotation_quaternion)
        obj.location, obj.rotation_quaternion, obj.scale = loc, q, scale
        for path in ("location", "rotation_quaternion", "scale"):
            obj.keyframe_insert(path, frame=frame)
        obj.hide_render = obj.hide_viewport = hide
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)

    clips = [("idle", 1, 8), ("work", 11, 8), ("damaged", 21, 8), ("critical", 31, 8), ("ruin", 41, 1)]
    for clip, start, count in clips:
        scene.timeline_markers.new(clip, frame=start)
        for i in range(count):
            fr = start + i
            t = i * TAU / 8.0
            is_ruin = clip == "ruin"
            for name, obj in parts.items():
                mat = Matrix.Translation(Vector(pivots[name]))
                hide = is_ruin and name not in ("ruin_rubble", "team_foundry")
                if name == "ruin_rubble":
                    hide = not is_ruin
                if is_ruin and name == "team_foundry":
                    mat = mat @ anim_kit.trs((0.0, 0.0, -1.45), (5.0, -6.0, 8.0), (0.85, 0.85, 0.42))
                elif clip == "idle" and name == "gear":
                    mat = mat @ anim_kit.trs(rot=(i * 15.0, 0.0, 0.0))
                elif clip == "work":
                    if name == "gear":
                        mat = mat @ anim_kit.trs(rot=(i * 45.0, 0.0, 0.0))
                    elif name == "hammer":
                        drop = -0.46 if i == 3 else (-0.24 if i == 4 else (0.14 * math.sin(t) if i < 3 else 0.0))
                        mat = mat @ anim_kit.trs((0.0, 0.0, drop))
                elif clip == "damaged":
                    if name == "chimney_right":
                        mat = mat @ anim_kit.trs((0.08, 0.0, -0.06), (6.0, 18.0, 0.0))
                    elif name == "gear":
                        mat = mat @ anim_kit.trs(rot=(i * 8.0, 0.0, 0.0))
                elif clip == "critical":
                    if name == "chimney_right":
                        mat = mat @ anim_kit.trs((0.20, 0.08, -0.24), (14.0, 38.0, 10.0))
                    elif name == "hammer":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.40), (0.0, 14.0, 0.0))
                    elif name == "gear":
                        mat = mat @ anim_kit.trs((0.06, 0.0, -0.08), (12.0, 0.0, 18.0))
                key(obj, mat, fr, hide=hide)

            mul = (
                0.0 if is_ruin else
                (0.88 + 0.16 * math.sin(t)) if clip == "idle" else
                (1.65 if i in (3, 4) else 1.15) if clip == "work" else
                (0.75 if i % 3 else 0.25) if clip == "damaged" else
                (0.42 if i in (1, 5) else 0.08)
            )
            for glow, base_s, col_in, lit in emitters:
                glow.default_value = base_s * mul
                dim = 0.25 + 0.75 * min(1.0, mul)
                col_in.default_value = (lit[0] * dim, lit[1] * dim, lit[2] * dim, 1.0)
                glow.keyframe_insert("default_value", frame=fr)
                col_in.keyframe_insert("default_value", frame=fr)

    scene.frame_start = 1
    scene.frame_end = 42
    scene.frame_set(1)
    os.makedirs(HERE, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
    tris = sum(len(p.vertices) - 2 for n, o in parts.items() if n != "ruin_rubble" for p in o.data.polygons)
    return {"glb": OUT_GLB, "blend": OUT_BLEND, "tris": tris, "parts": sorted(parts.keys())}


if __name__ == "__main__" or True:
    result = main()
    print("BUILT", result)
