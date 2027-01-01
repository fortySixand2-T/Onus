"""Standalone Blender bmesh builder for General: The Brood-Mother (frenzy).

Local space convention:
- Centered at (0, 0, 0), facing -Y (front), +Z (up)
- Character RIGHT is -X, character LEFT is +X
- All 4 insectoid claw tips rest flush at Z = 0.0
- Low, wide quadruped silhouette (~1.95m leg span, ~2.15m apex at ivory horn crest)
"""

import math
from mathutils import Vector, Matrix, Euler

from kit import (
    MultiMatMeshBuilder,
    make_mat,
    create_general_rig,
    add_showcase_plinth,
)


def _add_curved_scythe_blade(builder, mat, origin, side, pitch=0.0, yaw=0.0, roll=0.0, scale=1.0):
    """Build a sculpted diamond-section curved ivory bone scythe blade in local +Y/-Z arc.

    Extends forward (-Y) and sweeps gracefully downward toward a sharp tip, with a
    fluted knuckle guard and jagged outer/inner serrations. `side` is -1 (RIGHT/-X)
    or +1 (LEFT/+X).
    """
    bm = builder.bm
    mat_idx = builder.mat_idx(mat)
    old_faces = set(bm.faces)

    # Spine stations in blade-local space: (x, y, z, width_z, thick_x, edge_offset_z)
    # Extending mostly forward (-Y) and sweeping downward (-Z)
    stations = [
        (0.00,  0.10,  0.04, 0.095, 0.055),  # rear heel / wrist mount
        (0.02, -0.02,  0.05, 0.135, 0.068),  # thick knuckle crest
        (0.03, -0.18,  0.00, 0.125, 0.054),  # wide shoulder blade
        (0.02, -0.36, -0.12, 0.098, 0.040),  # mid curve
        (0.00, -0.52, -0.30, 0.068, 0.026),  # forward arc
        (-0.02, -0.63, -0.50, 0.038, 0.015), # narrowing scythe
    ]
    tip_pt = Vector((-0.03 * side, -0.71 * scale, -0.70 * scale))

    rot_m = Euler((pitch, roll, yaw), "XYZ").to_matrix().to_4x4()
    trans_m = Matrix.Translation(Vector(origin))
    xf = trans_m @ rot_m

    loops = []
    for i, (lx, ly, lz, hz, tx) in enumerate(stations):
        # Asymmetric diamond profile: thick rounded dorsal ridge, keen ventral cutting edge
        # Mild serrated pinch on station 3 for menacing organic silhouette
        edge_drop = hz * (1.25 if i == 1 else (1.12 if i == 3 else 1.0))
        dorsal_rise = hz * (0.72 if i <= 1 else 0.58)
        cx, cy, cz = lx * side * scale, ly * scale, lz * scale
        d_rise = dorsal_rise * scale
        e_drop = edge_drop * scale
        thick = tx * scale
        pts = [
            Vector((cx, cy, cz + d_rise)),                     # dorsal spine ridge
            Vector((cx + side * thick, cy, cz + d_rise * 0.15)),  # outer face
            Vector((cx, cy, cz - e_drop)),                     # keen inner cutting edge
            Vector((cx - side * thick * 0.85, cy, cz + d_rise * 0.15)),  # inner face
        ]
        # Mirror winding when side == -1 so normals point outward consistently
        if side < 0:
            pts = [pts[0], pts[3], pts[2], pts[1]]
        loops.append([bm.verts.new(xf @ p) for p in pts])

    v_tip = bm.verts.new(xf @ tip_pt)
    v_heel = bm.verts.new(xf @ Vector((0.0, 0.18 * scale, 0.06 * scale)))

    # Heel cap
    for j in range(4):
        nj = (j + 1) % 4
        bm.faces.new((v_heel, loops[0][nj], loops[0][j]))
    # Body loft
    for i in range(len(loops) - 1):
        a, b = loops[i], loops[i + 1]
        for j in range(4):
            nj = (j + 1) % 4
            bm.faces.new((a[j], a[nj], b[nj], b[j]))
    # Tip cap
    last = loops[-1]
    for j in range(4):
        nj = (j + 1) % 4
        bm.faces.new((last[j], last[nj], v_tip))

    for f in bm.faces:
        if f not in old_faces:
            f.material_index = mat_idx
            f.smooth = False


def _add_leg(builder, m_chitin, m_chitin_dark, m_joint, coxa, mid_femur, knee, tibia_mid, ankle, tip, side):
    """Build one articulated insectoid walking leg with high knee cap and grounded tip."""
    # Dark organic coxa socket ball connecting smoothly into thorax
    builder.sphere(m_joint, center=coxa, radii=(0.10, 0.10, 0.095), u_segs=6, v_segs=3, smooth=False)
    # Protective emerald hip overhang carapace plate (faceted hex shield)
    hip_cap = (coxa[0] + side * 0.04, coxa[1], coxa[2] + 0.06)
    builder.poly_prism(
        m_chitin_dark,
        pts_2d=[(-0.07, -0.06), (0.06, -0.08), (0.09, 0.0), (0.06, 0.08), (-0.07, 0.06)],
        z0=-0.045,
        z1=0.045,
        center=hip_cap,
        rot=(0.12, side * 0.35, 0.0),
        smooth=False,
    )

    # Muscular faceted emerald femur rising to high knee
    builder.tube(
        m_chitin,
        [coxa, mid_femur, knee],
        [0.088, 0.096, 0.066],
        segs=5,
        cap_ends=True,
        smooth=False,
    )
    # Crisp serrated dark-chitin ridge plates stepping along the dorsal femur crest
    fem_r1 = (
        coxa[0] * 0.42 + mid_femur[0] * 0.58 + side * 0.015,
        coxa[1] * 0.42 + mid_femur[1] * 0.58,
        coxa[2] * 0.42 + mid_femur[2] * 0.58 + 0.095,
    )
    fem_r2 = (
        mid_femur[0] * 0.48 + knee[0] * 0.52 + side * 0.02,
        mid_femur[1] * 0.48 + knee[1] * 0.52,
        mid_femur[2] * 0.48 + knee[2] * 0.52 + 0.085,
    )
    pitch_f = -0.32 if knee[1] < 0 else 0.32
    builder.crystal(
        m_chitin_dark,
        center=fem_r1,
        length=0.20,
        radius=0.048,
        rot=(pitch_f, side * 0.38, 0.0),
        sides=4,
        asym=0.72,
    )
    builder.crystal(
        m_chitin_dark,
        center=fem_r2,
        length=0.18,
        radius=0.044,
        rot=(pitch_f * 0.85, side * 0.48, 0.0),
        sides=4,
        asym=0.72,
    )

    # Dark recessed knee hinge joint beneath the armored knee cap
    knee_joint = (knee[0] + side * 0.01, knee[1], knee[2] - 0.045)
    builder.sphere(m_joint, center=knee_joint, radii=(0.068, 0.068, 0.068), u_segs=6, v_segs=3, smooth=False)

    # Armored emerald knee-cap plate + aggressive upward spur
    knee_plate_center = (knee[0] + side * 0.035, knee[1] - 0.01, knee[2] + 0.05)
    builder.crystal(
        m_chitin,
        center=knee_plate_center,
        length=0.30,
        radius=0.085,
        rot=(0.10 if knee[1] < 0 else -0.10, side * 0.28, 0.0),
        sides=5,
        asym=0.70,
    )

    # Faceted armored emerald tibia descending from knee to ankle
    builder.tube(
        m_chitin,
        [knee_joint, tibia_mid, ankle],
        [0.072, 0.084, 0.042],
        segs=5,
        cap_ends=True,
        smooth=False,
    )
    # Outer chitin shin armor fin on upper tibia
    shin_mid = (
        (knee_joint[0] + tibia_mid[0]) * 0.5 + side * 0.04,
        (knee_joint[1] + tibia_mid[1]) * 0.5,
        (knee_joint[2] + tibia_mid[2]) * 0.5 + 0.04,
    )
    builder.crystal(
        m_chitin_dark,
        center=shin_mid,
        length=0.26,
        radius=0.056,
        rot=(0.08 if knee[1] < 0 else -0.08, side * 0.25, 0.0),
        sides=4,
        asym=0.58,
    )

    # Sharp grounded claw tip (ends vertically right at Z = 0.0)
    pre_tip = (tip[0], tip[1], 0.045)
    builder.tube(
        m_chitin_dark,
        [ankle, pre_tip, (tip[0], tip[1], 0.0)],
        [0.044, 0.022, 0.011],
        segs=5,
        cap_ends=True,
        smooth=False,
    )


def build(col_general, col_plinths, offset_x=0.0, include_plinth=False):
    key = "frenzy"

    # Palette (exact glTF-safe materials)
    m_chitin = make_mat("Mat_Frenz_Chitin", "#2D6E3E", roughness=0.38, metallic=0.10, coat=0.45)
    m_chitin_dark = make_mat("Mat_Frenz_ChitinDark", "#1B4226", roughness=0.46, metallic=0.08, coat=0.35)
    m_joint = make_mat("Mat_Frenz_Joint", "#3B2D24", roughness=0.62)
    m_bone = make_mat("Mat_Frenz_Bone", "#E8DFC8", roughness=0.42)
    m_sac = make_mat(
        "Mat_Frenz_BioSac",
        "#1FD61E",
        roughness=0.22,
        coat=0.7,
        emission_hex="#1CE622",
        emission_strength=2.0,
    )
    m_sac_bright = make_mat(
        "Mat_Frenz_BioSacBright",
        "#4BFF36",
        roughness=0.18,
        coat=0.8,
        emission_hex="#3CFF26",
        emission_strength=2.6,
    )
    m_plinth = make_mat("Mat_Frenz_Plinth", "#2B302C", roughness=0.80)

    root, _aura = create_general_rig(col_general, key)
    root.location = (offset_x, 0.0, 0.0)

    # =========================================================================
    # 1) MESH_BODY_FRENZY — Legs, Tail, Thorax, Brood Dome, Head & 6-Horn Crown
    # =========================================================================
    body = MultiMatMeshBuilder(f"Mesh_Body_{key}", col_general, parent=root)

    # --- 4 Articulated Insectoid Walking Legs (all 4 tips grounded flush at Z = 0.0) ---
    # Slight natural quadruped asymmetry while maintaining ~1.95m span inside r=1.12 plinth
    leg_defs = [
        # Front Right (-X, -Y)
        dict(
            side=-1,
            coxa=(-0.22, -0.14, 0.72),
            mid_femur=(-0.44, -0.25, 0.86),
            knee=(-0.60, -0.34, 0.88),
            tibia_mid=(-0.73, -0.45, 0.56),
            ankle=(-0.80, -0.50, 0.22),
            tip=(-0.82, -0.52, 0.0),
        ),
        # Front Left (+X, -Y)
        dict(
            side=1,
            coxa=(0.22, -0.14, 0.72),
            mid_femur=(0.44, -0.27, 0.85),
            knee=(0.61, -0.37, 0.87),
            tibia_mid=(0.74, -0.48, 0.55),
            ankle=(0.80, -0.54, 0.22),
            tip=(0.82, -0.56, 0.0),
        ),
        # Rear Right (-X, +Y)
        dict(
            side=-1,
            coxa=(-0.26, 0.14, 0.68),
            mid_femur=(-0.50, 0.22, 0.80),
            knee=(-0.70, 0.26, 0.82),
            tibia_mid=(-0.85, 0.34, 0.52),
            ankle=(-0.92, 0.38, 0.21),
            tip=(-0.95, 0.40, 0.0),
        ),
        # Rear Left (+X, +Y)
        dict(
            side=1,
            coxa=(0.26, 0.14, 0.68),
            mid_femur=(0.50, 0.23, 0.79),
            knee=(0.70, 0.28, 0.80),
            tibia_mid=(0.85, 0.36, 0.51),
            ankle=(0.93, 0.41, 0.21),
            tip=(0.96, 0.43, 0.0),
        ),
    ]
    for ld in leg_defs:
        _add_leg(body, m_chitin, m_chitin_dark, m_joint, **ld)

    # --- Curled Segmented Chitin Abdomen / Tail arcing behind (+Y) ---
    # Underside dark organic core
    tail_core_pts = [
        (0.0, 0.08, 0.66),
        (0.0, 0.30, 0.68),
        (0.0, 0.52, 0.74),
        (0.0, 0.70, 0.86),
        (0.0, 0.81, 1.00),
    ]
    body.tube(m_joint, tail_core_pts, [0.22, 0.21, 0.17, 0.12, 0.06], segs=6, cap_ends=True, smooth=False)

    # Overlapping emerald armor segments along top/sides of curled tail (sculpted faceted lofts)
    tail_segs = [
        ((0.0, 0.26, 0.75), 0.22, 0.14, 0.16, (0.28, 0.0, 0.0)),
        ((0.0, 0.42, 0.79), 0.20, 0.13, 0.15, (0.46, 0.0, 0.0)),
        ((0.0, 0.57, 0.85), 0.17, 0.12, 0.13, (0.68, 0.0, 0.0)),
        ((0.0, 0.69, 0.93), 0.13, 0.10, 0.12, (0.88, 0.0, 0.0)),
        ((0.0, 0.78, 1.02), 0.09, 0.08, 0.10, (1.08, 0.0, 0.0)),
    ]
    for i, (ctr, rx, ry, h, rot) in enumerate(tail_segs):
        mat_seg = m_chitin if i % 2 == 0 else m_chitin_dark
        body.loft(
            mat_seg,
            rings=[(-h * 0.5, rx * 1.04, ry * 1.02), (h * 0.5, rx * 0.76, ry * 0.80)],
            segs=6,
            cap_bottom=True,
            cap_top=True,
            smooth=False,
            rot=rot,
            center=ctr,
        )
        # Crisp serrated dorsal chitin ridge plate sweeping up/back along each tail segment
        body.crystal(
            m_chitin_dark if i % 2 == 0 else m_chitin,
            center=(0.0, ctr[1] + 0.03, ctr[2] + h * 0.55 + 0.035),
            length=0.15 - i * 0.012,
            radius=0.038 - i * 0.004,
            rot=(0.48 + i * 0.14, 0.0, 0.0),
            sides=4,
            asym=0.74,
        )
        # Small glowing lime spiracle bio-dots & lateral serrated barbs flanking the curled tail
        if i in (1, 2, 3):
            sx = rx * 0.92
            for s in (-1, 1):
                body.sphere(
                    m_sac,
                    center=(s * sx, ctr[1], ctr[2] - 0.03),
                    radii=(0.030, 0.030, 0.024),
                    u_segs=4,
                    v_segs=3,
                    smooth=True,
                )
                body.crystal(
                    m_chitin_dark,
                    center=(s * (rx * 0.96 + 0.02), ctr[1] + 0.02, ctr[2] + 0.03),
                    length=0.11,
                    radius=0.028,
                    rot=(0.50 + i * 0.12, s * 0.95, 0.0),
                    sides=4,
                    asym=0.74,
                )

    # Curved ivory tail spine & twin smaller flanking barbs
    body.tube(
        m_bone,
        [(0.0, 0.79, 1.04), (0.0, 0.86, 1.15), (0.0, 0.88, 1.28)],
        [0.055, 0.034, 0.008],
        segs=5,
        cap_ends=True,
        smooth=False,
    )
    body.crystal(
        m_bone,
        center=(0.0, 0.68, 1.04),
        length=0.20,
        radius=0.034,
        rot=(0.45, 0.0, 0.0),
        sides=4,
        asym=0.72,
    )

    # --- Muscular Hunched Thorax & Waist ---
    # Pelvis / waist core
    body.loft(
        m_joint,
        rings=[
            (0.56, 0.24, 0.22, 0.0, -0.02),
            (0.72, 0.26, 0.25, 0.0, -0.04),
            (0.88, 0.21, 0.22, 0.0, -0.08),
            (1.04, 0.28, 0.26, 0.0, -0.10),
            (1.22, 0.34, 0.29, 0.0, -0.08),
            (1.36, 0.24, 0.22, 0.0, -0.12),
        ],
        segs=6,
        cap_bottom=True,
        cap_top=True,
        smooth=False,
    )

    # Overlapping emerald pelvis skirt plate facing -Y (sculpted hex loft)
    body.loft(
        m_chitin_dark,
        rings=[(-0.11, 0.14, 0.06), (0.11, 0.19, 0.08)],
        segs=6,
        cap_bottom=True,
        cap_top=True,
        smooth=False,
        rot=(-0.22, 0.0, 0.0),
        center=(0.0, -0.18, 0.76),
    )
    # Layered emerald sternum / chest carapace plates
    chest_plates = [
        ((0.0, -0.25, 0.94), 0.17, 0.08, 0.14, (-0.30, 0.0, 0.0), 0.82, 1.0),
        ((0.0, -0.30, 1.07), 0.22, 0.09, 0.16, (-0.22, 0.0, 0.0), 0.95, 0.78),
        ((0.0, -0.28, 1.21), 0.26, 0.11, 0.18, (-0.12, 0.0, 0.0), 0.88, 0.88),
    ]
    for idx, (ctr, rx, ry, h, rot, tb, tt) in enumerate(chest_plates):
        body.loft(
            m_chitin if idx % 2 == 1 else m_chitin_dark,
            rings=[(-h * 0.5, rx * tb, ry * 0.82), (h * 0.5, rx * tt, ry * 0.85)],
            segs=6,
            cap_bottom=True,
            cap_top=True,
            smooth=False,
            rot=rot,
            center=ctr,
        )
    # Subtle glowing lime chest rib vents
    for s in (-1, 1):
        for zi, yi in ((0.96, -0.28), (1.03, -0.30)):
            body.box(
                m_sac,
                center=(s * 0.13, yi, zi),
                size=(0.08, 0.025, 0.022),
                rot=(0.0, s * 0.35, -s * 0.25),
                bevel=0.0,
                smooth=False,
            )

    # --- Wide Armored Emerald Shoulder Carapace Pauldrons ---
    for s in (-1, 1):
        # Main broad dome pauldron (beveled sculpted hero armor)
        body.box(
            m_chitin,
            center=(s * 0.39, -0.06, 1.24),
            size=(0.28, 0.30, 0.20),
            rot=(-0.10, s * 0.42, -s * 0.16),
            taper_top=(0.76, 0.78),
            taper_bot=(1.06, 1.04),
            bevel=0.024,
            bevel_segs=1,
            smooth=False,
        )
        # Outer dark rim layered plate (faceted prism trim)
        body.poly_prism(
            m_chitin_dark,
            pts_2d=[(-0.10, -0.12), (0.09, -0.14), (0.12, 0.0), (0.09, 0.14), (-0.10, 0.12)],
            z0=-0.045,
            z1=0.045,
            center=(s * 0.45, -0.06, 1.17),
            rot=(-0.08, s * 0.55, -s * 0.14),
            smooth=False,
        )
        # Glowing acid-lime pore node on shoulder armor
        body.sphere(
            m_sac,
            center=(s * 0.44, -0.14, 1.24),
            radii=(0.032, 0.026, 0.032),
            u_segs=5,
            v_segs=3,
            smooth=True,
        )
        # Sharp upward-outward ivory shoulder spike
        body.crystal(
            m_bone,
            center=(s * 0.42, -0.04, 1.40),
            length=0.22,
            radius=0.044,
            rot=(0.14, s * 0.42, 0.0),
            sides=4,
            asym=0.72,
        )

    # --- Bulbous Dorsal Brood-Sac Dome (signature focal landmark!) ---
    # Compact dark chitin cradle backing shell so enlarged sacs bulge boldly outward
    body.sphere(
        m_chitin_dark,
        center=(0.0, 0.20, 1.35),
        radii=(0.35, 0.39, 0.31),
        rot=(-0.18, 0.0, 0.0),
        u_segs=8,
        v_segs=4,
        smooth=False,
    )

    # 9 enlarged plump glowing acid-lime egg sacs peeking boldly between the dark ribcage
    sacs = [
        # (center, radii, rot)
        ((0.0,   0.03, 1.66), (0.175, 0.170, 0.165), (0.0, 0.0, 0.0)),      # top-front crown
        ((-0.24, 0.07, 1.60), (0.185, 0.175, 0.175), (0.0, -0.25, 0.0)),    # upper right
        ((0.24,  0.07, 1.60), (0.185, 0.175, 0.175), (0.0,  0.25, 0.0)),    # upper left
        ((-0.35, 0.24, 1.43), (0.200, 0.185, 0.185), (0.0, -0.45, 0.0)),    # mid-side hero right
        ((0.35,  0.24, 1.43), (0.200, 0.185, 0.185), (0.0,  0.45, 0.0)),    # mid-side hero left
        ((0.0,   0.31, 1.63), (0.185, 0.190, 0.175), (0.25, 0.0, 0.0)),     # upper rear center
        ((-0.28, 0.44, 1.26), (0.175, 0.175, 0.170), (0.2, -0.35, 0.0)),    # lower rear right
        ((0.28,  0.44, 1.26), (0.175, 0.175, 0.170), (0.2,  0.35, 0.0)),    # lower rear left
        ((0.0,   0.50, 1.39), (0.185, 0.180, 0.180), (0.35, 0.0, 0.0)),     # rear center hero
    ]
    for ctr, rad, rot in sacs:
        body.sphere(m_sac, center=ctr, radii=rad, rot=rot, u_segs=8, v_segs=5, smooth=True)

    # Ribcage of thick curved emerald chitin straps hugging outside the enlarged brood sacs
    rib_arcs = [
        # Left/Right pairs arching from lower flank up toward central spine crest
        [(-0.37, 0.00, 1.25), (-0.42, 0.01, 1.48), (-0.27, 0.01, 1.72), (-0.05, 0.00, 1.80)],
        [(-0.42, 0.21, 1.19), (-0.49, 0.22, 1.45), (-0.31, 0.22, 1.73), (-0.05, 0.20, 1.84)],
        [(-0.37, 0.42, 1.10), (-0.42, 0.44, 1.36), (-0.24, 0.44, 1.62), (-0.05, 0.40, 1.72)],
    ]
    for pts_r in rib_arcs:
        pts_l = [(-p[0], p[1], p[2]) for p in pts_r]
        body.tube(m_chitin_dark, pts_r, [0.044, 0.046, 0.038, 0.030], segs=4, cap_ends=True, smooth=False)
        body.tube(m_chitin_dark, pts_l, [0.044, 0.046, 0.038, 0.030], segs=4, cap_ends=True, smooth=False)

    # Central dorsal spine ridge running over the dome with jagged backward-swept ivory bone spikes
    spine_pts = [
        (0.0, -0.14, 1.59),
        (0.0,  0.02, 1.80),
        (0.0,  0.22, 1.84),
        (0.0,  0.42, 1.70),
        (0.0,  0.62, 1.36),
    ]
    body.tube(m_chitin, spine_pts, [0.085, 0.078, 0.070, 0.056, 0.038], segs=5, cap_ends=True, smooth=False)

    dorsal_spikes = [
        ((0.0, -0.04, 1.86), 0.24, 0.042, 0.32),
        ((0.0,  0.12, 1.92), 0.28, 0.046, 0.42),
        ((0.0,  0.29, 1.88), 0.26, 0.042, 0.56),
        ((0.0,  0.45, 1.75), 0.24, 0.038, 0.72),
        ((0.0,  0.61, 1.48), 0.20, 0.034, 0.90),
    ]
    for ctr, ln, rad, rx in dorsal_spikes:
        body.crystal(m_bone, center=ctr, length=ln, radius=rad, rot=(rx, 0.0, 0.0), sides=4, asym=0.72)

    # --- Fierce Angular Head leaning forward (-Y) ---
    # Thick dark muscular neck connector
    body.tube(
        m_joint,
        [(0.0, -0.16, 1.24), (0.0, -0.34, 1.24), (0.0, -0.44, 1.18)],
        [0.16, 0.14, 0.12],
        segs=5,
        cap_ends=True,
        smooth=False,
    )

    # Core skull & recessed jaw cavity
    body.loft(
        m_joint,
        rings=[(-0.11, 0.085, 0.095), (0.11, 0.125, 0.120)],
        segs=6,
        cap_bottom=True,
        cap_top=True,
        smooth=False,
        rot=(-0.35, 0.0, 0.0),
        center=(0.0, -0.44, 1.17),
    )
    # Layered chevron emerald forehead / brow plates climbing toward the horn crown
    brow_plates = [
        ((0.0, -0.52, 1.25), (0.28, 0.16, 0.13), (-0.42, 0.0, 0.0), (0.62, 0.75), (0.95, 0.95)),
        ((0.0, -0.45, 1.38), (0.31, 0.20, 0.15), (-0.30, 0.0, 0.0), (0.85, 0.85), (0.88, 0.82)),
        ((0.0, -0.34, 1.50), (0.26, 0.22, 0.16), (-0.18, 0.0, 0.0), (0.92, 0.90), (0.72, 0.75)),
    ]
    for i, (ctr, sz, rot, tb, tt) in enumerate(brow_plates):
        body.box(
            m_chitin if i % 2 == 0 else m_chitin_dark,
            center=ctr,
            size=sz,
            rot=rot,
            taper_bot=tb,
            taper_top=tt,
            bevel=0.018,
            bevel_segs=1,
            smooth=False,
        )

    # Angular cheek crest plates
    for s in (-1, 1):
        body.poly_prism(
            m_chitin_dark,
            pts_2d=[(-0.04, -0.07), (0.05, -0.09), (0.06, 0.07), (-0.04, 0.08)],
            z0=-0.07,
            z1=0.07,
            center=(s * 0.16, -0.45, 1.23),
            rot=(-0.28, s * 0.25, -s * 0.32),
            smooth=False,
        )

    # Glowing acid-lime insectoid eyes (3 pairs nestled fiercely beneath the brow overhang)
    eye_offsets = [
        (0.068, -0.578, 1.215, (0.030, 0.022, 0.020)),  # inner primary pair
        (0.118, -0.558, 1.235, (0.024, 0.020, 0.017)),  # mid pair
        (0.156, -0.528, 1.258, (0.018, 0.016, 0.014)),  # outer tiny pair
    ]
    for s in (-1, 1):
        for ex, ey, ez, er in eye_offsets:
            body.sphere(m_sac, center=(s * ex, ey, ez), radii=er, u_segs=4, v_segs=3, smooth=True)

    # Sharp ivory pincer mandibles + inner fang tusks
    for s in (-1, 1):
        mandible_pts = [
            (s * 0.16, -0.45, 1.12),
            (s * 0.22, -0.54, 1.07),
            (s * 0.15, -0.60, 1.01),
            (s * 0.07, -0.58, 1.02),
        ]
        body.tube(m_bone, mandible_pts, [0.042, 0.034, 0.022, 0.008], segs=4, cap_ends=True, smooth=False)
        # Small upper inner fangs
        body.crystal(
            m_bone,
            center=(s * 0.06, -0.54, 1.11),
            length=0.10,
            radius=0.018,
            rot=(2.75, s * 0.15, 0.0),
            sides=4,
            asym=0.7,
        )
        # Sweeping lower jaw/cheek horn tusks fanned wider outward to clear eyes & mandibles
        cheek_horn = [
            (s * 0.20, -0.37, 1.18),
            (s * 0.37, -0.36, 1.15),
            (s * 0.45, -0.37, 1.04),
            (s * 0.38, -0.39, 0.95),
        ]
        body.tube(m_bone, cheek_horn, [0.050, 0.038, 0.024, 0.008], segs=4, cap_ends=True, smooth=False)

    # --- Dramatic Sweeping Crown of 6 Thick Curved Bleached-Ivory Bone Horns ---
    # Apex reaches ~2.15m at top of inner hero horns!
    horn_pairs = [
        # Pair 1: Thickened Inner Tall Hero Horns sweeping forward-up then curving upward-back
        (
            [
                (0.14, -0.38, 1.44),
                (0.20, -0.41, 1.70),
                (0.19, -0.32, 1.96),
                (0.20, -0.14, 2.15),
            ],
            [0.082, 0.064, 0.040, 0.009],
        ),
        # Pair 2: Mid Wide Sweeping Horns flaring outward-upward over the brow
        (
            [
                (0.19, -0.34, 1.38),
                (0.36, -0.30, 1.54),
                (0.47, -0.16, 1.74),
                (0.44,  0.02, 1.92),
            ],
            [0.062, 0.048, 0.028, 0.007],
        ),
        # Pair 3: Lower Temple Horns flaring wide outward-back
        (
            [
                (0.21, -0.38, 1.28),
                (0.38, -0.37, 1.36),
                (0.49, -0.22, 1.56),
            ],
            [0.050, 0.034, 0.007],
        ),
    ]
    for pts_l, rads in horn_pairs:
        pts_r = [(-p[0], p[1], p[2]) for p in pts_l]
        body.tube(m_bone, pts_l, rads, segs=5, cap_ends=True, smooth=False)
        body.tube(m_bone, pts_r, rads, segs=5, cap_ends=True, smooth=False)

    # Segmented sculpted bone ridge knuckle collars gripping the 2 primary sweeping crown horns
    primary_collars = [
        ((0.155, -0.388, 1.51), (0.175, -0.398, 1.56), 0.088),
        ((0.188, -0.402, 1.64), (0.198, -0.408, 1.69), 0.078),
        ((0.196, -0.375, 1.79), (0.194, -0.348, 1.84), 0.064),
    ]
    for s in (-1, 1):
        for p_lo, p_hi, cr in primary_collars:
            pm = (
                s * (p_lo[0] + p_hi[0]) * 0.5,
                (p_lo[1] + p_hi[1]) * 0.5,
                (p_lo[2] + p_hi[2]) * 0.5,
            )
            a = (s * p_lo[0], p_lo[1], p_lo[2])
            b = (s * p_hi[0], p_hi[1], p_hi[2])
            body.tube(m_bone, [a, pm, b], [cr * 0.88, cr * 1.18, cr * 0.90], segs=6, cap_ends=True, smooth=False)

    # Small jagged spur knots along the inner hero horns for organic bone silhouette
    for s in (-1, 1):
        body.crystal(
            m_bone,
            center=(s * 0.27, -0.39, 1.72),
            length=0.18,
            radius=0.030,
            rot=(-0.15, s * 0.72, 0.0),
            sides=4,
            asym=0.72,
        )

    body_obj = body.finalize()

    # =========================================================================
    # 2) MESH_WEAPON_FRENZY — Twin Massive Forward-Curving Ivory Bone Scythes
    # =========================================================================
    wpn = MultiMatMeshBuilder(f"Mesh_Weapon_{key}", col_general, parent=root)

    # Slightly asymmetric heroic fighting pose so dual scythes read boldly from 55° top-down
    arm_configs = [
        # Character RIGHT (-X): angled outward-forward, menacing wide slash poise
        dict(
            side=-1,
            shoulder=(-0.42, -0.08, 1.12),
            elbow=(-0.60, -0.14, 0.94),
            forearm=(-0.66, -0.34, 0.95),
            wrist=(-0.66, -0.44, 0.96),
            blade_pitch=0.05,
            blade_yaw=-0.34,
            blade_roll=-0.12,
            blade_scale=0.92,
        ),
        # Character LEFT (+X): thrusting straight forward closer to centerline
        dict(
            side=1,
            shoulder=(0.42, -0.08, 1.12),
            elbow=(0.56, -0.18, 0.92),
            forearm=(0.50, -0.38, 0.93),
            wrist=(0.48, -0.48, 0.94),
            blade_pitch=0.10,
            blade_yaw=-0.08,
            blade_roll=0.08,
            blade_scale=0.90,
        ),
    ]
    for cfg in arm_configs:
        s = cfg["side"]
        # Muscular emerald upper arm
        wpn.sphere(m_joint, center=cfg["shoulder"], radii=(0.082, 0.082, 0.082), u_segs=5, v_segs=3, smooth=False)
        wpn.tube(
            m_chitin,
            [cfg["shoulder"], cfg["elbow"]],
            [0.086, 0.070],
            segs=5,
            cap_ends=True,
            smooth=False,
        )
        # Elbow spike & dark hinge joint
        wpn.sphere(m_joint, center=cfg["elbow"], radii=(0.068, 0.068, 0.064), u_segs=5, v_segs=3, smooth=False)
        wpn.crystal(
            m_bone,
            center=(cfg["elbow"][0] + s * 0.04, cfg["elbow"][1] + 0.06, cfg["elbow"][2] - 0.02),
            length=0.18,
            radius=0.032,
            rot=(1.15, s * 0.45, 0.0),
            sides=4,
            asym=0.72,
        )
        # Chunky armored emerald forearm sweeping forward (-Y)
        wpn.tube(
            m_chitin,
            [cfg["elbow"], cfg["forearm"], cfg["wrist"]],
            [0.074, 0.090, 0.066],
            segs=5,
            cap_ends=True,
            smooth=False,
        )
        # Glowing acid-lime forearm bio-node (iconic concept detail!)
        mid_fa = (
            (cfg["elbow"][0] + cfg["forearm"][0]) * 0.5 + s * 0.04,
            (cfg["elbow"][1] + cfg["forearm"][1]) * 0.5 - 0.02,
            (cfg["elbow"][2] + cfg["forearm"][2]) * 0.5 + 0.06,
        )
        wpn.sphere(m_sac, center=mid_fa, radii=(0.034, 0.042, 0.026), u_segs=5, v_segs=3, smooth=True)
        # Dark organic wrist socket
        wpn.sphere(m_joint, center=cfg["wrist"], radii=(0.072, 0.072, 0.068), u_segs=5, v_segs=3, smooth=False)

        # Segmented sculpted ivory bone knuckle collars wrapping the scythe forelimb base
        fa, wr = cfg["forearm"], cfg["wrist"]
        col1_a = (fa[0] * 0.45 + wr[0] * 0.55, fa[1] * 0.45 + wr[1] * 0.55, fa[2] * 0.45 + wr[2] * 0.55)
        col1_b = (fa[0] * 0.10 + wr[0] * 0.90, fa[1] * 0.10 + wr[1] * 0.90, fa[2] * 0.10 + wr[2] * 0.90)
        col1_m = ((col1_a[0] + col1_b[0]) * 0.5, (col1_a[1] + col1_b[1]) * 0.5, (col1_a[2] + col1_b[2]) * 0.5)
        wpn.tube(m_bone, [col1_a, col1_m, col1_b], [0.074, 0.098, 0.082], segs=6, cap_ends=True, smooth=False)

        # Secondary outer flared bone wrist guard flange
        wr_flange_a = (wr[0], wr[1] + 0.02, wr[2] + 0.01)
        wr_flange_b = (wr[0] + s * 0.01, wr[1] - 0.06, wr[2] + 0.02)
        wr_flange_m = ((wr_flange_a[0] + wr_flange_b[0]) * 0.5, (wr_flange_a[1] + wr_flange_b[1]) * 0.5, (wr_flange_a[2] + wr_flange_b[2]) * 0.5)
        wpn.tube(m_bone, [wr_flange_a, wr_flange_m, wr_flange_b], [0.078, 0.108, 0.086], segs=6, cap_ends=True, smooth=False)

        # Massive jagged ivory bone scythe blade (lowest tip stays cleanly above Z=0.25m!)
        _add_curved_scythe_blade(
            wpn,
            m_bone,
            origin=cfg["wrist"],
            side=s,
            pitch=cfg["blade_pitch"],
            yaw=cfg["blade_yaw"],
            roll=cfg["blade_roll"],
            scale=cfg["blade_scale"],
        )
        # Secondary serrated rear spur blade projecting back/up from the scythe knuckle
        wpn.crystal(
            m_bone,
            center=(cfg["wrist"][0] + s * 0.04, cfg["wrist"][1] + 0.08, cfg["wrist"][2] + 0.13),
            length=0.28,
            radius=0.045,
            rot=(0.45, s * 0.25, 0.0),
            sides=4,
            asym=0.72,
        )
        # Small dorsal knuckle ridge tooth framing the upper blade collar
        wpn.crystal(
            m_bone,
            center=(cfg["wrist"][0] + s * 0.02, cfg["wrist"][1] - 0.06, cfg["wrist"][2] + 0.11),
            length=0.17,
            radius=0.036,
            rot=(-0.38, s * 0.20, 0.0),
            sides=4,
            asym=0.72,
        )

    wpn_obj = wpn.finalize()

    # =========================================================================
    # 3) RANK1_UPGRADE_FRENZY — Thickened Outer Ivory Bone Crest Plates
    # =========================================================================
    r1 = MultiMatMeshBuilder(f"Rank1_Upgrade_{key}", col_general, parent=root)
    for s in (-1, 1):
        # Broad flared ivory crest blade framing the outer mid-horns
        r1.poly_prism(
            m_bone,
            pts_2d=[(-0.04, -0.07), (0.045, -0.08), (0.055, 0.06), (0.01, 0.12), (-0.045, 0.05)],
            z0=-0.14,
            z1=0.14,
            center=(s * 0.36, -0.34, 1.56),
            rot=(-0.18, s * 0.52, -s * 0.28),
            smooth=False,
        )
        # Thickened reinforced brow-crown flange arching across temples
        r1.crystal(
            m_bone,
            center=(s * 0.22, -0.44, 1.49),
            length=0.22,
            radius=0.055,
            rot=(-0.34, s * 0.34, -s * 0.20),
            sides=4,
            asym=0.68,
        )
        # Extra cheek bone flange spike fanned outward to keep eyes & mandibles clear
        r1.crystal(
            m_bone,
            center=(s * 0.39, -0.36, 1.24),
            length=0.23,
            radius=0.036,
            rot=(-0.14, s * 1.08, s * 0.18),
            sides=4,
            asym=0.74,
        )
    r1.finalize()

    # =========================================================================
    # 4) RANK2_UPGRADE_FRENZY — Twin Extended Curved Shoulder Spines & Bright Spores
    # =========================================================================
    r2 = MultiMatMeshBuilder(f"Rank2_Upgrade_{key}", col_general, parent=root)
    for s in (-1, 1):
        # Dramatic extended curved ivory bone shoulder spines arching high upward/backward
        sp_pts = [
            (s * 0.45, -0.02, 1.32),
            (s * 0.58,  0.04, 1.50),
            (s * 0.62,  0.14, 1.72),
            (s * 0.54,  0.24, 1.92),
        ]
        r2.tube(m_bone, sp_pts, [0.068, 0.052, 0.034, 0.008], segs=5, cap_ends=True, smooth=False)
        # Secondary smaller outer shoulder fang spine
        sp2_pts = [
            (s * 0.49, -0.10, 1.24),
            (s * 0.64, -0.12, 1.34),
            (s * 0.70, -0.04, 1.50),
        ]
        r2.tube(m_bone, sp2_pts, [0.048, 0.032, 0.008], segs=4, cap_ends=True, smooth=False)

        # Brighter glowing spore nodes framing shoulders & dorsal crest
        r2.sphere(
            m_sac_bright,
            center=(s * 0.48, -0.04, 1.35),
            radii=(0.046, 0.046, 0.044),
            u_segs=5,
            v_segs=3,
            smooth=True,
        )
        r2.sphere(
            m_sac_bright,
            center=(s * 0.18, 0.16, 1.81),
            radii=(0.052, 0.050, 0.048),
            u_segs=5,
            v_segs=3,
            smooth=True,
        )

    # Crown bright spore cluster nestled high on dorsal ridge
    r2.sphere(
        m_sac_bright,
        center=(0.0, 0.04, 1.84),
        radii=(0.064, 0.060, 0.056),
        u_segs=6,
        v_segs=4,
        smooth=True,
    )
    r2.sphere(
        m_sac_bright,
        center=(0.0, 0.36, 1.75),
        radii=(0.056, 0.054, 0.050),
        u_segs=6,
        v_segs=4,
        smooth=True,
    )
    r2.finalize()

    # =========================================================================
    # 5) OPTIONAL SHOWCASE PLINTH
    # =========================================================================
    plinth = None
    if include_plinth:
        plinth = add_showcase_plinth(
            col_plinths,
            key=key,
            offset_x=offset_x,
            radius=1.12,
            pattern="frenzy_cracks",
            stone_mat=m_plinth,
            trim_mat=m_chitin_dark,
            emissive_mat=m_sac,
        )

    return {"key": key, "root": root, "anim_parts": {}, "plinth": plinth}
