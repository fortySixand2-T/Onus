"""Standalone Blender bmesh builder for The Forge-Marshal (bulwark).

Design notes:
- Local space centered at (0, 0, 0), facing -Y (front), +Z (up).
- Character's RIGHT side is -X (war-maul), LEFT side is +X (tower shield).
- Heavy iron sabaton boots planted flush at Z = 0.0.
- Ultra-wide stocky juggernaut (~1.75m shoulder width, ~2.20m body top,
  twin burnished brass smokestacks reaching ~2.68m).
- GlTF-safe constant Principled BSDF materials via kit.make_mat.
"""

import math
from mathutils import Euler, Matrix, Vector

from kit import (
    MultiMatMeshBuilder,
    add_showcase_plinth,
    create_general_rig,
    make_mat,
)


class _LocalFrame:
    """Helper mapping local (center, rot) coordinates into a transformed frame."""

    def __init__(self, builder, origin, rot_matrix):
        self.b = builder
        self.mat = Matrix.Translation(Vector(origin)) @ rot_matrix.to_4x4()

    def _xf(self, center, rot=(0.0, 0.0, 0.0)):
        lm = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
        wm = self.mat @ lm
        return tuple(wm.to_translation()), tuple(wm.to_euler("XYZ"))

    def box(self, mat, center=(0, 0, 0), size=(1, 1, 1), rot=(0, 0, 0), **kw):
        wc, wr = self._xf(center, rot)
        self.b.box(mat, center=wc, size=size, rot=wr, **kw)

    def cyl(self, mat, center=(0, 0, 0), r_bot=0.1, r_top=0.1, depth=0.4, rot=(0, 0, 0), **kw):
        wc, wr = self._xf(center, rot)
        self.b.cyl(mat, center=wc, r_bot=r_bot, r_top=r_top, depth=depth, rot=wr, **kw)

    def ring(self, mat, center=(0, 0, 0), major_r=0.5, minor_r=0.04, rot=(0, 0, 0), **kw):
        wc, wr = self._xf(center, rot)
        self.b.ring(mat, center=wc, major_r=major_r, minor_r=minor_r, rot=wr, **kw)

    def poly_prism(self, mat, pts_2d, z0, z1, center=(0, 0, 0), rot=(0, 0, 0), **kw):
        wc, wr = self._xf(center, rot)
        self.b.poly_prism(mat, pts_2d=pts_2d, z0=z0, z1=z1, center=wc, rot=wr, **kw)


def _shield_frame(builder):
    """Return local frame for the left-arm tower shield (+X side, facing front-left).

    Local axes inside this frame:
      +X -> toward rear edge of shield
      -X -> toward front edge of shield
      -Y -> outward face normal (front of shield facing enemy)
      +Y -> inward arm side
      +Z -> up along shield height
    """
    origin = (0.78, -0.34, 0.88)
    rot_m = Euler((-0.03, 0.0, 0.72), "XYZ").to_matrix()
    return _LocalFrame(builder, origin, rot_m)


def _shield_hex_pts(scale_x=1.0, scale_z=1.0):
    """Return CCW 2D hexagonal-kite shield silhouette points in (width_x, height_z)."""
    return [
        (0.0, -0.66 * scale_z),
        (-0.26 * scale_x, -0.46 * scale_z),
        (-0.33 * scale_x, 0.46 * scale_z),
        (0.0, 0.68 * scale_z),
        (0.33 * scale_x, 0.46 * scale_z),
        (0.26 * scale_x, -0.46 * scale_z),
    ]


def _add_edge_bar(frame, mat, p0, p1, y_depth, thickness_in, thickness_out, extend=0.012):
    """Place a clean flat bar spanning between 2D points p0=(x,z) and p1=(x,z)."""
    dx = p1[0] - p0[0]
    dz = p1[1] - p0[1]
    length = math.hypot(dx, dz) + extend * 2.0
    mx = (p0[0] + p1[0]) * 0.5
    mz = (p0[1] + p1[1]) * 0.5
    ang = math.atan2(dz, dx)
    frame.box(
        mat,
        center=(mx, y_depth, mz),
        size=(length, thickness_out, thickness_in),
        rot=(0.0, -ang, 0.0),
        bevel=0.0,
        smooth=False,
    )


def _build_body(col, root, m_iron, m_iron_dark, m_brass, m_amber):
    b = MultiMatMeshBuilder("Mesh_Body_bulwark", col, parent=root)

    # ── Grounded heavy sabaton boots (flush at Z = 0.0) & legs ───────────────
    for side in (-1, 1):
        # Right (-1) toes out toward -X,-Y (yaw -0.26); Left (+1) toes out (+0.26)
        yaw = side * 0.26
        boot_f = _LocalFrame(b, (side * 0.35, -0.05, 0.0), Euler((0.0, 0.0, yaw), "XYZ").to_matrix())

        # Thick flat iron sole resting strictly flush at Z = 0.000
        boot_f.box(
            m_iron_dark,
            center=(0.0, -0.05, 0.04),
            size=(0.25, 0.42, 0.08),
            taper_top=(0.94, 0.94),
            bevel=0.0,
            smooth=False,
        )
        # Chunky beveled armored vamp / boot instep
        boot_f.box(
            m_iron,
            center=(0.0, -0.02, 0.145),
            size=(0.23, 0.33, 0.14),
            taper_top=(0.82, 0.78),
            bevel=0.022,
            bevel_segs=1,
            smooth=False,
        )
        # Forward armored toe cap
        boot_f.box(
            m_iron,
            center=(0.0, -0.175, 0.095),
            size=(0.21, 0.14, 0.105),
            taper_top=(0.86, 0.68),
            bevel=0.016,
            bevel_segs=1,
            smooth=False,
        )
        # Two vertical dark iron toe ridges & subtle brass toe trim band
        for tx in (-0.055, 0.055):
            boot_f.box(
                m_iron_dark,
                center=(tx, -0.185, 0.105),
                size=(0.024, 0.11, 0.082),
                bevel=0.0,
                smooth=False,
            )
        boot_f.box(
            m_brass,
            center=(0.0, -0.125, 0.145),
            size=(0.225, 0.036, 0.040),
            bevel=0.0,
            smooth=False,
        )
        # Ankle brass collar cuff
        boot_f.cyl(
            m_brass,
            center=(0.0, 0.02, 0.225),
            r_bot=0.132,
            r_top=0.125,
            depth=0.055,
            segs=6,
            smooth=True,
        )

        # Thick armored iron greave rising from ankle to knee
        b.loft(
            m_iron,
            rings=[
                (0.22, 0.148, 0.152, side * 0.34, -0.02),
                (0.40, 0.172, 0.178, side * 0.32, -0.01),
                (0.56, 0.168, 0.172, side * 0.30, 0.00),
            ],
            segs=8,
            smooth=True,
        )
        # Outer shin brass trim rib
        b.box(
            m_brass,
            center=(side * 0.32, -0.178, 0.38),
            size=(0.058, 0.034, 0.24),
            rot=(0.06, -side * 0.08, side * 0.15),
            bevel=0.0,
            smooth=False,
        )

        # Heavy layered iron-and-brass knee cop & shield flange
        knee_f = _LocalFrame(
            b,
            (side * 0.30, -0.178, 0.565),
            Euler((0.08, -side * 0.05, side * 0.18), "XYZ").to_matrix(),
        )
        knee_f.box(
            m_brass,
            center=(0.0, 0.0, 0.0),
            size=(0.255, 0.120, 0.215),
            taper_top=(0.86, 0.85),
            taper_bot=(0.82, 0.82),
            bevel=0.018,
            bevel_segs=1,
            smooth=False,
        )
        knee_f.box(
            m_iron,
            center=(0.0, -0.028, 0.0),
            size=(0.192, 0.088, 0.165),
            taper_top=(0.84, 0.84),
            taper_bot=(0.80, 0.80),
            bevel=0.0,
            smooth=False,
        )
        # Upper brass knee brow flange & lower overlapping iron shin cap
        knee_f.box(
            m_brass,
            center=(0.0, -0.036, 0.108),
            size=(0.225, 0.056, 0.042),
            rot=(-0.22, 0.0, 0.0),
            bevel=0.0,
            smooth=False,
        )
        knee_f.box(
            m_iron_dark,
            center=(0.0, -0.032, -0.108),
            size=(0.195, 0.052, 0.058),
            taper_bot=(0.74, 0.80),
            rot=(0.18, 0.0, 0.0),
            bevel=0.0,
            smooth=False,
        )

        # Stout armored iron thigh linking knee to pelvis + outer thigh plate
        b.loft(
            m_iron_dark,
            rings=[
                (0.54, 0.166, 0.168, side * 0.29, 0.01),
                (0.74, 0.196, 0.192, side * 0.27, 0.02),
                (0.92, 0.186, 0.184, side * 0.25, 0.02),
            ],
            segs=6,
            smooth=True,
        )
        b.box(
            m_iron,
            center=(side * 0.40, -0.05, 0.72),
            size=(0.068, 0.18, 0.22),
            taper_top=(0.86, 0.85),
            rot=(0.0, -side * 0.14, side * 0.20),
            bevel=0.0,
            smooth=False,
        )

        # Flared armored hip tasset plate with burnished brass border
        tasset_f = _LocalFrame(
            b,
            (side * 0.37, -0.11, 0.77),
            Euler((-0.14, -side * 0.34, side * 0.32), "XYZ").to_matrix(),
        )
        tasset_f.box(
            m_brass,
            center=(0.0, 0.0, 0.0),
            size=(0.26, 0.068, 0.32),
            taper_top=(0.82, 1.0),
            taper_bot=(1.08, 1.0),
            bevel=0.012,
            bevel_segs=1,
            smooth=False,
        )
        tasset_f.box(
            m_iron,
            center=(0.0, -0.016, 0.0),
            size=(0.20, 0.056, 0.26),
            taper_top=(0.80, 1.0),
            taper_bot=(1.05, 1.0),
            bevel=0.0,
            smooth=False,
        )

    # ── Pelvis, waist belt, buckle & hanging front tabard armor strip ────────
    # Dark inner pelvis core (tucked beneath belt, tabard & tassets)
    b.box(
        m_iron_dark,
        center=(0.0, 0.01, 0.90),
        size=(0.66, 0.44, 0.28),
        taper_top=(1.04, 1.0),
        taper_bot=(0.88, 0.88),
        bevel=0.0,
        smooth=False,
    )
    # Heavy segmented waist belt (beveled iron core + upper/lower brass rim strips)
    b.box(
        m_iron,
        center=(0.0, -0.02, 0.96),
        size=(0.74, 0.48, 0.145),
        bevel=0.020,
        bevel_segs=1,
        smooth=False,
    )
    b.box(m_brass, center=(0.0, -0.025, 1.028), size=(0.755, 0.495, 0.032), bevel=0.0, smooth=False)
    b.box(m_brass, center=(0.0, -0.025, 0.892), size=(0.755, 0.495, 0.032), bevel=0.0, smooth=False)
    # Front belt buckle housing inverted brass chevron plate
    b.box(
        m_brass,
        center=(0.0, -0.275, 0.955),
        size=(0.24, 0.075, 0.17),
        taper_bot=(0.78, 1.0),
        bevel=0.012,
        bevel_segs=1,
        smooth=False,
    )
    b.box(
        m_iron,
        center=(0.0, -0.298, 0.965),
        size=(0.175, 0.045, 0.105),
        taper_bot=(0.72, 1.0),
        bevel=0.0,
        smooth=False,
    )
    b.box(
        m_brass,
        center=(0.0, -0.312, 0.965),
        size=(0.085, 0.032, 0.068),
        taper_bot=(0.55, 1.0),
        bevel=0.0,
        smooth=False,
    )

    # Hanging front tabard armor strip (3 overlapping chevron iron plates + brass V-trim)
    for tz, tw, ty in ((0.76, 0.25, -0.275), (0.60, 0.23, -0.282), (0.44, 0.20, -0.288)):
        t_pts = [
            (-tw * 0.5, 0.075),
            (tw * 0.5, 0.075),
            (tw * 0.46, -0.04),
            (0.0, -0.105),
            (-tw * 0.46, -0.04),
        ]
        b.poly_prism(
            m_brass,
            pts_2d=t_pts,
            z0=-0.024,
            z1=0.024,
            center=(0.0, ty, tz),
            rot=(math.pi * 0.5 - 0.05, 0.0, 0.0),
            bevel=0.0,
            smooth=False,
        )
        i_pts = [(x * 0.80, z * 0.80 + 0.012) for (x, z) in t_pts]
        b.poly_prism(
            m_iron,
            pts_2d=i_pts,
            z0=-0.034,
            z1=0.028,
            center=(0.0, ty - 0.008, tz),
            rot=(math.pi * 0.5 - 0.05, 0.0, 0.0),
            bevel=0.0,
            smooth=False,
        )

    # Rear hanging iron waist plate
    b.box(
        m_iron,
        center=(0.0, 0.265, 0.72),
        size=(0.32, 0.065, 0.34),
        taper_bot=(0.82, 1.0),
        rot=(-0.08, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )

    # ── Barrel-chested dreadnought cuirass & chest furnace grate ─────────────
    b.loft(
        m_iron_dark,
        rings=[
            (0.98, 0.30, 0.24, 0.0, -0.01),
            (1.16, 0.38, 0.30, 0.0, -0.02),
            (1.26, 0.42, 0.34, 0.0, -0.03),
        ],
        segs=6,
        smooth=True,
    )
    # Two small amber belly furnace slit vents under the ribcage
    for side in (-1, 1):
        b.box(
            m_amber,
            center=(side * 0.16, -0.285, 1.115),
            size=(0.085, 0.032, 0.034),
            rot=(0.15, -side * 0.28, side * 0.32),
            bevel=0.0,
            smooth=False,
        )

    # Huge rounded dreadnought barrel chest shell
    b.loft(
        m_iron,
        rings=[
            (1.18, 0.40, 0.32, 0.0, -0.03),
            (1.36, 0.50, 0.40, 0.0, -0.05),
            (1.56, 0.52, 0.39, 0.0, -0.03),
            (1.72, 0.44, 0.32, 0.0, 0.01),
        ],
        segs=8,
        smooth=True,
    )
    # Sculpted upper front breastplate cap
    b.box(
        m_iron,
        center=(0.0, -0.295, 1.44),
        size=(0.62, 0.24, 0.42),
        taper_top=(0.88, 0.78),
        taper_bot=(0.82, 0.85),
        rot=(0.12, 0.0, 0.0),
        bevel=0.030,
        bevel_segs=1,
        smooth=False,
    )

    # Signature chest furnace grate (beveled brass arch frame + glowing core + 5 iron bars)
    gf = _LocalFrame(b, (0.0, -0.445, 1.35), Euler((0.08, 0.0, 0.0), "XYZ").to_matrix())
    inner_grate_pts = [
        (-0.155, -0.072),
        (0.155, -0.072),
        (0.155, 0.040),
        (0.0, 0.112),
        (-0.155, 0.040),
    ]
    gf.poly_prism(
        m_amber,
        pts_2d=inner_grate_pts,
        z0=-0.020,
        z1=0.028,
        center=(0.0, 0.0, 0.0),
        rot=(math.pi * 0.5, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    # Beveled projecting brass sill bar
    gf.box(
        m_brass,
        center=(0.0, -0.028, -0.088),
        size=(0.39, 0.076, 0.046),
        bevel=0.010,
        bevel_segs=1,
        smooth=False,
    )
    # Left & right vertical brass pillar jambs
    for side in (-1, 1):
        gf.box(
            m_brass,
            center=(side * 0.168, -0.026, -0.018),
            size=(0.044, 0.068, 0.132),
            bevel=0.0,
            smooth=False,
        )
    # Left & right beveled brass arch roof slopes meeting at apex
    arch_ang = math.atan2(0.086, 0.182)
    for side in (-1, 1):
        gf.box(
            m_brass,
            center=(side * 0.091, -0.028, 0.085),
            size=(0.225, 0.074, 0.044),
            rot=(0.0, side * arch_ang, 0.0),
            bevel=0.009,
            bevel_segs=1,
            smooth=False,
        )
    # 5 dark-iron vertical grate bars seated cleanly inside the arch frame
    for gx in (-0.098, -0.049, 0.0, 0.049, 0.098):
        bar_h = 0.168 - abs(gx) * 0.36
        gf.box(
            m_iron_dark,
            center=(gx, -0.034, -0.068 + bar_h * 0.5),
            size=(0.020, 0.024, bar_h),
            bevel=0.0,
            smooth=False,
        )

    # Flanking glowing amber chest ports & curved dark iron rib hoses
    for side in (-1, 1):
        b.cyl(
            m_brass,
            center=(side * 0.31, -0.355, 1.28),
            r_bot=0.072,
            r_top=0.068,
            depth=0.075,
            rot=(math.pi * 0.5, 0.0, -side * 0.55),
            segs=6,
            smooth=True,
        )
        b.cyl(
            m_amber,
            center=(side * 0.33, -0.382, 1.28),
            r_bot=0.042,
            r_top=0.042,
            depth=0.040,
            rot=(math.pi * 0.5, 0.0, -side * 0.55),
            segs=6,
            smooth=True,
        )
        b.tube(
            m_iron_dark,
            points=[
                (side * 0.32, -0.34, 1.26),
                (side * 0.44, -0.22, 1.20),
                (side * 0.46, 0.06, 1.20),
                (side * 0.35, 0.28, 1.25),
            ],
            radii=[0.036, 0.038, 0.036, 0.032],
            segs=4,
            smooth=True,
        )

    # ── High armored gorget & brass shoulder collar rim ──────────────────────
    b.cyl(
        m_iron,
        center=(0.0, -0.05, 1.72),
        r_bot=0.33,
        r_top=0.31,
        depth=0.26,
        rot=(0.14, 0.0, 0.0),
        segs=6,
        smooth=True,
    )
    b.ring(
        m_brass,
        center=(0.0, -0.07, 1.80),
        major_r=0.295,
        minor_r=0.052,
        rot=(0.24, 0.0, 0.0),
        segs=12,
        profile_segs=4,
        smooth=False,
    )
    for side in (-1, 1):
        b.box(
            m_brass,
            center=(side * 0.19, -0.31, 1.66),
            size=(0.075, 0.048, 0.19),
            rot=(0.42, -side * 0.25, side * 0.32),
            bevel=0.0,
            smooth=False,
        )

    # ── Recessed domed knight-dreadnought visor helmet ───────────────────────
    b.sphere(
        m_iron,
        center=(0.0, -0.08, 1.84),
        radii=(0.185, 0.195, 0.215),
        u_segs=8,
        v_segs=5,
        smooth=True,
    )
    b.cyl(
        m_iron_dark,
        center=(0.0, -0.135, 1.76),
        r_bot=0.145,
        r_top=0.165,
        depth=0.18,
        segs=8,
        smooth=True,
    )
    # Vertical burnished brass center crest strip over the dome & nose bridge
    b.box(
        m_brass,
        center=(0.0, -0.175, 1.94),
        size=(0.052, 0.22, 0.16),
        rot=(0.55, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    b.box(
        m_brass,
        center=(0.0, -0.255, 1.815),
        size=(0.044, 0.065, 0.18),
        bevel=0.0,
        smooth=False,
    )
    # Brow ridge band across forehead
    b.box(
        m_iron,
        center=(0.0, -0.235, 1.865),
        size=(0.24, 0.075, 0.045),
        rot=(0.12, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    # Fierce V-angled glowing amber horizontal visor eye slits
    for side in (-1, 1):
        b.box(
            m_amber,
            center=(side * 0.066, -0.268, 1.825),
            size=(0.095, 0.036, 0.026),
            rot=(0.0, side * 0.18, -side * 0.34),
            bevel=0.0,
            smooth=False,
        )
        b.cyl(
            m_brass,
            center=(side * 0.185, -0.09, 1.81),
            r_bot=0.038,
            r_top=0.038,
            depth=0.045,
            rot=(0.0, math.pi * 0.5, 0.0),
            segs=6,
            smooth=False,
        )
    # Glowing amber furnace mouth backing + 3 vertical iron chin grill bars
    b.box(
        m_amber,
        center=(0.0, -0.258, 1.725),
        size=(0.14, 0.045, 0.078),
        bevel=0.0,
        smooth=False,
    )
    for gx in (-0.048, 0.0, 0.048):
        b.box(
            m_iron_dark,
            center=(gx, -0.285, 1.725),
            size=(0.020, 0.026, 0.090),
            bevel=0.0,
            smooth=False,
        )

    # ── Massive boxy anvil-shaped shoulder pauldrons (~1.75m shoulder width) ──
    for side in (-1, 1):
        # Inner tall curved brass arch flange rising over shoulder beside collar (~2.20m)
        b.arc(
            m_brass,
            center=(side * 0.43, -0.02, 1.80),
            major_r=0.35,
            minor_r=0.055,
            start_ang=-0.35,
            end_ang=math.pi + 0.35,
            rot=(math.pi * 0.5, 0.0, math.pi * 0.5),
            segs=7,
            profile_segs=4,
            smooth=False,
        )

        # Heavy boxy beveled iron pauldron shell
        pf = _LocalFrame(
            b,
            (side * 0.65, -0.02, 1.87),
            Euler((0.0, side * 0.22, 0.0), "XYZ").to_matrix(),
        )
        pf.box(
            m_iron,
            center=(0.0, 0.0, 0.0),
            size=(0.44, 0.58, 0.40),
            taper_top=(0.90, 0.90),
            taper_bot=(1.04, 0.96),
            bevel=0.028,
            bevel_segs=1,
            smooth=False,
        )
        # Heavy burnished brass border frames wrapping outer edges (leaving iron face proudly visible!)
        pf.box(m_brass, center=(0.0, -0.292, 0.195), size=(0.45, 0.055, 0.052), bevel=0.0, smooth=False)
        pf.box(m_brass, center=(0.0,  0.292, 0.195), size=(0.45, 0.055, 0.052), bevel=0.0, smooth=False)
        pf.box(m_brass, center=(side * 0.215, 0.0, 0.195), size=(0.055, 0.60, 0.052), bevel=0.0, smooth=False)
        pf.box(m_brass, center=(-side * 0.215, 0.0, 0.195), size=(0.055, 0.60, 0.052), bevel=0.0, smooth=False)
        pf.box(m_brass, center=(side * 0.215, -0.285, 0.0), size=(0.052, 0.052, 0.40), bevel=0.0, smooth=False)
        pf.box(m_brass, center=(side * 0.215,  0.285, 0.0), size=(0.052, 0.052, 0.40), bevel=0.0, smooth=False)
        pf.box(m_brass, center=(side * 0.02, 0.0, -0.198), size=(0.46, 0.60, 0.048), bevel=0.0, smooth=False)
        # Raised dark-iron armor seam ribs & crisp brass rivet studs across pauldron faces
        pf.box(m_iron_dark, center=(0.0, -0.276, 0.0), size=(0.044, 0.032, 0.34), taper_top=(0.82, 0.85), taper_bot=(0.82, 0.85), bevel=0.0, smooth=False)
        pf.box(m_iron_dark, center=(0.0, 0.0, 0.204), size=(0.048, 0.52, 0.026), bevel=0.0, smooth=False)
        for rx in (-0.132, 0.132):
            for rz in (-0.115, 0.115):
                pf.box(m_brass, center=(rx, -0.284, rz), size=(0.030, 0.034, 0.030), bevel=0.0, smooth=False)
            pf.box(m_brass, center=(rx, -0.175, 0.210), size=(0.032, 0.032, 0.028), bevel=0.0, smooth=False)

        # Crisp faceted blacksmith anvil horn projecting horizontally outward
        horn_pts = [
            (0.0, -0.105),
            (side * 0.24, 0.055),
            (side * 0.24, 0.095),
            (0.0, 0.095),
        ]
        if side == -1:
            horn_pts = list(reversed(horn_pts))
        b.poly_prism(
            m_iron,
            pts_2d=horn_pts,
            z0=-0.115,
            z1=0.115,
            center=(side * 0.81, -0.02, 1.88),
            rot=(math.pi * 0.5, 0.0, 0.0),
            bevel=0.0,
            smooth=False,
        )

        # Large front-facing cylindrical shoulder pivot joint with brass slot screw
        b.cyl(
            m_brass,
            center=(side * 0.54, -0.255, 1.54),
            r_bot=0.132,
            r_top=0.132,
            depth=0.095,
            rot=(math.pi * 0.5, 0.0, -side * 0.16),
            segs=6,
            smooth=True,
        )
        b.cyl(
            m_iron_dark,
            center=(side * 0.545, -0.292, 1.54),
            r_bot=0.088,
            r_top=0.088,
            depth=0.042,
            rot=(math.pi * 0.5, 0.0, -side * 0.16),
            segs=6,
            smooth=True,
        )
        b.box(
            m_brass,
            center=(side * 0.548, -0.312, 1.54),
            size=(0.13, 0.026, 0.032),
            rot=(0.0, side * 0.55, -side * 0.16),
            bevel=0.0,
            smooth=False,
        )

    # ── Iron furnace backpack & twin tall burnished brass smokestacks ────────
    b.box(
        m_iron,
        center=(0.0, 0.34, 1.48),
        size=(0.74, 0.36, 0.72),
        taper_top=(0.94, 0.90),
        taper_bot=(0.86, 0.88),
        bevel=0.025,
        bevel_segs=1,
        smooth=False,
    )
    # Rear brass framing plate & glowing amber furnace vent grille on backpack
    b.box(m_brass, center=(0.0, 0.525, 1.38), size=(0.38, 0.045, 0.24), bevel=0.0, smooth=False)
    b.box(m_amber, center=(0.0, 0.542, 1.38), size=(0.30, 0.032, 0.16), bevel=0.0, smooth=False)
    for vx in (-0.085, 0.0, 0.085):
        b.box(m_iron_dark, center=(vx, 0.562, 1.38), size=(0.026, 0.022, 0.175), bevel=0.0, smooth=False)

    # Central domed brass boiler cap between the smokestacks
    b.cyl(m_brass, center=(0.0, 0.34, 1.88), r_bot=0.16, r_top=0.145, depth=0.16, segs=6, smooth=True)
    b.sphere(m_brass, center=(0.0, 0.34, 1.96), radii=(0.145, 0.145, 0.095), u_segs=6, v_segs=3, smooth=True)

    # Twin tall burnished brass furnace smokestacks (Z=1.65 to 2.68m)
    for side in (-1, 1):
        sx = side * 0.32
        sy = 0.34
        # Heavy iron base mounting ring
        b.cyl(m_iron_dark, center=(sx, sy, 1.72), r_bot=0.155, r_top=0.150, depth=0.16, segs=6, smooth=True)
        # Main tall tapered brass chimney loft with flared bell mouth
        b.loft(
            m_brass,
            rings=[
                (1.78, 0.138, 0.138, sx, sy),
                (1.88, 0.118, 0.118, sx, sy),
                (2.38, 0.105, 0.105, sx, sy),
                (2.50, 0.136, 0.136, sx, sy),
                (2.67, 0.146, 0.146, sx, sy),
            ],
            segs=8,
            cap_bottom=False,
            cap_top=True,
            smooth=True,
        )
        # Single dark iron structural collar band mid-stack
        b.cyl(m_iron_dark, center=(sx, sy, 2.02), r_bot=0.125, r_top=0.125, depth=0.052, segs=6, smooth=True)
        # Glowing amber furnace core ring sitting cleanly inside the stack mouth (NO smoke meshes!)
        b.cyl(m_amber, center=(sx, sy, 2.662), r_bot=0.098, r_top=0.098, depth=0.028, segs=6, smooth=True)

        # Curved inner brass elbow pipe connecting boiler cap manifold into stack side
        b.tube(
            m_brass,
            points=[
                (side * 0.12, sy, 1.94),
                (side * 0.15, sy, 2.24),
                (side * 0.21, sy, 2.28),
                (side * 0.28, sy, 2.24),
            ],
            radii=[0.036, 0.034, 0.034, 0.036],
            segs=4,
            smooth=True,
        )
        # Outer lower brass elbow feeder pipe looping from backpack flank to stack
        b.tube(
            m_brass,
            points=[
                (side * 0.42, sy + 0.02, 1.76),
                (side * 0.50, sy + 0.02, 2.06),
                (side * 0.46, sy + 0.02, 2.18),
                (side * 0.37, sy + 0.02, 2.16),
            ],
            radii=[0.032, 0.030, 0.030, 0.032],
            segs=4,
            smooth=True,
        )

    # ── Arms, armored gauntlets & fists ──────────────────────────────────────
    _build_arm(
        b,
        m_iron,
        m_iron_dark,
        m_brass,
        m_amber,
        side=-1,
        shoulder=(-0.56, -0.06, 1.50),
        elbow=(-0.68, -0.04, 1.15),
        hand=(-0.68, -0.26, 0.80),
    )
    _build_arm(
        b,
        m_iron,
        m_iron_dark,
        m_brass,
        m_amber,
        side=1,
        shoulder=(0.56, -0.06, 1.50),
        elbow=(0.68, -0.06, 1.17),
        hand=(0.70, -0.24, 0.88),
    )

    return b.finalize()


def _build_arm(b, m_iron, m_iron_dark, m_brass, m_amber, side, shoulder, elbow, hand):
    s = Vector(shoulder)
    e = Vector(elbow)
    h = Vector(hand)

    # Upper arm cylinder
    u_vec = e - s
    u_mid = (s + e) * 0.5
    u_rot = Vector((0, 0, 1)).rotation_difference(u_vec.normalized()).to_euler("XYZ")
    b.cyl(m_iron_dark, center=tuple(u_mid), r_bot=0.115, r_top=0.125, depth=u_vec.length + 0.04, rot=tuple(u_rot), segs=6, smooth=True)

    # Armored elbow joint ball & small glowing amber accent slit
    b.sphere(m_iron_dark, center=elbow, radii=(0.115, 0.115, 0.112), u_segs=6, v_segs=4, smooth=True)
    b.box(
        m_amber,
        center=(e.x + side * 0.04, e.y - 0.105, e.z),
        size=(0.055, 0.025, 0.032),
        bevel=0.0,
        smooth=False,
    )

    # Heavy beveled iron-and-brass forearm gauntlet
    f_vec = h - e
    f_mid = e.lerp(h, 0.52)
    f_rot = Vector((0, 0, 1)).rotation_difference(f_vec.normalized()).to_euler("XYZ")
    ff = _LocalFrame(b, tuple(f_mid), f_rot.to_matrix())
    ff.box(
        m_iron,
        center=(0.0, 0.0, 0.0),
        size=(0.21, 0.22, f_vec.length * 0.86),
        taper_top=(0.94, 0.94),
        taper_bot=(1.08, 1.06),
        bevel=0.020,
        bevel_segs=1,
        smooth=False,
    )
    ff.box(m_brass, center=(0.0, 0.0, f_vec.length * 0.34), size=(0.225, 0.235, 0.042), bevel=0.0, smooth=False)
    ff.box(m_brass, center=(0.0, 0.0, -f_vec.length * 0.36), size=(0.24, 0.25, 0.040), bevel=0.0, smooth=False)

    # Chunky iron armored fist
    b.box(
        m_iron_dark,
        center=hand,
        size=(0.155, 0.175, 0.155),
        rot=tuple(f_rot),
        bevel=0.018,
        bevel_segs=1,
        smooth=False,
    )
    b.box(
        m_brass,
        center=(h.x + side * 0.068, h.y - 0.02, h.z),
        size=(0.032, 0.135, 0.065),
        rot=tuple(f_rot),
        bevel=0.0,
        smooth=False,
    )


def _build_weapons(col, root, m_iron, m_iron_dark, m_brass, m_amber):
    w = MultiMatMeshBuilder("Mesh_Weapon_bulwark", col, parent=root)

    # ── Character's RIGHT (-X): heavy flanged brass-and-iron war-maul ────────
    grip = Vector((-0.68, -0.26, 0.80))
    shaft_dir = Vector((-0.52, -0.58, -0.62)).normalized()
    up_hint = Vector((0.0, 0.0, 1.0))
    # Right-handed orthonormal basis (det = +1) so maul head stays seated squarely on shaft!
    side_x = shaft_dir.cross(up_hint).normalized()
    strike_y = shaft_dir.cross(side_x).normalized()

    maul_rot = Matrix((
        (side_x.x, strike_y.x, shaft_dir.x),
        (side_x.y, strike_y.y, shaft_dir.y),
        (side_x.z, strike_y.z, shaft_dir.z),
    ))
    mf = _LocalFrame(w, tuple(grip), maul_rot)

    # Long reinforced iron shaft from rear butt behind fist to hammer head center
    mf.cyl(m_iron_dark, center=(0.0, 0.0, 0.06), r_bot=0.034, r_top=0.038, depth=1.18, segs=6, smooth=True)
    # Grip wrap rings, pommel cap & tapered neck socket
    mf.cyl(m_brass, center=(0.0, 0.0, -0.53), r_bot=0.048, r_top=0.044, depth=0.055, segs=6, smooth=True)
    mf.cyl(m_brass, center=(0.0, 0.0, -0.14), r_bot=0.046, r_top=0.046, depth=0.036, segs=6, smooth=True)
    mf.cyl(m_brass, center=(0.0, 0.0, 0.14), r_bot=0.048, r_top=0.052, depth=0.042, segs=6, smooth=True)
    mf.cyl(m_brass, center=(0.0, 0.0, 0.42), r_bot=0.054, r_top=0.072, depth=0.14, segs=6, smooth=True)

    # Heavy double-sided beveled iron central block centered at local z = 0.58
    hz = 0.58
    mf.box(
        m_iron,
        center=(0.0, 0.0, hz),
        size=(0.24, 0.24, 0.24),
        bevel=0.024,
        bevel_segs=1,
        smooth=False,
    )
    # Brass raised circular axle bosses on both side faces (+/-X)
    for sx in (-1, 1):
        mf.cyl(
            m_brass,
            center=(sx * 0.125, 0.0, hz),
            r_bot=0.082,
            r_top=0.076,
            depth=0.058,
            rot=(0.0, math.pi * 0.5, 0.0),
            segs=8,
            smooth=True,
        )
        mf.cyl(
            m_iron_dark,
            center=(sx * 0.155, 0.0, hz),
            r_bot=0.046,
            r_top=0.046,
            depth=0.026,
            rot=(0.0, math.pi * 0.5, 0.0),
            segs=6,
            smooth=True,
        )

    # Glowing amber furnace vent slits on front & rear faces of central hammer block
    for fz in (-0.055, 0.0, 0.055):
        mf.box(m_amber, center=(0.0, 0.0, hz + fz), size=(0.155, 0.258, 0.024), bevel=0.0, smooth=False)

    # Chunky forged hexagonal brass corner flanges framing both striking ends (+/-Y)
    for sy in (-1, 1):
        mf.box(m_brass, center=(0.0, sy * 0.135, hz), size=(0.255, 0.036, 0.255), bevel=0.0, smooth=False)
        mf.box(m_amber, center=(0.0, sy * 0.205, hz), size=(0.185, 0.125, 0.185), bevel=0.0, smooth=False)
        for lx in (-0.088, 0.088):
            for lz in (-0.088, 0.088):
                mf.cyl(
                    m_brass,
                    center=(lx, sy * 0.220, hz + lz),
                    r_bot=0.072,
                    r_top=0.060,
                    depth=0.145,
                    rot=(-sy * math.pi * 0.5, 0.0, 0.0),
                    segs=6,
                    smooth=False,
                )

    # ── Character's LEFT (+X): HUGE hexagonal/kite tower shield ──────────────
    sf = _shield_frame(w)
    outer_pts = _shield_hex_pts(scale_x=1.0, scale_z=1.0)

    # Thick main iron armor slab (polygon faces local -Y outward)
    sf.poly_prism(
        m_iron,
        pts_2d=outer_pts,
        z0=-0.036,
        z1=0.036,
        center=(0.0, 0.0, 0.0),
        rot=(math.pi * 0.5, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    # Recessed dark iron back plate & inner forearm grip bar connecting to left fist
    back_pts = _shield_hex_pts(scale_x=0.88, scale_z=0.90)
    sf.poly_prism(
        m_iron_dark,
        pts_2d=back_pts,
        z0=-0.056,
        z1=-0.030,
        center=(0.0, 0.0, 0.0),
        rot=(math.pi * 0.5, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    sf.box(m_iron_dark, center=(-0.02, 0.095, 0.0), size=(0.16, 0.08, 0.055), bevel=0.0, smooth=False)

    # Heavy burnished brass mitered rim border framing all 6 hexagonal edges
    for i in range(len(outer_pts)):
        p0 = outer_pts[i]
        p1 = outer_pts[(i + 1) % len(outer_pts)]
        _add_edge_bar(sf, m_brass, p0, p1, y_depth=-0.022, thickness_in=0.068, thickness_out=0.082, extend=0.024)
        # Chunky brass corner rivet cap
        sf.cyl(
            m_brass,
            center=(p0[0] * 0.96, -0.064, p0[1] * 0.96),
            r_bot=0.028,
            r_top=0.024,
            depth=0.026,
            rot=(math.pi * 0.5, 0.0, 0.0),
            segs=5,
            smooth=False,
        )
    # Crisp mid-vertical border rivet studs & dark-iron side clamp brackets
    for sx in (-1, 1):
        for rz in (-0.16, 0.16):
            sf.box(m_brass, center=(sx * 0.305, -0.072, rz), size=(0.032, 0.026, 0.032), bevel=0.0, smooth=False)
        sf.box(m_iron_dark, center=(sx * 0.295, -0.056, 0.0), size=(0.078, 0.038, 0.115), bevel=0.0, smooth=False)

    # Raised chunky brass gear + anvil boss emblem dead center on shield front (-Y)
    sf.cyl(
        m_iron_dark,
        center=(0.0, -0.042, 0.02),
        r_bot=0.175,
        r_top=0.175,
        depth=0.024,
        rot=(math.pi * 0.5, 0.0, 0.0),
        segs=10,
        smooth=True,
    )
    sf.ring(
        m_brass,
        center=(0.0, -0.062, 0.02),
        major_r=0.168,
        minor_r=0.026,
        rot=(math.pi * 0.5, 0.0, 0.0),
        segs=10,
        profile_segs=4,
        smooth=False,
    )
    for i in range(8):
        ang = 2.0 * math.pi * i / 8.0
        gx = math.cos(ang) * 0.205
        gz = 0.02 + math.sin(ang) * 0.205
        sf.box(
            m_brass,
            center=(gx, -0.062, gz),
            size=(0.056, 0.036, 0.048),
            rot=(0.0, -ang, 0.0),
            bevel=0.0,
            smooth=False,
        )

    # Sculpted brass anvil emblem centered inside the gear ring
    sf.box(m_brass, center=(0.0, -0.068, -0.060), size=(0.135, 0.038, 0.036), taper_top=(0.78, 1.0), bevel=0.0, smooth=False)
    sf.box(m_brass, center=(0.0, -0.068, -0.020), size=(0.078, 0.038, 0.055), bevel=0.0, smooth=False)
    sf.box(m_brass, center=(0.015, -0.070, 0.022), size=(0.145, 0.040, 0.044), bevel=0.0, smooth=False)
    anvil_horn = [(-0.055, 0.044), (-0.132, 0.032), (-0.055, 0.004)]
    sf.poly_prism(
        m_brass,
        pts_2d=anvil_horn,
        z0=0.050,
        z1=0.088,
        center=(0.0, 0.0, 0.0),
        rot=(math.pi * 0.5, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    # Miniature blacksmith hammer resting across the top of the anvil face
    sf.box(m_brass, center=(0.032, -0.072, 0.078), size=(0.115, 0.028, 0.018), rot=(0.0, 0.16, 0.0), bevel=0.0, smooth=False)
    sf.box(m_brass, center=(-0.025, -0.074, 0.090), size=(0.042, 0.034, 0.058), rot=(0.0, 0.16, 0.0), bevel=0.0, smooth=False)

    return w.finalize()


def _build_rank1_upgrade(col, root, m_brass, m_iron_dark, m_amber):
    r1 = MultiMatMeshBuilder("Rank1_Upgrade_bulwark", col, parent=root)

    # Flanged bolted industrial furnace exhaust nozzles on both smokestacks
    for side in (-1, 1):
        sx = side * 0.32
        sy = 0.34
        r1.loft(
            m_brass,
            rings=[
                (2.650, 0.148, 0.148, sx, sy),
                (2.685, 0.176, 0.176, sx, sy),
                (2.720, 0.156, 0.156, sx, sy),
                (2.775, 0.164, 0.164, sx, sy),
                (2.805, 0.132, 0.132, sx, sy),
            ],
            segs=8,
            cap_bottom=False,
            cap_top=True,
            smooth=True,
        )
        # Molten amber core recessed inside the flared nozzle mouth
        r1.cyl(m_amber, center=(sx, sy, 2.802), r_bot=0.094, r_top=0.094, depth=0.022, segs=6, smooth=True)
        # 4 vertical dark-iron exhaust vent louvers & 4 offset brass flange bolt studs
        for i in range(4):
            va = 2.0 * math.pi * i / 4.0
            vx = sx + math.cos(va) * 0.160
            vy = sy + math.sin(va) * 0.160
            r1.box(
                m_iron_dark,
                center=(vx, vy, 2.742),
                size=(0.044, 0.030, 0.076),
                rot=(0.0, 0.0, va + math.pi * 0.5),
                bevel=0.0,
                smooth=False,
            )
            ba = va + math.pi * 0.25
            bx = sx + math.cos(ba) * 0.176
            by = sy + math.sin(ba) * 0.176
            r1.box(
                m_brass,
                center=(bx, by, 2.688),
                size=(0.032, 0.032, 0.036),
                rot=(0.0, 0.0, ba),
                bevel=0.0,
                smooth=False,
            )

    # Raised brass spikes on both shoulder pauldron caps
    for side in (-1, 1):
        r1.cyl(
            m_brass,
            center=(side * 0.63, -0.02, 2.09),
            r_bot=0.075,
            r_top=0.060,
            depth=0.048,
            rot=(0.0, side * 0.22, 0.0),
            segs=5,
            smooth=False,
        )
        r1.cyl(
            m_brass,
            center=(side * 0.68, -0.02, 2.23),
            r_bot=0.058,
            r_top=0.008,
            depth=0.26,
            rot=(0.0, side * 0.24, 0.0),
            segs=5,
            smooth=False,
        )

    return r1.finalize()


def _build_rank2_upgrade(col, root, m_brass, m_amber):
    r2 = MultiMatMeshBuilder("Rank2_Upgrade_bulwark", col, parent=root)

    # Seated twin furnace conduit pipes tucked smoothly behind collar into boiler housing
    for side in (-1, 1):
        pts = [
            (side * 0.20, 0.30, 1.84),
            (side * 0.24, 0.24, 2.02),
            (side * 0.28, 0.14, 1.98),
            (side * 0.28, 0.04, 1.82),
        ]
        r2.tube(
            m_brass,
            points=pts,
            radii=[0.038, 0.034, 0.034, 0.038],
            segs=4,
            smooth=True,
        )

    # Glowing amber hexagonal inner rim strips on the tower shield
    sf = _shield_frame(r2)
    inner_glow_pts = _shield_hex_pts(scale_x=0.80, scale_z=0.83)
    for i in range(len(inner_glow_pts)):
        p0 = inner_glow_pts[i]
        p1 = inner_glow_pts[(i + 1) % len(inner_glow_pts)]
        _add_edge_bar(sf, m_amber, p0, p1, y_depth=-0.046, thickness_in=0.022, thickness_out=0.020, extend=0.008)

    return r2.finalize()


def build(col_general, col_plinths, offset_x=0.0, include_plinth=False):
    m_iron = make_mat("Mat_Bulw_Iron", "#59544D", roughness=0.42, metallic=0.80)
    m_iron_dark = make_mat("Mat_Bulw_IronDark", "#36332F", roughness=0.48, metallic=0.78)
    m_brass = make_mat("Mat_Bulw_Brass", "#CC9E40", roughness=0.28, metallic=0.92)
    m_amber = make_mat(
        "Mat_Bulw_Amber",
        "#FF8800",
        roughness=0.22,
        emission_hex="#FF7A00",
        emission_strength=2.4,
    )
    m_plinth = make_mat("Mat_Bulw_Plinth", "#302D2A", roughness=0.80)

    root, _aura = create_general_rig(col_general, "bulwark")
    root.location.x = offset_x

    _build_body(col_general, root, m_iron, m_iron_dark, m_brass, m_amber)
    _build_weapons(col_general, root, m_iron, m_iron_dark, m_brass, m_amber)
    _build_rank1_upgrade(col_general, root, m_brass, m_iron_dark, m_amber)
    _build_rank2_upgrade(col_general, root, m_brass, m_amber)

    plinth = None
    if include_plinth:
        plinth = add_showcase_plinth(
            col_plinths,
            "bulwark",
            offset_x,
            radius=1.10,
            pattern="bulwark_hex",
            stone_mat=m_plinth,
            trim_mat=m_brass,
            emissive_mat=m_amber,
        )

    return {
        "key": "bulwark",
        "root": root,
        "anim_parts": {},
        "plinth": plinth,
    }
