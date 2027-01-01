"""Split the Ash-Keeper (general_endurance) into jointed parts and animate it.

    blender -b --factory-startup -P animate_endurance.py

Reads   assets/models/general_endurance.glb   (never written)
Writes  general_endurance_anim.blend          (next to this script)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from anim_kit import FRAMES, TAU, Pose, build_anim_blend, drop, trs
from mathutils import Matrix, Vector

GLB = os.path.normpath(os.path.join(HERE, "../../../../models/general_endurance.glb"))
OUT = os.path.join(HERE, "general_endurance_anim.blend")

PIVOTS = {
    "torso": (0.0, 0.0, 1.05),
    "robe_lower": (0.0, 0.0, 0.88),
    "head": (0.0, -0.02, 1.86),
    "arm_right": (-0.46, -0.02, 1.66),
    "arm_left": (0.46, -0.02, 1.66),
    "staff": (-0.68, -0.32, 1.42),
    "r1_brazier": (-0.68, -0.32, 2.34),
    "r1_belt": (0.0, -0.33, 0.71),
    "r2_flame": (-0.68, -0.32, 2.55),
    "r2_shoulders": (0.0, -0.02, 2.02),
}

PARENTS = {
    "head": "torso",
    "arm_right": "torso",
    "arm_left": "torso",
    "staff": "arm_right",
    "r1_brazier": "staff",
    "r1_belt": "torso",
    "r2_flame": "staff",
    "r2_shoulders": "torso",
}


def classify(src, c, mn, mx, mats):
    if src.startswith("Rank1"):
        return "r1_brazier" if c.z > 1.80 else "r1_belt"
    if src.startswith("Rank2"):
        return "r2_flame" if c.z > 2.30 else "r2_shoulders"
    if src.startswith("Mesh_Weapon"):
        return "staff"
    # Mesh_Body_endurance
    if c.z < 0.88:
        return "robe_lower"
    if c.z > 1.84 and abs(c.x) < 0.28:
        return "head"
    if c.x < -0.35 and 1.02 < c.z < 2.02:
        return "arm_right"
    if c.x > 0.35 and 0.68 < c.z < 2.02:
        return "arm_left"
    return "torso"


def idle(i):
    p, t = Pose(), i / float(FRAMES)
    w = math.sin(TAU * t)
    lag = math.sin(TAU * (t - 0.22))
    p.rig = trs((0.0, 0.0, 0.018 * w))
    p.parts["torso"] = trs((0.0, 0.0, 0.016 * w), (1.8 * w, 1.5 * lag, 0.0))
    p.parts["head"] = trs(rot=(-2.0 * lag, 0.0, 2.5 * math.sin(TAU * (t - 0.1))))
    p.parts["arm_right"] = trs(rot=(3.0 * lag, 0.0, 0.0))
    p.parts["arm_left"] = trs(rot=(-3.0 * lag, 2.5 * lag, 0.0))
    p.glow = 0.88 + 0.22 * w
    return p


def move(i):
    p, t = Pose(), i / float(FRAMES)
    s = math.sin(TAU * t)
    step = abs(math.sin(TAU * t))
    # Slow relentless monastic walk with swinging brazier staff.
    p.rig = trs((0.0, 0.0, 0.032 * step), (5.0, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(3.0, 3.0 * s, -4.5 * s))
    p.parts["robe_lower"] = trs(rot=(5.0 * s, -3.5 * s, 5.0 * s))
    p.parts["head"] = trs(rot=(-3.5, 0.0, 3.5 * s))
    p.parts["arm_right"] = trs(rot=(-16.0 * s, 0.0, 0.0))
    p.parts["arm_left"] = trs(rot=(18.0 * s, 0.0, 0.0))
    p.glow = 0.96 + 0.18 * step
    return p


def attack(i):
    p = Pose()
    #       1    2    3   HIT   5    6    7    8
    wind = [0.36, 0.74, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00][i]
    slam = [0.00, 0.00, 0.00, 1.00, 0.92, 0.62, 0.30, 0.08][i]
    p.rig = trs((0.0, 0.07 * wind - 0.12 * slam, 0.025 * wind), (-6.0 * wind + 9.0 * slam, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(-8.0 * wind + 11.0 * slam, 0.0, -10.0 * wind + 14.0 * slam))
    p.parts["head"] = trs(rot=(5.0 * wind - 6.0 * slam, 0.0, 6.0 * wind - 8.0 * slam))
    # Hoist brazier staff high, then drive iron butt into ground on frame 4 (HIT).
    p.parts["arm_right"] = trs(rot=(-44.0 * wind + 26.0 * slam, -6.0 * wind, 8.0 * wind - 8.0 * slam))
    p.parts["staff"] = trs(rot=(-10.0 * wind + 8.0 * slam, 0.0, 0.0))
    p.parts["arm_left"] = trs(rot=(16.0 * wind - 22.0 * slam, 6.0 * wind, 0.0))
    p.glow = [1.1, 1.4, 1.75, 2.35, 1.8, 1.35, 1.1, 1.0][i]
    p.flash = [0.0, 0.0, 0.0, 1.10, 0.60, 0.0, 0.0, 0.0][i]
    p.flash_mat = Matrix.Translation((-0.52, -0.56, 0.12))
    return p


def death(i):
    p = Pose()
    fall = [0.0, 0.04, 0.13, 0.32, 0.60, 0.87, 1.0, 1.0][i]
    bounce = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.04, 0.0][i]
    waist = Vector((0.0, 0.0, 1.05))
    # Pivot about the waist so the fallen figure stays centred in all 8 directions.
    p.rig = Matrix.Translation(Vector((0.0, 0.05 * fall, -0.78 * fall + bounce))) @ (
        Matrix.Translation(waist) @ trs(rot=(-84.0 * fall, 0.0, -8.0 * fall)) @ Matrix.Translation(-waist)
    )
    p.parts["head"] = trs(rot=(-14.0 * fall, 0.0, 12.0 * fall))
    p.parts["arm_right"] = trs(rot=(24.0 * fall, -18.0 * fall, 0.0))
    p.parts["arm_left"] = trs(rot=(20.0 * fall, 20.0 * fall, 0.0))
    p.parts["robe_lower"] = trs(rot=(8.0 * fall, 0.0, 0.0))
    # Keep the tall brazier staff angled closer to center so brazier/flame stay inside the 4.8 m frame.
    p.free["staff"] = drop(PIVOTS["staff"], i, 1, 5, (-0.72, 0.18, 0.08), (82.0, -10.0, -16.0))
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
            "name": "Mat_Endur_Flash",
            "base": (1.0, 0.32, 0.24, 1.0),
            "emit": (0.95, 0.08, 0.06, 1.0),
            "strength": 1.35,
            "style": "ring",
        },
        glow_scale=0.55,
    )


if __name__ == "__main__":
    print(main())
