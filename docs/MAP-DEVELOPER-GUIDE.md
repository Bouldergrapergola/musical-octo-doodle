# ZEK Map Developer Guide

For people placing ZEK assets in FOUNDRY and later maps. Early version: it covers the one
published asset and the placement format. It grows with the pilot collection.

## Find an asset

1. Browse `docs/ASSET-CATALOG.md` (thumbnails, size, status) or read `manifest.json`.
2. Open the asset record in `metadata/assets/<category>/<asset>.json` for exact dimensions,
   footprint, collision boxes, poses and interaction ids.
3. Look at `previews/contact_sheets/<asset>.jpg` for every review angle.

Only use assets whose status is `OWNER_ACCEPTED` in shipped maps. Anything else may change.

## Place an asset

Placements use the neutral `zek.placement/1` format (`schemas/placement.schema.json`).
The real ZODIAC map schema was not available when ZEK was started, so this format is meant
to be converted by the ZODIAC team rather than loaded directly.

```json
{"asset": "zek:crate_steel_01", "asset_version": "1.0.0", "variant": null,
 "position": [10.5, 64.0, 20.5], "rotation": {"yaw": 0},
 "anchor": "ground_center", "pose": "closed", "interaction_id": "foundry.dock.crate_01"}
```

* `position` is in world metres with Minecraft axes; 1.0 is one block. For a floor prop it
  is the point on the floor under the centre of the asset.
* `yaw` 0 turns the asset front to +Z (south). Positive yaw is counter-clockwise seen from above.
* `scale` is optional and only valid for assets whose placement rules allow it. Hard-surface
  props do not.
* `interaction_id` must be unique per map. It is what the game binds loot or logic to.
* `pose` selects a named pose from the asset record (for example `open`).

`metadata/placement/example_crate_stack.json` is a working example.

## Rules of thumb

* Keep props on their stated surface. Floor props assume a level floor at their pivot.
* Stack only assets that declare `stackable`, using the documented stack pitch.
* Vary yaw by a few degrees and mix wear states so repeated assets do not look cloned.
* Leave the documented interaction volume clear so the player can reach the anchor.

## zek:crate_steel_01 quick reference

| Property | Value |
|---|---|
| Size | 0.99 x 0.557 x 0.62 m (fits one block lengthwise) |
| Pivot | Ground centre |
| Collision | One box, 0.944 x 0.557 x 0.584 m |
| Stack pitch | 0.557 m, feet land on the corner caps |
| Poses | `closed`, `open` (lid -100 degrees, latches released) |
| Interaction ids | `lid_open`, `contents`, `latch_l_release`, `latch_r_release`, `handle_l_grip`, `handle_r_grip` |
