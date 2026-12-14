# SPDX-License-Identifier: GPL-3.0-or-later
"""Objets de décor. Chaque fonction modélise un objet posé au sol, centré sur l'origine, à taille réelle (mètres)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable

import bpy
from mathutils import Matrix, Vector, noise

from mesh import MeshBuilder, Tint, curve, material, mix


def rough(strength: float, scale: float, seed: float) -> Callable[[Vector], Vector]:
    """Déformation irrégulière d'une sphère (feuillages, rochers)."""
    offset = Vector((seed * 7.3, seed * 3.1, seed * 5.7))
    return lambda p: p * (1 + strength * noise.noise(p * scale + offset))


def _foliage(color: str, seed: float) -> bpy.types.Material:
    return material("Feuillage", mix(color, "#f4e36b" if seed % 1 > 0.5 else "#0d3b2e", 0.12), roughness=0.85)


def tree(m: MeshBuilder, color: str, rng: random.Random) -> None:
    bark = material("Écorce", "#6b4630", roughness=0.9)
    lean = Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.12, 0.12), 0))
    m.tube(curve([(0, 0, -0.1), lean * 0.5 + Vector((0, 0, 0.9)), lean + Vector((0, 0, 2.1))], 4), [0.24, 0.20, 0.17, 0.155, 0.145, 0.135, 0.12, 0.11, 0.10], bark, segments=10)
    for dx, dy, z, r in ((0, 0, 3.0, 1.05), (0.65, 0.15, 2.55, 0.72), (-0.6, 0.3, 2.65, 0.75), (0.05, -0.6, 2.45, 0.68), (0.1, 0.45, 3.45, 0.70)):
        seed = rng.random() * 10
        at = lean + Vector((dx, dy, z))
        m.ellipsoid(at, (r, r, r * 0.88), _foliage(color, seed), segments=16, rings=11, deform=rough(0.28, 2.1, seed))


def pine(m: MeshBuilder, color: str, rng: random.Random) -> None:
    m.tube([(0, 0, -0.1), (0, 0, 0.9)], [0.16, 0.13], material("Écorce", "#5a3d2b", roughness=0.9), segments=9)
    needles = material("Aiguilles", color, roughness=0.9)
    for i in range(5):
        z, radius = 0.55 + i * 0.62, 1.15 - i * 0.2
        spin, count, vertices = rng.random() * TAU, 18, []
        for s in range(count):
            a = spin + TAU * s / count
            r = radius * (1.0 if s % 2 else 0.80)
            vertices.append(Vector((math.cos(a) * r, math.sin(a) * r, z - (0.10 if s % 2 else 0.0))))
        top = Vector((0, 0, z + 1.05))
        m.add([*vertices, top], [(s, (s + 1) % count, count) for s in range(count)], needles, smooth=False)
        m.add(vertices, [tuple(range(count))[::-1]], needles, smooth=False)


def palm(m: MeshBuilder, color: str, rng: random.Random) -> None:
    bark, leaf = material("Tronc de palmier", "#a07a4f", roughness=0.9), material("Palmes", color, roughness=0.7)
    lean = rng.uniform(0.3, 0.8)
    trunk = curve([(0, 0, -0.1), (lean * 0.25, 0, 1.3), (lean * 0.7, 0, 2.6), (lean * 1.2, 0, 3.7)], 5)
    m.tube(trunk, [0.19 - 0.0065 * i + (0.018 if i % 2 else 0) for i in range(len(trunk))], bark, segments=10)
    top = trunk[-1]
    for i in range(9):
        a = TAU * i / 9 + rng.uniform(-0.15, 0.15)
        out = Vector((math.cos(a), math.sin(a), 0))
        length = rng.uniform(1.5, 1.9)
        spine = curve([top, top + out * length * 0.45 + Vector((0, 0, 0.42)), top + out * length + Vector((0, 0, -0.55))], 5)
        side, vertices = out.cross(Vector((0, 0, 1))), []
        for k, p in enumerate(spine):
            w = 0.27 * math.sin(math.pi * (k + 0.6) / len(spine))
            vertices += [p + side * w - Vector((0, 0, w * 0.45)), p, p - side * w - Vector((0, 0, w * 0.45))]
        faces = [(k * 3 + c, k * 3 + c + 1, k * 3 + c + 4, k * 3 + c + 3) for k in range(len(spine) - 1) for c in (0, 1)]
        m.add(vertices, faces, leaf)
    for a in (0.3, 2.4, 4.4):
        m.ellipsoid(top + Vector((math.cos(a) * 0.14, math.sin(a) * 0.14, -0.12)), (0.10, 0.10, 0.11), material("Noix de coco", "#4b2f1e"), segments=10, rings=7)


def cactus(m: MeshBuilder, color: str, rng: random.Random) -> None:
    body = material("Cactus", color, roughness=0.75)
    height = rng.uniform(1.5, 2.1)
    m.tube([(0, 0, -0.1), (0, 0, height * 0.5), (0, 0, height)], [0.22, 0.25, 0.20], body, segments=14)
    for sign, z in ((1, 0.75), (-1, 1.0)):
        m.tube(curve([(sign * 0.12, 0, z), (sign * 0.50, 0, z + 0.02), (sign * 0.56, 0, z + 0.30), (sign * 0.56, 0, z + 0.62)], 4), [0.125] * 13, body, segments=12)
    m.ellipsoid((0, 0, height + 0.20), (0.11, 0.11, 0.07), material("Fleur", "#ff6fa3"), segments=12, rings=6)


def rock(m: MeshBuilder, color: str, rng: random.Random) -> None:
    stone, seed = material("Roche", color, roughness=0.95), rng.random() * 50
    m.ellipsoid((0, 0, 0.22), (0.62, 0.50, 0.46), stone, segments=11, rings=7, deform=rough(0.45, 1.6, seed), smooth=False)
    m.ellipsoid((0.52, -0.24, 0.10), (0.26, 0.24, 0.20), stone, segments=8, rings=6, deform=rough(0.4, 1.8, seed + 4), smooth=False)


def crystal(m: MeshBuilder, color: str, rng: random.Random) -> None:
    glass = material("Cristal", color, roughness=0.12, glow=1.6, coat=1.0)
    for i in range(6):
        a, tilt = TAU * i / 6 + rng.random() * 0.5, rng.uniform(0.15, 0.55) if i else 0.05
        axis = Vector((math.cos(a) * tilt, math.sin(a) * tilt, 1)).normalized()
        base, h, r = Vector((math.cos(a), math.sin(a), 0)) * (0.20 if i else 0.0), rng.uniform(0.6, 1.0) if i else 1.45, 0.12 if i else 0.19
        m.tube([base - axis * 0.15, base + axis * h * 0.78, base + axis * h], [r * 0.8, r, 0.002], glass, segments=6, round_caps=False, smooth=False)


def mushroom(m: MeshBuilder, color: str, rng: random.Random) -> None:
    foot, cap, dots = material("Pied", "#f3e7d3", roughness=0.8), material("Chapeau", color, roughness=0.45), material("Points", "#fff7ea")
    for x, y, s in ((0, 0, 1.0), (0.46, -0.16, 0.55), (-0.34, -0.30, 0.42)):
        o = Vector((x, y, 0))
        m.tube([o + Vector((0, 0, -0.05)), o + Vector((0, 0, 0.35 * s)), o + Vector((0, 0, 0.68 * s))], [0.16 * s, 0.11 * s, 0.10 * s], foot, segments=12)
        m.ellipsoid(o + Vector((0, 0, 0.60 * s)), (0.46 * s, 0.46 * s, 0.36 * s), cap, z_range=(-0.02, 1.0), segments=24, rings=10)
        m.ellipsoid(o + Vector((0, 0, 0.61 * s)), (0.45 * s, 0.45 * s, 0.07 * s), foot, z_range=(-1.0, 0.0), segments=24, rings=5)
        for k in range(7):
            a, up = TAU * k / 7 + rng.random(), rng.uniform(0.35, 0.9)
            p = Vector((math.cos(a) * math.sqrt(1 - up * up) * 0.46, math.sin(a) * math.sqrt(1 - up * up) * 0.46, up * 0.36)) * s
            m.ellipsoid(o + Vector((0, 0, 0.60 * s)) + p, (0.055 * s,) * 3, dots, segments=8, rings=5)


def lamp(m: MeshBuilder, color: str, rng: random.Random) -> None:
    metal, light = material("Métal noir", "#1c1f2b", roughness=0.4, metallic=0.8), material("Lumière", color, glow=9.0)
    m.tube([(0, 0, 0), (0, 0, 0.12)], [0.17, 0.12], metal, round_caps=False)
    m.tube(curve([(0, 0, 0.1), (0, 0, 2.2), (0, 0, 3.15), (0, -0.28, 3.55), (0, -0.75, 3.60)], 5), [0.055] * 21, metal, segments=10)
    m.ellipsoid((0, -0.80, 3.56), (0.15, 0.27, 0.07), metal, squareness=0.6)
    m.ellipsoid((0, -0.80, 3.50), (0.11, 0.21, 0.045), light, squareness=0.6)


def bench(m: MeshBuilder, color: str, rng: random.Random) -> None:
    wood, metal = material("Bois", color, roughness=0.7), material("Métal noir", "#1c1f2b", roughness=0.4, metallic=0.8)
    for y in (-0.18, -0.04, 0.10):
        m.box((0, y, 0.45), (1.6, 0.11, 0.045), wood)
    for z in (0.64, 0.79):
        m.box((0, 0.225 + (z - 0.6) * 0.2, z), (1.6, 0.035, 0.11), wood, rotation=Matrix.Rotation(-0.18, 3, "X"))
    for x in (-0.65, 0.65):
        m.box((x, -0.04, 0.215), (0.05, 0.40, 0.43), metal)
        m.box((x, 0.235, 0.62), (0.05, 0.04, 0.45), metal, rotation=Matrix.Rotation(-0.18, 3, "X"))


def house(m: MeshBuilder, color: str, rng: random.Random) -> None:
    wall, roof = material("Mur", color, roughness=0.85), material("Toit", "#b5483a", roughness=0.8)
    wood, window = material("Bois", "#6b432a", roughness=0.7), material("Fenêtre", "#ffd98a", glow=2.2)
    m.box((0, 0, 1.15), (3.4, 2.8, 2.4), wall)
    ridge, eave, half = 3.75, 2.25, 1.75
    for sign in (1, -1):
        outer = [Vector((-2.0, sign * half, eave)), Vector((2.0, sign * half, eave)), Vector((2.0, 0, ridge)), Vector((-2.0, 0, ridge))]
        inner = [p - Vector((0, 0, 0.16)) for p in outer]
        m.add(outer + inner, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (3, 7, 4, 0)], roof, smooth=False)
        m.add([Vector((sign * 1.7, -1.4, 2.35)), Vector((sign * 1.7, 1.4, 2.35)), Vector((sign * 1.7, 0, 3.55))], [(0, 1, 2)], wall, smooth=False)
    m.box((0.0, -1.42, 0.78), (0.78, 0.08, 1.5), wood)
    m.ellipsoid((0.26, -1.49, 0.76), (0.04,) * 3, material("Poignée", "#e8c25a", metallic=1.0, roughness=0.3), segments=10, rings=6)
    for x in (-1.1, 1.1):
        m.box((x, -1.42, 1.35), (0.72, 0.07, 0.72), wood)
        m.box((x, -1.45, 1.35), (0.60, 0.06, 0.60), window)
        m.box((x, -1.48, 1.35), (0.05, 0.05, 0.60), wood)
    m.box((1.05, 0.55, 3.35), (0.42, 0.42, 1.3), material("Brique", "#8f5040", roughness=0.9))


def car(m: MeshBuilder, color: str, rng: random.Random) -> None:
    """Petite voiture ronde, tournée vers -Y comme les personnages."""
    paint, glass = material("Carrosserie", color, roughness=0.22, coat=1.0, metallic=0.25), material("Vitre", "#11192b", roughness=0.08, coat=1.0)
    rubber, chrome = material("Pneu", "#16161b", roughness=0.9), material("Chrome", "#d8dde6", metallic=1.0, roughness=0.2)
    m.ellipsoid((0, 0, 0.58), (0.86, 1.95, 0.40), paint, squareness=0.52, segments=44, rings=20)
    m.ellipsoid((0, 0.22, 1.02), (0.70, 1.02, 0.42), glass, squareness=0.62, segments=36, rings=18)
    m.ellipsoid((0, 0.24, 1.26), (0.64, 0.86, 0.20), paint, squareness=0.62, segments=36, rings=14)
    for x in (-1, 1):
        for y in (-1.15, 1.15):
            m.tube([(x * 0.66, y, 0.34), (x * 0.88, y, 0.34)], [0.34, 0.34], rubber, segments=24, round_caps=False)
            m.tube([(x * 0.80, y, 0.34), (x * 0.895, y, 0.34)], [0.20, 0.18], chrome, segments=18, round_caps=False)
        m.ellipsoid((x * 0.55, -1.88, 0.66), (0.17, 0.08, 0.12), material("Phare", "#fff3cf", glow=7.0), segments=18, rings=10)
        m.ellipsoid((x * 0.60, 1.89, 0.68), (0.15, 0.06, 0.09), material("Feu arrière", "#ff2b3a", glow=5.0), segments=16, rings=8)
    for y in (-1.93, 1.93):
        m.ellipsoid((0, y, 0.40), (0.74, 0.07, 0.07), chrome, squareness=0.6, segments=24, rings=8)


def campfire(m: MeshBuilder, color: str, rng: random.Random) -> None:
    bark, stone = material("Écorce", "#5a3d2b", roughness=0.9), material("Roche", "#7c7d88", roughness=0.95)
    for i in range(10):
        a = TAU * i / 10
        m.ellipsoid((math.cos(a) * 0.52, math.sin(a) * 0.52, 0.06), (0.13, 0.11, 0.10), stone, segments=8, rings=6, deform=rough(0.4, 1.7, i), smooth=False)
    for i in range(5):
        a = TAU * i / 5 + 0.3
        m.tube([(math.cos(a) * 0.36, math.sin(a) * 0.36, 0.05), (math.cos(a + 0.2) * 0.05, math.sin(a + 0.2) * 0.05, 0.42)], [0.055, 0.045], bark, segments=8)
    # Une grande flamme entourée de petites langues plus claires. L'émission reste modérée, sinon tout devient blanc.
    tongues = [(0.0, 0.0, 0.20, 0.88, mix(color, "#ffc21f", 0.3), 1.0)]
    for i in range(6):
        a = TAU * i / 6 + 0.2
        tongues.append((math.cos(a) * 0.15, math.sin(a) * 0.15, 0.10, rng.uniform(0.36, 0.56), mix(color, "#ffd21f", 0.7), 1.5))
    for x, y, r, h, c, g in tongues:
        lean = rng.uniform(-0.3, 0.3)

        def lick(p: Vector, lean: float = lean) -> Vector:
            width = 1 - 0.55 * p.z
            return Vector((p.x * width + lean * (p.z + 1) ** 2 * 0.3, p.y * width, p.z))

        m.ellipsoid((x, y, h * 0.5 + 0.06), (r, r, h * 0.5), material("Flamme", c, glow=g), segments=14, rings=12, deform=lick)


def snowman(m: MeshBuilder, color: str, rng: random.Random) -> None:
    snow, coal = material("Neige", "#f5f9ff", roughness=0.8), material("Charbon", "#17171d")
    for z, r in ((0.36, 0.44), (0.95, 0.32), (1.40, 0.23)):
        m.ellipsoid((0, 0, z), (r, r, r * 0.95), snow, segments=24, rings=16)
    for x in (-0.08, 0.08):
        m.ellipsoid((x, -0.205, 1.46), (0.028,) * 3, coal, segments=10, rings=6)
        side = 1 if x > 0 else -1
        m.tube([(side * 0.26, 0, 1.02), (side * 0.62, -0.06, 1.28)], [0.022, 0.016], material("Bois", "#5a3d2b"), segments=7)
    m.tube([(0, -0.21, 1.39), (0, -0.46, 1.36)], [0.040, 0.004], material("Carotte", "#ff8a2b"), segments=10)
    for z in (0.85, 0.98, 1.10):
        m.ellipsoid((0, -0.315 + abs(z - 0.95) * 0.25, z), (0.026,) * 3, coal, segments=10, rings=6)
    ring = [Vector((math.cos(a) * 0.21, math.sin(a) * 0.21, 1.215)) for a in (TAU * i / 20 for i in range(21))]
    m.tube(ring, [0.055] * 21, material("Écharpe", color, roughness=0.9), segments=10, round_caps=False)
    m.tube([(0, 0, 1.585), (0, 0, 1.61)], [0.27, 0.27], coal, segments=24, round_caps=False)
    m.tube([(0, 0, 1.60), (0, 0, 1.86)], [0.17, 0.18], coal, segments=24, round_caps=False)


def crate(m: MeshBuilder, color: str, rng: random.Random) -> None:
    wood, frame = material("Planches", color, roughness=0.8), material("Cadre", mix(color, "#2a1708", 0.35), roughness=0.8)
    m.box((0, 0, 0.40), (0.72, 0.72, 0.72), wood)
    for a in (-0.36, 0.36):
        for b in (-0.36, 0.36):
            m.box((a, b, 0.40), (0.11, 0.11, 0.80), frame)
            m.box((0, a, 0.40 + b), (0.80, 0.11, 0.11), frame)
            m.box((a, 0, 0.40 + b), (0.11, 0.80, 0.11), frame)


TAU = 2 * math.pi

PROPS: dict[str, Callable[[MeshBuilder, str, random.Random], None]] = {
    "tree": tree,
    "pine": pine,
    "palm": palm,
    "cactus": cactus,
    "rock": rock,
    "crystal": crystal,
    "mushroom": mushroom,
    "lamp": lamp,
    "bench": bench,
    "house": house,
    "car": car,
    "campfire": campfire,
    "snowman": snowman,
    "crate": crate,
}

# Objets qui éclairent vraiment la scène : position, puissance (W) et couleur (None = couleur de l'objet).
PROP_LIGHTS: dict[str, tuple[tuple[float, float, float], float, str | None]] = {
    "lamp": ((0, -0.80, 3.35), 420.0, None),
    "campfire": ((0, 0, 0.75), 140.0, "#ff9440"),
    "crystal": ((0, -0.2, 0.9), 35.0, None),
}


def create_prop(kind: str, color: str, name: str, collection: bpy.types.Collection, *, seed: int = 0) -> bpy.types.Object:
    builder = MeshBuilder()
    PROPS[kind](builder, Tint(color, "color"), random.Random(f"{kind}-{seed}"))
    return builder.build(name, collection)
