"""Build, export (.glb), rig, and animate the Onus Flesh Gene-Vats hatchery.

Scale & orientation (art handover §3 & §5.1):
- Low organic hatchery with NO straight lines: 3 bulbous acid-lime vats of different
  sizes inside curved ivory bone ribs, dark-green chitin root base, muscular front
  birthing opening (-Y)
- ~3.5 m wide, ~2.5 m tall, grounded at Z = 0.0, front -Y, left +X
- Dedicated `team_vats` mesh with obj["layer"] = "team" in neutral #DEDEDE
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

OUT_GLB = os.path.join(REPO, "assets/models/building_gene_vats.glb")
OUT_BLEND = os.path.join(HERE, "building_gene_vats_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "chitin": kit.make_mat("Mat_Vats_Chitin", "#29462D", roughness=0.40, metallic=0.05, coat=0.35),
        "chitin_dark": kit.make_mat("Mat_Vats_ChitinDark", "#18291B", roughness=0.48, metallic=0.04),
        "flesh": kit.make_mat("Mat_Vats_Flesh", "#5B3230", roughness=0.56, metallic=0.0),
        "bone": kit.make_mat("Mat_Vats_Bone", "#D8CEB2", roughness=0.44, metallic=0.0),
        "vat": kit.make_mat(
            "Mat_Vats_Lime",
            "#70F236",
            roughness=0.18,
            metallic=0.0,
            coat=0.75,
            emission_hex="#5CE639",
            emission_strength=1.22,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.42, metallic=0.08),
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


def build_base_roots(col, m):
    b = make_part("base", col, (0.0, 0.0, 0.0))
    # Wide low organic mound
    b.sphere(m["chitin_dark"], center=(0.0, 0.0, 0.28), radii=(1.68, 1.48, 0.42), u_segs=14, v_segs=7)
    # Spreading chitin root tendrils grounded at Z = 0.0
    for k in range(7):
        a = k * TAU / 7.0 + 0.35
        pts = [
            (math.cos(a) * 1.10, math.sin(a) * 1.00, 0.34),
            (math.cos(a) * 1.48, math.sin(a) * 1.32, 0.18),
            (math.cos(a + 0.12) * 1.76, math.sin(a + 0.12) * 1.56, 0.08),
        ]
        b.tube(m["chitin"], pts, [0.22, 0.15, 0.08], segs=7)
    # Muscular circular front birthing opening (-Y)
    for k in range(12):
        a = k * TAU / 12.0
        b.sphere(m["flesh"], center=(math.cos(a) * 0.46, -1.32, 0.56 + math.sin(a) * 0.34), radii=(0.17, 0.20, 0.17), u_segs=7, v_segs=5)
    b.sphere(m["vat"], center=(0.0, -1.24, 0.56), radii=(0.36, 0.16, 0.26), u_segs=8, v_segs=6)
    return finalize_part(b)


def build_vat_pod(col, m, name, center, radii, rib_count=4):
    b = make_part(name, col, center)
    cx, cy, cz = center
    rx, ry, rz = radii
    # Bulbous glowing acid-lime vat sac
    b.sphere(m["vat"], center=center, radii=radii, u_segs=14, v_segs=9)
    # Organic chitin cup collar underneath
    b.sphere(m["chitin"], center=(cx, cy, cz - rz * 0.42), radii=(rx * 1.04, ry * 1.04, rz * 0.52), u_segs=12, v_segs=7)
    # Curved ivory bone rib cage arching around the vat
    for k in range(rib_count):
        a = k * TAU / rib_count + 0.4
        pts = []
        for s in range(6):
            u = s / 5.0
            phi = u * 1.15
            rr = 1.06 + 0.08 * math.sin(PI * u)
            pts.append((cx + math.cos(a) * rx * rr * math.cos(phi * 0.72), cy + math.sin(a) * ry * rr * math.cos(phi * 0.72), cz - rz * 0.45 + rz * 1.48 * math.sin(phi)))
        b.tube(m["bone"], pts, [0.11, 0.10, 0.085, 0.072, 0.056, 0.036], segs=6)
    return finalize_part(b)


def build_rib_loose(col, m):
    piv = (0.95, -0.45, 0.50)
    b = make_part("rib_loose", col, piv)
    pts = [(0.95, -0.45, 0.45), (1.28, -0.58, 0.92), (1.16, -0.48, 1.42), (0.86, -0.32, 1.72)]
    b.tube(m["bone"], pts, [0.12, 0.10, 0.08, 0.045], segs=6)
    return finalize_part(b)


def build_team_vats(col, m):
    b = make_part("team_vats", col, (0.0, 0.0, 0.0), layer="team")
    # Smooth curved shell caps perched cleanly atop all 3 vats
    caps = [
        ((-0.18, 0.24, 1.96), (0.58, 0.52, 0.16)),
        ((0.84, 0.10, 1.48), (0.44, 0.40, 0.14)),
        ((-0.92, -0.28, 1.24), (0.36, 0.34, 0.12)),
    ]
    for ctr, rad in caps:
        b.sphere(m["team"], center=ctr, radii=rad, u_segs=12, v_segs=6)
    return finalize_part(b)


def build_ruin(col, m):
    b = make_part("ruin_rubble", col, (0.0, 0.0, 0.0))
    b.sphere(m["chitin_dark"], center=(0.0, 0.0, 0.22), radii=(1.62, 1.40, 0.30), u_segs=12, v_segs=6)
    b.sphere(m["chitin"], center=(-0.25, 0.22, 0.34), radii=(0.76, 0.64, 0.24), u_segs=10, v_segs=5)
    b.sphere(m["chitin"], center=(0.72, 0.08, 0.28), radii=(0.56, 0.48, 0.20), u_segs=8, v_segs=5)
    for x, y, rx, ry in [(-0.8, -0.4, 0.5, 0.3), (0.9, -0.3, -0.4, 0.6), (0.2, 0.8, 0.7, -0.2), (-0.5, 0.7, -0.5, -0.4)]:
        b.crystal(m["bone"], center=(x, y, 0.42), length=0.68, radius=0.09, rot=(rx, ry, 0.0), sides=5)
    return finalize_part(b)


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    parts = {
        "base": build_base_roots(col, m),
        "vat_main": build_vat_pod(col, m, "vat_main", (-0.18, 0.24, 1.12), (0.86, 0.78, 0.84), rib_count=5),
        "vat_mid": build_vat_pod(col, m, "vat_mid", (0.84, 0.10, 0.84), (0.64, 0.58, 0.64), rib_count=4),
        "vat_small": build_vat_pod(col, m, "vat_small", (-0.92, -0.28, 0.70), (0.50, 0.46, 0.52), rib_count=3),
        "rib_loose": build_rib_loose(col, m),
        "team_vats": build_team_vats(col, m),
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
                hide = is_ruin and name not in ("ruin_rubble", "team_vats")
                if name == "ruin_rubble":
                    hide = not is_ruin
                if is_ruin and name == "team_vats":
                    mat = mat @ anim_kit.trs((0.0, 0.0, -1.05), (4.0, -6.0, 0.0), (0.88, 0.88, 0.55))
                elif clip == "idle":
                    if name == "vat_main":
                        s = 1.0 + 0.05 * math.sin(t)
                        mat = mat @ anim_kit.trs(scale=(s, s, 1.0 + 0.06 * math.sin(t)))
                    elif name == "vat_mid":
                        s = 1.0 + 0.06 * math.sin(t + 2.1)
                        mat = mat @ anim_kit.trs(scale=(s, s, s))
                    elif name == "vat_small":
                        s = 1.0 + 0.06 * math.sin(t + 4.2)
                        mat = mat @ anim_kit.trs(scale=(s, s, s))
                elif clip == "work":
                    if name == "vat_main":
                        s = 1.0 + 0.10 * math.sin(t)
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.04 * math.sin(2 * t)), (3.0 * math.sin(2 * t), 2.0 * math.cos(2 * t), 0.0), (s, s, 1.0 + 0.12 * math.cos(t)))
                    elif name == "vat_mid":
                        s = 1.0 + 0.09 * math.sin(t + 2.0)
                        mat = mat @ anim_kit.trs(scale=(s, s, s))
                    elif name == "vat_small":
                        s = 1.0 + 0.09 * math.sin(t + 4.0)
                        mat = mat @ anim_kit.trs(scale=(s, s, s))
                elif clip == "damaged":
                    if name == "rib_loose":
                        mat = mat @ anim_kit.trs((0.18, -0.08, -0.10), (18.0, 28.0, 12.0))
                    elif name == "vat_mid":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.18), (6.0, 12.0, 0.0), (0.86, 0.86, 0.72))
                elif clip == "critical":
                    if name == "rib_loose":
                        mat = mat @ anim_kit.trs((0.36, -0.18, -0.26), (38.0, 52.0, 24.0))
                    elif name == "vat_mid":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.34), (10.0, 22.0, 0.0), (0.76, 0.76, 0.50))
                    elif name == "vat_small":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.28), (-12.0, -18.0, 0.0), (0.78, 0.78, 0.54))
                key(obj, mat, fr, hide=hide)

            mul = (
                0.0 if is_ruin else
                (0.90 + 0.18 * math.sin(t)) if clip == "idle" else
                (1.22 + 0.30 * math.sin(t)) if clip == "work" else
                (0.70 if i % 3 else 0.25) if clip == "damaged" else
                (0.36 if i in (0, 4) else 0.08)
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
