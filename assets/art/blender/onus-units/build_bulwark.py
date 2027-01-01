"""Build, export (.glb), rig, and animate the Onus Bulwark siege-walker.

Scale & orientation (art handover §3):
- 1.35 m tall, ~1.55 m wide squat quad siege-walker (no plinth, no floor)
- feet grounded at Z = 0.0, centred on (0, 0, 0), front facing -Y, left +X
- dedicated `team_stripes` mesh with obj["layer"] = "team" in neutral light grey
  (#DEDEDE) raised 0.024 m proud of the carapace so holdout baking never z-fights

Outputs:
- assets/models/bulwark.glb
- assets/art/blender/onus-units/bulwark_anim.blend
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

OUT_GLB = os.path.join(REPO, "assets/models/bulwark.glb")
OUT_BLEND = os.path.join(HERE, "bulwark_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "iron": kit.make_mat("Mat_Bulwark_Iron", "#32373F", roughness=0.44, metallic=0.78),
        "iron_dark": kit.make_mat("Mat_Bulwark_IronDark", "#1F2329", roughness=0.52, metallic=0.72),
        "plate": kit.make_mat("Mat_Bulwark_Plate", "#555B64", roughness=0.40, metallic=0.68),
        "brass": kit.make_mat("Mat_Bulwark_Brass", "#BA8C3A", roughness=0.32, metallic=0.88),
        "furnace": kit.make_mat(
            "Mat_Bulwark_Furnace",
            "#F5A623",
            roughness=0.25,
            metallic=0.05,
            emission_hex="#FF9D1C",
            emission_strength=1.15,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.44, metallic=0.10),
    }


def make_part(name, col, pivot, layer="base"):
    builder = kit.MultiMatMeshBuilder(name, col)
    builder.pivot = Vector(pivot)
    builder.layer = layer
    return builder


def finalize_part(builder):
    """Build mesh in world coordinates, then shift vertices into local pivot space."""
    obj = builder.finalize()
    piv = builder.pivot
    for v in obj.data.vertices:
        v.co -= piv
    obj.data.update()
    obj.location = piv
    obj["layer"] = builder.layer
    obj.rotation_mode = "QUATERNION"
    return obj


def add_rivets(b, mat, points, r=0.022):
    for p in points:
        b.sphere(mat, center=p, radii=(r, r, r), u_segs=6, v_segs=4, smooth=False)


def build_hull(col, m):
    b = make_part("hull", col, (0.0, 0.0, 0.58))
    # Lower furnace core chassis (narrower waist above the hip ring)
    b.box(m["iron_dark"], center=(0.0, 0.02, 0.42), size=(0.86, 0.80, 0.34), taper_top=(1.08, 1.06), bevel=0.03)
    # Recessed glowing amber furnace grate vents on front and sides
    for x_off in (-0.16, -0.055, 0.055, 0.16):
        b.box(m["furnace"], center=(x_off, -0.39, 0.41), size=(0.05, 0.04, 0.18), bevel=0.008)
        b.box(m["iron"], center=(x_off + 0.052, -0.405, 0.41), size=(0.028, 0.03, 0.21), bevel=0.005)
    for side in (-1.0, 1.0):
        for y_off in (-0.12, 0.0, 0.12):
            b.box(m["furnace"], center=(side * 0.435, y_off, 0.42), size=(0.04, 0.055, 0.17), bevel=0.008)

    # Main broad bunker carapace hull (wide, chunky, beveled tabletop miniature look)
    b.box(m["iron"], center=(0.0, 0.04, 0.78), size=(1.18, 0.96, 0.42), taper_top=(0.84, 0.86), bevel=0.05, bevel_segs=2)
    # Secondary upper sloped glacis / commander hatch deck
    b.box(m["plate"], center=(0.0, 0.08, 1.02), size=(0.88, 0.68, 0.18), taper_top=(0.82, 0.80), bevel=0.035)
    # Twin side armored cannon sponsons
    for side in (-1.0, 1.0):
        b.box(
            m["iron"],
            center=(side * 0.56, -0.02, 0.76),
            size=(0.30, 0.72, 0.34),
            taper_top=(0.88, 0.86),
            bevel=0.035,
        )
        # Lighter bevelled top armor cap over each sponson
        b.box(
            m["plate"],
            center=(side * 0.55, 0.02, 0.94),
            size=(0.24, 0.56, 0.09),
            rot=(0.0, side * 0.18, 0.0),
            bevel=0.02,
        )
        # Brass hip socket drum
        b.cyl(m["brass"], center=(side * 0.42, -0.26, 0.38), r_bot=0.10, r_top=0.10, depth=0.14, rot=(0.0, PI / 2, 0.0), segs=10)
        b.cyl(m["brass"], center=(side * 0.44, 0.28, 0.38), r_bot=0.10, r_top=0.10, depth=0.14, rot=(0.0, PI / 2, 0.0), segs=10)

    # Iconic split-slab curved front blast-shield prow (-Y)
    for side in (-1.0, 1.0):
        b.box(
            m["iron_dark"],
            center=(side * 0.24, -0.50, 0.72),
            size=(0.44, 0.12, 0.54),
            rot=(0.14, 0.0, -side * 0.22),
            taper_top=(0.90, 1.0),
            bevel=0.025,
        )
        # Thick brass prow edge trim
        b.box(
            m["brass"],
            center=(side * 0.44, -0.45, 0.72),
            size=(0.055, 0.09, 0.50),
            rot=(0.14, 0.0, -side * 0.22),
            bevel=0.01,
        )
        add_rivets(
            b,
            m["brass"],
            [
                (side * 0.14, -0.57, 0.88),
                (side * 0.14, -0.55, 0.72),
                (side * 0.14, -0.53, 0.56),
                (side * 0.32, -0.52, 0.86),
                (side * 0.32, -0.50, 0.58),
            ],
            r=0.022,
        )
    # Central recessed armor seam rib between the twin blast slabs
    b.box(m["plate"], center=(0.0, -0.52, 0.76), size=(0.10, 0.13, 0.50), rot=(0.14, 0.0, 0.0), bevel=0.015)

    # Rear twin armored exhaust stacks (low & chunky, keeps height ~1.28 m)
    for side in (-1.0, 1.0):
        b.box(m["iron_dark"], center=(side * 0.28, 0.49, 0.94), size=(0.18, 0.20, 0.34), rot=(-0.18, 0.0, 0.0), bevel=0.025)
        b.cyl(m["brass"], center=(side * 0.28, 0.53, 1.12), r_bot=0.075, r_top=0.068, depth=0.07, rot=(-0.18, 0.0, 0.0), segs=10)
        b.box(m["furnace"], center=(side * 0.28, 0.58, 0.86), size=(0.10, 0.04, 0.12), rot=(-0.18, 0.0, 0.0), bevel=0.008)

    # Top hatch ring + brass deck rivets
    b.cyl(m["iron_dark"], center=(0.0, 0.10, 1.13), r_bot=0.17, r_top=0.14, depth=0.07, segs=8)
    b.cyl(m["brass"], center=(0.0, 0.10, 1.17), r_bot=0.10, r_top=0.10, depth=0.03, segs=8)
    add_rivets(
        b,
        m["brass"],
        [
            (-0.38, -0.22, 1.00),
            (0.38, -0.22, 1.00),
            (-0.38, 0.34, 1.00),
            (0.38, 0.34, 1.00),
            (-0.62, -0.22, 0.94),
            (0.62, -0.22, 0.94),
            (-0.62, 0.26, 0.94),
            (0.62, 0.26, 0.94),
        ],
        r=0.020,
    )
    return finalize_part(b)


def build_team_stripes(col, m):
    """Broad twin longitudinal top-deck team stripes raised 0.024 m proud of base."""
    b = make_part("team_stripes", col, (0.0, 0.0, 0.58), layer="team")
    # Twin bold top stripes across the carapace deck
    for side in (-1.0, 1.0):
        b.box(
            m["team"],
            center=(side * 0.21, 0.08, 1.125),
            size=(0.16, 0.62, 0.042),
            bevel=0.012,
        )
        # Sloped forward continuation down the upper hull shoulder
        b.box(
            m["team"],
            center=(side * 0.23, -0.29, 0.985),
            size=(0.16, 0.24, 0.042),
            rot=(0.48, 0.0, 0.0),
            bevel=0.012,
        )
        # Wide outer sponson top-cap team plates (loud at 55° battle zoom!)
        b.box(
            m["team"],
            center=(side * 0.55, 0.02, 0.995),
            size=(0.19, 0.44, 0.042),
            rot=(0.0, side * 0.18, 0.0),
            bevel=0.012,
        )
    # Central forward deck chevron bar
    b.box(m["team"], center=(0.0, -0.34, 0.98), size=(0.24, 0.14, 0.042), rot=(0.48, 0.0, 0.0), bevel=0.010)
    return finalize_part(b)


def build_cannon(col, m, name, side):
    piv = (side * 0.56, -0.26, 0.72)
    b = make_part(name, col, piv)
    x, y, z = piv
    # Thick armored barrel sleeve
    b.cyl(m["iron_dark"], center=(x, y - 0.18, z), r_bot=0.105, r_top=0.095, depth=0.34, rot=(PI / 2, 0.0, 0.0), segs=10)
    # Brass recoil collar ring
    b.cyl(m["brass"], center=(x, y - 0.26, z), r_bot=0.118, r_top=0.118, depth=0.075, rot=(PI / 2, 0.0, 0.0), segs=10)
    # Flared muzzle barrel & tip
    b.cyl(m["plate"], center=(x, y - 0.39, z), r_bot=0.088, r_top=0.096, depth=0.22, rot=(PI / 2, 0.0, 0.0), segs=10)
    b.cyl(m["iron_dark"], center=(x, y - 0.49, z), r_bot=0.106, r_top=0.106, depth=0.06, rot=(PI / 2, 0.0, 0.0), segs=10)
    # Glowing amber muzzle aperture disc
    b.cyl(m["furnace"], center=(x, y - 0.51, z), r_bot=0.058, r_top=0.058, depth=0.03, rot=(PI / 2, 0.0, 0.0), segs=8)
    return finalize_part(b)


def build_leg(col, m, name, sx, sy):
    hip = (sx * 0.40, sy * 0.28, 0.38)
    b = make_part(name, col, hip)
    hx, hy, hz = hip
    knee = (sx * 0.68, sy * 0.48, 0.46)
    ankle = (sx * 0.72, sy * 0.52, 0.13)
    foot_c = (sx * 0.74, sy * 0.54, 0.055)

    # Upper thigh piston strut
    b.tube(m["iron_dark"], [hip, knee], [0.095, 0.09], segs=8)
    # Armored thigh shield cap
    mid_u = ((hx + knee[0]) * 0.5, (hy + knee[1]) * 0.5, (hz + knee[2]) * 0.5 + 0.06)
    yaw = math.atan2(sy * 0.20, sx * 0.28)
    b.box(m["plate"], center=mid_u, size=(0.30, 0.16, 0.13), rot=(0.0, -0.18 * sx, yaw), bevel=0.02)

    # Heavy knee cap & brass bolt
    b.sphere(m["iron_dark"], center=knee, radii=(0.105, 0.105, 0.105), u_segs=8, v_segs=6)
    b.cyl(m["brass"], center=(knee[0], knee[1], knee[2] + 0.07), r_bot=0.055, r_top=0.055, depth=0.06, segs=8)

    # Lower armored greave leg
    b.tube(m["iron"], [knee, ankle], [0.095, 0.088], segs=8)
    b.box(
        m["plate"],
        center=(sx * 0.73, sy * 0.52, 0.30),
        size=(0.18, 0.19, 0.28),
        rot=(sy * 0.10, -sx * 0.10, yaw),
        bevel=0.022,
    )

    # Broad heavy bunker-foot flat at Z = 0.0
    b.box(m["iron_dark"], center=foot_c, size=(0.28, 0.28, 0.11), rot=(0.0, 0.0, yaw), bevel=0.02)
    b.box(m["brass"], center=(foot_c[0], foot_c[1], 0.105), size=(0.16, 0.16, 0.04), rot=(0.0, 0.0, yaw), bevel=0.01)
    # Two splayed toe pads grounded at Z = 0.0
    for ang_off in (-0.42, 0.42):
        a = yaw + ang_off
        tx = foot_c[0] + math.cos(a) * 0.15
        ty = foot_c[1] + math.sin(a) * 0.15
        b.box(m["iron"], center=(tx, ty, 0.042), size=(0.14, 0.10, 0.084), rot=(0.0, 0.0, a), bevel=0.014)
    return finalize_part(b)


def make_twin_muzzle_flash(col):
    mat = bpy.data.materials.new("Bulwark_Flash_Mat")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (1.0, 0.72, 0.18, 1.0)
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.62, 0.10, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.45

    bm = bmesh.new()
    for side in (-1.0, 1.0):
        origin = Vector((side * 0.56, -0.82, 0.72))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.14, matrix=Matrix.Translation(origin))
        for k in range(4):
            m = Matrix.Translation(origin) @ Euler((0.0, k * PI / 4.0, 0.0)).to_matrix().to_4x4()
            anim_kit._add_spindle(bm, m, 0.34 if k % 2 == 0 else 0.22, 0.055)
        m_fwd = Matrix.Translation(origin + Vector((0.0, -0.18, 0.0))) @ Euler((PI / 2.0, 0.0, 0.0)).to_matrix().to_4x4()
        anim_kit._add_spindle(bm, m_fwd, 0.38, 0.065)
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
    bob = 0.032 * math.sin(t)
    p.parts["hull"] = anim_kit.trs((0.0, 0.0, bob), (1.8 * math.sin(t), 0.0, 0.0))
    p.glow = 0.92 + 0.14 * math.sin(t)
    return p


def pose_move(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    c = math.cos(t)
    # Heavy diagonal-pair quad stomp (fl+br vs fr+bl)
    pair_a_lift = max(0.0, s)
    pair_b_lift = max(0.0, -s)
    p.parts["hull"] = anim_kit.trs(
        (0.0, 0.0, 0.045 * abs(s)),
        (2.5 * c, 3.2 * s, 2.8 * s),
    )
    p.parts["leg_fl"] = anim_kit.trs((0.0, -0.12 * s, 0.08 * pair_a_lift), (0.0, 0.0, -10.0 * s))
    p.parts["leg_br"] = anim_kit.trs((0.0, -0.12 * s, 0.08 * pair_a_lift), (0.0, 0.0, 10.0 * s))
    p.parts["leg_fr"] = anim_kit.trs((0.0, 0.12 * s, 0.08 * pair_b_lift), (0.0, 0.0, 10.0 * s))
    p.parts["leg_bl"] = anim_kit.trs((0.0, 0.12 * s, 0.08 * pair_b_lift), (0.0, 0.0, -10.0 * s))
    p.glow = 0.98 + 0.10 * abs(s)
    return p


def pose_attack(i):
    p = anim_kit.Pose()
    # Frames 0..2 wind up (brace forward), FRAME 3 = HIT (sharp double recoil + muzzle flash!), 4..7 recover
    if i < 3:
        u = (i + 1) / 3.0
        p.parts["hull"] = anim_kit.trs((0.0, -0.05 * u, -0.04 * u), (4.5 * u, 0.0, 0.0))
        p.parts["cannon_left"] = anim_kit.trs((0.0, -0.04 * u, 0.0))
        p.parts["cannon_right"] = anim_kit.trs((0.0, -0.04 * u, 0.0))
        p.glow = 1.0 + 0.25 * u
    elif i == 3:
        p.parts["hull"] = anim_kit.trs((0.0, 0.14, -0.03), (-7.0, 0.0, 0.0))
        p.parts["cannon_left"] = anim_kit.trs((0.0, 0.24, 0.0))
        p.parts["cannon_right"] = anim_kit.trs((0.0, 0.24, 0.0))
        p.flash = 1.0
        p.flash_mat = anim_kit.trs((0.0, 0.0, 0.0))
        p.glow = 1.35
    else:
        u = (i - 3) / 4.0
        back = 1.0 - u
        p.parts["hull"] = anim_kit.trs((0.0, 0.14 * back, -0.03 * back), (-7.0 * back, 0.0, 0.0))
        p.parts["cannon_left"] = anim_kit.trs((0.0, 0.24 * back, 0.0))
        p.parts["cannon_right"] = anim_kit.trs((0.0, 0.24 * back, 0.0))
        if i == 4:
            p.flash = 0.42
            p.flash_mat = anim_kit.trs((0.0, 0.0, 0.0))
        p.glow = 1.0 + 0.2 * back
    return p


def pose_death(i):
    p = anim_kit.Pose()
    t = min(1.0, i / 4.0)
    ease = t * t
    p.glow = max(0.0, 1.0 - i / 3.0)
    # Hull drops onto the ground and pitches slightly forward-left
    p.parts["hull"] = anim_kit.trs((0.0, 0.0, -0.32 * ease), (8.0 * ease, -6.0 * ease, 5.0 * ease))
    # Cannons sag downward
    p.parts["cannon_left"] = anim_kit.trs((0.0, 0.06 * ease, -0.05 * ease), (-22.0 * ease, 0.0, 8.0 * ease))
    p.parts["cannon_right"] = anim_kit.trs((0.0, 0.06 * ease, -0.05 * ease), (-18.0 * ease, 0.0, -8.0 * ease))
    # Legs buckle outward flat
    p.parts["leg_fl"] = anim_kit.trs((0.08 * ease, -0.06 * ease, -0.06 * ease), (0.0, 16.0 * ease, -14.0 * ease))
    p.parts["leg_fr"] = anim_kit.trs((-0.08 * ease, -0.06 * ease, -0.06 * ease), (0.0, -16.0 * ease, 14.0 * ease))
    p.parts["leg_bl"] = anim_kit.trs((0.08 * ease, 0.06 * ease, -0.06 * ease), (0.0, 14.0 * ease, 12.0 * ease))
    p.parts["leg_br"] = anim_kit.trs((-0.08 * ease, 0.06 * ease, -0.06 * ease), (0.0, -14.0 * ease, -12.0 * ease))
    return p


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    hull = build_hull(col, m)
    team = build_team_stripes(col, m)
    c_l = build_cannon(col, m, "cannon_left", 1.0)
    c_r = build_cannon(col, m, "cannon_right", -1.0)
    leg_fl = build_leg(col, m, "leg_fl", 1.0, -1.0)
    leg_fr = build_leg(col, m, "leg_fr", -1.0, -1.0)
    leg_bl = build_leg(col, m, "leg_bl", 1.0, 1.0)
    leg_br = build_leg(col, m, "leg_br", -1.0, 1.0)
    flash_obj = make_twin_muzzle_flash(col)

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        col.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    parts = {
        "hull": hull,
        "team_stripes": team,
        "cannon_left": c_l,
        "cannon_right": c_r,
        "leg_fl": leg_fl,
        "leg_fr": leg_fr,
        "leg_bl": leg_bl,
        "leg_br": leg_br,
    }
    parent_of = {
        "hull": "rig",
        "team_stripes": "hull",
        "cannon_left": "hull",
        "cannon_right": "hull",
        "leg_fl": "rig",
        "leg_fr": "rig",
        "leg_bl": "rig",
        "leg_br": "rig",
    }
    pivots = {n: tuple(o.location) for n, o in parts.items()}

    # Export clean rest-pose .glb before keying animations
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

    # Key 4 clips × 8 frames
    emitters = []
    for mat in bpy.data.materials:
        if mat.users and mat.use_nodes and mat.name != "Bulwark_Flash_Mat":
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
    order = ["hull", "team_stripes", "cannon_left", "cannon_right", "leg_fl", "leg_fr", "leg_bl", "leg_br"]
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
