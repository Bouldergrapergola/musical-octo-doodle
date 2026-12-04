"""Blender-side production stages: build, unwrap, mesh-data dump, AO bake, finalize, export.

Texturing happens outside Blender (tools/texturing/forge.py) from the data dumped here,
so the only ray-traced input is ambient occlusion.
"""
import importlib.util
import json
import math
import os
from pathlib import Path

import bmesh
import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SHARP_EDGE_ANGLE = math.radians(20.0)
ISLAND_MARGIN_PX = 8          # required gap between islands at the high tier (3 mip levels)
PACK_MARGIN_PX = 6.3          # pack_islands FRACTION margin that yields a gap of at least 8 px
AO_SAMPLES = 64
AO_DISTANCE = 0.25


def load_asset_module(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_dir(module):
    path = ROOT / "build" / module.ASSET["name"]
    path.mkdir(parents=True, exist_ok=True)
    return path


def object_name(module, part):
    return f"{module.ASSET['name']}__{part}"


def to_asset_space(v):
    """Blender (Z up, front -Y) -> asset space (Y up, front +Z); identical to the GLB."""
    return (round(v[0], 5), round(v[2], 5), round(-v[1], 5))


def box_to_asset_space(lo, hi):
    a, b = to_asset_space(lo), to_asset_space(hi)
    return [min(p, q) for p, q in zip(a, b)], [max(p, q) for p, q in zip(a, b)]


def _hex_to_linear(value):
    rgb = [int(value[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb] + [1.0]


def _id_material(name, color):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = _hex_to_linear(color)
    bsdf.inputs["Roughness"].default_value = 0.7
    material.diffuse_color = _hex_to_linear(color)
    return material


def asset_objects(module):
    prefix = module.ASSET["name"] + "__"
    return {o.name[len(prefix):]: o for o in bpy.data.objects
            if o.type == "MESH" and o.name.startswith(prefix)}


# --------------------------------------------------------------------------- statistics

def world_vertices(obj):
    coords = np.empty(len(obj.data.vertices) * 3, dtype=np.float64)
    obj.data.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    matrix = np.array(obj.matrix_world)
    return coords @ matrix[:3, :3].T + matrix[:3, 3]


def collect_stats(objects):
    """Per-part and assembled statistics used for geometry checks and reimport comparison."""
    parts, all_points = {}, []
    for key, obj in sorted(objects.items()):
        mesh = obj.data
        points = world_vertices(obj)
        all_points.append(points)
        mesh.calc_loop_triangles()
        parts[key] = {
            "pivot": [round(c, 6) for c in obj.matrix_world.translation],
            "bounds_min": points.min(0).round(6).tolist(),
            "bounds_max": points.max(0).round(6).tolist(),
            "triangles": len(mesh.loop_triangles),
            "polygons": len(mesh.polygons),
            "has_uv": bool(mesh.uv_layers),
            "scale": [round(c, 6) for c in obj.matrix_world.to_scale()],
            "rotation_euler_deg": [round(math.degrees(c), 4) for c in obj.matrix_world.to_euler()],
        }
    points = np.vstack(all_points)
    return {
        "parts": parts,
        "bounds_min": points.min(0).round(6).tolist(),
        "bounds_max": points.max(0).round(6).tolist(),
        "dimensions": (points.max(0) - points.min(0)).round(6).tolist(),
        "triangles": sum(p["triangles"] for p in parts.values()),
        "finite": bool(np.isfinite(points).all()),
    }


def geometry_checks(objects):
    """Topology defects that would show up in game: counted per part, never auto-fixed."""
    report = {}
    for key, obj in sorted(objects.items()):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        seen, duplicates = set(), 0
        for face in bm.faces:
            signature = tuple(sorted(tuple(round(c, 5) for c in v.co) for v in face.verts))
            duplicates += signature in seen
            seen.add(signature)
        report[key] = {
            "loose_vertices": sum(1 for v in bm.verts if not v.link_faces),
            "loose_edges": sum(1 for e in bm.edges if not e.link_faces),
            "open_edges": sum(1 for e in bm.edges if len(e.link_faces) == 1),
            "non_manifold_edges": sum(1 for e in bm.edges if len(e.link_faces) > 2),
            "zero_area_faces": sum(1 for f in bm.faces if f.calc_area() < 1e-9),
            "duplicate_faces": duplicates,
            "ngons": sum(1 for f in bm.faces if len(f.verts) > 4),
        }
        bm.free()
    return report


# --------------------------------------------------------------------------- UV layout

def unwrap(objects, module):
    """Smart-project all parts together, equalise texel density, pack with mip-safe margins."""
    scene = bpy.context.scene
    scene.tool_settings.use_uv_select_sync = True
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = next(iter(objects.values()))

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60.0), island_margin=0.0, area_weight=1.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")

    scale_by_index = [getattr(module, "UV_SCALE", {}).get(name, 1.0) for name in module.MATERIALS]
    for obj in objects.values():
        uv = obj.data.uv_layers.active.data
        for poly in obj.data.polygons:
            factor = scale_by_index[poly.material_index]
            if factor != 1.0:
                for loop_index in poly.loop_indices:
                    uv[loop_index].uv *= factor

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="CARDINAL", scale=True, merge_overlap=False,
                            margin_method="FRACTION",
                            margin=PACK_MARGIN_PX / module.ASSET["texture_size"],
                            shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


# --------------------------------------------------------------------------- mesh data dump

def dump_mesh_data(objects, module, out_dir):
    """Write world-space triangles, UVs, semantic ids and sharp edges for the texture forge."""
    tri_uv, tri_pos, tri_nrm, tri_mat, tri_part, tri_poly = [], [], [], [], [], []
    seg_poly, seg_a, seg_b, seg_kind = [], [], [], []
    part_names, poly_offset = [], 0
    for part_index, (key, obj) in enumerate(sorted(objects.items())):
        part_names.append(key)
        mesh = obj.data
        mesh.calc_loop_triangles()
        matrix = obj.matrix_world
        rotation = matrix.to_3x3()
        uv = mesh.uv_layers.active.data
        for tri in mesh.loop_triangles:
            tri_uv.append([tuple(uv[li].uv) for li in tri.loops])
            tri_pos.append([tuple(matrix @ mesh.vertices[vi].co) for vi in tri.vertices])
            tri_nrm.append(tuple((rotation @ mesh.polygons[tri.polygon_index].normal).normalized()))
            tri_mat.append(tri.material_index)
            tri_part.append(part_index)
            tri_poly.append(poly_offset + tri.polygon_index)

        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        for edge in bm.edges:
            if len(edge.link_faces) != 2:
                continue
            angle = edge.calc_face_angle_signed()
            if abs(angle) < SHARP_EDGE_ANGLE:
                continue
            a, b = (tuple(matrix @ v.co) for v in edge.verts)
            for face in edge.link_faces:
                seg_poly.append(poly_offset + face.index)
                seg_a.append(a)
                seg_b.append(b)
                seg_kind.append(1 if angle > 0 else -1)
        bm.free()
        poly_offset += len(mesh.polygons)

    np.savez_compressed(
        out_dir / "mesh_data.npz",
        tri_uv=np.array(tri_uv, dtype=np.float64), tri_pos=np.array(tri_pos, dtype=np.float64),
        tri_nrm=np.array(tri_nrm, dtype=np.float64), tri_mat=np.array(tri_mat, dtype=np.int32),
        tri_part=np.array(tri_part, dtype=np.int32), tri_poly=np.array(tri_poly, dtype=np.int32),
        seg_poly=np.array(seg_poly, dtype=np.int32), seg_a=np.array(seg_a, dtype=np.float64),
        seg_b=np.array(seg_b, dtype=np.float64), seg_kind=np.array(seg_kind, dtype=np.int32),
    )
    return part_names


# --------------------------------------------------------------------------- AO bake

def _joined_copy(scene, source_objects, name):
    copies = []
    for obj in source_objects:
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        scene.collection.objects.link(copy)
        copies.append(copy)
    bpy.ops.object.select_all(action="DESELECT")
    for copy in copies:
        copy.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    if len(copies) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = name
    return joined


def _bake_ao(scene, joined, size):
    image = bpy.data.images.new("_zek_ao", size, size, float_buffer=True, is_data=True)
    nodes_added = []
    for material in joined.data.materials:
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = image
        material.node_tree.nodes.active = node
        nodes_added.append((material, node))
    bpy.ops.object.select_all(action="DESELECT")
    joined.select_set(True)
    bpy.context.view_layer.objects.active = joined
    bpy.ops.object.bake(type="AO", margin=ISLAND_MARGIN_PX, margin_type="EXTEND", use_clear=True)
    pixels = np.empty(size * size * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    for material, node in nodes_added:
        material.node_tree.nodes.remove(node)
    bpy.data.images.remove(image)
    return pixels.reshape(size, size, 4)[:, :, 0].copy()


def bake_ao(objects, module, out_dir):
    """AO with the asset assembled on a ground plane, plus isolated passes for interiors."""
    scene = bpy.context.scene
    size = module.ASSET["texture_size"]
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = AO_SAMPLES
    if scene.world is None:
        scene.world = bpy.data.worlds.new("zek_world")
    scene.world.light_settings.distance = AO_DISTANCE

    for obj in objects.values():
        obj.hide_render = True
    ground_mesh = bpy.data.meshes.new("_zek_ground")
    ground_bm = bmesh.new()
    bmesh.ops.create_grid(ground_bm, x_segments=1, y_segments=1, size=10.0)
    ground_bm.to_mesh(ground_mesh)
    ground_bm.free()
    ground = bpy.data.objects.new("_zek_ground", ground_mesh)
    scene.collection.objects.link(ground)

    joined = _joined_copy(scene, list(objects.values()), "_zek_bake_all")
    np.save(out_dir / "ao_assembled.npy", _bake_ao(scene, joined, size))
    bpy.data.objects.remove(joined)

    isolated = np.zeros((size, size), dtype=np.float32)
    ground.hide_render = True
    for group in getattr(module, "AO_ISOLATED", {}).get("groups", []):
        joined = _joined_copy(scene, [objects[name] for name in group], "_zek_bake_iso")
        isolated = np.maximum(isolated, _bake_ao(scene, joined, size))
        bpy.data.objects.remove(joined)
    np.save(out_dir / "ao_isolated.npy", isolated)

    bpy.data.objects.remove(ground)
    for obj in objects.values():
        obj.hide_render = False


# --------------------------------------------------------------------------- stages

def stage_geometry(module):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    spec = module.ASSET
    out_dir = build_dir(module)
    library = json.loads((ROOT / "source/materials/zek_materials.json").read_text())["materials"]
    materials = [_id_material(name, library[name]["color"]) for name in module.MATERIALS]

    parts, moving = module.build()
    root = bpy.data.objects.new(spec["name"], None)
    root.empty_display_size = 0.1
    scene.collection.objects.link(root)
    root["zek_id"], root["zek_version"] = spec["id"], spec["version"]
    for part in parts:
        obj = part.to_object(object_name(module, part.name), materials, scene.collection)
        obj.parent = root
    bpy.context.view_layer.update()

    objects = asset_objects(module)
    unwrap(objects, module)
    part_names = dump_mesh_data(objects, module, out_dir)
    bake_ao(objects, module, out_dir)

    report = {
        "asset": spec["id"],
        "materials": module.MATERIALS,
        "parts": part_names,
        "moving_parts": moving,
        "stats": collect_stats(objects),
        "geometry_checks": geometry_checks(objects),
    }
    (out_dir / "geometry_report.json").write_text(json.dumps(report, indent=2))
    bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / f"{spec['name']}_work.blend"))
    return report


def texture_path(module, suffix):
    spec = module.ASSET
    return ROOT / "textures" / "assets" / spec["category"] / f"{spec['name']}_{suffix}.png"


def stage_finalize(module):
    """Swap the semantic materials for the baked atlas, save the master .blend, export the GLB."""
    spec = module.ASSET
    out_dir = build_dir(module)
    bpy.ops.wm.open_mainfile(filepath=str(out_dir / f"{spec['name']}_work.blend"))
    objects = asset_objects(module)
    blend_path = ROOT / "source" / "blender" / spec["category"] / f"{spec['name']}.blend"
    blend_path.parent.mkdir(parents=True, exist_ok=True)

    material = bpy.data.materials.new(f"zek_{spec['name']}")
    material.use_nodes = True
    material.use_backface_culling = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.8
    bsdf.inputs["Metallic"].default_value = 0.0
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(texture_path(module, "albedo")))
    tex.interpolation = "Closest"
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    for obj in objects.values():
        mesh = obj.data
        indices = np.empty(len(mesh.polygons), dtype=np.int32)
        mesh.polygons.foreach_get("material_index", indices)
        attribute = mesh.attributes.new("zek_material", "INT", "FACE")
        attribute.data.foreach_set("value", indices)
        mesh.polygons.foreach_set("material_index", np.zeros(len(mesh.polygons), dtype=np.int32))
        mesh.materials.clear()
        mesh.materials.append(material)
        mesh.update()
    root = bpy.data.objects[spec["name"]]
    root["zek_materials"] = json.dumps(module.MATERIALS)
    for orphan in [m for m in bpy.data.materials if m.users == 0]:
        bpy.data.materials.remove(orphan)

    # Paths can only be made relative once the file lives at its final location.
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile(compress=True)
    source_stats = collect_stats(objects)

    glb_path = ROOT / "exports" / "glb" / spec["category"] / f"{spec['name']}.glb"
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    for obj in objects.values():
        obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path), export_format="GLB", use_selection=True, export_yup=True,
        export_apply=False, export_texcoords=True, export_normals=True, export_tangents=False,
        export_materials="EXPORT", export_image_format="AUTO", export_extras=True,
        export_cameras=False, export_lights=False, export_animations=False,
    )

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    reimported = asset_objects(module)
    reimport_stats = collect_stats(reimported)
    comparison = compare_stats(source_stats, reimport_stats)
    evidence = {
        "asset": spec["id"],
        "blender_version": bpy.app.version_string,
        "source_blend": str(blend_path.relative_to(ROOT)),
        "export": str(glb_path.relative_to(ROOT)),
        "source": source_stats,
        "reimported": reimport_stats,
        "comparison": comparison,
    }
    (out_dir / "reimport_report.json").write_text(json.dumps(evidence, indent=2))
    return evidence


def compare_stats(source, reimported, tolerance=1e-4):
    """Compare assembled bounds, per-part pivots/bounds and triangle counts after a round trip."""
    issues = []

    def drift(a, b):
        return float(np.abs(np.array(a) - np.array(b)).max())

    worst = max(drift(source["bounds_min"], reimported["bounds_min"]),
                drift(source["bounds_max"], reimported["bounds_max"]))
    if worst > tolerance:
        issues.append(f"assembled bounds drift {worst:.6f} m")
    if source["triangles"] != reimported["triangles"]:
        issues.append(f"triangle count {source['triangles']} -> {reimported['triangles']}")
    if set(source["parts"]) != set(reimported["parts"]):
        issues.append(f"part set changed: {sorted(set(source['parts']) ^ set(reimported['parts']))}")
    worst_pivot = worst_part = 0.0
    for key in set(source["parts"]) & set(reimported["parts"]):
        a, b = source["parts"][key], reimported["parts"][key]
        worst_pivot = max(worst_pivot, drift(a["pivot"], b["pivot"]))
        worst_part = max(worst_part, drift(a["bounds_min"], b["bounds_min"]),
                         drift(a["bounds_max"], b["bounds_max"]))
        if not b["has_uv"]:
            issues.append(f"{key}: UVs missing after reimport")
        if drift(b["scale"], [1, 1, 1]) > 1e-5:
            issues.append(f"{key}: non-unit scale after reimport")
    if worst_pivot > tolerance:
        issues.append(f"pivot drift {worst_pivot:.6f} m")
    if worst_part > tolerance:
        issues.append(f"part bounds drift {worst_part:.6f} m")
    return {
        "tolerance_m": tolerance,
        "assembled_bounds_drift_m": worst,
        "max_pivot_drift_m": worst_pivot,
        "max_part_bounds_drift_m": worst_part,
        "issues": issues,
        "passed": not issues,
    }
