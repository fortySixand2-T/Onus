"""Standalone procedural bmesh builder for The Heir of Vael (synthesis).

Conventions:
- Local space centered at (0, 0, 0), facing -Y (front), +Z (up).
- Character's RIGHT side is -X (flesh / horned beast-skull pauldron).
- Character's LEFT side is +X (machine / riveted boiler pauldron + prosthetic + glaive).
- Grounded boots sit flush at Z = 0.0; crown peaks ~2.58m.
"""

import math
from mathutils import Vector, Matrix
from kit import (
    MultiMatMeshBuilder,
    make_mat,
    create_general_rig,
    add_showcase_plinth,
)

KEY = "synthesis"


def _rot_from_z(vec):
    """Euler XYZ rotating local +Z onto vec."""
    v = Vector(vec)
    if v.length < 1e-6:
        return (0.0, 0.0, 0.0)
    return Vector((0.0, 0.0, 1.0)).rotation_difference(v.normalized()).to_euler("XYZ")


def _basis_rot(z_dir, x_hint=(1.0, 0.0, 0.0)):
    """Euler XYZ with local +Z along z_dir and local +X projected toward x_hint."""
    z = Vector(z_dir).normalized()
    xh = Vector(x_hint)
    x = xh - z * xh.dot(z)
    if x.length < 1e-5:
        xh = Vector((0.0, 1.0, 0.0))
        x = xh - z * xh.dot(z)
    x.normalize()
    y = z.cross(x).normalized()
    mat = Matrix((
        (x.x, y.x, z.x),
        (x.y, y.y, z.y),
        (x.z, y.z, z.z),
    ))
    return mat.to_euler("XYZ")


def _add_armored_boot(mb, side, m_ash, m_steel, m_leather):
    """Wide planted armored sabaton boot resting strictly flush at Z = 0.0."""
    sx = float(side)
    yaw = -sx * 0.30
    fx = sx * 0.30
    fy = -0.05

    # Flat sole resting flush at Z = 0.0 (height 0.05 -> center Z = 0.025)
    mb.box(
        m_leather,
        center=(fx, fy - 0.03, 0.025),
        size=(0.17, 0.36, 0.05),
        rot=(0.0, 0.0, yaw),
        taper_top=(0.92, 0.92),
        bevel=0.0,
        smooth=False,
    )
    # Heel block
    mb.box(
        m_steel,
        center=(fx - sx * 0.01, fy + 0.09, 0.09),
        size=(0.145, 0.14, 0.14),
        rot=(0.0, 0.0, yaw),
        taper_top=(0.88, 0.88),
        bevel=0.0,
        smooth=False,
    )
    # Beveled toe cap / sabaton
    mb.box(
        m_ash,
        center=(fx + sx * 0.032, fy - 0.125, 0.072),
        size=(0.16, 0.18, 0.095),
        rot=(0.24, 0.0, yaw),
        taper_top=(0.74, 0.64),
        bevel=0.016,
        bevel_segs=1,
        smooth=False,
    )
    # Sabaton strap ridges
    for step, (dy, dz, sc) in enumerate(((-0.045, 0.105, 1.0), (-0.115, 0.088, 0.90))):
        ox = fx - math.sin(yaw) * dy
        oy = fy + math.cos(yaw) * dy
        mb.box(
            m_steel if step == 1 else m_ash,
            center=(ox, oy, dz),
            size=(0.162 * sc, 0.068, 0.050),
            rot=(0.30, 0.0, yaw),
            taper_top=(0.84, 0.82),
            bevel=0.0,
            smooth=False,
        )
    # Ankle cuff
    mb.cyl(
        m_leather,
        center=(fx - sx * 0.005, fy + 0.035, 0.17),
        r_bot=0.092,
        r_top=0.088,
        depth=0.12,
        segs=7,
        smooth=True,
    )


def _add_leg(mb, side, m_ash, m_steel, m_leather):
    """Armored greave, faceted knee cop, and dark-clad thigh."""
    sx = float(side)
    mb.loft(
        m_ash,
        [
            (0.18, 0.082, 0.092, sx * 0.295, -0.01),
            (0.34, 0.098, 0.112, sx * 0.282, 0.00),
            (0.49, 0.114, 0.126, sx * 0.268, 0.01),
            (0.58, 0.108, 0.116, sx * 0.258, 0.00),
        ],
        segs=7,
        smooth=True,
    )
    # Outer sculpted shin ridge plate
    mb.box(
        m_steel,
        center=(sx * 0.282, -0.098, 0.37),
        size=(0.085, 0.055, 0.30),
        rot=(-0.05, -sx * 0.08, -sx * 0.18),
        taper_top=(1.15, 0.90),
        taper_bot=(0.70, 0.80),
        bevel=0.0,
        smooth=False,
    )
    # Faceted ash knee cop (poleyn)
    mb.box(
        m_ash,
        center=(sx * 0.255, -0.108, 0.575),
        size=(0.155, 0.105, 0.17),
        rot=(0.10, -sx * 0.06, -sx * 0.18),
        taper_top=(0.70, 0.70),
        taper_bot=(0.76, 0.70),
        bevel=0.016,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(sx * 0.258, -0.148, 0.578),
        size=(0.072, 0.042, 0.085),
        rot=(0.10, -sx * 0.06, -sx * 0.18),
        taper_top=(0.62, 0.62),
        taper_bot=(0.62, 0.62),
        bevel=0.0,
        smooth=False,
    )
    # Side knee wing
    mb.box(
        m_steel,
        center=(sx * 0.335, -0.04, 0.575),
        size=(0.05, 0.11, 0.13),
        rot=(0.0, sx * 0.12, -sx * 0.22),
        taper_top=(0.70, 0.80),
        bevel=0.0,
        smooth=False,
    )
    # Dark leather/cloth thigh
    mb.loft(
        m_leather,
        [
            (0.58, 0.118, 0.124, sx * 0.245, 0.01),
            (0.82, 0.142, 0.145, sx * 0.205, 0.015),
            (1.06, 0.142, 0.138, sx * 0.155, 0.010),
        ],
        segs=7,
        smooth=True,
    )


def _add_coat_and_belt(mb, m_ash, m_coat, m_steel, m_leather):
    """Chunky leather belt, oversized steel buckle, flared split coat flaps, hip tassets & tabard."""
    # Inner pelvis block
    mb.loft(
        m_leather,
        [
            (0.88, 0.25, 0.17, 0.0, 0.01),
            (1.06, 0.275, 0.185, 0.0, 0.01),
            (1.16, 0.268, 0.178, 0.0, 0.008),
        ],
        segs=8,
        smooth=True,
    )
    # Wide chunky leather belt
    mb.loft(
        m_leather,
        [
            (0.995, 0.292, 0.205, 0.0, 0.002),
            (1.115, 0.298, 0.210, 0.0, 0.002),
        ],
        segs=10,
        smooth=False,
    )
    # Belt keeper straps flanking buckle
    for sx in (-1.0, 1.0):
        mb.box(
            m_steel,
            center=(sx * 0.135, -0.205, 1.055),
            size=(0.036, 0.048, 0.125),
            rot=(0.0, 0.0, -sx * 0.22),
            bevel=0.0,
            smooth=False,
        )
    # Oversized beveled steel buckle frame (top, bot, left, right + prong)
    mb.box(m_steel, center=(0.0, -0.222, 1.105), size=(0.17, 0.042, 0.030), bevel=0.0, smooth=False)
    mb.box(m_steel, center=(0.0, -0.222, 1.005), size=(0.17, 0.042, 0.030), bevel=0.0, smooth=False)
    mb.box(m_steel, center=(-0.072, -0.222, 1.055), size=(0.032, 0.044, 0.128), bevel=0.0, smooth=False)
    mb.box(m_steel, center=(0.072, -0.222, 1.055), size=(0.032, 0.044, 0.128), bevel=0.0, smooth=False)
    mb.box(m_ash, center=(-0.015, -0.236, 1.055), size=(0.068, 0.022, 0.020), bevel=0.0, smooth=False)

    # Notched pale-ash front tabard hanging between legs
    tab_pts = [
        (-0.115, 0.0),
        (0.115, 0.0),
        (0.138, -0.34),
        (0.125, -0.49),
        (0.062, -0.43),
        (0.0, -0.535),
        (-0.062, -0.43),
        (-0.125, -0.49),
        (-0.138, -0.34),
    ]
    mb.poly_prism(
        m_coat,
        tab_pts,
        z0=-0.022,
        z1=0.022,
        center=(0.0, -0.205, 0.99),
        rot=(math.radians(82.0), 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    # Upper armor chevron plate over tabard root
    mb.box(
        m_ash,
        center=(0.0, -0.222, 0.89),
        size=(0.21, 0.046, 0.19),
        rot=(0.14, 0.0, 0.0),
        taper_top=(1.06, 0.9),
        taper_bot=(0.54, 0.8),
        bevel=0.008,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(0.0, -0.238, 0.90),
        size=(0.10, 0.024, 0.14),
        rot=(0.14, 0.0, 0.0),
        taper_top=(0.9, 0.9),
        taper_bot=(0.42, 0.8),
        bevel=0.0,
        smooth=False,
    )

    # Flared split pale-ash coat skirts left & right (dramatic A-frame silhouette!)
    for sx in (-1.0, 1.0):
        # Upper outer armored hip tasset plate
        mb.box(
            m_ash,
            center=(sx * 0.285, -0.055, 0.895),
            size=(0.19, 0.28, 0.24),
            rot=(-0.08, -sx * 0.34, -sx * 0.18),
            taper_top=(0.82, 0.88),
            taper_bot=(1.12, 1.08),
            bevel=0.012,
            bevel_segs=1,
            smooth=False,
        )
        # Rivets on tasset
        for ry in (-0.11, 0.02):
            mb.cyl(
                m_steel,
                center=(sx * 0.365, ry, 0.855),
                r_bot=0.016,
                r_top=0.014,
                depth=0.022,
                rot=(0.0, sx * math.pi * 0.40, 0.0),
                segs=5,
                smooth=False,
            )
        # Long flared coat side panel
        mb.box(
            m_coat,
            center=(sx * 0.375, 0.02, 0.64),
            size=(0.075, 0.37, 0.64),
            rot=(0.06, -sx * 0.40, -sx * 0.18),
            taper_top=(0.82, 0.72),
            taper_bot=(1.18, 1.24),
            bevel=0.014,
            bevel_segs=1,
            smooth=False,
        )
        # Pale ash front edge trim strip on coat flap
        mb.box(
            m_ash,
            center=(sx * 0.355, -0.155, 0.645),
            size=(0.062, 0.072, 0.635),
            rot=(0.06, -sx * 0.40, -sx * 0.18),
            taper_top=(0.88, 0.90),
            taper_bot=(1.05, 1.15),
            bevel=0.0,
            smooth=False,
        )
        # Rear split coat tail panel
        mb.box(
            m_coat,
            center=(sx * 0.165, 0.255, 0.64),
            size=(0.25, 0.078, 0.65),
            rot=(-0.28, -sx * 0.16, sx * 0.14),
            taper_top=(0.82, 0.80),
            taper_bot=(1.22, 1.05),
            bevel=0.014,
            bevel_segs=1,
            smooth=False,
        )
        # Ash trim at back hem
        mb.box(
            m_ash,
            center=(sx * 0.185, 0.34, 0.39),
            size=(0.285, 0.065, 0.075),
            rot=(-0.28, -sx * 0.16, sx * 0.14),
            bevel=0.0,
            smooth=False,
        )


def _add_torso(mb, m_ash, m_steel, m_coat):
    """Layered beveled pale-ash chest cuirass, dorsal backplate, and proud gorget collar."""
    # Core dark steel under-torso / mail
    mb.loft(
        m_steel,
        [
            (1.08, 0.245, 0.165, 0.0, 0.005),
            (1.30, 0.295, 0.192, 0.0, 0.002),
            (1.50, 0.348, 0.212, 0.0, 0.005),
            (1.66, 0.305, 0.185, 0.0, 0.015),
        ],
        segs=8,
        smooth=True,
    )
    # Waist / ab segmented ash plates
    for idx, (z, w, d) in enumerate(((1.19, 0.44, 0.36), (1.30, 0.49, 0.39))):
        mb.box(
            m_ash,
            center=(0.0, -0.055, z),
            size=(w, d, 0.125),
            taper_top=(1.06, 1.02),
            taper_bot=(0.86, 0.90),
            bevel=0.0,
            smooth=False,
        )
        mb.box(
            m_ash,
            center=(0.0, -0.22 - idx * 0.018, z - 0.015),
            size=(0.17 + idx * 0.04, 0.06, 0.12),
            rot=(0.18, 0.0, 0.0),
            taper_top=(1.0, 1.0),
            taper_bot=(0.35, 0.7),
            bevel=0.0,
            smooth=False,
        )

    # Broad hero breastplate cuirass
    mb.box(
        m_ash,
        center=(0.0, -0.045, 1.485),
        size=(0.66, 0.41, 0.30),
        rot=(-0.05, 0.0, 0.0),
        taper_top=(1.04, 0.92),
        taper_bot=(0.82, 0.86),
        bevel=0.032,
        bevel_segs=1,
        smooth=False,
    )
    # Layered front chest chevron ridge
    mb.box(
        m_ash,
        center=(0.0, -0.235, 1.495),
        size=(0.44, 0.075, 0.17),
        rot=(0.12, 0.0, 0.0),
        taper_top=(1.08, 0.8),
        taper_bot=(0.35, 0.8),
        bevel=0.012,
        bevel_segs=1,
        smooth=False,
    )
    # Upper steel trim bar across breastplate
    mb.box(
        m_steel,
        center=(0.0, -0.21, 1.60),
        size=(0.56, 0.08, 0.045),
        rot=(-0.10, 0.0, 0.0),
        bevel=0.0,
        smooth=False,
    )
    # Octagonal steel clasp brooch anchoring right beast-skull strap
    mb.cyl(
        m_steel,
        center=(-0.215, -0.242, 1.545),
        r_bot=0.062,
        r_top=0.058,
        depth=0.042,
        rot=(math.radians(78.0), 0.0, -0.35),
        segs=8,
        smooth=False,
    )
    mb.cyl(
        m_ash,
        center=(-0.218, -0.258, 1.547),
        r_bot=0.036,
        r_top=0.032,
        depth=0.025,
        rot=(math.radians(78.0), 0.0, -0.35),
        segs=8,
        smooth=False,
    )

    # Dorsal backplate armor & central spine ridge (rich 3/4 rear silhouette!)
    mb.box(
        m_ash,
        center=(0.0, 0.195, 1.46),
        size=(0.56, 0.13, 0.36),
        rot=(0.08, 0.0, 0.0),
        taper_top=(1.08, 0.88),
        taper_bot=(0.76, 0.82),
        bevel=0.022,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(0.0, 0.255, 1.45),
        size=(0.11, 0.075, 0.42),
        rot=(0.06, 0.0, 0.0),
        taper_top=(0.82, 0.9),
        taper_bot=(0.68, 0.8),
        bevel=0.0,
        smooth=False,
    )
    for sx in (-1.0, 1.0):
        mb.box(
            m_coat,
            center=(sx * 0.18, 0.23, 1.54),
            size=(0.16, 0.075, 0.22),
            rot=(0.08, sx * 0.18, sx * 0.12),
            bevel=0.0,
            smooth=False,
        )

    # Proud layered gorget / high collar framing the bearded face
    mb.ring(
        m_ash,
        center=(0.0, 0.01, 1.665),
        major_r=0.225,
        minor_r=0.056,
        segs=10,
        profile_segs=4,
        smooth=False,
    )
    mb.arc(
        m_ash,
        center=(0.0, 0.015, 1.745),
        major_r=0.235,
        minor_r=0.052,
        start_ang=-0.38,
        end_ang=math.pi + 0.38,
        segs=10,
        profile_segs=4,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(0.0, -0.205, 1.655),
        size=(0.24, 0.068, 0.062),
        rot=(0.25, 0.0, 0.0),
        taper_top=(1.1, 0.9),
        taper_bot=(0.6, 0.8),
        bevel=0.0,
        smooth=False,
    )


def _add_head(mb, m_skin, m_hair, m_steel):
    """Heroic bearded face with heavy brow, nose ridge, full carved beard & swept-back hair peak."""
    mb.cyl(m_skin, center=(0.0, 0.01, 1.72), r_bot=0.105, r_top=0.095, depth=0.18, segs=7, smooth=True)
    mb.sphere(m_skin, center=(0.0, -0.005, 1.885), radii=(0.128, 0.140, 0.158), u_segs=8, v_segs=6, smooth=True)

    # Heavy brow ridge
    mb.box(
        m_skin,
        center=(0.0, -0.122, 1.918),
        size=(0.175, 0.058, 0.044),
        rot=(0.10, 0.0, 0.0),
        taper_top=(0.94, 0.85),
        bevel=0.0,
        smooth=False,
    )
    for sx in (-1.0, 1.0):
        mb.box(
            m_hair,
            center=(sx * 0.048, -0.138, 1.922),
            size=(0.072, 0.036, 0.022),
            rot=(0.0, -sx * 0.22, -sx * 0.12),
            bevel=0.0,
            smooth=False,
        )
        mb.box(
            m_steel,
            center=(sx * 0.046, -0.128, 1.894),
            size=(0.038, 0.022, 0.020),
            bevel=0.0,
            smooth=False,
        )
    # Bold nose bridge
    mb.box(
        m_skin,
        center=(0.0, -0.148, 1.872),
        size=(0.042, 0.058, 0.072),
        rot=(-0.18, 0.0, 0.0),
        taper_top=(0.65, 0.72),
        taper_bot=(1.05, 0.98),
        bevel=0.0,
        smooth=False,
    )

    # Chunky sculpted beard & mustache
    mb.box(
        m_hair,
        center=(0.0, -0.095, 1.768),
        size=(0.205, 0.148, 0.155),
        rot=(0.18, 0.0, 0.0),
        taper_top=(1.08, 0.98),
        taper_bot=(0.56, 0.72),
        bevel=0.018,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_hair,
        center=(0.0, -0.132, 1.715),
        size=(0.118, 0.095, 0.115),
        rot=(0.22, 0.0, 0.0),
        taper_top=(1.1, 1.0),
        taper_bot=(0.35, 0.55),
        bevel=0.0,
        smooth=False,
    )
    for sx in (-1.0, 1.0):
        mb.box(
            m_hair,
            center=(sx * 0.105, -0.055, 1.845),
            size=(0.068, 0.105, 0.165),
            rot=(0.12, -sx * 0.15, -sx * 0.15),
            taper_top=(0.85, 0.9),
            taper_bot=(0.65, 0.75),
            bevel=0.0,
            smooth=False,
        )
    mb.box(
        m_hair,
        center=(0.0, -0.150, 1.824),
        size=(0.122, 0.048, 0.036),
        rot=(0.08, 0.0, 0.0),
        taper_top=(0.85, 0.9),
        bevel=0.0,
        smooth=False,
    )

    # Swept-back heroic hair volume + crown peak (~Z=2.10)
    mb.sphere(m_hair, center=(0.0, 0.018, 1.985), radii=(0.145, 0.158, 0.125), u_segs=8, v_segs=5, smooth=False)
    lock_specs = [
        ((0.0, -0.04, 2.075), (0.092, 0.195, 0.078), (0.34, 0.0, 0.16)),
        ((-0.078, -0.01, 2.055), (0.072, 0.175, 0.072), (0.28, -0.26, -0.24)),
        ((0.082, -0.015, 2.058), (0.074, 0.175, 0.072), (0.28, 0.24, 0.24)),
        ((-0.118, 0.045, 1.975), (0.068, 0.145, 0.115), (0.18, -0.24, -0.15)),
        ((0.118, 0.045, 1.975), (0.068, 0.145, 0.115), (0.18, 0.24, 0.15)),
        ((0.0, 0.115, 1.92), (0.185, 0.105, 0.175), (-0.20, 0.0, 0.0)),
    ]
    for c, s, r in lock_specs:
        mb.box(
            m_hair,
            center=c,
            size=s,
            rot=r,
            taper_top=(0.55, 0.55),
            taper_bot=(1.0, 1.0),
            bevel=0.0,
            smooth=False,
        )


def _add_right_skull_and_arm(mb, m_bone, m_ash, m_steel, m_leather, m_hair):
    """Character's RIGHT (-X): HUGE horned beast-skull pauldron + armored flesh arm."""
    # Underlying shoulder armor cap anchoring the skull
    mb.sphere(m_steel, center=(-0.41, 0.0, 1.54), radii=(0.185, 0.195, 0.165), u_segs=8, v_segs=5, smooth=True)

    # --- Sculpted Horned Beast-Skull Pauldron (facing outward-downward -X / -Y) ---
    mb.box(
        m_bone,
        center=(-0.51, -0.025, 1.635),
        size=(0.30, 0.34, 0.26),
        rot=(-0.10, -0.58, -0.22),
        taper_top=(0.82, 0.80),
        taper_bot=(0.94, 0.96),
        bevel=0.030,
        bevel_segs=1,
        smooth=False,
    )
    # Brow ridge overhanging eye sockets
    mb.box(
        m_bone,
        center=(-0.60, -0.095, 1.635),
        size=(0.14, 0.26, 0.095),
        rot=(-0.16, -0.58, -0.26),
        taper_top=(0.88, 0.90),
        bevel=0.0,
        smooth=False,
    )
    # Dark recessed eye sockets
    mb.box(
        m_hair,
        center=(-0.555, -0.155, 1.565),
        size=(0.092, 0.075, 0.095),
        rot=(-0.14, -0.52, -0.30),
        bevel=0.0,
        smooth=False,
    )
    mb.box(
        m_hair,
        center=(-0.655, 0.012, 1.565),
        size=(0.078, 0.095, 0.095),
        rot=(-0.10, -0.56, -0.18),
        bevel=0.0,
        smooth=False,
    )
    # Flaring cheekbone zygomatic arch
    mb.box(
        m_bone,
        center=(-0.545, -0.135, 1.485),
        size=(0.14, 0.20, 0.075),
        rot=(-0.12, -0.58, -0.24),
        taper_bot=(0.82, 0.78),
        bevel=0.0,
        smooth=False,
    )
    # Tapered beast snout projecting outward-downward (-X, -Y)
    mb.box(
        m_bone,
        center=(-0.675, -0.135, 1.465),
        size=(0.24, 0.175, 0.145),
        rot=(-0.22, -0.82, -0.34),
        taper_top=(0.56, 0.56),
        taper_bot=(0.94, 0.90),
        bevel=0.020,
        bevel_segs=1,
        smooth=False,
    )
    # Nasal cavity dark notch
    mb.box(
        m_hair,
        center=(-0.742, -0.185, 1.425),
        size=(0.072, 0.068, 0.065),
        rot=(-0.20, -0.82, -0.34),
        bevel=0.0,
        smooth=False,
    )
    # Bold jagged ivory fangs along snout underside
    for i, (fx, fy, fz, flen) in enumerate((
        (-0.748, -0.182, 1.352, 0.115),
        (-0.692, -0.145, 1.368, 0.092),
        (-0.635, -0.105, 1.385, 0.088),
        (-0.708, -0.072, 1.365, 0.095),
    )):
        mb.crystal(
            m_bone,
            center=(fx, fy, fz),
            length=flen,
            radius=0.022 if i == 0 else 0.018,
            rot=(math.pi + 0.12, -0.22, -0.30),
            sides=4,
            asym=0.72,
        )

    # Lower jaw rim flange hugging upper arm
    mb.box(
        m_bone,
        center=(-0.505, -0.02, 1.425),
        size=(0.24, 0.25, 0.085),
        rot=(-0.06, -0.44, -0.20),
        bevel=0.0,
        smooth=False,
    )

    # 3 bold curved ivory horns sweeping upward/outward!
    mb.tube(
        m_bone,
        [(-0.49, -0.10, 1.72), (-0.56, -0.14, 1.85), (-0.58, -0.13, 1.98), (-0.54, -0.11, 2.09)],
        [0.056, 0.042, 0.025, 0.008],
        segs=6,
        cap_ends=True,
        smooth=False,
    )
    mb.tube(
        m_bone,
        [(-0.56, 0.04, 1.69), (-0.66, 0.08, 1.80), (-0.69, 0.09, 1.95), (-0.64, 0.07, 2.06)],
        [0.052, 0.038, 0.022, 0.007],
        segs=6,
        cap_ends=True,
        smooth=False,
    )
    mb.tube(
        m_bone,
        [(-0.41, 0.05, 1.74), (-0.45, 0.11, 1.86), (-0.44, 0.13, 1.96)],
        [0.036, 0.024, 0.007],
        segs=5,
        cap_ends=True,
        smooth=False,
    )

    # --- Normal Armored Right Arm (-X) ---
    mb.tube(
        m_leather,
        [(-0.44, 0.0, 1.48), (-0.54, 0.02, 1.24)],
        [0.105, 0.092],
        segs=7,
        cap_ends=True,
        smooth=True,
    )
    mb.box(
        m_steel,
        center=(-0.57, 0.035, 1.245),
        size=(0.12, 0.125, 0.115),
        rot=(0.08, -0.22, 0.0),
        taper_top=(0.8, 0.8),
        bevel=0.0,
        smooth=False,
    )
    fa_dir = Vector((-0.635, -0.075, 0.965)) - Vector((-0.555, 0.02, 1.225))
    fa_rot = _basis_rot(fa_dir, x_hint=(-1.0, 0.0, 0.0))
    mb.box(
        m_ash,
        center=(-0.60, -0.032, 1.092),
        size=(0.145, 0.152, 0.295),
        rot=fa_rot,
        taper_top=(0.82, 0.84),
        taper_bot=(1.08, 1.06),
        bevel=0.016,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(-0.655, -0.055, 1.092),
        size=(0.045, 0.085, 0.255),
        rot=fa_rot,
        bevel=0.0,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(-0.642, -0.085, 0.905),
        size=(0.128, 0.135, 0.128),
        rot=(0.18, -0.15, -0.22),
        taper_bot=(0.86, 0.86),
        bevel=0.016,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_ash,
        center=(-0.678, -0.128, 0.908),
        size=(0.095, 0.045, 0.068),
        rot=(0.18, -0.15, -0.22),
        bevel=0.0,
        smooth=False,
    )


def _add_left_mech_arm(mb, m_steel, m_ash, m_ember):
    """Character's LEFT (+X): BULKY riveted boiler pauldron + segmented mechanical prosthetic arm."""
    # Oversized rounded boiler dome pauldron (faceted iron matching forearm value)
    mb.sphere(
        m_steel,
        center=(0.485, 0.0, 1.585),
        radii=(0.245, 0.255, 0.245),
        rot=(0.0, 0.22, 0.0),
        u_segs=10,
        v_segs=7,
        smooth=False,
    )
    # Thick outer layered steel armor collar / hood hugging the inner boiler edge
    mb.arc(
        m_ash,
        center=(0.435, 0.0, 1.595),
        major_r=0.258,
        minor_r=0.048,
        start_ang=-0.45,
        end_ang=math.pi + 0.45,
        rot=(math.pi * 0.5, 0.0, math.pi * 0.5),
        segs=10,
        profile_segs=4,
        smooth=False,
    )
    # Heavy circular front pivot disc / boiler hatch
    mb.cyl(
        m_ash,
        center=(0.485, -0.238, 1.515),
        r_bot=0.102,
        r_top=0.095,
        depth=0.055,
        rot=(math.pi * 0.46, 0.0, 0.26),
        segs=10,
        smooth=False,
    )
    mb.box(
        m_steel,
        center=(0.492, -0.266, 1.515),
        size=(0.14, 0.025, 0.028),
        rot=(0.0, 0.35, 0.26),
        bevel=0.0,
        smooth=False,
    )
    # Recessed glowing EMBER vent slot on upper outer-front face (cleanly proud of dome!)
    mb.box(
        m_ash,
        center=(0.648, -0.155, 1.678),
        size=(0.056, 0.148, 0.072),
        rot=(-0.18, 0.52, -0.45),
        bevel=0.0,
        smooth=False,
    )
    mb.box(
        m_ember,
        center=(0.668, -0.172, 1.686),
        size=(0.036, 0.118, 0.042),
        rot=(-0.18, 0.52, -0.45),
        bevel=0.0,
        smooth=False,
    )
    # Chunky steel boiler rivets arcing across upper dome
    for ang in (-0.55, -0.10, 0.35, 0.80, 1.25):
        rx = 0.56 + math.cos(ang) * 0.165
        ry = math.sin(ang) * 0.22
        rz = 1.64 + math.cos(ang * 0.8) * 0.145
        mb.cyl(
            m_ash,
            center=(rx, ry, rz),
            r_bot=0.024,
            r_top=0.020,
            depth=0.036,
            rot=_rot_from_z((rx - 0.485, ry, rz - 1.585)),
            segs=5,
            smooth=False,
        )
    # Secondary upper-outer exhaust cap block
    mb.box(
        m_steel,
        center=(0.625, 0.02, 1.785),
        size=(0.115, 0.165, 0.075),
        rot=(0.0, 0.48, 0.0),
        bevel=0.0,
        smooth=False,
    )

    # --- Segmented Mechanical Prosthetic Arm (+X) ---
    bicep_start = Vector((0.535, 0.0, 1.44))
    elbow = Vector((0.675, -0.025, 1.235))
    hand = Vector((0.76, -0.16, 0.92))

    mb.tube(m_steel, [bicep_start, elbow], [0.095, 0.088], segs=7, cap_ends=True, smooth=True)
    for t in (0.30, 0.62):
        p = bicep_start.lerp(elbow, t)
        mb.cyl(
            m_ash,
            center=p,
            r_bot=0.108,
            r_top=0.108,
            depth=0.048,
            rot=_rot_from_z(elbow - bicep_start),
            segs=7,
            smooth=False,
        )
    # Heavy cylindrical elbow drum joint
    mb.cyl(
        m_ash,
        center=elbow,
        r_bot=0.092,
        r_top=0.092,
        depth=0.195,
        rot=(0.0, math.pi * 0.5, -0.25),
        segs=8,
        smooth=False,
    )
    # Twin hydraulic piston struts bridging elbow
    for py in (-0.065, 0.065):
        mb.tube(
            m_steel,
            [elbow + Vector((0.065, py, 0.11)), elbow + Vector((0.095, py * 0.85, -0.08))],
            [0.018, 0.015],
            segs=5,
            cap_ends=True,
            smooth=False,
        )

    # Bulky armored mechanical forearm housing
    fa_dir = hand - elbow
    fa_center = elbow.lerp(hand, 0.52)
    fa_rot = _basis_rot(fa_dir, x_hint=(1.0, 0.0, 0.0))
    mb.box(
        m_steel,
        center=fa_center,
        size=(0.175, 0.185, 0.305),
        rot=fa_rot,
        taper_top=(0.80, 0.82),
        taper_bot=(1.08, 1.06),
        bevel=0.018,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_ash,
        center=fa_center + Vector((0.068, -0.015, 0.01)),
        size=(0.062, 0.135, 0.245),
        rot=fa_rot,
        taper_top=(0.85, 0.88),
        bevel=0.0,
        smooth=False,
    )
    # Glowing EMBER vent slot on outer mechanical forearm!
    mb.box(
        m_ember,
        center=fa_center + Vector((0.095, -0.022, 0.005)),
        size=(0.028, 0.042, 0.145),
        rot=fa_rot,
        bevel=0.0,
        smooth=False,
    )

    # Mechanical prosthetic hand gripping the glaive shaft
    hand_rot = _basis_rot(Vector((0.46, -0.72, -0.52)), x_hint=(0.0, 0.0, 1.0))
    mb.box(
        m_steel,
        center=hand,
        size=(0.135, 0.142, 0.135),
        rot=hand_rot,
        bevel=0.016,
        bevel_segs=1,
        smooth=False,
    )
    mb.box(
        m_ash,
        center=hand + Vector((0.055, -0.048, 0.015)),
        size=(0.052, 0.098, 0.088),
        rot=hand_rot,
        bevel=0.0,
        smooth=False,
    )


def _add_ember_crown(mb, m_ember):
    """Floating 7-shard faceted diamond ember crown arcing behind/above head (Z=2.20–2.58m)."""
    pivot = Vector((0.0, 0.055, 1.98))
    specs = [
        (0.0, 0.50, 0.285, 0.056),
        (23.0, 0.48, 0.225, 0.046),
        (-23.0, 0.48, 0.225, 0.046),
        (46.0, 0.45, 0.185, 0.040),
        (-46.0, 0.45, 0.185, 0.040),
        (68.0, 0.43, 0.145, 0.032),
        (-68.0, 0.43, 0.145, 0.032),
    ]
    for deg, dist, length, rad in specs:
        ang = math.radians(deg)
        dir_v = Vector((math.sin(ang), 0.04, math.cos(ang))).normalized()
        mb.crystal(
            m_ember,
            center=pivot + dir_v * dist,
            length=length,
            radius=rad,
            rot=_rot_from_z(dir_v),
            sides=4,
            asym=0.58,
        )


def _add_glaive_weapon(mb, m_steel, m_ash, m_ember, m_leather):
    """Double-ended forged steel-and-ember glaive gripped in left (+X) mechanical hand."""
    grip = Vector((0.76, -0.16, 0.92))
    axis = Vector((0.46, -0.72, -0.52)).normalized()
    edge_hint = Vector((0.72, 0.46, -0.18)).normalized()
    rot_blade = _basis_rot(axis, x_hint=edge_hint)
    rot_rear = _basis_rot(-axis, x_hint=edge_hint)
    rot_shaft = _rot_from_z(axis)

    p_rear_guard = grip - axis * 0.48
    p_front_guard = grip + axis * 0.25
    mb.tube(m_steel, [p_rear_guard, p_front_guard], [0.026, 0.026], segs=7, cap_ends=True, smooth=False)
    for t in (-0.11, 0.0, 0.11):
        mb.cyl(
            m_leather if t == 0.0 else m_ash,
            center=grip + axis * t,
            r_bot=0.036 if t != 0.0 else 0.032,
            r_top=0.036 if t != 0.0 else 0.032,
            depth=0.065 if t == 0.0 else 0.028,
            rot=rot_shaft,
            segs=7,
            smooth=False,
        )

    # Front crossguard collar
    mb.box(
        m_steel,
        center=p_front_guard,
        size=(0.185, 0.068, 0.065),
        rot=rot_blade,
        taper_top=(0.82, 0.85),
        bevel=0.0,
        smooth=False,
    )
    mb.box(
        m_ash,
        center=p_front_guard + axis * 0.022,
        size=(0.135, 0.048, 0.042),
        rot=rot_blade,
        bevel=0.0,
        smooth=False,
    )

    # Main forged steel & blazing ember glaive blade
    blade_origin = p_front_guard + axis * 0.025
    mb.blade(m_steel, origin=blade_origin, length=0.80, width=0.148, thickness=0.044, rot=rot_blade)
    mb.blade(m_ember, origin=blade_origin + axis * 0.055, length=0.82, width=0.182, thickness=0.024, rot=rot_blade)
    mb.box(
        m_ember,
        center=blade_origin + axis * 0.30,
        size=(0.052, 0.050, 0.42),
        rot=rot_blade,
        taper_top=(0.55, 0.72),
        bevel=0.0,
        smooth=False,
    )

    # Rear crossguard collar & counter-blade (double-ended glaive!)
    mb.box(
        m_steel,
        center=p_rear_guard,
        size=(0.155, 0.062, 0.056),
        rot=rot_rear,
        taper_top=(0.82, 0.85),
        bevel=0.0,
        smooth=False,
    )
    rear_blade_origin = p_rear_guard - axis * 0.02
    mb.blade(m_steel, origin=rear_blade_origin, length=0.46, width=0.118, thickness=0.036, rot=rot_rear)
    mb.blade(m_ember, origin=rear_blade_origin - axis * 0.035, length=0.49, width=0.146, thickness=0.020, rot=rot_rear)


def _build_rank1(col, root, m_ember, m_gilt):
    """Rank 1 Upgrade: gilded coat hem & tabard clasps (crown shards float cleanly without wire arch)."""
    r1 = MultiMatMeshBuilder(f"Rank1_Upgrade_{KEY}", col, parent=root)
    for sx in (-1.0, 1.0):
        r1.box(
            m_gilt,
            center=(sx * 0.485, -0.14, 0.37),
            size=(0.068, 0.078, 0.048),
            rot=(0.06, -sx * 0.40, -sx * 0.18),
            bevel=0.0,
            smooth=False,
        )
    r1.box(
        m_gilt,
        center=(0.0, -0.275, 0.52),
        size=(0.065, 0.046, 0.075),
        rot=(0.14, 0.0, 0.0),
        taper_bot=(0.45, 0.7),
        bevel=0.0,
        smooth=False,
    )
    return r1.finalize()


def _build_rank2(col, root, m_ember, m_gilt):
    """Rank 2 Upgrade: enlarged outer crown ember flare shards (no stray floating hex rings)."""
    r2 = MultiMatMeshBuilder(f"Rank2_Upgrade_{KEY}", col, parent=root)
    pivot = Vector((0.0, 0.055, 1.98))
    for deg in (-82.0, 82.0):
        ang = math.radians(deg)
        dir_v = Vector((math.sin(ang), 0.04, math.cos(ang))).normalized()
        r2.crystal(
            m_ember,
            center=pivot + dir_v * 0.53,
            length=0.205,
            radius=0.036,
            rot=_rot_from_z(dir_v),
            sides=4,
            asym=0.60,
        )
    return r2.finalize()


def build(col_general, col_plinths, offset_x=0.0, include_plinth=False):
    """Build The Heir of Vael (synthesis) in glTF-ready Bevy hierarchy."""
    # Exact glTF-safe palette
    m_ash = make_mat("Mat_Synth_AshPlate", "#A8A099", roughness=0.52, metallic=0.25)
    m_stone_coat = make_mat("Mat_Synth_Coat", "#8C847D", roughness=0.72, metallic=0.05)
    m_steel = make_mat("Mat_Synth_Steel", "#5C5855", roughness=0.38, metallic=0.78)
    m_leather = make_mat("Mat_Synth_Leather", "#5A4332", roughness=0.68)
    m_bone = make_mat("Mat_Synth_Bone", "#E6D9BE", roughness=0.45)
    m_skin = make_mat("Mat_Synth_Skin", "#C89572", roughness=0.62)
    m_hair = make_mat("Mat_Synth_Hair", "#4A3A2E", roughness=0.75)
    m_ember = make_mat(
        "Mat_Synth_Ember",
        "#FF4500",
        roughness=0.22,
        emission_hex="#FF3800",
        emission_strength=2.5,
    )
    m_gilt = make_mat("Mat_Synth_Gilt", "#B88C4A", roughness=0.36, metallic=0.80)
    m_plinth = make_mat("Mat_Synth_Plinth", "#323030", roughness=0.78)

    root, _aura = create_general_rig(col_general, KEY)
    if offset_x != 0.0:
        root.location.x = offset_x

    # 1. Body mesh (Rank 0 armor, limbs, skull pauldron, mech arm, bearded head, ember crown)
    body = MultiMatMeshBuilder(f"Mesh_Body_{KEY}", col_general, parent=root)
    for side in (-1, 1):
        _add_armored_boot(body, side, m_ash, m_steel, m_leather)
        _add_leg(body, side, m_ash, m_steel, m_leather)
    _add_coat_and_belt(body, m_ash, m_stone_coat, m_steel, m_leather)
    _add_torso(body, m_ash, m_steel, m_stone_coat)
    _add_head(body, m_skin, m_hair, m_steel)
    _add_right_skull_and_arm(body, m_bone, m_ash, m_steel, m_leather, m_hair)
    _add_left_mech_arm(body, m_steel, m_ash, m_ember)
    _add_ember_crown(body, m_ember)
    body.finalize()

    # 2. Weapon mesh (double-ended steel & ember glaive in left mechanical hand)
    weapon = MultiMatMeshBuilder(f"Mesh_Weapon_{KEY}", col_general, parent=root)
    _add_glaive_weapon(weapon, m_steel, m_ash, m_ember, m_leather)
    weapon.finalize()

    # 3. Modular Veteran Rank Upgrades
    _build_rank1(col_general, root, m_ember, m_gilt)
    _build_rank2(col_general, root, m_ember, m_gilt)

    # 4. Optional showcase plinth
    plinth = None
    if include_plinth:
        plinth = add_showcase_plinth(
            col_plinths,
            KEY,
            offset_x,
            radius=1.05,
            pattern="synthesis_3arc",
            stone_mat=m_plinth,
            trim_mat=m_steel,
            emissive_mat=m_ember,
            accent_emissive=m_bone,
        )

    return {
        "key": KEY,
        "root": root,
        "anim_parts": {},
        "plinth": plinth,
    }
