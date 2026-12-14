# SPDX-License-Identifier: GPL-3.0-or-later
"""Point d'entrée exécuté PAR Blender, sans fenêtre, pour une tâche décrite dans un fichier JSON.

    blender --background --factory-startup --offline-mode --python amina_job.py -- tache.json

Avec `--serve` à la place du fichier, Blender reste ouvert et lit une tâche JSON par ligne sur son entrée standard.
Les lignes « AMINA {json} » de la sortie standard informent le backend (progression réelle, statistiques).
"""

from __future__ import annotations

import json
import math
import sys
import time
import traceback
from pathlib import Path

sys.dont_write_bytecode = True  # le dossier du programme n'est jamais modifié
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from animations import ANIMATIONS, FPS, add_loop  # noqa: E402
from characters import create_character  # noqa: E402
from environments import create_environment, create_sky, fog_color  # noqa: E402
from mesh import linear  # noqa: E402
from props import PROP_LIGHTS, create_prop  # noqa: E402


def report(event: str, **values: object) -> None:
    print("AMINA " + json.dumps({"event": event, **values}), flush=True)


def new_collection(name: str) -> bpy.types.Collection:
    collection = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(collection)
    return collection


def export_glb(path: str, *, animations: bool, scene: bool) -> None:
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_yup=True,
        export_animations=animations,
        # Un personnage seul garde ses animations séparées ; une scène devient une seule animation, caméra comprise.
        export_animation_mode="SCENE" if scene else "NLA_TRACKS",
        export_force_sampling=scene,
        export_anim_scene_split_object=False,
        export_vertex_color="MATERIAL",
        export_cameras=scene,
        export_lights=scene,
        export_extras=True,
    )


def prepare_window() -> None:
    """À l'ouverture dans Blender : vue par la caméra s'il y en a une, avec les couleurs."""
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces[0]
                view.shading.type = "MATERIAL"
                if bpy.context.scene.camera:
                    view.region_3d.view_perspective = "CAMERA"


def triangles() -> int:
    """Triangles affichés, en comptant chaque copie liée."""
    return sum(max(0, len(p.vertices) - 2) for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)


# --- Éléments seuls (aperçu 3D du studio) ---------------------------------------------------------


def build_asset(job: dict) -> None:
    kind, spec = job["kind"], job["spec"]
    if kind == "character":
        rig = create_character(spec, job["name"], new_collection("Personnage"))
        for name in ANIMATIONS:
            add_loop(rig, name, ANIMATIONS[name][1])
    elif kind == "prop":
        create_prop(spec["kind"], spec["color"], job["name"], new_collection("Objet"))
    elif kind == "environment":
        create_environment(spec, new_collection("Décor"))
    else:
        raise ValueError(f"Élément inconnu : {kind}")


# --- Scène complète -------------------------------------------------------------------------------


def add_glow_light(obj: bpy.types.Object, kind: str, color: str, collection: bpy.types.Collection) -> None:
    offset, power, own_color = PROP_LIGHTS[kind]
    data = bpy.data.lights.new(f"{obj.name} lumière", "POINT")
    data.energy, data.color, data.shadow_soft_size = power, linear(own_color or color)[:3], 0.15
    light = bpy.data.objects.new(data.name, data)
    light.parent, light.location = obj, offset
    collection.objects.link(light)


def place_character(item: dict, frames: int, collection: bpy.types.Collection) -> None:
    rig = create_character(item["spec"], item["name"], collection)
    rig.location = (item["x"], item["y"], item["z"])
    rig.rotation_euler.z = math.radians(item["rotation"])
    add_loop(rig, item["animation"], frames)
    if item["travel"]:
        # Marche et course : le personnage avance droit devant lui, à la vitesse de ses pas.
        rig.keyframe_insert("location", frame=0)
        facing = math.radians(item["rotation"])
        rig.location += Vector((math.sin(facing), -math.cos(facing), 0)) * item["travel"]
        rig.keyframe_insert("location", frame=frames)


def create_camera(camera: dict, scene: bpy.types.Scene, collection: bpy.types.Collection) -> None:
    """Caméra et cible animées par les positions calculées dans le backend (les mêmes que dans l'aperçu)."""
    target = bpy.data.objects.new("Cible de la caméra", None)
    target.empty_display_size = 0.2
    data = bpy.data.cameras.new("Caméra")
    data.sensor_fit, data.sensor_height = "VERTICAL", 24.0
    data.clip_start, data.clip_end = 0.05, 600.0
    obj = bpy.data.objects.new("Caméra", data)
    for item in (target, obj):
        collection.objects.link(item)
    follow = obj.constraints.new("TRACK_TO")
    follow.target, follow.track_axis, follow.up_axis = target, "TRACK_NEGATIVE_Z", "UP_Y"
    if camera["depth_of_field"]:
        data.dof.use_dof, data.dof.focus_object, data.dof.aperture_fstop = True, target, 2.8
    for key in camera["keys"]:
        obj.location, target.location = key["position"], key["target"]
        data.lens = data.sensor_height / 2 / math.tan(math.radians(key["fov"]) / 2)
        obj.keyframe_insert("location", frame=key["frame"])
        target.keyframe_insert("location", frame=key["frame"])
        data.keyframe_insert("lens", frame=key["frame"])
    scene.camera = obj


def setup_render(job: dict, scene: bpy.types.Scene) -> None:
    render, quality = scene.render, job["quality"]
    render.engine = "BLENDER_EEVEE"
    render.resolution_x, render.resolution_y, render.resolution_percentage = job["width"], job["height"], 100
    render.fps = FPS
    scene.frame_start, scene.frame_end = 1, job["frames"]
    scene.eevee.taa_render_samples = quality["samples"]
    scene.eevee.use_raytracing = quality["raytracing"]
    scene.view_settings.look = "AgX - Medium High Contrast"
    render.use_motion_blur = quality["motion_blur"]
    render.motion_blur_shutter = 0.4
    setup_atmosphere(job["lighting"], scene)


def setup_atmosphere(light: dict, scene: bpy.types.Scene) -> None:
    """Brume des lointains et halo des lumières, par le compositeur : modifiable dans Blender, sans ralentir le rendu.

    Le ciel est rendu à part (fond transparent + passe « Environment »). La brume ne touche donc que les objets,
    sans liseré sur leurs contours : résultat = objets × (1 - brume) + couleur × alpha × brume + ciel visible.
    """
    scene.render.film_transparent = True
    layer, mist = scene.view_layers[0], scene.world.mist_settings
    layer.use_pass_mist = layer.use_pass_environment = True
    mist.start, mist.depth, mist.falloff = 12.0, 150.0, "LINEAR"
    tree = bpy.data.node_groups.new("Atmosphère", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scene.compositing_node_group = tree
    nodes, links = tree.nodes, tree.links
    source, output = nodes.new("CompositorNodeRLayers"), nodes.new("NodeGroupOutput")

    def math_node(operation: str, a: object, b: object) -> bpy.types.NodeSocket:
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        for socket, value in zip(node.inputs, (a, b), strict=False):
            if isinstance(value, float):
                socket.default_value = value
            else:
                links.new(value, socket)
        return node.outputs[0]

    def blend(mode: str, factor: object, a: object, b: object) -> bpy.types.NodeSocket:
        node = nodes.new("ShaderNodeMix")
        node.data_type, node.blend_type = "RGBA", mode
        if isinstance(factor, float):
            node.inputs["Factor"].default_value = factor
        else:
            links.new(factor, node.inputs["Factor"])
        for socket, value in zip([s for s in node.inputs if s.type == "RGBA"], (a, b), strict=True):
            if isinstance(value, tuple):
                socket.default_value = value
            else:
                links.new(value, socket)
        return next(s for s in node.outputs if s.type == "RGBA")

    alpha = source.outputs["Alpha"]
    empty = math_node("SUBTRACT", 1.0, alpha)
    # Distance des seuls objets, une fois retirée la part du ciel dans les pixels de contour.
    veil = math_node("DIVIDE", math_node("SUBTRACT", source.outputs["Mist"], empty), math_node("MAXIMUM", alpha, 0.001))
    # Au-delà de 130 m (astres), la brume s'annule : min(brume, 4 × (1 - brume)).
    veil = math_node("MINIMUM", veil, math_node("MULTIPLY", math_node("SUBTRACT", 1.0, veil), 4.0))
    veil = math_node("MAXIMUM", math_node("MULTIPLY", veil, light["fog_amount"]), 0.0)
    black = (0.0, 0.0, 0.0, 1.0)
    haze = blend("MIX", alpha, black, linear(fog_color(light)))
    image = blend("MIX", veil, source.outputs["Image"], haze)
    image = blend("ADD", 1.0, image, source.outputs["Environment"])
    opaque, glare = nodes.new("CompositorNodeSetAlpha"), nodes.new("CompositorNodeGlare")
    opaque.inputs["Type"].default_value = "Replace Alpha"
    opaque.inputs["Alpha"].default_value = 1.0
    links.new(image, opaque.inputs["Image"])
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Threshold"].default_value = 1.6
    glare.inputs["Strength"].default_value = 0.45
    glare.inputs["Size"].default_value = 0.55
    links.new(opaque.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], output.inputs["Image"])


def build_scene(job: dict) -> None:
    scene, dark = bpy.context.scene, job["lighting"]["lamps"]
    scene.name = job["name"]
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    decor, objects, people, staging = (new_collection(n) for n in ("Décor", "Objets", "Personnages", "Caméra et lumières"))
    create_environment(job["environment"], decor)
    create_sky(job["lighting"], scene, staging)
    for obj in list(decor.objects):
        if dark and obj.get("amina_light") and obj.location.y < 45:
            add_glow_light(obj, obj["amina_light"], "#ffd9a0", decor)
    for item in job["props"]:
        obj = create_prop(item["kind"], item["color"], item["name"], objects)
        obj.location, obj.scale = (item["x"], item["y"], item["z"]), (item["scale"],) * 3
        obj.rotation_euler.z = math.radians(item["rotation"])
        if item["kind"] in PROP_LIGHTS and (dark or item["kind"] == "campfire"):
            add_glow_light(obj, item["kind"], item["color"], objects)
    for item in job["characters"]:
        place_character(item, job["frames"], people)
    create_camera(job["camera"], scene, staging)
    setup_render(job, scene)
    scene.frame_set(1)


def render_video(path: str, scene: bpy.types.Scene) -> None:
    settings, ffmpeg = scene.render.image_settings, scene.render.ffmpeg
    settings.media_type = "VIDEO"
    settings.file_format = "FFMPEG"
    ffmpeg.format, ffmpeg.codec = "MPEG4", "H264"
    ffmpeg.constant_rate_factor, ffmpeg.ffmpeg_preset = "HIGH", "GOOD"
    ffmpeg.gopsize, ffmpeg.audio_codec = FPS, "NONE"
    scene.render.use_file_extension = False
    scene.render.filepath = path
    done = 0

    def on_frame(*_: object) -> None:
        nonlocal done
        done += 1
        report("frame", frame=done, total=scene.frame_end)

    bpy.app.handlers.render_write.append(on_frame)
    report("rendering", total=scene.frame_end)
    bpy.ops.render.render(animation=True)


def render_image(path: str, scene: bpy.types.Scene, frame: int) -> None:
    scene.frame_set(frame)
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "WEBP" if path.endswith(".webp") else "PNG"
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def run(job: dict) -> None:
    started, outputs = time.monotonic(), job["outputs"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    report("building")
    if job["task"] == "asset":
        build_asset(job)
    else:
        build_scene(job)
    report("built", seconds=round(time.monotonic() - started, 2), objects=len(bpy.data.objects), triangles=triangles())
    if "blend" in outputs:
        prepare_window()
        bpy.ops.wm.save_as_mainfile(filepath=outputs["blend"], compress=True, check_existing=False)
    if "glb" in outputs:
        scene = job["task"] == "scene"
        export_glb(outputs["glb"], animations=scene or job["kind"] == "character", scene=scene)
    if "image" in outputs:
        render_image(outputs["image"], bpy.context.scene, job.get("image_frame", 1))
    if "video" in outputs:
        render_video(outputs["video"], bpy.context.scene)
    report("done", seconds=round(time.monotonic() - started, 2))


def serve() -> None:
    """Reste ouvert et exécute les tâches reçues sur l'entrée standard, une par ligne. Une erreur n'arrête pas Blender."""
    for line in sys.stdin:
        try:
            run(json.loads(line))
        except Exception as error:  # noqa: BLE001 - signalée au backend, qui décide
            traceback.print_exc()
            report("failed", detail=f"{type(error).__name__}: {error}")


argument = sys.argv[sys.argv.index("--") + 1]
if argument == "--serve":
    serve()
else:
    run(json.loads(Path(argument).read_text(encoding="utf-8")))
