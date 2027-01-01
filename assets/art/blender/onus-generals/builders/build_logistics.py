"""Standalone bmesh sculptor for The Quartermaster ('logistics').

Coordinate convention:
- Local space centered at (0, 0, 0), facing -Y (front prow), +Z (up).
- Character's RIGHT is -X; character's LEFT is +X.
- Hovering cleanly above Z = 0.0 (belly thruster pods bottom at Z = 0.36m).
- Hierarchy under General_Root_logistics:
    Mesh_Body_logistics
    Mesh_Weapon_logistics
    Rank1_Upgrade_logistics
    Rank2_Upgrade_logistics
    Aura_Anchor_logistics (via kit.create_general_rig)
"""

import math
from mathutils import Vector, Euler

from kit import (
    MultiMatMeshBuilder,
    make_mat,
    create_general_rig,
    add_showcase_plinth,
)


def _add_thick_ribbon(bm, mat_idx, grid, thickness=0.024, smooth=True):
    """Build a watertight thick double-sided surface from a rows x cols 3D point grid."""
    rows = len(grid)
    cols = len(grid[0])
    pts = [[Vector(p) for p in row] for row in grid]

    norms = [[Vector((0.0, 0.0, 1.0)) for _ in range(cols)] for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            c0 = max(0, c - 1)
            c1 = min(cols - 1, c + 1)
            r0 = max(0, r - 1)
            r1 = min(rows - 1, r + 1)
            du = pts[r][c1] - pts[r][c0]
            dv = pts[r1][c] - pts[r0][c]
            n = du.cross(dv)
            if n.length < 1e-6:
                n = Vector((0.0, 0.0, 1.0))
            else:
                n.normalize()
            norms[r][c] = n

    half_t = thickness * 0.5
    front = []
    back = []
    for r in range(rows):
        fr = []
        bk = []
        for c in range(cols):
            p = pts[r][c]
            n = norms[r][c] * half_t
            fr.append(bm.verts.new(p + n))
            bk.append(bm.verts.new(p - n))
        front.append(fr)
        back.append(bk)

    faces = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            faces.append(bm.faces.new((front[r][c], front[r][c + 1], front[r + 1][c + 1], front[r + 1][c])))
            faces.append(bm.faces.new((back[r][c], back[r + 1][c], back[r + 1][c + 1], back[r][c + 1])))

    for c in range(cols - 1):
        faces.append(bm.faces.new((front[0][c], back[0][c], back[0][c + 1], front[0][c + 1])))
        faces.append(bm.faces.new((front[rows - 1][c], front[rows - 1][c + 1], back[rows - 1][c + 1], back[rows - 1][c])))
    for r in range(rows - 1):
        faces.append(bm.faces.new((front[r][0], front[r + 1][0], back[r + 1][0], back[r][0])))
        faces.append(bm.faces.new((front[r][cols - 1], back[r][cols - 1], back[r + 1][cols - 1], front[r + 1][cols - 1])))

    for f in faces:
        f.material_index = mat_idx
        f.smooth = smooth


def _add_chamfered_prism(builder, mat, pts_2d, z0, z1, inset=0.92, cap_h=0.025, smooth=False):
    """Low-poly chamfered prism (far leaner than kit's segments=2 bevel while staying crisp)."""
    cx = sum(p[0] for p in pts_2d) / len(pts_2d)
    cy = sum(p[1] for p in pts_2d) / len(pts_2d)
    n = len(pts_2d)
    bm = builder.bm
    mat_idx = builder.mat_idx(mat)

    def ring_at(z, scale):
        return [bm.verts.new((cx + (x - cx) * scale, cy + (y - cy) * scale, z)) for (x, y) in pts_2d]

    h = z1 - z0
    ch = min(cap_h, h * 0.28)
    r0 = ring_at(z0, inset)
    r1 = ring_at(z0 + ch, 1.0)
    r2 = ring_at(z1, inset)

    faces = [bm.faces.new(list(reversed(r0))), bm.faces.new(r2)]
    for ra, rb in ((r0, r1), (r1, r2)):
        for i in range(n):
            ni = (i + 1) % n
            faces.append(bm.faces.new((ra[i], ra[ni], rb[ni], rb[i])))
    for f in faces:
        f.material_index = mat_idx
        f.smooth = smooth


def _add_swallowtail_pennant(builder, blue_mat, gold_mat, attach_x, attach_y, z_bot, z_top, length=0.64, side_wave=0.07, thickness=0.022):
    """Curved double-sided swallowtail merchant guild pennant streaming aft (+Y) with gold trim."""
    cols = 5
    rows = 3  # bottom, mid (notch apex), top
    notch_depth = length * 0.28

    grid = []
    for r in range(rows):
        v = r / (rows - 1)
        row_pts = []
        for c in range(cols):
            u = c / (cols - 1)
            tip_len = length - (notch_depth if r == 1 else 0.0)
            y = attach_y + u * tip_len
            x = attach_x + math.sin(u * math.pi * 1.45) * side_wave * (0.35 + 0.65 * u)
            height_scale = 1.0 - 0.14 * u
            z_center = 0.5 * (z_bot + z_top) + math.sin(u * math.pi * 1.3) * 0.032 * u
            half_h = 0.5 * (z_top - z_bot) * height_scale
            z = z_center + (v - 0.5) * 2.0 * half_h
            row_pts.append((x, y, z))
        grid.append(row_pts)

    _add_thick_ribbon(builder.bm, builder.mat_idx(blue_mat), grid, thickness=thickness, smooth=True)

    # Bold raised gold border trim tubes along top, bottom, hoist edge, and swallowtail V-notch
    top_pts = grid[2]
    bot_pts = grid[0]
    hoist_pts = [grid[0][0], grid[2][0]]
    notch_pts = [grid[0][-1], grid[1][-1], grid[2][-1]]
    builder.tube(gold_mat, top_pts, [0.021] * len(top_pts), segs=4, cap_ends=True, smooth=False)
    builder.tube(gold_mat, bot_pts, [0.021] * len(bot_pts), segs=4, cap_ends=True, smooth=False)
    builder.tube(gold_mat, hoist_pts, [0.019, 0.019], segs=4, cap_ends=True, smooth=False)
    builder.tube(gold_mat, notch_pts, [0.019, 0.017, 0.019], segs=4, cap_ends=True, smooth=False)

    # Embroidered heraldic gold diamond medallion proud on both faces of the banner
    mc = Vector(grid[1][2])
    du = Vector(grid[1][3]) - Vector(grid[1][1])
    dv = Vector(grid[2][2]) - Vector(grid[0][2])
    nrm = du.cross(dv)
    if nrm.length > 1e-6:
        nrm.normalize()
    else:
        nrm = Vector((1.0, 0.0, 0.0))
    # Slight double-sided diamond crystal badge centered cleanly through the ribbon
    yaw = math.atan2(du.y, du.x) - math.pi * 0.5
    builder.crystal(
        gold_mat,
        center=tuple(mc + nrm * 0.010),
        length=0.145,
        radius=0.056,
        rot=(0.0, 0.0, yaw),
        sides=4,
        asym=0.5,
    )
    builder.crystal(
        gold_mat,
        center=tuple(mc - nrm * 0.010),
        length=0.145,
        radius=0.056,
        rot=(0.0, 0.0, yaw),
        sides=4,
        asym=0.5,
    )
    # Thin horizontal mid-gold embroidered trim stripe toward swallowtail notch
    mid_stripe = [grid[1][0], grid[1][1], grid[1][2]]
    builder.tube(gold_mat, mid_stripe, [0.011, 0.010, 0.009], segs=4, cap_ends=True, smooth=False)


def _add_billowing_cape(builder, blue_mat, gold_mat):
    """Sweeping royal-blue officer cape tucked close to shoulders, billowing aft (+Y) with gentle -X wind drift."""
    rows = 4
    cols = 4
    grid = []
    for r in range(rows):
        v = r / (rows - 1)
        row_pts = []
        # Narrow tucked top behind shoulders/pauldrons, graceful controlled flare toward trailing hem
        width = 0.165 + 0.175 * (v ** 0.90)
        # Sweep naturally aft (+Y) with slight -X drift matching the pennants' wind direction
        drift_x = -0.19 * (v ** 1.20)
        y_base = 0.27 + 0.67 * (v ** 0.85)
        z_base = 1.67 - 0.54 * v + 0.065 * math.sin(v * math.pi * 1.35)
        for c in range(cols):
            u = (c / (cols - 1)) * 2.0 - 1.0
            x = drift_x + u * width
            # Subtle curved wrap around the shoulders at top (v=0), billowing wind folds aft (v=1)
            shoulder_cup = -0.045 * (1.0 - v) * (u * u)
            fold_y = shoulder_cup + 0.048 * (1.0 - u * u) * v + 0.026 * math.sin(u * math.pi * 1.5) * v
            fold_z = -0.045 * abs(u) * v + 0.036 * math.cos(u * math.pi) * v
            row_pts.append((x, y_base + fold_y, z_base + fold_z))
        grid.append(row_pts)

    _add_thick_ribbon(builder.bm, builder.mat_idx(blue_mat), grid, thickness=0.024, smooth=True)

    # Gold border hem strips along trailing edge and side edges
    builder.tube(gold_mat, grid[-1], [0.017] * cols, segs=4, cap_ends=True, smooth=False)
    builder.tube(gold_mat, [row[0] for row in grid], [0.013, 0.014, 0.016, 0.017], segs=4, cap_ends=True, smooth=False)
    builder.tube(gold_mat, [row[-1] for row in grid], [0.013, 0.014, 0.016, 0.017], segs=4, cap_ends=True, smooth=False)


def _build_chariot_hull(b, m_steel, m_gold, m_leather, m_cyan):
    """Build sleek winged mechanical hover-chariot hull hovering cleanly above Z=0.0."""
    # --- 1. Lower hull belly & steel keel (Z = 0.44..0.66) ---
    belly_pts = [
        (0.0, -0.96),
        (0.24, -0.72),
        (0.36, -0.25),
        (0.36, 0.62),
        (0.26, 0.78),
        (-0.26, 0.78),
        (-0.36, 0.62),
        (-0.36, -0.25),
        (-0.24, -0.72),
    ]
    _add_chamfered_prism(b, m_steel, belly_pts, 0.44, 0.66, inset=0.90, cap_h=0.04, smooth=False)

    # Glowing cyan under-hull anti-grav strips + central gold keel spine
    for sx in (-1.0, 1.0):
        b.box(m_cyan, center=(sx * 0.12, -0.02, 0.435), size=(0.055, 0.48, 0.022), bevel=0.0, smooth=False)
    b.box(m_gold, center=(0.0, -0.05, 0.435), size=(0.075, 0.88, 0.028), bevel=0.0, smooth=False)

    # --- 2. Forward armored prow, sloped hood & gold beak ram ---
    prow_pts = [
        (0.0, -1.00),
        (0.23, -0.74),
        (0.39, -0.22),
        (0.37, -0.10),
        (-0.37, -0.10),
        (-0.39, -0.22),
        (-0.23, -0.74),
    ]
    _add_chamfered_prism(b, m_steel, prow_pts, 0.62, 0.82, inset=0.92, cap_h=0.032, smooth=False)

    # Sloped upper steel cowling hood angled gracefully DOWN toward prow (-Y)
    b.box(
        m_steel,
        center=(0.0, -0.49, 0.85),
        size=(0.56, 0.66, 0.18),
        rot=(0.28, 0.0, 0.0),
        taper_top=(0.76, 0.82),
        taper_bot=(1.02, 1.0),
        bevel=0.022,
        bevel_segs=1,
        smooth=False,
    )

    # Raised guild-gold hood crest / vent fairing right in front of cockpit
    b.box(
        m_gold,
        center=(0.0, -0.34, 0.96),
        size=(0.24, 0.24, 0.11),
        rot=(0.25, 0.0, 0.0),
        taper_top=(0.68, 0.62),
        taper_bot=(1.0, 1.0),
        bevel=0.0,
        smooth=False,
    )
    b.box(m_steel, center=(0.0, -0.35, 0.99), size=(0.14, 0.10, 0.04), rot=(0.25, 0.0, 0.0), bevel=0.0, smooth=False)

    # Thick guild-gold bow ram / armored beak plate pointing -Y
    bow_pts = [
        (0.0, -1.09),
        (0.18, -0.84),
        (0.28, -0.60),
        (0.21, -0.58),
        (0.0, -0.82),
        (-0.21, -0.58),
        (-0.28, -0.60),
        (-0.18, -0.84),
    ]
    _add_chamfered_prism(b, m_gold, bow_pts, 0.45, 0.72, inset=0.92, cap_h=0.032, smooth=False)

    # Center raised gold prow ridge climbing smoothly up from nose toward hood
    b.box(
        m_gold,
        center=(0.0, -0.84, 0.69),
        size=(0.11, 0.42, 0.13),
        rot=(0.48, 0.0, 0.0),
        taper_top=(0.55, 0.90),
        taper_bot=(1.12, 1.0),
        bevel=0.0,
        smooth=False,
    )

    # Brass hull rivet strips along upper hood cheek seams & lower gold bow rub-rail
    for sx in (-1.0, 1.0):
        # Lower bow armor rivets
        for ry, rz in ((-0.88, 0.56), (-0.74, 0.56), (-0.60, 0.56), (-0.42, 0.56)):
            rx = sx * (0.19 + (ry + 0.88) * 0.30)
            b.box(m_gold, center=(rx, ry, rz), size=(0.032, 0.030, 0.030), rot=(0.0, 0.0, sx * -0.26), bevel=0.0, smooth=False)
        # Upper hood cheek seam rivets
        for ry, rz in ((-0.68, 0.82), (-0.52, 0.87), (-0.36, 0.91)):
            rx = sx * (0.17 + (ry + 0.68) * 0.18)
            b.box(m_gold, center=(rx, ry, rz), size=(0.028, 0.028, 0.024), rot=(0.28, 0.0, 0.0), bevel=0.0, smooth=False)

    # Lower hull gold rub-rail trim + crisp open-framed louvered side intake fins
    for sx in (-1.0, 1.0):
        yaw = sx * -0.28
        b.box(m_gold, center=(sx * 0.30, -0.50, 0.56), size=(0.09, 0.60, 0.075), rot=(0.0, 0.0, sx * -0.26), bevel=0.0, smooth=False)
        # Recessed dark leather intake cavity backing
        b.box(
            m_leather,
            center=(sx * 0.320, -0.56, 0.705),
            size=(0.055, 0.25, 0.125),
            rot=(0.0, sx * 0.14, yaw),
            bevel=0.0,
            smooth=False,
        )
        # Crisp gold top & bottom intake frame rails
        b.box(m_gold, center=(sx * 0.332, -0.56, 0.778), size=(0.072, 0.285, 0.032), rot=(0.0, sx * 0.14, yaw), bevel=0.0, smooth=False)
        b.box(m_gold, center=(sx * 0.312, -0.56, 0.632), size=(0.072, 0.285, 0.032), rot=(0.0, sx * 0.14, yaw), bevel=0.0, smooth=False)
        # 4 proud angled intake louver fins
        for i in range(4):
            off = -0.088 + i * 0.058
            vx = sx * (0.342 - off * 0.26)
            vy = -0.56 + off * 0.96
            b.box(m_steel, center=(vx, vy, 0.705), size=(0.048, 0.018, 0.118), rot=(0.0, sx * 0.14, yaw + sx * 0.18), bevel=0.0, smooth=False)
        # Secondary upper rear cooling gill fins behind main intake (matching concept art!)
        for g in range(2):
            b.box(m_leather, center=(sx * 0.378, -0.28, 0.76 + g * 0.042), size=(0.036, 0.095, 0.020), rot=(0.0, sx * 0.10, sx * -0.14), bevel=0.0, smooth=False)

    # --- 3. Recessed cockpit deck, side gunwales, backrest & leather roll bar ---
    b.box(m_steel, center=(0.0, 0.24, 0.64), size=(0.62, 0.84, 0.08), bevel=0.0, smooth=False)

    for sx in (-1.0, 1.0):
        b.box(m_steel, center=(sx * 0.36, 0.26, 0.76), size=(0.095, 0.92, 0.24), bevel=0.0, smooth=False)
        b.box(m_gold, center=(sx * 0.37, 0.28, 0.89), size=(0.11, 0.90, 0.055), bevel=0.0, smooth=False)
        b.box(
            m_gold,
            center=(sx * 0.36, 0.72, 0.84),
            size=(0.125, 0.20, 0.30),
            taper_top=(0.9, 0.85),
            bevel=0.0,
            smooth=False,
        )
        # Leather side cushions
        b.box(m_leather, center=(sx * 0.28, 0.32, 0.81), size=(0.06, 0.56, 0.14), bevel=0.0, smooth=False)

    # Aft engine block & stern transom
    b.box(
        m_steel,
        center=(0.0, 0.71, 0.74),
        size=(0.68, 0.22, 0.34),
        taper_top=(0.94, 0.88),
        bevel=0.0,
        smooth=False,
    )
    b.box(m_gold, center=(0.0, 0.73, 0.93), size=(0.74, 0.18, 0.065), bevel=0.0, smooth=False)

    # Padded brown leather cockpit seat backrest
    b.box(
        m_leather,
        center=(0.0, 0.57, 0.89),
        size=(0.54, 0.12, 0.28),
        rot=(-0.18, 0.0, 0.0),
        taper_top=(0.92, 0.82),
        bevel=0.022,
        bevel_segs=1,
        smooth=True,
    )

    # Curved steel cockpit front roll/grab bar with brown leather console grip sleeve
    bar_pts = [
        (-0.27, -0.20, 0.88),
        (-0.23, -0.18, 1.09),
        (-0.14, -0.16, 1.15),
        (0.14, -0.16, 1.15),
        (0.23, -0.18, 1.09),
        (0.27, -0.20, 0.88),
    ]
    b.tube(m_steel, bar_pts, [0.022] * len(bar_pts), segs=5, cap_ends=True, smooth=True)
    b.tube(m_leather, [(-0.13, -0.16, 1.15), (0.13, -0.16, 1.15)], [0.032, 0.032], segs=5, cap_ends=True, smooth=True)

    # Cockpit brass control dial & throttle console facing officer (+Y)
    b.box(m_gold, center=(0.0, -0.20, 0.96), size=(0.24, 0.11, 0.075), rot=(-0.48, 0.0, 0.0), bevel=0.0, smooth=False)
    b.cyl(m_gold, center=(-0.045, -0.16, 0.995), r_bot=0.040, r_top=0.040, depth=0.022, rot=(1.08, 0.0, 0.0), segs=6, smooth=False)
    b.cyl(m_cyan, center=(-0.045, -0.151, 1.000), r_bot=0.030, r_top=0.030, depth=0.014, rot=(1.08, 0.0, 0.0), segs=6, smooth=True)
    # Brass & leather throttle lever on console right (+X)
    b.box(m_gold, center=(0.068, -0.165, 1.015), size=(0.018, 0.018, 0.075), rot=(-0.38, 0.0, 0.0), bevel=0.0, smooth=False)
    b.box(m_leather, center=(0.068, -0.148, 1.052), size=(0.046, 0.024, 0.024), rot=(-0.38, 0.0, 0.0), bevel=0.0, smooth=False)

    # --- 4. Twin swept beveled stub wings (wingspan ~1.84m -> X = ±0.92) ---
    for sx in (-1.0, 1.0):
        # Structural wing root fairing
        b.box(m_steel, center=(sx * 0.42, 0.18, 0.67), size=(0.18, 0.52, 0.14), taper_top=(0.86, 0.90), bevel=0.0, smooth=False)
        # Main swept steel airfoil wing slab
        wing_pts = [(sx * 0.38, -0.06), (sx * 0.89, 0.15), (sx * 0.89, 0.38), (sx * 0.38, 0.44)]
        if sx < 0:
            wing_pts.reverse()
        b.poly_prism(m_steel, wing_pts, 0.65, 0.725, bevel=0.0, smooth=False)

        # Thick guild-gold leading edge armor
        lead_pts = [(sx * 0.38, -0.105), (sx * 0.91, 0.115), (sx * 0.89, 0.185), (sx * 0.38, -0.015)]
        if sx < 0:
            lead_pts.reverse()
        b.poly_prism(m_gold, lead_pts, 0.642, 0.735, bevel=0.0, smooth=False)

        # Gold trailing edge trim strip
        trail_pts = [(sx * 0.39, 0.405), (sx * 0.89, 0.35), (sx * 0.89, 0.405), (sx * 0.39, 0.46)]
        if sx < 0:
            trail_pts.reverse()
        b.poly_prism(m_gold, trail_pts, 0.652, 0.720, bevel=0.0, smooth=False)

        # Chunky beveled gold wingtip cap/end-plate (reaches X = ±0.93)
        b.box(
            m_gold,
            center=(sx * 0.90, 0.27, 0.69),
            size=(0.062, 0.34, 0.095),
            taper_top=(0.80, 0.84),
            taper_bot=(0.80, 0.84),
            bevel=0.0,
            smooth=False,
        )

    # --- 5. Glowing cyan undercarriage hover pods (lowest Z ≈ 0.36m) ---
    for sx in (-1.0, 1.0):
        # Forward belly hover pod
        pod_x, pod_y, pod_z = sx * 0.255, -0.44, 0.445
        b.cyl(m_steel, center=(pod_x, pod_y + 0.05, pod_z), r_bot=0.086, r_top=0.082, depth=0.22, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=True)
        b.cyl(m_gold, center=(pod_x, pod_y - 0.055, pod_z), r_bot=0.085, r_top=0.080, depth=0.042, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=False)
        b.cyl(m_cyan, center=(pod_x, pod_y - 0.072, pod_z), r_bot=0.066, r_top=0.066, depth=0.022, rot=(math.pi * 0.5, 0.0, 0.0), segs=6, smooth=True)

        # Aft underwing thruster pod
        ap_x, ap_y, ap_z = sx * 0.46, 0.28, 0.53
        b.cyl(m_steel, center=(ap_x, ap_y - 0.03, ap_z), r_bot=0.072, r_top=0.078, depth=0.26, rot=(math.pi * 0.5 - 0.08, 0.0, 0.0), segs=6, smooth=True)
        b.cyl(m_gold, center=(ap_x, ap_y + 0.09, ap_z - 0.01), r_bot=0.080, r_top=0.072, depth=0.045, rot=(math.pi * 0.5 - 0.08, 0.0, 0.0), segs=6, smooth=False)
        b.cyl(m_cyan, center=(ap_x, ap_y + 0.115, ap_z - 0.012), r_bot=0.058, r_top=0.058, depth=0.022, rot=(math.pi * 0.5 - 0.08, 0.0, 0.0), segs=6, smooth=True)

    # --- 6. Twin aft rear turbine exhaust nacelles (cyan glowing rings facing +Y) ---
    for sx in (-1.0, 1.0):
        tx, tz = sx * 0.22, 0.67
        b.cyl(m_steel, center=(tx, 0.87, tz), r_bot=0.112, r_top=0.122, depth=0.30, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=True)
        b.cyl(m_gold, center=(tx, 0.80, tz), r_bot=0.126, r_top=0.126, depth=0.045, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=False)
        b.cyl(m_gold, center=(tx, 0.99, tz), r_bot=0.120, r_top=0.106, depth=0.065, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=False)
        b.cyl(m_cyan, center=(tx, 1.028, tz), r_bot=0.084, r_top=0.084, depth=0.028, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=True)
        b.ring(m_cyan, center=(tx, 1.036, tz), major_r=0.072, minor_r=0.018, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, profile_segs=3, smooth=False)


def _build_officer(b, m_blue, m_gold, m_steel, m_leather, m_skin):
    """Build standing armored sapphire-blue & guild-gold Officer inside cockpit (Z = 0.68..2.10m)."""
    hip_y = 0.16

    # --- 1. Legs & Armored Greaves planted on cockpit floor Z = 0.68 ---
    leg_defs = [
        (-1.0, -0.155, 0.09, -0.06),  # RIGHT leg (-X)
        (1.0, 0.155, 0.21, 0.08),     # LEFT leg (+X)
    ]
    for sx, lx, ly, pitch in leg_defs:
        b.box(m_leather, center=(lx, ly - 0.02, 0.72), size=(0.11, 0.20, 0.085), bevel=0.0, smooth=False)
        b.cyl(m_steel, center=(lx, ly + 0.01, 0.89), r_bot=0.062, r_top=0.072, depth=0.31, rot=(pitch, sx * -0.05, 0.0), segs=7, smooth=True)
        b.box(m_gold, center=(lx, ly - 0.052, 1.03), size=(0.086, 0.055, 0.088), bevel=0.0, smooth=False)
        b.cyl(m_steel, center=(lx * 0.88, 0.5 * (ly + hip_y), 1.16), r_bot=0.074, r_top=0.088, depth=0.25, rot=(pitch * 0.5, sx * -0.10, 0.0), segs=7, smooth=True)

    # --- 2. Flared Royal-Blue Longcoat Skirt, Front Tabard & Belt ---
    b.cyl(m_blue, center=(0.0, hip_y, 1.28), r_bot=0.17, r_top=0.15, depth=0.18, segs=8, smooth=True)
    for sx in (-1.0, 1.0):
        b.box(
            m_blue,
            center=(sx * 0.19, hip_y + 0.03, 1.12),
            size=(0.11, 0.28, 0.34),
            rot=(0.06, sx * -0.22, sx * 0.12),
            taper_top=(0.82, 0.84),
            taper_bot=(1.15, 1.10),
            bevel=0.0,
            smooth=False,
        )
        b.box(
            m_gold,
            center=(sx * 0.225, hip_y + 0.04, 0.96),
            size=(0.04, 0.30, 0.045),
            rot=(0.06, sx * -0.22, sx * 0.12),
            bevel=0.0,
            smooth=False,
        )
    # Back coat tail panel
    b.box(
        m_blue,
        center=(0.0, hip_y + 0.16, 1.12),
        size=(0.30, 0.08, 0.36),
        rot=(-0.18, 0.0, 0.0),
        taper_top=(0.84, 1.0),
        taper_bot=(1.22, 1.0),
        bevel=0.0,
        smooth=False,
    )
    # Central front royal-blue tabard apron with gold edge trim
    b.box(
        m_blue,
        center=(0.0, hip_y - 0.155, 1.13),
        size=(0.16, 0.042, 0.29),
        rot=(0.12, 0.0, 0.0),
        taper_top=(0.84, 1.0),
        taper_bot=(1.08, 1.0),
        bevel=0.0,
        smooth=False,
    )
    b.box(m_gold, center=(0.0, hip_y - 0.172, 0.995), size=(0.175, 0.032, 0.036), rot=(0.12, 0.0, 0.0), bevel=0.0, smooth=False)
    for sx in (-1.0, 1.0):
        b.box(m_gold, center=(sx * 0.078, hip_y - 0.165, 1.13), size=(0.025, 0.036, 0.27), rot=(0.12, sx * -0.06, 0.0), bevel=0.0, smooth=False)

    # Leather belt & guild gold buckle
    b.cyl(m_leather, center=(0.0, hip_y, 1.32), r_bot=0.175, r_top=0.172, depth=0.068, segs=8, smooth=False)
    b.cyl(m_gold, center=(0.0, hip_y - 0.176, 1.32), r_bot=0.056, r_top=0.052, depth=0.032, rot=(math.pi * 0.5, 0.0, 0.0), segs=6, smooth=False)

    # --- 3. Heroic Torso Cuirass, Gold Trim, Medallion & Diagonal Sash ---
    b.loft(
        m_steel,
        rings=[
            (1.34, 0.165, 0.132, 0.0, hip_y),
            (1.50, 0.205, 0.155, 0.0, hip_y - 0.01),
            (1.66, 0.232, 0.162, 0.0, hip_y - 0.015),
            (1.75, 0.170, 0.125, 0.0, hip_y - 0.01),
        ],
        segs=8,
        smooth=True,
    )
    b.box(
        m_steel,
        center=(0.0, hip_y - 0.125, 1.56),
        size=(0.30, 0.11, 0.26),
        taper_top=(1.12, 0.90),
        taper_bot=(0.82, 0.85),
        bevel=0.020,
        bevel_segs=1,
        smooth=False,
    )
    b.box(m_gold, center=(0.0, hip_y - 0.165, 1.665), size=(0.32, 0.06, 0.048), bevel=0.0, smooth=False)
    b.box(m_gold, center=(0.0, hip_y - 0.158, 1.44), size=(0.24, 0.055, 0.040), bevel=0.0, smooth=False)

    # Diagonal royal-blue & gold sash from LEFT shoulder (+X) to RIGHT hip (-X)
    sash_pts = [
        (0.16, hip_y - 0.04, 1.72),
        (0.08, hip_y - 0.168, 1.60),
        (-0.04, hip_y - 0.180, 1.47),
        (-0.15, hip_y - 0.145, 1.34),
    ]
    b.tube(m_blue, sash_pts, [0.036, 0.040, 0.040, 0.036], segs=4, cap_ends=True, smooth=False)
    b.tube(m_gold, [(p[0] + 0.015, p[1] - 0.012, p[2] + 0.012) for p in sash_pts], [0.012] * 4, segs=4, cap_ends=True, smooth=False)

    # Guild gold chest medallion clasp on RIGHT chest (-X)
    b.cyl(m_gold, center=(-0.105, hip_y - 0.175, 1.60), r_bot=0.052, r_top=0.046, depth=0.028, rot=(math.pi * 0.5, 0.0, 0.0), segs=6, smooth=False)

    # High armored blue & gold gorget / collar
    b.cyl(m_blue, center=(0.0, hip_y - 0.01, 1.775), r_bot=0.142, r_top=0.150, depth=0.085, segs=8, smooth=True)
    b.ring(m_gold, center=(0.0, hip_y - 0.01, 1.815), major_r=0.142, minor_r=0.018, segs=8, profile_segs=3, smooth=False)

    # --- 4. Wide Ornate Gold-Trimmed Blue Pauldrons ---
    for sx in (-1.0, 1.0):
        px, py, pz = sx * 0.29, hip_y - 0.01, 1.67
        b.box(
            m_blue,
            center=(px, py, pz),
            size=(0.20, 0.24, 0.12),
            rot=(0.0, sx * 0.34, 0.0),
            taper_top=(0.76, 0.80),
            taper_bot=(1.12, 1.06),
            bevel=0.022,
            bevel_segs=1,
            smooth=True,
        )
        b.box(
            m_gold,
            center=(px + sx * 0.02, py, pz - 0.045),
            size=(0.22, 0.26, 0.038),
            rot=(0.0, sx * 0.34, 0.0),
            taper_bot=(1.08, 1.06),
            bevel=0.0,
            smooth=False,
        )
        b.box(
            m_gold,
            center=(px - sx * 0.01, py, pz + 0.062),
            size=(0.14, 0.16, 0.032),
            rot=(0.0, sx * 0.34, 0.0),
            bevel=0.0,
            smooth=False,
        )

    # --- 5. Arms (Left +X raised for baton; Right -X angled down for spyglass) ---
    b.tube(m_blue, [(0.28, hip_y - 0.01, 1.64), (0.41, hip_y - 0.16, 1.66), (0.49, -0.22, 1.84)], [0.068, 0.060, 0.052], segs=5, cap_ends=True, smooth=True)
    b.cyl(m_gold, center=(0.47, -0.17, 1.80), r_bot=0.062, r_top=0.066, depth=0.075, rot=(-0.82, 0.38, 0.0), segs=6, smooth=False)
    b.sphere(m_leather, center=(0.50, -0.24, 1.86), radii=(0.054, 0.054, 0.052), u_segs=6, v_segs=4, smooth=True)

    b.tube(m_blue, [(-0.28, hip_y - 0.01, 1.64), (-0.36, hip_y + 0.02, 1.44), (-0.25, -0.05, 1.38)], [0.068, 0.058, 0.050], segs=5, cap_ends=True, smooth=True)
    b.cyl(m_gold, center=(-0.28, -0.02, 1.40), r_bot=0.058, r_top=0.064, depth=0.070, rot=(0.55, -0.92, 0.0), segs=6, smooth=False)
    b.sphere(m_leather, center=(-0.24, -0.06, 1.38), radii=(0.052, 0.052, 0.050), u_segs=6, v_segs=4, smooth=True)

    # --- 6. Head & Peaked Sapphire-Blue & Gold Officer Cap ---
    hx, hy, hz = 0.0, hip_y - 0.04, 1.88
    b.cyl(m_skin, center=(hx, hy + 0.01, 1.81), r_bot=0.062, r_top=0.058, depth=0.09, segs=6, smooth=True)
    b.sphere(m_skin, center=(hx, hy, hz + 0.015), radii=(0.096, 0.108, 0.118), u_segs=8, v_segs=5, smooth=True)
    b.box(m_skin, center=(hx, hy - 0.105, hz + 0.01), size=(0.032, 0.042, 0.052), bevel=0.0, smooth=False)
    b.box(m_skin, center=(hx, hy - 0.068, hz - 0.065), size=(0.088, 0.075, 0.058), taper_bot=(0.76, 0.72), bevel=0.0, smooth=False)
    b.box(m_leather, center=(hx, hy - 0.092, hz + 0.048), size=(0.115, 0.032, 0.022), bevel=0.0, smooth=False)

    # Distinctive Peaked Naval/Guild Officer Cap (Z = 1.94..2.10)
    b.cyl(m_leather, center=(hx, hy, hz + 0.092), r_bot=0.106, r_top=0.112, depth=0.052, rot=(-0.10, 0.0, 0.0), segs=8, smooth=False)
    b.ring(m_gold, center=(hx, hy - 0.005, hz + 0.072), major_r=0.109, minor_r=0.010, rot=(-0.10, 0.0, 0.0), segs=8, profile_segs=3, smooth=False)
    b.box(
        m_steel,
        center=(hx, hy - 0.118, hz + 0.066),
        size=(0.155, 0.115, 0.024),
        rot=(0.30, 0.0, 0.0),
        taper_top=(0.86, 0.85),
        taper_bot=(0.86, 0.85),
        bevel=0.0,
        smooth=False,
    )
    b.loft(
        m_blue,
        rings=[
            (0.00, 0.110, 0.116, 0.0, 0.0),
            (0.05, 0.150, 0.162, 0.0, 0.014),
            (0.095, 0.154, 0.166, 0.0, 0.018),
            (0.112, 0.125, 0.136, 0.0, 0.014),
        ],
        segs=8,
        center=(hx, hy, hz + 0.108),
        rot=(-0.16, 0.0, 0.0),
        smooth=True,
    )
    b.ring(m_gold, center=(hx, hy + 0.020, hz + 0.184), major_r=0.152, minor_r=0.012, rot=(-0.16, 0.0, 0.0), segs=8, profile_segs=3, smooth=False)
    b.cyl(m_gold, center=(hx, hy - 0.126, hz + 0.152), r_bot=0.036, r_top=0.030, depth=0.028, rot=(math.pi * 0.5 - 0.25, 0.0, 0.0), segs=6, smooth=False)

    # --- 7. Sweeping Billowing Blue-and-Gold Cape ---
    _add_billowing_cape(b, m_blue, m_gold)


def _build_weapons_and_gear(w, m_blue, m_gold, m_steel, m_leather, m_cyan):
    """Build baton, spyglass, officer dirk, armillary astrolabe, and twin stern signal pennants."""
    # --- 1. Guild Gold Command Baton in Officer's LEFT hand (+X) ---
    p0 = Vector((0.44, -0.20, 1.74))
    p1 = Vector((0.75, -0.40, 2.26))
    d = p1 - p0
    w.tube(m_leather, [tuple(p0), tuple(p0 + d * 0.80)], [0.020, 0.024], segs=6, cap_ends=True, smooth=True)
    # Mathematically aligned flared gold baton crown head along exact shaft vector
    w.tube(m_gold, [tuple(p0 + d * 0.78), tuple(p0 + d * 0.94), tuple(p1)], [0.026, 0.048, 0.030], segs=6, cap_ends=True, smooth=False)
    w.sphere(m_gold, center=tuple(p0), radii=(0.034, 0.034, 0.038), u_segs=6, v_segs=4, smooth=False)
    w.sphere(m_gold, center=tuple(p0 + d * 0.28), radii=(0.030, 0.030, 0.028), u_segs=6, v_segs=4, smooth=False)

    # --- 2. Tapered Brass/Gold Spyglass in Officer's RIGHT hand (-X) ---
    s0 = Vector((-0.15, 0.02, 1.48))
    s1 = Vector((-0.43, -0.22, 1.18))
    sd = s1 - s0
    w.tube(m_gold, [tuple(s0), tuple(s0 + sd * 0.45)], [0.024, 0.030], segs=6, cap_ends=True, smooth=True)
    w.tube(m_leather, [tuple(s0 + sd * 0.44), tuple(s0 + sd * 0.74)], [0.035, 0.039], segs=6, cap_ends=True, smooth=True)
    w.tube(m_gold, [tuple(s0 + sd * 0.73), tuple(s1)], [0.041, 0.048], segs=6, cap_ends=True, smooth=True)

    # --- 3. Small gold-hilted officer's dirk at left hip (+X) ---
    w.blade(m_steel, origin=(0.24, 0.14, 1.28), length=0.22, width=0.045, thickness=0.016, rot=(2.69, -0.32, 0.0))
    w.box(m_gold, center=(0.23, 0.15, 1.30), size=(0.09, 0.028, 0.024), rot=(-0.45, -0.32, 0.0), bevel=0.0, smooth=False)
    w.cyl(m_leather, center=(0.21, 0.18, 1.36), r_bot=0.016, r_top=0.018, depth=0.11, rot=(-0.45, -0.32, 0.0), segs=5, smooth=False)

    # --- 4. Bow/Side-Mounted Spinning Brass Armillary Astrolabe (shifted +0.10m starboard/+X, -0.04m Z) ---
    ax, ay, az = 0.64, -0.56, 1.40
    w.box(m_steel, center=(0.45, -0.54, 0.78), size=(0.42, 0.16, 0.11), rot=(0.0, 0.0, -0.15), bevel=0.0, smooth=False)
    w.box(m_gold, center=(0.49, -0.54, 0.845), size=(0.34, 0.14, 0.042), rot=(0.0, 0.0, -0.15), bevel=0.0, smooth=False)

    w.cyl(m_gold, center=(ax, ay, 0.87), r_bot=0.145, r_top=0.128, depth=0.13, segs=8, smooth=False)
    w.cyl(m_steel, center=(ax, ay, 0.99), r_bot=0.095, r_top=0.082, depth=0.13, segs=8, smooth=False)
    w.cyl(m_gold, center=(ax, ay, 1.09), r_bot=0.112, r_top=0.068, depth=0.085, segs=8, smooth=False)
    w.cyl(m_gold, center=(ax, ay, 1.39), r_bot=0.018, r_top=0.014, depth=0.58, segs=5, smooth=False)
    w.crystal(m_gold, center=(ax, ay, 1.68), length=0.12, radius=0.026, sides=4, asym=0.72)

    # Glowing bright-cyan sphere core
    w.sphere(m_cyan, center=(ax, ay, az), radii=(0.072, 0.072, 0.072), u_segs=8, v_segs=5, smooth=True)

    # 3 tilted interlocking octagonal gold rings (segs=8) + horizontal meridian horizon ring
    w.ring(m_gold, center=(ax, ay, az), major_r=0.22, minor_r=0.020, rot=(0.0, 0.0, 0.0), segs=8, profile_segs=4, smooth=False)
    w.ring(m_gold, center=(ax, ay, az), major_r=0.185, minor_r=0.018, rot=(math.pi * 0.48, 0.35, 0.2), segs=8, profile_segs=4, smooth=False)
    w.ring(m_gold, center=(ax, ay, az), major_r=0.155, minor_r=0.016, rot=(math.pi * 0.52, -0.58, 1.15), segs=8, profile_segs=4, smooth=False)

    # --- 5. Twin Tall Fluttering Swallowtail Guild Signal Pennants (tips Z = 2.58m) ---
    for sx in (-1.0, 1.0):
        base_x, base_y = sx * 0.39, 0.73
        top_x, top_y = sx * 0.46, 0.76
        w.cyl(m_gold, center=(base_x, base_y, 0.99), r_bot=0.048, r_top=0.036, depth=0.16, segs=6, smooth=False)
        w.tube(m_leather, [(base_x, base_y, 0.96), (top_x, top_y, 2.42)], [0.022, 0.017], segs=5, cap_ends=True, smooth=False)
        w.cyl(m_gold, center=(base_x + sx * 0.048, base_y + 0.020, 2.00), r_bot=0.028, r_top=0.028, depth=0.032, segs=6, smooth=False)
        w.cyl(m_gold, center=(base_x + sx * 0.064, base_y + 0.027, 2.34), r_bot=0.028, r_top=0.028, depth=0.032, segs=6, smooth=False)
        w.cyl(m_gold, center=(top_x, top_y, 2.42), r_bot=0.032, r_top=0.022, depth=0.045, segs=6, smooth=False)
        w.crystal(m_gold, center=(top_x, top_y, 2.49), length=0.135, radius=0.036, sides=4, asym=0.68)

        _add_swallowtail_pennant(
            w,
            m_blue,
            m_gold,
            attach_x=base_x + sx * 0.056,
            attach_y=base_y + 0.024,
            z_bot=2.01,
            z_top=2.34,
            length=0.64,
            side_wave=sx * 0.075,
            thickness=0.022,
        )


def _build_rank1_upgrade(r1, m_gold, m_steel, m_cyan):
    """Rank 1 Veteran flair: twin gold wingtip booster pods + ornate spearhead banner finials."""
    for sx in (-1.0, 1.0):
        wx = sx * 0.90
        r1.cyl(m_gold, center=(wx, 0.25, 0.72), r_bot=0.056, r_top=0.062, depth=0.34, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=True)
        r1.cyl(m_steel, center=(wx, 0.26, 0.72), r_bot=0.064, r_top=0.064, depth=0.08, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=False)
        r1.cyl(m_cyan, center=(wx, 0.42, 0.72), r_bot=0.044, r_top=0.044, depth=0.022, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, smooth=True)
        r1.crystal(m_cyan, center=(wx, 0.07, 0.72), length=0.10, radius=0.032, rot=(math.pi * 0.5, 0.0, 0.0), sides=4, asym=0.7)

    for sx in (-1.0, 1.0):
        fx, fy = sx * 0.46, 0.76
        r1.box(m_gold, center=(fx, fy, 2.43), size=(0.14, 0.032, 0.038), bevel=0.0, smooth=False)
        r1.crystal(m_gold, center=(fx, fy, 2.57), length=0.22, radius=0.050, sides=4, asym=0.74)


def _build_rank2_upgrade(r2, m_gold, m_cyan):
    """Rank 2 Veteran flair: outer golden compass halo ring circling armillary + glowing cyan rear exhaust thrust cones."""
    ax, ay, az = 0.64, -0.56, 1.40
    r2.ring(m_gold, center=(ax, ay, az), major_r=0.31, minor_r=0.020, rot=(0.24, -0.18, 0.0), segs=12, profile_segs=4, smooth=False)
    for i in range(4):
        ang = i * (math.pi * 0.5)
        rot_m = Euler((0.24, -0.18, 0.0), "XYZ").to_matrix()
        pt = Vector((ax, ay, az)) + rot_m @ Vector((math.cos(ang) * 0.35, math.sin(ang) * 0.35, 0.0))
        r2.crystal(m_gold, center=tuple(pt), length=0.11, radius=0.026, rot=(0.24, -0.18, ang - math.pi * 0.5), sides=4, asym=0.75)

    for sx in (-1.0, 1.0):
        tx, tz = sx * 0.22, 0.67
        r2.cyl(m_cyan, center=(tx, 1.26, tz), r_bot=0.088, r_top=0.012, depth=0.46, rot=(-math.pi * 0.5, 0.0, 0.0), segs=8, smooth=True)
        r2.ring(m_cyan, center=(tx, 1.15, tz), major_r=0.086, minor_r=0.016, rot=(math.pi * 0.5, 0.0, 0.0), segs=8, profile_segs=4, smooth=False)


def build(col_general, col_plinths, offset_x=0.0, include_plinth=False):
    key = "logistics"

    # Exact glTF-safe palette
    m_blue = make_mat("Mat_Logi_Blue", "#264E8C", roughness=0.52, metallic=0.12)
    m_gold = make_mat("Mat_Logi_Gold", "#E6B83A", roughness=0.26, metallic=0.92)
    m_steel = make_mat("Mat_Logi_Steel", "#68707A", roughness=0.38, metallic=0.80)
    m_leather = make_mat("Mat_Logi_Leather", "#5A3D28", roughness=0.65)
    m_skin = make_mat("Mat_Logi_Skin", "#CF9C78", roughness=0.60)
    m_cyan = make_mat("Mat_Logi_Cyan", "#00BFFF", roughness=0.18, emission_hex="#00B8FF", emission_strength=2.3)
    m_plinth = make_mat("Mat_Logi_Plinth", "#262B34", roughness=0.78)

    root, _aura = create_general_rig(col_general, key)
    root.location = (offset_x, 0.0, 0.0)

    body_b = MultiMatMeshBuilder(f"Mesh_Body_{key}", col_general, parent=root)
    _build_chariot_hull(body_b, m_steel, m_gold, m_leather, m_cyan)
    _build_officer(body_b, m_blue, m_gold, m_steel, m_leather, m_skin)
    body_b.finalize()

    weapon_b = MultiMatMeshBuilder(f"Mesh_Weapon_{key}", col_general, parent=root)
    _build_weapons_and_gear(weapon_b, m_blue, m_gold, m_steel, m_leather, m_cyan)
    weapon_b.finalize()

    r1_b = MultiMatMeshBuilder(f"Rank1_Upgrade_{key}", col_general, parent=root)
    _build_rank1_upgrade(r1_b, m_gold, m_steel, m_cyan)
    r1_b.finalize()

    r2_b = MultiMatMeshBuilder(f"Rank2_Upgrade_{key}", col_general, parent=root)
    _build_rank2_upgrade(r2_b, m_gold, m_cyan)
    r2_b.finalize()

    plinth = None
    if include_plinth:
        plinth = add_showcase_plinth(
            col_plinths,
            key,
            offset_x,
            radius=1.18,
            pattern="logistics_compass",
            stone_mat=m_plinth,
            trim_mat=m_gold,
            emissive_mat=m_cyan,
            accent_emissive=m_gold,
        )

    return {"key": key, "root": root, "anim_parts": {}, "plinth": plinth}
