# ZEK Integration Guide

How ZODIAC consumes the library. ZEK ships data and a renderer specification; it does not
modify the ZODIAC repository and nothing here has been run inside ZODIAC or Minecraft yet.

## Delivery layers

| Layer | Content | Location | State |
|---|---|---|---|
| A, master source | Generator + editable `.blend` | `source/` | available |
| B, portable mesh | GLB with embedded albedo, separate nodes for moving parts | `exports/glb/` | available, validated |
| C, Minecraft format | Block model JSON, blockstates, resource pack | not yet produced | planned for the pilot |

Minecraft does not render GLB natively. Layer B needs the custom renderer described below.
Layer C will only be offered for assets that survive conversion to cuboid elements without
losing their look. The flagship crate is mostly axis-aligned, so a cuboid version is
feasible, but it would drop chamfers, the round handle bars and hex bolts; it has not been
built and is not claimed.

## Coordinates

Asset space equals GLB space and maps one to one onto block space: +X east, +Y up, +Z south,
1 unit = 1 block. The placement pivot is the GLB origin. A placement applies yaw about +Y,
then pitch about +X, then roll about +Z, then translation.

## Renderer specification for Layer B (Fabric 1.21.1)

Requirements for a ZODIAC-side mesh renderer. This is a specification, not tested code.

1. **Loading.** Read the GLB at resource reload. Each node `<asset>__<part>` is one mesh
   with POSITION, NORMAL and TEXCOORD_0, indexed triangles, and one material.
2. **Texture.** Register the albedo PNG from `textures/assets/` as a sprite and remap
   `TEXCOORD_0` into the sprite rectangle. glTF V runs top-down. The GLB sampler requests
   nearest magnification, which matches the block atlas. Islands are padded for mip levels
   0 to 3; clamp the mip level to 3 for 1024 px sprites or load them in a dedicated atlas.
3. **Static parts.** Emit through the Fabric Rendering API (`QuadEmitter`) from a custom
   `BakedModel` registered with a `ModelLoadingPlugin`. Triangles are submitted as quads
   with a repeated vertex. Use the supplied normals; enable diffuse shading and disable
   vanilla per-vertex AO, because occlusion is already in the albedo.
4. **Moving parts.** Parts listed under `moving_parts` rotate about `pivot` around `axis`
   within `range_deg`. Render them from a block entity renderer or as separate models so
   the game can animate them. Rest pose is 0 degrees.
5. **Culling.** Materials are single-sided. Keep back-face culling on.
6. **Lighting.** Albedo only, lit by the world lightmap. The optional ORM map is for
   shader-pack style pipelines and can be ignored.
7. **Collision.** Build the `VoxelShape` from `collision.boxes` (asset space, metres),
   rotated by the placement yaw in 90 degree steps or approximated for free yaw.
8. **Interaction.** Bind `interaction.anchors`, `interaction.volumes` and the
   `interaction_id` of each moving part to game systems. Ids are stable across versions.
9. **Tiers.** `albedo_standard` is a drop-in replacement for `albedo` with identical UVs.

## Toolchain facts measured in the production sandbox

* A minimal Fabric mod for Minecraft 1.21.1 built successfully with JDK 21, Gradle 8.12 and
  fabric-loom 1.10.5 (Fabric Loader 0.20.1, Fabric API 0.116.18+1.21.1) in 1 min 46 s.
* The sandbox has no GPU. Launching a client was not attempted, so nothing is in-game
  verified. A software-GL client run under Xvfb is possible in principle but unproven here.
* No off-the-shelf resource pack validator was confirmed; ZEK will validate Layer C packs
  with its own JSON and path checker.

## Metadata you need

`manifest.json` lists every asset with status, version and hashes.
`metadata/assets/<category>/<asset>.json` follows `schemas/asset.schema.json` and carries
dimensions, bounds, parts and pivots, collision, placement rules, interaction data, moving
parts, poses, texture tiers and file paths.
