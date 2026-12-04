# ZEK Documentation

| Document | Read it when you want to |
|---|---|
| [DEVELOPMENT-STATE.md](DEVELOPMENT-STATE.md) | Know where production stands and what to do next |
| [ART-DIRECTION.md](ART-DIRECTION.md) | Understand the visual language, palette and wear logic |
| [ASSET-STANDARDS.md](ASSET-STANDARDS.md) | Check units, pivots, topology, UV, texture and status rules |
| [ASSET-CATALOG.md](ASSET-CATALOG.md) | Browse assets with thumbnails (generated) |
| [INTEGRATION-GUIDE.md](INTEGRATION-GUIDE.md) | Load ZEK assets in ZODIAC; renderer specification |
| [MAP-DEVELOPER-GUIDE.md](MAP-DEVELOPER-GUIDE.md) | Place assets in a map |
| [VALIDATION-REPORT.md](VALIDATION-REPORT.md) | See the latest automated check results (generated) |
| [PRODUCTION-ROADMAP.md](PRODUCTION-ROADMAP.md) | See phases, gates and the pilot list |
| [LICENSE-REGISTRY.md](LICENSE-REGISTRY.md) | Check licensing, provenance and originality |
| [KNOWN-ISSUES.md](KNOWN-ISSUES.md) | See limitations before relying on something |
| [CHANGELOG.md](CHANGELOG.md) | See what changed |

## Pipeline in one paragraph

A generator (`source/generators/assets/<category>/<asset>.py`) builds the asset from
hard-surface primitives inside headless Blender, unwraps it and bakes ambient occlusion.
It dumps every triangle with its UVs, position, normal, semantic material and sharp edges.
The texture forge (`tools/texturing/forge.py`) rasterises that into per-texel maps and
composes the albedo from the material library, authored decals and cause-driven wear.
Blender then writes the master `.blend`, exports the GLB, reimports it and compares bounds,
pivots and triangle counts. Review renders are made from the reimported GLB. The validator
cross-checks the GLB with trimesh and the Khronos validator and regenerates `manifest.json`.

## Directory notes

The directive's suggested `assets/<category>/` folder is not used: per-asset files are
grouped by type (`source/`, `exports/`, `textures/`, `metadata/`, `previews/`) so nothing
is stored twice. Collision data lives inside each asset record rather than in a separate
`metadata/collision/` tree, for the same reason. `build/` is a disposable cache and is not
committed.
