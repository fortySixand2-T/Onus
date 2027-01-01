"""Split the Heir of Vael (general_synthesis) into jointed parts and animate it.

    blender -b --factory-startup -P animate_synthesis.py

Reads   assets/models/general_synthesis.glb   (never written)
Writes  general_synthesis_anim.blend          (next to this script)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from anim_kit import FRAMES, TAU, Pose, build_anim_blend, drop, mix, trs
from mathutils import Matrix, Vector

GLB = os.path.normpath(os.path.join(HERE, "../../../../models/general_synthesis.glb"))
OUT = os.path.join(HERE, "general_synthesis_anim.blend")

PIVOTS = {
    "torso": (0.0, 0.0, 1.02),
    "head": (0.0, 0.0, 1.72),
    "crown": (0.0, 0.0, 2.22),
    "arm_left": (0.44, 0.0, 1.56),
    "arm_right": (-0.42, 0.0, 1.56),
    "leg_left": (0.20, 0.0, 0.88),
    "leg_right": (-0.20, 0.0, 0.88),
    "glaive": (0.76, -0.16, 0.92),
    "r1_center": (0.0, -0.28, 0.52),
    "r1_leg_left": (0.485, -0.14, 0.37),
    "r1_leg_right": (-0.485, -0.14, 0.37),
    "r2_left": (0.544, 0.076, 2.053),
    "r2_right": (-0.544, 0.076, 2.053),
}

PARENTS = {
    "head": "torso",
    "crown": "torso",
    "arm_left": "torso",
    "arm_right": "torso",
    "glaive": "arm_left",
    "r1_center": "torso",
    "r1_leg_left": "leg_left",
    "r1_leg_right": "leg_right",
    "r2_left": "torso",
    "r2_right": "torso",
}


def classify(src, c, mn, mx, mats):
    if src.startswith("Rank1"):
        if abs(c.x) < 0.2:
            return "r1_center"
        return "r1_leg_left" if c.x > 0.0 else "r1_leg_right"
    if src.startswith("Rank2"):
        return "r2_left" if c.x > 0.0 else "r2_right"
    if src.startswith("Mesh_Weapon"):
        return "glaive"
    # Mesh_Body_synthesis
    if c.z > 1.98 and "Mat_Synth_Ember" in mats:
        return "crown"
    if c.z > 1.70 and abs(c.x) < 0.28:
        return "head"
    if c.z < 0.88 and "Mat_Synth_Coat" not in mats and abs(c.x) > 0.08:
        return "leg_left" if c.x > 0.0 else "leg_right"
    if c.x > 0.34 and 0.78 < c.z < 1.92:
        return "arm_left"
    if c.x < -0.34 and 0.78 < c.z < 1.92:
        return "arm_right"
    return "torso"


def idle(i):
    p, t = Pose(), i / float(FRAMES)
    w = math.sin(TAU * t)
    lag = math.sin(TAU * (t - 0.22))
    p.rig = trs((0.0, 0.0, 0.025 * w))
    p.parts["torso"] = trs((0.0, 0.0, 0.018 * w), (1.8 * w, 0.0, 0.0))
    p.parts["head"] = trs(rot=(-1.8 * lag, 0.0, 2.5 * math.sin(TAU * (t - 0.1))))
    p.parts["crown"] = trs((0.0, 0.0, 0.045 * lag), (0.0, 0.0, 45.0 * t))
    p.parts["arm_left"] = trs(rot=(3.0 * lag, 2.5 * lag, 0.0))
    p.parts["arm_right"] = trs(rot=(-2.5 * lag, -2.5 * lag, 0.0))
    p.parts["r2_left"] = trs((0.0, 0.0, 0.03 * lag))
    p.parts["r2_right"] = trs((0.0, 0.0, 0.03 * math.sin(TAU * (t + 0.3))))
    p.glow = 0.95 + 0.14 * w
    return p


def move(i):
    p, t = Pose(), i / float(FRAMES)
    s = math.sin(TAU * t)
    bob = abs(math.sin(TAU * t))
    p.rig = trs((0.0, 0.0, 0.045 * bob), (7.0, 0.0, 0.0))
    p.parts["torso"] = trs(rot=(3.0, -3.5 * s, -6.0 * s))
    p.parts["head"] = trs(rot=(-5.0, 0.0, 5.0 * s))
    p.parts["crown"] = trs((0.0, 0.0, 0.035 * math.cos(TAU * t)), (0.0, 0.0, 90.0 * t))
    p.parts["leg_left"] = trs(rot=(-28.0 * s, 0.0, 0.0))
    p.parts["leg_right"] = trs(rot=(28.0 * s, 0.0, 0.0))
    p.parts["arm_right"] = trs(rot=(-24.0 * s, 0.0, 0.0))
    # Carry glaive tilted forward-back comfortably along side during stride.
    p.parts["arm_left"] = trs(rot=(18.0 * s - 10.0, 6.0, 12.0))
    p.parts["glaive"] = trs(rot=(14.0, 0.0, -6.0))
    p.parts["r2_left"] = trs((0.0, 0.0, 0.03 * s))
    p.parts["r2_right"] = trs((0.0, 0.0, -0.03 * s))
    return p


def attack(i):
    p, t = Pose(), i / float(FRAMES)
    #       1    2    3   HIT   5    6    7    8
    wind = [0.38, 0.78, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00][i]
    cleave = [0.00, 0.00, 0.00, 1.00, 0.90, 0.58, 0.28, 0.06][i]
    p.rig = trs((0.0, 0.08 * wind - 0.16 * cleave, 0.02 * wind), (-5.0 * wind + 9.0 * cleave, 0.0, 0.0))
    # Twist right winding glaive high/back, then whip wide sweeping cleave across -Y on HIT.
    p.parts["torso"] = trs(rot=(-6.0 * wind + 8.0 * cleave, 0.0, -28.0 * wind + 44.0 * cleave))
    p.parts["head"] = trs(rot=(4.0 * wind - 4.0 * cleave, 0.0, 22.0 * wind - 28.0 * cleave))
    p.parts["crown"] = trs((0.0, 0.0, 0.06 * wind), (0.0, 0.0, 90.0 * t))
    p.parts["arm_left"] = trs(rot=(-42.0 * wind + 44.0 * cleave, 22.0 * wind - 18.0 * cleave, -30.0 * wind + 56.0 * cleave))
    p.parts["arm_right"] = trs(rot=(18.0 * wind - 26.0 * cleave, -12.0 * wind, 12.0 * cleave))
    p.parts["glaive"] = trs(rot=(-16.0 * wind + 26.0 * cleave, 0.0, 18.0 * cleave))
    p.parts["leg_left"] = trs(rot=(14.0 * cleave, 0.0, 0.0))
    p.parts["leg_right"] = trs(rot=(-12.0 * cleave, 0.0, 0.0))
    p.glow = [1.1, 1.35, 1.65, 2.3, 1.75, 1.3, 1.1, 1.0][i]
    p.flash = [0.0, 0.0, 0.0, 1.05, 0.58, 0.0, 0.0, 0.0][i]
    p.flash_mat = Matrix.Translation((0.0, -0.45, 1.24)) @ trs(rot=(8.0, -10.0, -8.0))
    return p


def death(i):
    p = Pose()
    fall = [0.0, 0.04, 0.14, 0.34, 0.62, 0.88, 1.0, 1.0][i]
    bounce = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.04, 0.0][i]
    waist = Vector((0.0, 0.0, 1.02))
    # Pivot about the waist so the fallen figure stays centred in all 8 directions.
    p.rig = Matrix.Translation(Vector((0.0, 0.05 * fall, -0.78 * fall + bounce))) @ (
        Matrix.Translation(waist) @ trs(rot=(-84.0 * fall, 0.0, 10.0 * fall)) @ Matrix.Translation(-waist)
    )
    p.parts["head"] = trs(rot=(-12.0 * fall, 0.0, 14.0 * fall))
    p.parts["arm_left"] = trs(rot=(24.0 * fall, 18.0 * fall, 0.0))
    p.parts["arm_right"] = trs(rot=(22.0 * fall, -20.0 * fall, 0.0))
    p.parts["leg_left"] = trs(rot=(14.0 * fall, 6.0 * fall, 0.0))
    p.parts["leg_right"] = trs(rot=(8.0 * fall, -8.0 * fall, 0.0))
    p.free["glaive"] = drop(PIVOTS["glaive"], i, 0, 5, (0.72, -0.24, 0.06), (86.0, 18.0, 42.0))
    p.free["crown"] = drop(PIVOTS["crown"], i, 1, 5, (-0.22, -0.62, 0.06), (78.0, -24.0, 52.0))
    p.free["r2_left"] = drop(PIVOTS["r2_left"], i, 1, 5, (0.72, 0.24, 0.05), (84.0, 0.0, 35.0))
    p.free["r2_right"] = drop(PIVOTS["r2_right"], i, 1, 5, (-0.70, 0.28, 0.05), (82.0, 0.0, -40.0))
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
            "name": "Mat_Synth_Flash",
            "base": (1.0, 0.72, 0.38, 1.0),
            "emit": (1.0, 0.42, 0.08, 1.0),
            "strength": 1.35,
            "style": "arc",
        },
        glow_scale=0.50,
    )


if __name__ == "__main__":
    print(main())
