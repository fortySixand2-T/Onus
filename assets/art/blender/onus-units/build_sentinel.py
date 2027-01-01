"""Build, export (.glb), rig, and animate the Onus Sentinel scout mech.

Scale & orientation (art handover §3):
- ~1.72 m tall, ~1.25 m wide agile reverse-jointed bipedal war-frame (no plinth)
- 3-toed talon feet grounded at Z = 0.0, centred on (0, 0, 0), front -Y, left +X
- dedicated `team_plates` mesh with obj["layer"] = "team" in neutral light grey
  (#DEDEDE) raised 0.024 m proud of the upper shoulder deck & cockpit ridge

Outputs:
- assets/models/sentinel.glb
- assets/art/blender/onus-units/sentinel_anim.blend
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

OUT_GLB = os.path.join(REPO, "assets/models/sentinel.glb")
OUT_BLEND = os.path.join(HERE, "sentinel_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "steel": kit.make_mat("Mat_Sentinel_Steel", "#8D9298", roughness=0.36, metallic=0.72),
        "gunmetal": kit.make_mat("Mat_Sentinel_Gunmetal", "#3A3F47", roughness=0.44, metallic=0.80),
        "dark": kit.make_mat("Mat_Sentinel_Dark", "#20242A", roughness=0.52, metallic=0.70),
        "brass": kit.make_mat("Mat_Sentinel_Brass", "#C0933D", roughness=0.32, metallic=0.88),
        "visor": kit.make_mat(
            "Mat_Sentinel_Visor",
            "#F5A623",
            roughness=0.22,
            metallic=0.05,
            emission_hex="#FF9D1C",
            emission_strength=1.22,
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


def build_torso(col, m):
    piv = (0.0, 0.0, 0.96)
    b = make_part("torso", col, piv)
    # Pelvis hub & armored hip axle
    b.box(m["gunmetal"], center=(0.0, 0.02, 0.88), size=(0.44, 0.34, 0.22), taper_top=(0.86, 0.88), bevel=0.03)
    b.cyl(m["dark"], center=(0.0, 0.02, 0.86), r_bot=0.095, r_top=0.095, depth=0.66, rot=(0.0, PI / 2, 0.0), segs=10)
    for side in (-1.0, 1.0):
        b.cyl(m["brass"], center=(side * 0.33, 0.02, 0.86), r_bot=0.072, r_top=0.072, depth=0.05, rot=(0.0, PI / 2, 0.0), segs=10)

    # Waist spine hydraulics
    b.box(m["dark"], center=(0.0, 0.03, 1.05), size=(0.24, 0.26, 0.22), bevel=0.02)

    # Main forward-pitched agile cockpit wedge (-Y front)
    b.box(m["gunmetal"], center=(0.0, -0.02, 1.28), size=(0.64, 0.82, 0.34), rot=(0.10, 0.0, 0.0), taper_top=(0.76, 0.80), bevel=0.04, bevel_segs=2)
    b.box(m["steel"], center=(0.0, -0.08, 1.44), size=(0.50, 0.68, 0.16), rot=(0.14, 0.0, 0.0), taper_top=(0.74, 0.72), bevel=0.03)
    # Forward nose prow & recessed glowing amber visor slit
    b.box(m["steel"], center=(0.0, -0.44, 1.29), size=(0.38, 0.26, 0.20), rot=(0.24, 0.0, 0.0), taper_top=(0.78, 0.72), bevel=0.026)
    b.box(m["dark"], center=(0.0, -0.46, 1.19), size=(0.32, 0.16, 0.10), rot=(0.12, 0.0, 0.0), bevel=0.015)
    b.box(m["visor"], center=(0.0, -0.54, 1.26), size=(0.26, 0.05, 0.058), rot=(0.16, 0.0, 0.0), bevel=0.008)

    # Wide swept scout shoulder cowlings
    for side in (-1.0, 1.0):
        b.box(
            m["steel"],
            center=(side * 0.44, 0.04, 1.42),
            size=(0.36, 0.56, 0.14),
            rot=(0.06, side * 0.20, 0.0),
            taper_top=(0.82, 0.84),
            bevel=0.026,
        )
        # Shoulder weapon drum housing
        b.cyl(
            m["dark"],
            center=(side * 0.44, 0.02, 1.26),
            r_bot=0.14,
            r_top=0.14,
            depth=0.16,
            rot=(0.0, PI / 2, 0.0),
            segs=10,
        )
        b.cyl(
            m["brass"],
            center=(side * 0.53, 0.02, 1.26),
            r_bot=0.075,
            r_top=0.075,
            depth=0.04,
            rot=(0.0, PI / 2, 0.0),
            segs=8,
        )
        # Rear twin armored thruster vents
        b.box(m["dark"], center=(side * 0.18, 0.40, 1.38), size=(0.16, 0.24, 0.20), rot=(-0.22, 0.0, 0.0), bevel=0.02)
        b.box(m["visor"], center=(side * 0.18, 0.52, 1.37), size=(0.09, 0.035, 0.08), rot=(-0.22, 0.0, 0.0), bevel=0.006)
        # Swept top stabilizer fins
        b.box(m["gunmetal"], center=(side * 0.20, 0.26, 1.56), size=(0.06, 0.28, 0.15), rot=(-0.38, 0.0, 0.0), taper_top=(0.5, 0.65), bevel=0.01)

    return finalize_part(b)


def build_team_plates(col, m):
    """Broad upper shoulder plates and central cockpit ridge raised 0.024 m proud."""
    piv = (0.0, 0.0, 0.96)
    b = make_part("team_plates", col, piv, layer="team")
    for side in (-1.0, 1.0):
        b.box(
            m["team"],
            center=(side * 0.44, 0.04, 1.515),
            size=(0.28, 0.42, 0.045),
            rot=(0.06, side * 0.20, 0.0),
            bevel=0.012,
        )
        # Forward shoulder bevel accent stripe
        b.box(
            m["team"],
            center=(side * 0.24, -0.18, 1.525),
            size=(0.12, 0.28, 0.042),
            rot=(0.14, 0.0, -side * 0.16),
            bevel=0.010,
        )
    # Bold central cockpit crest slab
    b.box(
        m["team"],
        center=(0.0, -0.08, 1.545),
        size=(0.22, 0.48, 0.045),
        rot=(0.14, 0.0, 0.0),
        bevel=0.012,
    )
    return finalize_part(b)


def build_rotary_gun(col, m, name, side):
    piv = (side * 0.56, 0.02, 1.24)
    b = make_part(name, col, piv)
    x, y, z = piv
    # Gun pod receiver housing
    b.box(m["gunmetal"], center=(x, y - 0.08, z), size=(0.18, 0.42, 0.19), bevel=0.024)
    # Underslung ammo drum
    b.cyl(m["dark"], center=(x + side * 0.04, y + 0.02, z - 0.13), r_bot=0.085, r_top=0.085, depth=0.14, rot=(0.0, PI / 2, 0.0), segs=10)
    b.cyl(m["brass"], center=(x + side * 0.11, y + 0.02, z - 0.13), r_bot=0.055, r_top=0.055, depth=0.025, rot=(0.0, PI / 2, 0.0), segs=8)
    # Rotary barrel cluster (4 chunky barrels readable at battle zoom)
    for k in range(4):
        a = k * TAU / 4.0 + PI / 4.0
        bx = x + math.cos(a) * 0.046
        bz = z + math.sin(a) * 0.046
        b.cyl(m["steel"], center=(bx, y - 0.50, bz), r_bot=0.026, r_top=0.024, depth=0.52, rot=(PI / 2, 0.0, 0.0), segs=7)
    # Barrel clamp rings
    for y_off in (-0.36, -0.60, -0.72):
        b.cyl(m["dark"], center=(x, y + y_off, z), r_bot=0.078, r_top=0.078, depth=0.045, rot=(PI / 2, 0.0, 0.0), segs=10)
    b.cyl(m["brass"], center=(x, y - 0.48, z), r_bot=0.082, r_top=0.082, depth=0.036, rot=(PI / 2, 0.0, 0.0), segs=10)
    # Glowing heated barrel core dot
    b.cyl(m["visor"], center=(x, y - 0.74, z), r_bot=0.036, r_top=0.036, depth=0.025, rot=(PI / 2, 0.0, 0.0), segs=8)
    return finalize_part(b)


def build_leg(col, m, name, side):
    hip = (side * 0.30, 0.02, 0.86)
    b = make_part(name, col, hip)
    # Reverse-jointed chicken-walker leg (hip -> knee forward -> ankle back -> talon foot)
    knee = (side * 0.38, -0.22, 0.56)
    ankle = (side * 0.38, 0.14, 0.28)
    foot_c = (side * 0.38, -0.02, 0.06)

    # Thigh strut & armored thigh shield
    b.tube(m["dark"], [hip, knee], [0.082, 0.072], segs=8)
    b.box(
        m["steel"],
        center=(side * 0.35, -0.10, 0.74),
        size=(0.15, 0.22, 0.30),
        rot=(-0.62, 0.0, 0.0),
        bevel=0.022,
    )
    # Knee cap drum
    b.cyl(m["gunmetal"], center=knee, r_bot=0.088, r_top=0.088, depth=0.14, rot=(0.0, PI / 2, 0.0), segs=10)
    b.cyl(m["brass"], center=(knee[0] + side * 0.075, knee[1], knee[2]), r_bot=0.048, r_top=0.048, depth=0.03, rot=(0.0, PI / 2, 0.0), segs=8)

    # Upper shin (swept backward to reverse joint)
    b.tube(m["gunmetal"], [knee, ankle], [0.072, 0.062], segs=8)
    b.cyl(m["dark"], center=ankle, r_bot=0.072, r_top=0.072, depth=0.12, rot=(0.0, PI / 2, 0.0), segs=8)
    # Lower vertical shin to foot
    b.tube(m["steel"], [ankle, (side * 0.38, 0.0, 0.09)], [0.062, 0.056], segs=8)

    # 3-toed mechanical talon foot flat at Z = 0.0
    b.box(m["dark"], center=foot_c, size=(0.18, 0.20, 0.09), bevel=0.016)
    for ang_off in (-0.45, 0.0, 0.45):
        tx = foot_c[0] + math.sin(ang_off) * 0.14
        ty = foot_c[1] - 0.12 - math.cos(ang_off) * 0.08
        b.box(m["gunmetal"], center=(tx, ty, 0.042), size=(0.068, 0.18, 0.084), rot=(0.0, 0.0, -ang_off), taper_top=(0.65, 0.72), bevel=0.012)
    # Rear stabilizer heel spur
    b.box(m["gunmetal"], center=(foot_c[0], foot_c[1] + 0.14, 0.040), size=(0.08, 0.14, 0.080), bevel=0.012)
    return finalize_part(b)


def make_twin_tracer_flash(col):
    mat = bpy.data.materials.new("Sentinel_Flash_Mat")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.80, 0.26, 1.0)
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.65, 0.12, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.50

    bm = bmesh.new()
    for side in (-1.0, 1.0):
        origin = Vector((side * 0.56, -0.78, 1.24))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.11, matrix=Matrix.Translation(origin))
        for k in range(4):
            m = Matrix.Translation(origin) @ Euler((0.0, k * PI / 4.0, 0.0)).to_matrix().to_4x4()
            anim_kit._add_spindle(bm, m, 0.28 if k % 2 == 0 else 0.19, 0.045)
        m_fwd = Matrix.Translation(origin + Vector((0.0, -0.22, 0.0))) @ Euler((PI / 2.0, 0.0, 0.0)).to_matrix().to_4x4()
        anim_kit._add_spindle(bm, m_fwd, 0.42, 0.048)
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
    c = math.cos(t)
    p.parts["torso"] = anim_kit.trs((0.0, 0.0, 0.045 * s), (2.2 * c, 0.0, 6.0 * s))
    p.parts["gun_left"] = anim_kit.trs((0.0, 0.0, 0.0), (-3.0 * c, 0.0, 0.0))
    p.parts["gun_right"] = anim_kit.trs((0.0, 0.0, 0.0), (3.0 * c, 0.0, 0.0))
    p.glow = 0.92 + 0.16 * s
    return p


def pose_move(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    c = math.cos(t)
    # Brisk bouncy bipedal scout stride
    p.parts["torso"] = anim_kit.trs((0.0, 0.0, 0.075 * abs(c)), (8.0 + 3.5 * c, 3.0 * s, -6.0 * s))
    p.parts["leg_left"] = anim_kit.trs((0.0, -0.14 * s, 0.08 * max(0.0, s)), (24.0 * s, 0.0, 0.0))
    p.parts["leg_right"] = anim_kit.trs((0.0, 0.14 * s, 0.08 * max(0.0, -s)), (-24.0 * s, 0.0, 0.0))
    p.parts["gun_left"] = anim_kit.trs((0.0, 0.0, 0.0), (-6.0 * s, 0.0, 0.0))
    p.parts["gun_right"] = anim_kit.trs((0.0, 0.0, 0.0), (6.0 * s, 0.0, 0.0))
    p.glow = 1.0 + 0.10 * abs(s)
    return p


def pose_attack(i):
    p = anim_kit.Pose()
    if i < 3:
        u = (i + 1) / 3.0
        p.parts["torso"] = anim_kit.trs((0.0, -0.04 * u, -0.04 * u), (4.0 * u, 0.0, 0.0))
        p.parts["gun_left"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, 90.0 * u, 0.0))
        p.parts["gun_right"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, -90.0 * u, 0.0))
        p.glow = 1.0 + 0.25 * u
    elif i == 3:
        p.parts["torso"] = anim_kit.trs((0.0, 0.11, -0.02), (-5.5, 0.0, 0.0))
        p.parts["gun_left"] = anim_kit.trs((0.0, 0.18, 0.0), (0.0, 180.0, 0.0))
        p.parts["gun_right"] = anim_kit.trs((0.0, 0.10, 0.0), (0.0, -180.0, 0.0))
        p.flash = 1.0
        p.glow = 1.38
    else:
        u = (i - 3) / 4.0
        back = 1.0 - u
        p.parts["torso"] = anim_kit.trs((0.0, 0.11 * back, -0.02 * back), (-5.5 * back, 0.0, 0.0))
        p.parts["gun_left"] = anim_kit.trs((0.0, 0.18 * back, 0.0), (0.0, 180.0 + 90.0 * u, 0.0))
        p.parts["gun_right"] = anim_kit.trs((0.0, 0.10 * back, 0.0), (0.0, -180.0 - 90.0 * u, 0.0))
        if i == 4:
            p.flash = 0.55
        p.glow = 1.0 + 0.2 * back
    return p


def pose_death(i):
    p = anim_kit.Pose()
    t = min(1.0, i / 4.0)
    ease = t * t
    p.glow = max(0.0, 1.0 - i / 3.0)
    # Drops forward onto knees, guns sag outward
    p.parts["torso"] = anim_kit.trs((0.0, -0.08 * ease, -0.48 * ease), (26.0 * ease, -12.0 * ease, 6.0 * ease))
    p.parts["gun_left"] = anim_kit.trs((0.0, 0.08 * ease, -0.06 * ease), (-28.0 * ease, 0.0, 18.0 * ease))
    p.parts["gun_right"] = anim_kit.trs((0.0, 0.08 * ease, -0.06 * ease), (-24.0 * ease, 0.0, -18.0 * ease))
    p.parts["leg_left"] = anim_kit.trs((0.06 * ease, 0.06 * ease, -0.22 * ease), (-42.0 * ease, 0.0, -10.0 * ease))
    p.parts["leg_right"] = anim_kit.trs((-0.06 * ease, 0.06 * ease, -0.22 * ease), (-36.0 * ease, 0.0, 10.0 * ease))
    return p


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    torso = build_torso(col, m)
    team = build_team_plates(col, m)
    gun_l = build_rotary_gun(col, m, "gun_left", 1.0)
    gun_r = build_rotary_gun(col, m, "gun_right", -1.0)
    leg_l = build_leg(col, m, "leg_left", 1.0)
    leg_r = build_leg(col, m, "leg_right", -1.0)
    flash_obj = make_twin_tracer_flash(col)

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        col.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    parts = {
        "torso": torso,
        "team_plates": team,
        "gun_left": gun_l,
        "gun_right": gun_r,
        "leg_left": leg_l,
        "leg_right": leg_r,
    }
    parent_of = {
        "torso": "rig",
        "team_plates": "torso",
        "gun_left": "torso",
        "gun_right": "torso",
        "leg_left": "rig",
        "leg_right": "rig",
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
        if mat.users and mat.use_nodes and mat.name != "Sentinel_Flash_Mat":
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
    order = ["torso", "team_plates", "gun_left", "gun_right", "leg_left", "leg_right"]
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
