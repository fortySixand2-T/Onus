"""Build, export (.glb), and animate the Onus Alloy resource deposit.

No `_team` layer. 4 still 1-frame states: full(1), half(11), low(21), empty(31).
~2.5 m wide, ~1.4 m tall cluster of chunky golden metal crystals bursting from
cracked dark-grey rock.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "../../../.."))
GEN_BUILDERS = os.path.join(REPO, "assets/art/blender/onus-generals/builders")
GEN_ANIM = os.path.join(REPO, "assets/art/blender/onus-generals/anim")
for p in (GEN_BUILDERS, GEN_ANIM):
    if p not in sys.path:
        sys.path.insert(0, p)

import anim_kit
import kit

OUT_GLB = os.path.join(REPO, "assets/models/node_alloy.glb")
OUT_BLEND = os.path.join(HERE, "node_alloy_anim.blend")


def make_materials():
    return {
        "rock": kit.make_mat("Mat_Alloy_Rock", "#36383D", roughness=0.82, metallic=0.06),
        "rock_dark": kit.make_mat("Mat_Alloy_RockDark", "#23252A", roughness=0.88, metallic=0.04),
        "alloy": kit.make_mat(
            "Mat_Alloy_Gold",
            "#F0C43C",
            roughness=0.20,
            metallic=0.92,
            emission_hex="#E6A924",
            emission_strength=0.38,
        ),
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


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    rock = make_part("rock_mound", col, (0.0, 0.0, 0.0))
    rock.sphere(m["rock_dark"], center=(0.0, 0.0, 0.16), radii=(1.24, 1.08, 0.34), u_segs=10, v_segs=5, smooth=False)
    for x, y, z, sz, rot in [
        (-0.68, -0.34, 0.22, (0.64, 0.56, 0.36), (0.18, 0.24, 0.4)),
        (0.72, -0.26, 0.20, (0.58, 0.52, 0.32), (-0.22, -0.18, -0.5)),
        (-0.18, 0.62, 0.24, (0.72, 0.58, 0.38), (0.25, -0.12, 0.2)),
        (0.42, 0.54, 0.18, (0.52, 0.48, 0.28), (-0.16, 0.28, -0.3)),
    ]:
        rock.box(m["rock"], center=(x, y, z), size=sz, rot=rot, bevel=0.06)
    rock_obj = finalize_part(rock)

    # Tier 1: small base nuggets (visible in full, half, low)
    low = make_part("ore_low", col, (0.0, 0.0, 0.0))
    for x, y, z, l, r, rot in [
        (-0.10, -0.05, 0.42, 0.48, 0.22, (0.12, -0.18, 0.2)),
        (0.32, -0.16, 0.32, 0.34, 0.16, (-0.28, 0.32, -0.4)),
        (-0.46, 0.18, 0.30, 0.32, 0.15, (0.34, -0.26, 0.5)),
        (0.18, 0.34, 0.28, 0.28, 0.14, (-0.30, -0.22, 0.1)),
        (-0.74, -0.56, 0.14, 0.22, 0.12, (0.6, 0.3, 0.2)),
        (0.82, -0.42, 0.12, 0.20, 0.11, (-0.5, 0.4, -0.2)),
    ]:
        low.crystal(m["alloy"], center=(x, y, z), length=l, radius=r, rot=rot, sides=5)
    low_obj = finalize_part(low)

    # Tier 2: medium side slabs (visible in full, half)
    half = make_part("ore_half", col, (0.0, 0.0, 0.0))
    for x, y, z, l, r, rot in [
        (0.46, -0.10, 0.62, 0.72, 0.28, (-0.22, 0.34, 0.18)),
        (-0.52, -0.08, 0.58, 0.68, 0.26, (0.20, -0.36, -0.15)),
        (-0.12, 0.42, 0.66, 0.74, 0.28, (-0.34, -0.14, 0.4)),
    ]:
        half.crystal(m["alloy"], center=(x, y, z), length=l, radius=r, rot=rot, sides=5)
    half_obj = finalize_part(half)

    # Tier 3: tallest central crystal crown (visible in full only)
    full = make_part("ore_full", col, (0.0, 0.0, 0.0))
    full.crystal(m["alloy"], center=(0.04, 0.02, 0.90), length=0.98, radius=0.36, rot=(0.10, -0.08, 0.22), sides=6)
    full.crystal(m["alloy"], center=(0.30, 0.22, 0.78), length=0.68, radius=0.25, rot=(-0.24, 0.28, -0.3), sides=5)
    full.crystal(m["alloy"], center=(-0.28, -0.24, 0.68), length=0.62, radius=0.23, rot=(0.28, -0.22, 0.4), sides=5)
    full_obj = finalize_part(full)

    parts = {"rock_mound": rock_obj, "ore_low": low_obj, "ore_half": half_obj, "ore_full": full_obj}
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

    states = [
        ("full", 1, {"rock_mound", "ore_low", "ore_half", "ore_full"}),
        ("half", 11, {"rock_mound", "ore_low", "ore_half"}),
        ("low", 21, {"rock_mound", "ore_low"}),
        ("empty", 31, {"rock_mound"}),
    ]
    for name, frame, visible in states:
        scene.timeline_markers.new(name, frame=frame)
        for pname, obj in parts.items():
            hide = pname not in visible
            obj.hide_render = obj.hide_viewport = hide
            obj.keyframe_insert("hide_render", frame=frame)
            obj.keyframe_insert("hide_viewport", frame=frame)

    scene.frame_start = 1
    scene.frame_end = 32
    scene.frame_set(1)
    os.makedirs(HERE, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, compress=True)
    tris = sum(len(p.vertices) - 2 for o in parts.values() for p in o.data.polygons)
    return {"glb": OUT_GLB, "blend": OUT_BLEND, "tris": tris, "parts": sorted(parts.keys())}


if __name__ == "__main__" or True:
    result = main()
    print("BUILT", result)
