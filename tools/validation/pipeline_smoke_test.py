"""Pipeline smoke test: proves the toolchain can build, UV, bake, render, export and reimport.

Run:  /opt/zek/blender/blender -b --factory-startup -P tools/validation/pipeline_smoke_test.py
Writes scratch output to /tmp/zek-smoke and prints one PASS/FAIL line per capability.
"""
import os
import sys
import time

import bmesh
import bpy
import numpy as np

OUT = "/tmp/zek-smoke"
os.makedirs(OUT, exist_ok=True)
results = []


def check(name, func):
    start = time.time()
    try:
        detail = func()
        results.append((name, True, detail, time.time() - start))
    except Exception as exc:  # the report must list every failing capability
        results.append((name, False, repr(exc), time.time() - start))


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
state = {}


def build_geometry():
    mesh = bpy.data.meshes.new("smoke")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.05, segments=1, affect="EDGES")
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=(0, 0, 0.5))
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("smoke", mesh)
    scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    state["obj"] = obj
    return f"{len(mesh.polygons)} faces"


def assign_material():
    mat = bpy.data.materials.new("smoke_mat")
    mat.use_nodes = True
    state["obj"].data.materials.append(mat)
    state["mat"] = mat
    return mat.name


def unwrap():
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = state["obj"].data.uv_layers.active
    coords = np.empty(len(uv.data) * 2, dtype=np.float32)
    uv.data.foreach_get("uv", coords)
    return f"uv range {coords.min():.3f}..{coords.max():.3f}"


def bake_ao():
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    image = bpy.data.images.new("smoke_ao", 256, 256, float_buffer=True)
    nodes = state["mat"].node_tree.nodes
    node = nodes.new("ShaderNodeTexImage")
    node.image = image
    nodes.active = node
    bpy.ops.object.bake(type="AO", margin=4)
    pixels = np.empty(256 * 256 * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    state["image"] = image
    return f"ao mean {pixels.reshape(-1, 4)[:, 0].mean():.3f}"


def save_texture():
    path = os.path.join(OUT, "smoke_ao.png")
    image = state["image"]
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    return f"{os.path.getsize(path)} bytes"


def render():
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (2.2, -2.2, 1.6)
    cam.rotation_euler = (1.15, 0, 0.785)
    scene.camera = cam
    light_data = bpy.data.lights.new("key", "AREA")
    light_data.energy = 300
    light = bpy.data.objects.new("key", light_data)
    light.location = (2, -1, 3)
    scene.collection.objects.link(light)
    scene.render.resolution_x = scene.render.resolution_y = 256
    scene.cycles.samples = 8
    scene.cycles.use_denoising = True
    scene.render.filepath = os.path.join(OUT, "smoke_render.png")
    bpy.ops.render.render(write_still=True)
    return f"{os.path.getsize(scene.render.filepath)} bytes, denoiser={scene.cycles.denoiser}"


def export_glb():
    path = os.path.join(OUT, "smoke.glb")
    bpy.ops.object.select_all(action="DESELECT")
    state["obj"].select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True)
    state["glb"] = path
    return f"{os.path.getsize(path)} bytes"


def reimport():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=state["glb"])
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    src = np.array([state["obj"].matrix_world @ v.co for v in state["obj"].data.vertices])
    dst = np.array([new[0].matrix_world @ v.co for v in new[0].data.vertices])
    delta = max(np.abs(src.min(0) - dst.min(0)).max(), np.abs(src.max(0) - dst.max(0)).max())
    if delta > 1e-4:
        raise RuntimeError(f"bounds drift {delta}")
    return f"bounds drift {delta:.2e} m"


for label, func in [
    ("1 create geometry", build_geometry),
    ("2 assign material", assign_material),
    ("3 generate UVs", unwrap),
    ("4 bake texture (Cycles AO)", bake_ao),
    ("4b save texture", save_texture),
    ("5 render (Cycles CPU + denoise)", render),
    ("6 export GLB", export_glb),
    ("7 reimport + compare bounds", reimport),
]:
    check(label, func)

print("\n=== ZEK PIPELINE SMOKE TEST ===")
print("blender", bpy.app.version_string, "python", sys.version.split()[0], "numpy", np.__version__)
for name, ok, detail, seconds in results:
    print(f"{'PASS' if ok else 'FAIL'}  {name:34s} {seconds:6.1f}s  {detail}")
sys.exit(0 if all(r[1] for r in results) else 1)
