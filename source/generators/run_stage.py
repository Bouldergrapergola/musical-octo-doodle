"""Blender entry point for one production stage of one asset.

  blender -b --factory-startup -P source/generators/run_stage.py -- <stage> <asset.py> [views]

Stages:
  geometry   build parts, unwrap, dump mesh data, bake AO, save the work .blend
  clay       quick untextured review renders from the work .blend (geometry gate)
  finalize   apply the baked atlas, save the master .blend, export GLB, reimport and compare
  render     studio review renders from the reimported GLB (visual gate)
"""
import json
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from zek import pipeline, studio  # noqa: E402

CLAY_VIEWS = ["three_quarter", "three_quarter_rear", "open", "underside"]

VIEW_DIRECTIONS = {
    "front": (0.0, -1.0, 0.10),
    "side": (1.0, 0.0, 0.10),
    "top": (0.0, -0.30, 1.0),
    "three_quarter": (0.80, -1.0, 0.55),
    "three_quarter_rear": (-0.85, 1.0, 0.50),
    "open": (0.70, -1.0, 0.80),
    "underside": (0.8, -1.0, -0.55),
    "context_scale": (1.0, -1.0, 0.38),
    "minecraft_shading": (0.80, -1.0, 0.55),
}


def moving_parts_blender_space(module):
    """Moving parts from the published metadata (asset space), converted back to Blender space."""
    spec = module.ASSET
    metadata_path = pipeline.ROOT / "metadata" / "assets" / spec["category"] / f"{spec['name']}.json"
    metadata = json.loads(metadata_path.read_text())
    return [{**part, "axis": (part["axis"][0], -part["axis"][2], part["axis"][1])}
            for part in metadata["moving_parts"]]


def render_views(module, objects, moving, views, out_dir, size, samples, mode):
    scene = bpy.context.scene
    out_dir.mkdir(parents=True, exist_ok=True)
    meshes = list(objects.values())
    studio.apply_pose(objects, moving, {})
    lo, hi = studio.bounds_of(meshes)
    center, radius = (lo + hi) / 2, (hi - lo).length / 2
    review = getattr(module, "REVIEW", {})

    for view in views:
        for stale in [o for o in scene.objects if o.name.startswith("zek_") or o.type == "LIGHT"]:
            bpy.data.objects.remove(stale)
        context = view == "context_scale"
        camera, floor, _ = studio.build_studio(scene, center, radius, checker_floor=context)
        pose = module.POSES["open"] if view == "open" else {}
        studio.apply_pose(objects, moving, pose)
        lo_v, hi_v = studio.bounds_of(meshes)
        points = studio.box_corners(lo_v, hi_v)
        direction = VIEW_DIRECTIONS.get(view, VIEW_DIRECTIONS["three_quarter"])
        fill = 0.86
        if view == "underside":
            floor.hide_render = True
        if view in review.get("closeups", {}):
            shot = review["closeups"][view]
            c, r = Vector(shot["center"]), shot["radius"]
            points = studio.box_corners(c - Vector((r, r, r)), c + Vector((r, r, r)))
            direction, fill = shot["direction"], 1.25
        if context:
            mannequin = studio.add_scale_mannequin(scene, (lo.x - 0.55, 0.15, 0.0))
            points = points + studio.box_corners(*studio.bounds_of([mannequin]))
            fill = 0.92
        studio.frame_camera(camera, points, direction, fill=fill)
        studio.render(scene, out_dir / f"{module.ASSET['name']}_{view}.jpg", size, samples)
        print(f"[zek] rendered {view}")
    studio.apply_pose(objects, moving, {})


def stage_clay(module, views):
    spec = module.ASSET
    out_dir = pipeline.build_dir(module)
    bpy.ops.wm.open_mainfile(filepath=str(out_dir / f"{spec['name']}_work.blend"))
    report = json.loads((out_dir / "geometry_report.json").read_text())
    for material in bpy.data.materials:
        studio.flag_backfaces(material, "magenta")
    render_views(module, pipeline.asset_objects(module), report["moving_parts"], views or CLAY_VIEWS,
                 out_dir / "clay", 800, 24, "clay")


def stage_render(module, views):
    spec = module.ASSET
    glb_path = pipeline.ROOT / "exports" / "glb" / spec["category"] / f"{spec['name']}.glb"
    moving = moving_parts_blender_space(module)
    out_dir = pipeline.ROOT / "previews" / "studio" / spec["name"]
    default_views = list(module.REVIEW["views"])
    # ZEK_DRAFT=1 gives fast iteration renders; published review renders use the full setting.
    size, samples = (640, 20) if os.environ.get("ZEK_DRAFT") else (1024, 56)
    for view in views or default_views:
        # A fresh import per shading mode keeps the review materials independent.
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
        for material in bpy.data.materials:
            for node in material.node_tree.nodes:
                if node.type == "TEX_IMAGE":
                    node.interpolation = "Closest"
            if view == "minecraft_shading":
                studio.minecraft_shading(material)
            studio.flag_backfaces(material, "cull")
        render_views(module, pipeline.asset_objects(module), moving, [view], out_dir, size, samples, "final")


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    stage, module = args[0], pipeline.load_asset_module(args[1])
    views = args[2].split(",") if len(args) > 2 else None
    if stage == "geometry":
        report = pipeline.stage_geometry(module)
        print("[zek] geometry stats:", json.dumps(report["stats"]["dimensions"]), report["stats"]["triangles"], "tris")
        print("[zek] geometry checks:", json.dumps(report["geometry_checks"]))
    elif stage == "clay":
        stage_clay(module, views)
    elif stage == "finalize":
        evidence = pipeline.stage_finalize(module)
        print("[zek] reimport comparison:", json.dumps(evidence["comparison"]))
    elif stage == "render":
        stage_render(module, views)
    else:
        raise SystemExit(f"unknown stage {stage}")


if __name__ == "__main__":
    main()
