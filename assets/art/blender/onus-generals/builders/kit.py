"""Shared glTF-safe bmesh sculpting toolkit for the 6 Onus Generals.

Coordinate & Rig Convention (enforced by all build_*.py modules):
- Local space centered at (0, 0, 0)
- Facing: -Y (front), +Z (up)
  - Character's RIGHT side is -X
  - Character's LEFT side is +X
- Feet / grounded base rest at Z = 0.0 (hover units float cleanly above Z = 0.0)
- Standard hierarchy exported to Bevy 0.19 glTF (.glb):
    General_Root   (Empty at (0,0,0))
    ├── Mesh_Body
    ├── Mesh_Weapon
    ├── Rank1_Upgrade
    ├── Rank2_Upgrade
    └── Aura_Anchor (Empty at (0,0,0.02))
"""

import math
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler


def srgb_to_linear(c):
    c = max(0.0, min(1.0, c))
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_str):
    h = hex_str.lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))


def make_mat(
    name,
    hex_color,
    roughness=0.5,
    metallic=0.0,
    coat=0.0,
    emission_hex=None,
    emission_strength=0.0,
    alpha=1.0,
):
    """Create or update a glTF-safe Principled BSDF material (direct constant inputs)."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    lin = hex_to_linear(hex_color)
    bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    if emission_hex is not None and emission_strength > 0.0:
        elin = hex_to_linear(emission_hex)
        bsdf.inputs["Emission Color"].default_value = (*elin, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    else:
        bsdf.inputs["Emission Strength"].default_value = 0.0
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
    mat.diffuse_color = (*lin, alpha)
    return mat


def _tag_new(bm, old_faces, mat_idx, smooth=True):
    for f in bm.faces:
        if f not in old_faces:
            f.material_index = mat_idx
            f.smooth = smooth


def _xform_verts(verts, center=(0, 0, 0), rot=(0, 0, 0)):
    rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
    trans_m = Matrix.Translation(Vector(center))
    mat = trans_m @ rot_m
    for v in verts:
        v.co = mat @ v.co


class MultiMatMeshBuilder:
    """Builds a single clean multi-material mesh with automatic face mat assignment."""

    def __init__(self, name, col, parent=None):
        self.name = name
        self.col = col
        self.parent = parent
        self.bm = bmesh.new()
        self.materials = []
        self._mat_map = {}

    def mat_idx(self, mat):
        key = mat.name
        if key not in self._mat_map:
            self._mat_map[key] = len(self.materials)
            self.materials.append(mat)
        return self._mat_map[key]

    def box(
        self,
        mat,
        center=(0, 0, 0),
        size=(1, 1, 1),
        rot=(0, 0, 0),
        taper_top=(1.0, 1.0),
        taper_bot=(1.0, 1.0),
        bevel=0.015,
        bevel_segs=2,
        smooth=True,
    ):
        add_sculpted_box(
            self.bm,
            self.mat_idx(mat),
            center=center,
            size=size,
            rot=rot,
            taper_top=taper_top,
            taper_bot=taper_bot,
            bevel=bevel,
            bevel_segs=bevel_segs,
            smooth=smooth,
        )

    def loft(self, mat, rings, segs=12, cap_bottom=True, cap_top=True, smooth=True, rot=(0, 0, 0), center=(0, 0, 0)):
        add_loft(
            self.bm,
            self.mat_idx(mat),
            rings=rings,
            segs=segs,
            cap_bottom=cap_bottom,
            cap_top=cap_top,
            smooth=smooth,
            rot=rot,
            center=center,
        )

    def tube(self, mat, points, radii, segs=8, cap_ends=True, smooth=True):
        add_tube_path(
            self.bm,
            self.mat_idx(mat),
            points=points,
            radii=radii,
            segs=segs,
            cap_ends=cap_ends,
            smooth=smooth,
        )

    def crystal(self, mat, center=(0, 0, 0), length=0.4, radius=0.08, rot=(0, 0, 0), sides=6, asym=0.65):
        add_crystal(
            self.bm,
            self.mat_idx(mat),
            center=center,
            length=length,
            radius=radius,
            rot=rot,
            sides=sides,
            asym=asym,
        )

    def ring(self, mat, center=(0, 0, 0), major_r=0.5, minor_r=0.04, rot=(0, 0, 0), segs=24, profile_segs=6, smooth=False):
        add_ring(
            self.bm,
            self.mat_idx(mat),
            center=center,
            major_r=major_r,
            minor_r=minor_r,
            rot=rot,
            segs=segs,
            profile_segs=profile_segs,
            smooth=smooth,
        )

    def arc(self, mat, center=(0, 0, 0), major_r=0.5, minor_r=0.04, start_ang=0.0, end_ang=math.pi, rot=(0, 0, 0), segs=16, profile_segs=6, smooth=False):
        add_arc(
            self.bm,
            self.mat_idx(mat),
            center=center,
            major_r=major_r,
            minor_r=minor_r,
            start_ang=start_ang,
            end_ang=end_ang,
            rot=rot,
            segs=segs,
            profile_segs=profile_segs,
            smooth=smooth,
        )

    def cyl(self, mat, center=(0, 0, 0), r_bot=0.1, r_top=0.1, depth=0.4, rot=(0, 0, 0), segs=16, bevel=0.0, smooth=True):
        add_cyl(
            self.bm,
            self.mat_idx(mat),
            center=center,
            r_bot=r_bot,
            r_top=r_top,
            depth=depth,
            rot=rot,
            segs=segs,
            bevel=bevel,
            smooth=smooth,
        )

    def sphere(self, mat, center=(0, 0, 0), radii=(0.15, 0.15, 0.15), rot=(0, 0, 0), u_segs=14, v_segs=10, smooth=True):
        add_dome_or_sphere(
            self.bm,
            self.mat_idx(mat),
            center=center,
            radii=radii,
            rot=rot,
            u_segs=u_segs,
            v_segs=v_segs,
            smooth=smooth,
        )

    def blade(self, mat, origin=(0, 0, 0), length=0.8, width=0.16, thickness=0.035, rot=(0, 0, 0)):
        add_blade(
            self.bm,
            self.mat_idx(mat),
            origin=origin,
            length=length,
            width=width,
            thickness=thickness,
            rot=rot,
        )

    def poly_prism(self, mat, pts_2d, z0, z1, center=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, smooth=False):
        add_poly_prism(
            self.bm,
            self.mat_idx(mat),
            pts_2d=pts_2d,
            z0=z0,
            z1=z1,
            center=center,
            rot=rot,
            bevel=bevel,
            smooth=smooth,
        )

    def finalize(self):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        self.bm.normal_update()
        mesh = bpy.data.meshes.new(self.name + "_Mesh")
        self.bm.to_mesh(mesh)
        self.bm.free()
        for mat in self.materials:
            mesh.materials.append(mat)
        obj = bpy.data.objects.new(self.name, mesh)
        self.col.objects.link(obj)
        if self.parent is not None:
            obj.parent = self.parent
        return obj


def add_sculpted_box(
    bm,
    mat_idx,
    center=(0, 0, 0),
    size=(1, 1, 1),
    rot=(0, 0, 0),
    taper_top=(1.0, 1.0),
    taper_bot=(1.0, 1.0),
    bevel=0.015,
    bevel_segs=2,
    smooth=True,
):
    old_faces = set(bm.faces)
    old_verts = set(bm.verts)
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    sx, sy, sz = size
    for v in verts:
        if v.co.z > 0:
            v.co.x *= sx * taper_top[0]
            v.co.y *= sy * taper_top[1]
        else:
            v.co.x *= sx * taper_bot[0]
            v.co.y *= sy * taper_bot[1]
        v.co.z *= sz
    if bevel > 0.0:
        edges = [e for e in bm.edges if e.verts[0] in verts and e.verts[1] in verts]
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            segments=bevel_segs,
            profile=0.55,
            affect="EDGES",
            clamp_overlap=True,
        )
    new_verts = [v for v in bm.verts if v not in old_verts]
    _xform_verts(new_verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_loft(bm, mat_idx, rings, segs=12, cap_bottom=True, cap_top=True, smooth=True, rot=(0, 0, 0), center=(0, 0, 0)):
    """Loft elliptical rings: each entry is (z, rx, ry, ox, oy) or (z, rx, ry)."""
    old_faces = set(bm.faces)
    created_verts = []
    ring_loops = []
    for entry in rings:
        if len(entry) == 3:
            z, rx, ry = entry
            ox, oy = 0.0, 0.0
        else:
            z, rx, ry, ox, oy = entry
        loop = []
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs
            v = bm.verts.new((ox + math.cos(ang) * rx, oy + math.sin(ang) * ry, z))
            loop.append(v)
            created_verts.append(v)
        ring_loops.append(loop)
    for r_i in range(len(ring_loops) - 1):
        a = ring_loops[r_i]
        b = ring_loops[r_i + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((a[i], a[ni], b[ni], b[i]))
    if cap_bottom and len(ring_loops) > 0:
        bm.faces.new(list(reversed(ring_loops[0])))
    if cap_top and len(ring_loops) > 0:
        bm.faces.new(ring_loops[-1])
    if center != (0, 0, 0) or rot != (0, 0, 0):
        _xform_verts(created_verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_tube_path(bm, mat_idx, points, radii, segs=8, cap_ends=True, smooth=True):
    """Sweep a tapered tube along 3D polyline points using parallel transport frames."""
    if len(points) < 2:
        return
    old_faces = set(bm.faces)
    pts = [Vector(p) for p in points]
    if isinstance(radii, (int, float)):
        rads = [float(radii)] * len(pts)
    else:
        rads = [float(r) for r in radii]

    tangents = []
    for i in range(len(pts)):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == len(pts) - 1:
            t = pts[-1] - pts[-2]
        else:
            t = (pts[i + 1] - pts[i]).normalized() + (pts[i] - pts[i - 1]).normalized()
        if t.length < 1e-6:
            t = Vector((0, 0, 1))
        tangents.append(t.normalized())

    up_ref = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.92 else Vector((1, 0, 0))
    normal = up_ref.cross(tangents[0]).normalized()
    ring_loops = []
    for i, (p, r, t) in enumerate(zip(pts, rads, tangents)):
        if i > 0:
            q = tangents[i - 1].rotation_difference(t)
            normal = (q @ normal).normalized()
        binormal = t.cross(normal).normalized()
        loop = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            offset = (normal * math.cos(ang) + binormal * math.sin(ang)) * r
            loop.append(bm.verts.new(p + offset))
        ring_loops.append(loop)

    for i in range(len(ring_loops) - 1):
        a = ring_loops[i]
        b = ring_loops[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            bm.faces.new((a[s], a[ns], b[ns], b[s]))
    if cap_ends:
        bm.faces.new(list(reversed(ring_loops[0])))
        bm.faces.new(ring_loops[-1])
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_crystal(bm, mat_idx, center=(0, 0, 0), length=0.4, radius=0.08, rot=(0, 0, 0), sides=6, asym=0.65):
    """Double-ended faceted crystal shard oriented along local +Z."""
    old_faces = set(bm.faces)
    z_top = length * asym
    z_bot = -length * (1.0 - asym)
    v_top = bm.verts.new((0, 0, z_top))
    v_bot = bm.verts.new((0, 0, z_bot))
    mid = []
    for i in range(sides):
        ang = 2.0 * math.pi * i / sides
        mid.append(bm.verts.new((math.cos(ang) * radius, math.sin(ang) * radius, 0.0)))
    for i in range(sides):
        ni = (i + 1) % sides
        bm.faces.new((mid[i], mid[ni], v_top))
        bm.faces.new((mid[ni], mid[i], v_bot))
    _xform_verts([v_top, v_bot] + mid, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=False)


def add_ring(bm, mat_idx, center=(0, 0, 0), major_r=0.5, minor_r=0.04, rot=(0, 0, 0), segs=24, profile_segs=6, smooth=False):
    """Torus ring in local XY plane."""
    old_faces = set(bm.faces)
    verts = []
    loops = []
    for i in range(segs):
        theta = 2.0 * math.pi * i / segs
        ct, st = math.cos(theta), math.sin(theta)
        loop = []
        for j in range(profile_segs):
            phi = 2.0 * math.pi * j / profile_segs
            r = major_r + math.cos(phi) * minor_r
            v = bm.verts.new((r * ct, r * st, math.sin(phi) * minor_r))
            loop.append(v)
            verts.append(v)
        loops.append(loop)
    for i in range(segs):
        ni = (i + 1) % segs
        for j in range(profile_segs):
            nj = (j + 1) % profile_segs
            bm.faces.new((loops[i][j], loops[ni][j], loops[ni][nj], loops[i][nj]))
    _xform_verts(verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_arc(bm, mat_idx, center=(0, 0, 0), major_r=0.5, minor_r=0.04, start_ang=0.0, end_ang=math.pi, rot=(0, 0, 0), segs=16, profile_segs=6, smooth=False):
    """Partial torus arc in local XY plane with capped ends."""
    old_faces = set(bm.faces)
    verts = []
    loops = []
    for i in range(segs + 1):
        t = i / segs
        theta = start_ang + (end_ang - start_ang) * t
        ct, st = math.cos(theta), math.sin(theta)
        loop = []
        for j in range(profile_segs):
            phi = 2.0 * math.pi * j / profile_segs
            r = major_r + math.cos(phi) * minor_r
            v = bm.verts.new((r * ct, r * st, math.sin(phi) * minor_r))
            loop.append(v)
            verts.append(v)
        loops.append(loop)
    for i in range(segs):
        for j in range(profile_segs):
            nj = (j + 1) % profile_segs
            bm.faces.new((loops[i][j], loops[i + 1][j], loops[i + 1][nj], loops[i][nj]))
    bm.faces.new(list(reversed(loops[0])))
    bm.faces.new(loops[-1])
    _xform_verts(verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_cyl(bm, mat_idx, center=(0, 0, 0), r_bot=0.1, r_top=0.1, depth=0.4, rot=(0, 0, 0), segs=16, bevel=0.0, smooth=True):
    old_faces = set(bm.faces)
    old_verts = set(bm.verts)
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=depth,
    )
    verts = ret["verts"]
    if bevel > 0.0:
        edges = [e for e in bm.edges if e.verts[0] in verts and e.verts[1] in verts and abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
        if edges:
            bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    new_verts = [v for v in bm.verts if v not in old_verts]
    _xform_verts(new_verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_dome_or_sphere(bm, mat_idx, center=(0, 0, 0), radii=(0.15, 0.15, 0.15), rot=(0, 0, 0), u_segs=14, v_segs=10, smooth=True):
    old_faces = set(bm.faces)
    ret = bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=1.0)
    verts = ret["verts"]
    rx, ry, rz = radii
    for v in verts:
        v.co.x *= rx
        v.co.y *= ry
        v.co.z *= rz
    _xform_verts(verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def add_blade(bm, mat_idx, origin=(0, 0, 0), length=0.8, width=0.16, thickness=0.035, rot=(0, 0, 0)):
    """Diamond-section sculpted weapon blade extending from origin along local +Z."""
    old_faces = set(bm.faces)
    w = width * 0.5
    t = thickness * 0.5
    v_base = bm.verts.new((0, 0, 0))
    v_tip = bm.verts.new((0, 0, length))
    r1 = [
        bm.verts.new((w * 0.72, 0, length * 0.22)),
        bm.verts.new((0, t, length * 0.22)),
        bm.verts.new((-w * 0.72, 0, length * 0.22)),
        bm.verts.new((0, -t, length * 0.22)),
    ]
    r2 = [
        bm.verts.new((w, 0, length * 0.58)),
        bm.verts.new((0, t * 0.85, length * 0.58)),
        bm.verts.new((-w, 0, length * 0.58)),
        bm.verts.new((0, -t * 0.85, length * 0.58)),
    ]
    for i in range(4):
        ni = (i + 1) % 4
        bm.faces.new((v_base, r1[ni], r1[i]))
        bm.faces.new((r1[i], r1[ni], r2[ni], r2[i]))
        bm.faces.new((r2[i], r2[ni], v_tip))
    _xform_verts([v_base, v_tip] + r1 + r2, center=origin, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=False)


def add_poly_prism(bm, mat_idx, pts_2d, z0, z1, center=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, smooth=False):
    """Extrude a convex/simple 2D polygon in XY from z0 to z1."""
    old_faces = set(bm.faces)
    old_verts = set(bm.verts)
    bot = [bm.verts.new((x, y, z0)) for (x, y) in pts_2d]
    top = [bm.verts.new((x, y, z1)) for (x, y) in pts_2d]
    n = len(pts_2d)
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((bot[i], bot[ni], top[ni], top[i]))
    if bevel > 0.0:
        verts_set = set(bot + top)
        edges = [e for e in bm.edges if e.verts[0] in verts_set and e.verts[1] in verts_set]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    new_verts = [v for v in bm.verts if v not in old_verts]
    _xform_verts(new_verts, center=center, rot=rot)
    _tag_new(bm, old_faces, mat_idx, smooth=smooth)


def create_general_rig(col, key):
    """Create the exact Bevy hierarchy at (0, 0, 0): General_Root + Aura_Anchor."""
    root = bpy.data.objects.new(f"General_Root_{key}", None)
    root.empty_display_size = 0.35
    col.objects.link(root)

    aura = bpy.data.objects.new(f"Aura_Anchor_{key}", None)
    aura.empty_display_size = 0.25
    aura.location = (0.0, 0.0, 0.02)
    col.objects.link(aura)
    aura.parent = root
    return root, aura


def add_showcase_plinth(col_plinths, key, offset_x, radius, pattern, stone_mat, trim_mat, emissive_mat, accent_emissive=None):
    """Create a dark chamfered circular studio plinth at (offset_x, 0, 0), top flush at Z=0.0."""
    builder = MultiMatMeshBuilder(f"Plinth_{key}", col_plinths)
    # Main stone disc (Z = -0.16 to 0.0)
    builder.cyl(stone_mat, center=(offset_x, 0.0, -0.085), r_bot=radius + 0.09, r_top=radius, depth=0.17, segs=32, bevel=0.025, smooth=True)
    # Outer metallic/trim rim collar
    builder.ring(trim_mat, center=(offset_x, 0.0, -0.015), major_r=radius - 0.02, minor_r=0.032, segs=32, profile_segs=6, smooth=False)

    # Faction-specific glowing aura inlay pattern flush at Z = 0.004
    em = emissive_mat
    em2 = accent_emissive if accent_emissive is not None else emissive_mat
    if pattern == "synthesis_3arc":
        # 1. Stepped rim, central iron medallion & recessed inner ember channel
        # Keep top reliefs low (Z <= 0.032) and outer tri-domain bands at r = 0.64..0.91*radius
        # so grounded sabatons (r ~= 0.25..0.42) never clip tall reliefs.
        builder.cyl(
            trim_mat,
            center=(offset_x, 0.0, 0.0005),
            r_bot=radius * 0.355,
            r_top=radius * 0.34,
            depth=0.009,
            segs=24,
            bevel=0.003,
            smooth=False,
        )
        builder.ring(
            trim_mat,
            center=(offset_x, 0.0, 0.006),
            major_r=radius * 0.365,
            minor_r=0.014,
            segs=28,
            profile_segs=6,
            smooth=False,
        )
        # 3 subtle radial divider ribs across inner medallion edge toward 98°, 220°, 342°
        div_degs = (98.0, 220.0, 342.0)
        for deg in div_degs:
            ang = math.radians(deg)
            rx = offset_x + math.cos(ang) * radius * 0.435
            ry = math.sin(ang) * radius * 0.435
            builder.box(
                trim_mat,
                center=(rx, ry, 0.0055),
                size=(radius * 0.14, 0.026, 0.010),
                rot=(0.0, 0.0, ang),
                bevel=0.002,
                smooth=False,
            )

        # Recessed glowing ember inner ring channel bordered by containment lips
        builder.ring(
            em,
            center=(offset_x, 0.0, 0.007),
            major_r=radius * 0.56,
            minor_r=0.028,
            segs=36,
            profile_segs=6,
            smooth=False,
        )
        builder.ring(
            trim_mat,
            center=(offset_x, 0.0, 0.010),
            major_r=radius * 0.515,
            minor_r=0.015,
            segs=36,
            profile_segs=6,
            smooth=False,
        )
        builder.ring(
            trim_mat,
            center=(offset_x, 0.0, 0.010),
            major_r=radius * 0.605,
            minor_r=0.015,
            segs=36,
            profile_segs=6,
            smooth=False,
        )

        # 3 chunky beveled steel divider clasps cleanly partitioning the 3 domains
        for deg in div_degs:
            ang = math.radians(deg)
            cx = offset_x + math.cos(ang) * radius * 0.77
            cy = math.sin(ang) * radius * 0.77
            builder.box(
                trim_mat,
                center=(cx, cy, 0.016),
                size=(radius * 0.28, 0.088, 0.032),
                rot=(0.0, 0.0, ang),
                taper_top=(0.86, 0.78),
                bevel=0.005,
                bevel_segs=1,
                smooth=False,
            )
            # Subtle recessed ember notch inside clasp spine
            builder.box(
                em,
                center=(cx, cy, 0.031),
                size=(radius * 0.14, 0.018, 0.008),
                rot=(0.0, 0.0, ang),
                bevel=0.0,
                smooth=False,
            )

        # 12 subtle radial beveled rim stone blocks along plinth outer lip
        for i in range(12):
            ang = i * (2.0 * math.pi / 12.0) + math.radians(15.0)
            bx = offset_x + math.cos(ang) * radius * 0.96
            by = math.sin(ang) * radius * 0.96
            builder.box(
                stone_mat,
                center=(bx, by, -0.012),
                size=(0.085, radius * 0.30, 0.044),
                rot=(0.0, 0.0, ang),
                taper_top=(0.84, 0.90),
                bevel=0.006,
                bevel_segs=1,
                smooth=False,
            )

        # 2. Domain 1 — MACHINE Gearwork Arc (104° to 214°, left / left-front)
        m_a0, m_a1 = math.radians(104.0), math.radians(214.0)
        builder.arc(
            trim_mat,
            center=(offset_x, 0.0, 0.012),
            major_r=radius * 0.78,
            minor_r=0.036,
            start_ang=m_a0,
            end_ang=m_a1,
            segs=18,
            profile_segs=6,
            smooth=False,
        )
        builder.arc(
            stone_mat,
            center=(offset_x, 0.0, 0.009),
            major_r=radius * 0.68,
            minor_r=0.022,
            start_ang=m_a0 + 0.02,
            end_ang=m_a1 - 0.02,
            segs=16,
            profile_segs=6,
            smooth=False,
        )
        # 9 bold raised cogwheel teeth alternating along inner & outer edge
        for i in range(9):
            t = (i + 0.5) / 9.0
            ang = m_a0 + (m_a1 - m_a0) * t
            outer = (i % 2 == 0)
            r_tooth = radius * (0.855 if outer else 0.695)
            tx = offset_x + math.cos(ang) * r_tooth
            ty = math.sin(ang) * r_tooth
            builder.box(
                trim_mat,
                center=(tx, ty, 0.018),
                size=(0.095, 0.072, 0.024),
                rot=(0.0, 0.0, ang),
                taper_top=(0.76, 0.78),
                bevel=0.003,
                bevel_segs=1,
                smooth=False,
            )
        # 5 rivet cylinders along the gear spine
        for i in range(5):
            t = (i + 0.5) / 5.0
            ang = m_a0 + (m_a1 - m_a0) * t
            rx = offset_x + math.cos(ang) * radius * 0.78
            ry = math.sin(ang) * radius * 0.78
            builder.cyl(
                em2,
                center=(rx, ry, 0.030),
                r_bot=0.018,
                r_top=0.014,
                depth=0.018,
                segs=6,
                smooth=False,
            )

        # 3. Domain 2 — ENERGY Magma-Circuit Arc (226° to 336°, front-center facing camera)
        e_a0, e_a1 = math.radians(226.0), math.radians(336.0)
        # Fractured dark stone arc backing slabs
        builder.arc(
            stone_mat,
            center=(offset_x, 0.0, 0.006),
            major_r=radius * 0.76,
            minor_r=0.042,
            start_ang=e_a0,
            end_ang=math.radians(249.0),
            segs=6,
            profile_segs=6,
            smooth=False,
        )
        builder.arc(
            stone_mat,
            center=(offset_x, 0.0, 0.006),
            major_r=radius * 0.76,
            minor_r=0.042,
            start_ang=math.radians(255.0),
            end_ang=math.radians(305.0),
            segs=10,
            profile_segs=6,
            smooth=False,
        )
        builder.arc(
            stone_mat,
            center=(offset_x, 0.0, 0.006),
            major_r=radius * 0.76,
            minor_r=0.042,
            start_ang=math.radians(311.0),
            end_ang=e_a1,
            segs=6,
            profile_segs=6,
            smooth=False,
        )
        # Two jagged blazing ember magma cracks meandering from inner ring (r=0.56) to r=0.94
        for crack_deg, skew in ((252.0, 1.0), (308.0, -1.0)):
            ca = math.radians(crack_deg)
            cpts = [
                (offset_x + math.cos(ca) * radius * 0.56, math.sin(ca) * radius * 0.56, 0.011),
                (offset_x + math.cos(ca + skew * 0.055) * radius * 0.67, math.sin(ca + skew * 0.055) * radius * 0.67, 0.012),
                (offset_x + math.cos(ca - skew * 0.045) * radius * 0.78, math.sin(ca - skew * 0.045) * radius * 0.78, 0.012),
                (offset_x + math.cos(ca + skew * 0.035) * radius * 0.87, math.sin(ca + skew * 0.035) * radius * 0.87, 0.011),
                (offset_x + math.cos(ca - skew * 0.015) * radius * 0.94, math.sin(ca - skew * 0.015) * radius * 0.94, 0.008),
            ]
            builder.tube(em, cpts, [0.024, 0.021, 0.018, 0.014, 0.008], segs=5, cap_ends=True, smooth=False)

        # Stepped angular glowing ember circuit traces (r = 0.71 & 0.81 + radial doglegs)
        for c_r, ca0, ca1 in (
            (0.71, 232.0, 248.0),
            (0.81, 260.0, 276.0),
            (0.71, 276.0, 290.0),
            (0.81, 290.0, 303.0),
            (0.71, 316.0, 331.0),
        ):
            builder.arc(
                em,
                center=(offset_x, 0.0, 0.013),
                major_r=radius * c_r,
                minor_r=0.012,
                start_ang=math.radians(ca0),
                end_ang=math.radians(ca1),
                segs=6,
                profile_segs=4,
                smooth=False,
            )
        for dog_deg in (276.0, 290.0, 323.5):
            da = math.radians(dog_deg)
            dx = offset_x + math.cos(da) * radius * 0.76
            dy = math.sin(da) * radius * 0.76
            builder.box(
                em,
                center=(dx, dy, 0.013),
                size=(radius * 0.115, 0.020, 0.012),
                rot=(0.0, 0.0, da),
                bevel=0.0,
                smooth=False,
            )
        # 3 inlaid glowing diamond energy nodes
        for n_deg, n_r in ((240.0, 0.81), (281.0, 0.82), (324.0, 0.81)):
            na = math.radians(n_deg)
            nx = offset_x + math.cos(na) * radius * n_r
            ny = math.sin(na) * radius * n_r
            builder.crystal(
                em,
                center=(nx, ny, 0.014),
                length=0.095,
                radius=0.026,
                rot=(math.pi * 0.5, 0.0, na),
                sides=4,
                asym=0.5,
            )

        # 4. Domain 3 — FLESH Braided Bone-Vine Knotwork Arc (-12° to 92°, front-right / right)
        f_a0, f_a1 = math.radians(-12.0), math.radians(92.0)
        builder.arc(
            em2,
            center=(offset_x, 0.0, 0.010),
            major_r=radius * 0.77,
            minor_r=0.034,
            start_ang=f_a0,
            end_ang=f_a1,
            segs=18,
            profile_segs=6,
            smooth=False,
        )
        # Thin dark steel containment ridges framing inner & outer bone band
        builder.arc(
            trim_mat,
            center=(offset_x, 0.0, 0.010),
            major_r=radius * 0.68,
            minor_r=0.014,
            start_ang=f_a0,
            end_ang=f_a1,
            segs=18,
            profile_segs=4,
            smooth=False,
        )
        builder.arc(
            trim_mat,
            center=(offset_x, 0.0, 0.010),
            major_r=radius * 0.86,
            minor_r=0.014,
            start_ang=f_a0,
            end_ang=f_a1,
            segs=18,
            profile_segs=4,
            smooth=False,
        )
        # Intertwined braided double-strand bone-vine knotwork (~3.5 crossings!)
        n_weave = 28
        strand_a = []
        strand_b = []
        for i in range(n_weave + 1):
            t = i / n_weave
            ang = f_a0 + (f_a1 - f_a0) * t
            phase = t * math.pi * 3.5
            r_a = radius * (0.77 + 0.065 * math.sin(phase))
            z_a = 0.020 + 0.010 * math.cos(phase)
            r_b = radius * (0.77 - 0.065 * math.sin(phase))
            z_b = 0.020 - 0.010 * math.cos(phase)
            strand_a.append((offset_x + math.cos(ang) * r_a, math.sin(ang) * r_a, z_a))
            strand_b.append((offset_x + math.cos(ang) * r_b, math.sin(ang) * r_b, z_b))
        builder.tube(em2, strand_a, 0.021, segs=6, cap_ends=True, smooth=True)
        builder.tube(em2, strand_b, 0.021, segs=6, cap_ends=True, smooth=True)

        # Curved small bone claw clasps framing both ends of the bone-vine arc
        for end_ang, dir_s in ((f_a0 + 0.03, 1.0), (f_a1 - 0.03, -1.0)):
            for r_off, s_sign in ((0.695, 1.0), (0.845, -1.0)):
                p0 = (
                    offset_x + math.cos(end_ang) * radius * r_off,
                    math.sin(end_ang) * radius * r_off,
                    0.016,
                )
                p1 = (
                    offset_x + math.cos(end_ang + dir_s * 0.06) * radius * (r_off + s_sign * 0.038),
                    math.sin(end_ang + dir_s * 0.06) * radius * (r_off + s_sign * 0.038),
                    0.026,
                )
                p2 = (
                    offset_x + math.cos(end_ang + dir_s * 0.11) * radius * (r_off + s_sign * 0.055),
                    math.sin(end_ang + dir_s * 0.11) * radius * (r_off + s_sign * 0.055),
                    0.016,
                )
                builder.tube(em2, [p0, p1, p2], [0.022, 0.016, 0.008], segs=5, cap_ends=True, smooth=False)
    elif pattern == "bulwark_hex":
        # 7 tiled beveled hexagonal flagstones separated by glowing recessed amber-gold channels
        # Keep top surface low & flat (Z <= 0.010 inside boot zone) so sabatons sit flush at Z = 0.0!
        def _hex_pts(cx_off, cy_off, r_hex):
            return [
                (cx_off + math.cos(math.radians(60 * k + 30)) * r_hex, cy_off + math.sin(math.radians(60 * k + 30)) * r_hex)
                for k in range(6)
            ]

        # Glowing amber recessed mortar disc beneath the hex tiles
        # Tightly packed hex tiles (~85% dark stone!) leave razor-thin crisp molten amber seams
        builder.cyl(
            em,
            center=(offset_x, 0.0, 0.001),
            r_bot=radius * 0.85,
            r_top=radius * 0.85,
            depth=0.006,
            segs=32,
            smooth=False,
        )
        # Larger central hex tile (r_hex=0.335 leaves crisp narrow seam around center)
        builder.poly_prism(
            stone_mat,
            pts_2d=_hex_pts(offset_x, 0.0, radius * 0.335),
            z0=-0.002,
            z1=0.009,
            bevel=0.004,
            smooth=False,
        )
        # 6 tightly fitted outer hex tiles + outer dark corner filler wedges (zero crossed rings!)
        for i in range(6):
            ang = math.radians(60 * i)
            hx = offset_x + math.cos(ang) * radius * 0.595
            hy = math.sin(ang) * radius * 0.595
            builder.poly_prism(
                stone_mat,
                pts_2d=_hex_pts(hx, hy, radius * 0.305),
                z0=-0.002,
                z1=0.009,
                bevel=0.004,
                smooth=False,
            )
            # Subtle outer dark armor wedge covering outside perimeter so amber seam stays tight & circular
            wx = offset_x + math.cos(ang + math.radians(30.0)) * radius * 0.84
            wy = math.sin(ang + math.radians(30.0)) * radius * 0.84
            builder.box(
                stone_mat,
                center=(wx, wy, 0.003),
                size=(radius * 0.22, radius * 0.38, 0.012),
                rot=(0.0, 0.0, ang + math.radians(30.0)),
                bevel=0.003,
                bevel_segs=1,
                smooth=False,
            )
            # Small brass corner rivet inset on each outer hex tile
            rx = offset_x + math.cos(ang) * radius * 0.67
            ry = math.sin(ang) * radius * 0.67
            builder.cyl(
                trim_mat,
                center=(rx, ry, 0.012),
                r_bot=0.022,
                r_top=0.017,
                depth=0.010,
                segs=6,
                smooth=False,
            )
        # Thin crisp outer circular amber containment ring (no mismatched rotated hexagon overlap!)
        builder.ring(em, center=(offset_x, 0.0, 0.008), major_r=radius * 0.855, minor_r=0.014, segs=36, profile_segs=6)
        # Heavy bolted brass outer gear rim (12 chunky lugs + 12 brass rivets + chevron plates)
        for i in range(12):
            ang = i * (2.0 * math.pi / 12.0)
            lx = offset_x + math.cos(ang) * radius * 0.94
            ly = math.sin(ang) * radius * 0.94
            builder.box(
                trim_mat,
                center=(lx, ly, 0.004),
                size=(0.125, radius * 0.24, 0.036),
                rot=(0.0, 0.0, ang),
                taper_top=(0.82, 0.86),
                bevel=0.006,
                bevel_segs=1,
                smooth=False,
            )
            builder.cyl(
                trim_mat,
                center=(offset_x + math.cos(ang) * radius * 0.915, math.sin(ang) * radius * 0.915, 0.026),
                r_bot=0.018,
                r_top=0.015,
                depth=0.014,
                segs=6,
                smooth=False,
            )
            # Subtle chevron rim plate between lugs
            ang_m = ang + math.pi / 12.0
            cx = offset_x + math.cos(ang_m) * radius * 0.955
            cy = math.sin(ang_m) * radius * 0.955
            builder.box(
                stone_mat,
                center=(cx, cy, -0.006),
                size=(0.08, radius * 0.20, 0.030),
                rot=(0.0, 0.0, ang_m),
                bevel=0.004,
                bevel_segs=1,
                smooth=False,
            )
    elif pattern == "frenzy_cracks":
        # Inner recessed glowing emerald pool ring + dark central slab
        builder.cyl(
            stone_mat,
            center=(offset_x, 0.0, 0.001),
            r_bot=radius * 0.51,
            r_top=radius * 0.50,
            depth=0.008,
            segs=24,
            smooth=False,
        )
        builder.ring(em, center=(offset_x, 0.0, 0.007), major_r=radius * 0.54, minor_r=0.028, segs=24, profile_segs=6)
        # 8 fractured dark-stone outer ring segments split by jagged branching bio-emerald fissures
        for i in range(8):
            a0 = i * (math.pi / 4.0) + 0.09
            a1 = (i + 1) * (math.pi / 4.0) - 0.09
            builder.arc(
                stone_mat,
                center=(offset_x, 0.0, 0.005),
                major_r=radius * 0.74,
                minor_r=0.036,
                start_ang=a0,
                end_ang=a1,
                segs=5,
                profile_segs=6,
                smooth=False,
            )
            ang = i * (math.pi / 4.0)
            pts = [
                (offset_x + math.cos(ang) * radius * 0.52, math.sin(ang) * radius * 0.52, 0.008),
                (offset_x + math.cos(ang + 0.10) * radius * 0.68, math.sin(ang + 0.10) * radius * 0.68, 0.010),
                (offset_x + math.cos(ang - 0.06) * radius * 0.82, math.sin(ang - 0.06) * radius * 0.82, 0.010),
                (offset_x + math.cos(ang + 0.02) * radius * 0.92, math.sin(ang + 0.02) * radius * 0.92, 0.008),
            ]
            builder.tube(em, pts, [0.026, 0.022, 0.016, 0.009], segs=5, cap_ends=True, smooth=False)
            # Short branching side fissure
            b_ang = ang + (0.14 if i % 2 == 0 else -0.14)
            b_pts = [
                (offset_x + math.cos(ang + 0.10) * radius * 0.68, math.sin(ang + 0.10) * radius * 0.68, 0.009),
                (offset_x + math.cos(b_ang) * radius * 0.79, math.sin(b_ang) * radius * 0.79, 0.009),
            ]
            builder.tube(em, b_pts, [0.015, 0.007], segs=4, cap_ends=True, smooth=False)

        # 4 creeping organic dark-chitin root tendrils clutching outer rim (between claw tips)
        for ang_deg in (48.0, 148.0, 228.0, 312.0):
            ang = math.radians(ang_deg)
            tpts = [
                (offset_x + math.cos(ang - 0.18) * radius * 0.86, math.sin(ang - 0.18) * radius * 0.86, 0.012),
                (offset_x + math.cos(ang) * radius * 0.98, math.sin(ang) * radius * 0.98, 0.016),
                (offset_x + math.cos(ang + 0.16) * radius * 1.03, math.sin(ang + 0.16) * radius * 1.03, -0.045),
                (offset_x + math.cos(ang + 0.24) * radius * 1.07, math.sin(ang + 0.24) * radius * 1.07, -0.12),
            ]
            builder.tube(trim_mat, tpts, [0.028, 0.026, 0.020, 0.010], segs=6, cap_ends=True, smooth=True)

        # 8 small angled bleached-bone rim thorn spurs around outer lip (clear of claw zones!)
        for i in range(8):
            ang = i * (math.pi / 4.0) + math.pi / 8.0
            sx = offset_x + math.cos(ang) * radius * 0.965
            sy = math.sin(ang) * radius * 0.965
            builder.crystal(
                em2,
                center=(sx, sy, 0.024),
                length=0.115,
                radius=0.024,
                rot=(math.sin(ang) * 0.45, -math.cos(ang) * 0.45, ang),
                sides=5,
                asym=0.72,
            )
    elif pattern == "focus_runes":
        # Stepped dark-slate sanctum disc + gold bevel collar
        builder.cyl(
            stone_mat,
            center=(offset_x, 0.0, 0.002),
            r_bot=radius * 0.88,
            r_top=radius * 0.86,
            depth=0.012,
            segs=32,
            bevel=0.006,
            smooth=False,
        )
        builder.ring(trim_mat, center=(offset_x, 0.0, 0.010), major_r=radius * 0.875, minor_r=0.022, segs=32, profile_segs=6, smooth=False)
        # Double concentric glowing arcane-violet rune rings + inner arcane ring
        builder.ring(em, center=(offset_x, 0.0, 0.011), major_r=radius * 0.80, minor_r=0.024, segs=36, profile_segs=6)
        builder.ring(em, center=(offset_x, 0.0, 0.011), major_r=radius * 0.58, minor_r=0.020, segs=32, profile_segs=6)
        builder.ring(em, center=(offset_x, 0.0, 0.011), major_r=radius * 0.34, minor_r=0.018, segs=24, profile_segs=6)
        # Interlocking 6-point Star-of-Ley hexagram + inner arcane triangle
        builder.ring(em, center=(offset_x, 0.0, 0.012), major_r=radius * 0.58, minor_r=0.018, segs=3, profile_segs=4)
        builder.ring(em, center=(offset_x, 0.0, 0.012), major_r=radius * 0.58, minor_r=0.018, rot=(0.0, 0.0, math.pi), segs=3, profile_segs=4)
        builder.ring(trim_mat, center=(offset_x, 0.0, 0.011), major_r=radius * 0.33, minor_r=0.012, rot=(0.0, 0.0, math.pi / 6.0), segs=3, profile_segs=4)
        # 12 carved angular glowing violet glyph bars inlaid evenly around outer track (r=0.69)
        for i in range(12):
            ang = i * (2.0 * math.pi / 12.0)
            gx = offset_x + math.cos(ang) * radius * 0.69
            gy = math.sin(ang) * radius * 0.69
            builder.box(
                em,
                center=(gx, gy, 0.012),
                size=(0.095 if i % 2 == 0 else 0.062, 0.022, 0.010),
                rot=(0.0, 0.0, ang + (math.pi * 0.5 if i % 3 == 0 else 0.0)),
                bevel=0.0,
                smooth=False,
            )
        # 4 low upright faceted violet crystal boundary pylons on outer rim (Ley-Warden hovers cleanly at Z>=0.36!)
        for deg in (45.0, 135.0, 225.0, 315.0):
            ang = math.radians(deg)
            px = offset_x + math.cos(ang) * radius * 0.93
            py = math.sin(ang) * radius * 0.93
            builder.cyl(
                trim_mat,
                center=(px, py, 0.024),
                r_bot=0.072,
                r_top=0.056,
                depth=0.052,
                segs=6,
                smooth=False,
            )
            builder.crystal(
                em,
                center=(px, py, 0.115),
                length=0.22,
                radius=0.048,
                rot=(0.0, 0.0, ang),
                sides=6,
                asym=0.68,
            )
    elif pattern == "logistics_compass":
        # Forged dark-steel & guild-gold nautical compass plinth (fully visible under hovering chariot!)
        builder.ring(trim_mat, center=(offset_x, 0.0, 0.010), major_r=radius * 0.86, minor_r=0.032, segs=36, profile_segs=6, smooth=False)
        builder.ring(em, center=(offset_x, 0.0, 0.008), major_r=radius * 0.56, minor_r=0.024, segs=32, profile_segs=6)
        # Recessed central cyan-lit brass ring hub
        builder.cyl(em, center=(offset_x, 0.0, 0.004), r_bot=radius * 0.16, r_top=radius * 0.16, depth=0.006, segs=20, smooth=False)
        builder.ring(trim_mat, center=(offset_x, 0.0, 0.010), major_r=radius * 0.18, minor_r=0.020, segs=24, profile_segs=6)
        # Raised 8-point sculpted 3D guild-gold compass rose star
        for i in range(8):
            ang = i * (math.pi / 4.0)
            is_cardinal = (i % 2 == 0)
            r_tip = radius * (0.64 if is_cardinal else 0.44)
            w_base = 0.068 if is_cardinal else 0.044
            star_pts = [
                (radius * 0.17, -w_base),
                (r_tip, 0.0),
                (radius * 0.17, w_base),
            ]
            builder.poly_prism(
                trim_mat,
                pts_2d=star_pts,
                z0=0.004,
                z1=0.022 if is_cardinal else 0.016,
                center=(offset_x, 0.0, 0.0),
                rot=(0.0, 0.0, ang),
                bevel=0.004,
                smooth=False,
            )
            if is_cardinal:
                # Cardinal cyan diamond marker on inner azimuth ring
                mx = offset_x + math.cos(ang) * radius * 0.56
                my = math.sin(ang) * radius * 0.56
                builder.crystal(
                    em,
                    center=(mx, my, 0.016),
                    length=0.115,
                    radius=0.030,
                    rot=(math.pi * 0.5, 0.0, ang),
                    sides=4,
                    asym=0.5,
                )
        # 16 angled gold directional speed-chevron bars (8 >>> V-pairs) around outer track (r=0.72)
        for i in range(8):
            ang = i * (math.pi / 4.0) + math.pi / 8.0
            cx = offset_x + math.cos(ang) * radius * 0.72
            cy = math.sin(ang) * radius * 0.72
            for sgn in (-1.0, 1.0):
                bar_ang = ang + sgn * math.radians(52.0)
                bx = cx + math.cos(ang + math.pi * 0.5) * sgn * 0.028
                by = cy + math.sin(ang + math.pi * 0.5) * sgn * 0.028
                builder.box(
                    trim_mat if i % 2 == 0 else em,
                    center=(bx, by, 0.013),
                    size=(0.105, 0.026, 0.012),
                    rot=(0.0, 0.0, bar_ang),
                    bevel=0.0,
                    smooth=False,
                )
        # 8 heavy bolted guild-gold rim clamps around outer perimeter
        for i in range(8):
            ang = i * (math.pi / 4.0)
            kx = offset_x + math.cos(ang) * radius * 0.96
            ky = math.sin(ang) * radius * 0.96
            builder.box(
                trim_mat,
                center=(kx, ky, -0.002),
                size=(0.115, 0.165, 0.048),
                rot=(0.0, 0.0, ang),
                taper_top=(0.82, 0.86),
                bevel=0.006,
                bevel_segs=1,
                smooth=False,
            )
    elif pattern == "endurance_runes":
        # Tightly packed fractured obsidian flagstones (~85% dark stone!) over a thin recessed ruby magma bed
        builder.cyl(
            em,
            center=(offset_x, 0.0, 0.0005),
            r_bot=radius * 0.72,
            r_top=radius * 0.72,
            depth=0.005,
            segs=28,
            smooth=False,
        )
        # Central beveled obsidian heptagon disc (flush low at Z=0.009 under boots!)
        builder.cyl(
            stone_mat,
            center=(offset_x, 0.0, 0.003),
            r_bot=radius * 0.30,
            r_top=radius * 0.29,
            depth=0.012,
            segs=7,
            smooth=False,
        )
        # 6 tightly fitted beveled wedge-sector obsidian flagstones leaving only crisp narrow ruby fissures!
        n_wedges = 6
        gap = math.radians(3.4)
        for i in range(n_wedges):
            a0 = i * (2.0 * math.pi / n_wedges) + gap
            a1 = (i + 1) * (2.0 * math.pi / n_wedges) - gap
            r_in = radius * 0.325
            r_out = radius * 0.685
            am1 = a0 + (a1 - a0) * 0.33
            am2 = a0 + (a1 - a0) * 0.67
            wpts = [
                (offset_x + math.cos(a0) * r_in, math.sin(a0) * r_in),
                (offset_x + math.cos(am1) * r_in, math.sin(am1) * r_in),
                (offset_x + math.cos(am2) * r_in, math.sin(am2) * r_in),
                (offset_x + math.cos(a1) * r_in, math.sin(a1) * r_in),
                (offset_x + math.cos(a1) * r_out, math.sin(a1) * r_out),
                (offset_x + math.cos(am2) * r_out, math.sin(am2) * r_out),
                (offset_x + math.cos(am1) * r_out, math.sin(am1) * r_out),
                (offset_x + math.cos(a0) * r_out, math.sin(a0) * r_out),
            ]
            builder.poly_prism(
                stone_mat,
                pts_2d=wpts,
                z0=-0.002,
                z1=0.009,
                bevel=0.005,
                smooth=False,
            )
        # Razor-crisp thin glowing ruby inner rune circle (r=0.71)
        builder.ring(em, center=(offset_x, 0.0, 0.009), major_r=radius * 0.71, minor_r=0.017, segs=32, profile_segs=6)
        # 12 individual chunky beveled outer curb stones each inlaid with an angular crimson rune glyph
        for i in range(12):
            ang = i * (2.0 * math.pi / 12.0)
            bx = offset_x + math.cos(ang) * radius * 0.88
            by = math.sin(ang) * radius * 0.88
            builder.box(
                stone_mat,
                center=(bx, by, 0.006),
                size=(radius * 0.22, radius * 0.34, 0.024),
                rot=(0.0, 0.0, ang),
                taper_top=(0.88, 0.90),
                bevel=0.007,
                bevel_segs=1,
                smooth=False,
            )
            # Angular glowing crimson rune glyph on top of each curb stone
            builder.box(
                em,
                center=(bx, by, 0.019),
                size=(0.070, 0.020, 0.008),
                rot=(0.0, 0.0, ang + (0.45 if i % 2 == 0 else -0.45)),
                bevel=0.0,
                smooth=False,
            )
            if i % 2 == 0:
                builder.box(
                    em,
                    center=(bx + math.cos(ang) * 0.022, by + math.sin(ang) * 0.022, 0.019),
                    size=(0.020, 0.058, 0.008),
                    rot=(0.0, 0.0, ang + 0.15),
                    bevel=0.0,
                    smooth=False,
                )

    return builder.finalize()
