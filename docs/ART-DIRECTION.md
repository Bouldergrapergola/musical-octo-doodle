# ZEK Art Direction

Grounded industrial realism adapted to Minecraft: stylized low/mid-poly hard-surface forms,
strong silhouettes, restrained colour, and wear that tells you how the object was used.
Not photoreal, and never a pile of beveled primitives.

## Palette anchors

| Name | Hex | Typical use |
|---|---|---|
| Carbon Black | `#12151A` | Rubber, ink, deep recesses |
| Graphite | `#2A3038` | Painted frames, structural steel |
| Olive | `#4E5B45` | Painted sheet metal, equipment |
| Dust | `#8A8577` | Settled dust, concrete, faded stencils |
| Rust | `#6E4A32` | Corrosion, primer, dry soil |
| Signal | `#C9CDD3` | Stencils, bare metal highlights, signage |

One accent is allowed per asset (the flagship uses a worn ochre `#B5913C` warning label).
Anchors are starting points: every material varies in tone and fades where the sun reaches it.

## Form

* Build the silhouette from real construction logic: shell, frame, fasteners, hardware.
  A viewer should be able to tell how the object is assembled and how it opens.
* Hardware is slightly oversized (about 1.3x) so latches, hinges and handles read at
  gameplay distance and survive Minecraft's flat lighting.
* Chamfers of 2.5 to 5 mm on frame members and cast parts. They catch light and give the
  texture forge an edge to wear. Sheet metal stays sharp.
* Detail smaller than about 8 mm goes into the texture, not the mesh.

## Surface

Textures are the main carrier of detail because Minecraft shows albedo only.

* Ambient occlusion is baked into the albedo at about 58 % strength so forms stay readable
  without dynamic shadows.
* Texels stay crisp: nearest-neighbour magnification is the intended look.
* Wear is placed by cause, never scattered:
  * paint chips on convex edges, clustered in wear zones, exposing red-oxide primer then steel;
  * rust where water stands: ground contact, occluded creases, below bands, hinges and bolts;
  * dirt streaks below horizontal ledges; dust on upward faces and in pan corners;
  * hand grime around latches and handles; directional scratches where things are dragged.
* Assets ship in a named wear state: `clean`, `used`, `weathered`, `damaged`. Not everything
  is equally destroyed; the library default is `used` to `weathered`.

## Graphics

All brands, serials and labels are original and fictional. Established so far:

* **HELVARK** (Helvark Transit Systems): equipment manufacturer. Mark: a flat-top hexagon
  ring holding two stacked chevrons.
* **TERMINAL DEPOT / TD-04**: depot ownership stencil tied to the TERMINAL hub.

Stencil lettering is bridged, slightly oversprayed, and abraded finely rather than erased.
Text shorter than 20 mm cap height is treated as texture, not as something to read.

## Reference asset

`zek:crate_steel_01` is the visual standard for the library once the owner accepts it.
New assets are compared against its review renders for material response, wear density,
hardware scale and label style.
