# ZEK Known Issues and Limitations

## Library

| Issue | Impact | Plan |
|---|---|---|
| Only one asset exists | The library cannot dress a map yet | Blocked on owner acceptance of the flagship, then pilot |
| No Minecraft-format (Layer C) assets or resource pack | Nothing loads in vanilla Minecraft | Pilot task; cuboid conversion only where the look survives |
| Nothing verified in game | Scale, lighting and atlas behaviour are untested in Minecraft | Needs the ZODIAC renderer or a showcase mod; sandbox has no GPU |
| Renderer for GLB assets is a specification only | ZODIAC must implement it | See `docs/INTEGRATION-GUIDE.md` |
| Placement format is neutral, not the ZODIAC map schema | Needs a converter on the ZODIAC side | Revisit when the real schema is shared |
| Binary files are stored directly in git | Repository will grow quickly at library scale | Move `.blend`, `.glb`, textures and renders to Git LFS before phase 2 |
| Material library covers 7 materials, all metal or rubber | No concrete, brick, wood, glass, fabric or vegetation yet | Added with the pilot assets that need them |
| No tiling textures | Architecture cannot be textured yet | Pilot task |
| Fictional brand names were not checked against trademark registers | Legal risk before commercial release | Owner action |
| Review render time is about 2 minutes per view on 2 CPU cores | About 18 minutes of rendering per asset | Lower sample counts or fewer views for batch work |

## zek:crate_steel_01

* No LOD mesh; 2,110 triangles is the only level.
* Each latch is one rigid part, so its wire loop passes through the 4 mm hook lip mid-swing.
* Corner caps and feet overlap the ends of the lid edge angle and bottom rail; a few faces
  are partly hidden.
* Lettering under 20 mm cap height is not legible, by design.
* At the standard tier (512 px) small stencil lines soften noticeably.
* The mesh is an assembly of open shells (not watertight).
* Review renders use a path tracer with soft studio lighting. The Minecraft-shading view is
  an approximation of flat block lighting, not a capture from the game.

## Environment

* Shell scripts and inline interpreter heredocs are blocked in the production sandbox, so
  all tooling is Python or Node and is started with plain commands.
* Background commands are limited to 10 minutes, so long render jobs run in batches of views.
