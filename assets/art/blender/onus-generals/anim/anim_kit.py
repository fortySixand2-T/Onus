"""Shared rigging, keyframing, and hit-flash helper for Onus General sprite bakes.

Works identically under `blender -b -P animate_<key>.py` and via the Blender
MCP background runner. Never calls `read_factory_settings()` so it stays safe
in interactive sessions too.

Model space: metres, front is -Y, up is +Z, the character's left is +X.
All output blends follow the contract required by `bake_sprites.py`:
- unanimated empty `root`, everything parented under `root` -> `rig`
- timeline markers `idle` (1), `move` (11), `attack` (21), `death` (31)
- custom property `layer` on every mesh ("base", "r1", or "r2")
"""
import math
import os

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

CLIPS = ["idle", "move", "attack", "death"]
FRAMES = 8
STRIDE = 10
TAU = 2.0 * math.pi


def clear_scene():
    """Remove all datablocks from the current scene without read_factory_settings()."""
    scene = bpy.context.scene
    scene.timeline_markers.clear()
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(scene.collection.children):
        scene.collection.children.unlink(col)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for group in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.actions,
        bpy.data.cameras,
        bpy.data.lights,
        bpy.data.worlds,
    ):
        for db in list(group):
            group.remove(db)


def trs(loc=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0)):
    """Build a 4x4 transform matrix from metres and Euler degrees."""
    r = Euler([math.radians(a) for a in rot]).to_matrix().to_4x4()
    return Matrix.Translation(loc) @ r @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))


def mix(a, b, t):
    return a + (b - a) * t


def drop(pivot, i, start, land, rest, tumble):
    """Parabolic free-fall from `pivot` to `rest` (metres), turning to `tumble` (deg)."""
    t = min(1.0, max(0.0, (i - start) / float(land - start)))
    a = Vector(pivot)
    b = Vector(rest)
    flat = a.lerp(b, t)
    flat.z = mix(a.z, b.z, t * t)
    return trs(flat, [r * t for r in tumble])


def layer_of(part_name):
    if part_name.startswith("r1"):
        return "r1"
    if part_name.startswith("r2"):
        return "r2"
    if part_name.startswith("team"):
        return "team"
    return "base"


def split_glb(glb_path, col, classify_fn, pivot_fn):
    """Import `glb_path` and split connected islands into named joint-pivoted meshes."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    imported = [o for o in bpy.data.objects if o not in before]

    faces_of = {}
    for src in [o for o in imported if o.type == "MESH"]:
        mw = src.matrix_world.copy()
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        seen = set()
        for f in bm.faces:
            if f in seen:
                continue
            seen.add(f)
            stack, piece = [f], []
            while stack:
                g = stack.pop()
                piece.append(g)
                for v in g.verts:
                    for h in v.link_faces:
                        if h not in seen:
                            seen.add(h)
                            stack.append(h)
            pts = [mw @ v.co for g in piece for v in g.verts]
            mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
            mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
            ctr = (mn + mx) * 0.5
            mats = {
                src.data.materials[g.material_index].name
                for g in piece
                if g.material_index < len(src.data.materials) and src.data.materials[g.material_index]
            }
            part_name = classify_fn(src.name, ctr, mn, mx, mats)
            out = faces_of.setdefault(part_name, [])
            for g in piece:
                mat = (
                    src.data.materials[g.material_index]
                    if g.material_index < len(src.data.materials)
                    else None
                )
                out.append(([mw @ v.co for v in g.verts], mat, g.smooth))
        bm.free()

    parts = {}
    for name, faces in sorted(faces_of.items()):
        pivot = Vector(pivot_fn(name))
        bm, mats, index = bmesh.new(), [], {}
        for cos, mat, smooth in faces:
            vs = []
            for co in cos:
                key = (round(co.x, 5), round(co.y, 5), round(co.z, 5))
                if key not in index:
                    index[key] = bm.verts.new(co - pivot)
                vs.append(index[key])
            if mat not in mats:
                mats.append(mat)
            try:
                nf = bm.faces.new(vs)
            except ValueError:
                continue
            nf.material_index = mats.index(mat)
            nf.smooth = smooth
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        for m in mats:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(name, mesh)
        obj["layer"] = layer_of(name)
        col.objects.link(obj)
        parts[name] = obj

    for o in imported:
        if o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
    return parts


def _add_spindle(bm, mat, long_r, thick_r):
    ring = [
        bm.verts.new(mat @ Vector((thick_r * math.cos(a), thick_r * math.sin(a), 0.0)))
        for a in (0.0, TAU / 4.0, TAU / 2.0, 3.0 * TAU / 4.0)
    ]
    for tip in (long_r, -long_r):
        t = bm.verts.new(mat @ Vector((0.0, 0.0, tip)))
        for i in range(4):
            bm.faces.new((ring[i], ring[(i + 1) % 4], t))


def make_flash(col, name, base_rgba, emit_rgba, emit_strength=1.35, style="star"):
    """Build a crisp 8-direction-readable hit burst mesh shown only on the hit."""
    mat = bpy.data.materials.new(name + "_Mat")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = base_rgba
    bsdf.inputs["Emission Color"].default_value = emit_rgba
    bsdf.inputs["Emission Strength"].default_value = emit_strength

    bm = bmesh.new()
    if style == "star":
        for k in range(4):
            m = Euler((0.0, k * math.pi / 4.0, 0.0)).to_matrix().to_4x4()
            _add_spindle(bm, m, 0.50 if k % 2 == 0 else 0.30, 0.055)
        m_y = Euler((math.pi / 2.0, 0.0, 0.0)).to_matrix().to_4x4()
        _add_spindle(bm, m_y, 0.42, 0.055)
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.14)
    elif style == "arc":
        # Thick sweeping crescent readable from both top-down 55° and side views.
        segs = 12
        r_out, r_in, half_h = 0.88, 0.54, 0.085
        start_a, end_a = math.radians(-145), math.radians(-35)
        rings = []
        for s in range(segs + 1):
            u = s / float(segs)
            a = mix(start_a, end_a, u)
            taper = 0.35 + 0.65 * math.sin(math.pi * u)
            rr_in = mix(r_out - 0.06, r_in, taper)
            hh = half_h * taper
            ca, sa = math.cos(a), math.sin(a)
            pts = [
                Vector((r_out * ca, r_out * sa, hh * 0.4)),
                Vector((r_out * ca, r_out * sa, -hh * 0.4)),
                Vector((rr_in * ca, rr_in * sa, -hh)),
                Vector((rr_in * ca, rr_in * sa, hh)),
            ]
            rings.append([bm.verts.new(p) for p in pts])
        for s in range(segs):
            a_r, b_r = rings[s], rings[s + 1]
            for j in range(4):
                jn = (j + 1) % 4
                bm.faces.new((a_r[j], b_r[j], b_r[jn], a_r[jn]))
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
        m_c = Matrix.Translation((0.0, -0.72, 0.0))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.13, matrix=m_c)
    elif style == "xslash":
        for tilt in (math.radians(38), math.radians(-38)):
            m = Euler((0.0, tilt, 0.0)).to_matrix().to_4x4()
            _add_spindle(bm, m, 0.72, 0.075)
            m2 = Euler((0.0, tilt, math.pi / 2.0)).to_matrix().to_4x4()
            _add_spindle(bm, m2, 0.46, 0.055)
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.16)
    elif style == "ring":
        segs = 16
        r_out, r_in, h = 0.74, 0.48, 0.09
        top_o, top_i, bot_o, bot_i = [], [], [], []
        for s in range(segs):
            a = s * TAU / segs
            ca, sa = math.cos(a), math.sin(a)
            top_o.append(bm.verts.new((r_out * ca, r_out * sa, h)))
            top_i.append(bm.verts.new((r_in * ca, r_in * sa, h * 0.6)))
            bot_o.append(bm.verts.new((r_out * ca, r_out * sa, 0.0)))
            bot_i.append(bm.verts.new((r_in * ca, r_in * sa, 0.0)))
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((top_o[s], top_o[sn], top_i[sn], top_i[s]))
            bm.faces.new((bot_i[s], bot_i[sn], bot_o[sn], bot_o[s]))
            bm.faces.new((bot_o[s], bot_o[sn], top_o[sn], top_o[s]))
            bm.faces.new((top_i[s], top_i[sn], bot_i[sn], bot_i[s]))
        for k in range(6):
            a = k * TAU / 6.0
            m = Matrix.Translation((0.56 * math.cos(a), 0.56 * math.sin(a), 0.16)) @ Euler(
                (0.0, 0.25 * math.cos(a), a)
            ).to_matrix().to_4x4()
            _add_spindle(bm, m, 0.28, 0.055)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.17, matrix=Matrix.Translation((0.0, 0.0, 0.12)))
    else:
        raise ValueError(f"Unknown flash style: {style}")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new("flash")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("flash", mesh)
    obj["layer"] = "base"
    col.objects.link(obj)
    return obj


class Pose:
    def __init__(self):
        self.rig = trs()
        self.parts = {}       # part -> local delta about its pivot inside parent
        self.free = {}        # part -> model-space transform (ignores hierarchy)
        self.glow = 1.0
        self.flash = 0.0
        self.flash_mat = trs()


def _topo_order(names, parent_of_fn):
    ordered = []
    remaining = set(names)
    while remaining:
        progressed = False
        for n in sorted(remaining):
            p = parent_of_fn(n)
            if p == "rig" or p not in remaining:
                ordered.append(n)
                remaining.remove(n)
                progressed = True
        if not progressed:
            raise RuntimeError(f"Cycle in part hierarchy: {remaining}")
    return ordered


def build_anim_blend(
    out_blend,
    glb_path,
    classify_fn,
    pivot_fn,
    parent_of_fn,
    poses,
    flash_spec,
    glow_scale=0.50,
):
    """Build and save `<id>_anim.blend` from `<id>.glb` and pose generators."""
    clear_scene()
    scene = bpy.context.scene
    parts = split_glb(glb_path, scene.collection, classify_fn, pivot_fn)

    flash_obj = make_flash(
        scene.collection,
        flash_spec["name"],
        flash_spec["base"],
        flash_spec["emit"],
        flash_spec.get("strength", 1.35),
        flash_spec.get("style", "star"),
    )

    root = bpy.data.objects.new("root", None)
    rig = bpy.data.objects.new("rig", None)
    for o in (root, rig):
        scene.collection.objects.link(o)
        o.rotation_mode = "QUATERNION"
    rig.parent = root

    order = _topo_order(parts.keys(), parent_of_fn)
    for name in order:
        obj = parts[name]
        parent_name = parent_of_fn(name)
        obj.parent = rig if parent_name == "rig" else parts[parent_name]
        obj.rotation_mode = "QUATERNION"
    flash_obj.parent = rig
    flash_obj.rotation_mode = "QUATERNION"

    # Collect all non-Flash emissive materials so death dims them and attack flares them.
    emitters = []
    flash_mat_name = flash_spec["name"] + "_Mat"
    for m in bpy.data.materials:
        if m.users and m.use_nodes and m.name != flash_mat_name:
            for n in m.node_tree.nodes:
                if (
                    n.type == "BSDF_PRINCIPLED"
                    and n.inputs["Emission Strength"].default_value > 0
                    and max(n.inputs["Emission Color"].default_value[:3]) > 0
                ):
                    glow = n.inputs["Emission Strength"]
                    colour = n.inputs["Base Color"]
                    emitters.append((glow, glow.default_value * glow_scale, colour, tuple(colour.default_value)))

    def key(obj, matrix, frame):
        q_was = obj.rotation_quaternion.copy()
        loc, q, scale = matrix.decompose()
        q.make_compatible(q_was)
        obj.location = loc
        obj.rotation_quaternion = q
        obj.scale = scale
        for path in ("location", "rotation_quaternion", "scale"):
            obj.keyframe_insert(path, frame=frame)

    for c, clip in enumerate(CLIPS):
        first = 1 + c * STRIDE
        scene.timeline_markers.new(clip, frame=first)
        for i in range(FRAMES):
            pose = poses[clip](i)
            frame = first + i
            key(rig, pose.rig, frame)

            # Compute world-space matrices top-down so `pose.free` handles nested parts cleanly.
            world_of = {"rig": pose.rig}
            for name in order:
                parent_name = parent_of_fn(name)
                p_world = world_of[parent_name]
                p_piv = Vector((0.0, 0.0, 0.0)) if parent_name == "rig" else Vector(pivot_fn(parent_name))
                c_piv = Vector(pivot_fn(name))
                if name in pose.free:
                    c_world = pose.free[name]
                    local = p_world.inverted() @ c_world
                else:
                    local = Matrix.Translation(c_piv - p_piv) @ pose.parts.get(name, trs())
                    c_world = p_world @ local
                world_of[name] = c_world
                key(parts[name], local, frame)

            # Flash object in rig space
            f_scale = max(pose.flash, 0.001)
            key(flash_obj, pose.flash_mat @ Matrix.Scale(f_scale, 4), frame)
            flash_obj.hide_render = flash_obj.hide_viewport = pose.flash <= 0.0
            flash_obj.keyframe_insert("hide_render", frame=frame)
            flash_obj.keyframe_insert("hide_viewport", frame=frame)

            for glow, strength, colour, lit in emitters:
                # Cap upward boosts so saturated emissives don't clip to white/pastel under Standard transform.
                glow.default_value = strength * (pose.glow if pose.glow < 1.0 else 1.0 + 0.35 * (pose.glow - 1.0))
                dim = 0.25 + 0.75 * min(1.0, pose.glow)
                colour.default_value = (lit[0] * dim, lit[1] * dim, lit[2] * dim, 1.0)
                glow.keyframe_insert("default_value", frame=frame)
                colour.keyframe_insert("default_value", frame=frame)

    scene.frame_start = 1
    scene.frame_end = (len(CLIPS) - 1) * STRIDE + FRAMES
    scene.frame_set(1)
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
    return {
        "out": out_blend,
        "parts": {n: len(o.data.polygons) for n, o in sorted(parts.items())},
        "layers": {
            "base": sum(1 for o in parts.values() if o["layer"] == "base"),
            "r1": sum(1 for o in parts.values() if o["layer"] == "r1"),
            "r2": sum(1 for o in parts.values() if o["layer"] == "r2"),
        },
        "emitters": len(emitters),
    }
