# SPDX-License-Identifier: GPL-3.0-or-later
"""Animations en boucle des personnages, posées os par os : de vraies images clés, modifiables dans Blender.

Les angles sont en degrés dans le repère du personnage (il regarde vers -Y) :
x négatif = le membre part vers l'avant ; y et z sont inversés pour le côté droit.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import bpy
from mathutils import Matrix, Quaternion, Vector

FPS = 24
TAU = 2 * math.pi

Angles = tuple[float, float, float]


class Pose:
    def __init__(self) -> None:
        self.angles: dict[str, Angles] = {}
        self.hips = Vector((0, 0, 0))
        self.blink = 0.0

    def set(self, bone: str, x: float = 0, y: float = 0, z: float = 0) -> None:
        self.angles[bone] = (x, y, z)

    def side(self, bone: str, side: str, x: float = 0, y: float = 0, z: float = 0) -> None:
        sign = 1 if side == "L" else -1
        self.angles[f"{bone}.{side}"] = (x, y * sign, z * sign)

    def elbow(self, side: str, bend: float, y: float = 0) -> None:
        """Plie le coude vers l'avant en ramenant l'avant-bras, écarté au repos, dans l'axe du corps."""
        self.side("forearm", side, -bend, y, -30 * math.sin(math.radians(min(90.0, bend))))


def _wave(t: float, shift: float = 0.0) -> float:
    return math.sin(TAU * (t + shift))


def _blink(t: float, at: float) -> float:
    """Clignement bref autour de l'instant `at` de la boucle."""
    return max(0.0, 1 - abs(t - at) / 0.035)


def idle(t: float) -> Pose:
    p = Pose()
    breath = _wave(t * 2)
    p.hips.z = -0.004 + 0.004 * breath
    p.set("spine", 1.2 * breath)
    p.set("chest", -1.0 * breath, 0, 2 * _wave(t))
    p.set("head", 1.5 * _wave(t, 0.2), 2.5 * _wave(t, 0.1), 7 * _wave(t))
    for side in "LR":
        p.side("upper_arm", side, 2 * breath, 24 + 1.5 * breath)
        p.elbow(side, 14 + 2 * breath, 6)
    p.set("tail", 0, 0, 14 * _wave(t * 2))
    p.set("tail_tip", 0, 0, 20 * _wave(t * 2, -0.1))
    p.blink = max(_blink(t, 0.30), _blink(t, 0.78))
    return p


def _gait(t: float, *, stride: float, knee: float, arm: float, elbow: float, bounce: float, lean: float) -> Pose:
    p = Pose()
    p.hips.z = -0.018 + bounce * math.cos(2 * TAU * t)
    p.set("hips", lean * 0.4, 2.5 * _wave(t), 6 * math.cos(TAU * t))
    p.set("spine", lean * 0.4)
    p.set("chest", lean * 0.2, 0, -10 * math.cos(TAU * t))
    p.set("head", -lean * 0.8, 0, 4 * math.cos(TAU * t))
    for side, shift in (("L", 0.0), ("R", 0.5)):
        phase = t + shift
        swing = math.cos(TAU * phase)
        # La jambe part vers l'avant (x négatif) ; le genou ne plie que pendant le retour du pied.
        bend = max(0.0, math.sin(TAU * phase + math.pi + 0.35)) ** 1.5
        p.side("thigh", side, -stride * swing - knee * 0.30 * bend)
        p.side("shin", side, 4 + knee * bend)
        p.side("foot", side, 0.45 * stride * max(0.0, -swing) - 10 * max(0.0, swing) - 0.15 * knee * bend)
        p.side("upper_arm", side, arm * swing, 22)
        p.elbow(side, elbow + 10 * max(0.0, -swing), 4)
    p.set("tail", 0, 0, 16 * _wave(t))
    p.set("tail_tip", 0, 0, 22 * _wave(t, -0.12))
    return p


def walk(t: float) -> Pose:
    p = _gait(t, stride=27, knee=48, arm=26, elbow=16, bounce=0.012, lean=3)
    p.blink = _blink(t, 0.5)
    return p


def run(t: float) -> Pose:
    return _gait(t, stride=44, knee=88, arm=44, elbow=78, bounce=0.034, lean=14)


def wave(t: float) -> Pose:
    p = idle(t)
    shake = _wave(t * 4)
    p.side("upper_arm", "L", -8, -92)
    p.side("forearm", "L", 0, -34 + 20 * shake)
    p.side("hand", "L", 0, -4 + 12 * shake)
    p.set("head", 0, 5 + 2 * shake, 5)
    p.set("chest", 0, -3)
    return p


def jump(t: float) -> Pose:
    """Élan, saut, réception. Les pieds restent au sol pendant l'élan grâce à la flexion des genoux."""
    p = Pose()
    crouch = max(0.0, math.sin(math.pi * min(1.0, t / 0.30))) + 0.75 * max(0.0, math.sin(math.pi * max(0.0, (t - 0.70) / 0.30)))
    air = max(0.0, math.sin(math.pi * max(0.0, min(1.0, (t - 0.26) / 0.46))))
    p.hips.z = -0.135 * crouch + 0.42 * air
    p.set("hips", 12 * crouch)
    p.set("spine", 12 * crouch - 4 * air)
    p.set("head", -16 * crouch - 6 * air)
    for side in "LR":
        p.side("thigh", side, -58 * crouch - 12 * air, -7 * air)
        p.side("shin", side, 84 * crouch + 26 * air)
        p.side("foot", side, -38 * crouch + 34 * air)
        p.side("upper_arm", side, 36 * crouch - 18 * air, 20 - 118 * air)
        p.elbow(side, 22 + 20 * crouch, -10 * air)
    p.set("tail", -26 * air)
    return p


def dance(t: float) -> Pose:
    p = Pose()
    beat, sway = abs(_wave(t * 2)), _wave(t)
    p.hips = Vector((0.045 * sway, 0, -0.030 - 0.022 * beat))
    p.set("hips", 0, 7 * sway, 9 * sway)
    p.set("spine", 3, -8 * sway)
    p.set("chest", 0, -7 * sway, -14 * sway)
    p.set("head", 5 * _wave(t * 2), 9 * sway, 10 * sway)
    for side, sign in (("L", 1), ("R", -1)):
        lift = 0.5 + 0.5 * sign * sway
        p.side("upper_arm", side, -14 - 12 * beat, 2 - 88 * lift)
        p.elbow(side, 62, -22 * lift)
        p.side("thigh", side, -18 - 14 * beat, -5 - 5 * sign * sway)
        p.side("shin", side, 34 + 22 * beat)
        p.side("foot", side, -16 - 8 * beat)
    p.set("tail", 0, 0, 24 * _wave(t * 2))
    p.set("tail_tip", 0, 0, 26 * _wave(t * 2, -0.12))
    p.blink = _blink(t, 0.6)
    return p


# Nom : (fonction, durée d'une boucle en images). Les vitesses de déplacement sont dans le catalogue du backend.
ANIMATIONS: dict[str, tuple[Callable[[float], Pose], int]] = {
    "idle": (idle, 96),
    "walk": (walk, 26),
    "run": (run, 16),
    "wave": (wave, 72),
    "jump": (jump, 36),
    "dance": (dance, 48),
}


def _matrix(angles: Angles) -> Matrix:
    x, y, z = (math.radians(a) for a in angles)
    return Matrix.Rotation(z, 3, "Z") @ Matrix.Rotation(y, 3, "Y") @ Matrix.Rotation(x, 3, "X")


def create_action(rig: bpy.types.Object, name: str) -> bpy.types.Action:
    """Enregistre une boucle comme action Blender, avec une image clé toutes les deux images."""
    pose_at, length = ANIMATIONS[name]
    rig.animation_data_create()
    action = bpy.data.actions.new(f"{rig.name} {name}")
    rig.animation_data.action = action
    rest = {bone.name: bone.matrix_local.to_3x3() for bone in rig.data.bones}
    previous: dict[str, Quaternion] = {}
    for frame in range(0, length + 1, 2):
        pose = pose_at((frame % length) / length)
        for bone in rig.pose.bones:
            if bone.name == "root":
                continue
            if bone.name.startswith("eye"):
                # L'os de l'œil est vertical : le réduire sur sa longueur ferme l'œil.
                bone.scale = (1, 1 - 0.9 * pose.blink, 1)
                bone.keyframe_insert("scale", frame=frame)
                continue
            basis = rest[bone.name]
            rotation = (basis.inverted() @ _matrix(pose.angles.get(bone.name, (0, 0, 0))) @ basis).to_quaternion()
            if bone.name in previous:
                rotation.make_compatible(previous[bone.name])
            previous[bone.name] = bone.rotation_quaternion = rotation
            bone.keyframe_insert("rotation_quaternion", frame=frame)
            if bone.name == "hips":
                bone.location = basis.inverted() @ pose.hips
                bone.keyframe_insert("location", frame=frame)
    return action


def add_loop(rig: bpy.types.Object, name: str, last_frame: int, *, track_name: str | None = None) -> None:
    """Place l'animation sur une piste (NLA), répétée jusqu'à `last_frame`."""
    action = create_action(rig, name)
    rig.animation_data.action = None
    track = rig.animation_data.nla_tracks.new()
    track.name = track_name or name
    strip = track.strips.new(name, 0, action)
    length = ANIMATIONS[name][1]
    strip.action_frame_start, strip.action_frame_end = 0, length
    strip.repeat = max(1.0, last_frame / length)
