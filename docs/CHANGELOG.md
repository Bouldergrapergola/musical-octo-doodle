# ZEK Changelog

## 0.1.0 (2026-12-04) flagship quality gate

Added

* Production toolchain: reproducible setup, pipeline smoke test, pipeline driver.
* `zek` Blender generator library: hard-surface primitives, carving, sweeps, pressed panels,
  unwrap and packing, mesh-data dump, AO bake, master `.blend` and GLB export with reimport
  comparison, neutral review studio.
* Texture forge: per-texel position, normal, material, edge-distance and AO maps; painted
  metal, bare metal and rubber recipes; projected decals; authored streaks, scratches and
  grime; island padding; two texture tiers and optional ORM.
* Base material library with 7 materials and 4 wear-state presets.
* Decal toolkit and 7 original decal sheets.
* `zek:crate_steel_01` 1.0.0, Steel Equipment Crate 01, with master `.blend`, GLB, textures,
  metadata, 9 review renders, thumbnail and contact sheet.
* Asset and placement JSON Schemas, an example placement file, library validator, manifest
  and catalog generators.
* Documentation set under `docs/`.

Not included

* Minecraft-format models, a resource pack, in-game verification, LODs, variants,
  composite kits. See `docs/KNOWN-ISSUES.md`.
