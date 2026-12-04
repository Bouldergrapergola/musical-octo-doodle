# ZEK Asset Standards

Technical rules every asset follows. The flagship crate is the worked example.

## Units, axes, pivots

| Topic | Rule |
|---|---|
| Unit | 1 Blender unit = 1 metre = 1 Minecraft block. Unit scale 1.0, no object scaling. |
| Source axes (Blender) | Z up, asset front faces -Y, right is +X. |
| Asset space (GLB, metadata) | +Y up, front +Z, right +X. Blender `(x, y, z)` becomes `(x, z, -y)`. |
| Minecraft | Asset space maps directly to block space: +X east, +Y up, +Z south. Yaw 0 faces south. |
| Placement pivot | Floor props: ground-level centre of the footprint. Wall props: centre of the mounting face. |
| Moving parts | Separate object and GLB node whose origin is the physical pivot (hinge axis, slide origin). |
| Transforms | Parts carry translation only. Rotation and scale are identity in the rest pose. |
| Bounds | Axis-aligned, assembled rest pose, all parts, in asset space. |
| Rotation | Placement yaw about +Y, then pitch about +X, then roll about +Z. |

Grid: architecture snaps to 1 m in plan and 0.5 m in height (to be finalised with the first
wall modules in the pilot). Props are free-placed; their metadata states grid fit.

## Geometry

* Assembled, believable construction. Separate objects are fine; unintended gaps are not.
* Hardware mounted on a surface omits its hidden back face. Solids that wrap a shell are
  carved against it, so there is no internal geometry.
* Faces wind outward. Review renders cull back faces, so an inverted face shows as a hole.
* No loose vertices or edges, zero-area faces, duplicate faces or non-manifold edges.
  Open edges are expected where hardware meets a surface.
* Triangle budgets: small props <= 600, standard <= 1,500, detailed <= 4,000, large
  machinery <= 8,000, vehicles <= 12,000. Use the lowest count that keeps the silhouette.
* Flat shading by default; round bars and barrels are smooth with sharp cap edges.

## UVs and textures

* One UV set, no overlaps, all islands inside 0..1, rotated in 90 degree steps only.
* Island gap of at least 8 px at the high tier (4 px at the standard tier). This is sized
  for block-atlas mipmapping; islands are padded with their own edge colour.
* Uniform texel density per asset (p95/p05 <= 1.25). Rarely seen faces such as interiors
  may use half density when declared in the generator.
* Two tiers from the same UVs:
  * **standard**: smallest power-of-two atlas giving at least 128 texels per metre;
  * **high**: twice that. The flagship is 512 px (142 tx/m) and 1024 px (283 tx/m).
* Albedo is the game-visible map and includes baked AO and wear. sRGB, 8-bit, no alpha
  unless the asset needs cut-outs.
* ORM (R occlusion, G roughness, B metallic) is optional and never required by the GLB.
* One material slot per asset wherever possible. Shared atlases for families of small props.
* Maximum 1024 px for props, 2048 px for shared atlases. No 4K textures.

## Materials and wear

Base materials live in `source/materials/zek_materials.json`. Each face stores a semantic
material index (`zek_material` face attribute in the master `.blend`), and the texture forge
turns those into the baked atlas. Wear amounts are scaled by the asset's wear state, which
is how `clean`, `used`, `weathered` and `damaged` variants are produced without new geometry.

## Collision and interaction

* Collision is a short list of axis-aligned boxes in asset space, never the render mesh.
* Small protrusions (handles, latches) are left non-collidable and listed as such.
* Interaction anchors, interaction volumes and moving parts carry stable `interaction_id`s.
  ZEK only describes them; ZODIAC implements behaviour.

## Naming and versions

* Identifier `zek:<noun>_<qualifier>_<nn>`, lowercase, stable once published.
* GLB nodes: `<name>` (root), `<name>__<part>` (parts).
* Semantic versions: patch for texture fixes, minor for compatible geometry changes,
  major when footprint, pivot or interaction ids change.
* Variants are separate ids with `variant_of` set, and are counted as variants, not base assets.

## Status ladder

`PLANNED`, `GEOMETRY_CREATED`, `MATERIALS_COMPLETE`, `UV_COMPLETE`, `TEXTURES_COMPLETE`,
`EXPORTED`, `STRUCTURALLY_VALIDATED`, `VISUALLY_REVIEWED`, `MINECRAFT_FORMAT_VALIDATED`,
`IN_GAME_VERIFIED`, `OWNER_ACCEPTED`, plus `REJECTED` and `BLOCKED`.

The validator derives the status. `STRUCTURALLY_VALIDATED` needs every automated check to
pass. `VISUALLY_REVIEWED` additionally needs a `PASS` record in `metadata/reviews/` written
after looking at the rendered pixels. `OWNER_ACCEPTED` is set only from an explicit owner
decision recorded in that file.

## Required evidence per base asset

Review renders at 1024 px from the reimported GLB: front, side, three-quarter, rear
three-quarter, top, material close-up, a contextual scale view with a 1.8 m figure on a 1 m
checker, and a Minecraft-shading approximation. Assets with moving parts add an open pose.
