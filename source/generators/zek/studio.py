"""Neutral review studio: lighting, auto-framed cameras, poses and review materials.

Review renders are made from the reimported GLB, so they show what was actually exported.
Back faces are never shaded: they render transparent (textured mode) or magenta (clay
mode), which exposes inverted faces that a two-sided renderer would hide.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

BACKGROUND = (0.30, 0.31, 0.32)
LENS_MM = 70.0
SENSOR_MM = 36.0


def bounds_of(objects):
    points = []
    for obj in objects:
        matrix = obj.matrix_world
        points.extend(matrix @ v.co for v in obj.data.vertices)
    array = np.array(points)
    return Vector(array.min(0)), Vector(array.max(0))


def apply_pose(objects, moving_parts, pose):
    """Rotate moving parts about their documented axes (degrees). Objects keyed by part name."""
    bpy.context.view_layer.update()
    for part in moving_parts:
        obj = objects[part["part"]]
        angle = math.radians(pose.get(part["part"], part.get("rest_deg", 0.0)))
        obj.rotation_mode = "AXIS_ANGLE"
        obj.rotation_axis_angle = (angle, *part["axis"])
    bpy.context.view_layer.update()


def _camera_basis(direction):
    forward = (-Vector(direction)).normalized()
    right = forward.cross(Vector((0, 0, 1))).normalized()
    return forward, right, right.cross(forward)


def frame_camera(camera, points, direction, fill=0.86):
    """Place the camera along `direction` so every point lands inside `fill` of the frame."""
    forward, right, up = _camera_basis(direction)
    pts = [Vector(p) for p in points]
    center = sum(pts, Vector()) / len(pts)
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    center = (lo + hi) / 2
    tan_half = (SENSOR_MM / 2) / LENS_MM

    def overflow(distance):
        eye = center - forward * distance
        worst = 0.0
        for p in pts:
            rel = p - eye
            depth = rel.dot(forward)
            if depth <= 0.01:
                return 10.0
            worst = max(worst, abs(rel.dot(right)) / depth, abs(rel.dot(up)) / depth)
        return worst / tan_half

    near, far = 0.05, 200.0
    for _ in range(50):
        mid = (near + far) / 2
        if overflow(mid) > fill:
            near = mid
        else:
            far = mid
    camera.location = center - forward * far
    camera.rotation_euler = forward.to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = LENS_MM
    camera.data.sensor_width = SENSOR_MM
    camera.data.clip_start, camera.data.clip_end = 0.02, 500.0
    return center, far


def box_corners(lo, hi):
    return [Vector((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


def _area_light(scene, name, location, target, size, energy, color=(1.0, 1.0, 1.0)):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "DISK"
    data.size, data.energy, data.color = size, energy, color
    light = bpy.data.objects.new(name, data)
    light.location = location
    light.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(light)
    return light


def build_studio(scene, center, radius, checker_floor=False):
    """Three-point soft lighting scaled to the asset, on a neutral shadow-catching floor."""
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 93
    scene.render.film_transparent = False

    world = bpy.data.worlds.new("zek_studio_world")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (*BACKGROUND, 1.0)
    background.inputs["Strength"].default_value = 1.0
    scene.world = world

    mesh = bpy.data.meshes.new("zek_studio_floor")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60.0)
    bm.to_mesh(mesh)
    bm.free()
    floor = bpy.data.objects.new("zek_studio_floor", mesh)
    scene.collection.objects.link(floor)
    material = bpy.data.materials.new("zek_studio_floor")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.95
    if checker_floor:
        # One checker square is one metre, i.e. one Minecraft block.
        nodes, links = material.node_tree.nodes, material.node_tree.links
        coords = nodes.new("ShaderNodeTexCoord")
        checker = nodes.new("ShaderNodeTexChecker")
        checker.inputs["Scale"].default_value = 1.0
        checker.inputs["Color1"].default_value = (0.22, 0.225, 0.23, 1.0)
        checker.inputs["Color2"].default_value = (0.30, 0.305, 0.31, 1.0)
        links.new(coords.outputs["Object"], checker.inputs["Vector"])
        links.new(checker.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (*BACKGROUND, 1.0)
        floor.is_shadow_catcher = True
    mesh.materials.append(material)

    s = radius / 0.65
    c = Vector(center)
    lights = [
        _area_light(scene, "key", c + Vector((-2.0, -2.8, 3.0)) * s, c, 2.2 * s, 200.0 * s * s, (1.0, 0.97, 0.93)),
        _area_light(scene, "fill", c + Vector((3.0, -1.6, 1.3)) * s, c, 3.0 * s, 60.0 * s * s, (0.93, 0.96, 1.0)),
        _area_light(scene, "rim", c + Vector((1.2, 3.2, 2.6)) * s, c, 2.0 * s, 115.0 * s * s),
    ]
    camera = bpy.data.objects.new("zek_review_camera", bpy.data.cameras.new("zek_review_camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    return camera, floor, lights


def add_scale_mannequin(scene, location):
    """Neutral 1.8 m figure with Minecraft player proportions, for scale only (never exported)."""
    px = 1.8 / 32.0
    blocks = [  # (centre x, centre y, z0, size x, size y, size z) in player-model pixels
        (-2, 0, 0, 4, 4, 12), (2, 0, 0, 4, 4, 12), (0, 0, 12, 8, 4, 12),
        (-6, 0, 12, 4, 4, 12), (6, 0, 12, 4, 4, 12), (0, 0, 24, 8, 8, 8),
    ]
    mesh = bpy.data.meshes.new("zek_scale_mannequin")
    bm = bmesh.new()
    for cx, cy, z0, sx, sy, sz in blocks:
        result = bmesh.ops.create_cube(bm, size=1.0)
        verts = result["verts"]
        bmesh.ops.scale(bm, vec=(sx * px * 0.98, sy * px * 0.98, sz * px * 0.995), verts=verts)
        bmesh.ops.translate(bm, vec=(cx * px, cy * px, (z0 + sz / 2) * px), verts=verts)
    bm.to_mesh(mesh)
    bm.free()
    material = bpy.data.materials.new("zek_scale_mannequin")
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.16, 0.17, 0.19, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    mesh.materials.append(material)
    mannequin = bpy.data.objects.new("zek_scale_mannequin", mesh)
    mannequin.location = location
    scene.collection.objects.link(mannequin)
    return mannequin


# --------------------------------------------------------------------------- review materials

def _output_node(material):
    return next(n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL")


def _surface_shader(material):
    return _output_node(material).inputs["Surface"].links[0].from_socket


def flag_backfaces(material, mode):
    """mode 'cull': back faces transparent. mode 'magenta': back faces glow as an error marker."""
    nodes, links = material.node_tree.nodes, material.node_tree.links
    front = _surface_shader(material)
    geometry = nodes.new("ShaderNodeNewGeometry")
    mix = nodes.new("ShaderNodeMixShader")
    if mode == "cull":
        back = nodes.new("ShaderNodeBsdfTransparent")
    else:
        back = nodes.new("ShaderNodeEmission")
        back.inputs["Color"].default_value = (1.0, 0.0, 1.0, 1.0)
        back.inputs["Strength"].default_value = 3.0
    links.new(geometry.outputs["Backfacing"], mix.inputs["Fac"])
    links.new(front, mix.inputs[1])
    links.new(back.outputs[0], mix.inputs[2])
    links.new(mix.outputs["Shader"], _output_node(material).inputs["Surface"])


def _math(nodes, links, operation, a, b):
    node = nodes.new("ShaderNodeMath")
    node.operation = operation
    for socket, value in zip(node.inputs, (a, b)):
        if isinstance(value, (int, float)):
            socket.default_value = value
        else:
            links.new(value, socket)
    return node.outputs["Value"]


def minecraft_shading(material):
    """Unlit albedo times Minecraft's directional face shade (Fabric/Indigo diffuse formula).

    shade = min(x^2 * 0.6 + y^2 * (3 + y) / 4 + z^2 * 0.8, 1) with y up. An approximation of
    how a flat-lit block renderer shows the albedo; it is not an in-game capture.
    """
    nodes, links = material.node_tree.nodes, material.node_tree.links
    image_node = next(n for n in nodes if n.type == "TEX_IMAGE")
    geometry = nodes.new("ShaderNodeNewGeometry")
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(geometry.outputs["Normal"], split.inputs["Vector"])
    x, horizontal, up = split.outputs["X"], split.outputs["Y"], split.outputs["Z"]
    term_x = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", x, x), 0.6)
    term_z = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", horizontal, horizontal), 0.8)
    up_factor = _math(nodes, links, "DIVIDE", _math(nodes, links, "ADD", up, 3.0), 4.0)
    term_y = _math(nodes, links, "MULTIPLY", _math(nodes, links, "MULTIPLY", up, up), up_factor)
    shade = _math(nodes, links, "MINIMUM", _math(nodes, links, "ADD", _math(nodes, links, "ADD", term_x, term_y), term_z), 1.0)
    tint = nodes.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs["Fac"].default_value = 1.0
    links.new(image_node.outputs["Color"], tint.inputs["Color1"])
    links.new(shade, tint.inputs["Color2"])
    emission = nodes.new("ShaderNodeEmission")
    links.new(tint.outputs["Color"], emission.inputs["Color"])
    links.new(emission.outputs["Emission"], _output_node(material).inputs["Surface"])


def render(scene, path, size, samples):
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
