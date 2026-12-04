# ZEK Development State

Last updated: 2026-12-04. Read this first when resuming production.

## Current milestone

**Phase 1a: flagship quality gate. Waiting for owner visual acceptance of
`zek:crate_steel_01`.** No further assets may be produced until the owner accepts it. This
checkpoint overrides autonomous continuation.

Approved visual standard: none yet. It becomes `zek:crate_steel_01` on acceptance.

## What exists

| Item | Count | Notes |
|---|---|---|
| Base assets | 1 | `zek:crate_steel_01`, status `VISUALLY_REVIEWED`, owner acceptance pending |
| Variants | 0 | Wear-state presets exist in the material library; no variant published |
| Rejected assets | 0 | |
| Base materials | 7 | 3 painted steels, 3 bare metals, rubber |
| Decal sheets | 7 | Stencils, warning label, data plate, inventory tag |
| Composite kits | 0 | |
| Minecraft-format assets | 0 | Layer C not started |
| In-game verified assets | 0 | No client run possible so far |

## Tooling (verified in this sandbox)

* Ubuntu 24.04, 2 vCPU, 8 GB RAM, no GPU. Network access available.
* Blender 4.5.17 LTS headless in `/opt/zek/blender`: bmesh geometry, UV unwrap and packing,
  Cycles CPU AO bake and rendering with OpenImageDenoise, GLB export and import.
* Python venv in `/opt/zek/venv`: NumPy, SciPy, Pillow, trimesh, jsonschema.
* Khronos glTF-Validator (Node) in `/opt/zek/node`.
* Git and `gh` are available. Blockbench is not installed and is not needed.
* Fabric toolchain probe: a minimal Minecraft 1.21.1 Fabric mod built with JDK 21, Gradle 8.12
  and fabric-loom 1.10.5. No client was launched. The probe project lived in `/tmp` and is
  not part of this repository.
* The probe installed `openjdk-21-jdk-headless` with apt, which made Java 21 the system
  default in this sandbox (Java 17 is still installed). JDK 21 and Gradle are not installed by
  `tools/setup_env.py`; add them there when the first Fabric showcase or Layer C work starts.
* For an in-game check, `xvfb` and Mesa (`libgl1-mesa-dri`) are available from apt but were
  not installed, and a client run with a development session was not tried.
* `python3 tools/setup_env.py` reinstalls Blender, the venv and the validator. `tools/validation/pipeline_smoke_test.py`
  proves create, material, UV, bake, render, export and reimport in one run.

## Selected pipeline

`python3 tools/build_asset.py <generator.py>` runs: `geometry` (Blender) then `forge`
(texture forge) then `finalize` (master `.blend`, GLB, reimport comparison) then `metadata`
then `render` (review renders from the reimported GLB) then `sheet` (thumbnail, contact
sheet). `clay` is an optional untextured geometry gate. Then run
`tools/validation/validate_library.py` and `tools/make_catalog.py`.

Use `ZEK_DRAFT=1` for 640 px iteration renders. Full review renders take about 2 minutes
per view; run them in batches with `--stages render --views a,b,c`.

## Flagship summary

* 0.99 x 0.557 x 0.62 m, 2,110 triangles, 6 parts (body, lid, 2 latches, 2 handles), 1 material.
* 1024 px albedo at 283 texels/m, 512 px standard tier, optional ORM.
* Lid, latches and handles have real pivots; `open` pose verified in a render driven from
  the published metadata.
* Reimport drift 0.0 m for bounds and pivots. See `docs/VALIDATION-REPORT.md`.
* Four review iterations are recorded in `metadata/reviews/crate_steel_01.json`.

## Blockers

1. Owner acceptance of the flagship crate (mandatory gate).
2. In-game verification needs either the ZODIAC renderer or a showcase mod plus a way to run
   a client; the sandbox has no GPU.
3. The ZODIAC map schema is not available, so placement data stays in the neutral format.

## Next actions after acceptance

1. Record the decision in `metadata/reviews/crate_steel_01.json` (`owner_acceptance`).
2. Produce the pilot collection listed in `docs/PRODUCTION-ROADMAP.md`, starting with the
   assets that force new pipeline features: modular wall (tiling materials, grid), barrel
   (curved forms), pipe set (connection standard), utility van (large curved body).
3. Build the first Layer C conversion and resource pack for a cuboid-friendly asset.
4. Generate `clean`, `used` and `damaged` variants of the crate to prove the variant path.
5. Assemble the pilot showcase scene.

If the owner requests changes instead, edit the generator or the material library, rerun
the pipeline, and add a new iteration to the review record.
