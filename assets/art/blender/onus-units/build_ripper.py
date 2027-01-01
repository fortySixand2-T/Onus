"""Build, export (.glb), rig, and animate the Onus Ripper scythe swarmer.

Scale & orientation (art handover §3):
- ~1.05 m tall, ~1.45 m long lean hunched raptor-mantis swarmer (no plinth, no floor)
- clawed feet grounded at Z = 0.0, centred on (0, 0, 0), front facing -Y, left +X
- dedicated `team_dorsal` mesh with obj["layer"] = "team" in neutral light grey
  (#DEDEDE) raised 0.022 m proud of the chitin spine so swarms read loudly at 55°

Outputs:
- assets/models/ripper.glb
- assets/art/blender/onus-units/ripper_anim.blend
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

OUT_GLB = os.path.join(REPO, "assets/models/ripper.glb")
OUT_BLEND = os.path.join(HERE, "ripper_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "chitin": kit.make_mat("Mat_Ripper_Chitin", "#2B4A2F", roughness=0.34, metallic=0.08, coat=0.35),
        "chitin_dark": kit.make_mat("Mat_Ripper_ChitinDark", "#1A2E1E", roughness=0.42, metallic=0.05, coat=0.20),
        "flesh": kit.make_mat("Mat_Ripper_Flesh", "#5B3230", roughness=0.56, metallic=0.0),
        "bone": kit.make_mat("Mat_Ripper_Bone", "#D8CEB2", roughness=0.42, metallic=0.0),
        "acid": kit.make_mat(
            "Mat_Ripper_Acid",
            "#5CE639",
            roughness=0.22,
            metallic=0.0,
            emission_hex="#5CE639",
            emission_strength=1.18,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.44, metallic=0.08),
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
    b = make_part("torso", col, (0.0, 0.08, 0.56))
    # Arched fleshy thorax + abdomen sweeping forward (-Y) and rising gently
    b.tube(
        m["flesh"],
        [(0.0, 0.34, 0.50), (0.0, 0.14, 0.58), (0.0, -0.10, 0.68), (0.0, -0.30, 0.72)],
        [0.14, 0.17, 0.21, 0.16],
        segs=8,
    )
    # Armored emerald-olive layered dorsal carapace shells over thorax
    for i, (y, z, sx, sy, sz, tilt) in enumerate([
        (-0.22, 0.80, 0.38, 0.22, 0.14, 0.20),
        (-0.04, 0.78, 0.42, 0.22, 0.15, -0.05),
        (0.14, 0.70, 0.34, 0.20, 0.13, -0.25),
        (0.28, 0.60, 0.26, 0.18, 0.11, -0.38),
    ]):
        b.box(m["chitin"], center=(0.0, y, z), size=(sx, sy, sz), rot=(tilt, 0.0, 0.0), taper_top=(0.76, 0.84), bevel=0.028)
        if i < 3:
            b.box(m["acid"], center=(0.0, y + 0.08, z + 0.03), size=(sx * 0.52, 0.045, 0.045), rot=(tilt, 0.0, 0.0), bevel=0.008)

    # Ribbed ivory chest/underbelly plates
    for y_off, z_off, w in [(-0.18, 0.57, 0.24), (-0.06, 0.53, 0.22), (0.06, 0.51, 0.18)]:
        b.box(m["bone"], center=(0.0, y_off, z_off), size=(w, 0.06, 0.08), rot=(0.25, 0.0, 0.0), bevel=0.014)
    # Hip & shoulder socket bulbs
    for side in (-1.0, 1.0):
        b.sphere(m["chitin_dark"], center=(side * 0.22, -0.18, 0.64), radii=(0.10, 0.10, 0.10), u_segs=8, v_segs=6)
        b.sphere(m["chitin_dark"], center=(side * 0.18, 0.18, 0.52), radii=(0.095, 0.095, 0.095), u_segs=8, v_segs=6)
    return finalize_part(b)


def build_team_dorsal(col, m):
    """Bold segmented dorsal carapace ridge plates raised 0.022 m proud of chitin."""
    b = make_part("team_dorsal", col, (0.0, 0.08, 0.56), layer="team")
    # Three large chunky top-facing dorsal team plates clearly visible from 55°
    for y, z, sx, sy, tilt in [
        (-0.22, 0.895, 0.28, 0.18, 0.20),
        (-0.04, 0.880, 0.32, 0.19, -0.05),
        (0.14, 0.790, 0.24, 0.16, -0.25),
    ]:
        b.box(m["team"], center=(0.0, y, z), size=(sx, sy, 0.055), rot=(tilt, 0.0, 0.0), taper_top=(0.68, 0.78), bevel=0.015)
        # Tall angled central dorsal crest fin
        b.box(
            m["team"],
            center=(0.0, y + 0.02, z + 0.075),
            size=(0.085, 0.12, 0.13),
            rot=(tilt - 0.35, 0.0, 0.0),
            taper_top=(0.35, 0.45),
            bevel=0.010,
        )
    # Shoulder crest fins flanking thorax
    for side in (-1.0, 1.0):
        b.box(
            m["team"],
            center=(side * 0.23, -0.18, 0.77),
            size=(0.12, 0.18, 0.055),
            rot=(0.18, side * 0.45, 0.0),
            bevel=0.012,
        )
    return finalize_part(b)


def build_head(col, m):
    piv = (0.0, -0.32, 0.72)
    b = make_part("head", col, piv)
    # Bone skull face
    b.box(m["bone"], center=(0.0, -0.44, 0.70), size=(0.24, 0.24, 0.20), taper_top=(0.86, 0.78), bevel=0.03)
    # Armored swept chitin skull hood crest
    b.box(m["chitin"], center=(0.0, -0.40, 0.80), size=(0.28, 0.30, 0.12), rot=(0.22, 0.0, 0.0), taper_top=(0.72, 0.75), bevel=0.028)
    # Lower jaw with fangs
    b.box(m["flesh"], center=(0.0, -0.46, 0.59), size=(0.19, 0.18, 0.075), rot=(0.18, 0.0, 0.0), bevel=0.014)
    for side in (-1.0, 1.0):
        # Bright glowing acid-lime eye slits
        b.box(m["acid"], center=(side * 0.095, -0.535, 0.73), size=(0.065, 0.045, 0.045), rot=(0.0, 0.0, -side * 0.22), bevel=0.008)
        # Ivory mandibles / tusks
        b.crystal(m["bone"], center=(side * 0.075, -0.56, 0.625), length=0.11, radius=0.024, rot=(PI / 2 + 0.35, 0.0, side * 0.22), sides=5)
        b.crystal(m["bone"], center=(side * 0.055, -0.53, 0.60), length=0.075, radius=0.018, rot=(-0.4, 0.0, 0.0), sides=4)
    return finalize_part(b)


def build_tail(col, m):
    piv = (0.0, 0.34, 0.50)
    b = make_part("tail", col, piv)
    pts = [
        (0.0, 0.32, 0.50),
        (0.0, 0.54, 0.44),
        (0.0, 0.76, 0.48),
        (0.0, 0.94, 0.58),
        (0.0, 1.06, 0.64),
    ]
    radii = [0.11, 0.088, 0.068, 0.052, 0.032]
    b.tube(m["chitin"], pts, radii, segs=7)
    # Chunky dorsal tail spines & barbed ivory stinger tip
    for y, z, h in [(0.48, 0.52, 0.09), (0.68, 0.54, 0.085), (0.86, 0.60, 0.075)]:
        b.box(m["chitin_dark"], center=(0.0, y, z), size=(0.055, 0.09, h), rot=(-0.55, 0.0, 0.0), taper_top=(0.3, 0.35), bevel=0.008)
    b.crystal(m["bone"], center=(0.0, 1.12, 0.65), length=0.22, radius=0.042, rot=(-PI / 2 + 0.25, 0.0, 0.0), sides=5)
    return finalize_part(b)


def build_scythe(col, m, name, side):
    piv = (side * 0.24, -0.18, 0.62)
    b = make_part(name, col, piv)
    elbow = (side * 0.38, -0.34, 0.40)
    wrist = (side * 0.34, -0.58, 0.44)
    # Muscular upper & lower chitin arm
    b.tube(m["chitin"], [piv, elbow, wrist], [0.088, 0.072, 0.068], segs=7)
    b.sphere(m["flesh"], center=elbow, radii=(0.078, 0.078, 0.078), u_segs=7, v_segs=5)
    # Spiked elbow spur
    b.crystal(m["bone"], center=(side * 0.41, -0.26, 0.34), length=0.14, radius=0.032, rot=(2.1, side * 0.25, 0.0), sides=5)
    # Iconic oversized swept ivory mantis scythe blade (kept thick for battle zoom!)
    blade_pts = [
        wrist,
        (side * 0.32, -0.78, 0.40),
        (side * 0.26, -0.96, 0.24),
        (side * 0.20, -1.08, 0.09),
    ]
    blade_radii = [0.082, 0.076, 0.052, 0.018]
    b.tube(m["bone"], blade_pts, blade_radii, segs=5)
    # Flat dorsal scythe fin ridge for fierce blade silhouette
    b.box(
        m["bone"],
        center=(side * 0.28, -0.82, 0.36),
        size=(0.048, 0.36, 0.13),
        rot=(-0.58, 0.0, side * 0.18),
        taper_top=(0.5, 0.8),
        bevel=0.008,
    )
    return finalize_part(b)


def build_leg(col, m, name, side):
    hip = (side * 0.20, 0.18, 0.52)
    b = make_part(name, col, hip)
    knee = (side * 0.30, -0.04, 0.42)
    hock = (side * 0.30, 0.24, 0.22)
    ankle = (side * 0.30, 0.08, 0.08)
    # Digitigrade raptor leg
    b.tube(m["chitin"], [hip, knee], [0.095, 0.074], segs=7)
    b.tube(m["chitin_dark"], [knee, hock], [0.072, 0.058], segs=7)
    b.tube(m["chitin"], [hock, ankle], [0.060, 0.054], segs=7)
    b.sphere(m["flesh"], center=hock, radii=(0.060, 0.060, 0.060), u_segs=6, v_segs=5)
    # Chunky 3-clawed raptor foot grounded at Z = 0.0
    b.box(m["chitin_dark"], center=(side * 0.30, 0.05, 0.048), size=(0.15, 0.16, 0.096), bevel=0.016)
    for ang_off in (-0.38, 0.0, 0.38):
        tx = side * 0.30 + math.sin(ang_off) * 0.13
        ty = -0.06 - math.cos(ang_off) * 0.09
        b.box(m["bone"], center=(tx, ty, 0.036), size=(0.055, 0.14, 0.072), rot=(0.0, 0.0, -ang_off), taper_top=(0.45, 0.65), bevel=0.009)
    return finalize_part(b)


def pose_idle(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    c = math.cos(t)
    p.parts["torso"] = anim_kit.trs((0.0, 0.0, 0.04 * s), (3.0 * s, 0.0, 0.0))
    p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-2.5 * s, 0.0, 5.0 * c))
    p.parts["tail"] = anim_kit.trs((0.0, 0.0, 0.0), (4.0 * c, 0.0, 12.0 * s))
    p.parts["scythe_left"] = anim_kit.trs((0.0, 0.0, 0.0), (6.0 * s, 0.0, -5.0 * c))
    p.parts["scythe_right"] = anim_kit.trs((0.0, 0.0, 0.0), (6.0 * s, 0.0, 5.0 * c))
    p.glow = 0.90 + 0.18 * s
    return p


def pose_move(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    c = math.cos(t)
    # Fast low horizontal raptor sprint (Spd 9 feel)
    p.parts["torso"] = anim_kit.trs((0.0, 0.0, 0.07 * abs(s)), (12.0 + 4.0 * c, 3.0 * s, 6.0 * s))
    p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-10.0, 0.0, -6.0 * s))
    p.parts["tail"] = anim_kit.trs((0.0, 0.0, 0.0), (-6.0, 0.0, -22.0 * s))
    p.parts["leg_left"] = anim_kit.trs((0.0, -0.18 * s, 0.08 * max(0.0, s)), (28.0 * s, 0.0, 0.0))
    p.parts["leg_right"] = anim_kit.trs((0.0, 0.18 * s, 0.08 * max(0.0, -s)), (-28.0 * s, 0.0, 0.0))
    p.parts["scythe_left"] = anim_kit.trs((0.0, 0.0, 0.0), (-12.0 * s, 0.0, -8.0))
    p.parts["scythe_right"] = anim_kit.trs((0.0, 0.0, 0.0), (12.0 * s, 0.0, 8.0))
    p.glow = 1.0 + 0.12 * abs(s)
    return p


def pose_attack(i):
    p = anim_kit.Pose()
    # Frames 0..2 coil back & raise scythes high; FRAME 3 = HIT (double scythe lunge + xslash!)
    if i < 3:
        u = (i + 1) / 3.0
        p.parts["torso"] = anim_kit.trs((0.0, 0.10 * u, 0.05 * u), (-16.0 * u, 0.0, 0.0))
        p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (12.0 * u, 0.0, 0.0))
        p.parts["tail"] = anim_kit.trs((0.0, 0.0, 0.0), (16.0 * u, 0.0, 0.0))
        p.parts["scythe_left"] = anim_kit.trs((0.0, 0.0, 0.0), (42.0 * u, 0.0, -24.0 * u))
        p.parts["scythe_right"] = anim_kit.trs((0.0, 0.0, 0.0), (42.0 * u, 0.0, 24.0 * u))
        p.glow = 1.0 + 0.25 * u
    elif i == 3:
        p.parts["torso"] = anim_kit.trs((0.0, -0.06, -0.05), (14.0, 0.0, 0.0))
        p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-10.0, 0.0, 0.0))
        p.parts["tail"] = anim_kit.trs((0.0, 0.0, 0.0), (-14.0, 0.0, 0.0))
        p.parts["scythe_left"] = anim_kit.trs((0.0, 0.02, 0.0), (-24.0, 0.0, 20.0))
        p.parts["scythe_right"] = anim_kit.trs((0.0, 0.02, 0.0), (-24.0, 0.0, -20.0))
        p.flash = 0.78
        p.flash_mat = anim_kit.trs((0.0, -0.56, 0.44), (10.0, 0.0, 0.0))
        p.glow = 1.35
    else:
        u = (i - 3) / 4.0
        back = 1.0 - u
        p.parts["torso"] = anim_kit.trs((0.0, -0.06 * back, -0.05 * back), (14.0 * back, 0.0, 0.0))
        p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-10.0 * back, 0.0, 0.0))
        p.parts["tail"] = anim_kit.trs((0.0, 0.0, 0.0), (-14.0 * back, 0.0, 0.0))
        p.parts["scythe_left"] = anim_kit.trs((0.0, 0.02 * back, 0.0), (-24.0 * back, 0.0, 20.0 * back))
        p.parts["scythe_right"] = anim_kit.trs((0.0, 0.02 * back, 0.0), (-24.0 * back, 0.0, -20.0 * back))
        if i == 4:
            p.flash = 0.34
            p.flash_mat = anim_kit.trs((0.0, -0.56, 0.44), (10.0, 0.0, 0.0))
        p.glow = 1.0 + 0.18 * back
    return p


def pose_death(i):
    p = anim_kit.Pose()
    t = min(1.0, i / 4.0)
    ease = t * t
    p.glow = max(0.0, 1.0 - i / 3.0)
    # Pivot tightly around pelvis, shifting slightly aft/up and tucking scythes inward
    # so the crumpled wreck stays cleanly centered in all 8 directions.
    p.parts["torso"] = anim_kit.trs((0.0, 0.18 * ease, -0.24 * ease), (10.0 * ease, 76.0 * ease, -10.0 * ease))
    p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-26.0 * ease, 0.0, 22.0 * ease))
    p.parts["tail"] = anim_kit.trs((0.0, 0.0, 0.0), (-22.0 * ease, 0.0, 52.0 * ease))
    p.parts["scythe_left"] = anim_kit.trs((0.0, 0.10 * ease, 0.0), (42.0 * ease, 0.0, 38.0 * ease))
    p.parts["scythe_right"] = anim_kit.trs((0.0, 0.10 * ease, 0.0), (38.0 * ease, 0.0, -34.0 * ease))
    p.parts["leg_left"] = anim_kit.trs((0.0, 0.06 * ease, -0.14 * ease), (38.0 * ease, 55.0 * ease, 0.0))
    p.parts["leg_right"] = anim_kit.trs((0.0, 0.06 * ease, -0.12 * ease), (-28.0 * ease, 62.0 * ease, 0.0))
    return p


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    torso = build_torso(col, m)
    team = build_team_dorsal(col, m)
    head = build_head(col, m)
    tail = build_tail(col, m)
    sc_l = build_scythe(col, m, "scythe_left", 1.0)
    sc_r = build_scythe(col, m, "scythe_right", -1.0)
    leg_l = build_leg(col, m, "leg_left", 1.0)
    leg_r = build_leg(col, m, "leg_right", -1.0)
    flash_obj = anim_kit.make_flash(
        col,
        "Ripper_Flash",
        (0.86, 1.0, 0.72, 1.0),
        (0.36, 0.90, 0.22, 1.0),
        emit_strength=1.70,
        style="arc",
    )

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        col.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    parts = {
        "torso": torso,
        "team_dorsal": team,
        "head": head,
        "tail": tail,
        "scythe_left": sc_l,
        "scythe_right": sc_r,
        "leg_left": leg_l,
        "leg_right": leg_r,
    }
    parent_of = {
        "torso": "rig",
        "team_dorsal": "torso",
        "head": "torso",
        "tail": "torso",
        "scythe_left": "torso",
        "scythe_right": "torso",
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
        if mat.users and mat.use_nodes and mat.name != "Ripper_Flash_Mat":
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

    pose_fns = {
        "idle": pose_idle,
        "move": pose_move,
        "attack": pose_attack,
        "death": pose_death,
    }
    order = ["torso", "team_dorsal", "head", "tail", "scythe_left", "scythe_right", "leg_left", "leg_right"]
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
