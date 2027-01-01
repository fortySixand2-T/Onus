"""Bake an animated model to the game's sprite sheets.

    blender -b <name>_anim.blend -P bake_sprites.py -- <name> [cell_px] [clip ...]

Defaults to 384 px cells at 80 px/m (2× Retina bake density; 4.8 m ortho frame).

Writes assets/sprites/<name>/<name>_<clip>[_<layer>].png: one sheet per clip and
layer, 8 frames across and 8 directions down (S, SE, E, NE, N, NW, W, SW).

What the .blend must hold (animate_focus.py is the model to follow):
- an object `root`, unanimated, that everything hangs under; front is -Y;
- a timeline marker on the first frame of each clip;
- on each mesh a custom property `layer`: "base", or an overlay such as "r1".

The numbers here are the art handover's section 3. All assets share them, so
sprites agree on scale, angle and light.
"""
import math
import os
import struct
import sys
import tempfile
import zlib

import bpy
import numpy as np
from mathutils import Vector

PX_PER_M = 80
ELEVATION = math.radians(55)
FRAMES = 8
DIRS = 8  # each 45 degrees anticlockwise from S, seen from above
ORIGIN_UP = 1 / 3  # the model's origin sits this far up the cell

HERE = os.path.dirname(os.path.abspath(__file__))
SPRITES = os.path.normpath(os.path.join(HERE, "../../../../sprites"))


def write_png(path, rgba):
    h, w, _ = rgba.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), rgba.reshape(h, w * 4)], axis=1).tobytes()

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"sRGB", b"\0"))
        f.write(chunk(b"IDAT", zlib.compress(raw, 9)))
        f.write(chunk(b"IEND", b""))


def read_png(path):
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = "Non-Color"
    img.alpha_mode = "CHANNEL_PACKED"
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return (a.reshape(h, w, 4)[::-1] * 255 + 0.5).astype(np.uint8)


def add_sun(scene, name, towards, strength, colour, soft):
    light = bpy.data.lights.new(name, "SUN")
    light.energy, light.color, light.angle = strength, colour, math.radians(soft)
    obj = bpy.data.objects.new(name, light)
    obj.rotation_euler = Vector(towards).to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(obj)


def stage(scene, cell):
    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x = r.resolution_y = cell
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    r.filter_size = 1.4
    scene.eevee.taa_render_samples = 24
    scene.view_settings.view_transform = "Standard"

    cam = bpy.data.cameras.new("bake_camera")
    cam.type, cam.ortho_scale = "ORTHO", cell / PX_PER_M
    cam.shift_y = 0.5 - ORIGIN_UP
    obj = bpy.data.objects.new("bake_camera", cam)
    obj.location = Vector((0, -math.cos(ELEVATION), math.sin(ELEVATION))) * 20
    obj.rotation_euler = (math.pi / 2 - ELEVATION, 0, 0)
    scene.collection.objects.link(obj)
    scene.camera = obj

    add_sun(scene, "key", (-0.75, -0.45, 1.0), 2.3, (1.0, 0.96, 0.90), 4)
    add_sun(scene, "fill", (0.9, -0.7, 0.5), 0.6, (0.80, 0.86, 1.0), 30)
    world = bpy.data.worlds.new("bake_world")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.62, 0.66, 0.78, 1)
    bg.inputs["Strength"].default_value = 0.42
    scene.world = world


def main():
    args = sys.argv[sys.argv.index("--") + 1 :]
    name = args[0]
    cell = int(args[1]) if len(args) > 1 else 384
    scene = bpy.context.scene
    starts = {m.name: m.frame for m in scene.timeline_markers}
    clips = args[2:] or list(starts)
    stage(scene, cell)

    root = bpy.data.objects["root"]
    root.rotation_mode = "XYZ"
    meshes = [o for o in scene.objects if o.type == "MESH"]
    layers = ["base"] + sorted({o["layer"] for o in meshes} - {"base"})
    # An overlay's objects live in collections of their own so that hiding a
    # layer does not fight an object's own keyed visibility.
    groups = {}
    for layer in layers:
        groups[layer] = bpy.data.collections.new("layer_" + layer)
        scene.collection.children.link(groups[layer])
    for o in meshes:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        groups[o["layer"]].objects.link(o)

    out = os.path.join(SPRITES, name)
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(tempfile.mkdtemp(), "f.png")
    scene.render.filepath = tmp
    for clip in clips:
        for n, layer in enumerate(layers):
            for k, other in enumerate(layers):
                groups[other].hide_render = k > n
                for o in groups[other].objects:
                    o.is_holdout = k < n
            sheet = np.zeros((cell * DIRS, cell * FRAMES, 4), np.uint8)
            margin = cell
            for f in range(FRAMES):
                scene.frame_set(starts[clip] + f)
                for d in range(DIRS):
                    root.rotation_euler = (0, 0, d * math.tau / DIRS)
                    bpy.ops.render.render(write_still=True)
                    px = read_png(tmp)
                    ys, xs = np.nonzero(px[..., 3] > 8)
                    if len(ys):
                        margin = min(margin, ys.min(), xs.min(), cell - 1 - ys.max(), cell - 1 - xs.max())
                    sheet[d * cell : (d + 1) * cell, f * cell : (f + 1) * cell] = px
            suffix = "" if layer == "base" else "_" + layer
            path = os.path.join(out, f"{name}_{clip}{suffix}.png")
            write_png(path, sheet)
            # A margin of 0 means something touched the cell's edge: cropped.
            print(f"BAKED {os.path.relpath(path, SPRITES)} margin {margin}px" + (" CROPPED" if margin < 1 else ""))


main()
