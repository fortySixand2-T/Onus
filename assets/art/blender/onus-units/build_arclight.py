"""Build, export (.glb), rig, and animate the Onus Arclight beam obelisk.

Scale & orientation (art handover §3):
- ~1.92 m top, floating cleanly at Z = 0.34 m (no plinth, no floor)
- cleanly mirrored symmetric alabaster & gold pylons, violet core prism, two
  thick tilted concentric accelerator rings, forward (-Y) twin-prong beam aperture
- dedicated `team_caps` mesh with obj["layer"] = "team" in neutral light grey
  (#DEDEDE) raised 0.024 m proud on pylon top caps, chevrons, and hanging vanes

Outputs:
- assets/models/arclight.glb
- assets/art/blender/onus-units/arclight_anim.blend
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

OUT_GLB = os.path.join(REPO, "assets/models/arclight.glb")
OUT_BLEND = os.path.join(HERE, "arclight_anim.blend")

PI = math.pi
TAU = 2.0 * PI


def make_materials():
    return {
        "alabaster": kit.make_mat("Mat_Arclight_Alabaster", "#E4DFD4", roughness=0.34, metallic=0.05, coat=0.25),
        "gold": kit.make_mat("Mat_Arclight_Gold", "#C8A44A", roughness=0.28, metallic=0.88),
        "gold_dark": kit.make_mat("Mat_Arclight_GoldDark", "#7D622A", roughness=0.38, metallic=0.80),
        "violet": kit.make_mat(
            "Mat_Arclight_Violet",
            "#9A52FF",
            roughness=0.18,
            metallic=0.05,
            emission_hex="#8C42F5",
            emission_strength=1.20,
        ),
        "team": kit.make_mat("Mat_Team_Neutral", "#DEDEDE", roughness=0.42, metallic=0.10),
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


def add_torus(builder, mat, center, major_r, minor_r, rot=(0.0, 0.0, 0.0), major_segs=24, minor_segs=8):
    rot_m = Euler(rot).to_matrix().to_4x4()
    cx, cy, cz = center
    pts = []
    for i in range(major_segs + 1):
        a = i * TAU / major_segs
        p = rot_m @ Vector((math.cos(a) * major_r, math.sin(a) * major_r, 0.0))
        pts.append((cx + p.x, cy + p.y, cz + p.z))
    builder.tube(mat, pts, [minor_r] * len(pts), segs=minor_segs)


def build_pylon(col, m, name, side):
    piv = (side * 0.34, 0.0, 1.12)
    b = make_part(name, col, piv)
    # Tapered mirrored vertical alabaster monolith hovering cleanly from Z=0.34..1.90
    b.box(
        m["alabaster"],
        center=(side * 0.36, 0.0, 1.44),
        size=(0.24, 0.42, 0.72),
        rot=(0.0, side * 0.08, 0.0),
        taper_top=(0.62, 0.56),
        bevel=0.032,
        bevel_segs=2,
    )
    b.box(
        m["alabaster"],
        center=(side * 0.36, 0.0, 0.80),
        size=(0.24, 0.42, 0.72),
        rot=(PI, -side * 0.08, 0.0),
        taper_top=(0.62, 0.56),
        bevel=0.032,
        bevel_segs=2,
    )
    # Inner gold cradle framing the core prism
    b.box(
        m["gold"],
        center=(side * 0.23, 0.0, 1.12),
        size=(0.075, 0.30, 0.78),
        bevel=0.016,
    )
    b.box(
        m["gold_dark"],
        center=(side * 0.27, 0.0, 1.12),
        size=(0.06, 0.24, 0.62),
        bevel=0.012,
    )
    # Subtle inner violet energy conduit seam
    b.box(
        m["violet"],
        center=(side * 0.20, -0.02, 1.12),
        size=(0.03, 0.07, 0.52),
        bevel=0.006,
    )
    return finalize_part(b)


def build_team_caps(col, m):
    """Bold top pylon caps, upper outer chevrons, and hanging vanes raised 0.024 m proud."""
    piv = (0.0, 0.0, 1.12)
    b = make_part("team_caps", col, piv, layer="team")
    for side in (-1.0, 1.0):
        # Loud top cap slab clearly visible from 55°
        b.box(
            m["team"],
            center=(side * 0.34, 0.0, 1.81),
            size=(0.20, 0.28, 0.075),
            rot=(0.0, side * 0.14, 0.0),
            taper_top=(0.76, 0.72),
            bevel=0.014,
        )
        # Upper outer chevron armor panel
        b.box(
            m["team"],
            center=(side * 0.48, 0.0, 1.48),
            size=(0.055, 0.28, 0.22),
            rot=(0.0, side * 0.08, 0.0),
            bevel=0.012,
        )
        # Hanging front accent pennant vane beneath center gap
        b.box(
            m["team"],
            center=(side * 0.11, 0.02, 0.46),
            size=(0.09, 0.055, 0.28),
            rot=(0.10, 0.0, side * 0.08),
            taper_top=(0.75, 0.8),
            bevel=0.010,
        )
    return finalize_part(b)


def build_core(col, m):
    piv = (0.0, 0.0, 1.12)
    b = make_part("core", col, piv)
    # Blazing faceted diamond crystal core suspended inside the pylon gap
    b.crystal(m["violet"], center=(0.0, 0.0, 1.12), length=0.68, radius=0.17, rot=(0.0, 0.0, 0.0), sides=6)
    b.crystal(m["violet"], center=(0.0, 0.0, 1.12), length=0.68, radius=0.17, rot=(PI, 0.0, 0.0), sides=6)
    return finalize_part(b)


def build_ring(col, m, name, major_r, tilt_x, tilt_y, z):
    piv = (0.0, 0.0, z)
    b = make_part(name, col, piv)
    # Thick concentric gold accelerator ring + glowing violet inner track
    add_torus(b, m["gold"], (0.0, 0.0, z), major_r, 0.055, rot=(tilt_x, tilt_y, 0.0), major_segs=24, minor_segs=8)
    add_torus(b, m["violet"], (0.0, 0.0, z), major_r - 0.045, 0.026, rot=(tilt_x, tilt_y, 0.0), major_segs=24, minor_segs=6)
    return finalize_part(b)


def build_aperture(col, m):
    piv = (0.0, 0.0, 0.92)
    b = make_part("aperture", col, piv)
    # Forward (-Y) symmetric brushed-gold twin-prong beam aperture cradling violet lens orb
    b.cyl(m["gold"], center=(0.0, -0.58, 0.92), r_bot=0.15, r_top=0.14, depth=0.18, rot=(PI / 2, 0.0, 0.0), segs=12)
    b.cyl(m["gold_dark"], center=(0.0, -0.44, 0.92), r_bot=0.11, r_top=0.13, depth=0.22, rot=(PI / 2, 0.0, 0.0), segs=10)
    b.sphere(m["violet"], center=(0.0, -0.68, 0.92), radii=(0.11, 0.11, 0.11), u_segs=10, v_segs=7)
    for side in (-1.0, 1.0):
        b.box(
            m["gold"],
            center=(side * 0.17, -0.72, 0.92),
            size=(0.055, 0.34, 0.085),
            taper_top=(0.82, 0.85),
            bevel=0.012,
        )
    # Rear counterbalance strut
    b.box(m["gold_dark"], center=(0.0, 0.42, 0.92), size=(0.18, 0.22, 0.10), bevel=0.016)
    return finalize_part(b)


def make_beam_flash(col):
    mat = bpy.data.materials.new("Arclight_Flash_Mat")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.94, 0.88, 1.0, 1.0)
    bsdf.inputs["Emission Color"].default_value = (0.64, 0.30, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.65

    bm = bmesh.new()
    origin = Vector((0.0, -0.78, 0.92))
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.15, matrix=Matrix.Translation(origin))
    # Star burst around lens
    for k in range(4):
        m = Matrix.Translation(origin) @ Euler((0.0, k * PI / 4.0, 0.0)).to_matrix().to_4x4()
        anim_kit._add_spindle(bm, m, 0.36 if k % 2 == 0 else 0.24, 0.048)
    # Forward compact laser lance kept inside the 256 px cell in all 8 directions
    m_fwd = Matrix.Translation(origin + Vector((0.0, -0.26, 0.0))) @ Euler((PI / 2.0, 0.0, 0.0)).to_matrix().to_4x4()
    anim_kit._add_spindle(bm, m_fwd, 0.44, 0.068)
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
    deg = i * 360.0 / anim_kit.FRAMES
    p.rig = anim_kit.trs((0.0, 0.0, 0.075 * s))
    p.parts["core"] = anim_kit.trs((0.0, 0.0, 0.03 * math.cos(t)), (0.0, 0.0, deg))
    p.parts["ring_inner"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, 0.0, deg))
    p.parts["ring_outer"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, 0.0, -deg))
    p.glow = 0.92 + 0.18 * s
    return p


def pose_move(i):
    p = anim_kit.Pose()
    t = i * TAU / anim_kit.FRAMES
    s = math.sin(t)
    deg = i * 360.0 / anim_kit.FRAMES
    # Smooth buoyant forward glide pitch
    p.rig = anim_kit.trs((0.0, 0.0, 0.055 * s), (10.0, 2.5 * s, 0.0))
    p.parts["core"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, 0.0, deg))
    p.parts["ring_inner"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, 0.0, deg))
    p.parts["ring_outer"] = anim_kit.trs((0.0, 0.0, 0.0), (0.0, 0.0, -deg))
    p.glow = 1.0 + 0.12 * abs(s)
    return p


def pose_attack(i):
    p = anim_kit.Pose()
    # Frames 0..2 pylons widen & rings snap level forward; FRAME 3 = BEAM LANCE FLARE
    if i < 3:
        u = (i + 1) / 3.0
        p.parts["pylon_left"] = anim_kit.trs((0.07 * u, 0.0, 0.0), (0.0, 5.0 * u, 0.0))
        p.parts["pylon_right"] = anim_kit.trs((-0.07 * u, 0.0, 0.0), (0.0, -5.0 * u, 0.0))
        p.parts["ring_inner"] = anim_kit.trs((0.0, -0.06 * u, 0.0), (-14.0 * u, 0.0, 45.0 * u))
        p.parts["ring_outer"] = anim_kit.trs((0.0, -0.06 * u, 0.0), (14.0 * u, 0.0, -45.0 * u))
        p.parts["core"] = anim_kit.trs((0.0, -0.04 * u, 0.0), (0.0, 0.0, 90.0 * u), scale=(1.0 + 0.15 * u,) * 3)
        p.glow = 1.0 + 0.30 * u
    elif i == 3:
        p.rig = anim_kit.trs((0.0, 0.09, 0.03), (-6.0, 0.0, 0.0))
        p.parts["pylon_left"] = anim_kit.trs((0.09, 0.0, 0.0), (0.0, 7.0, 0.0))
        p.parts["pylon_right"] = anim_kit.trs((-0.09, 0.0, 0.0), (0.0, -7.0, 0.0))
        p.parts["core"] = anim_kit.trs((0.0, -0.05, 0.0), (0.0, 0.0, 180.0), scale=(1.22, 1.22, 1.18))
        p.flash = 1.0
        p.glow = 1.40
    else:
        u = (i - 3) / 4.0
        back = 1.0 - u
        p.rig = anim_kit.trs((0.0, 0.09 * back, 0.03 * back), (-6.0 * back, 0.0, 0.0))
        p.parts["pylon_left"] = anim_kit.trs((0.09 * back, 0.0, 0.0), (0.0, 7.0 * back, 0.0))
        p.parts["pylon_right"] = anim_kit.trs((-0.09 * back, 0.0, 0.0), (0.0, -7.0 * back, 0.0))
        p.parts["core"] = anim_kit.trs((0.0, -0.05 * back, 0.0), (0.0, 0.0, 180.0 + 180.0 * u), scale=(1.0 + 0.22 * back,) * 3)
        if i == 4:
            p.flash = 0.50
        p.glow = 1.0 + 0.22 * back
    return p


def pose_death(i):
    p = anim_kit.Pose()
    t = min(1.0, i / 4.0)
    ease = t * t
    p.glow = max(0.0, 1.0 - i / 3.0)
    # Pylons crash inward and fall flat around darkened crystal
    p.rig = anim_kit.trs((0.0, 0.0, -0.34 * ease))
    p.parts["pylon_left"] = anim_kit.trs((0.10 * ease, 0.06 * ease, -0.22 * ease), (26.0 * ease, 68.0 * ease, 14.0 * ease))
    p.parts["pylon_right"] = anim_kit.trs((-0.10 * ease, -0.06 * ease, -0.24 * ease), (-24.0 * ease, -68.0 * ease, -14.0 * ease))
    p.parts["core"] = anim_kit.trs((0.0, 0.0, -0.46 * ease), (32.0 * ease, 28.0 * ease, 0.0), scale=(1.0 - 0.35 * ease,) * 3)
    p.parts["ring_inner"] = anim_kit.trs((0.0, 0.0, -0.36 * ease), (20.0 * ease, -16.0 * ease, 0.0))
    p.parts["ring_outer"] = anim_kit.trs((0.0, 0.0, -0.44 * ease), (-18.0 * ease, 20.0 * ease, 0.0))
    p.parts["aperture"] = anim_kit.trs((0.0, 0.10 * ease, -0.40 * ease), (22.0 * ease, 0.0, 12.0 * ease))
    p.parts["team_caps"] = anim_kit.trs((0.0, 0.0, -0.34 * ease), (20.0 * ease, 56.0 * ease, 0.0))
    return p


def main():
    anim_kit.clear_scene()
    scene = bpy.context.scene
    col = scene.collection
    m = make_materials()

    pylon_l = build_pylon(col, m, "pylon_left", 1.0)
    pylon_r = build_pylon(col, m, "pylon_right", -1.0)
    team = build_team_caps(col, m)
    core = build_core(col, m)
    ring_i = build_ring(col, m, "ring_inner", 0.54, 0.24, -0.18, 0.96)
    ring_o = build_ring(col, m, "ring_outer", 0.68, -0.22, 0.20, 0.90)
    aperture = build_aperture(col, m)
    flash_obj = make_beam_flash(col)

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        col.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    parts = {
        "pylon_left": pylon_l,
        "pylon_right": pylon_r,
        "team_caps": team,
        "core": core,
        "ring_inner": ring_i,
        "ring_outer": ring_o,
        "aperture": aperture,
    }
    parent_of = {n: "rig" for n in parts}
    pivots = {n: tuple(o.location) for n, o in parts.items()}

    for n, o in parts.items():
        o.parent = rig
        o.location = Vector(pivots[n])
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
        if mat.users and mat.use_nodes and mat.name != "Arclight_Flash_Mat":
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
    order = sorted(parts.keys())
    for c, clip in enumerate(anim_kit.CLIPS):
        first = 1 + c * anim_kit.STRIDE
        scene.timeline_markers.new(clip, frame=first)
        for i in range(anim_kit.FRAMES):
            pose = pose_fns[clip](i)
            frame = first + i
            key(rig, pose.rig, frame)
            for name in order:
                local = Matrix.Translation(Vector(pivots[name])) @ pose.parts.get(name, anim_kit.trs())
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
