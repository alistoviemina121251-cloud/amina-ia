# SPDX-License-Identifier: GPL-3.0-or-later
"""Personnages 3D : un seul maillage articulé par un vrai squelette, donc modifiable et animable dans Blender.

Le personnage regarde vers -Y (vers la caméra par défaut). Sa gauche est du côté +X.
Les options viennent du backend (`backend/app/three_d/catalog.py`), qui les a déjà validées.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import bpy
from mathutils import Matrix, Vector

from mesh import MeshBuilder, Tint, Weights, curve, material, mix

# Largeur des épaules, du ventre et épaisseur des membres.
BUILDS = {
    "slim": (0.150, 0.125, 0.85),
    "average": (0.175, 0.150, 1.0),
    "strong": (0.235, 0.165, 1.25),
    "round": (0.195, 0.235, 1.15),
}

DARK = "#15131c"
WHITE = "#f7f5f2"


@dataclass
class Body:
    """Mesures communes au squelette et au maillage."""

    shoulder: float
    belly: float
    limb: float
    head: float  # rayon de la tête

    @property
    def shoulder_joint(self) -> Vector:
        return Vector((self.shoulder + 0.006, 0, 1.035))

    @property
    def elbow(self) -> Vector:
        return self.shoulder_joint + Vector((0.12, 0.01, -0.20))

    @property
    def wrist(self) -> Vector:
        return self.elbow + Vector((0.10, -0.015, -0.18))

    @property
    def hip(self) -> Vector:
        return Vector((max(0.075, self.belly * 0.5), 0, 0.64))

    @property
    def knee(self) -> Vector:
        return Vector((self.hip.x + 0.004, -0.008, 0.36))

    @property
    def ankle(self) -> Vector:
        return Vector((self.hip.x + 0.006, 0.01, 0.09))

    @property
    def head_center(self) -> Vector:
        return Vector((0, -0.005, 1.13 + self.head * 0.95))


def body_of(spec: dict) -> Body:
    shoulder, belly, limb = BUILDS[spec["build"]]
    size = {"human": 0.235, "robot": 0.225, "creature": 0.275}[spec["species"]]
    return Body(shoulder, belly, limb, size * spec["head_size"])


def mirror(v: Vector) -> Vector:
    return Vector((-v.x, v.y, v.z))


def smoothstep(low: float, high: float, value: float) -> float:
    t = max(0.0, min(1.0, (value - low) / (high - low)))
    return t * t * (3 - 2 * t)


# --- Squelette --------------------------------------------------------------------------------


def build_armature(name: str, body: Body, collection: bpy.types.Collection, *, tail: bool) -> bpy.types.Object:
    data = bpy.data.armatures.new(f"{name} squelette")
    rig = bpy.data.objects.new(name, data)
    collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def bone(bone_name: str, head: Vector, tail_: Vector, parent: str | None = None) -> None:
        item = data.edit_bones.new(bone_name)
        item.head, item.tail = head, tail_
        item.roll = 0
        if parent:
            item.parent = data.edit_bones[parent]

    at = lambda z, y=0.0: Vector((0, y, z))  # noqa: E731
    bone("root", at(0), at(0, 0.2))
    bone("hips", at(0.66), at(0.77), "root")
    bone("spine", at(0.77), at(0.93), "hips")
    bone("chest", at(0.93), at(1.09), "spine")
    bone("neck", at(1.09), at(1.15), "chest")
    bone("head", at(1.15), at(1.15 + body.head * 1.9), "neck")
    for side, flip in (("L", lambda v: v), ("R", mirror)):
        bone(f"upper_arm.{side}", flip(body.shoulder_joint), flip(body.elbow), "chest")
        bone(f"forearm.{side}", flip(body.elbow), flip(body.wrist), f"upper_arm.{side}")
        hand = body.wrist + (body.wrist - body.elbow).normalized() * 0.10
        bone(f"hand.{side}", flip(body.wrist), flip(hand), f"forearm.{side}")
        bone(f"thigh.{side}", flip(body.hip), flip(body.knee), "hips")
        bone(f"shin.{side}", flip(body.knee), flip(body.ankle), f"thigh.{side}")
        bone(f"foot.{side}", flip(body.ankle), flip(body.ankle + Vector((0.01, -0.13, -0.05))), f"shin.{side}")
        eye = body.head_center + Vector((0.36, -0.80, 0.04)) * body.head
        bone(f"eye.{side}", flip(eye), flip(eye + Vector((0, 0, 0.05))), "head")
    if tail:
        bone("tail", at(0.70, 0.12), at(0.74, 0.32), "hips")
        bone("tail_tip", at(0.74, 0.32), at(0.90, 0.46), "tail")
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    return rig


# --- Poids ----------------------------------------------------------------------------------


def torso_weights(v: Vector) -> Weights:
    chest = smoothstep(0.84, 0.99, v.z)
    hips = 1 - smoothstep(0.68, 0.82, v.z)
    return {"hips": hips, "chest": chest * (1 - hips), "spine": max(0.0, 1 - hips - chest * (1 - hips))}


def joint_weights(upper: str, lower: str, joint: Vector, direction: Vector, reach: float = 0.05):
    """Pli progressif autour d'une articulation (coude, genou)."""

    def weights(v: Vector) -> Weights:
        t = smoothstep(-reach, reach, (v - joint).dot(direction))
        return {upper: 1 - t, lower: t}

    return weights


# --- Corps --------------------------------------------------------------------------------------


class CharacterMesh:
    def __init__(self, spec: dict, body: Body) -> None:
        self.spec, self.body, self.mesh = spec, body, MeshBuilder()
        species = spec["species"]
        self.is_robot = species == "robot"
        finish = {"metallic": 0.75, "roughness": 0.32} if self.is_robot else {"roughness": 0.55}
        self.skin = material("Peau" if not self.is_robot else "Métal", spec["skin"], **finish)
        self.top = material("Haut", spec["top"], roughness=0.35 if self.is_robot else 0.8, metallic=0.3 if self.is_robot else 0.0)
        self.bottom = material("Bas", spec["bottom"], roughness=0.35 if self.is_robot else 0.85)
        self.shoes = material("Chaussures", spec["shoes"], roughness=0.45)
        self.hair = material("Cheveux", spec["hair"], roughness=0.5)
        self.accent = material("Accent", spec["accent"], roughness=0.6)
        self.dark = material("Sombre", DARK, roughness=0.4)

    def build(self, name: str, collection: bpy.types.Collection) -> bpy.types.Object:
        if self.is_robot:
            self.robot_body()
            self.robot_head()
        else:
            self.organic_body()
            self.organic_head()
            if self.spec["species"] == "human":
                self.hair_style()
            else:
                self.creature_features()
        self.accessory()
        return self.mesh.build(name, collection)

    def sides(self):
        yield "L", (lambda v: v)
        yield "R", mirror

    def lathe(self, profile: list[tuple[float, float, float]], mat: bpy.types.Material, weights, *, y: float = 0.0) -> None:
        """Forme tournée autour de l'axe vertical : (hauteur, rayon en X, rayon en Y)."""
        rows = curve([(z, rx, ry) for z, rx, ry in profile], 4)
        segments, vertices, faces = 28, [], []
        for z, rx, ry in rows:
            for s in range(segments):
                a = 2 * math.pi * s / segments
                vertices.append(Vector((math.cos(a) * max(rx, 0.0005), y + math.sin(a) * max(ry, 0.0005), z)))
        for r in range(len(rows) - 1):
            for s in range(segments):
                n = (s + 1) % segments
                faces.append((r * segments + s, r * segments + n, (r + 1) * segments + n, (r + 1) * segments + s))
        self.mesh.add(vertices, faces, mat, weights)

    # Humains et créatures

    def organic_body(self) -> None:
        b, m = self.body, self.mesh
        creature = self.spec["species"] == "creature"
        outfit = "none" if creature else self.spec["outfit"]
        s, w, k = b.shoulder, b.belly, b.limb
        shirt = self.skin if creature else self.top
        trousers = self.skin if creature else self.bottom

        depth = 0.74 if self.spec["build"] != "round" else 0.92
        self.lathe(
            [(0.56, 0.02, 0.02), (0.59, w * 0.86, w * depth * 0.9), (0.68, w * 1.02, w * depth), (0.78, w, w * depth * 0.96)],
            trousers,
            torso_weights,
        )
        self.lathe(
            [
                (0.755, w * 1.01, w * depth),
                (0.80, w * 1.04, w * depth * 1.02),
                (0.92, (w + s) * 0.53, w * depth * 1.02),
                (1.02, s * 1.04, s * 0.66),
                (1.085, s * 0.80, s * 0.50),
                (1.12, 0.062, 0.062),
            ],
            shirt,
            torso_weights,
        )
        m.tube([(0, 0, 1.07), (0, 0, 1.18)], [0.056, 0.054], self.skin, lambda v: {"neck": 1.0})
        if creature:
            belly = material("Ventre", mix(self.spec["skin"], "#ffffff", 0.55), roughness=0.7)
            m.ellipsoid((0, -w * depth * 0.50, 0.80), (w * 0.74, w * depth * 0.64, 0.155), belly, torso_weights, segments=32, rings=20)

        for side, flip in self.sides():
            self.arm(side, flip, outfit, k)
            self.leg(side, flip, outfit, k, trousers, creature)
        if outfit in ("dress", "coat"):
            self.skirt(outfit, w, depth)
        if outfit in ("hoodie", "coat"):
            m.ellipsoid((0, 0.075, 1.09), (0.115, 0.075, 0.07), shirt, {"chest": 1.0})
            for z in (0.84, 0.92, 1.0) if outfit == "coat" else ():
                m.ellipsoid((0, -self.torso_depth(z) - 0.004, z), (0.013, 0.008, 0.013), self.accent, torso_weights, segments=10, rings=6)
        if outfit == "overalls":
            self.overalls(w, s, depth)

    def torso_depth(self, z: float) -> float:
        depth = 0.74 if self.spec["build"] != "round" else 0.92
        t = smoothstep(0.80, 1.02, z)
        return self.body.belly * depth * 1.02 * (1 - t) + self.body.shoulder * 0.66 * t

    def arm(self, side: str, flip, outfit: str, k: float) -> None:
        b, m = self.body, self.mesh
        inner = b.shoulder_joint + Vector((-0.045, 0, -0.004))
        path = curve([flip(p) for p in (inner, b.shoulder_joint.lerp(b.elbow, 0.5), b.elbow, b.elbow.lerp(b.wrist, 0.5), b.wrist)], 4)
        radii = [0.050 * k * (1 - 0.30 * i / (len(path) - 1)) for i in range(len(path))]
        direction = flip((b.wrist - b.shoulder_joint).normalized())
        bend = joint_weights(f"upper_arm.{side}", f"forearm.{side}", flip(b.elbow), direction)
        shoulder_at = flip(b.shoulder_joint)

        def weights(v: Vector) -> Weights:
            chest = 1 - smoothstep(-0.05, 0.035, (v - shoulder_at).dot(direction))
            return {"chest": chest * 0.85, **{bone: w * (1 - chest * 0.85) for bone, w in bend(v).items()}}

        # Sous une manche, la peau commence plus bas : elle ne peut pas dépasser à l'épaule quand le bras se lève.
        hidden = 0 if outfit == "none" else 3
        m.tube(path[hidden:], radii[hidden:], self.skin, weights)
        if outfit != "none":
            count = len(path) // 2 - 1 if outfit in ("tshirt", "dress") else len(path) - 1
            sleeve = [r * (1.22 + 0.10 * i / count) for i, r in enumerate(radii[:count])]
            m.tube(path[:count], sleeve, self.top, weights, round_caps=False)
            m.ellipsoid(path[0], (sleeve[0],) * 3, self.top, weights, segments=16, rings=10)
        hand_at = b.wrist + (b.wrist - b.elbow).normalized() * 0.055
        tilt = Matrix.Rotation(math.radians(-28 if side == "L" else 28), 3, "Y")
        m.ellipsoid(flip(hand_at), (0.034 * k**0.5, 0.046 * k**0.5, 0.062), self.skin, {f"hand.{side}": 1.0}, rotation=tilt, segments=16, rings=10)
        thumb = [flip(hand_at + Vector(o)) for o in ((-0.004, -0.03, 0.022), (-0.012, -0.062, 0.002))]
        m.tube(thumb, [0.017, 0.014], self.skin, {f"hand.{side}": 1.0}, segments=10)

    def leg(self, side: str, flip, outfit: str, k: float, trousers: bpy.types.Material, creature: bool) -> None:
        b, m = self.body, self.mesh
        top = b.hip + Vector((0, 0, 0.02))
        path = curve([flip(p) for p in (top, b.hip.lerp(b.knee, 0.5), b.knee, b.knee.lerp(b.ankle, 0.5), b.ankle)], 4)
        radii = [0.078 * k * (1 - 0.34 * i / (len(path) - 1)) for i in range(len(path))]
        bend = joint_weights(f"thigh.{side}", f"shin.{side}", flip(b.knee), Vector((0, 0, -1)))
        bare = outfit == "dress"
        m.tube(path, radii, self.skin if bare else trousers, bend)
        if not bare and not creature:
            m.tube([flip(b.ankle + Vector((0, 0, 0.05))), flip(b.ankle + Vector((0, 0, 0.0)))], [radii[-1] * 1.18, radii[-1] * 1.22], trousers, {f"shin.{side}": 1.0}, round_caps=False)
        foot = {f"foot.{side}": 1.0}
        shoe = self.skin if creature else self.shoes
        center = flip(b.ankle + Vector((0.006, -0.045, -0.035)))
        m.ellipsoid(center, (0.060 * k**0.4, 0.118, 0.062), shoe, foot, segments=20, rings=12, deform=lambda p: Vector((p.x, p.y, max(p.z, -0.82))))
        if not creature:
            sole = material("Semelle", WHITE, roughness=0.7)
            m.ellipsoid(center + Vector((0, -0.002, -0.041)), (0.064 * k**0.4, 0.124, 0.015), sole, foot, squareness=0.6, segments=20, rings=8)

    def skirt(self, outfit: str, w: float, depth: float) -> None:
        low, flare = (0.40, 1.75) if outfit == "dress" else (0.34, 1.38)

        def weights(v: Vector) -> Weights:
            follow = (1 - smoothstep(low, 0.68, v.z)) * 0.62
            left = smoothstep(-0.10, 0.10, v.x)
            return {"hips": 1 - follow, "thigh.L": follow * left, "thigh.R": follow * (1 - left)}

        self.lathe(
            [(0.80, w * 1.05, w * depth * 1.04), (0.68, w * 1.18, w * depth * 1.25), (0.54, w * (flare + 1.1) / 2, w * depth * (flare + 1.3) / 2), (low, w * flare, w * depth * flare * 1.08), (low + 0.004, w * flare * 0.93, w * depth * flare)],
            self.top,
            weights,
        )
        if outfit == "dress":
            self.mesh.ellipsoid((0, 0, 0.785), (w * 1.07, w * depth * 1.07, 0.022), self.accent, torso_weights, squareness=0.8)

    def overalls(self, w: float, s: float, depth: float) -> None:
        m = self.mesh
        self.lathe([(0.74, w * 1.04, w * depth * 1.05), (0.80, w * 1.07, w * depth * 1.07), (0.86, w * 1.05, w * depth * 1.07)], self.bottom, torso_weights)
        front = -self.torso_depth(0.93)
        m.ellipsoid((0, front + 0.006, 0.92), (w * 0.55, 0.018, 0.085), self.bottom, torso_weights, squareness=0.35)
        for x in (-1, 1):
            strap = [(x * w * 0.45, front, 0.98), (x * s * 0.55, -self.torso_depth(1.03) * 0.95, 1.055), (x * s * 0.55, 0.0, 1.105), (x * s * 0.5, self.torso_depth(1.0), 1.03), (x * s * 0.3, self.torso_depth(0.9) + 0.004, 0.86)]
            m.tube(curve(strap, 5), [0.017] * 21, self.bottom, torso_weights, segments=8)
            m.ellipsoid((x * w * 0.43, front - 0.012, 0.985), (0.014, 0.008, 0.014), self.accent, torso_weights, segments=10, rings=6)

    # Tête

    def face_point(self, x: float, z: float, lift: float = 0.0) -> Vector:
        """Point de la surface du visage, en fraction du rayon de la tête."""
        r = self.body.head
        y = -0.93 * math.sqrt(max(0.0, 1 - (x / 0.96) ** 2 - z**2)) - lift
        return self.body.head_center + Vector((x * r, y * r, z * r))

    def organic_head(self) -> None:
        b, m, r = self.body, self.mesh, self.body.head
        head = {"head": 1.0}
        creature = self.spec["species"] == "creature"
        m.ellipsoid(
            b.head_center, (0.96 * r, 0.93 * r, r), self.skin, head, segments=40, rings=26,
            deform=lambda p: Vector((p.x * (1 - 0.14 * max(0.0, -p.z - 0.25)), p.y, p.z)),
        )  # fmt: skip
        self.eyes(0.36, 0.04, 1.12 if creature else 1.0)
        brow = self.dark if creature else self.hair
        for x in (-1, 1):
            arc = [self.face_point(x * a, z, 0.015) for a, z in ((0.20, 0.395), (0.36, 0.435), (0.52, 0.375))]
            m.tube(curve(arc, 4), [0.030 * r] * 9, brow, head, segments=8)
            cheek = material("Joues", mix(self.spec["skin"], "#ff5a5f", 0.28), roughness=0.7)
            m.ellipsoid(self.face_point(x * 0.60, -0.26, -0.030), (0.13 * r, 0.06 * r, 0.085 * r), cheek, head, segments=14, rings=8)
        nose = self.dark if creature else material("Nez", mix(self.spec["skin"], "#b4443c", 0.16), roughness=0.55)
        m.ellipsoid(self.face_point(0, -0.12, 0.02), (0.085 * r, 0.075 * r, 0.07 * r), nose, head, segments=16, rings=10)
        smile = [self.face_point(x, -0.36 + 0.5 * x * x, 0.004) for x in (-0.24, -0.12, 0, 0.12, 0.24)]
        m.tube(curve(smile, 4), [0.024 * r] * 17, material("Bouche", "#6e1f2b", roughness=0.5), head, segments=8)
        if not creature:
            for x in (-1, 1):
                m.ellipsoid(b.head_center + Vector((x * 0.95 * r, 0.02 * r, -0.04 * r)), (0.10 * r, 0.15 * r, 0.20 * r), self.skin, head, segments=14, rings=10)

    def eyes(self, x: float, z: float, scale: float) -> None:
        m, r = self.mesh, self.body.head
        white = material("Blanc des yeux", WHITE, roughness=0.25, coat=0.6)
        iris = material("Iris", self.spec["eyes"], roughness=0.3, coat=0.6)
        shine = material("Reflet", "#ffffff", glow=1.0)
        for side, sign in (("L", 1), ("R", -1)):
            weights = {f"eye.{side}": 1.0}
            at = self.face_point(sign * x, z, -0.045)
            for radii, forward, mat in (
                ((0.205, 0.080, 0.255), 0.0, white),
                ((0.138, 0.050, 0.178), 0.036, iris),
                ((0.082, 0.032, 0.110), 0.060, self.dark),
            ):
                offset = Vector((-sign * 0.02, -forward, 0)) * r
                m.ellipsoid(at + offset, tuple(v * r * scale for v in radii), mat, weights, segments=20, rings=12)
            m.ellipsoid(at + Vector((0.035, -0.088, 0.07)) * r, (0.034 * r, 0.016 * r, 0.040 * r), shine, weights, segments=10, rings=6)

    def hair_style(self) -> None:
        style = self.spec["hair_style"]
        if style == "bald":
            return
        m, r, c = self.mesh, self.body.head, self.body.head_center
        head = {"head": 1.0}
        tilt = Matrix.Rotation(math.radians(-30), 3, "X")
        thick = 1.09 if style != "curly" else 1.04
        m.ellipsoid(c + Vector((0, 0.03, 0.02)) * r, (1.0 * thick * r, 0.97 * thick * r, thick * r), self.hair, head, rotation=tilt, z_range=(0.02, 1.0), segments=32, rings=14)
        m.ellipsoid(c + Vector((0, 0.20, -0.02)) * r, (0.93 * r, 0.86 * r, 0.86 * r), self.hair, head, segments=28, rings=16)
        if style in ("short", "long", "bun"):
            # Mèches du front, de la raie vers les tempes.
            for x, z, size, roll in ((-0.52, 0.60, 0.30, 38), (-0.18, 0.76, 0.34, 22), (0.20, 0.76, 0.34, -20), (0.54, 0.58, 0.30, -40)):
                m.ellipsoid(self.face_point(x, z, -0.02), (size * r, 0.13 * r, size * 0.62 * r), self.hair, head, rotation=Matrix.Rotation(math.radians(roll), 3, "Y"), segments=16, rings=10)
        if style == "long":
            def flow(v: Vector) -> Weights:
                t = 1 - smoothstep(1.02, 1.20, v.z)
                return {"head": 1 - t * 0.55, "chest": t * 0.55}

            back = [c + Vector((0, 0.42 * r, 0.25 * r)), Vector((0, 0.60 * r, c.z - 0.6 * r)), Vector((0, 0.19, 1.04)), Vector((0, 0.185, 0.90))]
            m.tube(curve(back, 5), [0.74 * r + (0.12 - 0.74 * r) * (i / 15) ** 1.6 for i in range(16)], self.hair, flow, segments=20, flatten=0.55)
            for x in (-1, 1):
                lock = [c + Vector((x * 0.86, -0.18, 0.30)) * r, c + Vector((x * 1.02, -0.12, -0.35)) * r, c + Vector((x * 0.92, -0.10, -1.05)) * r]
                m.tube(curve(lock, 5), [0.17 * r - 0.010 * r * i for i in range(11)], self.hair, head, segments=12)
        elif style == "bun":
            m.ellipsoid(c + Vector((0, 0.62, 0.98)) * r, (0.40 * r, 0.40 * r, 0.38 * r), self.hair, head, segments=20, rings=12)
            m.ellipsoid(c + Vector((0, 0.44, 0.80)) * r, (0.24 * r, 0.24 * r, 0.10 * r), self.accent, head, segments=16, rings=8)
        elif style == "curly":
            golden = math.pi * (3 - math.sqrt(5))
            for i in range(46):
                z = 1 - i / 45 * 1.15
                ring = math.sqrt(max(0.0, 1 - z * z))
                p = Vector((math.cos(golden * i) * ring, math.sin(golden * i) * ring, z))
                if p.y < -0.30 and p.z < 0.62:
                    continue
                m.ellipsoid(c + p * r * 1.05, (0.27 * r,) * 3, self.hair, head, segments=12, rings=8)
        elif style == "spiky":
            for x, y, z, length in ((0, -0.55, 0.80, 0.55), (-0.36, -0.42, 0.82, 0.50), (0.36, -0.42, 0.82, 0.50), (0, -0.05, 1.0, 0.62), (-0.48, 0.05, 0.86, 0.52), (0.48, 0.05, 0.86, 0.52), (0, 0.50, 0.86, 0.55), (-0.42, 0.55, 0.62, 0.48), (0.42, 0.55, 0.62, 0.48), (0, 0.92, 0.38, 0.45), (-0.80, 0.30, 0.50, 0.40), (0.80, 0.30, 0.50, 0.40)):
                base = Vector((x, y, z)).normalized()
                lean = (base + Vector((0, -0.25, 0.35))).normalized()
                points = [c + base * r * 0.85, c + base * r * 1.02 + lean * r * length * 0.4, c + base * r * 1.02 + lean * r * length]
                m.tube(curve(points, 3), [0.30 * r, 0.28 * r, 0.25 * r, 0.20 * r, 0.14 * r, 0.08 * r, 0.02 * r], self.hair, head, segments=10)

    def creature_features(self) -> None:
        m, r, c = self.mesh, self.body.head, self.body.head_center
        head, ears = {"head": 1.0}, self.spec["ears"]
        inner = material("Intérieur d'oreille", mix(self.spec["skin"], "#ff9aa8", 0.5), roughness=0.7)
        for x in (-1, 1):
            if ears == "cat":
                base, tip = c + Vector((x * 0.55, 0.0, 0.72)) * r, c + Vector((x * 0.80, 0.02, 1.42)) * r
                m.tube([base, base.lerp(tip, 0.5), tip], [0.34 * r, 0.22 * r, 0.04 * r], self.skin, head, segments=16, flatten=0.5)
                front = Vector((0, -0.10 * r, 0))
                m.tube([base + front, base.lerp(tip, 0.5) + front, base.lerp(tip, 0.85) + front * 0.6], [0.22 * r, 0.14 * r, 0.04 * r], inner, head, segments=14, flatten=0.5)
            elif ears == "bear":
                m.ellipsoid(c + Vector((x * 0.72, 0.05, 0.80)) * r, (0.32 * r, 0.18 * r, 0.32 * r), self.skin, head, segments=20, rings=12)
                m.ellipsoid(c + Vector((x * 0.72, -0.07, 0.80)) * r, (0.20 * r, 0.12 * r, 0.20 * r), inner, head, segments=16, rings=10)
            elif ears == "rabbit":
                ear = curve([c + Vector(p) * r for p in ((x * 0.34, 0.05, 0.80), (x * 0.42, 0.10, 1.45), (x * 0.62, 0.16, 2.05))], 5)
                m.tube(ear, [(0.16 + 0.10 * math.sin(math.pi * i / 10)) * r for i in range(11)], self.skin, head, segments=16, flatten=0.45)
                m.tube([p + Vector((0, -0.07 * r, 0)) for p in ear[2:-1]], [(0.08 + 0.06 * math.sin(math.pi * i / 7)) * r for i in range(8)], inner, head, segments=12, flatten=0.5)
            else:
                horn = material("Cornes", mix(self.spec["accent"], "#fff2d8", 0.35), roughness=0.35)
                points = [c + Vector(p) * r for p in ((x * 0.50, 0.0, 0.74), (x * 0.82, 0.02, 1.05), (x * 0.78, -0.04, 1.48))]
                m.tube(curve(points, 5), [(0.19 - 0.017 * i) * r for i in range(11)], horn, head, segments=14)
        # Queue, plus épaisse au bout.
        def wag(v: Vector) -> Weights:
            t = smoothstep(0.26, 0.38, v.y)
            return {"tail": 1 - t, "tail_tip": t}

        tail = curve([(0, self.body.belly * 0.55, 0.68), (0, 0.24, 0.70), (0, 0.36, 0.78), (0, 0.44, 0.92)], 5)
        m.tube(tail, [0.040 + 0.0022 * i for i in range(16)], self.skin, wag)
        m.ellipsoid(tail[-1], (0.085, 0.085, 0.10), self.accent, {"tail_tip": 1.0}, segments=18, rings=12)

    # Robots

    def robot_body(self) -> None:
        b, m = self.body, self.mesh
        s, w, k = b.shoulder, b.belly, b.limb
        m.ellipsoid((0, 0, 0.665), (w * 0.95, w * 0.74, 0.075), self.bottom, {"hips": 1.0}, squareness=0.45)
        m.tube([(0, 0, 0.70), (0, 0, 0.84)], [0.062, 0.062], self.dark, torso_weights, round_caps=False)
        m.ellipsoid((0, 0, 0.955), (max(s * 1.02, w * 0.95), max(s, w) * 0.72, 0.145), self.top, {"chest": 1.0}, squareness=0.42, segments=36, rings=20)
        light = material("Voyant", self.spec["eyes"], glow=5.0)
        front = -max(s, w) * 0.72
        m.ellipsoid((0, front + 0.002, 0.985), (0.048, 0.014, 0.048), self.dark, {"chest": 1.0}, segments=24, rings=8)
        m.ellipsoid((0, front - 0.006, 0.985), (0.030, 0.012, 0.030), light, {"chest": 1.0}, segments=20, rings=8)
        for x in (-1, 0, 1):
            m.ellipsoid((x * 0.030, front + 0.004, 0.895), (0.010, 0.008, 0.006), self.accent, {"chest": 1.0}, segments=10, rings=6)
        m.tube([(0, 0, 1.06), (0, 0, 1.17)], [0.042, 0.042], self.dark, {"neck": 1.0}, round_caps=False)
        for side, flip in self.sides():
            upper, lower, hand = {f"upper_arm.{side}": 1.0}, {f"forearm.{side}": 1.0}, {f"hand.{side}": 1.0}
            m.ellipsoid(flip(b.shoulder_joint + Vector((0.012, 0, 0))), (0.066 * k**0.5,) * 3, self.accent, upper, segments=20, rings=12)
            m.tube([flip(b.shoulder_joint), flip(b.elbow)], [0.036 * k, 0.034 * k], self.skin, upper)
            m.ellipsoid(flip(b.elbow), (0.043 * k**0.5,) * 3, self.dark, lower, segments=16, rings=10)
            m.tube([flip(b.elbow.lerp(b.wrist, 0.18)), flip(b.wrist)], [0.040 * k, 0.052 * k], self.top, lower)
            direction = (b.wrist - b.elbow).normalized()
            m.ellipsoid(flip(b.wrist + direction * 0.035), (0.036,) * 3, self.dark, hand, segments=14, rings=8)
            for dx, dy in ((0.022, -0.016), (0.022, 0.020), (-0.024, -0.004)):
                start = b.wrist + direction * 0.045 + Vector((dx, dy, 0))
                m.tube([flip(start), flip(start + direction * 0.052)], [0.014, 0.012], self.skin, hand, segments=10)
            thigh, shin, foot = {f"thigh.{side}": 1.0}, {f"shin.{side}": 1.0}, {f"foot.{side}": 1.0}
            m.ellipsoid(flip(b.hip), (0.056,) * 3, self.dark, thigh, segments=16, rings=10)
            m.tube([flip(b.hip), flip(b.knee)], [0.044 * k, 0.040 * k], self.skin, thigh)
            m.ellipsoid(flip(b.knee), (0.050 * k**0.5,) * 3, self.accent, shin, segments=16, rings=10)
            m.tube([flip(b.knee.lerp(b.ankle, 0.2)), flip(b.ankle + Vector((0, 0, 0.02)))], [0.048 * k, 0.062 * k], self.bottom, shin)
            m.ellipsoid(flip(b.ankle + Vector((0.004, -0.04, -0.045))), (0.072, 0.118, 0.045), self.shoes, foot, squareness=0.5, segments=24, rings=12)

    def robot_head(self) -> None:
        m, r, c = self.mesh, self.body.head, self.body.head_center
        head = {"head": 1.0}
        m.ellipsoid(c, (1.06 * r, 0.90 * r, 0.88 * r), self.skin, head, squareness=0.48, segments=40, rings=26)
        screen = material("Écran", "#0b0d18", roughness=0.12, coat=1.0)
        m.ellipsoid(c + Vector((0, -0.62, 0.02)) * r, (0.84 * r, 0.34 * r, 0.60 * r), screen, head, squareness=0.48, segments=36, rings=20)
        glow = material("Yeux lumineux", self.spec["eyes"], glow=6.0)
        for side, sign in (("L", 1), ("R", -1)):
            m.ellipsoid(c + Vector((sign * 0.34, -0.945, 0.10)) * r, (0.135 * r, 0.04 * r, 0.185 * r), glow, {f"eye.{side}": 1.0}, segments=20, rings=12)
            m.ellipsoid(c + Vector((sign * 1.08, 0, 0)) * r, (0.13 * r, 0.26 * r, 0.26 * r), self.accent, head, segments=20, rings=12)
        smile = [c + Vector((x, -0.955, -0.27 + 0.7 * x * x)) * r for x in (-0.22, -0.11, 0, 0.11, 0.22)]
        m.tube(curve(smile, 4), [0.026 * r] * 17, glow, head, segments=8)
        if self.spec["accessory"] != "cap":
            m.tube([c + Vector((0, 0, 0.84)) * r, c + Vector((0, 0, 1.34)) * r], [0.035 * r, 0.028 * r], self.dark, head, segments=10)
            m.ellipsoid(c + Vector((0, 0, 1.42)) * r, (0.12 * r,) * 3, material("Antenne", self.spec["accent"], glow=2.5), head, segments=16, rings=10)

    # Accessoires

    def accessory(self) -> None:
        m, r, c, kind = self.mesh, self.body.head, self.body.head_center, self.spec["accessory"]
        head, chest = {"head": 1.0}, {"chest": 1.0}
        if kind == "glasses":
            for x in (-1, 1):
                at = c + Vector((x * 0.36, -1.03, 0.04)) * r
                ring = [at + Vector((math.cos(a) * 0.29, 0.02 * math.cos(a) * x, math.sin(a) * 0.30)) * r for a in (2 * math.pi * i / 24 for i in range(25))]
                m.tube(ring, [0.028 * r] * 25, self.accent, head, segments=8, round_caps=False)
                m.tube([at + Vector((x * 0.29, 0.02, 0.05)) * r, c + Vector((x * 1.02, -0.45, 0.06)) * r, c + Vector((x * 1.04, 0.05, 0.02)) * r], [0.024 * r] * 3, self.accent, head, segments=8)
            m.tube([c + Vector((x * 0.08, -1.05, 0.07)) * r for x in (-1, 1)], [0.026 * r] * 2, self.accent, head, segments=8)
        elif kind == "cap":
            tilt = Matrix.Rotation(math.radians(-10), 3, "X")
            m.ellipsoid(c + Vector((0, 0.04, 0.22)) * r, (1.13 * r, 1.11 * r, 0.98 * r), self.accent, head, rotation=tilt, z_range=(0.12, 1.0), segments=32, rings=12)
            m.ellipsoid(c + Vector((0, -1.12, 0.40)) * r, (0.74 * r, 0.62 * r, 0.06 * r), self.accent, head, rotation=Matrix.Rotation(math.radians(8), 3, "X"), segments=28, rings=8)
            m.ellipsoid(c + Vector((0, 0.20, 1.19)) * r, (0.09 * r,) * 3, self.accent, head, segments=12, rings=8)
        elif kind == "backpack":
            back = self.torso_depth(0.95)
            m.ellipsoid((0, back + 0.075, 0.93), (0.145, 0.085, 0.165), self.accent, chest, squareness=0.5, segments=28, rings=16)
            m.ellipsoid((0, back + 0.150, 0.87), (0.095, 0.040, 0.075), self.accent, chest, squareness=0.5)
            for x in (-1, 1):
                s = self.body.shoulder
                strap = [(x * s * 0.55, back + 0.02, 1.02), (x * s * 0.58, 0, 1.115), (x * s * 0.60, -self.torso_depth(1.0) - 0.012, 1.0), (x * s * 0.62, -self.torso_depth(0.88) * 0.9, 0.86), (x * s * 0.78, 0.02, 0.82)]
                m.tube(curve(strap, 5), [0.019] * 21, self.dark, torso_weights, segments=8)
        elif kind == "cape":
            self.cape()
        elif kind == "scarf":
            loop = [Vector((math.cos(a) * 0.105, math.sin(a) * 0.095, 1.115 + 0.012 * math.sin(a))) for a in (2 * math.pi * i / 24 for i in range(25))]
            m.tube(loop, [0.040] * 25, self.accent, {"chest": 0.6, "neck": 0.4}, segments=12, round_caps=False)
            front = -self.torso_depth(0.95) - 0.030
            m.tube(curve([(0.05, -0.10, 1.10), (0.07, front, 1.00), (0.075, front, 0.86)], 5), [0.038] * 11, self.accent, torso_weights, segments=12, flatten=0.45)

    def cape(self) -> None:
        rows, columns, vertices, faces = 14, 16, [], []
        for r in range(rows + 1):
            t = r / rows
            width = self.body.shoulder * (1.0 + 0.9 * t)
            for c in range(columns + 1):
                u = c / columns * 2 - 1
                fold = 0.016 * t * math.sin(u * 14)
                back = self.torso_depth(1.0) + 0.02 + 0.16 * t**1.3 - 0.07 * u * u * (1 - 0.5 * t)
                vertices.append(Vector((u * width, back + fold, 1.10 - 0.80 * t)))
        for r in range(rows):
            for c in range(columns):
                a = r * (columns + 1) + c
                faces.append((a, a + 1, a + columns + 2, a + columns + 1))

        def weights(v: Vector) -> Weights:
            t = 1 - smoothstep(0.45, 1.0, v.z)
            return {"chest": 1 - t, "hips": t}

        cloth = self.accent.copy()
        cloth.name, cloth.use_backface_culling = "Cape", False
        self.mesh.add(vertices, faces, cloth, weights)
        for x in (-1, 1):
            self.mesh.ellipsoid((x * self.body.shoulder * 0.62, -0.045, 1.075), (0.022,) * 3, self.dark, {"chest": 1.0}, segments=12, rings=8)


def create_character(spec: dict, name: str, collection: bpy.types.Collection) -> bpy.types.Object:
    """Crée le squelette et le maillage. Renvoie le squelette, dont l'origine est au sol entre les pieds."""
    spec = {key: Tint(value, key) if isinstance(value, str) and value.startswith("#") else value for key, value in spec.items()}
    body = body_of(spec)
    rig = build_armature(name, body, collection, tail=spec["species"] == "creature")
    skin = CharacterMesh(spec, body).build(f"{name} corps", collection)
    skin.parent = rig
    skin.modifiers.new("Squelette", "ARMATURE").object = rig
    rig.scale = (spec["height"],) * 3
    return rig
