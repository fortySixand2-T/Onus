"""Build, export (.glb), rig, and animate the Onus HQ fortress keep.

Scale & orientation (art handover §3 & §5.1):
- Neutral octagonal stepped stone-and-iron keep, ~4.1 m wide, ~3.85 m tall
- Grounded at Z = 0.0, front -Y, left +X, no plinth/floor
- Dedicated `team_hq` mesh with obj["layer"] = "team" in neutral #DEDEDE
- Timeline markers: idle(1, 8f), work(11, 8f), damaged(21, 8f), critical(31, 8f), ruin(41, 1f)

Outputs:
- assets/models/building_hq.glb
- assets/art/blender/onus-base/building_hq_anim.blend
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

OUT_GLB = os.path.join(REPO, "assets/models/building_hq.glb")
OUT_BLEND = os.path.join(HERE, "building_hq_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "stone": kit.make_mat("Mat_HQ_Stone", "#5A5855", roughness=0.72, metallic=0.06),
        "stone_dark": kit.make_mat("Mat_HQ_StoneDark", "#363535", roughness=0.78, metallic=0.08),
        "iron": kit.make_mat("Mat_HQ_Iron", "#2C3037", roughness=0.46, metallic=0.78),
        "brass": kit.make_mat("Mat_HQ_Brass", "#BD903D", roughness=0.32, metallic=0.88),
        "lantern": kit.make_mat(
            "Mat_HQ_Lantern",
            "#FFE6A8",
            roughness=0.18,
            metallic=0.05,
            emission_hex="#FFD57A",
            emission_strength=1.40,
        ),
        "gate_glow": kit.make_mat(
            "Mat_HQ_GateGlow",
            "#FFCF75",
            roughness=0.25,
            metallic=0.0,
            emission_hex="#FFC14D",
            emission_strength=1.20,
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


def build_base_keep(col, m):
    b = make_part("keep", col, (0.0, 0.0, 0.0))
    # Stepped octagonal stone-and-iron plinth foundation
    b.cyl(m["stone_dark"], center=(0.0, 0.0, 0.16), r_bot=2.12, r_top=2.02, depth=0.32, rot=(0.0, 0.0, PI / 8), segs=8)
    b.cyl(m["iron"], center=(0.0, 0.0, 0.36), r_bot=1.94, r_top=1.88, depth=0.14, rot=(0.0, 0.0, PI / 8), segs=8)
    # Main octagonal fortress body
    b.cyl(m["stone"], center=(0.0, 0.0, 1.04), r_bot=1.74, r_top=1.58, depth=1.26, rot=(0.0, 0.0, PI / 8), segs=8)
    # Upper crenellated iron parapet collar
    b.cyl(m["iron"], center=(0.0, 0.0, 1.72), r_bot=1.66, r_top=1.58, depth=0.22, rot=(0.0, 0.0, PI / 8), segs=8)
    b.cyl(m["brass"], center=(0.0, 0.0, 1.84), r_bot=1.50, r_top=1.42, depth=0.08, rot=(0.0, 0.0, PI / 8), segs=8)
    # Four thick corner buttresses framing the diagonals
    for k in range(4):
        a = PI / 4 + k * PI / 2
        bx = math.cos(a) * 1.56
        by = math.sin(a) * 1.56
        b.box(m["stone_dark"], center=(bx, by, 0.96), size=(0.72, 0.72, 1.64), rot=(0.0, 0.0, a), taper_top=(0.80, 0.80), bevel=0.06)
        b.box(m["iron"], center=(bx, by, 1.82), size=(0.62, 0.62, 0.18), rot=(0.0, 0.0, a), bevel=0.03)
    # Wide front arched gate frame (-Y)
    b.box(m["iron"], center=(0.0, -1.62, 0.78), size=(1.22, 0.42, 1.24), bevel=0.04)
    b.box(m["stone_dark"], center=(0.0, -1.78, 1.38), size=(1.32, 0.30, 0.24), bevel=0.04)
    b.box(m["brass"], center=(0.0, -1.84, 1.48), size=(0.88, 0.18, 0.10), bevel=0.02)
    # Recessed gate interior light panel
    b.box(m["gate_glow"], center=(0.0, -1.66, 0.62), size=(0.82, 0.12, 0.90), bevel=0.01)
    # Front stone ramp for Workers
    b.box(m["stone_dark"], center=(0.0, -1.98, 0.10), size=(1.18, 0.56, 0.20), rot=(0.24, 0.0, 0.0), bevel=0.03)
    # Side ore chute (+X) with hopper lip
    b.box(m["iron"], center=(1.76, 0.08, 0.76), size=(0.68, 0.72, 0.58), rot=(0.0, 0.30, 0.0), bevel=0.04)
    b.box(m["brass"], center=(1.98, 0.08, 0.96), size=(0.44, 0.66, 0.12), rot=(0.0, 0.30, 0.0), bevel=0.02)
    return finalize_part(b)


def build_gate_doors(col, m):
    l = make_part("door_left", col, (-0.42, -1.74, 0.64))
    l.box(m["iron"], center=(-0.21, -1.76, 0.64), size=(0.40, 0.10, 0.94), bevel=0.02)
    l.box(m["brass"], center=(-0.06, -1.82, 0.64), size=(0.06, 0.04, 0.86), bevel=0.01)
    r = make_part("door_right", col, (0.42, -1.74, 0.64))
    r.box(m["iron"], center=(0.21, -1.76, 0.64), size=(0.40, 0.10, 0.94), bevel=0.02)
    r.box(m["brass"], center=(0.06, -1.82, 0.64), size=(0.06, 0.04, 0.86), bevel=0.01)
    return finalize_part(l), finalize_part(r)


def build_roof_panels(col, m):
    # Central turret tower base & two detachable damageable roof/parapet panels
    tower = make_part("tower", col, (0.0, 0.0, 1.80))
    tower.cyl(m["stone"], center=(0.0, 0.0, 2.34), r_bot=0.92, r_top=0.74, depth=1.08, rot=(0.0, 0.0, PI / 8), segs=8)
    tower.cyl(m["iron"], center=(0.0, 0.0, 2.90), r_bot=0.82, r_top=0.78, depth=0.18, rot=(0.0, 0.0, PI / 8), segs=8)

    p1 = make_part("panel_a", col, (1.12, -1.12, 1.84))
    p1.box(m["iron"], center=(1.12, -1.12, 1.88), size=(0.62, 0.62, 0.16), rot=(0.0, 0.0, -PI / 4), bevel=0.03)
    p2 = make_part("panel_b", col, (-1.12, 1.12, 1.84))
    p2.box(m["iron"], center=(-1.12, 1.12, 1.88), size=(0.62, 0.62, 0.16), rot=(0.0, 0.0, -PI / 4), bevel=0.03)
    return finalize_part(tower), finalize_part(p1), finalize_part(p2)


def build_beacon(col, m):
    piv = (0.0, 0.0, 3.00)
    b = make_part("beacon", col, piv)
    # Rotating warm-white lantern cage & crown cap
    b.cyl(m["lantern"], center=(0.0, 0.0, 3.30), r_bot=0.38, r_top=0.38, depth=0.52, segs=8)
    for k in range(4):
        a = k * PI / 2
        b.box(m["iron"], center=(math.cos(a) * 0.42, math.sin(a) * 0.42, 3.30), size=(0.08, 0.12, 0.58), rot=(0.0, 0.0, a), bevel=0.014)
    b.cyl(m["brass"], center=(0.0, 0.0, 3.04), r_bot=0.54, r_top=0.46, depth=0.14, segs=8)
    b.cyl(m["iron"], center=(0.0, 0.0, 3.64), r_bot=0.52, r_top=0.18, depth=0.28, segs=8)
    b.sphere(m["brass"], center=(0.0, 0.0, 3.82), radii=(0.11, 0.11, 0.12), u_segs=8, v_segs=6)
    return finalize_part(b)


def build_team_hq(col, m):
    b = make_part("team_hq", col, (0.0, 0.0, 0.0), layer="team")
    # Flat broad roof panels on octagonal parapet deck (raised 0.035 m proud)
    for k in range(4):
        a = PI / 4 + k * PI / 2
        tx = math.cos(a) * 1.56
        ty = math.sin(a) * 1.56
        b.box(m["team"], center=(tx, ty, 1.94), size=(0.48, 0.48, 0.07), rot=(0.0, 0.0, a), bevel=0.015)
    for k in range(4):
        a = k * PI / 2
        tx = math.cos(a) * 1.16
        ty = math.sin(a) * 1.16
        b.box(m["team"], center=(tx, ty, 1.88), size=(0.56, 0.34, 0.07), rot=(0.0, 0.0, a + PI / 2), bevel=0.015)
    # Front gate banner plate
    b.box(m["team"], center=(0.0, -1.94, 1.36), size=(0.76, 0.06, 0.24), bevel=0.012)
    # Beacon collar ring
    b.cyl(m["team"], center=(0.0, 0.0, 2.99), r_bot=0.72, r_top=0.68, depth=0.08, segs=8)
    return finalize_part(b)


def build_ruin_rubble(col, m):
    b = make_part("ruin_rubble", col, (0.0, 0.0, 0.0))
    b.cyl(m["stone_dark"], center=(0.0, 0.0, 0.14), r_bot=2.04, r_top=1.84, depth=0.28, rot=(0.0, 0.0, PI / 8), segs=8)
    blocks = [
        (-0.8, -0.5, 0.36, (0.8, 0.6, 0.45), (0.18, 0.12, 0.3)),
        (0.9, -0.3, 0.34, (0.7, 0.7, 0.42), (-0.14, 0.20, -0.4)),
        (-0.3, 0.8, 0.42, (0.9, 0.7, 0.52), (0.22, -0.15, 0.5)),
        (0.5, 0.7, 0.30, (0.8, 0.5, 0.38), (-0.25, -0.18, -0.2)),
        (0.1, -0.1, 0.32, (0.72, 0.72, 0.36), (0.35, 0.22, 0.4)),
    ]
    for x, y, z, sz, rot in blocks:
        b.box(m["stone"], center=(x, y, z), size=sz, rot=rot, bevel=0.05)
    b.cyl(m["iron"], center=(0.35, -0.25, 0.42), r_bot=0.46, r_top=0.16, depth=0.26, rot=(1.1, 0.3, 0.5), segs=8)
    return finalize_part(b)


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    keep = build_base_keep(col, m)
    dl, dr = build_gate_doors(col, m)
    tower, p1, p2 = build_roof_panels(col, m)
    beacon = build_beacon(col, m)
    team = build_team_hq(col, m)
    rubble = build_ruin_rubble(col, m)

    parts = {
        "keep": keep,
        "door_left": dl,
        "door_right": dr,
        "tower": tower,
        "panel_a": p1,
        "panel_b": p2,
        "beacon": beacon,
        "team_hq": team,
        "ruin_rubble": rubble,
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

    def set_emit(frame, lantern_mul, gate_mul):
        for mname, glow, base_s, col_in, lit in emitters:
            mul = gate_mul if "Gate" in mname else lantern_mul
            glow.default_value = base_s * mul
            dim = 0.25 + 0.75 * min(1.0, mul)
            col_in.default_value = (lit[0] * dim, lit[1] * dim, lit[2] * dim, 1.0)
            glow.keyframe_insert("default_value", frame=frame)
            col_in.keyframe_insert("default_value", frame=frame)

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
                hide = is_ruin and name not in ("ruin_rubble", "team_hq")
                if name == "ruin_rubble":
                    hide = not is_ruin
                if is_ruin and name == "team_hq":
                    mat = mat @ anim_kit.trs((0.0, 0.0, -1.55), (6.0, -5.0, 12.0), (0.85, 0.85, 0.45))
                elif clip == "idle":
                    if name == "beacon":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.04 * math.sin(t)), (0.0, 0.0, deg))
                elif clip == "work":
                    if name == "beacon":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.08 * math.sin(t)), (0.0, 0.0, deg * 2.0))
                    elif name == "door_left":
                        mat = mat @ anim_kit.trs((-0.26, 0.0, 0.0))
                    elif name == "door_right":
                        mat = mat @ anim_kit.trs((0.26, 0.0, 0.0))
                elif clip == "damaged":
                    if name == "panel_a":
                        mat = mat @ anim_kit.trs((0.08, -0.05, -0.08), (16.0, -18.0, 12.0))
                    elif name == "beacon":
                        mat = mat @ anim_kit.trs((0.0, 0.0, 0.0), (4.0, 0.0, deg * 0.5))
                elif clip == "critical":
                    if name == "panel_a":
                        mat = mat @ anim_kit.trs((0.18, -0.10, -0.22), (34.0, -28.0, 22.0))
                    elif name == "panel_b":
                        mat = mat @ anim_kit.trs((-0.14, 0.12, -0.18), (-28.0, 22.0, -18.0))
                    elif name == "tower":
                        mat = mat @ anim_kit.trs((0.0, 0.0, -0.06), (6.0, -8.0, 0.0))
                    elif name == "beacon":
                        mat = mat @ anim_kit.trs((0.06, -0.04, -0.08), (12.0, -14.0, deg * 0.25))
                key(obj, mat, fr, hide=hide)

            if clip == "idle":
                set_emit(fr, 0.90 + 0.18 * math.sin(t), 0.35)
            elif clip == "work":
                set_emit(fr, 1.35 + 0.25 * math.sin(t), 1.35 + 0.25 * math.cos(t))
            elif clip == "damaged":
                flick = 0.72 if i % 3 else 0.28
                set_emit(fr, flick, 0.22)
            elif clip == "critical":
                flick = 0.40 if i in (1, 4, 6) else 0.08
                set_emit(fr, flick, 0.05)
            else:
                set_emit(fr, 0.0, 0.0)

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
