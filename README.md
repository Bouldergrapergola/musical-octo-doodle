# ZODIAC ENVIRONMENT KIT (ZEK)

Shared environment asset library for ZODIAC, a hardcore extraction shooter built on
Minecraft Java Edition 1.21.1 + Fabric. Original, game-ready industrial assets with editable
sources, portable meshes, baked textures and integration metadata.

**Current milestone: flagship quality gate.** One asset, `zek:crate_steel_01`, is complete and
waiting for owner visual acceptance. Mass production has not started and will not start until
that gate is passed.

![zek:crate_steel_01](previews/contact_sheets/crate_steel_01.jpg)

## Where things are

| Path | Purpose |
|---|---|
| `docs/` | Standards, guides, state, validation report. Start with `docs/DEVELOPMENT-STATE.md`. |
| `manifest.json` | Machine-readable index of every asset with status and file hashes (generated). |
| `metadata/assets/` | One metadata record per asset: dimensions, collision, pivots, interaction, files. |
| `metadata/reviews/` | Visual review records, including owner acceptance. |
| `metadata/placement/` | Example placement files in the neutral `zek.placement/1` format. |
| `schemas/` | JSON Schemas for asset metadata and placement files. |
| `source/generators/` | Asset generators and the `zek` Blender library (authoritative source). |
| `source/blender/` | Editable master `.blend` files (Layer A). |
| `source/materials/` | Base material library and wear-state presets. |
| `exports/glb/` | Portable meshes with embedded albedo (Layer B). |
| `textures/assets/`, `textures/decals/` | Game-ready albedo maps, optional ORM maps, decal sheets. |
| `previews/` | Review renders, thumbnails and contact sheets rendered from the exported GLB. |
| `tools/` | Environment setup, pipeline driver, texture forge, validators. |

## Rebuild from scratch

```
python3 tools/setup_env.py                                   # Blender 4.5 LTS, venv, glTF-Validator into /opt/zek
python3 tools/build_asset.py source/generators/assets/logistics/crate_steel_01.py
/opt/zek/venv/bin/python tools/validation/validate_library.py
```

Licence: original work, all rights reserved by the ZODIAC project owner. See
`docs/LICENSE-REGISTRY.md`.
