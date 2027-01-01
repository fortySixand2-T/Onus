"""Procedural bmesh builder for The Ley-Warden (focus) — Onus General.

Conventions:
- Local space centered at (0, 0, 0), facing -Y (front), +Z (up)
- Character's RIGHT is -X; character's LEFT is +X
- Levitating cleanly above Z = 0.0: lowest robe crystal tip at Z = 0.36m
- Halo ring top reaches ~2.78m; twin hovering staves span ~1.98m
- Modular Bevy hierarchy under General_Root_focus
"""

import math
from mathutils import Euler, Matrix, Vector

from kit import (
    MultiMatMeshBuilder,
    add_showcase_plinth,
    create_general_rig,
    make_mat,
)


def _tag_new_faces(bm, old_faces, mat_idx, smooth=False):
    for f in bm.faces:
        if f not in old_faces:
            f.material_index = mat_idx
            f.smooth = smooth


def _xf_pts_2d(pts_2d, z_val, center, rot):
    """Transform 2D local prism points into world coordinates using exact prism transform."""
    m = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    return [tuple(m @ Vector((x, y, z_val))) for (x, y) in pts_2d]


def _add_faceted_mask(builder, mat_mask, center=(0.0, -0.072, 1.975), h=0.225, w=0.145, d=0.056):
    """Crisp angular arcane-violet crystal mask facing -Y with sharp central ridge."""
    bm = builder.bm
    mi = builder.mat_idx(mat_mask)
    old_faces = set(bm.faces)
    cx, cy, cz = center
    hw = w * 0.5
    hh = h * 0.5

    # Front apex & faceted profile facing -Y
    v_top = bm.verts.new((cx, cy - d * 0.25, cz + hh))
    v_chin = bm.verts.new((cx, cy - d * 0.35, cz - hh))
    v_back = bm.verts.new((cx, cy + d * 0.72, cz + hh * 0.08))

    # Central protruding ridge along nose/brow line
    v_r_hi = bm.verts.new((cx, cy - d * 0.94, cz + hh * 0.36))
    v_r_lo = bm.verts.new((cx, cy - d * 1.02, cz - hh * 0.22))

    # Outer angular hexagonal perimeter (right = -X, left = +X)
    v_ur = bm.verts.new((cx - hw * 0.88, cy + d * 0.05, cz + hh * 0.44))
    v_ul = bm.verts.new((cx + hw * 0.88, cy + d * 0.05, cz + hh * 0.44))
    v_mr = bm.verts.new((cx - hw, cy + d * 0.02, cz - hh * 0.04))
    v_ml = bm.verts.new((cx + hw, cy + d * 0.02, cz - hh * 0.04))
    v_lr = bm.verts.new((cx - hw * 0.56, cy + d * 0.08, cz - hh * 0.58))
    v_ll = bm.verts.new((cx + hw * 0.56, cy + d * 0.08, cz - hh * 0.58))

    # Front crisp jewel facets + closed back
    faces = [
        (v_top, v_ur, v_r_hi),
        (v_top, v_r_hi, v_ul),
        (v_ur, v_mr, v_r_hi),
        (v_ul, v_r_hi, v_ml),
        (v_mr, v_r_lo, v_r_hi),
        (v_ml, v_r_hi, v_r_lo),
        (v_mr, v_lr, v_r_lo),
        (v_ml, v_r_lo, v_ll),
        (v_lr, v_chin, v_r_lo),
        (v_ll, v_r_lo, v_chin),
        (v_top, v_back, v_ur),
        (v_top, v_ul, v_back),
        (v_ur, v_back, v_mr),
        (v_ul, v_ml, v_back),
        (v_mr, v_back, v_lr),
        (v_ml, v_ll, v_back),
        (v_lr, v_back, v_chin),
        (v_ll, v_chin, v_back),
    ]
    for verts in faces:
        bm.faces.new(verts)
    _tag_new_faces(bm, old_faces, mi, smooth=False)


def _add_hood_shell(builder, mat_white, mat_gold, mat_violet):
    """Build an open-front ceremonial alabaster hood cradling the shadowed mask."""
    bm = builder.bm
    mi_w = builder.mat_idx(mat_white)
    old_faces = set(bm.faces)

    # Profile stations wrapping well forward around the dark cowl recess (-Y)
    # (center_y, center_z, radius_x, radius_y, angle_span, crown_lift_z)
    stations = [
        (0.02, 1.75, 0.148, 0.125, 1.44 * math.pi, 0.00),
        (0.01, 1.89, 0.156, 0.140, 1.50 * math.pi, 0.00),
        (0.01, 2.03, 0.150, 0.148, 1.52 * math.pi, 0.00),
        (0.03, 2.15, 0.115, 0.132, 1.56 * math.pi, 0.01),
        (0.07, 2.22, 0.048, 0.092, 1.60 * math.pi, 0.02),
    ]
    arc_segs = 8
    outer_loops = []
    inner_loops = []

    for cy, cz, rx, ry, span, tz in stations:
        o_loop = []
        i_loop = []
        a_start = -span * 0.5
        for j in range(arc_segs + 1):
            t = j / arc_segs
            # ang=0 points +Y (back of head); ±0.75*pi wraps forward to frame the mask
            ang = a_start + span * t
            sx = math.sin(ang)
            sy = math.cos(ang)
            ox = sx * rx
            oy = cy + sy * ry
            oz = cz + tz * (1.0 - abs(t - 0.5) * 2.0)
            o_loop.append(bm.verts.new((ox, oy, oz)))
            i_loop.append(bm.verts.new((ox * 0.78, cy + sy * (ry * 0.74), oz - 0.008)))
        outer_loops.append(o_loop)
        inner_loops.append(i_loop)

    for r in range(len(stations) - 1):
        ao, bo = outer_loops[r], outer_loops[r + 1]
        ai, bi = inner_loops[r], inner_loops[r + 1]
        for j in range(arc_segs):
            bm.faces.new((ao[j], ao[j + 1], bo[j + 1], bo[j]))
            bm.faces.new((ai[j + 1], ai[j], bi[j], bi[j + 1]))
        # Front hood rim caps
        bm.faces.new((ai[0], ao[0], bo[0], bi[0]))
        bm.faces.new((ao[-1], ai[-1], bi[-1], bo[-1]))

    # Cap bottom ring edge
    for j in range(arc_segs):
        bm.faces.new((inner_loops[0][j], inner_loops[0][j + 1], outer_loops[0][j + 1], outer_loops[0][j]))
    # Cap peaked crown apex cleanly
    top_o, top_i = outer_loops[-1], inner_loops[-1]
    apex = bm.verts.new((0.0, 0.135, 2.265))
    for j in range(arc_segs):
        bm.faces.new((top_o[j], top_o[j + 1], apex))
        bm.faces.new((top_i[j + 1], top_i[j], apex))
    bm.faces.new((top_i[0], top_o[0], apex))
    bm.faces.new((top_o[-1], top_i[-1], apex))

    _tag_new_faces(bm, old_faces, mi_w, smooth=True)

    # Raised gold hood border derived cleanly along front hood edges + brow peak
    rim_l = [tuple(inner_loops[r][0].co.lerp(outer_loops[r][0].co, 0.65)) for r in range(len(stations))]
    rim_r = [tuple(inner_loops[r][-1].co.lerp(outer_loops[r][-1].co, 0.65)) for r in reversed(range(len(stations)))]
    brow_peak = (0.0, -0.092, 2.205)
    rim_pts = rim_l + [brow_peak] + rim_r
    rim_rads = [0.016, 0.018, 0.020, 0.020, 0.019, 0.024, 0.019, 0.020, 0.020, 0.018, 0.016]
    builder.tube(mat_gold, rim_pts, rim_rads, segs=5, cap_ends=True, smooth=False)

    # Ornate brow keystone diamond bezel + inlaid violet gem + flanking gold chevron filigree
    builder.box(
        mat_gold,
        center=(0.0, -0.104, 2.185),
        size=(0.056, 0.026, 0.064),
        rot=(0.14, math.pi * 0.25, 0.0),
        bevel=0.0,
        smooth=False,
    )
    builder.crystal(
        mat_violet,
        center=(0.0, -0.118, 2.185),
        length=0.058,
        radius=0.018,
        rot=(0.14, 0.0, 0.0),
        sides=4,
        asym=0.50,
    )
    for side in (-1, 1):
        # Twin angled brow chevron bars framing the crystal mask opening
        brow_bar = [
            (0.0, -0.106, 2.172),
            (side * 0.072, -0.088, 2.125),
            (side * 0.128, -0.058, 2.055),
        ]
        builder.tube(mat_gold, brow_bar, [0.013, 0.011, 0.009], segs=4, cap_ends=True, smooth=False)
        # Twin crisp gold temple wing-fins flanking the hood brow
        fin_pts = [
            (side * 0.122, -0.068, 2.045),
            (side * 0.184, -0.020, 2.148),
        ]
        builder.tube(mat_gold, fin_pts, [0.020, 0.006], segs=4, cap_ends=True, smooth=False)


def _add_pauldron(builder, side, mat_white, mat_gold, mat_violet):
    """Broad pointed winged alabaster-and-gold double-tier shoulder pauldron."""
    # Upper sweeping wing plate (points match trim exactly via shared transform)
    pts_upper = [
        (side * 0.13, 0.00),
        (side * 0.25, -0.095),
        (side * 0.445, -0.032),
        (side * 0.34, 0.092),
        (side * 0.16, 0.100),
    ]
    if side < 0:
        pts_upper = list(reversed(pts_upper))
    upper_center = (0.0, 0.00, 1.750)
    upper_rot = (0.08, -side * 0.19, 0.0)
    builder.poly_prism(
        mat_white,
        pts_upper,
        z0=-0.016,
        z1=0.020,
        center=upper_center,
        rot=upper_rot,
        bevel=0.0,
        smooth=False,
    )
    upper_loop = _xf_pts_2d(pts_upper, 0.013, upper_center, upper_rot)
    upper_loop.append(upper_loop[0])
    builder.tube(mat_gold, upper_loop, [0.018] * len(upper_loop), segs=4, cap_ends=False, smooth=False)

    # Raised inner gold geometric crest rib sweeping toward wing tip
    rib_pts = _xf_pts_2d([(side * 0.17, 0.03), (side * 0.30, -0.015), (side * 0.425, -0.030)], 0.023, upper_center, upper_rot)
    builder.tube(mat_gold, rib_pts, [0.012, 0.013, 0.009], segs=4, cap_ends=True, smooth=False)

    # Inlaid outer shoulder diamond gem set in crisp gold bezel
    gem_w_pos = _xf_pts_2d([(side * 0.30, -0.022)], 0.022, upper_center, upper_rot)[0]
    builder.box(
        mat_gold,
        center=gem_w_pos,
        size=(0.056, 0.056, 0.022),
        rot=(upper_rot[0], upper_rot[1], math.pi * 0.25),
        bevel=0.0,
        smooth=False,
    )
    builder.crystal(
        mat_violet,
        center=(gem_w_pos[0], gem_w_pos[1], gem_w_pos[2] + 0.010),
        length=0.056,
        radius=0.020,
        rot=(upper_rot[0], upper_rot[1], 0.0),
        sides=4,
        asym=0.55,
    )

    # Lower curved shoulder guard tucked neatly under the wing
    pts_lower = [
        (side * 0.20, -0.078),
        (side * 0.36, -0.046),
        (side * 0.37, 0.056),
        (side * 0.21, 0.074),
    ]
    if side < 0:
        pts_lower = list(reversed(pts_lower))
    lower_center = (0.0, -0.004, 1.685)
    lower_rot = (0.05, side * 0.32, 0.0)
    builder.poly_prism(
        mat_white,
        pts_lower,
        z0=-0.012,
        z1=0.016,
        center=lower_center,
        rot=lower_rot,
        bevel=0.0,
        smooth=False,
    )
    lower_loop = _xf_pts_2d(pts_lower, 0.011, lower_center, lower_rot)
    lower_loop.append(lower_loop[0])
    builder.tube(mat_gold, lower_loop, [0.015] * len(lower_loop), segs=4, cap_ends=False, smooth=False)

    # Violet shoulder-crest diamond gem framed in crisp gold gorget bezel
    builder.box(
        mat_gold,
        center=(side * 0.165, -0.118, 1.676),
        size=(0.054, 0.024, 0.054),
        rot=(0.0, math.pi * 0.25, -side * 0.32),
        bevel=0.0,
        smooth=False,
    )
    builder.crystal(
        mat_violet,
        center=(side * 0.172, -0.130, 1.676),
        length=0.068,
        radius=0.022,
        rot=(math.pi * 0.5, 0.0, -side * 0.35),
        sides=4,
        asym=0.50,
    )


def _add_sleeve_and_hand(builder, side, mat_white, mat_gold, mat_skin, mat_dark):
    """Graceful draped flared bell sleeve opening outward to a lavender-grey hand."""
    upper_pts = [
        (side * 0.24, -0.01, 1.66),
        (side * 0.34, -0.02, 1.54),
        (side * 0.43, -0.03, 1.44),
    ]
    builder.tube(mat_white, upper_pts, [0.078, 0.068, 0.072], segs=6, cap_ends=True, smooth=True)

    # Flared bell forearm sleeve with drooping silk underside (-Z drape)
    bm = builder.bm
    mi_w = builder.mat_idx(mat_white)
    mi_d = builder.mat_idx(mat_dark)
    old_faces = set(bm.faces)

    ring_specs = [
        # (x, y, z_center, r_y, r_z_top, r_z_bot)
        (side * 0.42, -0.030, 1.450, 0.068, 0.065, 0.080),
        (side * 0.50, -0.048, 1.392, 0.076, 0.062, 0.112),
        (side * 0.59, -0.068, 1.345, 0.088, 0.064, 0.148),
        (side * 0.665, -0.082, 1.312, 0.098, 0.066, 0.178),
    ]
    segs = 8
    loops = []
    for x, y, zc, ry, rzt, rzb in ring_specs:
        loop = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            cy = math.cos(ang) * ry
            sa = math.sin(ang)
            cz = sa * (rzt if sa >= 0 else rzb)
            loop.append(bm.verts.new((x, y + cy, zc + cz)))
        loops.append(loop)

    for r in range(len(loops) - 1):
        a, b = loops[r], loops[r + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            bm.faces.new((a[s], b[s], b[ns], a[ns]) if side > 0 else (a[s], a[ns], b[ns], b[s]))
    bm.faces.new(list(reversed(loops[0])) if side > 0 else loops[0])
    _tag_new_faces(bm, old_faces, mi_w, smooth=True)

    # Dark recessed cuff interior cap
    old_cap = set(bm.faces)
    inner_c = bm.verts.new((side * 0.615, -0.080, 1.295))
    cuff_loop = loops[-1]
    for s in range(segs):
        ns = (s + 1) % segs
        bm.faces.new((cuff_loop[s], cuff_loop[ns], inner_c) if side > 0 else (cuff_loop[ns], cuff_loop[s], inner_c))
    _tag_new_faces(bm, old_cap, mi_d, smooth=False)

    # Gold bell cuff trim band hugging the open draped cuff
    cuff_pts = [(v.co.x + side * 0.004, v.co.y * 1.03, v.co.z) for v in cuff_loop]
    cuff_pts.append(cuff_pts[0])
    builder.tube(mat_gold, cuff_pts, [0.014] * len(cuff_pts), segs=4, cap_ends=False, smooth=False)

    # Slender open lavender-grey hand gesturing gracefully outward toward hovering staff
    builder.box(
        mat_skin,
        center=(side * 0.725, -0.095, 1.295),
        size=(0.082, 0.056, 0.030),
        rot=(0.18, -side * 0.12, -side * 0.08),
        taper_top=(0.95, 0.90),
        taper_bot=(0.88, 0.85),
        bevel=0.008,
        bevel_segs=1,
        smooth=True,
    )
    builder.box(
        mat_skin,
        center=(side * 0.665, -0.086, 1.305),
        size=(0.068, 0.044, 0.036),
        rot=(0.0, -side * 0.22, 0.0),
        bevel=0.007,
        bevel_segs=1,
        smooth=True,
    )
    builder.box(
        mat_skin,
        center=(side * 0.742, -0.128, 1.318),
        size=(0.052, 0.016, 0.016),
        rot=(0.20, -side * 0.42, -side * 0.52),
        taper_top=(0.75, 0.75),
        bevel=0.0,
        smooth=True,
    )
    finger_specs = [
        (-0.022, 0.010, 0.062, -0.28, -0.25),
        (-0.007, 0.004, 0.072, -0.20, -0.06),
        (0.009, 0.000, 0.068, -0.14, 0.12),
        (0.023, -0.008, 0.054, -0.08, 0.28),
    ]
    for dy, dz, flen, ry, rz in finger_specs:
        builder.box(
            mat_skin,
            center=(side * (0.768 + flen * 0.42), -0.095 + dy, 1.292 + dz),
            size=(flen, 0.013, 0.013),
            rot=(0.12, side * ry, side * rz),
            taper_top=(0.72, 0.72),
            bevel=0.0,
            smooth=True,
        )

    # Return filigree cuff ring coordinates for Rank1 upgrade reuse
    return [(v.co.x - side * 0.042, v.co.y * 0.94, v.co.z + 0.016) for v in loops[2]]


def _add_back_ribbon(builder, side, mat_white, mat_gold, mat_violet_soft, mat_violet):
    """Long sweeping alabaster-and-gold ceremonial sash hanging behind each arm."""
    pts = [
        Vector((side * 0.24, 0.10, 1.56)),
        Vector((side * 0.34, 0.13, 1.36)),
        Vector((side * 0.42, 0.14, 1.12)),
        Vector((side * 0.48, 0.14, 0.88)),
        Vector((side * 0.51, 0.135, 0.74)),
    ]
    widths = [0.036, 0.048, 0.056, 0.062, 0.026]

    bm = builder.bm
    mi_w = builder.mat_idx(mat_white)
    mi_v = builder.mat_idx(mat_violet_soft)

    thick = 0.012
    front_l, front_r, back_l, back_r = [], [], [], []
    for p, w in zip(pts, widths):
        hw = w * 0.5
        dx = side * hw * 0.85
        dy = hw * 0.45
        front_l.append(bm.verts.new((p.x - dx, p.y - thick - dy * 0.3, p.z)))
        front_r.append(bm.verts.new((p.x + dx, p.y - thick + dy * 0.3, p.z)))
        back_l.append(bm.verts.new((p.x - dx, p.y + thick - dy * 0.3, p.z)))
        back_r.append(bm.verts.new((p.x + dx, p.y + thick + dy * 0.3, p.z)))

    for i in range(len(pts) - 1):
        f_front = bm.faces.new((front_l[i], front_r[i], front_r[i + 1], front_l[i + 1]))
        f_back = bm.faces.new((back_r[i], back_l[i], back_l[i + 1], back_r[i + 1]))
        f_l = bm.faces.new((back_l[i], front_l[i], front_l[i + 1], back_l[i + 1]))
        f_r = bm.faces.new((front_r[i], back_r[i], back_r[i + 1], front_r[i + 1]))
        m_use = mi_v if i == len(pts) - 2 else mi_w
        for f in (f_front, f_back, f_l, f_r):
            f.material_index = m_use
            f.smooth = False
    f_top = bm.faces.new((back_l[0], back_r[0], front_r[0], front_l[0]))
    f_bot = bm.faces.new((front_l[-1], front_r[-1], back_r[-1], back_l[-1]))
    f_top.material_index = mi_w
    f_bot.material_index = mi_v

    # Raised gold edge borders
    edge_in = [(p.x - side * w * 0.45, p.y, p.z) for p, w in zip(pts, widths)]
    edge_out = [(p.x + side * w * 0.45, p.y, p.z) for p, w in zip(pts, widths)]
    builder.tube(mat_gold, edge_in, [0.008] * len(pts), segs=4, cap_ends=True, smooth=False)
    builder.tube(mat_gold, edge_out, [0.008] * len(pts), segs=4, cap_ends=True, smooth=False)

    # Glowing violet crystal diamond tip accent
    builder.crystal(
        mat_violet,
        center=(side * 0.51, 0.125, 0.72),
        length=0.12,
        radius=0.022,
        rot=(0.05, -side * 0.12, 0.0),
        sides=4,
        asym=0.45,
    )


def _add_focus_rings(builder, mat_violet, mat_violet_soft, mat_gold):
    """Two clean symmetric concentric tilted arcane-violet crystal focus rings behind head."""
    center = Vector((0.0, 0.30, 2.115))

    # Outer segmented faceted halo ring (top crystal tip reaches ~2.78m)
    outer_r = 0.555
    outer_rot = (math.pi * 0.5 - 0.10, 0.0, 0.0)
    outer_m = Euler(outer_rot, "XYZ").to_matrix()
    n_seg = 8
    gap = 0.10
    step = (2.0 * math.pi) / n_seg
    for i in range(n_seg):
        a0 = i * step + gap
        a1 = (i + 1) * step - gap
        builder.arc(
            mat_violet,
            center=tuple(center),
            major_r=outer_r,
            minor_r=0.036,
            start_ang=a0,
            end_ang=a1,
            rot=outer_rot,
            segs=1,
            profile_segs=4,
            smooth=False,
        )
        ang_mid = i * step
        local_dir = Vector((math.cos(ang_mid), math.sin(ang_mid), 0.0))
        world_dir = outer_m @ local_dir
        node_pos = center + world_dir * outer_r
        rad_euler = (outer_m @ Matrix.Rotation(ang_mid, 3, "Z")).to_euler("XYZ")
        builder.box(
            mat_gold,
            center=tuple(node_pos),
            size=(0.052, 0.052, 0.044),
            rot=tuple(rad_euler),
            bevel=0.0,
            smooth=False,
        )
        is_cardinal = (i % 2 == 0)
        c_len = 0.150 if is_cardinal else 0.112
        c_rad = 0.036 if is_cardinal else 0.027
        c_pos = center + world_dir * (outer_r + (0.025 if is_cardinal else 0.016))
        c_rot = (outer_m @ Matrix.Rotation(ang_mid - math.pi * 0.5, 3, "Z") @ Matrix.Rotation(-math.pi * 0.5, 3, "X")).to_euler("XYZ")
        builder.crystal(
            mat_violet,
            center=tuple(c_pos),
            length=c_len,
            radius=c_rad,
            rot=tuple(c_rot),
            sides=4,
            asym=0.62,
        )

    # --- Inner concentric tilted arcane ring (symmetric forward/up X tilt) ---
    inner_r = 0.370
    inner_rot = (math.pi * 0.5 + 0.36, 0.0, 0.0)
    inner_m = Euler(inner_rot, "XYZ").to_matrix()
    builder.ring(
        mat_violet_soft,
        center=tuple(center),
        major_r=inner_r,
        minor_r=0.026,
        rot=inner_rot,
        segs=12,
        profile_segs=4,
        smooth=False,
    )
    for i in range(6):
        ang = i * (math.pi / 3.0) + math.pi / 6.0
        local_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
        world_dir = inner_m @ local_dir
        n_pos = center + world_dir * inner_r
        rad_euler = (inner_m @ Matrix.Rotation(ang, 3, "Z")).to_euler("XYZ")
        builder.box(
            mat_gold,
            center=tuple(n_pos),
            size=(0.044, 0.038, 0.034),
            rot=tuple(rad_euler),
            bevel=0.0,
            smooth=False,
        )
        c_rot = (inner_m @ Matrix.Rotation(ang - math.pi * 0.5, 3, "Z") @ Matrix.Rotation(-math.pi * 0.5, 3, "X")).to_euler("XYZ")
        builder.crystal(
            mat_violet,
            center=tuple(center + world_dir * (inner_r + 0.014)),
            length=0.105,
            radius=0.024,
            rot=tuple(c_rot),
            sides=4,
            asym=0.58,
        )


def _add_staff(builder, side, mat_gold, mat_violet, mat_violet_soft):
    """Hovering ornate gold-and-violet crystal prism staff floating clear of hand."""
    pivot = Vector((side * 0.87, -0.10, 1.30))
    tilt = Euler((0.02, side * 0.055, 0.0), "XYZ").to_matrix()

    def xf(lx, ly, lz):
        return tuple(pivot + (tilt @ Vector((lx, ly, lz))))

    staff_rot = tuple(tilt.to_euler("XYZ"))

    # Thickened shaft segments (+~25% silhouette weight for 55 deg RTS readability)
    builder.cyl(mat_gold, center=xf(0, 0, -0.32), r_bot=0.011, r_top=0.029, depth=0.22, rot=staff_rot, segs=6, smooth=False)
    builder.cyl(mat_violet_soft, center=xf(0, 0, -0.04), r_bot=0.025, r_top=0.025, depth=0.34, rot=staff_rot, segs=6, smooth=False)
    builder.cyl(mat_gold, center=xf(0, 0, 0.31), r_bot=0.028, r_top=0.034, depth=0.36, rot=staff_rot, segs=6, smooth=False)

    # Sculpted gold grip collars & flanged hilt rings framing grip and crown chalice
    for lz, r_b, r_t, h in [
        (-0.22, 0.040, 0.032, 0.034),
        (-0.04, 0.036, 0.036, 0.026),
        (0.14, 0.034, 0.046, 0.038),
        (0.32, 0.042, 0.038, 0.026),
        (0.475, 0.044, 0.060, 0.048),
    ]:
        builder.cyl(mat_gold, center=xf(0, 0, lz), r_bot=r_b, r_top=r_t, depth=h, rot=staff_rot, segs=6, smooth=False)

    # Gold diamond pommel cap anchoring detached prism
    builder.crystal(
        mat_gold,
        center=xf(0, 0, -0.39),
        length=0.075,
        radius=0.028,
        rot=staff_rot,
        sides=4,
        asym=0.42,
    )

    # Mid-shaft diamond crystal node framed inside hilt flange
    builder.crystal(
        mat_violet,
        center=xf(0, -0.032, 0.14),
        length=0.105,
        radius=0.026,
        rot=staff_rot,
        sides=4,
        asym=0.50,
    )

    # Small orbiting crystal guard shards hovering around the upper flanged hilt
    for shard_i in range(3):
        ang = shard_i * (2.0 * math.pi / 3.0) + (0.45 if side > 0 else -0.45)
        ox = math.cos(ang) * 0.095
        oy = math.sin(ang) * 0.095
        sh_rot = (tilt @ Euler((math.sin(ang) * 0.22, -math.cos(ang) * 0.22, 0.0), "XYZ").to_matrix()).to_euler("XYZ")
        builder.crystal(
            mat_violet,
            center=xf(ox, oy, 0.44 + (shard_i % 2) * 0.035),
            length=0.115,
            radius=0.020,
            rot=tuple(sh_rot),
            sides=4,
            asym=0.60,
        )

    # Ornate cupped gold fork-crown holding top crystal spearhead
    for prong_s in (-1, 1):
        prong_pts = [
            xf(prong_s * 0.018, 0.0, 0.49),
            xf(prong_s * 0.072, 0.0, 0.57),
            xf(prong_s * 0.082, 0.0, 0.67),
            xf(prong_s * 0.060, 0.0, 0.77),
        ]
        builder.tube(mat_gold, prong_pts, [0.023, 0.021, 0.017, 0.008], segs=5, cap_ends=True, smooth=False)
        barb_pts = [
            xf(prong_s * 0.070, 0.0, 0.58),
            xf(prong_s * 0.088, 0.0, 0.625),
        ]
        builder.tube(mat_gold, barb_pts, [0.013, 0.005], segs=4, cap_ends=True, smooth=False)

    # Crown base gem facing front (-Y)
    builder.crystal(
        mat_violet,
        center=xf(0, -0.026, 0.52),
        length=0.095,
        radius=0.024,
        rot=staff_rot,
        sides=4,
        asym=0.50,
    )

    # Hero glowing faceted violet crystal spearhead (tip reaches world Z ~ 2.28m)
    builder.crystal(
        mat_violet,
        center=xf(0, 0, 0.725),
        length=0.415,
        radius=0.072,
        rot=staff_rot,
        sides=6,
        asym=0.62,
    )
    for sh_s in (-1, 1):
        sh_rot = (tilt @ Euler((0.0, sh_s * 0.18, 0.0), "XYZ").to_matrix()).to_euler("XYZ")
        builder.crystal(
            mat_violet,
            center=xf(sh_s * 0.042, 0.0, 0.66),
            length=0.145,
            radius=0.022,
            rot=tuple(sh_rot),
            sides=4,
            asym=0.65,
        )

    # Hovering detached violet prism cleanly below gold pommel (lowest tip Z ~ 0.72m)
    builder.crystal(
        mat_violet,
        center=xf(0, 0, -0.495),
        length=0.155,
        radius=0.036,
        rot=staff_rot,
        sides=6,
        asym=0.45,
    )
    for sh_s in (-1, 1):
        builder.crystal(
            mat_violet,
            center=xf(sh_s * 0.040, -0.008, -0.455),
            length=0.070,
            radius=0.014,
            rot=staff_rot,
            sides=4,
            asym=0.45,
        )


def build(col_general, col_plinths, offset_x=0.0, include_plinth=False):
    """Build The Ley-Warden (focus) modular hierarchy and optional showcase plinth."""
    key = "focus"

    # Palette (glTF-safe Principled BSDF materials via kit.make_mat)
    m_white = make_mat("Mat_Focus_White", "#F2F0FA", roughness=0.58, metallic=0.05)
    m_gold = make_mat("Mat_Focus_Gold", "#D9B664", roughness=0.28, metallic=0.90)
    m_violet = make_mat(
        "Mat_Focus_Violet",
        "#7A0DFF",
        roughness=0.16,
        coat=0.8,
        emission_hex="#8814FF",
        emission_strength=2.4,
    )
    m_violet_soft = make_mat(
        "Mat_Focus_RobesTrim",
        "#5210C0",
        roughness=0.35,
        emission_hex="#6812E0",
        emission_strength=1.5,
    )
    m_skin = make_mat("Mat_Focus_Hand", "#A89BB8", roughness=0.55)
    m_plinth = make_mat("Mat_Focus_Plinth", "#2D2A36", roughness=0.78)

    root, _aura = create_general_rig(col_general, key)
    root.location.x = offset_x

    # =========================================================================
    # 1. Mesh_Body_focus
    # =========================================================================
    body = MultiMatMeshBuilder(f"Mesh_Body_{key}", col_general, parent=root)

    # --- Floating pointed alabaster ceremonial skirt/robe (lowest tip Z = 0.36m) ---
    skirt_rings = [
        (0.57, 0.065, 0.050, 0.0, 0.00),
        (0.72, 0.295, 0.205, 0.0, 0.01),
        (0.90, 0.255, 0.175, 0.0, 0.01),
        (1.08, 0.205, 0.145, 0.0, 0.00),
        (1.24, 0.142, 0.106, 0.0, 0.00),
    ]
    body.loft(m_white, skirt_rings, segs=10, cap_bottom=True, cap_top=True, smooth=True)

    # Luminous violet lower energy lining peeking out cleanly underneath the white hem
    liner_rings = [
        (0.49, 0.048, 0.036, 0.0, 0.00),
        (0.67, 0.255, 0.172, 0.0, 0.01),
        (0.77, 0.235, 0.155, 0.0, 0.01),
    ]
    body.loft(m_violet_soft, liner_rings, segs=10, cap_bottom=True, cap_top=True, smooth=False)

    # Primary central hovering violet crystal tip (exact bottom vertex Z = 0.360!)
    body.crystal(
        m_violet,
        center=(0.0, -0.02, 0.52),
        length=0.32,
        radius=0.088,
        rot=(0.0, 0.0, math.pi / 6.0),
        sides=6,
        asym=0.50,
    )

    # Bolder scalloped crystal shard clusters along bottom floating hem (all tips >= 0.43m)
    hem_crystals = [
        # (x, y, z, length, radius, tilt_y, mat)
        (-0.085, -0.055, 0.56, 0.24, 0.052, 0.16, m_violet),
        (0.085, -0.055, 0.56, 0.24, 0.052, -0.16, m_violet),
        (-0.185, -0.085, 0.59, 0.24, 0.060, 0.14, m_violet),
        (0.185, -0.085, 0.59, 0.24, 0.060, -0.14, m_violet),
        (-0.245, -0.035, 0.64, 0.19, 0.044, 0.28, m_violet_soft),
        (0.245, -0.035, 0.64, 0.19, 0.044, -0.28, m_violet_soft),
        (-0.245, 0.065, 0.65, 0.21, 0.052, 0.18, m_violet_soft),
        (0.245, 0.065, 0.65, 0.21, 0.052, -0.18, m_violet_soft),
        (-0.11, 0.12, 0.61, 0.20, 0.044, 0.12, m_violet_soft),
        (0.11, 0.12, 0.61, 0.20, 0.044, -0.12, m_violet_soft),
        (0.0, 0.15, 0.59, 0.23, 0.056, 0.0, m_violet_soft),
    ]
    for hx, hy, hz, hlen, hrad, htilt, hmat in hem_crystals:
        body.crystal(
            hmat,
            center=(hx, hy, hz),
            length=hlen,
            radius=hrad,
            rot=(0.04, htilt, 0.0),
            sides=6,
            asym=0.50,
        )

    # Long front central pointed tabard panel + exact matched gold border + violet gem
    tabard_pts = [
        (-0.075, 0.29),
        (0.075, 0.29),
        (0.095, -0.11),
        (0.0, -0.29),
        (-0.095, -0.11),
    ]
    tab_center = (0.0, -0.186, 0.95)
    tab_rot = (math.pi * 0.5 - 0.14, 0.0, 0.0)
    body.poly_prism(
        m_white,
        tabard_pts,
        z0=-0.013,
        z1=0.013,
        center=tab_center,
        rot=tab_rot,
        bevel=0.0,
        smooth=False,
    )
    tab_edge = _xf_pts_2d(tabard_pts, 0.008, tab_center, tab_rot)
    body.tube(m_gold, [tab_edge[0], tab_edge[4], tab_edge[3]], [0.015, 0.016, 0.015], segs=4, cap_ends=True, smooth=False)
    body.tube(m_gold, [tab_edge[1], tab_edge[2], tab_edge[3]], [0.015, 0.016, 0.015], segs=4, cap_ends=True, smooth=False)
    # Center vertical gold filigree spine on front tabard
    tab_spine = _xf_pts_2d([(0.0, 0.22), (0.0, -0.10)], -0.016, tab_center, tab_rot)
    body.tube(m_gold, tab_spine, [0.011, 0.010], segs=4, cap_ends=True, smooth=False)
    tab_gem_pos = _xf_pts_2d([(0.0, -0.165)], -0.022, tab_center, tab_rot)[0]
    body.box(
        m_gold,
        center=(tab_gem_pos[0], tab_gem_pos[1] + 0.008, tab_gem_pos[2]),
        size=(0.068, 0.024, 0.068),
        rot=(0.14, math.pi * 0.25, 0.0),
        bevel=0.0,
        smooth=False,
    )
    body.crystal(
        m_violet,
        center=tab_gem_pos,
        length=0.108,
        radius=0.028,
        rot=(0.14, 0.0, 0.0),
        sides=4,
        asym=0.50,
    )

    # Flanking sculpted hip tasset armor panels & vertical gold hem trim
    cuff_filigree_loops = []
    for side in (-1, 1):
        tasset_pts = [
            (-0.065, 0.16),
            (0.065, 0.14),
            (0.092, -0.15),
            (-0.055, -0.08),
        ]
        if side < 0:
            tasset_pts = [(-x, y) for (x, y) in reversed(tasset_pts)]
        tas_center = (side * 0.215, -0.092, 1.075)
        tas_rot = (math.pi * 0.5 - 0.16, 0.0, side * 0.58)
        body.poly_prism(
            m_white,
            tasset_pts,
            z0=-0.013,
            z1=0.015,
            center=tas_center,
            rot=tas_rot,
            bevel=0.0,
            smooth=False,
        )
        tas_loop = _xf_pts_2d(tasset_pts, 0.008, tas_center, tas_rot)
        tas_loop.append(tas_loop[0])
        body.tube(m_gold, tas_loop, [0.015] * len(tas_loop), segs=4, cap_ends=False, smooth=False)

        # Inlaid hip-tasset gold diamond bezel & glowing violet gem
        tas_gem = _xf_pts_2d([(side * 0.01, -0.015)], -0.018, tas_center, tas_rot)[0]
        body.box(
            m_gold,
            center=(tas_gem[0], tas_gem[1] + 0.006, tas_gem[2]),
            size=(0.056, 0.022, 0.056),
            rot=(0.16, math.pi * 0.25, side * 0.58),
            bevel=0.0,
            smooth=False,
        )
        body.crystal(
            m_violet,
            center=tas_gem,
            length=0.072,
            radius=0.022,
            rot=(0.16, 0.0, side * 0.58),
            sides=4,
            asym=0.50,
        )

        # Sweeping front-side gold hem border rails along billowing skirt folds
        hem_trim = [
            (side * 0.11, -0.195, 0.73),
            (side * 0.23, -0.115, 0.65),
            (side * 0.30, 0.01, 0.74),
        ]
        body.tube(m_gold, hem_trim, [0.012, 0.014, 0.012], segs=4, cap_ends=True, smooth=False)

        # Long floating rear-shoulder ceremonial ribbon sashes
        _add_back_ribbon(body, side, m_white, m_gold, m_violet_soft, m_violet)

    # --- Slender sculpted torso & waist belt ---
    torso_rings = [
        (1.22, 0.136, 0.102, 0.0, 0.00),
        (1.38, 0.155, 0.112, 0.0, 0.00),
        (1.58, 0.195, 0.125, 0.0, -0.005),
        (1.72, 0.220, 0.116, 0.0, 0.00),
        (1.78, 0.095, 0.088, 0.0, 0.01),
    ]
    body.loft(m_white, torso_rings, segs=10, cap_bottom=True, cap_top=True, smooth=True)

    # Sculpted dark-and-gold belt dipping cleanly into central diamond buckle
    body.cyl(m_plinth, center=(0.0, 0.0, 1.26), r_bot=0.146, r_top=0.150, depth=0.072, segs=10, smooth=True)
    body.ring(m_gold, center=(0.0, 0.0, 1.294), major_r=0.138, minor_r=0.014, segs=10, profile_segs=4, smooth=False)
    body.ring(m_gold, center=(0.0, 0.0, 1.226), major_r=0.138, minor_r=0.014, segs=10, profile_segs=4, smooth=False)

    # Diamond belt bezel & glowing violet gem
    body.box(
        m_gold,
        center=(0.0, -0.142, 1.235),
        size=(0.098, 0.036, 0.098),
        rot=(0.0, math.pi * 0.25, 0.0),
        bevel=0.005,
        bevel_segs=1,
        smooth=False,
    )
    body.crystal(
        m_violet,
        center=(0.0, -0.162, 1.235),
        length=0.105,
        radius=0.032,
        rot=(0.0, 0.0, 0.0),
        sides=4,
        asym=0.50,
    )

    # --- Chest V-shaped gold tabard trim, inner chevron filigree, gorget & central diamond gem ---
    for side in (-1, 1):
        v_pts = [
            (0.0, -0.132, 1.445),
            (side * 0.115, -0.136, 1.565),
            (side * 0.205, -0.112, 1.665),
        ]
        body.tube(m_gold, v_pts, [0.018, 0.018, 0.017], segs=4, cap_ends=True, smooth=False)
        # Inner crisp gold geometric chevron echoing the main chest V
        v_inner = [
            (0.0, -0.136, 1.505),
            (side * 0.095, -0.134, 1.595),
        ]
        body.tube(m_gold, v_inner, [0.011, 0.010], segs=4, cap_ends=True, smooth=False)
        gorget_pts = [
            (0.0, -0.136, 1.655),
            (side * 0.135, -0.122, 1.695),
            (side * 0.175, 0.00, 1.745),
        ]
        body.tube(m_gold, gorget_pts, [0.020, 0.019, 0.017], segs=4, cap_ends=True, smooth=False)

    body.box(
        m_gold,
        center=(0.0, -0.134, 1.608),
        size=(0.072, 0.028, 0.072),
        rot=(0.0, math.pi * 0.25, 0.0),
        bevel=0.004,
        bevel_segs=1,
        smooth=False,
    )
    body.crystal(
        m_violet,
        center=(0.0, -0.148, 1.608),
        length=0.078,
        radius=0.024,
        rot=(0.0, 0.0, 0.0),
        sides=4,
        asym=0.50,
    )

    # --- Broad pointed winged shoulder pauldrons ---
    for side in (-1, 1):
        _add_pauldron(body, side, m_white, m_gold, m_violet)

    # --- Shadowed inner neck/cowl recess, tall hooded alabaster cowl & crystal mask ---
    body.cyl(m_plinth, center=(0.0, 0.012, 1.905), r_bot=0.088, r_top=0.082, depth=0.33, segs=10, smooth=True)
    _add_hood_shell(body, m_white, m_gold, m_violet)
    _add_faceted_mask(body, m_violet, center=(0.0, -0.072, 1.975), h=0.225, w=0.145, d=0.056)

    # --- Outstretched draped sleeves & open lavender-grey hands ---
    for side in (-1, 1):
        cuff_filigree_loops.append(_add_sleeve_and_hand(body, side, m_white, m_gold, m_skin, m_plinth))

    # --- Two clean symmetric concentric tilted arcane-violet focus rings ---
    _add_focus_rings(body, m_violet, m_violet_soft, m_gold)

    body.finalize()

    # =========================================================================
    # 2. Mesh_Weapon_focus (dual symmetrical hovering crystal staves)
    # =========================================================================
    weapon = MultiMatMeshBuilder(f"Mesh_Weapon_{key}", col_general, parent=root)
    for side in (-1, 1):
        _add_staff(weapon, side, m_gold, m_violet, m_violet_soft)
    weapon.finalize()

    # =========================================================================
    # 3. Rank1_Upgrade_focus (4 bold gold-framed violet rune shards + cuff filigree)
    # =========================================================================
    r1 = MultiMatMeshBuilder(f"Rank1_Upgrade_{key}", col_general, parent=root)
    r1_rad = 0.405
    r1_z = 1.245
    for i in range(4):
        ang = i * (math.pi * 0.5) + math.pi * 0.25
        nx = math.cos(ang) * r1_rad
        ny = math.sin(ang) * r1_rad
        # Slight graceful radial tilt outward
        tilt_x = math.sin(ang) * 0.16
        tilt_y = -math.cos(ang) * 0.16
        shard_rot = (tilt_x, tilt_y, ang)
        # Bold faceted hovering arcane-violet diamond rune shard
        r1.crystal(
            m_violet,
            center=(nx, ny, r1_z),
            length=0.235,
            radius=0.048,
            rot=shard_rot,
            sides=6,
            asym=0.54,
        )
        # Sculpted tilted gold bezel frame cradling the rune shard
        r1.ring(
            m_gold,
            center=(nx, ny, r1_z),
            major_r=0.068,
            minor_r=0.013,
            rot=(tilt_x + 0.36, tilt_y + 0.18, ang),
            segs=6,
            profile_segs=4,
            smooth=False,
        )
        # Crisp gold crown cap node above shard waist
        r1.box(
            m_gold,
            center=(nx * 1.01, ny * 1.01, r1_z + 0.072),
            size=(0.042, 0.042, 0.022),
            rot=(tilt_x, tilt_y, ang + math.pi * 0.25),
            bevel=0.0,
            smooth=False,
        )

    # Extra gold filigree cuff trim wrapping cleanly along each flared bell sleeve
    for f_loop in cuff_filigree_loops:
        pts_closed = list(f_loop) + [f_loop[0]]
        r1.tube(m_gold, pts_closed, [0.013] * len(pts_closed), segs=4, cap_ends=False, smooth=False)
    r1.finalize()

    # =========================================================================
    # 4. Rank2_Upgrade_focus (3 hovering arcane-violet focus crystals)
    # =========================================================================
    r2 = MultiMatMeshBuilder(f"Rank2_Upgrade_{key}", col_general, parent=root)
    rank2_crystals = [
        ((-0.46, -0.02, 2.08), 0.23, 0.056, (0.06, -0.18, 0.0)),
        ((0.46, -0.02, 2.08), 0.23, 0.056, (0.06, 0.18, 0.0)),
        ((0.0, 0.00, 2.46), 0.28, 0.068, (0.0, 0.0, 0.0)),
    ]
    for pos, clen, crad, crot in rank2_crystals:
        r2.crystal(m_violet, center=pos, length=clen, radius=crad, rot=crot, sides=6, asym=0.56)
        r2.ring(
            m_gold,
            center=pos,
            major_r=crad * 1.45,
            minor_r=0.010,
            rot=(crot[0] + 0.35, crot[1], crot[2]),
            segs=8,
            profile_segs=4,
            smooth=False,
        )
    r2.finalize()

    # =========================================================================
    # 5. Optional Studio Showcase Plinth
    # =========================================================================
    plinth = None
    if include_plinth:
        plinth = add_showcase_plinth(
            col_plinths,
            key,
            offset_x,
            radius=1.05,
            pattern="focus_runes",
            stone_mat=m_plinth,
            trim_mat=m_gold,
            emissive_mat=m_violet,
        )

    return {
        "key": key,
        "root": root,
        "anim_parts": {},
        "plinth": plinth,
    }
