"""Split the Forge-Marshal (general_bulwark) into jointed parts and animate it.

    blender -b --factory-startup -P animate_bulwark.py

Reads   assets/models/general_bulwark.glb   (never written)
Writes  general_bulwark_anim.blend          (next to this script)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from anim_kit import FRAMES, TAU, Pose, build_anim_blend, drop, trs
from mathutils import Matrix, Vector

GLB = os.path.normpath(os.path.join(HERE, "../../../../models/general_bulwark.glb"))
OUT = os.path.join(HERE, "general_bulwark_anim.blend")

PIVOTS = {
    "torso": (0.0, 0.0, 1.05),
    "head": (0.0, -0.02, 1.86),
    "arm_left": (0.62, 0.0, 1.62),
    "arm_right": (-0.62, 0.0, 1.62),
    "leg_left": (0.28, 0.0, 0.86),
    "leg_right": (-0.28, 0.0, 0.86),
    "maul": (-0.80, -0.25, 1.05),
    "shield": (0.76, -0.30, 1.00),
    "r1_torso": (0.0, 0.22, 2.50),
    "r2_torso": (0.0, 0.17, 1.92),
    "r2_shield": (0.76, -0.30, 1.00),
}

PARENTS = {
    "head": "torso",
    "arm_left": "torso",
    "arm_right": "torso",
    "maul": "arm_right",
    "shield": "arm_left",
    "r1_torso": "torso",
    "r2_torso": "torso",
    "r2_shield": "shield",
}


def classify(src, c, mn, mx, mats):
    if src.startswith("Rank1"):
        return "r1_torso"
    if src.startswith("Rank2"):
        return "r2_torso" if c.z > 1.65 else "r2_shield"
    if src.startswith("Mesh_Weapon"):
        return "maul" if c.x < 0.0 else "shield"
    # Mesh_Body_bulwark
    if c.z < 0.86 and abs(c.x) > 0.08:
        return "leg_left" if c.x > 0.0 else "leg_right"
    if c.z > 1.79 and abs(c.x) < 0.22 and c.y < 0.12:
        return "head"
    if c.x < -0.50 and 0.78 < c.z < 1.98:
        return "arm_right"
    if c.x > 0.50 and 0.78 < c.z < 1.98:
        return "arm_left"
    return "torso"


def idle(i):
    p, t = Pose(), i / float(FRAMES)
    w = math.sin(TAU * t)
    lag = math.sin(TAU * (t - 0.2))
    p.rig = trs((0.0, 0.0, 0.022 * w))
    p.parts["torso"] = trs((0.0, 0.0, 0.015 * w), (1.5 * w, 0.0, 0.0))
    p.parts["head"] = trs(rot=(-1.5 * lag, 0.0, 2.0 * math.sin(TAU * (t - 0.15))))
    p.parts["arm_right"] = trs(rot=(3.0 * lag, -2.0 * lag, 0.0))
    p.parts["arm_left"] = trs(rot=(-2.0 * lag, 2.0 * lag, 0.0))
    p.glow = 0.90 + 0.18 * w
    return p


def move(i):
    p, t = Pose(), i / float(FRAMES)
    s = math.sin(TAU * t)
    thump = abs(math.sin(TAU * t))
    # Heavy armored stomp with noticeable side-to-side juggernaut roll.
    p.rig = trs((0.0, 0.0, 0.04 * thump), (6.0, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(3.0, 5.5 * s, -4.5 * s))
    p.parts["head"] = trs(rot=(-4.0, -3.0 * s, 3.0 * s))
    p.parts["leg_left"] = trs(rot=(-22.0 * s, 0.0, 0.0))
    p.parts["leg_right"] = trs(rot=(22.0 * s, 0.0, 0.0))
    p.parts["arm_right"] = trs(rot=(-18.0 * s, 0.0, 0.0))
    p.parts["arm_left"] = trs(rot=(10.0 * s - 8.0, 4.0, 0.0))
    p.glow = 1.0 + 0.16 * thump
    return p


def attack(i):
    p = Pose()
    #       1    2    3   HIT   5    6    7    8
    wind = [0.35, 0.72, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00][i]
    slam = [0.00, 0.00, 0.00, 1.00, 0.92, 0.62, 0.30, 0.08][i]
    p.rig = trs((0.0, 0.07 * wind - 0.14 * slam, 0.03 * wind), (-7.0 * wind + 11.0 * slam, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(-10.0 * wind + 14.0 * slam, 0.0, -14.0 * wind + 18.0 * slam))
    p.parts["head"] = trs(rot=(5.0 * wind - 8.0 * slam, 0.0, 8.0 * wind - 10.0 * slam))
    # Raise war-maul high overhead, then slam straight down into the ground on frame 4 (HIT).
    p.parts["arm_right"] = trs(rot=(-68.0 * wind + 46.0 * slam, -10.0 * wind, 12.0 * wind - 12.0 * slam))
    p.parts["maul"] = trs(rot=(-14.0 * wind + 18.0 * slam, 0.0, 0.0))
    # Brace tower shield forward-left to protect chest during hammer drop.
    p.parts["arm_left"] = trs(rot=(14.0 * wind - 10.0 * slam, 0.0, 12.0 * wind - 8.0 * slam))
    p.parts["leg_left"] = trs(rot=(12.0 * slam, 0.0, 0.0))
    p.parts["leg_right"] = trs(rot=(-10.0 * slam, 0.0, 0.0))
    p.glow = [1.1, 1.35, 1.65, 2.35, 1.8, 1.35, 1.1, 1.0][i]
    p.flash = [0.0, 0.0, 0.0, 1.15, 0.65, 0.0, 0.0, 0.0][i]
    p.flash_mat = Matrix.Translation((-0.38, -0.82, 0.14))
    return p


def death(i):
    p = Pose()
    fall = [0.0, 0.03, 0.12, 0.30, 0.58, 0.86, 1.0, 1.0][i]
    bounce = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.04, 0.0][i]
    waist = Vector((0.0, 0.0, 1.05))
    # Pivot about the waist so the fallen juggernaut stays centred in all 8 directions.
    p.rig = Matrix.Translation(Vector((0.0, -0.04 * fall, -0.78 * fall + bounce))) @ (
        Matrix.Translation(waist) @ trs(rot=(84.0 * fall, 10.0 * fall, 0.0)) @ Matrix.Translation(-waist)
    )
    p.parts["head"] = trs(rot=(14.0 * fall, 0.0, -10.0 * fall))
    p.parts["arm_right"] = trs(rot=(26.0 * fall, -20.0 * fall, 0.0))
    p.parts["arm_left"] = trs(rot=(22.0 * fall, 20.0 * fall, 0.0))
    p.parts["leg_left"] = trs(rot=(-12.0 * fall, 0.0, 0.0))
    p.parts["leg_right"] = trs(rot=(-6.0 * fall, 0.0, 0.0))
    p.free["maul"] = drop(PIVOTS["maul"], i, 1, 5, (-0.98, -0.48, 0.09), (86.0, -16.0, -42.0))
    p.free["shield"] = drop(PIVOTS["shield"], i, 1, 5, (0.94, -0.40, 0.09), (88.0, 12.0, 32.0))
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
            "name": "Mat_Bulw_Flash",
            "base": (1.0, 0.78, 0.25, 1.0),
            "emit": (1.0, 0.50, 0.05, 1.0),
            "strength": 1.35,
            "style": "ring",
        },
        glow_scale=0.50,
    )


if __name__ == "__main__":
    print(main())
