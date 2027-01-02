"""Build, export (.glb), rig, and animate the Onus Ley-Well capture fissure.

Scale & orientation (art handover §3 & §5.2):
- Broken ring of 7 ancient carved stones around a glowing violet fissure, rising
  arcane column, 5 jagged floating rock shards
- ~2.8 m wide, ~2.1 m tall, grounded at Z = 0.0, front -Y, left +X
- Dedicated `team_well` mesh with obj["layer"] = "team" in neutral #DEDEDE
  (rune faces tinted dynamically by holder's `well_color`)
- Timeline markers: idle(1, 8f), held(11, 8f), contested(21, 8f)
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

OUT_GLB = os.path.join(REPO, "assets/models/node_ley_well.glb")
OUT_BLEND = os.path.join(HERE, "node_ley_well_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "stone": kit.make_mat("Mat_Well_Stone", "#4B4A50", roughness=0.76, metallic=0.06),
        "stone_dark": kit.make_mat("Mat_Well_StoneDark", "#28272D", roughness=0.84, metallic=0.05),
        "violet": kit.make_mat(
            "Mat_Well_Violet",
            "#9A52FF",
            roughness=0.18,
            metallic=0.04,
            emission_hex="#8C42F5",
            emission_strength=1.22,
        ),
        "column": kit.make_mat(
            "Mat_Well_Column",
            "#C89BFF",
            roughness=0.15,
            metallic=0.0,
            emission_hex="#9A52FF",
            emission_strength=1.35,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.40, metallic=0.10),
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


def build_ring_and_pit(col, m):
    b = make_part("ring_base", col, (0.0, 0.0, 0.0))
    # Cracked dark stone ground lip
    b.cyl(m["stone_dark"], center=(0.0, 0.0, 0.06), r_bot=1.42, r_top=1.36, depth=0.12, segs=14)
    # Glowing violet fissure pit core
    b.cyl(m["violet"], center=(0.0, 0.0, 0.11), r_bot=0.84, r_top=0.78, depth=0.06, segs=14)
    # Broken ring of 7 ancient carved stones
    for k in range(7):
        a = k * TAU / 7.0 + 0.18
        r = 1.12 + 0.06 * math.sin(k * 2.1)
        h = 0.42 + 0.24 * ((k * 3) % 4) / 3.0
        tilt = 0.10 * math.cos(k * 1.7)
        b.box(
            m["stone"],
            center=(math.cos(a) * r, math.sin(a) * r, h * 0.5),
            size=(0.56, 0.36, h),
            rot=(tilt, 0.0, a + PI / 2),
            taper_top=(0.76, 0.78),
            bevel=0.04,
        )
    return finalize_part(b)


def build_team_runes(col, m):
    b = make_part("team_well", col, (0.0, 0.0, 0.0), layer="team")
    # Smooth light-grey rune plates seated atop each of the 7 ring stones
    for k in range(7):
        a = k * TAU / 7.0 + 0.18
        r = 1.12 + 0.06 * math.sin(k * 2.1)
        h = 0.42 + 0.24 * ((k * 3) % 4) / 3.0
        tilt = 0.10 * math.cos(k * 1.7)
        b.box(
            m["team"],
            center=(math.cos(a) * r, math.sin(a) * r, h + 0.03),
            size=(0.34, 0.22, 0.06),
            rot=(tilt, 0.0, a + PI / 2),
            bevel=0.012,
        )
    return finalize_part(b)


def build_column(col, m):
    piv = (0.0, 0.0, 0.14)
    b = make_part("light_column", col, piv)
    b.cyl(m["column"], center=(0.0, 0.0, 1.04), r_bot=0.38, r_top=0.14, depth=1.80, segs=12)
    b.crystal(m["violet"], center=(0.0, 0.0, 1.18), length=0.62, radius=0.22, sides=6)
    return finalize_part(b)


def build_shards(col, m):
    objs = {}
    for k in range(5):
        a = k * TAU / 5.0
        r = 0.68 + 0.14 * (k % 2)
        z = 0.96 + 0.26 * (k % 3)
        b = make_part(f"shard_{k}", col, (0.0, 0.0, 1.0))
        b.crystal(m["stone"], center=(math.cos(a) * r, math.sin(a) * r, z), length=0.40, radius=0.14, rot=(0.24, 0.18, a), sides=5)
        b.crystal(m["violet"], center=(math.cos(a) * r, math.sin(a) * r, z - 0.18), length=0.22, radius=0.09, rot=(PI, 0.0, a), sides=5)
        objs[f"shard_{k}"] = finalize_part(b)
    return objs


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    parts = {
        "ring_base": build_ring_and_pit(col, m),
        "team_well": build_team_runes(col, m),
        "light_column": build_column(col, m),
    }
    parts.update(build_shards(col, m))
    pivots = {n: tuple(o.location) for n, o in parts.items()}
    root = bpy.data.objects.new("root", None)
    col.objects.link(root)
    for o in parts.values():
        o.parent = root

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts.values():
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
                    emitters.append((mat.name, glow, glow.default_value, col_in, tuple(col_in.default_value)))

    def key(obj, matrix, frame, hide=False):
        loc, q, scale = matrix.decompose()
        q.make_compatible(obj.rotation_quaternion)
        obj.location, obj.rotation_quaternion, obj.scale = loc, q, scale
        for path in ("location", "rotation_quaternion", "scale"):
            obj.keyframe_insert(path, frame=frame)
        obj.hide_render = obj.hide_viewport = hide
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)

    clips = [("idle", 1, 8), ("held", 11, 8), ("contested", 21, 8)]
    for clip, start, count in clips:
        scene.timeline_markers.new(clip, frame=start)
        for i in range(count):
            fr = start + i
            t = i * TAU / 8.0
            deg = i * 45.0
            for name, obj in parts.items():
                mat = Matrix.Translation(Vector(pivots[name]))
                hide = False
                if name == "light_column":
                    if clip == "idle":
                        s = 0.62 + 0.14 * math.sin(t)
                        mat = mat @ anim_kit.trs(scale=(0.55, 0.55, s))
                    elif clip == "held":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.08 * math.sin(t)), (0.0, 0.0, deg), (1.0, 1.0, 1.06))
                    else:
                        sx = 1.15 if i % 2 == 0 else 0.72
                        mat = mat @ anim_kit.trs((0.06 * math.sin(i * 2.3), 0.06 * math.cos(i * 2.7), 0.0), (0.0, 0.0, deg * 1.5), (sx, sx, 0.92 + 0.22 * (i % 2)))
                elif name.startswith("shard_"):
                    idx = int(name[-1])
                    if clip == "idle":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.10 * math.sin(t + idx * 1.2)), (0.0, 0.0, deg * 0.5))
                    elif clip == "held":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.14 * math.sin(t + idx * 1.2)), (0.0, 0.0, deg))
                    else:
                        jitter = 0.11 * (1.0 if (i + idx) % 2 == 0 else -1.0)
                        mat = mat @ anim_kit.trs((jitter, -jitter * 0.8, 0.12 * math.sin(i * 2.4 + idx)), (jitter * 120.0, -jitter * 90.0, deg * 1.5))
                key(obj, mat, fr, hide=hide)

            mul = (
                (0.75 + 0.20 * math.sin(t)) if clip == "idle" else
                (1.25 + 0.15 * math.sin(t)) if clip == "held" else
                (1.55 if i % 2 == 0 else 0.35)
            )
            for mname, glow, base_s, col_in, lit in emitters:
                m_val = mul * (0.45 if (clip == "idle" and "Column" in mname) else 1.0)
                glow.default_value = base_s * m_val
                dim = 0.25 + 0.75 * min(1.0, m_val)
                col_in.default_value = (lit[0] * dim, lit[1] * dim, lit[2] * dim, 1.0)
                glow.keyframe_insert("default_value", frame=fr)
                col_in.keyframe_insert("default_value", frame=fr)

    scene.frame_start = 1
    scene.frame_end = 30
    scene.frame_set(1)
    os.makedirs(HERE, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
    tris = sum(len(p.vertices) - 2 for o in parts.values() for p in o.data.polygons)
    return {"glb": OUT_GLB, "blend": OUT_BLEND, "tris": tris, "parts": sorted(parts.keys())}


if __name__ == "__main__" or True:
    result = main()
    print("BUILT", result)
