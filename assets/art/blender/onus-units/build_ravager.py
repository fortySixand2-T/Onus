"""Build, export (.glb), rig, and animate the Onus Ravager bio-titan brute.

Scale & orientation (art handover §3):
- ~1.72 m tall, ~1.58 m wide hunchbacked gorilla knuckle-walker (no plinth)
- oversized smashing fists & hind feet grounded at Z = 0.0, front -Y, left +X
- dedicated `team_stripes` mesh with obj["layer"] = "team" in neutral light grey
  (#DEDEDE) raised 0.025 m proud across both upper shoulders and forearms

Outputs:
- assets/models/ravager.glb
- assets/art/blender/onus-units/ravager_anim.blend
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

OUT_GLB = os.path.join(REPO, "assets/models/ravager.glb")
OUT_BLEND = os.path.join(HERE, "ravager_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "hide": kit.make_mat("Mat_Ravager_Hide", "#365134", roughness=0.50, metallic=0.04, coat=0.18),
        "hide_dark": kit.make_mat("Mat_Ravager_HideDark", "#1F301F", roughness=0.58, metallic=0.02),
        "bone": kit.make_mat("Mat_Ravager_Bone", "#D6CBB0", roughness=0.44, metallic=0.0),
        "sac": kit.make_mat(
            "Mat_Ravager_Sac",
            "#72EE36",
            roughness=0.20,
            metallic=0.0,
            coat=0.65,
            emission_hex="#5CE639",
            emission_strength=1.18,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.46, metallic=0.06),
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
    piv = (0.0, 0.08, 0.86)
    b = make_part("torso", col, piv)
    # Massive hunchbacked muscular chest & sloped back
    b.box(m["hide"], center=(0.0, -0.02, 0.96), size=(0.94, 0.72, 0.56), rot=(0.24, 0.0, 0.0), taper_top=(1.08, 0.96), bevel=0.09, bevel_segs=2)
    b.box(m["hide_dark"], center=(0.0, 0.14, 0.64), size=(0.66, 0.54, 0.40), taper_top=(1.12, 1.05), bevel=0.07)
    # Broad muscular shoulder caps
    for side in (-1.0, 1.0):
        b.sphere(m["hide"], center=(side * 0.48, -0.06, 1.06), radii=(0.26, 0.28, 0.25), u_segs=10, v_segs=7)
        # Shoulder bone spikes
        b.crystal(m["bone"], center=(side * 0.56, 0.02, 1.24), length=0.22, radius=0.055, rot=(0.25, -side * 0.55, 0.0), sides=5)
    # Plump bulbous cluster of glowing acid-lime regenerating dorsal bio-sacs
    sacs = [
        (0.0, 0.10, 1.32, (0.28, 0.26, 0.22)),
        (-0.28, 0.14, 1.26, (0.20, 0.20, 0.18)),
        (0.28, 0.14, 1.26, (0.20, 0.20, 0.18)),
        (-0.18, 0.30, 1.12, (0.17, 0.17, 0.16)),
        (0.18, 0.30, 1.12, (0.17, 0.17, 0.16)),
        (0.0, 0.34, 1.04, (0.19, 0.17, 0.15)),
        (-0.32, -0.04, 1.18, (0.14, 0.14, 0.13)),
        (0.32, -0.04, 1.18, (0.14, 0.14, 0.13)),
    ]
    for sx, sy, sz, rad in sacs:
        b.sphere(m["sac"], center=(sx, sy, sz), radii=rad, u_segs=10, v_segs=7)
    # Central dorsal bone crest spines framing the sacs
    for y, z, h in [(0.02, 1.44, 0.22), (0.22, 1.36, 0.19), (0.38, 1.18, 0.16)]:
        b.crystal(m["bone"], center=(0.0, y, z), length=h, radius=0.052, rot=(-0.38, 0.0, 0.0), sides=5)
    return finalize_part(b)


def build_team_stripes(col, m):
    """Bold painted shoulder & upper-back war-stripes raised proud of shoulder spheres."""
    piv = (0.0, 0.08, 0.86)
    b = make_part("team_stripes", col, piv, layer="team")
    for side in (-1.0, 1.0):
        # Broad curved upper shoulder band visible loudly from 55°
        b.box(
            m["team"],
            center=(side * 0.48, -0.09, 1.335),
            size=(0.34, 0.25, 0.068),
            rot=(0.24, side * 0.28, side * 0.16),
            bevel=0.016,
        )
        b.box(
            m["team"],
            center=(side * 0.65, -0.08, 1.215),
            size=(0.22, 0.30, 0.065),
            rot=(0.14, side * 0.72, 0.0),
            bevel=0.016,
        )
        # Forward upper-arm war stripe
        b.box(
            m["team"],
            center=(side * 0.56, -0.26, 1.08),
            size=(0.24, 0.16, 0.065),
            rot=(0.45, side * 0.28, -side * 0.12),
            bevel=0.014,
        )
    return finalize_part(b)


def build_head(col, m):
    piv = (0.0, -0.30, 1.08)
    b = make_part("head", col, piv)
    # Brutish recessed ape-skull head
    b.box(m["hide_dark"], center=(0.0, -0.44, 1.04), size=(0.36, 0.32, 0.30), bevel=0.05)
    # Craggy bone-plated brow & skull crown
    b.box(m["bone"], center=(0.0, -0.44, 1.20), size=(0.40, 0.34, 0.14), rot=(0.22, 0.0, 0.0), taper_top=(0.82, 0.80), bevel=0.03)
    # Heavy bone jaw guard & tusks
    b.box(m["bone"], center=(0.0, -0.52, 0.91), size=(0.34, 0.24, 0.12), rot=(0.15, 0.0, 0.0), bevel=0.025)
    for side in (-1.0, 1.0):
        b.box(m["sac"], center=(side * 0.11, -0.59, 1.08), size=(0.075, 0.045, 0.045), bevel=0.008)
        b.crystal(m["bone"], center=(side * 0.11, -0.60, 0.98), length=0.14, radius=0.028, rot=(0.35, 0.0, side * 0.14), sides=5)
    return finalize_part(b)


def build_arm(col, m, name, side):
    piv = (side * 0.56, -0.06, 1.02)
    b = make_part(name, col, piv)
    elbow = (side * 0.68, -0.14, 0.64)
    wrist = (side * 0.62, -0.34, 0.24)
    fist = (side * 0.58, -0.38, 0.13)
    # Heavy muscular gorilla upper arm & forearm
    b.tube(m["hide"], [piv, elbow], [0.20, 0.17], segs=8)
    b.tube(m["hide"], [elbow, wrist], [0.18, 0.20], segs=8)
    # Thick jagged bone gauntlet armor along outer forearm
    b.box(
        m["bone"],
        center=(side * 0.72, -0.26, 0.44),
        size=(0.16, 0.24, 0.42),
        rot=(-0.45, -side * 0.18, 0.0),
        taper_top=(0.82, 0.78),
        bevel=0.03,
    )
    b.crystal(m["bone"], center=(side * 0.78, -0.18, 0.56), length=0.22, radius=0.052, rot=(-0.25, side * 0.42, 0.0), sides=5)
    # Oversized planted smashing fist grounded at Z = 0.0
    b.box(m["hide_dark"], center=fist, size=(0.30, 0.30, 0.26), bevel=0.05)
    for k, off in enumerate((-0.09, 0.0, 0.09)):
        b.box(m["bone"], center=(fist[0] + off, fist[1] - 0.14, 0.10), size=(0.082, 0.10, 0.14), bevel=0.018)
    # Outer thumb pad
    b.box(m["hide_dark"], center=(fist[0] - side * 0.16, fist[1] - 0.04, 0.09), size=(0.10, 0.14, 0.14), bevel=0.02)
    return finalize_part(b)


def build_leg(col, m, name, side):
    hip = (side * 0.26, 0.22, 0.54)
    b = make_part(name, col, hip)
    knee = (side * 0.32, 0.14, 0.30)
    foot = (side * 0.32, 0.22, 0.06)
    b.tube(m["hide"], [hip, knee], [0.16, 0.14], segs=8)
    b.tube(m["hide_dark"], [knee, (side * 0.32, 0.22, 0.10)], [0.13, 0.12], segs=8)
    b.box(m["hide_dark"], center=foot, size=(0.24, 0.28, 0.12), bevel=0.024)
    for off in (-0.08, 0.0, 0.08):
        b.box(m["bone"], center=(foot[0] + off, foot[1] - 0.15, 0.045), size=(0.062, 0.10, 0.09), bevel=0.012)
    return finalize_part(b)


def pose_idle(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    p.parts["torso"] = anim_kit.trs((0.0, 0.0, 0.055 * s), (3.5 * s, 0.0, 0.0))
    p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-3.0 * s, 0.0, 5.0 * math.cos(t)))
    p.glow = 0.86 + 0.24 * s
    return p


def pose_move(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    c = math.cos(t)
    # Heavy rolling alternating knuckle-walk
    p.parts["torso"] = anim_kit.trs((0.0, 0.0, 0.06 * abs(c)), (4.0 * c, 6.0 * s, 5.0 * s))
    p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-3.0 * c, 0.0, -5.0 * s))
    p.parts["arm_left"] = anim_kit.trs((0.0, -0.14 * s, 0.08 * max(0.0, s)), (18.0 * s, 0.0, 0.0))
    p.parts["arm_right"] = anim_kit.trs((0.0, 0.14 * s, 0.08 * max(0.0, -s)), (-18.0 * s, 0.0, 0.0))
    p.parts["leg_left"] = anim_kit.trs((0.0, 0.10 * s, 0.05 * max(0.0, -s)), (-18.0 * s, 0.0, 0.0))
    p.parts["leg_right"] = anim_kit.trs((0.0, -0.10 * s, 0.05 * max(0.0, s)), (18.0 * s, 0.0, 0.0))
    p.glow = 0.96 + 0.16 * abs(s)
    return p


def pose_attack(i):
    p = anim_kit.Pose()
    # Frames 0..2 rear up raising both giant fists; FRAME 3 = TWO-HANDED SLAM + SHOCKWAVE RING
    if i < 3:
        u = (i + 1) / 3.0
        p.parts["torso"] = anim_kit.trs((0.0, 0.10 * u, 0.14 * u), (-20.0 * u, 0.0, 0.0))
        p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (16.0 * u, 0.0, 0.0))
        p.parts["arm_left"] = anim_kit.trs((0.0, 0.0, 0.06 * u), (72.0 * u, 0.0, -14.0 * u))
        p.parts["arm_right"] = anim_kit.trs((0.0, 0.0, 0.06 * u), (72.0 * u, 0.0, 14.0 * u))
        p.glow = 1.0 + 0.30 * u
    elif i == 3:
        p.parts["torso"] = anim_kit.trs((0.0, -0.10, -0.14), (16.0, 0.0, 0.0))
        p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-12.0, 0.0, 0.0))
        p.parts["arm_left"] = anim_kit.trs((0.0, -0.06, -0.02), (-14.0, 0.0, 8.0))
        p.parts["arm_right"] = anim_kit.trs((0.0, -0.06, -0.02), (-14.0, 0.0, -8.0))
        p.flash = 0.78
        p.flash_mat = anim_kit.trs((0.0, -0.46, 0.10))
        p.glow = 1.38
    else:
        u = (i - 3) / 4.0
        back = 1.0 - u
        p.parts["torso"] = anim_kit.trs((0.0, -0.10 * back, -0.14 * back), (16.0 * back, 0.0, 0.0))
        p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-12.0 * back, 0.0, 0.0))
        p.parts["arm_left"] = anim_kit.trs((0.0, -0.06 * back, -0.02 * back), (-14.0 * back, 0.0, 8.0 * back))
        p.parts["arm_right"] = anim_kit.trs((0.0, -0.06 * back, -0.02 * back), (-14.0 * back, 0.0, -8.0 * back))
        if i == 4:
            p.flash = 0.44
            p.flash_mat = anim_kit.trs((0.0, -0.46, 0.10), scale=(1.12, 1.12, 0.75))
        p.glow = 1.0 + 0.22 * back
    return p


def pose_death(i):
    p = anim_kit.Pose()
    t = min(1.0, i / 4.0)
    ease = t * t
    p.glow = max(0.0, 1.0 - i / 3.0)
    # Slumps heavily forward onto chest, dorsal sacs dim dark, arms tucked inward cleanly
    p.parts["torso"] = anim_kit.trs((0.0, 0.18 * ease, -0.46 * ease), (42.0 * ease, 6.0 * ease, 4.0 * ease))
    p.parts["head"] = anim_kit.trs((0.0, 0.0, 0.0), (-18.0 * ease, 0.0, 16.0 * ease))
    p.parts["arm_left"] = anim_kit.trs((-0.08 * ease, 0.14 * ease, -0.02 * ease), (-18.0 * ease, 0.0, 14.0 * ease))
    p.parts["arm_right"] = anim_kit.trs((0.08 * ease, 0.14 * ease, -0.02 * ease), (-16.0 * ease, 0.0, -14.0 * ease))
    p.parts["leg_left"] = anim_kit.trs((0.04 * ease, 0.06 * ease, -0.10 * ease), (-28.0 * ease, 0.0, 0.0))
    p.parts["leg_right"] = anim_kit.trs((-0.04 * ease, 0.06 * ease, -0.10 * ease), (-28.0 * ease, 0.0, 0.0))
    return p


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    torso = build_torso(col, m)
    team = build_team_stripes(col, m)
    head = build_head(col, m)
    arm_l = build_arm(col, m, "arm_left", 1.0)
    arm_r = build_arm(col, m, "arm_right", -1.0)
    leg_l = build_leg(col, m, "leg_left", 1.0)
    leg_r = build_leg(col, m, "leg_right", -1.0)
    flash_obj = anim_kit.make_flash(
        col,
        "Ravager_Flash",
        (0.84, 1.0, 0.68, 1.0),
        (0.36, 0.90, 0.22, 1.0),
        emit_strength=1.55,
        style="ring",
    )

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        col.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    parts = {
        "torso": torso,
        "team_stripes": team,
        "head": head,
        "arm_left": arm_l,
        "arm_right": arm_r,
        "leg_left": leg_l,
        "leg_right": leg_r,
    }
    parent_of = {
        "torso": "rig",
        "team_stripes": "torso",
        "head": "torso",
        "arm_left": "torso",
        "arm_right": "torso",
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
        if mat.users and mat.use_nodes and mat.name != "Ravager_Flash_Mat":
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
    order = ["torso", "team_stripes", "head", "arm_left", "arm_right", "leg_left", "leg_right"]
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
