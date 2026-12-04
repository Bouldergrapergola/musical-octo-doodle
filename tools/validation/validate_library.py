#!/usr/bin/env python3
"""Validate the whole ZEK library and regenerate manifest.json and docs/VALIDATION-REPORT.md.

  /opt/zek/venv/bin/python tools/validation/validate_library.py

Checks are independent of Blender: the GLB is parsed with trimesh and the Khronos
glTF-Validator, so they cross-check the Blender reimport recorded in each asset's metadata.
Nothing here judges how an asset looks; visual acceptance lives in metadata/reviews.
Exit code is non-zero when any check fails.
"""
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import trimesh
from jsonschema import Draft202012Validator
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
LIBRARY_VERSION = "0.1.0"
STATUS_CHAIN = ["PLANNED", "GEOMETRY_CREATED", "MATERIALS_COMPLETE", "UV_COMPLETE", "TEXTURES_COMPLETE",
                "EXPORTED", "STRUCTURALLY_VALIDATED", "VISUALLY_REVIEWED"]
TRIANGLE_BUDGETS = {"small_prop": 600, "standard_prop": 1500, "detailed_prop": 4000,
                    "large_machinery": 8000, "vehicle": 12000}
MIN_ISLAND_GAP_PX = 8.0
BOUNDS_TOLERANCE = 1e-3


class Checks:
    def __init__(self):
        self.rows = []

    def add(self, name, passed, detail=""):
        self.rows.append({"check": name, "passed": bool(passed), "detail": str(detail)})
        return bool(passed)

    @property
    def passed(self):
        return all(r["passed"] for r in self.rows)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text())


def gltf_validator(path):
    env = dict(os.environ, NODE_PATH="/opt/zek/node/node_modules")
    result = subprocess.run(["node", str(ROOT / "tools/validation/gltf_validate.js"), str(path)],
                            capture_output=True, text=True, env=env)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"errors": 1, "fatal": (result.stdout + result.stderr)[-400:]}


def glb_statistics(path):
    """Assembled world-space statistics of a GLB, read without Blender."""
    scene = trimesh.load(path, process=False)
    points, triangles, has_uv, images, nodes = [], 0, True, set(), {}
    for node_name in scene.graph.nodes_geometry:
        transform, geometry_name = scene.graph[node_name]
        mesh = scene.geometry[geometry_name]
        points.append(trimesh.transformations.transform_points(mesh.vertices, transform))
        triangles += len(mesh.faces)
        uv = getattr(mesh.visual, "uv", None)
        has_uv &= uv is not None and len(uv) == len(mesh.vertices)
        material = getattr(mesh.visual, "material", None)
        image = getattr(material, "baseColorTexture", None)
        if image is not None:
            images.add(image.size)
    for node_name in scene.graph.nodes:
        nodes[node_name] = scene.graph[node_name][0][:3, 3].tolist()
    points = np.vstack(points)
    return {"bounds_min": points.min(0), "bounds_max": points.max(0), "triangles": triangles,
            "finite": bool(np.isfinite(points).all()), "has_uv": bool(has_uv),
            "image_sizes": sorted(images), "nodes": nodes,
            "materials": len({id(g.visual.material) for g in scene.geometry.values()})}


def validate_asset(path, schema, known_ids):
    checks = Checks()
    meta = load_json(path)
    errors = sorted(Draft202012Validator(schema).iter_errors(meta), key=lambda e: list(e.path))
    checks.add("metadata matches schemas/asset.schema.json", not errors,
               "; ".join(f"{'/'.join(map(str, e.path))}: {e.message}" for e in errors[:5]))
    checks.add("identifier matches file name", meta["id"] == f"zek:{path.stem}" and meta["name"] == path.stem, meta["id"])
    checks.add("category matches directory", meta["category"] == path.parent.name, path.parent.name)

    files = meta["files"]
    for label in ("generator", "source_blend", "glb", "thumbnail"):
        target = files.get(label)
        checks.add(f"file exists: {label}", bool(target) and (ROOT / target).is_file(), target)
    checks.add("review renders exist", len(files["renders"]) >= 7 and all((ROOT / r).is_file() for r in files["renders"]),
               f"{len(files['renders'])} renders")
    for render in files["renders"]:
        with Image.open(ROOT / render) as image:
            if min(image.size) < 1024:
                checks.add(f"render resolution {Path(render).name}", False, image.size)

    for key, texture in meta["textures"].items():
        if not isinstance(texture, dict) or "path" not in texture:
            continue
        target = ROOT / texture["path"]
        if not checks.add(f"texture exists: {key}", target.is_file(), texture["path"]):
            continue
        with Image.open(target) as image:
            size_ok = image.size == (texture["size"], texture["size"]) and (texture["size"] & (texture["size"] - 1)) == 0
            checks.add(f"texture dimensions: {key}", size_ok and image.size[0] <= 2048, f"{image.size} {image.mode}")
    uv = meta["textures"]["uv"]
    checks.add("no overlapping UV texels", uv["overlapping_texels"] == 0, uv["overlapping_texels"])
    checks.add(f"UV island gap >= {MIN_ISLAND_GAP_PX:g} px", (uv["min_island_gap_px"] or 0) >= MIN_ISLAND_GAP_PX, uv["min_island_gap_px"])
    density = meta["textures"]["texel_density"]["exterior"]
    spread = density["p95"] / density["p05"]
    checks.add("texel density consistent (p95/p05 <= 1.25)", spread <= 1.25, f"{density} ratio {spread:.3f}")
    checks.add("standard tier density >= 128 texels/m", density["median"] / 2 >= 128, f"{density['median'] / 2:.1f}")

    glb = ROOT / files["glb"]
    stats = None
    if glb.is_file():
        stats = glb_statistics(glb)
        checks.add("GLB vertices finite", stats["finite"])
        checks.add("GLB has UVs on every mesh", stats["has_uv"])
        drift = max(np.abs(stats["bounds_min"] - np.array(meta["bounds"]["min"])).max(),
                    np.abs(stats["bounds_max"] - np.array(meta["bounds"]["max"])).max())
        checks.add("GLB bounds match metadata (trimesh)", drift <= BOUNDS_TOLERANCE, f"drift {drift:.2e} m")
        checks.add("GLB triangle count matches metadata", stats["triangles"] == meta["geometry"]["triangles"],
                   f"{stats['triangles']} vs {meta['geometry']['triangles']}")
        checks.add("GLB material count matches metadata", stats["materials"] == meta["geometry"]["material_slots"], stats["materials"])
        checks.add("GLB embeds the high-tier albedo", stats["image_sizes"] == [(meta["textures"]["albedo"]["size"],) * 2], stats["image_sizes"])
        worst = 0.0
        missing = []
        for part in meta["geometry"]["parts"]:
            if part["node"] not in stats["nodes"]:
                missing.append(part["node"])
                continue
            worst = max(worst, float(np.abs(np.array(stats["nodes"][part["node"]]) - np.array(part["pivot"])).max()))
        checks.add("GLB part nodes and pivots match metadata", not missing and worst <= BOUNDS_TOLERANCE,
                   f"missing {missing}, pivot drift {worst:.2e} m")
        report = gltf_validator(glb)
        checks.add("Khronos glTF-Validator: 0 errors", report.get("errors", 1) == 0,
                   f"errors {report.get('errors')} warnings {report.get('warnings')} infos {report.get('infos')} "
                   + "; ".join(sorted({m['code'] for m in report.get('messages', [])})))
        budget = TRIANGLE_BUDGETS["detailed_prop"]
        checks.add(f"triangle budget (detailed prop <= {budget})", stats["triangles"] <= budget, stats["triangles"])

    geometry = meta["validation"]["geometry_checks"]
    for defect in ("loose_vertices", "loose_edges", "non_manifold_edges", "zero_area_faces", "duplicate_faces"):
        total = sum(part[defect] for part in geometry.values())
        checks.add(f"geometry: no {defect.replace('_', ' ')}", total == 0, total)
    checks.add("Blender reimport comparison passed", meta["validation"]["reimport"]["passed"],
               f"bounds drift {meta['validation']['reimport']['assembled_bounds_drift_m']:.1e} m, "
               f"pivot drift {meta['validation']['reimport']['max_pivot_drift_m']:.1e} m")

    bounds_min, bounds_max = np.array(meta["bounds"]["min"]), np.array(meta["bounds"]["max"])
    for box in meta["collision"]["boxes"]:
        inside = (np.array(box["min"]) >= bounds_min - 1e-3).all() and (np.array(box["max"]) <= bounds_max + 1e-3).all()
        checks.add(f"collision box '{box['id']}' lies inside the render bounds", inside, f"{box['min']} {box['max']}")
    checks.add("placement pivot on the ground plane", abs(bounds_min[1]) <= 1e-3, f"min y {bounds_min[1]:.4f}")
    interaction_ids = [a["id"] for a in meta["interaction"]["anchors"]] + [m["interaction_id"] for m in meta["moving_parts"]]
    part_names = {p["name"] for p in meta["geometry"]["parts"]}
    checks.add("moving parts reference existing parts", all(m["part"] in part_names for m in meta["moving_parts"]))
    checks.add("interaction ids are non-empty", all(interaction_ids))
    for pose, values in meta.get("poses", {}).items():
        checks.add(f"pose '{pose}' references moving parts", set(values) <= {m["part"] for m in meta["moving_parts"]})
    checks.add("variant relationships resolve",
               all(v in known_ids for v in meta["variants"]) and (meta["variant_of"] is None or meta["variant_of"] in known_ids))
    checks.add("license metadata present", bool(meta["license"]["id"]) and isinstance(meta["license"]["third_party_content"], list),
               meta["license"]["id"])
    return meta, checks, stats


def derive_status(meta, checks, review):
    reached = STATUS_CHAIN[:6]
    if checks.passed:
        reached.append("STRUCTURALLY_VALIDATED")
        if review and review.get("verdict") == "PASS":
            reached.append("VISUALLY_REVIEWED")
    status = reached[-1]
    owner = (review or {}).get("owner_acceptance", {})
    if status == "VISUALLY_REVIEWED" and owner.get("accepted") is True:
        status = "OWNER_ACCEPTED"
    return status, owner.get("status", "PENDING")


def validate_placements(known_versions, report):
    schema = load_json(ROOT / "schemas/placement.schema.json")
    directory = ROOT / "metadata" / "placement"
    for path in sorted(directory.glob("*.json")) if directory.exists() else []:
        checks = Checks()
        data = load_json(path)
        errors = list(Draft202012Validator(schema).iter_errors(data))
        checks.add("matches schemas/placement.schema.json", not errors, "; ".join(e.message for e in errors[:3]))
        unknown = [p["asset"] for p in data.get("placements", []) if p["asset"] not in known_versions]
        checks.add("asset references resolve", not unknown, unknown)
        stale = [p["asset"] for p in data.get("placements", [])
                 if p["asset"] in known_versions and p["asset_version"] != known_versions[p["asset"]]]
        checks.add("asset versions are current", not stale, stale)
        report["placements"][str(path.relative_to(ROOT))] = checks.rows


def main():
    schema = load_json(ROOT / "schemas/asset.schema.json")
    paths = sorted((ROOT / "metadata" / "assets").glob("*/*.json"))
    ids = [load_json(p)["id"] for p in paths]
    library = load_json(ROOT / "source/materials/zek_materials.json")
    report = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "library": [], "assets": {}, "placements": {}}

    lib = Checks()
    lib.add("asset identifiers are unique", len(ids) == len(set(ids)), f"{len(ids)} assets")
    lib.add("material library kinds are known", all(m["kind"] in ("painted_metal", "bare_metal", "rubber")
                                                    for m in library["materials"].values()), f"{len(library['materials'])} materials")
    decal_files = sorted((ROOT / "textures" / "decals").glob("*.png"))
    lib.add("decal textures are RGBA", all(Image.open(p).mode == "RGBA" for p in decal_files), f"{len(decal_files)} decals")
    report["library"] = lib.rows

    manifest_assets, all_passed = [], lib.passed
    for path in paths:
        meta, checks, _ = validate_asset(path, schema, set(ids))
        review_path = ROOT / "metadata" / "reviews" / f"{meta['name']}.json"
        review = load_json(review_path) if review_path.is_file() else None
        status, owner = derive_status(meta, checks, review)
        all_passed &= checks.passed
        report["assets"][meta["id"]] = {"status": status, "owner_acceptance": owner, "checks": checks.rows,
                                        "review": str(review_path.relative_to(ROOT)) if review else None}
        hashed = [meta["files"]["glb"], meta["files"]["source_blend"], meta["textures"]["albedo"]["path"]]
        manifest_assets.append({
            "id": meta["id"], "version": meta["version"], "display_name": meta["display_name"],
            "package": meta["package"], "category": meta["category"], "subcategory": meta["subcategory"],
            "status": status, "owner_acceptance": owner,
            "minecraft_format_validated": False, "in_game_verified": False,
            "variant_of": meta["variant_of"], "wear_state": meta.get("wear_state"),
            "triangles": meta["geometry"]["triangles"], "dimensions": meta["dimensions"],
            "metadata": str(path.relative_to(ROOT)), "glb": meta["files"]["glb"],
            "thumbnail": meta["files"]["thumbnail"],
            "sha256": {f: sha256(ROOT / f) for f in hashed if (ROOT / f).is_file()},
        })
    validate_placements({a["id"]: a["version"] for a in manifest_assets}, report)
    all_passed &= all(row["passed"] for rows in report["placements"].values() for row in rows)

    manifest = {
        "schema": "zek.manifest/1",
        "library": "ZODIAC ENVIRONMENT KIT",
        "abbreviation": "ZEK",
        "library_version": LIBRARY_VERSION,
        "target": "Minecraft Java Edition 1.21.1 + Fabric",
        "units": "1 unit = 1 metre = 1 block; asset space +Y up, +Z front",
        "counts": {
            "base_assets": sum(1 for a in manifest_assets if a["variant_of"] is None),
            "variants": sum(1 for a in manifest_assets if a["variant_of"] is not None),
            "base_materials": len(library["materials"]),
            "decals": len(decal_files),
            "composite_kits": 0,
        },
        "assets": manifest_assets,
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    write_report(report, manifest, all_passed)
    failed = [(asset, row) for asset, entry in report["assets"].items() for row in entry["checks"] if not row["passed"]]
    print(f"[validate] {len(paths)} asset(s), {'ALL CHECKS PASSED' if all_passed else 'FAILURES PRESENT'}")
    for asset, row in failed:
        print(f"[validate] FAIL {asset}: {row['check']} ({row['detail']})")
    for asset in manifest_assets:
        print(f"[validate] {asset['id']} status={asset['status']} owner_acceptance={asset['owner_acceptance']}")
    sys.exit(0 if all_passed else 1)


def write_report(report, manifest, all_passed):
    lines = [
        "# ZEK Validation Report", "",
        f"Generated by `tools/validation/validate_library.py` on {report['generated']}. Do not edit by hand.", "",
        f"Overall result: **{'PASS' if all_passed else 'FAIL'}** "
        f"({manifest['counts']['base_assets']} base asset(s), {manifest['counts']['variants']} variant(s)).", "",
        "These checks are structural. They do not judge appearance: visual acceptance is recorded in",
        "`metadata/reviews/` and owner acceptance is never inferred. No asset has been validated in the",
        "Minecraft block-model format or verified in game.", "",
        "## Library checks", "", "| Check | Result | Detail |", "|---|---|---|",
    ]
    lines += [f"| {r['check']} | {'PASS' if r['passed'] else 'FAIL'} | {r['detail']} |" for r in report["library"]]
    for asset_id, entry in report["assets"].items():
        lines += ["", f"## {asset_id}", "",
                  f"Status: **{entry['status']}**. Owner acceptance: **{entry['owner_acceptance']}**. "
                  f"Visual review record: `{entry['review']}`.", "",
                  "| Check | Result | Detail |", "|---|---|---|"]
        lines += [f"| {r['check']} | {'PASS' if r['passed'] else 'FAIL'} | {r['detail'].replace('|', '/')} |" for r in entry["checks"]]
    if report["placements"]:
        lines += ["", "## Placement files", ""]
        for name, rows in report["placements"].items():
            lines += [f"### `{name}`", "", "| Check | Result | Detail |", "|---|---|---|"]
            lines += [f"| {r['check']} | {'PASS' if r['passed'] else 'FAIL'} | {r['detail']} |" for r in rows]
            lines.append("")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "VALIDATION-REPORT.md").write_text("\n".join(lines).rstrip() + "\n")


if __name__ == "__main__":
    main()
