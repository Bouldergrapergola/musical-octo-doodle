#!/usr/bin/env python3
"""Run the ZEK production pipeline for one asset.

  python3 tools/build_asset.py source/generators/assets/logistics/crate_steel_01.py
  python3 tools/build_asset.py <asset.py> --stages forge,finalize,metadata,render
  python3 tools/build_asset.py <asset.py> --stages render --views front,open

Stages (in order):
  geometry  Blender: build parts, unwrap, dump mesh data, bake AO
  clay      Blender: untextured review renders into build/ (geometry gate, optional)
  forge     venv:    compose albedo / ORM textures and publish decals
  finalize  Blender: master .blend, GLB export, reimport comparison
  metadata  local:   write metadata/assets/<category>/<asset>.json from the stage reports
  render    Blender: studio review renders from the reimported GLB
  sheet     venv:    thumbnail and contact sheet from the review renders
"""
import argparse
import importlib.util
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLENDER = "/opt/zek/blender/blender"
VENV_PYTHON = "/opt/zek/venv/bin/python"
DEFAULT_STAGES = ["geometry", "forge", "finalize", "metadata", "render", "sheet"]
LICENSE = {
    "id": "LicenseRef-ZODIAC-Proprietary",
    "summary": "Original work produced for the ZODIAC project. All rights reserved by the project owner.",
    "third_party_content": [],
}


def load_module(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(command):
    print("[build] $", " ".join(str(c) for c in command), flush=True)
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    interesting = [line for line in result.stdout.splitlines()
                   if line.startswith(("[zek]", "[forge]", "[sheet]")) or "Error" in line or "Traceback" in line
                   or line.lstrip().startswith("File \"")]
    print("\n".join(interesting))
    if result.returncode != 0:
        print(result.stdout[-3000:])
        sys.exit(f"[build] stage failed with exit code {result.returncode}")


def blender_stage(stage, asset_path, views=None):
    command = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1",
               "-P", "source/generators/run_stage.py", "--", stage, str(asset_path)]
    if views:
        command.append(views)
    run(command)


def to_asset_space(v):
    """Blender (Z up, front -Y) -> asset space (Y up, front +Z), the space of the GLB."""
    return [round(v[0], 5) + 0.0, round(v[2], 5) + 0.0, round(-v[1], 5) + 0.0]


def box_to_asset_space(lo, hi):
    a, b = to_asset_space(lo), to_asset_space(hi)
    return {"min": [min(p, q) for p, q in zip(a, b)], "max": [max(p, q) for p, q in zip(a, b)]}


def write_metadata(module, asset_path):
    spec = module.ASSET
    name, category = spec["name"], spec["category"]
    build = ROOT / "build" / name
    geometry = json.loads((build / "geometry_report.json").read_text())
    texture = json.loads((build / "texture_report.json").read_text())
    reimport = json.loads((build / "reimport_report.json").read_text())
    stats = reimport["reimported"]
    library = json.loads((ROOT / "source/materials/zek_materials.json").read_text())["materials"]

    parts = []
    for key, part in stats["parts"].items():
        parts.append({
            "name": key,
            "node": f"{name}__{key}",
            "pivot": to_asset_space(part["pivot"]),
            "triangles": part["triangles"],
            "bounds": box_to_asset_space(part["bounds_min"], part["bounds_max"]),
        })
    moving = [{
        "part": m["part"], "node": f"{name}__{m['part']}", "kind": m["kind"],
        "interaction_id": m["interaction_id"], "pivot": to_asset_space(m["pivot"]),
        "axis": to_asset_space(m["axis"]), "range_deg": list(m["range_deg"]), "rest_deg": m["rest_deg"],
        "note": m["note"],
    } for m in geometry["moving_parts"]]
    bounds = box_to_asset_space(stats["bounds_min"], stats["bounds_max"])
    collision = module.COLLISION
    interaction = module.INTERACTION
    footprint = collision["footprint"]

    render_dir = ROOT / "previews" / "studio" / name
    renders = sorted(str(p.relative_to(ROOT)) for p in render_dir.glob("*.jpg")) if render_dir.exists() else []
    thumbnail = ROOT / "previews" / "thumbnails" / f"{name}.png"
    metadata = {
        "schema": "zek.asset/1",
        "id": spec["id"],
        "name": name,
        "display_name": spec["display_name"],
        "package": spec["package"],
        "category": category,
        "subcategory": spec["subcategory"],
        "version": spec["version"],
        "description": spec["description"],
        "tags": spec["tags"],
        "coordinate_system": {
            "space": "asset", "unit": "metre", "up": "+Y", "front": "+Z", "right": "+X",
            "handedness": "right", "note": "Identical to the GLB. 1 unit = 1 Minecraft block.",
        },
        "origin": {"definition": module.PLACEMENT["anchor"], "position": [0.0, 0.0, 0.0]},
        "dimensions": {axis: round(bounds["max"][i] - bounds["min"][i], 4) for i, axis in enumerate("xyz")},
        "bounds": bounds,
        "geometry": {
            "triangles": stats["triangles"],
            "material_slots": 1,
            "parts": parts,
            "lods": [],
        },
        "materials": {
            "render_material": f"zek_{name}",
            "base_materials": [{"id": m, "display_name": library[m]["display_name"]} for m in module.MATERIALS],
        },
        "textures": {
            "albedo": {"path": texture["outputs"]["albedo"], "size": texture["texture_size"], "tier": "high",
                       "note": "Ambient occlusion and wear are baked in; this is the game-visible map."},
            "albedo_standard": {"path": texture["outputs"]["albedo_standard"],
                                "size": texture["standard_tier_size"], "tier": "standard",
                                "note": "Drop-in replacement with identical UVs."},
            "orm": {"path": texture["outputs"]["orm_optional"], "size": texture["texture_size"],
                    "optional": True, "channels": "R occlusion, G roughness, B metallic",
                    "note": "Only for PBR-capable renderers; not referenced by the GLB."},
            "texel_density": texture["texel_density"],
            "uv": {"islands": texture["uv_islands"], "min_island_gap_px": texture["min_island_gap_px"],
                   "overlapping_texels": texture["overlapping_texels"],
                   "coverage_percent": texture["coverage_percent"]},
            "decals_baked": texture["decals"],
        },
        "wear_state": spec["wear_state"],
        "variant_of": None,
        "variants": [],
        "collision": {
            "note": collision["note"],
            "boxes": [{"id": b["id"], **box_to_asset_space(b["min"], b["max"])} for b in collision["boxes"]],
            "footprint": {"min_xz": [footprint["min"][0], -footprint["max"][1]],
                          "max_xz": [footprint["max"][0], -footprint["min"][1]]},
        },
        "placement": module.PLACEMENT,
        "interaction": {
            "anchors": [{"id": a["id"], "position": to_asset_space(a["position"]),
                         "facing": to_asset_space(a["facing"]), "note": a["note"]} for a in interaction["anchors"]],
            "volumes": [{"id": v["id"], **box_to_asset_space(v["min"], v["max"])} for v in interaction["volumes"]],
        },
        "moving_parts": moving,
        "poses": module.POSES,
        "files": {
            "generator": str(Path(asset_path).resolve().relative_to(ROOT)),
            "source_blend": reimport["source_blend"],
            "glb": reimport["export"],
            "thumbnail": str(thumbnail.relative_to(ROOT)) if thumbnail.exists() else None,
            "renders": renders,
        },
        "minecraft": {
            "block_model_json": "not_provided",
            "renderer": "custom mesh renderer required (see docs/INTEGRATION-GUIDE.md)",
            "in_game_verified": False,
        },
        "license": LICENSE,
        "provenance": {
            "author": "ZEK asset studio (autonomous production)",
            "method": "Procedural generator authored for this asset; textures composed by the ZEK texture forge.",
            "tools": [f"Blender {reimport['blender_version']}", "NumPy", "SciPy", "Pillow"],
            "created": date.today().isoformat(),
        },
        "known_limitations": getattr(module, "KNOWN_LIMITATIONS", []),
        "validation": {
            "geometry_checks": geometry["geometry_checks"],
            "reimport": reimport["comparison"],
        },
    }
    out = ROOT / "metadata" / "assets" / category / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"[build] wrote {out.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("asset")
    parser.add_argument("--stages", default=",".join(DEFAULT_STAGES))
    parser.add_argument("--views", default=None)
    args = parser.parse_args()
    asset_path = Path(args.asset)
    module = load_module(asset_path)
    for stage in args.stages.split(","):
        if stage in ("geometry", "finalize"):
            blender_stage(stage, asset_path)
        elif stage in ("clay", "render"):
            blender_stage(stage, asset_path, args.views)
        elif stage == "forge":
            run([VENV_PYTHON, "-W", "ignore::DeprecationWarning", "tools/texturing/forge.py", str(asset_path)])
        elif stage == "metadata":
            write_metadata(module, asset_path)
        elif stage == "sheet":
            run([VENV_PYTHON, "tools/make_contact_sheet.py", str(asset_path)])
            write_metadata(module, asset_path)
        else:
            sys.exit(f"unknown stage {stage}")


if __name__ == "__main__":
    main()
