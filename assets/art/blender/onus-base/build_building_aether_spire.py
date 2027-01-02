"""Build, export (.glb), rig, and animate the Onus Energy Aether Spire.

Scale & orientation (art handover §3 & §5.1):
- Tall slender spire with a VISIBLE GAP where the large faceted violet crystal
  hovers, thick tilted gold ring (minor_r = 0.075 m), 3 orbiting shards
- ~2.8 m wide, ~4.5 m tall, grounded at Z = 0.0, front -Y, left +X
- Dedicated `team_spire` mesh with obj["layer"] = "team" in neutral #DEDEDE
- Timeline markers: idle(1, 8f), work(11, 8f), damaged(21, 8f), critical(31, 8f), ruin(41, 1f)
"""
import math
import os
import sys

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

OUT_GLB = os.path.join(REPO, "assets/models/building_aether_spire.glb")
OUT_BLEND = os.path.join(HERE, "building_aether_spire_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "alabaster": kit.make_mat("Mat_Spire_Alabaster", "#E4DFD4", roughness=0.34, metallic=0.06, coat=0.25),
        "stone": kit.make_mat("Mat_Spire_Stone", "#A69E92", roughness=0.52, metallic=0.05),
        "gold": kit.make_mat("Mat_Spire_Gold", "#C8A44A", roughness=0.28, metallic=0.88),
        "gold_dark": kit.make_mat("Mat_Spire_GoldDark", "#7D622A", roughness=0.38, metallic=0.80),
        "violet": kit.make_mat(
            "Mat_Spire_Violet",
            "#9A52FF",
            roughness=0.18,
            metallic=0.04,
            emission_hex="#8C42F5",
            emission_strength=1.22,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.42, metallic=0.10),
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


def add_torus(builder, mat, center, major_r, minor_r, rot=(0.0, 0.0, 0.0), major_segs=26, minor_segs=8):
    rot_m = Euler(rot).to_matrix().to_4x4()
    cx, cy, cz = center
    pts = []
    for i in range(major_segs + 1):
        a = i * TAU / major_segs
        p = rot_m @ Vector((math.cos(a) * major_r, math.sin(a) * major_r, 0.0))
        pts.append((cx + p.x, cy + p.y, cz + p.z))
    builder.tube(mat, pts, [minor_r] * len(pts), segs=minor_segs)


def build_base(col, m):
    b = make_part("base", col, (0.0, 0.0, 0.0))
    # Round stepped alabaster & gold pedestal grounded at Z = 0.0
    b.cyl(m["stone"], center=(0.0, 0.0, 0.16), r_bot=1.46, r_top=1.34, depth=0.32, segs=16)
    b.cyl(m["gold"], center=(0.0, 0.0, 0.34), r_bot=1.22, r_top=1.18, depth=0.10, segs=16)
    b.cyl(m["alabaster"], center=(0.0, 0.0, 0.56), r_bot=1.08, r_top=0.92, depth=0.38, segs=14)
    b.cyl(m["violet"], center=(0.0, 0.0, 0.78), r_bot=0.56, r_top=0.46, depth=0.12, segs=12)
    return finalize_part(b)


def build_prong(col, m, name, side):
    piv = (side * 0.44, 0.0, 0.72)
    b = make_part(name, col, piv)
    b.box(
        m["alabaster"],
        center=(side * 0.48, 0.0, 1.56),
        size=(0.38, 0.62, 1.70),
        rot=(0.0, side * 0.08, 0.0),
        taper_top=(0.56, 0.56),
        bevel=0.04,
    )
    b.box(
        m["gold"],
        center=(side * 0.28, 0.0, 1.54),
        size=(0.11, 0.38, 1.48),
        rot=(0.0, side * 0.08, 0.0),
        bevel=0.02,
    )
    b.box(
        m["violet"],
        center=(side * 0.22, 0.0, 1.56),
        size=(0.04, 0.12, 1.18),
        rot=(0.0, side * 0.08, 0.0),
        bevel=0.008,
    )
    return finalize_part(b)


def build_crystal(col, m):
    piv = (0.0, 0.0, 3.42)
    b = make_part("crystal", col, piv)
    # Visible floating gap above prongs (prongs top ~2.40 m, crystal bottom ~2.68 m, top ~4.22 m)
    b.crystal(m["violet"], center=(0.0, 0.0, 3.42), length=0.82, radius=0.38, sides=6)
    b.crystal(m["violet"], center=(0.0, 0.0, 3.42), length=0.74, radius=0.38, rot=(PI, 0.0, 0.0), sides=6)
    b.cyl(m["gold"], center=(0.0, 0.0, 3.42), r_bot=0.41, r_top=0.41, depth=0.12, segs=6)
    return finalize_part(b)


def build_ring(col, m):
    piv = (0.0, 0.0, 3.42)
    b = make_part("ring", col, piv)
    # Thick tilted gold ring (minor_r = 0.075 m so it never vanishes at game size)
    add_torus(b, m["gold"], (0.0, 0.0, 3.42), 0.94, 0.075, rot=(0.42, -0.26, 0.0))
    add_torus(b, m["violet"], (0.0, 0.0, 3.42), 0.87, 0.036, rot=(0.42, -0.26, 0.0))
    return finalize_part(b)


def build_shards(col, m):
    objs = {}
    for k in range(3):
        a = k * TAU / 3.0
        pos = (math.cos(a) * 1.02, math.sin(a) * 1.02, 2.86 + 0.16 * (k % 2))
        b = make_part(f"shard_{k}", col, (0.0, 0.0, 3.0))
        b.crystal(m["alabaster"], center=pos, length=0.42, radius=0.13, rot=(0.18, 0.12, a), sides=5)
        b.crystal(m["violet"], center=(pos[0], pos[1], pos[2] - 0.18), length=0.22, radius=0.09, rot=(PI, 0.0, a), sides=5)
        objs[f"shard_{k}"] = finalize_part(b)
    return objs


def build_team_spire(col, m):
    b = make_part("team_spire", col, (0.0, 0.0, 0.0), layer="team")
    # Outer faces of both lower spire prongs (raised proud)
    for side in (-1.0, 1.0):
        b.box(
            m["team"],
            center=(side * 0.69, 0.0, 1.62),
            size=(0.08, 0.42, 0.86),
            rot=(0.0, side * 0.08, 0.0),
            taper_top=(0.75, 0.72),
            bevel=0.016,
        )
    # Top step collar ring
    b.cyl(m["team"], center=(0.0, 0.0, 0.775), r_bot=0.92, r_top=0.88, depth=0.08, segs=14)
    return finalize_part(b)


def build_ruin(col, m):
    b = make_part("ruin_rubble", col, (0.0, 0.0, 0.0))
    b.cyl(m["stone"], center=(0.0, 0.0, 0.15), r_bot=1.42, r_top=1.24, depth=0.30, segs=14)
    b.box(m["alabaster"], center=(-0.48, -0.18, 0.42), size=(0.42, 0.56, 1.05), rot=(1.05, 0.45, 0.35), bevel=0.04)
    b.box(m["alabaster"], center=(0.56, 0.24, 0.36), size=(0.38, 0.52, 0.88), rot=(-1.12, -0.35, -0.25), bevel=0.04)
    add_torus(b, m["gold_dark"], (0.18, -0.18, 0.34), 0.72, 0.072, rot=(0.18, -0.12, 0.0))
    b.crystal(m["stone"], center=(-0.18, 0.28, 0.38), length=0.46, radius=0.22, rot=(1.15, 0.2, 0.4), sides=6)
    return finalize_part(b)


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    pl = build_prong(col, m, "prong_left", 1.0)
    pr = build_prong(col, m, "prong_right", -1.0)
    shards = build_shards(col, m)
    parts = {
        "base": build_base(col, m),
        "prong_left": pl,
        "prong_right": pr,
        "crystal": build_crystal(col, m),
        "ring": build_ring(col, m),
        "team_spire": build_team_spire(col, m),
        "ruin_rubble": build_ruin(col, m),
    }
    parts.update(shards)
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
            deg = i * 45.0
            is_ruin = clip == "ruin"
            for name, obj in parts.items():
                mat = Matrix.Translation(Vector(pivots[name]))
                hide = is_ruin and name not in ("ruin_rubble", "team_spire")
                if name == "ruin_rubble":
                    hide = not is_ruin
                if is_ruin and name == "team_spire":
                    mat = mat @ anim_kit.trs((0.0, 0.0, -0.42), (0.0, 0.0, 0.0), (0.85, 0.85, 0.35))
                elif clip == "idle":
                    if name == "crystal":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.10 * math.sin(t)), (0.0, 0.0, deg))
                    elif name == "ring":
                        mat = mat @ anim_kit.trs(rot=(0.0, 0.0, -deg))
                    elif name.startswith("shard_"):
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.08 * math.sin(t + int(name[-1]) * 2.0)), (0.0, 0.0, deg))
                elif clip == "work":
                    if name == "crystal":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.16 + 0.10 * math.sin(t)), (0.0, 0.0, deg * 2.0), (1.14, 1.14, 1.14))
                    elif name == "ring":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.12), (0.0, 0.0, -deg * 2.0))
                    elif name.startswith("shard_"):
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.14 * math.sin(t + int(name[-1]) * 2.0)), (0.0, 0.0, deg * 2.0), (1.08, 1.08, 1.08))
                elif clip == "damaged":
                    if name == "ring":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.18), (12.0, -10.0, deg * 0.5))
                    elif name == "shard_2":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -2.15), (48.0, 22.0, 0.0))
                    elif name == "crystal":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.10), (0.0, 0.0, deg * 0.5))
                elif clip == "critical":
                    if name == "prong_right":
                        mat = mat @ anim_kit.trs((-0.08, 0.0, -0.12), (8.0, -18.0, 0.0))
                    elif name == "ring":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.58), (22.0, -24.0, 0.0))
                    elif name == "crystal":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.46), (12.0, 14.0, 0.0), (0.86, 0.86, 0.86))
                    elif name.startswith("shard_"):
                        hide = name != "shard_0"
                        mat = mat @ anim_kit.trs((0.0, 0.0, -2.2), (62.0, 0.0, 0.0))
                key(obj, mat, fr, hide=hide)

            mul = (
                0.0 if is_ruin else
                (0.92 + 0.18 * math.sin(t)) if clip == "idle" else
                (1.32 + 0.24 * math.sin(t)) if clip == "work" else
                (0.75 if i % 3 else 0.25) if clip == "damaged" else
                (0.42 if i in (2, 6) else 0.08)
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
