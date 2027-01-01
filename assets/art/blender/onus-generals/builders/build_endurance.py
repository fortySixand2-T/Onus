"""The Ash-Keeper (endurance) — Onus General Builder.

Local conventions:
- Centered at (0, 0, 0), facing -Y (front), +Z (up)
- Character's RIGHT is -X; character's LEFT is +X
- Boots, robe skirt hem, and relic staff ferrule grounded cleanly at Z = 0.0
- Strictly ZERO orange/yellow/amber: all emissives are pure deep blood crimson / ruby red.
"""

import math
from mathutils import Euler, Matrix, Vector

from kit import (
    MultiMatMeshBuilder,
    make_mat,
    create_general_rig,
    add_showcase_plinth,
)


def _add_vein_strip(b, mat, pts, r_start=0.015, r_mid=0.013, r_end=0.008, segs=3):
    """Sharp crystalline magma fissure strip (default segs=3 for crisp low-poly edge)."""
    n = len(pts)
    if n == 2:
        radii = [r_start, r_end]
    elif n == 3:
        radii = [r_start, r_mid, r_end]
    else:
        radii = [r_start + (r_end - r_start) * (i / (n - 1)) for i in range(n)]
    b.tube(mat, pts, radii, segs=segs, cap_ends=True, smooth=False)


def _add_chain_links(b, mat, p_start, p_end, count=3, radius=0.020, thick=0.007):
    a = Vector(p_start)
    c = Vector(p_end)
    for i in range(count):
        t = (i + 0.5) / count
        pos = a.lerp(c, t)
        rot_z = math.pi * 0.5 if (i % 2 == 1) else 0.0
        b.ring(
            mat,
            center=(pos.x, pos.y, pos.z),
            major_r=radius,
            minor_r=thick,
            rot=(math.pi * 0.5, 0.0, rot_z),
            segs=5,
            profile_segs=3,
            smooth=False,
        )


def _xform_pt(center, rot, local_pt):
    mat = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    v = mat @ Vector(local_pt)
    return (v.x, v.y, v.z)


def _pauldron_pt(center, radii, tilt_y, sx, u_ang, v_elev, push=0.0):
    """Map (u_ang, v_elev) onto the exact outer surface of a tilted pauldron ellipsoid.

    u_ang = 0 -> straight outward (sx * X), u_ang = -pi/2 -> front (-Y), u_ang = +pi/2 -> back (+Y).
    """
    rx, ry, rz = radii
    lx = sx * math.cos(v_elev) * math.cos(u_ang) * (rx + push)
    ly = math.cos(v_elev) * math.sin(u_ang) * (ry + push)
    lz = math.sin(v_elev) * (rz + push)
    v = Euler((0.0, tilt_y, 0.0), "XYZ").to_matrix() @ Vector((lx, ly, lz))
    return (center[0] + v.x, center[1] + v.y, center[2] + v.z)


def _build_body(col, root, mats):
    m_obsidian = mats["obsidian"]
    m_slate = mats["slate"]
    m_robe = mats["robe"]
    m_void = mats["void"]
    m_crimson = mats["crimson"]
    m_crimson_deep = mats["crimson_deep"]

    b = MultiMatMeshBuilder("Mesh_Body_endurance", col, parent=root)

    # ------------------------------------------------------------------
    # 1. Grounded Obsidian Armored Boots, Greaves & Knee Cops (Z = 0.0..1.05)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        yaw = -sx * 0.24
        bx = sx * 0.30
        by = -0.02

        # Flat thick boot sole flush at Z = 0.0
        b.box(
            m_obsidian,
            center=(bx + sx * 0.02, by - 0.08, 0.032),
            size=(0.20, 0.35, 0.064),
            rot=(0.0, 0.0, yaw),
            taper_top=(0.90, 0.90),
            taper_bot=(1.04, 1.04),
            bevel=0.0,
            smooth=False,
        )
        # Sculpted armored toe cap / vamp
        b.box(
            m_obsidian,
            center=(bx + sx * 0.04, by - 0.14, 0.092),
            size=(0.175, 0.22, 0.105),
            rot=(0.22, 0.0, yaw),
            taper_top=(0.76, 0.72),
            bevel=0.012,
            bevel_segs=1,
            smooth=False,
        )
        # Slate toe ridge trim (clean un-beveled prism)
        b.box(
            m_slate,
            center=(bx + sx * 0.045, by - 0.16, 0.128),
            size=(0.072, 0.165, 0.046),
            rot=(0.28, 0.0, yaw),
            taper_top=(0.56, 0.78),
            bevel=0.0,
            smooth=False,
        )
        # Ankle cuff & heel block
        b.box(
            m_slate,
            center=(bx, by + 0.01, 0.135),
            size=(0.18, 0.195, 0.105),
            rot=(0.0, 0.0, yaw),
            taper_top=(0.90, 0.90),
            bevel=0.0,
            smooth=False,
        )

        # Heavy beveled lower leg greave (Z = 0.15..0.58)
        b.loft(
            m_obsidian,
            rings=[
                (0.15, 0.095, 0.105, bx, by + 0.01),
                (0.36, 0.118, 0.128, bx + sx * 0.012, by - 0.015),
                (0.58, 0.124, 0.128, bx + sx * 0.01, by - 0.03),
            ],
            segs=7,
            smooth=False,
        )
        # Front vertical shin guard ridge
        b.box(
            m_slate,
            center=(bx + sx * 0.028, by - 0.125, 0.36),
            size=(0.068, 0.058, 0.35),
            rot=(0.08, -sx * 0.04, yaw * 0.8),
            taper_top=(1.15, 0.95),
            taper_bot=(0.72, 0.82),
            bevel=0.0,
            smooth=False,
        )
        # Diamond knee cop (poleyn)
        b.box(
            m_obsidian,
            center=(bx + sx * 0.03, by - 0.145, 0.59),
            size=(0.145, 0.092, 0.165),
            rot=(0.12, 0.0, yaw * 0.7),
            taper_top=(0.66, 0.74),
            taper_bot=(0.70, 0.76),
            bevel=0.014,
            bevel_segs=1,
            smooth=False,
        )
        b.box(
            m_slate,
            center=(bx + sx * 0.034, by - 0.180, 0.59),
            size=(0.072, 0.042, 0.112),
            rot=(0.12, 0.0, yaw * 0.7),
            taper_top=(0.42, 0.52),
            taper_bot=(0.52, 0.62),
            bevel=0.0,
            smooth=False,
        )
        # Proud crimson knee seam glint
        _add_vein_strip(
            b,
            m_crimson,
            [
                (bx + sx * 0.03, by - 0.194, 0.625),
                (bx + sx * 0.036, by - 0.204, 0.585),
                (bx + sx * 0.03, by - 0.190, 0.545),
            ],
            r_start=0.008,
            r_mid=0.012,
            r_end=0.007,
            segs=3,
        )

        # Hidden cloth thigh inside robe skirts
        b.loft(
            m_robe,
            rings=[
                (0.58, 0.122, 0.126, bx + sx * 0.01, by - 0.02),
                (1.06, 0.172, 0.172, sx * 0.20, 0.02),
            ],
            segs=6,
            smooth=True,
        )

    # ------------------------------------------------------------------
    # 2. Draped Monastic Robe Skirts & Sweeping Back Cloak (Z = 0.02..1.78)
    # ------------------------------------------------------------------
    b.loft(
        m_robe,
        rings=[
            (0.32, 0.36, 0.26, 0.0, 0.06),
            (0.76, 0.38, 0.26, 0.0, 0.02),
            (1.14, 0.36, 0.25, 0.0, 0.01),
        ],
        segs=8,
        smooth=True,
    )

    # Heavy front hanging monastic tabard (Z = 0.16..1.06)
    b.box(
        m_robe,
        center=(0.0, -0.245, 0.62),
        size=(0.33, 0.082, 0.86),
        rot=(-0.06, 0.0, 0.0),
        taper_top=(0.82, 0.85),
        taper_bot=(1.18, 1.0),
        bevel=0.012,
        bevel_segs=1,
        smooth=True,
    )
    # Tattered notch tips on bottom edge of front tabard
    for tx, tz, w, h, ry in (
        (-0.13, 0.17, 0.11, 0.18, 0.08),
        (0.0, 0.14, 0.12, 0.22, -0.02),
        (0.13, 0.19, 0.10, 0.15, -0.10),
    ):
        b.box(
            m_robe,
            center=(tx, -0.27, tz),
            size=(w, 0.052, h),
            rot=(-0.07, ry, 0.0),
            taper_top=(1.0, 1.0),
            taper_bot=(0.20, 0.50),
            bevel=0.0,
            smooth=False,
        )
    # Raised central front cloth fold ridge
    b.box(
        m_obsidian,
        center=(0.0, -0.285, 0.66),
        size=(0.072, 0.030, 0.72),
        rot=(-0.06, 0.0, 0.0),
        taper_top=(0.72, 0.80),
        taper_bot=(0.95, 0.80),
        bevel=0.0,
        smooth=False,
    )

    # Sweeping back monastic cloak grounded cleanly near Z = 0.02
    b.loft(
        m_robe,
        rings=[
            (0.02, 0.64, 0.14, 0.0, 0.34),
            (0.62, 0.55, 0.17, 0.0, 0.30),
            (1.24, 0.48, 0.18, 0.0, 0.26),
            (1.78, 0.42, 0.15, 0.0, 0.20),
        ],
        segs=8,
        smooth=True,
    )
    # Flanking sweeping cloak wing panels for heroic A-frame silhouette
    for sx in (-1.0, 1.0):
        b.box(
            m_robe,
            center=(sx * 0.49, 0.17, 0.58),
            size=(0.24, 0.17, 1.12),
            rot=(0.14, sx * 0.22, sx * 0.36),
            taper_top=(0.68, 0.80),
            taper_bot=(1.28, 0.85),
            bevel=0.0,
            smooth=True,
        )

    # ------------------------------------------------------------------
    # 3. Waist Belt, Iron Buckle, Hip Tassets & Hanging Talisman Plates
    # ------------------------------------------------------------------
    b.loft(
        m_robe,
        rings=[
            (1.00, 0.37, 0.26, 0.0, -0.01),
            (1.13, 0.38, 0.27, 0.0, -0.01),
        ],
        segs=8,
        smooth=True,
    )
    # Twin slate belt stud clasps flanking the central buckle
    for sx in (-1.0, 1.0):
        b.box(
            m_slate,
            center=(sx * 0.155, -0.262, 1.07),
            size=(0.042, 0.028, 0.052),
            rot=(0.0, 0.0, sx * 0.42),
            bevel=0.0,
            smooth=False,
        )
    # Chunky octagonal iron belt buckle
    b.ring(
        m_slate,
        center=(0.0, -0.278, 1.07),
        major_r=0.088,
        minor_r=0.022,
        rot=(math.pi * 0.5, 0.0, 0.0),
        segs=8,
        profile_segs=3,
        smooth=False,
    )
    b.box(
        m_obsidian,
        center=(0.0, -0.284, 1.07),
        size=(0.095, 0.032, 0.026),
        bevel=0.0,
        smooth=False,
    )

    # Diagonal harness straps leading up chest
    for sx in (-1.0, 1.0):
        b.box(
            m_slate,
            center=(sx * 0.19, -0.268, 1.24),
            size=(0.070, 0.036, 0.28),
            rot=(0.16, sx * 0.24, 0.0),
            bevel=0.0,
            smooth=False,
        )

    # Fractured obsidian hip tassets with PROUD multi-branching crimson cracks
    for sx in (-1.0, 1.0):
        t_center = (sx * 0.39, -0.09, 0.87)
        t_rot = (0.06, -sx * 0.28, sx * 0.42)
        b.box(
            m_obsidian,
            center=t_center,
            size=(0.14, 0.30, 0.36),
            rot=t_rot,
            taper_top=(0.95, 0.78),
            taper_bot=(1.05, 1.15),
            bevel=0.014,
            bevel_segs=1,
            smooth=False,
        )
        # Slate armored top/outer frame bars
        b.box(
            m_slate,
            center=_xform_pt(t_center, t_rot, (sx * 0.056, 0.0, 0.162)),
            size=(0.065, 0.255, 0.044),
            rot=t_rot,
            bevel=0.0,
            smooth=False,
        )
        b.box(
            m_slate,
            center=_xform_pt(t_center, t_rot, (sx * 0.056, -0.132, 0.0)),
            size=(0.052, 0.040, 0.33),
            rot=t_rot,
            bevel=0.0,
            smooth=False,
        )
        # Exact local-space proud multi-branching crimson cracks on outer face (sx * 0.076)
        _add_vein_strip(
            b,
            m_crimson,
            [
                _xform_pt(t_center, t_rot, (sx * 0.076, -0.07, 0.105)),
                _xform_pt(t_center, t_rot, (sx * 0.080, -0.01, 0.020)),
                _xform_pt(t_center, t_rot, (sx * 0.082, -0.08, -0.075)),
            ],
            r_start=0.014,
            r_mid=0.017,
            r_end=0.009,
            segs=3,
        )
        _add_vein_strip(
            b,
            m_crimson,
            [
                _xform_pt(t_center, t_rot, (sx * 0.080, -0.01, 0.020)),
                _xform_pt(t_center, t_rot, (sx * 0.080, 0.075, 0.055)),
                _xform_pt(t_center, t_rot, (sx * 0.078, 0.105, -0.025)),
            ],
            r_start=0.013,
            r_mid=0.011,
            r_end=0.007,
            segs=3,
        )
        _add_vein_strip(
            b,
            m_crimson_deep,
            [
                _xform_pt(t_center, t_rot, (sx * 0.078, -0.01, -0.005)),
                _xform_pt(t_center, t_rot, (sx * 0.078, 0.045, -0.105)),
            ],
            r_start=0.011,
            r_mid=0.010,
            r_end=0.007,
            segs=3,
        )

    # Two hanging front stone talisman plates suspended by slim iron chains
    for tx, tz, yaw in ((-0.19, 0.72, -0.14), (0.16, 0.69, 0.16)):
        _add_chain_links(
            b,
            m_slate,
            (tx, -0.295, 1.02),
            (tx, -0.305, tz + 0.115),
            count=3,
            radius=0.020,
            thick=0.007,
        )
        b.box(
            m_obsidian,
            center=(tx, -0.308, tz),
            size=(0.105, 0.036, 0.21),
            rot=(-0.05, 0.0, yaw),
            taper_top=(0.88, 1.0),
            taper_bot=(0.68, 0.85),
            bevel=0.0,
            smooth=False,
        )
        b.box(
            m_slate,
            center=(tx, -0.312, tz + 0.095),
            size=(0.112, 0.044, 0.030),
            rot=(-0.05, 0.0, yaw),
            bevel=0.0,
            smooth=False,
        )

    # ------------------------------------------------------------------
    # 4. Broad Fractured Basalt Chest Cuirass & Gorget (Z = 1.12..1.88)
    # ------------------------------------------------------------------
    b.loft(
        m_robe,
        rings=[
            (1.12, 0.36, 0.25, 0.0, 0.00),
            (1.48, 0.46, 0.29, 0.0, -0.02),
            (1.86, 0.36, 0.25, 0.0, 0.02),
        ],
        segs=8,
        smooth=True,
    )

    # Main heavy front obsidian chest cuirass (angled chevron silhouette)
    b.box(
        m_obsidian,
        center=(0.0, -0.215, 1.51),
        size=(0.56, 0.24, 0.42),
        rot=(-0.10, 0.0, 0.0),
        taper_top=(1.12, 0.90),
        taper_bot=(0.68, 0.72),
        bevel=0.024,
        bevel_segs=1,
        smooth=False,
    )
    # Layered fractured left/right pectoral armor plates + slate lower chevron V-trim
    for sx in (-1.0, 1.0):
        b.box(
            m_obsidian,
            center=(sx * 0.175, -0.282, 1.56),
            size=(0.275, 0.135, 0.245),
            rot=(-0.14, sx * 0.18, sx * 0.28),
            taper_top=(1.05, 0.85),
            taper_bot=(0.74, 0.74),
            bevel=0.016,
            bevel_segs=1,
            smooth=False,
        )
        # Upper outer slate facet slab
        b.box(
            m_slate,
            center=(sx * 0.21, -0.312, 1.62),
            size=(0.17, 0.052, 0.075),
            rot=(-0.14, sx * 0.22, sx * 0.30),
            bevel=0.0,
            smooth=False,
        )
        # Lower slate chevron trim meeting sharply at center V
        b.box(
            m_slate,
            center=(sx * 0.135, -0.326, 1.38),
            size=(0.30, 0.068, 0.060),
            rot=(-0.14, -sx * 0.48, sx * 0.22),
            bevel=0.0,
            smooth=False,
        )

    # Proud multi-branching glowing ruby-crimson chest crack veins
    _add_vein_strip(
        b,
        m_crimson,
        [
            (0.00, -0.376, 1.60),
            (-0.02, -0.388, 1.50),
            (0.03, -0.372, 1.39),
            (0.00, -0.352, 1.30),
        ],
        r_start=0.019,
        r_mid=0.022,
        r_end=0.011,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson,
        [
            (-0.02, -0.386, 1.52),
            (-0.14, -0.378, 1.56),
            (-0.26, -0.350, 1.51),
            (-0.30, -0.332, 1.44),
        ],
        r_start=0.017,
        r_mid=0.015,
        r_end=0.008,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson,
        [
            (-0.01, -0.386, 1.49),
            (0.13, -0.376, 1.54),
            (0.24, -0.348, 1.61),
        ],
        r_start=0.017,
        r_mid=0.015,
        r_end=0.009,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson_deep,
        [
            (-0.14, -0.378, 1.56),
            (-0.18, -0.366, 1.45),
        ],
        r_start=0.013,
        r_mid=0.011,
        r_end=0.007,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson_deep,
        [
            (0.12, -0.374, 1.53),
            (0.18, -0.362, 1.43),
            (0.13, -0.350, 1.36),
        ],
        r_start=0.013,
        r_mid=0.011,
        r_end=0.007,
        segs=3,
    )

    # Rear armored carapace under cloak shoulders
    b.box(
        m_obsidian,
        center=(0.0, 0.25, 1.56),
        size=(0.64, 0.16, 0.44),
        rot=(0.12, 0.0, 0.0),
        taper_top=(1.12, 0.85),
        taper_bot=(0.82, 0.85),
        bevel=0.0,
        smooth=False,
    )
    b.box(
        m_slate,
        center=(0.0, 0.31, 1.56),
        size=(0.11, 0.08, 0.38),
        rot=(0.12, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )

    # Thick monastic cowl scarf / gorget framing the base of the hood
    b.loft(
        m_robe,
        rings=[
            (1.66, 0.34, 0.27, 0.0, -0.02),
            (1.86, 0.27, 0.23, 0.0, 0.00),
        ],
        segs=8,
        smooth=True,
    )
    b.arc(
        m_slate,
        center=(0.0, -0.03, 1.73),
        major_r=0.285,
        minor_r=0.036,
        start_ang=-math.pi * 0.84,
        end_ang=-math.pi * 0.16,
        rot=(0.14, 0.0, 0.0),
        segs=8,
        profile_segs=3,
        smooth=False,
    )
    for sx in (-1.0, 1.0):
        b.crystal(
            m_slate,
            center=(sx * 0.29, -0.262, 1.69),
            length=0.14,
            radius=0.066,
            rot=(math.pi * 0.5, 0.0, sx * 0.42),
            sides=4,
            asym=0.5,
        )

    # ------------------------------------------------------------------
    # 5. Broad Spiked Fractured-Basalt Shoulder Pauldrons (width ~1.48m)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        p_ctr = (sx * 0.50, -0.01, 1.76)
        p_rad = (0.245, 0.275, 0.215)
        tilt_y = sx * 0.36  # slopes cleanly downward over shoulder!

        # Main obsidian dome core
        b.sphere(
            m_obsidian,
            center=p_ctr,
            radii=p_rad,
            rot=(0.0, tilt_y, 0.0),
            u_segs=8,
            v_segs=5,
            smooth=False,
        )

        # Lower flared slate pauldron flange
        b.box(
            m_slate,
            center=(p_ctr[0] + sx * 0.12, p_ctr[1], p_ctr[2] - 0.155),
            size=(0.28, 0.44, 0.095),
            rot=(0.0, sx * 0.42, 0.0),
            taper_top=(0.82, 0.85),
            taper_bot=(1.12, 1.05),
            bevel=0.012,
            bevel_segs=1,
            smooth=False,
        )

        # Sculpted angular basalt armor shard plates hovering slightly proud on dome
        # separated by blazing ruby-crimson magma fissures!
        plate_defs = [
            (-0.98, 0.55, (0.14, 0.13, 0.042)),
            (-0.22, 0.72, (0.15, 0.14, 0.045)),
            (-0.48, 0.14, (0.14, 0.13, 0.042)),
            (0.28, 0.28, (0.13, 0.13, 0.040)),
        ]
        for u_a, v_e, psz in plate_defs:
            pt = _pauldron_pt(p_ctr, p_rad, tilt_y, sx, u_a, v_e, push=0.004)
            nrm = (Vector(pt) - Vector(p_ctr)).normalized()
            q = Vector((0.0, 0.0, 1.0)).rotation_difference(nrm).to_euler("XYZ")
            b.box(
                m_slate if u_a > -0.35 and v_e > 0.5 else m_obsidian,
                center=pt,
                size=psz,
                rot=(q.x, q.y, q.z),
                taper_top=(0.82, 0.82),
                bevel=0.0,
                smooth=False,
            )

        # Multi-branching PROUD ruby-crimson magma cracks blazing across outer/front/top dome
        vein_paths = [
            (m_crimson, [(-1.32, 0.40), (-0.78, 0.36), (-0.28, 0.44), (0.28, 0.50)], 0.015, 0.017, 0.011),
            (m_crimson, [(-0.78, 0.36), (-0.82, 0.02), (-0.52, -0.16)], 0.014, 0.014, 0.009),
            (m_crimson, [(-0.28, 0.44), (-0.12, 0.06), (0.16, -0.06)], 0.014, 0.013, 0.009),
            (m_crimson_deep, [(-0.78, 0.36), (-0.64, 0.82), (-0.20, 1.02)], 0.013, 0.012, 0.008),
            (m_crimson_deep, [(-0.28, 0.44), (0.18, 0.14), (0.58, 0.08)], 0.013, 0.011, 0.008),
        ]
        for vmat, uvs, rs, rm, re in vein_paths:
            pts = [_pauldron_pt(p_ctr, p_rad, tilt_y, sx, u, v, push=0.016) for (u, v) in uvs]
            _add_vein_strip(b, vmat, pts, r_start=rs, r_mid=rm, r_end=re, segs=3)

        # Chunky angled outer spikes (reaches out cleanly to ~±0.74m)
        b.crystal(
            m_obsidian,
            center=(p_ctr[0] + sx * 0.08, p_ctr[1] - 0.04, p_ctr[2] + 0.21),
            length=0.22,
            radius=0.066,
            rot=(0.12, sx * 0.44, 0.0),
            sides=4,
            asym=0.68,
        )
        b.crystal(
            m_slate,
            center=(p_ctr[0] + sx * 0.20, p_ctr[1] + 0.03, p_ctr[2] + 0.07),
            length=0.19,
            radius=0.056,
            rot=(-0.08, sx * 0.88, 0.0),
            sides=4,
            asym=0.66,
        )

    # ------------------------------------------------------------------
    # 6. Arms & Heavy Spiked Gauntlets
    # ------------------------------------------------------------------
    # --- RIGHT ARM (-X): Raised forward gripping upright relic staff at (-0.68, -0.32, 1.42) ---
    b.tube(
        m_robe,
        [(-0.50, 0.00, 1.66), (-0.66, -0.06, 1.46), (-0.68, -0.22, 1.42)],
        [0.125, 0.115, 0.095],
        segs=6,
        smooth=True,
    )
    b.tube(
        m_obsidian,
        [(-0.67, -0.10, 1.45), (-0.68, -0.28, 1.42)],
        [0.108, 0.092],
        segs=7,
        smooth=False,
    )
    b.ring(
        m_slate,
        center=(-0.672, -0.13, 1.445),
        major_r=0.105,
        minor_r=0.020,
        rot=(math.pi * 0.45, 0.0, 0.08),
        segs=7,
        profile_segs=3,
        smooth=False,
    )
    b.crystal(
        m_slate,
        center=(-0.78, -0.18, 1.46),
        length=0.13,
        radius=0.038,
        rot=(0.15, -1.25, 0.0),
        sides=4,
        asym=0.65,
    )
    # Subtle proud crimson seam on right bracer outer face
    _add_vein_strip(
        b,
        m_crimson,
        [(-0.77, -0.14, 1.46), (-0.78, -0.21, 1.43), (-0.76, -0.27, 1.42)],
        r_start=0.010,
        r_mid=0.012,
        r_end=0.008,
        segs=3,
    )
    b.box(
        m_obsidian,
        center=(-0.67, -0.315, 1.42),
        size=(0.145, 0.155, 0.135),
        rot=(0.0, 0.0, 0.12),
        bevel=0.012,
        bevel_segs=1,
        smooth=False,
    )
    for fz in (1.465, 1.43, 1.395, 1.36):
        b.box(
            m_slate,
            center=(-0.68, -0.382, fz),
            size=(0.082, 0.048, 0.028),
            rot=(0.0, 0.0, 0.10),
            bevel=0.0,
            smooth=False,
        )

    # --- LEFT ARM (+X): Hanging powerfully at side with spiked fractured gauntlet ---
    b.tube(
        m_robe,
        [(0.50, 0.00, 1.66), (0.64, 0.02, 1.39), (0.67, -0.09, 1.12)],
        [0.125, 0.118, 0.105],
        segs=6,
        smooth=True,
    )
    b.tube(
        m_obsidian,
        [(0.64, 0.00, 1.38), (0.68, -0.10, 1.09)],
        [0.132, 0.105],
        segs=7,
        smooth=False,
    )
    b.ring(
        m_slate,
        center=(0.645, -0.01, 1.36),
        major_r=0.128,
        minor_r=0.024,
        rot=(0.35, -0.12, 0.0),
        segs=7,
        profile_segs=3,
        smooth=False,
    )
    # 3 sharp outward slate forearm spikes on left gauntlet
    for sp_z, sp_y, sp_l in ((1.31, -0.02, 0.14), (1.22, -0.06, 0.15), (1.13, -0.10, 0.12)):
        b.crystal(
            m_slate,
            center=(0.785, sp_y, sp_z),
            length=sp_l,
            radius=0.038,
            rot=(0.20, 1.28, 0.0),
            sides=4,
            asym=0.68,
        )
    # Proud slate outer plate framing multi-branching crimson cracks on left gauntlet!
    b.box(
        m_slate,
        center=(0.742, -0.095, 1.22),
        size=(0.042, 0.11, 0.24),
        rot=(0.32, -0.14, 0.55),
        bevel=0.0,
        smooth=False,
    )
    _add_vein_strip(
        b,
        m_crimson,
        [
            (0.755, -0.095, 1.335),
            (0.780, -0.122, 1.235),
            (0.758, -0.165, 1.125),
        ],
        r_start=0.012,
        r_mid=0.015,
        r_end=0.009,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson,
        [
            (0.780, -0.122, 1.235),
            (0.748, -0.168, 1.255),
        ],
        r_start=0.012,
        r_mid=0.010,
        r_end=0.007,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson_deep,
        [
            (0.774, -0.115, 1.21),
            (0.784, -0.068, 1.165),
        ],
        r_start=0.011,
        r_mid=0.009,
        r_end=0.007,
        segs=3,
    )
    # Heavy clenched left hand/fist
    b.box(
        m_obsidian,
        center=(0.675, -0.135, 1.01),
        size=(0.145, 0.155, 0.145),
        rot=(0.22, -0.10, -0.18),
        bevel=0.012,
        bevel_segs=1,
        smooth=False,
    )
    for fi, fy in enumerate((-0.205, -0.165, -0.125, -0.088)):
        b.box(
            m_slate,
            center=(0.66 + fi * 0.006, fy, 0.935),
            size=(0.066, 0.036, 0.080),
            rot=(0.25, -0.30, -0.15),
            taper_bot=(0.68, 0.78),
            bevel=0.0,
            smooth=False,
        )

    # ------------------------------------------------------------------
    # 7. Continuous Peaked Monastic Cowled Hood, Layered Fold Ridges & Void Face
    # ------------------------------------------------------------------
    # Rear/crown peaked cowl shell tapering cleanly to rear-swept gothic peak
    b.loft(
        m_robe,
        rings=[
            (1.78, 0.245, 0.225, 0.0, 0.07),
            (1.98, 0.248, 0.228, 0.0, 0.06),
            (2.14, 0.195, 0.208, 0.0, 0.05),
            (2.26, 0.105, 0.150, 0.0, 0.08),
            (2.35, 0.022, 0.036, 0.0, 0.14),
        ],
        segs=8,
        smooth=True,
    )

    # Sleek angled peaked roof ridge running smoothly from crown forward to brow beak
    b.box(
        m_robe,
        center=(0.0, -0.06, 2.245),
        size=(0.21, 0.34, 0.085),
        rot=(0.18, 0.0, 0.0),
        taper_top=(0.30, 0.78),
        taper_bot=(1.08, 1.00),
        bevel=0.0,
        smooth=False,
    )
    # Crisp slate seam spine tracing the forward brow peak
    b.tube(
        m_slate,
        [(0.0, 0.14, 2.345), (0.0, -0.06, 2.285), (0.0, -0.235, 2.238)],
        [0.015, 0.020, 0.013],
        segs=3,
        cap_ends=True,
        smooth=False,
    )

    # Continuous A-frame layered cowl folds sweeping from brow peak straight into gorget
    for sx in (-1.0, 1.0):
        # Outer draped cloth cowl hood edge
        b.tube(
            m_robe,
            [
                (0.0, -0.225, 2.232),
                (sx * 0.135, -0.210, 2.135),
                (sx * 0.205, -0.175, 1.985),
                (sx * 0.205, -0.145, 1.835),
            ],
            [0.044, 0.062, 0.064, 0.056],
            segs=6,
            cap_ends=True,
            smooth=True,
        )
        # Inner layered cloth-fold ridge framing the dark face recess
        b.tube(
            m_slate,
            [
                (0.0, -0.236, 2.212),
                (sx * 0.120, -0.222, 2.120),
                (sx * 0.180, -0.188, 1.975),
                (sx * 0.172, -0.165, 1.840),
            ],
            [0.018, 0.023, 0.022, 0.018],
            segs=4,
            cap_ends=True,
            smooth=False,
        )

    # Pure pitch-black recessed void face cavity nestled deep behind cowl folds
    b.sphere(
        m_void,
        center=(0.0, -0.075, 1.985),
        radii=(0.155, 0.105, 0.185),
        u_segs=8,
        v_segs=5,
        smooth=True,
    )

    # Twin razor-sharp angled glowing pure ruby-crimson eyes peering straight forward (-Y)
    for sx in (-1.0, 1.0):
        b.box(
            m_crimson,
            center=(sx * 0.066, -0.176, 2.025),
            size=(0.074, 0.026, 0.022),
            rot=(0.0, -sx * 0.36, -sx * 0.16),
            taper_top=(0.72, 0.7),
            taper_bot=(0.86, 0.7),
            bevel=0.0,
            smooth=False,
        )

    return b.finalize()


def _build_weapon(col, root, mats):
    m_obsidian = mats["obsidian"]
    m_slate = mats["slate"]
    m_robe = mats["robe"]
    m_crimson = mats["crimson"]
    m_crimson_deep = mats["crimson_deep"]

    b = MultiMatMeshBuilder("Mesh_Weapon_endurance", col, parent=root)

    # Upright blackened-iron relic staff anchored solidly at Z = 0.0
    sx, sy = -0.68, -0.32

    # Grounded spiked butt ferrule sitting flush at Z = 0.0
    b.cyl(
        m_slate,
        center=(sx, sy, 0.065),
        r_bot=0.004,
        r_top=0.048,
        depth=0.13,
        segs=6,
        smooth=False,
    )
    b.cyl(
        m_obsidian,
        center=(sx, sy, 0.175),
        r_bot=0.056,
        r_top=0.038,
        depth=0.09,
        segs=6,
        smooth=False,
    )
    b.ring(
        m_slate,
        center=(sx, sy, 0.225),
        major_r=0.046,
        minor_r=0.015,
        segs=6,
        profile_segs=3,
        smooth=False,
    )

    # Main tall iron shaft rising cleanly to brazier base (Z = 0.22..1.92)
    b.cyl(
        m_slate,
        center=(sx, sy, 1.07),
        r_bot=0.032,
        r_top=0.036,
        depth=1.70,
        segs=7,
        smooth=True,
    )

    # Cloth/leather grip wrap around right hand (Z = 1.25..1.58)
    b.cyl(
        m_robe,
        center=(sx, sy, 1.42),
        r_bot=0.044,
        r_top=0.044,
        depth=0.33,
        segs=6,
        smooth=True,
    )
    for cz, mr in ((0.88, 0.044), (1.24, 0.048), (1.59, 0.050), (1.84, 0.062)):
        b.ring(
            m_obsidian,
            center=(sx, sy, cz),
            major_r=mr,
            minor_r=0.015,
            segs=6,
            profile_segs=3,
            smooth=False,
        )

    # Flared sculpted brazier neck capital (Z = 1.86..2.09)
    b.loft(
        m_slate,
        rings=[
            (1.86, 0.048, 0.048, sx, sy),
            (1.94, 0.088, 0.088, sx, sy),
            (2.04, 0.072, 0.072, sx, sy),
            (2.09, 0.145, 0.145, sx, sy),
        ],
        segs=6,
        smooth=False,
    )

    # Ornate spiked iron brazier-censer bowl (Z = 2.08..2.22)
    b.loft(
        m_obsidian,
        rings=[
            (2.08, 0.115, 0.115, sx, sy),
            (2.14, 0.185, 0.185, sx, sy),
            (2.22, 0.212, 0.212, sx, sy),
        ],
        segs=8,
        smooth=False,
    )
    # Crisp lower collar & upper jagged crown ring
    b.ring(
        m_slate,
        center=(sx, sy, 2.20),
        major_r=0.206,
        minor_r=0.021,
        segs=10,
        profile_segs=3,
        smooth=False,
    )
    b.ring(
        m_slate,
        center=(sx, sy, 2.40),
        major_r=0.228,
        minor_r=0.024,
        segs=10,
        profile_segs=3,
        smooth=False,
    )

    # 6 crisp beveled iron cage ribs terminating in sharp crown spikes at Z = 2.58m
    for i in range(6):
        ang = i * (math.pi / 3.0) + math.pi / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        rib_pts = [
            (sx + ca * 0.158, sy + sa * 0.158, 2.10),
            (sx + ca * 0.216, sy + sa * 0.216, 2.21),
            (sx + ca * 0.236, sy + sa * 0.236, 2.34),
            (sx + ca * 0.240, sy + sa * 0.240, 2.46),
        ]
        b.tube(
            m_slate,
            rib_pts,
            [0.022, 0.026, 0.023, 0.018],
            segs=4,
            cap_ends=True,
            smooth=False,
        )
        # Outward mid-rib bracket fin for chunky silhouette
        b.box(
            m_obsidian,
            center=(sx + ca * 0.242, sy + sa * 0.242, 2.40),
            size=(0.044, 0.036, 0.056),
            rot=(0.0, 0.0, ang),
            bevel=0.0,
            smooth=False,
        )
        # Jagged crown spike rising to Z = 2.58m
        b.crystal(
            m_slate,
            center=(sx + ca * 0.246, sy + sa * 0.246, 2.505),
            length=0.175,
            radius=0.030,
            rot=(0.0, 0.18, ang),
            sides=4,
            asym=0.64,
        )

    # Inner charred obsidian ash/coal bed inside bowl
    b.sphere(
        m_obsidian,
        center=(sx, sy, 2.20),
        radii=(0.175, 0.175, 0.055),
        u_segs=6,
        v_segs=4,
        smooth=False,
    )

    # Multi-tiered faceted pure ruby-crimson flame core (ZERO orange/yellow!)
    # Tier 1: deep ruby ember bed core
    b.crystal(
        m_crimson_deep,
        center=(sx, sy, 2.28),
        length=0.22,
        radius=0.165,
        sides=6,
        asym=0.58,
    )
    # Tier 2: blazing bright ruby heart crystal
    b.crystal(
        m_crimson,
        center=(sx, sy, 2.38),
        length=0.34,
        radius=0.125,
        sides=6,
        asym=0.65,
    )
    # Tier 3: offset flanking faceted ruby flame shards
    for ang, r, zc, ln, rad in (
        (0.4, 0.068, 2.35, 0.25, 0.072),
        (2.5, 0.072, 2.34, 0.24, 0.068),
        (4.6, 0.064, 2.33, 0.22, 0.065),
    ):
        b.crystal(
            m_crimson if ang < 1.0 else m_crimson_deep,
            center=(sx + math.cos(ang) * r, sy + math.sin(ang) * r, zc),
            length=ln,
            radius=rad,
            rot=(0.16 * math.sin(ang), -0.18 * math.cos(ang), ang),
            sides=5,
            asym=0.70,
        )

    # Swept dynamic ruby-crimson flame tongues
    flame_defs = [
        (
            m_crimson,
            [
                (sx, sy, 2.36),
                (sx + 0.04, sy - 0.03, 2.48),
                (sx - 0.02, sy + 0.02, 2.59),
                (sx + 0.03, sy - 0.01, 2.68),
            ],
            [0.078, 0.052, 0.028, 0.007],
        ),
        (
            m_crimson_deep,
            [
                (sx - 0.08, sy - 0.04, 2.29),
                (sx - 0.11, sy - 0.02, 2.42),
                (sx - 0.06, sy + 0.03, 2.54),
                (sx - 0.09, sy + 0.05, 2.62),
            ],
            [0.052, 0.036, 0.021, 0.006],
        ),
        (
            m_crimson_deep,
            [
                (sx + 0.09, sy + 0.02, 2.30),
                (sx + 0.12, sy - 0.03, 2.43),
                (sx + 0.08, sy - 0.06, 2.53),
                (sx + 0.11, sy - 0.02, 2.60),
            ],
            [0.050, 0.034, 0.020, 0.006],
        ),
    ]
    for fmat, fpts, frads in flame_defs:
        b.tube(fmat, fpts, frads, segs=4, cap_ends=True, smooth=False)

    return b.finalize()


def _build_rank1_upgrade(col, root, mats):
    """Rank 1 Upgrade: glowing crimson runes on belt talismans + spiked iron collar chains around brazier rim."""
    m_slate = mats["slate"]
    m_crimson = mats["crimson"]

    b = MultiMatMeshBuilder("Rank1_Upgrade_endurance", col, parent=root)

    # Glowing ruby-crimson rune strokes on left/right hanging belt talismans
    _add_vein_strip(
        b,
        m_crimson,
        [
            (-0.185, -0.330, 0.785),
            (-0.205, -0.330, 0.740),
            (-0.175, -0.330, 0.710),
            (-0.195, -0.330, 0.655),
        ],
        r_start=0.008,
        r_mid=0.009,
        r_end=0.007,
        segs=3,
    )
    _add_vein_strip(
        b,
        m_crimson,
        [
            (0.155, -0.330, 0.755),
            (0.178, -0.330, 0.715),
            (0.142, -0.330, 0.680),
            (0.165, -0.330, 0.625),
        ],
        r_start=0.008,
        r_mid=0.009,
        r_end=0.007,
        segs=3,
    )
    b.box(
        m_crimson,
        center=(-0.19, -0.330, 0.728),
        size=(0.048, 0.012, 0.012),
        rot=(0.0, 0.25, -0.14),
        bevel=0.0,
        smooth=False,
    )
    b.box(
        m_crimson,
        center=(0.16, -0.330, 0.698),
        size=(0.048, 0.012, 0.012),
        rot=(0.0, -0.25, 0.16),
        bevel=0.0,
        smooth=False,
    )

    # Reinforced spiked iron collar chains around brazier rim (-0.68, -0.32, Z=2.34)
    sx, sy = -0.68, -0.32
    b.ring(
        m_slate,
        center=(sx, sy, 2.34),
        major_r=0.254,
        minor_r=0.016,
        segs=8,
        profile_segs=3,
        smooth=False,
    )
    for i in range(6):
        ang = i * (math.pi / 3.0)
        ca, sa = math.cos(ang), math.sin(ang)
        b.crystal(
            m_slate,
            center=(sx + ca * 0.288, sy + sa * 0.288, 2.34),
            length=0.095,
            radius=0.020,
            rot=(0.0, math.pi * 0.5, ang),
            sides=4,
            asym=0.68,
        )
        ang_next = (i + 1) * (math.pi / 3.0)
        p0 = (sx + ca * 0.254, sy + sa * 0.254, 2.34)
        p1 = (sx + math.cos(ang_next) * 0.254, sy + math.sin(ang_next) * 0.254, 2.34)
        mid = ((p0[0] + p1[0]) * 0.5, (p0[1] + p1[1]) * 0.5, 2.265)
        b.tube(m_slate, [p0, mid, p1], [0.011, 0.012, 0.011], segs=3, cap_ends=True, smooth=False)

    return b.finalize()


def _build_rank2_upgrade(col, root, mats):
    """Rank 2 Upgrade: glowing crimson shoulder & brazier crown spurs (NO overhead halo arch)."""
    m_crimson = mats["crimson"]
    m_crimson_deep = mats["crimson_deep"]

    b = MultiMatMeshBuilder("Rank2_Upgrade_endurance", col, parent=root)

    # Twin glowing ruby shoulder crest flares seated into the obsidian pauldrons
    for side in (-1.0, 1.0):
        b.crystal(
            m_crimson,
            center=(side * 0.62, -0.02, 1.98),
            length=0.18,
            radius=0.038,
            rot=(0.0, side * 0.42, 0.0),
            sides=4,
            asym=0.72,
        )
    # Blazing crimson flame tongues rising inside the brazier crown
    for ang, r, h in ((0.0, 0.0, 0.34), (1.1, 0.075, 0.24), (3.2, 0.075, 0.26), (5.0, 0.07, 0.22)):
        b.crystal(
            m_crimson if r == 0.0 else m_crimson_deep,
            center=(-0.68 + math.cos(ang) * r, -0.32 + math.sin(ang) * r, 2.50),
            length=h,
            radius=0.055 if r == 0.0 else 0.036,
            rot=(0.05 * math.sin(ang), 0.06 * math.cos(ang), 0.0),
            sides=5,
            asym=0.76,
        )

    return b.finalize()


def build(col_general, col_plinths, offset_x=0.0, include_plinth=False):
    key = "endurance"

    mats = {
        "obsidian": make_mat("Mat_Endur_Obsidian", "#20232B", roughness=0.50, metallic=0.34),
        "slate": make_mat("Mat_Endur_Slate", "#3C424F", roughness=0.42, metallic=0.50),
        "robe": make_mat("Mat_Endur_Robe", "#1B1E24", roughness=0.84),
        "void": make_mat("Mat_Endur_Void", "#020204", roughness=0.95),
        "crimson": make_mat(
            "Mat_Endur_Crimson",
            "#CC0010",
            roughness=0.22,
            emission_hex="#E00014",
            emission_strength=3.0,
        ),
        "crimson_deep": make_mat(
            "Mat_Endur_CrimsonDeep",
            "#780008",
            roughness=0.25,
            emission_hex="#A0000E",
            emission_strength=2.0,
        ),
        "plinth": make_mat("Mat_Endur_Plinth", "#26272B", roughness=0.82),
    }

    root, _aura = create_general_rig(col_general, key)
    root.location = (offset_x, 0.0, 0.0)

    _build_body(col_general, root, mats)
    _build_weapon(col_general, root, mats)
    _build_rank1_upgrade(col_general, root, mats)
    _build_rank2_upgrade(col_general, root, mats)

    plinth = None
    if include_plinth:
        plinth = add_showcase_plinth(
            col_plinths,
            key,
            offset_x,
            1.06,
            "endurance_runes",
            mats["plinth"],
            mats["slate"],
            mats["crimson"],
        )

    return {
        "key": key,
        "root": root,
        "anim_parts": {},
        "plinth": plinth,
    }
