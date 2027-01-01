"""Split the Quartermaster (general_logistics) into jointed parts and animate it.

    blender -b --factory-startup -P animate_logistics.py

Reads   assets/models/general_logistics.glb   (never written)
Writes  general_logistics_anim.blend          (next to this script)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from anim_kit import FRAMES, TAU, Pose, build_anim_blend, drop, mix, trs
from mathutils import Matrix

GLB = os.path.normpath(os.path.join(HERE, "../../../../models/general_logistics.glb"))
OUT = os.path.join(HERE, "general_logistics_anim.blend")

PIVOTS = {
    "chariot": (0.0, 0.0, 0.70),
    "head": (0.0, 0.12, 1.82),
    "arm_left": (0.28, 0.15, 1.64),
    "arm_right": (-0.28, 0.15, 1.64),
    "cape": (0.0, 0.22, 1.66),
    "baton": (0.49, -0.22, 1.84),
    "spyglass": (-0.25, -0.05, 1.38),
    "astrolabe": (0.64, -0.56, 1.40),
    "pennant_left": (0.45, 0.76, 2.00),
    "pennant_right": (-0.45, 0.76, 2.00),
    "r1_pennant_left": (0.46, 0.76, 2.45),
    "r1_pennant_right": (-0.46, 0.76, 2.45),
    "r1_hull": (0.0, 0.22, 0.72),
    "r2_astrolabe": (0.64, -0.56, 1.40),
    "r2_jets": (0.0, 1.20, 0.67),
}

PARENTS = {
    "head": "chariot",
    "arm_left": "chariot",
    "arm_right": "chariot",
    "cape": "chariot",
    "baton": "arm_left",
    "spyglass": "arm_right",
    "astrolabe": "chariot",
    "pennant_left": "chariot",
    "pennant_right": "chariot",
    "r1_pennant_left": "pennant_left",
    "r1_pennant_right": "pennant_right",
    "r1_hull": "chariot",
    "r2_astrolabe": "astrolabe",
    "r2_jets": "chariot",
}


def classify(src, c, mn, mx, mats):
    if src.startswith("Rank1"):
        if c.z > 2.0:
            return "r1_pennant_left" if c.x > 0.0 else "r1_pennant_right"
        return "r1_hull"
    if src.startswith("Rank2"):
        return "r2_astrolabe" if c.y < 0.0 else "r2_jets"
    if src.startswith("Mesh_Weapon"):
        if c.x > 0.25 and c.y < -0.30 and 1.15 <= c.z <= 1.78:
            return "astrolabe"
        if c.x > 0.35 and c.z > 1.68 and c.y > -0.45 and c.y < 0.10:
            return "baton"
        if c.x < -0.15 and c.y < 0.10 and c.z > 1.10:
            return "spyglass"
        if c.y > 0.45 and c.z > 1.50:
            return "pennant_left" if c.x > 0.0 else "pennant_right"
        return "chariot"
    # Mesh_Body_logistics
    if c.z > 1.82 and abs(c.x) < 0.25 and c.y < 0.35:
        return "head"
    if c.x > 0.23 and c.z > 1.54 and c.y < 0.25:
        return "arm_left"
    if c.x < -0.22 and 1.32 < c.z < 1.78 and c.y < 0.25:
        return "arm_right"
    if c.y > 0.22 and c.z > 0.95 and abs(c.x) < 0.56:
        return "cape"
    return "chariot"


def idle(i):
    p, t = Pose(), i / float(FRAMES)
    w = math.sin(TAU * t)
    lag = math.sin(TAU * (t - 0.22))
    p.rig = trs((0.0, 0.0, 0.055 * w), (1.5 * w, 2.0 * math.sin(TAU * (t + 0.1)), 0.0))
    p.parts["head"] = trs(rot=(2.0 * lag, 0.0, 5.0 * math.sin(TAU * (t - 0.1))))
    p.parts["arm_left"] = trs(rot=(-6.0 * lag, 0.0, 0.0))
    p.parts["arm_right"] = trs(rot=(4.0 * lag, 0.0, -5.0 * w))
    p.parts["cape"] = trs(rot=(5.0 + 4.5 * lag, 0.0, 0.0))
    p.parts["pennant_left"] = trs(rot=(4.0 * lag, 0.0, 5.0 * w))
    p.parts["pennant_right"] = trs(rot=(-4.0 * lag, 0.0, -5.0 * w))
    p.parts["astrolabe"] = trs(rot=(0.0, 0.0, 90.0 * t))
    p.glow = 0.95 + 0.12 * w
    return p


def move(i):
    p, t = Pose(), i / float(FRAMES)
    w = math.sin(TAU * t)
    lag = math.sin(TAU * (t - 0.25))
    # Chariot pitches forward and banks smoothly as it flies.
    p.rig = trs((0.0, 0.0, 0.04 * math.sin(2.0 * TAU * t)), (9.0 + 2.0 * w, 5.0 * w, -3.0 * lag))
    p.parts["head"] = trs(rot=(-6.0, 0.0, 0.0))
    p.parts["arm_left"] = trs(rot=(-14.0 + 4.0 * lag, 0.0, 0.0))
    p.parts["arm_right"] = trs(rot=(6.0 * lag, 0.0, 0.0))
    p.parts["cape"] = trs(rot=(24.0 + 8.0 * lag, 0.0, 3.0 * w))
    p.parts["pennant_left"] = trs(rot=(16.0 + 7.0 * lag, 0.0, 7.0 * w))
    p.parts["pennant_right"] = trs(rot=(16.0 - 7.0 * lag, 0.0, -7.0 * w))
    p.parts["astrolabe"] = trs(rot=(0.0, 0.0, 180.0 * t))
    p.glow = 1.05 + 0.18 * abs(w)
    return p


def attack(i):
    p, t = Pose(), i / float(FRAMES)
    #       1    2    3   HIT   5    6    7    8
    wind = [0.40, 0.80, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00][i]
    snap = [0.00, 0.00, 0.00, 1.00, 0.88, 0.56, 0.26, 0.06][i]
    p.rig = trs(
        (0.0, 0.08 * wind - 0.10 * snap, 0.09 * wind + 0.08 * snap),
        (-7.0 * wind + 10.0 * snap, 0.0, -5.0 * wind + 8.0 * snap),
    )
    p.parts["head"] = trs(rot=(4.0 * wind - 6.0 * snap, 0.0, 0.0))
    # Raise baton high on wind-up, snap forward pointing at target on HIT (frame 4).
    p.parts["arm_left"] = trs(rot=(-36.0 * wind + 52.0 * snap, -8.0 * wind, 10.0 * wind - 16.0 * snap))
    p.parts["arm_right"] = trs(rot=(8.0 * wind - 10.0 * snap, 0.0, 0.0))
    p.parts["cape"] = trs(rot=(-10.0 * wind + 28.0 * snap, 0.0, 0.0))
    p.parts["pennant_left"] = trs(rot=(-8.0 * wind + 20.0 * snap, 0.0, 0.0))
    p.parts["pennant_right"] = trs(rot=(-8.0 * wind + 20.0 * snap, 0.0, 0.0))
    p.parts["astrolabe"] = trs(rot=(0.0, 0.0, 90.0 * t + 90.0 * snap))
    p.glow = [1.1, 1.35, 1.65, 2.3, 1.75, 1.3, 1.1, 1.0][i]
    p.flash = [0.0, 0.0, 0.0, 1.05, 0.60, 0.0, 0.0, 0.0][i]
    p.flash_mat = Matrix.Translation((0.52, -0.78, 1.98))
    return p


def death(i):
    p = Pose()
    fall = [0.0, 0.05, 0.16, 0.36, 0.62, 0.88, 1.0, 1.0][i]
    bounce = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.04, 0.0][i]
    # Hover engine fails: drops onto Z = 0, noses down and lists starboard.
    p.rig = trs((0.0, 0.06 * fall, -0.34 * fall + bounce), (16.0 * fall, -28.0 * fall, 12.0 * fall))
    p.parts["head"] = trs(rot=(18.0 * fall, -14.0 * fall, 8.0 * fall))
    p.parts["arm_left"] = trs(rot=(26.0 * fall, 18.0 * fall, 0.0))
    p.parts["arm_right"] = trs(rot=(18.0 * fall, -14.0 * fall, 0.0))
    p.parts["cape"] = trs(rot=(30.0 * fall, 0.0, 0.0))
    p.free["baton"] = drop(PIVOTS["baton"], i, 1, 5, (0.96, -0.64, 0.06), (78.0, 20.0, 42.0))
    p.free["spyglass"] = drop(PIVOTS["spyglass"], i, 1, 5, (-0.78, -0.44, 0.06), (82.0, 0.0, -35.0))
    p.free["astrolabe"] = drop(PIVOTS["astrolabe"], i, 2, 6, (0.98, -0.84, 0.10), (72.0, -38.0, 48.0))
    p.free["pennant_left"] = drop(PIVOTS["pennant_left"], i, 1, 6, (0.86, 0.96, 0.07), (78.0, 22.0, 28.0))
    p.free["pennant_right"] = drop(PIVOTS["pennant_right"], i, 2, 6, (-0.86, 0.92, 0.07), (80.0, -24.0, -26.0))
    p.glow = [1.6, 1.1, 0.55, 0.85, 0.35, 0.14, 0.04, 0.0][i]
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
            "name": "Mat_Logi_Flash",
            "base": (0.25, 0.85, 1.0, 1.0),
            "emit": (0.04, 0.65, 1.0, 1.0),
            "strength": 1.20,
            "style": "star",
        },
        glow_scale=0.50,
    )


if __name__ == "__main__":
    print(main())
