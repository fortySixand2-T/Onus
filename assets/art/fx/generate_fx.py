"""Generate all 10 single-row 8-frame RGBA combat & environment FX sheets for Onus (Step 5).

    /opt/homebrew/bin/blender -b --factory-startup -P assets/art/fx/generate_fx.py -- \
        --preview-dir /path/to/preview_dir

Uses Blender's bundled NumPy and a pure-Python zlib PNG writer (matching
assets/art/ground/generate_ashland.py) so generation is 100% deterministic and
requires zero external pip packages.

Outputs assets/sprites/fx/<id>.png (8 frames × 1 row, straight RGBA alpha):
- fx_nemesis.png   (2048×256, 256 px): hero 2× counter starburst (white-gold)
- fx_beam.png      (1024×128, 128 px): horizontally seamless X-periodic ribbon (white, tintable)
- fx_muzzle.png    (1024×128, 128 px): directional muzzle blast pointing +X (white, tintable)
- fx_slash.png     (2048×256, 256 px): sweeping 140° crescent cleave facing +X (white, tintable)
- fx_slam.png      (2048×256, 256 px): foreshortened 55° ground shockwave (white, tintable)
- fx_hit.png       (1024×128, 128 px): crisp radial impact sparks (white, tintable)
- fx_smoke.png     (1024×128, 128 px): seamless 8-frame looping billowing smoke
- fx_fire.png      (1024×128, 128 px): seamless 8-frame looping amber-crimson fire
- fx_explosion.png (4096×512, 512 px): building-destruction fireball + shock ring + debris
- fx_dust.png      (1024×128, 128 px): foreshortened 55° radial ash dust ring
"""
import math
import os
import struct
import sys
import zlib

import numpy as np

FRAMES = 8
FORESHORTEN = 0.56  # 55° ortho ellipse ry/rx ratio (matches ground.rs / battle_fx.rs)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.normpath(os.path.join(HERE, "../../sprites/fx"))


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


def grid(size):
    """Normalized coordinate grid in [-1, 1] with +Y pointing UP."""
    c = np.linspace(-1.0 + 1.0 / size, 1.0 - 1.0 / size, size, dtype=np.float32)
    xx, yy = np.meshgrid(c, -c)
    return xx, yy


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def compose_over(dst_rgb, dst_a, src_rgb, src_a):
    """Straight-alpha Porter-Duff src-over compositing."""
    sa = np.clip(src_a, 0.0, 1.0)
    da = np.clip(dst_a, 0.0, 1.0)
    out_a = sa + da * (1.0 - sa)
    safe = np.maximum(out_a, 1e-6)
    out_rgb = (src_rgb * sa[..., None] + dst_rgb * (da * (1.0 - sa))[..., None]) / safe[..., None]
    return np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)


def add_glow(dst_rgb, dst_a, src_rgb, src_a):
    """Energy-preserving additive-like blend in straight alpha."""
    sa = np.clip(src_a, 0.0, 1.0)
    da = np.clip(dst_a, 0.0, 1.0)
    out_a = np.clip(da + sa * (1.0 - 0.35 * da), 0.0, 1.0)
    # Premultiply sum, clamp, unpremultiply
    pre_rgb = dst_rgb * da[..., None] + src_rgb * sa[..., None]
    safe = np.maximum(out_a, 1e-6)
    out_rgb = np.clip(pre_rgb / safe[..., None], 0.0, 1.0)
    return out_rgb, out_a


def fill_rgb(h, w, col):
    arr = np.empty((h, w, 3), dtype=np.float32)
    arr[..., 0], arr[..., 1], arr[..., 2] = col
    return arr


def new_canvas(size):
    return np.zeros((size, size, 3), dtype=np.float32), np.zeros((size, size), dtype=np.float32)


def pack_u8(rgb, a):
    rgba = np.concatenate([np.clip(rgb, 0.0, 1.0), np.clip(a, 0.0, 1.0)[..., None]], axis=2)
    return (rgba * 255.0 + 0.5).astype(np.uint8)


def periodic_value_noise(size, freq, rng):
    g = rng.uniform(0.0, 1.0, (freq, freq)).astype(np.float32)
    coords = np.linspace(0.0, float(freq), size, endpoint=False, dtype=np.float32)
    i0 = np.floor(coords).astype(np.int32) % freq
    i1 = (i0 + 1) % freq
    f = coords - np.floor(coords)
    t = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)
    tx, ty = t[None, :], t[:, None]
    c00 = g[i0[:, None], i0[None, :]]
    c10 = g[i0[:, None], i1[None, :]]
    c01 = g[i1[:, None], i0[None, :]]
    c11 = g[i1[:, None], i1[None, :]]
    nx0 = c00 + (c10 - c00) * tx
    nx1 = c01 + (c11 - c01) * tx
    return nx0 + (nx1 - nx0) * ty


def fbm_periodic(size, octaves, seed):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    tot = 0.0
    for freq, amp in octaves:
        acc += amp * periodic_value_noise(size, freq, rng)
        tot += amp
    return acc / tot


def edge_margin(sheet, cell, frames):
    m = cell
    for f in range(frames):
        px = sheet[:, f * cell : (f + 1) * cell]
        ys, xs = np.nonzero(px[..., 3] > 8)
        if len(ys):
            m = min(m, int(ys.min()), int(xs.min()), int(cell - 1 - ys.max()), int(cell - 1 - xs.max()))
    return m


def frame_nonempty(sheet, cell, frames):
    counts = []
    for f in range(frames):
        px = sheet[:, f * cell : (f + 1) * cell]
        counts.append(int((px[..., 3] > 16).sum()))
    return counts


# ---- Helper geometry masks -------------------------------------------------

def rotated_diamond(xx, yy, cx, cy, rx, ry, angle=0.0, power=1.0):
    dx, dy = xx - cx, yy - cy
    c, s = math.cos(angle), math.sin(angle)
    lx = (dx * c + dy * s) / max(rx, 1e-4)
    ly = (-dx * s + dy * c) / max(ry, 1e-4)
    d = np.abs(lx) + np.abs(ly)
    return np.clip(1.0 - d, 0.0, 1.0) ** power


def ray_spike(xx, yy, angle, length, half_width, inner=0.0):
    c, s = math.cos(angle), math.sin(angle)
    along = xx * c + yy * s
    perp = np.abs(-xx * s + yy * c)
    t = np.clip((along - inner) / max(length - inner, 1e-4), 0.0, 1.0)
    w = half_width * (1.0 - t) ** 0.72 * smoothstep(inner - 0.03, inner + 0.04, along)
    mask = (along >= inner - 0.03) & (along <= length)
    val = np.where(mask, smoothstep(w + 0.012, w * 0.18, perp), 0.0)
    return val * (1.0 - 0.35 * t)


def segment_dist(xx, yy, x0, y0, x1, y1):
    vx, vy = x1 - x0, y1 - y0
    l2 = vx * vx + vy * vy + 1e-8
    t = np.clip(((xx - x0) * vx + (yy - y0) * vy) / l2, 0.0, 1.0)
    px = x0 + vx * t
    py = y0 + vy * t
    return np.sqrt((xx - px) ** 2 + (yy - py) ** 2)


def ring_mask(dist, radius, half_width, softness=0.018):
    d = np.abs(dist - radius)
    return smoothstep(half_width + softness, half_width * 0.25, d)


def radial_edge_fade(xx, yy, start=0.80, end=0.94):
    r = np.sqrt(xx * xx + yy * yy)
    return 1.0 - smoothstep(start, end, r)


# ---- 1. fx_nemesis (256px, white-gold hero 2× counter burst) ---------------

def gen_fx_nemesis(cell=256):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    rr = np.sqrt(xx * xx + yy * yy)
    ang = np.arctan2(yy, xx)
    noise = fbm_periodic(cell, [(6, 0.5), (14, 0.3), (28, 0.2)], seed=101)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)

    white = np.array([1.00, 0.99, 0.92], dtype=np.float32)
    gold_hi = np.array([1.00, 0.89, 0.34], dtype=np.float32)
    gold_mid = np.array([0.99, 0.66, 0.14], dtype=np.float32)
    amber = np.array([0.90, 0.35, 0.06], dtype=np.float32)

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)

        # Warm energy halo
        if u < 0.72:
            halo_r = 0.22 + 0.58 * u ** 0.7
            halo = np.exp(-(rr / halo_r) ** 2 * 3.0) * (1.0 - u / 0.72) ** 0.75 * 0.68
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, gold_mid), halo)

        # Expanding jagged outer energy ring (frames 1..6)
        if 0.10 <= u <= 0.88:
            ru = (u - 0.10) / 0.78
            jagged = 0.042 * np.sin(ang * 8.0 + u * 2.4) + 0.024 * (noise - 0.5)
            ring_r = 0.18 + 0.62 * ru ** 0.65 + jagged * (1.0 - 0.35 * ru)
            rw = 0.062 * (1.0 - 0.68 * ru)
            ring_a = ring_mask(rr, ring_r, rw, 0.016) * (1.0 - ru) ** 0.75
            ring_col = gold_mid * (1.0 - 0.5 * (1.0 - ru)) + gold_hi * (0.5 * (1.0 - ru))
            rgb, a = add_glow(rgb, a, ring_col, ring_a * 0.92)

        # Secondary crisp white-gold inner shock ring (frames 2..6)
        if 0.22 <= u <= 0.90:
            ru = (u - 0.22) / 0.68
            ir = 0.10 + 0.50 * ru ** 0.75
            ir_a = ring_mask(rr, ir, 0.022 * (1.0 - 0.5 * ru), 0.012) * (1.0 - ru) * 0.82
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, white), ir_a)

        # 8-point asymmetric counter starburst spikes (peaks f1..f3)
        spike_env = smoothstep(0.0, 0.12, u + 0.05) * (1.0 - smoothstep(0.28, 0.80, u))
        if spike_env > 0.01:
            for k in range(8):
                base_a = k * (math.pi / 4.0) + 0.18
                is_cardinal = (k % 2 == 0)
                base_len = (0.76 if is_cardinal else 0.54) * (0.62 + 0.42 * min(u * 2.5, 1.0))
                hw = (0.092 if is_cardinal else 0.064) * (1.0 - 0.42 * u)
                sp = ray_spike(xx, yy, base_a, min(base_len, 0.86), hw, inner=0.02)
                col = white * 0.65 + gold_hi * 0.35 if is_cardinal else gold_hi
                rgb, a = add_glow(rgb, a, col, sp * spike_env * 0.95)
                # Rim edge in deeper amber for chunky tabletop silhouette
                sp_rim = ray_spike(xx, yy, base_a, min(base_len + 0.03, 0.89), hw * 1.28, inner=0.01)
                rgb, a = compose_over(fill_rgb(cell, cell, amber), sp_rim * spike_env * 0.48, rgb, a)

        # Bold diagonal counter-cross flash (f0..f4)
        cross_env = (1.0 - smoothstep(0.18, 0.62, u))
        if cross_env > 0.01:
            for ang_c in (math.pi / 4.0, -math.pi / 4.0):
                c_a = math.cos(ang_c)
                s_a = math.sin(ang_c)
                len_c = 0.46 + 0.30 * u
                w_c = 0.048 * (1.0 - 0.5 * u)
                d = segment_dist(xx, yy, -c_a * len_c, -s_a * len_c, c_a * len_c, s_a * len_c)
                bar = smoothstep(w_c + 0.012, w_c * 0.2, d)
                rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, white), bar * cross_env * 0.90)

        # Blinding diamond core (strongest f0..f2)
        core_env = (1.0 - smoothstep(0.08, 0.56, u))
        if core_env > 0.01:
            dm_outer = rotated_diamond(xx, yy, 0.0, 0.0, 0.34 + 0.14 * u, 0.34 + 0.14 * u, 0.0, 1.3)
            dm_inner = rotated_diamond(xx, yy, 0.0, 0.0, 0.20 + 0.08 * u, 0.20 + 0.08 * u, math.pi / 4.0, 1.1)
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, gold_hi), smoothstep(0.15, 0.65, dm_outer) * core_env * 0.90)
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, white), smoothstep(0.10, 0.55, dm_inner) * core_env)

        # Shattering angular counter shards + golden embers (f3..f7)
        if u >= 0.26:
            su = (u - 0.26) / 0.74
            rng = np.random.default_rng(777)
            for k in range(14):
                sa = float(rng.uniform(0, 2 * math.pi))
                spd = float(rng.uniform(0.32, 0.72))
                sr = 0.16 + spd * su ** 0.72
                sx, sy = math.cos(sa) * sr, math.sin(sa) * sr
                rx = float(rng.uniform(0.042, 0.075)) * (1.0 - 0.58 * su)
                ry = rx * float(rng.uniform(0.45, 0.68))
                shard = rotated_diamond(xx, yy, sx, sy, max(rx, 0.016), max(ry, 0.011), sa, 0.8)
                shard_a = smoothstep(0.08, 0.42, shard) * (1.0 - 0.72 * su) ** 0.75
                col = white if k % 3 == 0 else (gold_hi if k % 3 == 1 else gold_mid)
                rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, col), shard_a * 0.95)
            # Small dissipating embers
            for k in range(12):
                sa = float(rng.uniform(0, 2 * math.pi))
                sr = 0.24 + float(rng.uniform(0.18, 0.52)) * su
                sx, sy = math.cos(sa) * sr, math.sin(sa) * sr + 0.05 * su
                d = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
                em = smoothstep(0.036 * (1.0 - 0.42 * su), 0.008, d) * (1.0 - su * 0.68)
                rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, gold_hi), em)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 2. fx_beam (128px, horizontally seamless X-periodic, pure white) -------

def gen_fx_beam(cell=128):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    # Periodic horizontal angle in [0, 2π) — exact wrap across x = -1 and x = +1
    u_x = (np.arange(cell, dtype=np.float32) / cell) * (2.0 * math.pi)
    tx = np.broadcast_to(u_x[None, :], (cell, cell))

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        phase = f * (2.0 * math.pi / FRAMES)
        rgb, a = new_canvas(cell)

        # Intensity envelope: blazing hot f0..f3, crackling taper f4..f7
        power = 1.0 if u < 0.42 else max(0.24, 1.0 - (u - 0.42) / 0.62 * 0.76)
        width_scale = (0.85 + 0.30 * math.sin(u * math.pi)) if u < 0.55 else (1.0 - 0.58 * (u - 0.55) / 0.45)
        width_scale = max(0.32, width_scale)

        # Subtle periodic core undulation & traveling plasma pulses
        pulse = 1.0 + 0.24 * np.sin(2.0 * tx - phase * 2.0) + 0.14 * np.cos(4.0 * tx - phase * 3.0)
        core_w = 0.15 * width_scale * pulse
        outer_w = 0.42 * width_scale * (1.0 + 0.18 * np.sin(3.0 * tx - phase))

        # Soft outer luminous sheath (strictly zero at top/bottom edges)
        outer = np.exp(-((yy / np.maximum(outer_w, 0.04)) ** 2) * 1.9) * 0.62 * power
        # Crisp hot inner core
        core = np.exp(-((yy / np.maximum(core_w, 0.02)) ** 2) * 2.8) * power
        core_hard = smoothstep(core_w * 0.95, core_w * 0.28, np.abs(yy)) * power

        # Two crisp traveling sinusoidal lightning arcs (100% periodic in X)
        arc1_y = (0.20 + 0.10 * np.sin(tx * 2.0 + phase)) * np.sin(tx * 3.0 - phase * 2.0) * width_scale
        arc2_y = (0.18 + 0.08 * np.cos(tx * 3.0 - phase)) * np.sin(tx * 2.0 + phase * 3.0 + 1.1) * width_scale
        arc1 = smoothstep(0.055, 0.012, np.abs(yy - arc1_y)) * (0.72 + 0.28 * np.sin(tx * 5.0 - phase)) * power
        arc2 = smoothstep(0.042, 0.010, np.abs(yy - arc2_y)) * 0.65 * power

        # Periodic plasma node beads traveling along centerline
        node_mask = np.zeros_like(yy)
        for n in range(2):
            nx = ((n * math.pi + phase * 1.5) % (2.0 * math.pi))
            dx = np.abs(tx - nx)
            dx = np.minimum(dx, 2.0 * math.pi - dx) * (1.0 / math.pi)
            nd = np.sqrt((dx * 2.2) ** 2 + (yy * 1.35) ** 2)
            node_mask = np.maximum(node_mask, smoothstep(0.28 * width_scale, 0.04, nd) * 0.85 * power)

        v_fade = 1.0 - smoothstep(0.76, 0.94, np.abs(yy))
        total_a = np.clip((outer + core * 0.85 + core_hard * 0.95 + arc1 * 0.85 + arc2 * 0.65 + node_mask * 0.70), 0.0, 1.0) * v_fade

        # Tintable pure white core, very pale cool-white outer rim
        lum = np.clip(0.84 + 0.16 * (core_hard + node_mask), 0.0, 1.0)
        rgb[..., 0] = lum
        rgb[..., 1] = np.clip(lum + 0.02, 0.0, 1.0)
        rgb[..., 2] = 1.0
        a = total_a
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 3. fx_muzzle (128px, directional +X, white tintable) ------------------

def gen_fx_muzzle(cell=128):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)
    ox = -0.46  # muzzle anchored toward -X so blast shoots +X

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)
        lx, ly = xx - ox, yy

        # f0: tight ignition diamond flash
        if u <= 0.35:
            fu = 1.0 - u / 0.35
            dm = rotated_diamond(lx, ly, 0.10, 0.0, 0.24 + 0.16 * u, 0.20 + 0.10 * u, 0.0, 1.2)
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (1.0, 1.0, 0.98)), smoothstep(0.10, 0.60, dm) * fu)

        # f0..f4: jagged 3-prong directional flame cone + side gas vents
        if u <= 0.66:
            cu = u / 0.66
            env = smoothstep(0.0, 0.15, cu + 0.1) * (1.0 - smoothstep(0.35, 1.0, cu))
            main_len = 0.55 + 0.72 * min(cu * 1.8, 1.0)
            p_mid = ray_spike(lx, ly, 0.0, main_len, 0.22 * (1.0 - 0.35 * cu), inner=0.0)
            p_up = ray_spike(lx, ly, 0.36, main_len * 0.66, 0.12 * (1.0 - 0.4 * cu), inner=0.0)
            p_dn = ray_spike(lx, ly, -0.36, main_len * 0.66, 0.12 * (1.0 - 0.4 * cu), inner=0.0)
            # Side gas brake vents
            v_up = ray_spike(lx, ly, 1.25, 0.36 + 0.12 * cu, 0.095 * (1.0 - 0.4 * cu), inner=0.0)
            v_dn = ray_spike(lx, ly, -1.25, 0.36 + 0.12 * cu, 0.095 * (1.0 - 0.4 * cu), inner=0.0)
            blast = np.maximum.reduce([p_mid, p_up * 0.85, p_dn * 0.85, v_up * 0.72, v_dn * 0.72])
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (1.0, 0.98, 0.94)), blast * env)

        # f2..f7: drifting pale smoke puff & sharp spark streaks
        if u >= 0.22:
            su = (u - 0.22) / 0.78
            rng = np.random.default_rng(203)
            for k in range(5):
                px = 0.18 + (0.28 + k * 0.10) * su
                py = float(rng.uniform(-0.18, 0.18)) * (0.5 + su)
                pr = float(rng.uniform(0.12, 0.22)) * (0.7 + 0.8 * su)
                d = np.sqrt((lx - px) ** 2 + (ly - py) ** 2)
                puff = smoothstep(pr, pr * 0.22, d) * (1.0 - 0.76 * su) ** 0.9 * 0.52
                rgb, a = compose_over(rgb, a, fill_rgb(cell, cell, (0.90, 0.89, 0.86)), puff)
            for k in range(6):
                sa = float(rng.uniform(-0.55, 0.55))
                r0 = 0.18 + 0.62 * su
                r1 = r0 + 0.22 * (1.0 - 0.5 * su)
                d = segment_dist(lx, ly, math.cos(sa) * r0, math.sin(sa) * r0, math.cos(sa) * r1, math.sin(sa) * r1)
                sp = smoothstep(0.026, 0.005, d) * (1.0 - 0.74 * su)
                rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (1.0, 1.0, 0.96)), sp)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 4. fx_slash (256px, 140° crescent cleave facing +X, white tintable) ----

def gen_fx_slash(cell=256):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    rr = np.sqrt(xx * xx + yy * yy)
    ang = np.arctan2(yy, xx)
    noise = fbm_periodic(cell, [(8, 0.5), (16, 0.3), (32, 0.2)], seed=404)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)

        # Crescent sweeps from +72° down through 0° (+X) to -72°
        arc_span = math.radians(144.0)
        head_a = math.radians(78.0) - arc_span * (0.28 + 0.86 * u ** 0.72)
        tail_len = math.radians(118.0) * (1.0 - 0.25 * u)
        rel_a = (ang - head_a + math.pi) % (2.0 * math.pi) - math.pi
        # rel_a in [0, tail_len] is behind the leading tip
        in_arc = np.clip(rel_a / max(tail_len, 0.1), 0.0, 1.0)
        arc_valid = (rel_a >= -0.06) & (rel_a <= tail_len)

        radius = 0.56 + 0.16 * u
        taper = np.maximum(0.0, np.sin(in_arc * math.pi)) ** 0.58
        thickness = 0.20 * (1.0 - 0.48 * u) * taper
        # Slight leading-edge bias so the tip is razor sharp and chunky
        tip_boost = np.exp(-((rel_a - 0.05) / 0.18) ** 2)
        w = thickness + 0.05 * tip_boost * (1.0 - u)

        # Inner radius slightly jagged/torn in later frames
        tear = (noise - 0.5) * (0.04 + 0.18 * u)
        d = np.abs(rr - (radius + tear * (1.0 - (1.0 - in_arc) * 0.5)))
        blade = np.where(arc_valid, smoothstep(w, w * 0.16, d), 0.0)
        # Erosion in f4..f7 so crescent fractures into wisps
        if u > 0.38:
            eu = (u - 0.38) / 0.62
            erode = smoothstep(eu * 0.62, eu * 0.62 + 0.28, noise * 0.72 + (1.0 - in_arc) * 0.48)
            blade *= erode

        # Tapered secondary parallel speed streak
        d2 = np.abs(rr - (radius - 0.16 - 0.04 * u))
        sw2 = 0.042 * (1.0 - 0.35 * u) * taper
        streak = np.where(arc_valid, smoothstep(sw2 + 0.006, sw2 * 0.2 + 0.001, d2) * (1.0 - u * 0.78) * 0.65, 0.0)

        env = smoothstep(0.0, 0.14, u + 0.08) * (1.0 - 0.72 * smoothstep(0.50, 1.0, u))
        core_col = fill_rgb(cell, cell, (1.0, 1.0, 1.0))
        soft_col = fill_rgb(cell, cell, (0.86, 0.90, 0.96))

        rgb, a = compose_over(rgb, a, soft_col, streak * env)
        rgb, a = add_glow(rgb, a, core_col, blade * env)

        # Leading-edge glint spark (f1..f4)
        if 0.08 <= u <= 0.60:
            hx, hy = math.cos(head_a) * radius, math.sin(head_a) * radius
            gl = rotated_diamond(xx, yy, hx, hy, 0.12, 0.055, head_a + math.pi / 2.0, 1.1)
            rgb, a = add_glow(rgb, a, core_col, smoothstep(0.10, 0.55, gl) * (1.0 - u / 0.62))

        # Flung sparks from the cut
        rng = np.random.default_rng(409)
        for k in range(10):
            sa = math.radians(float(rng.uniform(-62, 62)))
            sr = radius + 0.04 + float(rng.uniform(0.05, 0.22)) * u
            sx, sy = math.cos(sa) * sr, math.sin(sa) * sr
            sd = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
            sp = smoothstep(0.028 * (1.0 - 0.42 * u), 0.005, sd) * (1.0 - u * 0.65) * (0.4 + 0.6 * u)
            rgb, a = add_glow(rgb, a, core_col, sp)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 5. fx_slam (256px, foreshortened 55° ground shockwave, white tintable) --

def gen_fx_slam(cell=256):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    # Foreshortened elliptical coordinates
    ey = yy / FORESHORTEN
    er = np.sqrt(xx * xx + ey * ey)
    ang = np.arctan2(ey, xx)
    noise = fbm_periodic(cell, [(6, 0.5), (14, 0.3), (28, 0.2)], seed=505)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)

        # f0..f2: blinding ground impact flash + radial crack rays
        if u <= 0.42:
            fu = 1.0 - u / 0.42
            core = np.exp(-((er / (0.28 + 0.20 * u)) ** 2) * 2.4) * fu
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (1.0, 1.0, 0.98)), core)
            for k in range(8):
                ca = k * (math.pi / 4.0) + 0.22
                sp = ray_spike(xx, ey, ca, 0.52 + 0.26 * u, 0.055 * fu, inner=0.05)
                rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (1.0, 0.99, 0.95)), sp * fu * 0.88)

        # Primary chunky expanding elliptical shock ring
        jagged = 0.045 * (noise - 0.5)
        r1 = 0.16 + 0.64 * u ** 0.62 + jagged * u
        w1 = 0.095 * (1.0 - 0.64 * u)
        ring1 = ring_mask(er, r1, w1, 0.020) * (1.0 - u) ** 0.68
        rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (1.0, 1.0, 1.0)), ring1 * 0.95)

        # Trailing inner echo ring (f1..f6)
        if u >= 0.14:
            ru = (u - 0.14) / 0.86
            r2 = 0.08 + 0.50 * ru ** 0.72
            w2 = 0.036 * (1.0 - 0.55 * ru)
            ring2 = ring_mask(er, r2, w2, 0.015) * (1.0 - ru) * 0.72
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, (0.92, 0.94, 0.98)), ring2)

        # Settling pale dust halo under shock ring (f2..f7)
        if u >= 0.18:
            du = (u - 0.18) / 0.82
            dust = np.exp(-(((er - r1 * 0.92) / (0.14 + 0.08 * du)) ** 2)) * (0.45 + 0.55 * noise)
            dust *= (1.0 - du) * 0.42
            rgb, a = compose_over(rgb, a, fill_rgb(cell, cell, (0.85, 0.84, 0.82)), dust)

        # Flying angular debris chunks arcing upward in screen Y
        rng = np.random.default_rng(512)
        for k in range(10):
            da = float(rng.uniform(0, 2 * math.pi))
            dist = 0.14 + float(rng.uniform(0.32, 0.62)) * u ** 0.70
            lift = float(rng.uniform(0.14, 0.34)) * 4.0 * u * (1.0 - u)
            dx = math.cos(da) * dist
            dy = math.sin(da) * dist * FORESHORTEN + lift
            sz = float(rng.uniform(0.034, 0.056)) * (1.0 - 0.35 * u)
            chunk = rotated_diamond(xx, yy, dx, dy, sz, sz * 0.78, da + u * 3.0, 0.85)
            chunk_a = smoothstep(0.10, 0.45, chunk) * (1.0 - u * 0.78)
            rgb, a = compose_over(rgb, a, fill_rgb(cell, cell, (0.95, 0.95, 0.96)), chunk_a)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 6. fx_hit (128px, crisp white radial impact sparks) -------------------

def gen_fx_hit(cell=128):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    rr = np.sqrt(xx * xx + yy * yy)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)
        white = fill_rgb(cell, cell, (1.0, 1.0, 1.0))

        # f0..f2: sharp kinetic diamond star flash (not a soft sun ball)
        if u <= 0.36:
            fu = 1.0 - u / 0.36
            dm1 = rotated_diamond(xx, yy, 0.0, 0.0, 0.34 + 0.14 * u, 0.11, 0.35, 1.1)
            dm2 = rotated_diamond(xx, yy, 0.0, 0.0, 0.11, 0.30 + 0.12 * u, 0.35, 1.1)
            core = smoothstep(0.24 + 0.06 * u, 0.05, rr)
            flash = np.maximum.reduce([core, smoothstep(0.12, 0.58, dm1), smoothstep(0.12, 0.58, dm2)])
            rgb, a = add_glow(rgb, a, white, flash * fu)

        # Quick thin crackle ring that vanishes early (f0..f4)
        if 0.06 <= u <= 0.56:
            ru = (u - 0.06) / 0.50
            rg = ring_mask(rr, 0.16 + 0.38 * ru, 0.030 * (1.0 - 0.7 * ru), 0.014) * (1.0 - ru) ** 1.2 * 0.70
            rgb, a = add_glow(rgb, a, white, rg)

        # 7 asymmetric sharp spark needles flying outward & snapping into bright dots
        rng = np.random.default_rng(606)
        for k in range(7):
            sa = k * (2.0 * math.pi / 7.0) + float(rng.uniform(-0.34, 0.34))
            spd = float(rng.uniform(0.38, 0.80))
            r_head = 0.16 + spd * u ** 0.70
            tail = max(0.05, 0.34 * (1.0 - u * 0.95))
            r_tail = max(0.02, r_head - tail)
            x0, y0 = math.cos(sa) * r_tail, math.sin(sa) * r_tail
            x1, y1 = math.cos(sa) * r_head, math.sin(sa) * r_head
            d = segment_dist(xx, yy, x0, y0, x1, y1)
            w = float(rng.uniform(0.034, 0.054)) * (1.0 - 0.45 * u)
            sp = smoothstep(w + 0.012, w * 0.18, d) * (1.0 - 0.72 * u ** 1.15)
            rgb, a = add_glow(rgb, a, white, sp)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 7. fx_smoke (128px, seamless 8-frame looping billowing smoke) ---------

def gen_fx_smoke(cell=128):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    noise = fbm_periodic(cell, [(4, 0.5), (8, 0.3), (16, 0.2)], seed=707)
    fade = radial_edge_fade(xx, yy, 0.78, 0.94)

    dark = np.array([0.22, 0.20, 0.19], dtype=np.float32)
    mid = np.array([0.38, 0.35, 0.33], dtype=np.float32)
    rim = np.array([0.56, 0.52, 0.48], dtype=np.float32)

    # 7 looping puffs whose lifecycles are evenly phased over [0, 1)
    puffs = [
        (0.00, 0.00, 0.16, 0.30, 0.06),
        (0.14, -0.10, 0.15, 0.28, -0.04),
        (0.29, 0.11, 0.16, 0.31, 0.08),
        (0.43, -0.05, 0.17, 0.32, 0.03),
        (0.57, 0.08, 0.15, 0.29, -0.06),
        (0.71, -0.12, 0.14, 0.27, 0.05),
        (0.86, 0.04, 0.16, 0.30, -0.03),
    ]

    for f in range(FRAMES):
        base_t = f / float(FRAMES)  # periodic mod 1.0 -> seamless loop!
        rgb, a = new_canvas(cell)
        for ph, ox, r0, r1, sway in puffs:
            t = (base_t + ph) % 1.0
            cx = ox + sway * math.sin(t * 2.0 * math.pi)
            cy = -0.44 + 0.96 * t
            rad = r0 + (r1 - r0) * t ** 0.78
            dx, dy = xx - cx, yy - cy
            d = np.sqrt(dx * dx + dy * dy) + (noise - 0.5) * 0.09
            life = smoothstep(0.0, 0.20, t) * (1.0 - smoothstep(0.58, 1.0, t))
            puff_a = smoothstep(rad, rad * 0.35, d) * life * 0.78
            # Directional mini-sphere shading (light from upper-left)
            lit = np.clip(0.5 + (-dx * 0.65 + dy * 0.75) / max(rad, 0.1), 0.0, 1.0)
            col = np.where(
                lit[..., None] < 0.5,
                dark * (1.0 - lit[..., None] * 2.0) + mid * (lit[..., None] * 2.0),
                mid * (1.0 - (lit[..., None] - 0.5) * 2.0) + rim * ((lit[..., None] - 0.5) * 2.0),
            )
            rgb, a = compose_over(rgb, a, col, puff_a)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 8. fx_fire (128px, seamless 8-frame looping amber-crimson flame) ------

def gen_fx_fire(cell=128):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    fade = radial_edge_fade(xx, yy, 0.78, 0.94)

    white_y = np.array([1.00, 0.96, 0.68], dtype=np.float32)
    amber = np.array([1.00, 0.58, 0.12], dtype=np.float32)
    crimson = np.array([0.82, 0.16, 0.06], dtype=np.float32)

    # Periodic flame tongues
    tongues = [
        (0.00, 0.00, 0.28, 0.92, 0.07),
        (0.20, -0.17, 0.22, 0.72, -0.06),
        (0.42, 0.18, 0.22, 0.75, 0.08),
        (0.62, -0.09, 0.20, 0.80, 0.05),
        (0.82, 0.10, 0.19, 0.68, -0.05),
    ]

    for f in range(FRAMES):
        base_t = f / float(FRAMES)
        phase = base_t * 2.0 * math.pi
        rgb, a = new_canvas(cell)
        heat = np.zeros((cell, cell), dtype=np.float32)

        for ph, ox, w0, h0, sway in tongues:
            p = phase + ph * 2.0 * math.pi
            h_cur = h0 * (0.86 + 0.14 * math.sin(p))
            y_bot = -0.56
            ty = np.clip((yy - y_bot) / h_cur, 0.0, 1.0)
            cx = ox + sway * np.sin(ty * 4.5 - p) * ty
            width = w0 * (1.0 - ty ** 0.82) * (0.88 + 0.16 * np.cos(p + ty * 3.0))
            in_y = (yy >= y_bot - 0.08) & (yy <= y_bot + h_cur)
            d = np.abs(xx - cx) / np.maximum(width, 0.025)
            # Round bottom bowl smoothly
            bot_round = smoothstep(y_bot - 0.10, y_bot + 0.10, yy)
            val = np.where(in_y, (1.0 - d ** 1.65) * (1.0 - 0.45 * ty) * bot_round, 0.0)
            heat = np.maximum(heat, np.clip(val, 0.0, 1.0))

        # Subtle periodic flicker glow near base
        base_glow = np.exp(-(((xx * 1.15) ** 2 + ((yy + 0.34) * 1.45) ** 2) / 0.14)) * (0.55 + 0.12 * math.sin(phase))
        heat = np.clip(np.maximum(heat, base_glow * 0.85), 0.0, 1.0)

        fa = smoothstep(0.10, 0.42, heat)
        # 3-stop thermal ramp: crimson outer -> amber mid -> white-yellow core
        t1 = smoothstep(0.12, 0.52, heat)[..., None]
        t2 = smoothstep(0.55, 0.86, heat)[..., None]
        rgb = crimson * (1.0 - t1) + amber * t1
        rgb = rgb * (1.0 - t2) + white_y * t2
        a = fa

        # 5 looping rising sparks
        for k in range(5):
            st = (base_t + k * 0.20) % 1.0
            sx = math.sin(k * 2.1 + st * 4.0) * 0.24
            sy = -0.22 + st * 1.02
            d = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
            sp = smoothstep(0.032, 0.006, d) * smoothstep(0.0, 0.15, st) * (1.0 - smoothstep(0.65, 1.0, st))
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, white_y), sp)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 9. fx_explosion (512px, massive building destruction blast) -----------

def gen_fx_explosion(cell=512):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    rr = np.sqrt(xx * xx + yy * yy)
    ey = yy / FORESHORTEN
    er = np.sqrt(xx * xx + ey * ey)
    noise = fbm_periodic(cell, [(5, 0.45), (10, 0.30), (20, 0.16), (40, 0.09)], seed=909)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)

    white = np.array([1.00, 0.98, 0.90], dtype=np.float32)
    yellow = np.array([1.00, 0.84, 0.28], dtype=np.float32)
    orange = np.array([0.98, 0.46, 0.10], dtype=np.float32)
    crimson = np.array([0.74, 0.14, 0.05], dtype=np.float32)
    charcoal = np.array([0.19, 0.17, 0.16], dtype=np.float32)
    smoke_mid = np.array([0.34, 0.30, 0.28], dtype=np.float32)
    debris_col = np.array([0.16, 0.14, 0.13], dtype=np.float32)

    lobes = [
        (0.00, 0.04, 0.44, 0.00),
        (-0.28, -0.02, 0.30, 0.10),
        (0.28, 0.00, 0.31, 0.06),
        (-0.18, 0.24, 0.30, 0.14),
        (0.18, 0.22, 0.28, 0.12),
        (0.02, 0.34, 0.26, 0.18),
        (-0.22, -0.18, 0.24, 0.05),
        (0.22, -0.16, 0.24, 0.08),
    ]

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)

        # Foreshortened ground shock ring (f1..f6)
        if 0.08 <= u <= 0.88:
            ru = (u - 0.08) / 0.80
            sr = 0.22 + 0.62 * ru ** 0.60
            sw = 0.085 * (1.0 - 0.65 * ru)
            s_a = ring_mask(er, sr, sw, 0.022) * (1.0 - ru) ** 0.72
            s_col = yellow * (1.0 - ru) + smoke_mid * ru
            rgb, a = add_glow(rgb, a, s_col, s_a * 0.88)

        # Multi-lobed churning fireball & charcoal smoke cloud (merged smoothly via strong noise)
        warp_noise = fbm_periodic(cell, [(4, 0.52), (8, 0.28), (16, 0.14), (32, 0.06)], seed=922)
        cloud_field = np.zeros((cell, cell), dtype=np.float32)
        for lx, ly, lr, delay in lobes:
            lu = np.clip((u - delay) / (1.0 - delay), 0.0, 1.0)
            grow = 0.44 + 0.88 * lu ** 0.50
            cx = lx * (0.35 + 1.05 * lu ** 0.72)
            cy = ly * (0.35 + 0.85 * lu ** 0.72) + 0.12 * lu
            rad = lr * grow
            d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) + (noise - 0.5) * 0.24 + (warp_noise - 0.5) * 0.16
            v = smoothstep(rad, rad * 0.10, d)
            cloud_field = np.maximum(cloud_field, v)

        # Keep billowing charcoal smoke visible through f6..f7 before gentle fade
        cloud_env = 1.0 - 0.70 * smoothstep(0.60, 1.0, u)
        smoke_erode = 1.0 if u < 0.52 else smoothstep((u - 0.52) / 0.48 * 0.56, (u - 0.52) / 0.48 * 0.56 + 0.30, noise * 0.65 + warp_noise * 0.35)
        cloud_a = np.clip(cloud_field * cloud_env * smoke_erode, 0.0, 1.0)

        # Rich heat map: blinding white-yellow core f0..f2, blazing orange f3..f4, glowing embers in charcoal smoke f5..f7
        core_bias = np.exp(-(rr / (0.48 + 0.18 * u)) ** 2 * 2.0) * (1.0 - 0.72 * u)
        heat = cloud_field * (1.0 - 0.76 * u ** 0.85) + core_bias * 0.48
        heat = np.clip(heat + (noise - 0.5) * 0.28 + (warp_noise - 0.5) * 0.16, 0.0, 1.0)

        # Color ramp: charcoal -> smoke_mid -> crimson -> orange -> yellow -> white
        c0 = charcoal * (1.0 - smoothstep(0.05, 0.28, heat))[..., None] + smoke_mid * smoothstep(0.05, 0.28, heat)[..., None]
        c1 = c0 * (1.0 - smoothstep(0.28, 0.44, heat))[..., None] + crimson * smoothstep(0.28, 0.44, heat)[..., None]
        c2 = c1 * (1.0 - smoothstep(0.44, 0.62, heat))[..., None] + orange * smoothstep(0.44, 0.62, heat)[..., None]
        c3 = c2 * (1.0 - smoothstep(0.62, 0.78, heat))[..., None] + yellow * smoothstep(0.62, 0.78, heat)[..., None]
        c4 = c3 * (1.0 - smoothstep(0.78, 0.93, heat))[..., None] + white * smoothstep(0.78, 0.93, heat)[..., None]

        rgb, a = compose_over(rgb, a, c4, cloud_a * 0.97)

        # f0..f1: blinding white core flash + radial blast rays
        if u <= 0.30:
            fu = 1.0 - u / 0.30
            flash = np.exp(-((rr / (0.36 + 0.18 * u)) ** 2) * 2.0) * fu
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, white), flash)
            for k in range(10):
                ba = k * (2.0 * math.pi / 10.0) + 0.15
                sp = ray_spike(xx, yy, ba, 0.64 + 0.22 * u, 0.052 * fu, inner=0.06)
                rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, yellow), sp * fu * 0.90)

        # Flying dark masonry debris chunks (f1..f7 so f0 stays a clean blinding blast)
        rng = np.random.default_rng(915)
        if u >= 0.12:
            du = (u - 0.12) / 0.88
            for k in range(16):
                da = float(rng.uniform(0, 2 * math.pi))
                dist = 0.26 + float(rng.uniform(0.32, 0.56)) * du ** 0.72
                lift = float(rng.uniform(0.14, 0.38)) * 4.0 * du * (1.0 - du)
                dx = math.cos(da) * dist
                dy = math.sin(da) * dist * 0.72 + lift - 0.06 * du
                sz = float(rng.uniform(0.028, 0.050)) * (1.0 - 0.22 * du)
                ch = rotated_diamond(xx, yy, dx, dy, sz, sz * 0.68, da + u * 5.0, 0.8)
                ch_a = smoothstep(0.12, 0.48, ch) * (1.0 - 0.65 * smoothstep(0.65, 1.0, du))
                rgb, a = compose_over(rgb, a, fill_rgb(cell, cell, debris_col), ch_a)
        for k in range(18):
            ea = float(rng.uniform(0, 2 * math.pi))
            er_pos = 0.22 + float(rng.uniform(0.28, 0.62)) * u ** 0.78
            ex = math.cos(ea) * er_pos
            ey_pos = math.sin(ea) * er_pos * 0.80 + 0.18 * u
            ed = np.sqrt((xx - ex) ** 2 + (yy - ey_pos) ** 2)
            em = smoothstep(0.024 * (1.0 - 0.35 * u), 0.004, ed) * (0.4 + 0.6 * u) * (1.0 - u * 0.40)
            rgb, a = add_glow(rgb, a, fill_rgb(cell, cell, yellow if k % 2 == 0 else orange), em)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- 10. fx_dust (128px, foreshortened 55° radial warm ash dust ring) ------

def gen_fx_dust(cell=128):
    sheet = np.zeros((cell, cell * FRAMES, 4), dtype=np.uint8)
    xx, yy = grid(cell)
    noise = fbm_periodic(cell, [(5, 0.5), (10, 0.3), (20, 0.2)], seed=1010)
    fade = radial_edge_fade(xx, yy, 0.80, 0.94)

    ash_hi = np.array([0.76, 0.70, 0.62], dtype=np.float32)
    ash_lo = np.array([0.48, 0.44, 0.39], dtype=np.float32)

    for f in range(FRAMES):
        u = f / (FRAMES - 1)
        rgb, a = new_canvas(cell)
        rng = np.random.default_rng(1024)
        for k in range(14):
            pa = k * (2.0 * math.pi / 14.0) + float(rng.uniform(-0.18, 0.18))
            rad_ring = 0.15 + 0.48 * u ** 0.68
            px = math.cos(pa) * rad_ring
            py = math.sin(pa) * rad_ring * FORESHORTEN + 0.08 * u
            pr = float(rng.uniform(0.17, 0.26)) * (0.65 + 0.65 * u)
            d = np.sqrt((xx - px) ** 2 + (yy - py) ** 2) + (noise - 0.5) * 0.12
            life = smoothstep(0.0, 0.18, u + 0.08) * (1.0 - 0.74 * u) ** 0.82
            puff_a = smoothstep(pr, pr * 0.22, d) * life * 0.54
            lit = np.clip(0.5 + (yy - py) / max(pr, 0.08) * 0.8, 0.0, 1.0)[..., None]
            col = ash_lo * (1.0 - lit) + ash_hi * lit
            rgb, a = compose_over(rgb, a, col, puff_a)

        a *= fade
        sheet[:, f * cell : (f + 1) * cell] = pack_u8(rgb, a)
    return sheet


# ---- Preview contact sheets (dark Ashland background) ----------------------

def draw_label_text(canvas, x, y, text, col=(235, 232, 224)):
    """Tiny built-in 5x7 bitmap font so contact sheet needs no PIL."""
    FONT = {
        "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
        "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
        "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
        "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
        "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
        "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
        "G": ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
        "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
        "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
        "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
        "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
        "M": ["10001", "11011", "10101", "10001", "10001", "10001", "10001"],
        "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
        "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
        "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
        "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
        "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
        "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
        "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
        "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
        "W": ["10001", "10001", "10001", "10001", "10101", "11011", "10001"],
        "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
        "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
        "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
        "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
        " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
        "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
        "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
        "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
        "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
        "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
        "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
        "5": ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
        "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
        "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
        "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
        "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    }
    scale = 2
    cx = x
    for ch in text.upper():
        pat = FONT.get(ch, FONT[" "])
        for ry, row in enumerate(pat):
            for rx, bit in enumerate(row):
                if bit == "1":
                    py = y + ry * scale
                    px = cx + rx * scale
                    canvas[py : py + scale, px : px + scale, :3] = col
                    canvas[py : py + scale, px : px + scale, 3] = 255
        cx += 6 * scale


def downsample_box(img, target):
    h, w, _ = img.shape
    if h == target and w == target:
        return img
    if h % target == 0 and w % target == 0:
        fy, fx = h // target, w // target
        return (img.reshape(target, fy, target, fx, 4).astype(np.float32).mean(axis=(1, 3)) + 0.5).astype(np.uint8)
    # Bilinear resample (handles both upsampling and non-integer downsampling cleanly)
    ys = np.linspace(0, h - 1, target, dtype=np.float32)
    xs = np.linspace(0, w - 1, target, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0)[:, None, None]
    wx = (xs - x0)[None, :, None]
    f = img.astype(np.float32)
    top = f[y0[:, None], x0[None, :]] * (1.0 - wx) + f[y0[:, None], x1[None, :]] * wx
    bot = f[y1[:, None], x0[None, :]] * (1.0 - wx) + f[y1[:, None], x1[None, :]] * wx
    return (top * (1.0 - wy) + bot * wy + 0.5).astype(np.uint8)


def blend_over_ash(bg, src, tint=(1.0, 1.0, 1.0)):
    s_rgb = src[..., :3].astype(np.float32) / 255.0
    s_rgb[..., 0] *= tint[0]
    s_rgb[..., 1] *= tint[1]
    s_rgb[..., 2] *= tint[2]
    s_a = src[..., 3:4].astype(np.float32) / 255.0
    b_rgb = bg[..., :3].astype(np.float32) / 255.0
    out = b_rgb * (1.0 - s_a) + s_rgb * s_a
    res = np.empty_like(bg)
    res[..., :3] = (np.clip(out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    res[..., 3] = 255
    return res


def save_previews(preview_dir, sheets):
    os.makedirs(preview_dir, exist_ok=True)
    # 1. Contact sheet of all 10 strips at 128 px per cell
    cell = 128
    label_w = 210
    row_gap = 6
    h = len(sheets) * (cell + row_gap) + 12
    w = label_w + FRAMES * (cell + 2) + 10
    canvas = np.zeros((h, w, 4), dtype=np.uint8)
    canvas[..., 0], canvas[..., 1], canvas[..., 2], canvas[..., 3] = 36, 33, 30, 255

    for idx, (name, arr, src_cell) in enumerate(sheets):
        y0 = 6 + idx * (cell + row_gap)
        draw_label_text(canvas, 12, y0 + 50, name)
        draw_label_text(canvas, 12, y0 + 72, f"{src_cell}PX", (170, 165, 155))
        for f in range(FRAMES):
            x0 = label_w + f * (cell + 2)
            fr = downsample_box(arr[:, f * src_cell : (f + 1) * src_cell], cell)
            bg = np.empty((cell, cell, 4), dtype=np.uint8)
            bg[..., 0], bg[..., 1], bg[..., 2], bg[..., 3] = 52, 48, 43, 255
            canvas[y0 : y0 + cell, x0 : x0 + cell] = blend_over_ash(bg, fr)
            # Subtle frame border
            canvas[y0 : y0 + 1, x0 : x0 + cell, :3] = (78, 73, 66)
            canvas[y0 + cell - 1 : y0 + cell, x0 : x0 + cell, :3] = (78, 73, 66)
            canvas[y0 : y0 + cell, x0 : x0 + 1, :3] = (78, 73, 66)
            canvas[y0 : y0 + cell, x0 + cell - 1 : x0 + cell, :3] = (78, 73, 66)

    write_png(os.path.join(preview_dir, "fx_contact_sheet.png"), canvas)

    # 2. Hero close-up: Nemesis, Explosion, plus tinted Slash, Beam, Slam
    by_name = {n: (a, c) for n, a, c in sheets}
    hc = 220
    rows = [
        ("NEMESIS 2X", "fx_nemesis", (1.0, 1.0, 1.0)),
        ("EXPLOSION", "fx_explosion", (1.0, 1.0, 1.0)),
        ("SLASH GREEN", "fx_slash", (0.45, 0.98, 0.30)),
        ("BEAM VIOLET", "fx_beam", (0.68, 0.36, 1.00)),
        ("SLAM AMBER", "fx_slam", (1.00, 0.62, 0.20)),
    ]
    pick_frames = [0, 1, 2, 4, 6]
    hw = 190 + len(pick_frames) * (hc + 6) + 12
    hh = len(rows) * (hc + 10) + 16
    hero = np.zeros((hh, hw, 4), dtype=np.uint8)
    hero[..., 0], hero[..., 1], hero[..., 2], hero[..., 3] = 32, 29, 26, 255
    for ri, (label, key, tint) in enumerate(rows):
        arr, src_cell = by_name[key]
        y0 = 10 + ri * (hc + 10)
        draw_label_text(hero, 12, y0 + hc // 2 - 8, label)
        for fi, f in enumerate(pick_frames):
            x0 = 190 + fi * (hc + 6)
            fr = downsample_box(arr[:, f * src_cell : (f + 1) * src_cell], hc)
            bg = np.empty((hc, hc, 4), dtype=np.uint8)
            bg[..., 0], bg[..., 1], bg[..., 2], bg[..., 3] = 52, 48, 43, 255
            hero[y0 : y0 + hc, x0 : x0 + hc] = blend_over_ash(bg, fr, tint=tint)
            draw_label_text(hero, x0 + 6, y0 + 6, f"F{f}", (200, 195, 185))
    write_png(os.path.join(preview_dir, "fx_hero_nemesis_explosion.png"), hero)


def main():
    preview_dir = None
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1 :]
        if len(args) >= 2 and args[0] == "--preview-dir":
            preview_dir = args[1]

    specs = [
        ("fx_nemesis", 256, gen_fx_nemesis, False),
        ("fx_beam", 128, gen_fx_beam, True),
        ("fx_muzzle", 128, gen_fx_muzzle, False),
        ("fx_slash", 256, gen_fx_slash, False),
        ("fx_slam", 256, gen_fx_slam, False),
        ("fx_hit", 128, gen_fx_hit, False),
        ("fx_smoke", 128, gen_fx_smoke, False),
        ("fx_fire", 128, gen_fx_fire, False),
        ("fx_explosion", 512, gen_fx_explosion, False),
        ("fx_dust", 128, gen_fx_dust, False),
    ]

    os.makedirs(OUT_DIR, exist_ok=True)
    rendered = []
    ok = True
    for name, cell, fn, tiles_x in specs:
        sheet = fn(cell)
        out_path = os.path.join(OUT_DIR, f"{name}.png")
        write_png(out_path, sheet)
        counts = frame_nonempty(sheet, cell, FRAMES)
        if tiles_x:
            diffs = []
            for f in range(FRAMES):
                fr = sheet[:, f * cell : (f + 1) * cell]
                diffs.append(float(np.abs(fr[:, 0, :].astype(np.float32) - fr[:, -1, :].astype(np.float32)).mean()))
            max_diff = max(diffs)
            status = "WRAP_OK" if max_diff < 3.0 else "WRAP_SEAM"
            if max_diff >= 3.0 or min(counts) == 0:
                ok = False
            print(f"BAKED {name}.png {sheet.shape[1]}x{sheet.shape[0]} wrap_diff={max_diff:.2f} {status} min_px={min(counts)}")
        else:
            m = edge_margin(sheet, cell, FRAMES)
            status = "OK" if m >= 2 else "CROPPED"
            if m < 2 or min(counts) == 0:
                ok = False
            print(f"BAKED {name}.png {sheet.shape[1]}x{sheet.shape[0]} margin {m}px {status} min_px={min(counts)}")
        rendered.append((name, sheet, cell))

    if preview_dir:
        save_previews(preview_dir, rendered)
        print(f"PREVIEWS written to {preview_dir}")

    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
