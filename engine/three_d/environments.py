# SPDX-License-Identifier: GPL-3.0-or-later
"""Décors procéduraux : terrain, végétation, rue. La même graine redonne exactement le même décor.

Une zone dégagée et plate est toujours gardée au centre : les personnages y marchent, la caméra y tourne.
Les arbres, rochers et immeubles sont des objets séparés, que l'on peut déplacer un par un dans Blender.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

import bpy
from mathutils import Vector, noise

from mesh import MeshBuilder, linear, material, mix
from props import create_prop, rough

TAU = 2 * math.pi
FLAT_RADIUS = 9.0
FRONT_CLEAR = 13.5  # côté caméra (-Y)
BACK_CLEAR = 6.5

Level = Callable[[float, float], float]


def _clear(x: float, y: float) -> bool:
    """Vrai si un grand objet peut être posé ici sans gêner les personnages ni la caméra."""
    front = math.atan2(abs(x), -y) < math.radians(70)
    return math.hypot(x, y) > (FRONT_CLEAR if front else BACK_CLEAR)


def _ground(
    name: str,
    colors: tuple[str, str],
    height: Callable[[float, float, float], float],
    collection: bpy.types.Collection,
    seed: int,
    radius: float = 130.0,
) -> Level:
    """Terrain circulaire, plus fin au centre, coloré par sommet. Renvoie sa fonction d'altitude."""
    shift = Vector((seed * 13.7, seed * 5.1, 0))

    def level(x: float, y: float) -> float:
        r = math.hypot(x, y)
        rise = max(0.0, min(1.0, (r - FLAT_RADIUS) / 22.0))
        return height(x + shift.x, y + shift.y, r) * rise * rise * (3 - 2 * rise)

    rings, segments = 64, 112
    vertices, shades = [Vector((0, 0, 0))], [0.5]
    for ring in range(1, rings + 1):
        r = radius * (ring / rings) ** 1.9
        for s in range(segments):
            x, y = math.cos(TAU * s / segments) * r, math.sin(TAU * s / segments) * r
            vertices.append(Vector((x, y, level(x, y))))
            large, small = noise.noise(Vector((x * 0.35, y * 0.35, seed))), noise.noise(Vector((x * 1.7, y * 1.7, seed)))
            shades.append(max(0.0, min(1.0, 0.5 + 0.55 * large + 0.25 * small)))
    faces: list[tuple[int, ...]] = [(0, 1 + s, 1 + (s + 1) % segments) for s in range(segments)]
    for ring in range(rings - 1):
        a, b = 1 + ring * segments, 1 + (ring + 1) * segments
        faces += [(a + s, b + s, b + (s + 1) % segments, a + (s + 1) % segments) for s in range(segments)]

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in vertices], [], faces)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    low, high = linear(colors[0]), linear(colors[1])
    attribute = mesh.color_attributes.new("Couleur", "FLOAT_COLOR", "POINT")
    attribute.data.foreach_set("color", [channel for t in shades for channel in (*(low[i] + (high[i] - low[i]) * t for i in range(3)), 1.0)])
    mesh.color_attributes.active_color = attribute

    mat = bpy.data.materials.new(f"{name} matière")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.95
    source = nodes.new("ShaderNodeVertexColor")
    source.layer_name = "Couleur"
    mat.node_tree.links.new(source.outputs["Color"], shader.inputs["Base Color"])
    mesh.materials.append(mat)
    collection.objects.link(bpy.data.objects.new(name, mesh))
    return level


def _scatter(
    kind: str,
    color: str,
    count: int,
    spread: tuple[float, float],
    scale: tuple[float, float],
    level: Level,
    rng: random.Random,
    collection: bpy.types.Collection,
    *,
    tall: bool = True,
    variants: int = 3,
) -> None:
    """Sème des copies liées : le maillage n'est en mémoire qu'une fois par variante."""
    models = [create_prop(kind, color, f"{kind} modèle {i + 1}", collection, seed=rng.randrange(10**6)) for i in range(variants)]
    placed: list[tuple[float, float]] = []
    spacing = 1.6 if tall else 0.6
    for index in range(count):
        for _ in range(12):
            angle, r = rng.random() * TAU, spread[0] + (spread[1] - spread[0]) * rng.random() ** 0.8
            x, y = math.cos(angle) * r, math.sin(angle) * r
            free = all((x - a) ** 2 + (y - b) ** 2 > spacing**2 for a, b in placed)
            if free and (_clear(x, y) if tall else r > 1.8):
                break
        else:
            continue
        placed.append((x, y))
        obj = bpy.data.objects.new(f"{kind} {index + 1}", models[index % variants].data)
        obj.location = (x, y, level(x, y))
        obj.rotation_euler.z = rng.random() * TAU
        obj.scale = (rng.uniform(*scale),) * 3
        collection.objects.link(obj)
    for model in models:
        bpy.data.objects.remove(model)


def _grass(
    colors: tuple[str, str],
    count: int,
    size: float,
    level: Level,
    rng: random.Random,
    collection: bpy.types.Collection,
    flowers: tuple[str, ...],
) -> None:
    """Touffes d'herbe et fleurs, réunies en un seul objet pour rester légères."""
    m = MeshBuilder()
    shades = [material("Herbe", c, roughness=0.9) for c in colors]
    for _ in range(count):
        angle, r = rng.random() * TAU, 26 * rng.random() ** 1.1
        x, y = math.cos(angle) * r, math.sin(angle) * r
        base, vertices, faces = Vector((x, y, level(x, y) - 0.01)), [], []
        for _blade in range(5):
            a, h = rng.random() * TAU, size * rng.uniform(0.6, 1.25)
            side, out = Vector((-math.sin(a), math.cos(a), 0)) * 0.016, Vector((math.cos(a), math.sin(a), 0))
            root, start = base + out * 0.05, len(vertices)
            vertices += [root - side, root + side, root + out * h * 0.45 + Vector((0, 0, h))]
            faces.append((start, start + 1, start + 2))
        m.add(vertices, faces, rng.choice(shades))
    heart = material("Cœur de fleur", "#ffd84a")
    for _ in range(count // 14):
        angle, r = rng.random() * TAU, 1.6 + 16 * rng.random()
        x, y = math.cos(angle) * r, math.sin(angle) * r
        top = Vector((x, y, level(x, y) + rng.uniform(0.14, 0.26)))
        petal = material("Pétales", rng.choice(flowers), roughness=0.7)
        m.tube([top - Vector((0, 0, 0.26)), top], [0.006, 0.006], shades[0], segments=4, round_caps=False)
        for k in range(5):
            around = Vector((math.cos(TAU * k / 5), math.sin(TAU * k / 5), 0)) * 0.035
            m.ellipsoid(top + around, (0.030, 0.030, 0.012), petal, segments=6, rings=3)
        m.ellipsoid(top + Vector((0, 0, 0.008)), (0.020,) * 3, heart, segments=6, rings=4)
    m.build("Herbe et fleurs", collection)


# --- Décors ---------------------------------------------------------------------------------


def forest(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, seed: int) -> None:
    def hills(x: float, y: float, r: float) -> float:
        near = 2.4 * (noise.noise(Vector((x * 0.05, y * 0.05, 1))) + 0.55)
        return near + max(0.0, r - 45) * 0.16 * (0.7 + noise.noise(Vector((x * 0.03, y * 0.03, 4))))

    level = _ground("Sol de forêt", ("#3f7d3a", "#7dae4c"), hills, collection, seed)
    _scatter("tree", "#4f9e45", round(95 * density), (7, 62), (0.9, 1.55), level, rng, collection, variants=4)
    _scatter("pine", "#2f6f4f", round(60 * density), (12, 75), (1.2, 2.3), level, rng, collection)
    _scatter("rock", "#8a8f98", round(16 * density), (3.5, 24), (0.5, 1.2), level, rng, collection, tall=False)
    _scatter("mushroom", "#e2483d", round(14 * density), (2.6, 13), (0.30, 0.65), level, rng, collection, tall=False)
    _grass(("#4c8f3d", "#74ad45"), round(3600 * density), 0.17, level, rng, collection, ("#ffffff", "#ffd3e8", "#ffe27a", "#b9a4ff"))


def desert(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, seed: int) -> None:
    def dunes(x: float, y: float, r: float) -> float:
        ridge = 1 - abs(noise.noise(Vector((x * 0.035, y * 0.07, 2))) * 1.7)
        return 4.2 * ridge * ridge + max(0.0, r - 60) * 0.05

    level = _ground("Sable", ("#d99a5b", "#f0c583"), dunes, collection, seed)
    _scatter("cactus", "#4f8a55", round(26 * density), (8, 48), (0.9, 1.7), level, rng, collection)
    _scatter("rock", "#b87a52", round(24 * density), (4, 40), (0.5, 1.9), level, rng, collection, tall=False)
    _scatter("palm", "#5d9a4c", round(7 * density), (9, 24), (0.9, 1.2), level, rng, collection, variants=2)
    m, stone = MeshBuilder(), material("Mesa", "#b8643f", roughness=0.95)
    for i in range(6):
        a, size = math.radians(35 + i * 23 + rng.uniform(-8, 8)), rng.uniform(8, 15)
        at = Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(72, 96)
        layers = [(-2.0, 1.0), (0.55 * size, 0.82), (0.62 * size, 0.60), (1.25 * size, 0.52), (1.3 * size, 0.40)]
        path, radii = [at + Vector((0, 0, z)) for z, _ in layers], [s * size for _, s in layers]
        m.tube(path, radii, stone, segments=11, round_caps=False, smooth=False)
    m.build("Mesas", collection)


def snow(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, seed: int) -> None:
    def peaks(x: float, y: float, r: float) -> float:
        ridge = 1 - abs(noise.noise(Vector((x * 0.022, y * 0.022, 7))) * 2)
        return 2.0 * (noise.noise(Vector((x * 0.06, y * 0.06, 3))) + 0.5) + max(0.0, r - 42) * 0.42 * max(0.1, ridge)

    level = _ground("Neige au sol", ("#d4e2f4", "#ffffff"), peaks, collection, seed)
    _scatter("pine", "#5f8f86", round(85 * density), (7, 60), (1.1, 2.4), level, rng, collection, variants=4)
    _scatter("rock", "#93a0b5", round(18 * density), (4, 30), (0.5, 1.5), level, rng, collection, tall=False)
    m, white = MeshBuilder(), material("Neige", "#f5f9ff", roughness=0.8)
    for i in range(round(26 * density)):
        a, r, size = rng.random() * TAU, rng.uniform(5, 26), rng.uniform(0.4, 1.3)
        x, y = math.cos(a) * r, math.sin(a) * r
        m.ellipsoid((x, y, level(x, y)), (size, size * 0.8, size * 0.28), white, segments=16, rings=8, deform=rough(0.2, 1.4, i))
    m.build("Congères", collection)


def planet(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, seed: int) -> None:
    def craters(x: float, y: float, r: float) -> float:
        near = 2.2 * (noise.noise(Vector((x * 0.06, y * 0.06, 9))) + 0.4)
        return near + max(0.0, r - 50) * 0.22 * (0.8 + noise.noise(Vector((x * 0.05, y * 0.05, 2))))

    level = _ground("Sol extraterrestre", ("#5b3a86", "#a8608f"), craters, collection, seed)
    for color, count in (("#46e6ff", 13), ("#ff6fd0", 11), ("#9dff7a", 6)):
        _scatter("crystal", color, round(count * density), (6, 42), (0.8, 2.6), level, rng, collection, variants=2)
    _scatter("rock", "#6d4d8c", round(34 * density), (3.5, 45), (0.5, 2.4), level, rng, collection, tall=False)
    _scatter("mushroom", "#2fd3c2", round(22 * density), (3, 22), (0.4, 1.5), level, rng, collection, tall=False)
    m, center = MeshBuilder(), Vector((-62, 150, 62))
    m.ellipsoid(center, (27, 27, 27), material("Planète", "#e88a5c", roughness=1.0), segments=48, rings=32)
    ring = [center + Vector((math.cos(a) * 45, math.sin(a) * 40, math.cos(a) * 15)) for a in (TAU * i / 72 for i in range(73))]
    m.tube(ring, [3.4] * 73, material("Anneau", "#f5d3a0", roughness=1.0), segments=8, round_caps=False, flatten=0.08)
    m.ellipsoid((70, 135, 40), (9, 9, 9), material("Lune", "#9fb7e8", roughness=1.0), segments=32, rings=20)
    m.build("Planètes", collection)


def city(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, seed: int) -> None:
    """Rue commerçante, alignée sur l'axe Y. Les enseignes ne portent aucun texte."""
    m = MeshBuilder()
    road = material("Chaussée", "#23252e", roughness=0.22 if night else 0.85)
    pavement, curb = material("Trottoir", "#8d8f9b", roughness=0.75), material("Bordure", "#b9bbc6", roughness=0.8)
    paint = material("Marquage", "#e9e9ee", roughness=0.6)
    m.box((0, 25, -0.05), (7.6, 150, 0.1), road)
    for side in (-1, 1):
        m.box((side * 6.0, 25, 0.02), (4.4, 150, 0.16), pavement)
        m.box((side * 3.86, 25, 0.03), (0.16, 150, 0.18), curb)
    for k in range(22):
        m.box((0, -34 + k * 6, 0.004), (0.14, 2.2, 0.01), paint)
    for k in range(7):
        m.box((-3 + k, 5.2, 0.005), (0.5, 2.6, 0.012), paint)
    m.build("Rue", collection)
    _buildings(collection, rng, density, night, curb)

    lamp = create_prop("lamp", "#ffd9a0", "lampadaire modèle", collection)
    colors = ("#e2483d", "#f2c14e", "#3f88c5", "#eeeef2")
    cars = [create_prop("car", color, f"voiture modèle {i + 1}", collection) for i, color in enumerate(colors)]
    for k in range(9):
        for side in (-1, 1):
            obj = bpy.data.objects.new(f"lampadaire {k * 2 + (side > 0) + 1}", lamp.data)
            obj.location = (side * 4.3, -22 + k * 11 + (5.5 if side > 0 else 0), 0.1)
            obj.rotation_euler.z = -side * math.pi / 2  # la lanterne est tournée vers la chaussée
            obj["amina_light"] = "lamp"
            collection.objects.link(obj)
    for k in range(round(9 * density)):
        side = rng.choice((-1, 1))
        obj = bpy.data.objects.new(f"voiture {k + 1}", rng.choice(cars).data)
        obj.location = (side * 2.75, 13 + k * 8 + rng.uniform(-1, 1), 0)
        obj.rotation_euler.z = 0 if side < 0 else math.pi
        collection.objects.link(obj)
    for model in (lamp, *cars):
        bpy.data.objects.remove(model)


def _buildings(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, curb: bpy.types.Material) -> None:
    walls = ("#6d7488", "#8a6f66", "#4d5a73", "#94806c", "#5f5873", "#707a70")
    neon = ("#ff3d81", "#2ee6ff", "#ffb02e", "#8b5cff", "#3dff9e", "#ff5a36")
    lit = material("Fenêtre éclairée", "#ffd79a", glow=1.5 if night else 0.35)
    unlit = material("Fenêtre", "#26324a", roughness=0.1, coat=1.0)
    shop = material("Vitrine", "#fff0cf", glow=1.1 if night else 0.5)
    frame = material("Cadre d'enseigne", "#14151d", roughness=0.4)
    for side in (-1, 1):
        y, number, front = -42.0, 0, side * 8.2
        while y < 92:
            number += 1
            width, depth = rng.uniform(6.5, 10.5), rng.uniform(8, 12)
            floors = rng.randint(3, 8) + (3 if y > 40 else 0)
            b, height, middle = MeshBuilder(), 3.6 + floors * 2.9, y + width / 2
            b.box((front + side * depth / 2, middle, height / 2), (depth, width - 0.15, height), material("Façade", rng.choice(walls), roughness=0.85))
            b.box((front + side * depth / 2, middle, height + 0.15), (depth + 0.3, width + 0.1, 0.3), curb)
            b.box((front - side * 0.03, middle, 1.45), (0.10, width * 0.78, 2.3), shop if rng.random() < 0.85 else unlit)
            b.box((front - side * 0.62, middle, 2.95), (1.3, width * 0.84, 0.10), material("Auvent", rng.choice(neon), roughness=0.8))
            columns = int(width // 1.9)
            for floor in range(floors):
                for c in range(columns):
                    pane = lit if rng.random() < (0.55 if night else 0.2) else unlit
                    b.box((front - side * 0.02, y + width * (c + 0.5) / columns, 4.9 + floor * 2.9), (0.08, 1.05, 1.6), pane)
            if rng.random() < 0.9 * density + 0.1:
                tall, low = rng.uniform(2.0, 4.6), rng.uniform(3.6, 5.2)
                at = (front - side * 0.55, y + rng.choice((0.7, width - 0.7)), low + tall / 2)
                b.box(at, (0.95, 0.20, tall), frame)
                b.box(at, (0.78, 0.26, tall - 0.18), material("Néon", rng.choice(neon), glow=3.2 if night else 1.0))
            b.build(f"Immeuble {'gauche' if side < 0 else 'droite'} {number}", collection)
            y += width + rng.choice((0.0, 0.0, 1.2))


def studio(collection: bpy.types.Collection, rng: random.Random, density: float, night: bool, seed: int) -> None:
    """Fond de studio courbe, sans décor : idéal pour présenter un personnage."""
    bend = [(6 + 5 * math.sin(a), 5 - 5 * math.cos(a)) for a in (math.radians(d) for d in range(9, 91, 9))]
    profile = [(-40.0, 0.0), (6.0, 0.0), *bend, (11.0, 26.0)]
    vertices = [Vector((x, y, z)) for y, z in profile for x in (-45, 45)]
    faces = [(i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2) for i in range(len(profile) - 1)]
    backdrop = ("#8f7bea", "#f0a36b", "#5aa9e6", "#e77fa6", "#7cc6a4", "#c9cbd8")[seed % 6]
    m = MeshBuilder()
    m.add(vertices, faces, material("Fond", backdrop, roughness=0.9))
    m.build("Fond de studio", collection)


ENVIRONMENTS = {"forest": forest, "city": city, "desert": desert, "snow": snow, "planet": planet, "studio": studio}


def create_environment(spec: dict, collection: bpy.types.Collection) -> None:
    rng = random.Random(f"{spec['preset']}-{spec['seed']}")
    ENVIRONMENTS[spec["preset"]](collection, rng, spec["density"], spec["time"] == "night", spec["seed"])


# --- Ciel et soleil ----------------------------------------------------------------------------


def create_sky(light: dict, scene: bpy.types.Scene, collection: bpy.types.Collection) -> None:
    """Ciel en dégradé et soleil (ou lune), d'après la palette du catalogue."""
    world = bpy.data.worlds.new("Ciel")
    world.use_nodes = True
    scene.world = world
    nodes, links = world.node_tree.nodes, world.node_tree.links
    background = next(node for node in nodes if node.type == "BACKGROUND")
    background.inputs["Strength"].default_value = light["ambient"]
    coordinates, split, ramp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeValToRGB")
    links.new(coordinates.outputs["Generated"], split.inputs[0])
    links.new(split.outputs["Z"], ramp.inputs["Fac"])
    low, high = ramp.color_ramp.elements
    low.position, low.color = 0.02, linear(light["sky_horizon"])
    high.position, high.color = 0.62, linear(light["sky_top"])
    color = ramp.outputs["Color"]
    if light["stars"]:
        texture, spots, add = nodes.new("ShaderNodeTexVoronoi"), nodes.new("ShaderNodeValToRGB"), nodes.new("ShaderNodeMix")
        texture.inputs["Scale"].default_value = 95
        links.new(coordinates.outputs["Generated"], texture.inputs["Vector"])
        links.new(texture.outputs["Distance"], spots.inputs["Fac"])
        center, edge = spots.color_ramp.elements
        center.position, center.color = 0.035, (1, 1, 1, 1)
        edge.position, edge.color = 0.10, (0, 0, 0, 1)
        add.data_type, add.blend_type = "RGBA", "ADD"
        add.inputs["Factor"].default_value = 1.0
        sockets = [socket for socket in add.inputs if socket.type == "RGBA"]
        links.new(color, sockets[0])
        links.new(spots.outputs["Color"], sockets[1])
        color = next(socket for socket in add.outputs if socket.type == "RGBA")
    links.new(color, background.inputs["Color"])

    data = bpy.data.lights.new("Soleil", "SUN")
    data.energy, data.color, data.angle = light["sun_energy"], linear(light["sun_color"])[:3], math.radians(light["sun_softness"])
    sun = bpy.data.objects.new("Soleil", data)
    elevation, azimuth = math.radians(light["sun_elevation"]), math.radians(light["sun_azimuth"])
    direction = Vector((math.sin(azimuth) * math.cos(elevation), -math.cos(azimuth) * math.cos(elevation), math.sin(elevation)))
    sun.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
    sun.location = direction * 20
    collection.objects.link(sun)

    # Lumière d'appoint douce, sans ombre, du côté de la caméra : les visages restent lisibles à contre-jour et de nuit.
    data = bpy.data.lights.new("Lumière d'appoint", "SUN")
    data.energy, data.color, data.use_shadow = light["fill_energy"], linear(light["fill_color"])[:3], False
    fill = bpy.data.objects.new("Lumière d'appoint", data)
    direction = Vector((-0.45 if direction.x > 0 else 0.45, -1, 0.35))
    fill.rotation_euler, fill.location = direction.to_track_quat("Z", "Y").to_euler(), direction * 12
    collection.objects.link(fill)


def fog_color(light: dict) -> str:
    return mix(light["sky_horizon"], light["sky_top"], 0.15)
