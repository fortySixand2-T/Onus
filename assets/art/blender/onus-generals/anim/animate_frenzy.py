"""Split the Brood-Mother (general_frenzy) into jointed parts and animate it.

    blender -b --factory-startup -P animate_frenzy.py

Reads   assets/models/general_frenzy.glb   (never written)
Writes  general_frenzy_anim.blend          (next to this script)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from anim_kit import FRAMES, TAU, Pose, build_anim_blend, drop, trs
from mathutils import Matrix

GLB = os.path.normpath(os.path.join(HERE, "../../../../models/general_frenzy.glb"))
OUT = os.path.join(HERE, "general_frenzy_anim.blend")

PIVOTS = {
    "torso": (0.0, 0.0, 0.95),
    "head": (0.0, -0.18, 1.50),
    "abdomen": (0.0, 0.26, 0.90),
    "leg_fl": (0.22, -0.14, 0.72),
    "leg_fr": (-0.22, -0.14, 0.72),
    "leg_bl": (0.26, 0.14, 0.68),
    "leg_br": (-0.26, 0.14, 0.68),
    "scythe_left": (0.38, -0.26, 1.24),
    "scythe_right": (-0.38, -0.26, 1.24),
    "r1_torso": (0.0, -0.35, 1.45),
    "r2_torso": (0.0, 0.10, 1.60),
}

PARENTS = {
    "head": "torso",
    "abdomen": "torso",
    "scythe_left": "torso",
    "scythe_right": "torso",
    "r1_torso": "torso",
    "r2_torso": "torso",
}


def classify(src, c, mn, mx, mats):
    if src.startswith("Rank1"):
        return "r1_torso"
    if src.startswith("Rank2"):
        return "r2_torso"
    if src.startswith("Mesh_Weapon"):
        return "scythe_left" if c.x > 0.0 else "scythe_right"
    # Mesh_Body_frenzy
    if c.z < 1.05 and abs(c.x) > 0.22:
        if c.y < 0.0:
            return "leg_fl" if c.x > 0.0 else "leg_fr"
        return "leg_bl" if c.x > 0.0 else "leg_br"
    if c.y > 0.26 and c.z > 0.45 and abs(c.x) < 0.46:
        return "abdomen"
    if c.z > 1.48 and c.y < 0.18 and abs(c.x) < 0.42:
        return "head"
    return "torso"


def idle(i):
    p, t = Pose(), i / float(FRAMES)
    w = math.sin(TAU * t)
    lag = math.sin(TAU * (t - 0.25))
    p.rig = trs((0.0, 0.0, 0.04 * w))
    p.parts["torso"] = trs((0.0, 0.0, 0.02 * w), (2.2 * w, 0.0, 0.0))
    p.parts["abdomen"] = trs(rot=(4.0 * lag, 0.0, 3.0 * w), scale=(1.0 + 0.03 * w, 1.0 + 0.03 * w, 1.0 + 0.02 * lag))
    p.parts["head"] = trs(rot=(-3.0 * lag, 0.0, 5.0 * math.sin(TAU * (t - 0.15))))
    p.parts["scythe_left"] = trs(rot=(3.0 * lag, 0.0, 6.0 * w))
    p.parts["scythe_right"] = trs(rot=(3.0 * lag, 0.0, -6.0 * w))
    p.glow = 0.90 + 0.22 * w
    return p


def move(i):
    p, t = Pose(), i / float(FRAMES)
    s = math.sin(TAU * t)
    lift_a = max(0.0, s)
    lift_b = max(0.0, -s)
    # Diagonal insectoid leg-pair ripple (FL+BR vs FR+BL).
    p.rig = trs((0.0, 0.0, 0.035 * abs(s)), (8.0, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(3.0, 3.5 * s, 5.5 * s))
    p.parts["abdomen"] = trs(rot=(-4.0, -3.5 * s, -9.0 * s))
    p.parts["head"] = trs(rot=(-6.0, 0.0, -6.0 * s))
    p.parts["leg_fl"] = trs((0.0, 0.0, 0.05 * lift_a), (0.0, -8.0 * lift_a, -18.0 * s))
    p.parts["leg_br"] = trs((0.0, 0.0, 0.05 * lift_a), (0.0, 8.0 * lift_a, -18.0 * s))
    p.parts["leg_fr"] = trs((0.0, 0.0, 0.05 * lift_b), (0.0, 8.0 * lift_b, 18.0 * s))
    p.parts["leg_bl"] = trs((0.0, 0.0, 0.05 * lift_b), (0.0, -8.0 * lift_b, 18.0 * s))
    p.parts["scythe_left"] = trs(rot=(-6.0, 0.0, -14.0 + 6.0 * s))
    p.parts["scythe_right"] = trs(rot=(-6.0, 0.0, 14.0 + 6.0 * s))
    return p


def attack(i):
    p = Pose()
    #       1    2    3   HIT   5    6    7    8
    wind = [0.38, 0.78, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00][i]
    stab = [0.00, 0.00, 0.00, 1.00, 0.90, 0.58, 0.28, 0.06][i]
    p.rig = trs((0.0, 0.09 * wind - 0.16 * stab, 0.06 * wind), (-14.0 * wind + 14.0 * stab, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(-8.0 * wind + 10.0 * stab, 0.0, 0.0))
    p.parts["abdomen"] = trs(rot=(10.0 * wind - 8.0 * stab, 0.0, 0.0))
    p.parts["head"] = trs(rot=(6.0 * wind - 8.0 * stab, 0.0, 0.0))
    # Rear up spreading scythes wide, then lunge forward into an X-stab on frame 4 (HIT).
    p.parts["scythe_left"] = trs(rot=(-26.0 * wind + 26.0 * stab, 0.0, -34.0 * wind + 36.0 * stab))
    p.parts["scythe_right"] = trs(rot=(-26.0 * wind + 26.0 * stab, 0.0, 34.0 * wind - 36.0 * stab))
    p.glow = [1.1, 1.4, 1.75, 2.35, 1.75, 1.35, 1.1, 1.0][i]
    p.flash = [0.0, 0.0, 0.0, 1.05, 0.60, 0.0, 0.0, 0.0][i]
    p.flash_mat = Matrix.Translation((0.0, -0.82, 1.05))
    return p


def death(i):
    p = Pose()
    fall = [0.0, 0.05, 0.16, 0.36, 0.64, 0.90, 1.0, 1.0][i]
    p.rig = trs((0.0, 0.0, -0.46 * fall), (-12.0 * fall, 16.0 * fall, 8.0 * fall))
    p.parts["abdomen"] = trs(rot=(-24.0 * fall, 0.0, 0.0))
    p.parts["head"] = trs(rot=(26.0 * fall, -12.0 * fall, 0.0))
    # Legs curl and splay outward onto the ground.
    p.parts["leg_fl"] = trs((0.0, 0.0, 0.18 * fall), (18.0 * fall, -32.0 * fall, -16.0 * fall))
    p.parts["leg_fr"] = trs((0.0, 0.0, 0.18 * fall), (18.0 * fall, 32.0 * fall, 16.0 * fall))
    p.parts["leg_bl"] = trs((0.0, 0.0, 0.16 * fall), (-18.0 * fall, -30.0 * fall, 14.0 * fall))
    p.parts["leg_br"] = trs((0.0, 0.0, 0.16 * fall), (-18.0 * fall, 30.0 * fall, -14.0 * fall))
    p.free["scythe_left"] = drop(PIVOTS["scythe_left"], i, 1, 5, (0.86, -0.68, 0.08), (78.0, 16.0, 44.0))
    p.free["scythe_right"] = drop(PIVOTS["scythe_right"], i, 1, 5, (-0.84, -0.64, 0.08), (80.0, -18.0, -42.0))
    p.glow = [1.5, 1.0, 0.45, 0.78, 0.30, 0.12, 0.03, 0.0][i]
    return p


def main():
    return build_anim_blend(
        out_blend=OUT,
        glb_path=GLB,
        classify_fn=classify,
        pivot_fn=lambda n: PIVOTS[n],
        parent_of_fn=lambda n: PARENTS.get(n, "rig"),
        poses={"idle": idle, "move": move, "attack": attack, "death": death},
        flash_spec={
            "name": "Mat_Frenz_Flash",
            "base": (0.72, 1.0, 0.50, 1.0),
            "emit": (0.28, 1.0, 0.10, 1.0),
            "strength": 1.35,
            "style": "xslash",
        },
        glow_scale=0.55,
    )


if __name__ == "__main__":
    print(main())
