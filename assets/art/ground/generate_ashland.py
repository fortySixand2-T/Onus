"""Generate the seamless 512x512 Ashland ground tile for Onus (Step 2).

    blender -b --factory-startup -P generate_ashland.py

Writes assets/sprites/ground/ashland.png (512x512 RGBA, 100% periodic wrap)
and optionally a 3x3 tiled inspection sheet if `--preview <path>` is passed.

Art direction (assets/art/design/onus_art_handover.md §2 & §5.3):
- Dry grey-brown ash and subtle cracked earth
- Soft even lighting, low contrast, no shadows, no glow, no focal point
- Calm dark-mid neutral value so both obsidian Ash-Keeper and pale Ley-Warden pop
"""
import math
import os
import struct
import sys
import zlib

import numpy as np

SIZE = 512
SEED = 42

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PNG = os.path.normpath(os.path.join(HERE, "../../sprites/ground/ashland.png"))


def write_png(path, rgba):
    os.makedirs(os.path.dirname(path), exist_ok=True)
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


def periodic_value_noise(size, freq, rng):
    """Exact torus-periodic quintic-interpolated value noise on an integer lattice."""
    grid = rng.uniform(0.0, 1.0, (freq, freq)).astype(np.float32)
    coords = np.linspace(0.0, float(freq), size, endpoint=False, dtype=np.float32)
    i0 = np.floor(coords).astype(np.int32) % freq
    i1 = (i0 + 1) % freq
    f = coords - np.floor(coords)
    t = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)  # smootherstep

    tx = t[None, :]
    ty = t[:, None]
    c00 = grid[i0[:, None], i0[None, :]]
    c10 = grid[i0[:, None], i1[None, :]]
    c01 = grid[i1[:, None], i0[None, :]]
    c11 = grid[i1[:, None], i1[None, :]]
    nx0 = c00 + (c10 - c00) * tx
    nx1 = c01 + (c11 - c01) * tx
    return nx0 + (nx1 - nx0) * ty


def periodic_fbm(size, octaves, rng):
    acc = np.zeros((size, size), dtype=np.float32)
    total = 0.0
    for freq, amp in octaves:
        acc += amp * periodic_value_noise(size, freq, rng)
        total += amp
    return acc / total


def periodic_voronoi_cracks(size, n_pts, warp_x, warp_y, rng):
    """Subtle torus-wrapped Voronoi edge map for dry cracked-earth seams."""
    pts = rng.uniform(0.0, 1.0, (n_pts, 2)).astype(np.float32)
    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, u)
    uu = (uu + warp_x) % 1.0
    vv = (vv + warp_y) % 1.0

    d1 = np.full((size, size), 1e9, dtype=np.float32)
    d2 = np.full((size, size), 1e9, dtype=np.float32)
    for px, py in pts:
        dx = np.abs(uu - px)
        dx = np.minimum(dx, 1.0 - dx)
        dy = np.abs(vv - py)
        dy = np.minimum(dy, 1.0 - dy)
        dist = np.sqrt(dx * dx + dy * dy)
        mask1 = dist < d1
        d2 = np.where(mask1, d1, np.minimum(d2, dist))
        d1 = np.where(mask1, dist, d1)

    edge = d2 - d1
    # Narrow subtle seam mask in [0, 1], 1 right along crack edge.
    crack = np.clip(1.0 - edge / 0.011, 0.0, 1.0)
    return crack * crack


def generate(preview_path=None):
    rng = np.random.default_rng(SEED)

    # Broad ash drifts (low frequency, gentle contrast).
    broad = periodic_fbm(SIZE, [(3, 0.42), (6, 0.30), (12, 0.18), (24, 0.10)], rng)
    # Fine soil & dust mottling.
    detail = periodic_fbm(SIZE, [(16, 0.40), (32, 0.32), (64, 0.18), (128, 0.10)], rng)
    # Subtle micro cinder grain.
    grain = rng.normal(0.0, 1.0, (SIZE, SIZE)).astype(np.float32)
    grain = np.clip(grain, -2.5, 2.5) / 2.5

    # Domain warp so Voronoi cracks feel organic, never geometric.
    wx = (periodic_fbm(SIZE, [(4, 0.6), (8, 0.4)], rng) - 0.5) * 0.045
    wy = (periodic_fbm(SIZE, [(4, 0.6), (8, 0.4)], rng) - 0.5) * 0.045
    cracks = periodic_voronoi_cracks(SIZE, 42, wx, wy, rng)
    cracks_fine = periodic_voronoi_cracks(SIZE, 110, wy * 0.6, wx * 0.6, rng)
    crack_mask = np.clip(cracks * 0.65 + cracks_fine * 0.25, 0.0, 1.0)
    # Modulate cracks by broad drift so some patches stay dusty and smooth.
    crack_mask *= np.clip((broad - 0.28) * 1.8, 0.20, 1.0)

    # Muted warm grey-brown dry ash palette (sRGB, calm low contrast).
    ash_dark = np.array([0.165, 0.156, 0.145], dtype=np.float32)
    ash_mid = np.array([0.242, 0.226, 0.204], dtype=np.float32)
    ash_warm = np.array([0.295, 0.270, 0.236], dtype=np.float32)
    crack_col = np.array([0.105, 0.098, 0.090], dtype=np.float32)

    mix_a = np.clip((broad * 0.65 + detail * 0.35 - 0.18) * 1.55, 0.0, 1.0)[..., None]
    rgb = ash_dark * (1.0 - mix_a) + ash_mid * mix_a

    # Subtle dusty warm-ochre drift patches.
    warm_mask = np.clip((broad - 0.44) * 2.0, 0.0, 1.0)[..., None]
    rgb = rgb * (1.0 - 0.55 * warm_mask) + ash_warm * (0.55 * warm_mask)

    # Faint fine dust specks & darker ash cinders.
    rgb += (detail[..., None] - 0.5) * 0.045
    rgb += grain[..., None] * 0.015

    # Blend subtle dry mud-cracks into the earth.
    cm = (crack_mask * 0.58)[..., None]
    rgb = rgb * (1.0 - cm) + crack_col * cm

    rgb = np.clip(rgb, 0.0, 1.0)
    alpha = np.ones((SIZE, SIZE, 1), dtype=np.float32)
    rgba = np.concatenate([rgb, alpha], axis=2)
    u8 = (rgba * 255.0 + 0.5).astype(np.uint8)
    write_png(OUT_PNG, u8)

    # Report wrap continuity & contrast statistics.
    lr = float(np.abs(u8[:, 0, :3].astype(np.float32) - u8[:, -1, :3].astype(np.float32)).mean())
    tb = float(np.abs(u8[0, :, :3].astype(np.float32) - u8[-1, :, :3].astype(np.float32)).mean())
    lum = (rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722)
    stats = {
        "out": OUT_PNG,
        "size": [SIZE, SIZE],
        "mean_rgb": [round(float(rgb[..., c].mean()), 4) for c in range(3)],
        "lum_std": round(float(lum.std()), 4),
        "edge_diff_lr": round(lr, 3),
        "edge_diff_tb": round(tb, 3),
    }

    if preview_path:
        tiled = np.tile(u8, (3, 3, 1))
        write_png(preview_path, tiled)
        stats["preview"] = preview_path

    return stats


def main():
    preview = None
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1 :]
        if len(args) >= 2 and args[0] == "--preview":
            preview = args[1]
    return generate(preview)


if __name__ == "__main__":
    print(main())
