# SPDX-License-Identifier: GPL-3.0-or-later
"""Outils de modélisation : un `MeshBuilder` qui assemble des formes simples en un seul objet Blender.

Chaque forme reçoit une matière et, pour les personnages, des poids vers les os du squelette.
Repère Blender : X vers la droite, Y vers le fond, Z vers le haut, distances en mètres.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

import bpy
from mathutils import Matrix, Vector

Weights = dict[str, float]
WeightFunction = Callable[[Vector], Weights]


class Tint(str):
    """Couleur choisie par l'utilisateur. Elle retient son origine (champ, puis mélange éventuel).

    La matière la transmet au fichier GLB : l'aperçu d'AMINA change ainsi les couleurs sans relancer Blender.
    """

    field: str
    blend: str
    amount: float

    def __new__(cls, color: str, field: str, blend: str = "#ffffff", amount: float = 0.0) -> Tint:
        tint = super().__new__(cls, color)
        tint.field, tint.blend, tint.amount = field, blend, amount
        return tint


def linear(hex_color: str) -> tuple[float, float, float, float]:
    """Couleur « #rrggbb » (sRGB) vers les valeurs linéaires attendues par Blender."""
    channels = [int(hex_color.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return (r, g, b, 1.0)


def mix(a: str, b: str, factor: float) -> str:
    """Mélange de deux couleurs hexadécimales. Garde l'origine de la première si elle est choisie par l'utilisateur."""
    left = [int(a.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]
    right = [int(b.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)]
    mixed = "#" + "".join(f"{round(x + (y - x) * factor):02x}" for x, y in zip(left, right, strict=True))
    return Tint(mixed, a.field, b, factor) if isinstance(a, Tint) else mixed


def material(
    name: str, color: str, *, roughness: float = 0.6, metallic: float = 0.0, glow: float = 0.0, coat: float = 0.0
) -> bpy.types.Material:
    """Matière simple (Principled BSDF), réutilisée si elle existe déjà. `glow` la rend lumineuse."""
    key = f"{name} {color}"
    found = bpy.data.materials.get(key)
    if found is not None:
        return found
    result = bpy.data.materials.new(key)
    result.use_nodes = True
    shader = next(node for node in result.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = linear(color)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Coat Weight"].default_value = coat
    if glow:
        shader.inputs["Emission Color"].default_value = linear(color)
        shader.inputs["Emission Strength"].default_value = glow
    result.diffuse_color = linear(color)
    if isinstance(color, Tint):
        result["amina_field"], result["amina_blend"], result["amina_amount"] = color.field, color.blend, color.amount
    return result


class MeshBuilder:
    def __init__(self) -> None:
        self.vertices: list[Vector] = []
        self.faces: list[tuple[int, ...]] = []
        self.face_materials: list[int] = []
        self.smooth: list[bool] = []
        self.weights: list[Weights] = []
        self.materials: list[bpy.types.Material] = []

    # --- Base -------------------------------------------------------------------------------

    def add(
        self,
        vertices: Sequence[Vector],
        faces: Sequence[tuple[int, ...]],
        mat: bpy.types.Material,
        weights: Weights | WeightFunction | None = None,
        *,
        smooth: bool = True,
    ) -> None:
        if mat not in self.materials:
            self.materials.append(mat)
        slot, start = self.materials.index(mat), len(self.vertices)
        self.vertices.extend(vertices)
        self.weights.extend((weights(v) if callable(weights) else weights or {}) for v in vertices)
        self.faces.extend(tuple(start + i for i in face) for face in faces)
        self.face_materials.extend([slot] * len(faces))
        self.smooth.extend([smooth] * len(faces))

    def build(self, name: str, collection: bpy.types.Collection) -> bpy.types.Object:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([tuple(v) for v in self.vertices], [], self.faces)
        for mat in self.materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", self.face_materials)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        mesh.validate()
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        for bone in sorted({bone for weights in self.weights for bone in weights}):
            group = obj.vertex_groups.new(name=bone)
            for index, weights in enumerate(self.weights):
                if weights.get(bone, 0) > 0.001:
                    group.add([index], weights[bone], "REPLACE")
        return obj

    # --- Formes -----------------------------------------------------------------------------

    def ellipsoid(
        self,
        center: Sequence[float],
        radii: Sequence[float],
        mat: bpy.types.Material,
        weights: Weights | WeightFunction | None = None,
        *,
        squareness: float = 1.0,
        rotation: Matrix | None = None,
        segments: int = 24,
        rings: int = 14,
        z_range: tuple[float, float] = (-1.0, 1.0),
        deform: Callable[[Vector], Vector] | None = None,
        smooth: bool = True,
    ) -> None:
        """Ellipsoïde. `squareness` < 1 l'aplatit vers une boîte arrondie ; `z_range` n'en garde qu'une calotte."""

        def power(value: float) -> float:
            return math.copysign(abs(value) ** squareness, value)

        origin, vertices = Vector(center), []
        low, high = (math.asin(max(-1.0, min(1.0, z))) for z in z_range)
        for ring in range(rings + 1):
            latitude = low + (high - low) * ring / rings
            for segment in range(segments):
                longitude = 2 * math.pi * segment / segments
                point = Vector(
                    (
                        power(math.cos(latitude)) * power(math.cos(longitude)),
                        power(math.cos(latitude)) * power(math.sin(longitude)),
                        power(math.sin(latitude)),
                    )
                )
                if deform is not None:
                    point = deform(point)
                point = Vector((point.x * radii[0], point.y * radii[1], point.z * radii[2]))
                vertices.append(origin + (rotation @ point if rotation else point))
        self.add(vertices, _grid_faces(rings, segments), mat, weights, smooth=smooth)

    def tube(
        self,
        points: Sequence[Sequence[float]],
        radii: Sequence[float],
        mat: bpy.types.Material,
        weights: Weights | WeightFunction | None = None,
        *,
        segments: int = 14,
        round_caps: bool = True,
        flatten: float = 1.0,
        smooth: bool = True,
    ) -> None:
        """Tube le long d'une ligne brisée (membres, troncs, sourires…), aux bouts arrondis ou plats."""
        path = [Vector(p) for p in points]
        sizes = list(radii)
        if round_caps:
            path, sizes = _rounded(path, sizes)
        vertices: list[Vector] = []
        previous: Vector | None = None
        for index, point in enumerate(path):
            tangent = (path[min(index + 1, len(path) - 1)] - path[max(index - 1, 0)]).normalized()
            if previous is None:
                reference = Vector((0, 1, 0)) if abs(tangent.y) < 0.9 else Vector((1, 0, 0))
                side = tangent.cross(reference).normalized()
            else:
                side = (previous - tangent * previous.dot(tangent)).normalized()
            previous = side
            up = tangent.cross(side)
            for segment in range(segments):
                angle = 2 * math.pi * segment / segments
                vertices.append(point + (side * math.cos(angle) + up * math.sin(angle) * flatten) * sizes[index])
        self.add(vertices, _grid_faces(len(path) - 1, segments), mat, weights, smooth=smooth)
        if not round_caps:
            # Les disques ont leurs propres sommets : l'arête reste nette.
            for ring, flip in ((0, False), (len(path) - 1, True)):
                if sizes[ring] > 1e-4:
                    disc = vertices[ring * segments : (ring + 1) * segments]
                    order = tuple(range(segments))
                    self.add(disc, [order if flip else order[::-1]], mat, weights, smooth=False)

    def box(
        self,
        center: Sequence[float],
        size: Sequence[float],
        mat: bpy.types.Material,
        weights: Weights | None = None,
        *,
        rotation: Matrix | None = None,
    ) -> None:
        origin, (x, y, z) = Vector(center), (s / 2 for s in size)
        for axis, sign in ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)):
            corners = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                point = [0.0, 0.0, 0.0]
                point[axis], point[(axis + 1) % 3], point[(axis + 2) % 3] = sign, a * sign, b
                vector = Vector((point[0] * x, point[1] * y, point[2] * z))
                corners.append(origin + (rotation @ vector if rotation else vector))
            self.add(corners, [(0, 1, 2, 3)], mat, weights, smooth=False)


def _grid_faces(rings: int, segments: int) -> list[tuple[int, ...]]:
    return [
        (r * segments + s, r * segments + (s + 1) % segments, (r + 1) * segments + (s + 1) % segments, (r + 1) * segments + s)
        for r in range(rings)
        for s in range(segments)
    ]


def _rounded(path: list[Vector], radii: list[float]) -> tuple[list[Vector], list[float]]:
    """Ajoute une demi-sphère à chaque bout."""
    steps = [math.radians(a) for a in (89, 65, 45, 25)]
    start, end = (path[0] - path[1]).normalized(), (path[-1] - path[-2]).normalized()
    head = [(path[0] + start * radii[0] * math.sin(a), radii[0] * math.cos(a)) for a in steps]
    tail = [(path[-1] + end * radii[-1] * math.sin(a), radii[-1] * math.cos(a)) for a in reversed(steps)]
    points = head + list(zip(path, radii, strict=True)) + tail
    return [p for p, _ in points], [r for _, r in points]


def curve(points: Sequence[Sequence[float]], steps: int = 6) -> list[Vector]:
    """Courbe lisse (Catmull-Rom) passant par les points donnés."""
    p = [Vector(x) for x in points]
    p = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    result = []
    for i in range(1, len(p) - 2):
        for step in range(steps):
            t = step / steps
            a, b, c, d = p[i - 1], p[i], p[i + 1], p[i + 2]
            result.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return [*result, p[-2]]
