"""zek:crate_steel_01 - Steel Equipment Crate 01 (flagship quality-gate asset).

A welded steel transport crate: stamped sheet body and lid, flat-bar frame, cast corner
caps that double as stacking feet, two draw latches, two rear hinges and a folding bail
handle on each end. The lid, latches and handles are separate parts with real pivots.

build() runs inside Blender. texture_recipe() runs in the texture forge (no bpy).
All coordinates are Blender space: metres, Z up, front = -Y, origin at ground centre.
"""
import math

ASSET = {
    "id": "zek:crate_steel_01",
    "name": "crate_steel_01",
    "display_name": "Steel Equipment Crate 01",
    "package": "ZEK-LOGISTICS",
    "category": "logistics",
    "subcategory": "crates",
    "version": "1.0.0",
    "description": (
        "Welded steel transport crate with stamped panels, flat-bar frame, cast corner caps, "
        "two draw latches, rear hinges and folding bail handles. Weathered olive paint over "
        "red-oxide primer. Lid opens on a real hinge pivot to reveal a painted interior."
    ),
    "tags": ["crate", "storage", "container", "steel", "military", "lootable", "stackable"],
    "wear_state": "weathered",
    "texture_size": 1024,
}

# Slot order is the semantic material index stored on every face.
MATERIALS = [
    "paint_olive_worn",
    "paint_graphite_worn",
    "steel_cast_dark",
    "steel_hardware_zinc",
    "rubber_black",
    "paint_interior_grey",
    "aluminium_plate",
]
M = {name: index for index, name in enumerate(MATERIALS)}

# Interior faces are rarely seen, so they get half the texel density of the exterior.
UV_SCALE = {"paint_interior_grey": 0.5}
# Interior AO is baked with each listed part alone, so a closed lid does not blacken it.
AO_ISOLATED = {"materials": ["paint_interior_grey"], "groups": [["body"], ["lid"]]}

HX, HY = 0.46, 0.28          # half extents of the sheet shell
Z_FLOOR = 0.035              # underside of the body (raised on feet and skids)
Z_SEAM = 0.400               # lid / body parting line
Z_TOP = 0.545                # lid sheet top
WALL = 0.014                 # visible shell wall thickness
BAND = 0.008                 # flat-bar standoff from the sheet
RAIL = 0.009                 # bottom rail standoff
ANGLE = 0.006                # lid top edge angle thickness
Z_ANGLE = 0.500              # bottom of the lid top edge angle

LATCH_X = 0.27               # latches and hinges sit on the stiles between pans
HINGE_AXIS = (0.0, HY + BAND + 0.009, 0.396)
LATCH_PIVOT_LOCAL = (0.0, 0.012, 0.373)
HANDLE_PIVOT_LOCAL = (0.0, 0.021, 0.304)

LONG_PANS = [(0.065, 0.07, 0.150, 0.30), (0.230, 0.07, 0.690, 0.30), (0.770, 0.07, 0.855, 0.30)]
END_PANS = [(0.065, 0.07, 0.495, 0.15)]
TOP_PAN = [(0.100, 0.100, 0.820, 0.460)]


def build():
    """Return (parts, moving_parts). Runs inside Blender."""
    from mathutils import Vector

    from zek import geo
    from zek.geo import BIG, Part

    body = Part("body")
    lid = Part("lid", pivot=HINGE_AXIS)
    olive, graphite, cast = M["paint_olive_worn"], M["paint_graphite_worn"], M["steel_cast_dark"]
    zinc, rubber, interior = M["steel_hardware_zinc"], M["rubber_black"], M["paint_interior_grey"]

    # --- body shell: four stamped walls, underside, rim and painted interior ---------
    body_height = Z_SEAM - Z_FLOOR
    walls = [
        geo.pressed_panel((-HX, -HY, Z_FLOOR), (1, 0, 0), (0, 0, 1), 2 * HX, body_height, olive, LONG_PANS),
        geo.pressed_panel((HX, HY, Z_FLOOR), (-1, 0, 0), (0, 0, 1), 2 * HX, body_height, olive, LONG_PANS),
        geo.pressed_panel((HX, -HY, Z_FLOOR), (0, 1, 0), (0, 0, 1), 2 * HY, body_height, olive, END_PANS),
        geo.pressed_panel((-HX, HY, Z_FLOOR), (0, -1, 0), (0, 0, 1), 2 * HY, body_height, olive, END_PANS),
        geo.pressed_panel((-HX, HY, Z_FLOOR), (1, 0, 0), (0, -1, 0), 2 * HX, 2 * HY, olive),
    ]
    body.add(geo.merge(*walls))
    body.add(geo.sweep_rect(HX, HY, [(0.0, Z_SEAM), (-WALL, Z_SEAM), (-WALL, Z_FLOOR + WALL)],
                            interior, cap_end="up"))

    # --- body frame: bottom rail, seam band, corner posts ---------------------------
    body.add(geo.sweep_rect(HX, HY, geo.band_profile(Z_FLOOR, 0.085, RAIL, 0.003), graphite))
    body.add(geo.sweep_rect(HX, HY, geo.band_profile(0.355, 0.392, BAND, 0.0025), graphite))
    for sx in (-1, 1):
        for sy in (-1, 1):
            post = geo.box((sx * (HX - 0.05), sy * (HY - 0.05), 0.085),
                           (sx * (HX + 0.006), sy * (HY + 0.006), 0.355),
                           graphite, chamfer=0.004, omit=("z-", "z+"), chamfer_axes="z")
            body.add(geo.carve(post, (-HX, -HY, -BIG), (HX, HY, BIG)))

            # Cast corner foot: wraps the rail corner and carries the crate 35 mm off the floor.
            rx, ry = HX + RAIL, HY + RAIL
            foot = geo.box((sx * (rx - 0.085), sy * (ry - 0.085), 0.0),
                           (sx * (rx + 0.006), sy * (ry + 0.006), 0.082), cast, chamfer=0.005)
            body.add(geo.carve(foot, (-rx, -ry, Z_FLOOR), (rx, ry, BIG)))
            body.add(geo.prism((sx * (rx - 0.040), sy * (ry + 0.006 + 0.002), 0.060), "y", 0.008, 0.004,
                               6, zinc, cap_start=sy < 0, cap_end=sy > 0))
            body.add(geo.prism((sx * (rx + 0.006 + 0.002), sy * (ry - 0.040), 0.060), "x", 0.008, 0.004,
                               6, zinc, cap_start=sx < 0, cap_end=sx > 0))

    # --- skids -------------------------------------------------------------------------
    for x in (-0.20, 0.20):
        body.add(geo.box((x - 0.035, -0.24, 0.0), (x + 0.035, 0.24, Z_FLOOR), graphite,
                         chamfer=0.006, omit=("z+",), chamfer_axes="y"))

    # --- lid shell -----------------------------------------------------------------------
    lid_height = Z_TOP - Z_SEAM
    lid_shell = [
        geo.pressed_panel((-HX, -HY, Z_SEAM), (1, 0, 0), (0, 0, 1), 2 * HX, lid_height, olive),
        geo.pressed_panel((HX, HY, Z_SEAM), (-1, 0, 0), (0, 0, 1), 2 * HX, lid_height, olive),
        geo.pressed_panel((HX, -HY, Z_SEAM), (0, 1, 0), (0, 0, 1), 2 * HY, lid_height, olive),
        geo.pressed_panel((-HX, HY, Z_SEAM), (0, -1, 0), (0, 0, 1), 2 * HY, lid_height, olive),
        geo.pressed_panel((-HX, -HY, Z_TOP), (1, 0, 0), (0, 1, 0), 2 * HX, 2 * HY, olive, TOP_PAN),
    ]
    lid.add(geo.merge(*lid_shell))
    lid.add(geo.sweep_rect(HX, HY, [(-WALL, Z_TOP - WALL), (-WALL, Z_SEAM), (0.0, Z_SEAM)],
                           interior, cap_start="down"))

    # --- lid frame: seam band, top edge angle, cast stacking corners ------------------
    lid.add(geo.sweep_rect(HX, HY, geo.band_profile(Z_SEAM, 0.445, BAND, 0.0025), graphite))
    c = 0.0025
    lid.add(geo.sweep_rect(HX, HY, [(0.0, Z_ANGLE), (ANGLE - c, Z_ANGLE), (ANGLE, Z_ANGLE + c),
                                    (ANGLE, Z_TOP + ANGLE - c), (ANGLE - c, Z_TOP + ANGLE),
                                    (-0.035, Z_TOP + ANGLE), (-0.035, Z_TOP)], graphite))
    ax, ay, az = HX + ANGLE, HY + ANGLE, Z_TOP + ANGLE
    for sx in (-1, 1):
        for sy in (-1, 1):
            # The cap swallows the end of the edge angle, so it is carved against the sheet
            # shell only; its skirt ends 4 mm below the angle to avoid coplanar undersides.
            cap = geo.box((sx * (ax - 0.090), sy * (ay - 0.090), Z_ANGLE - 0.004),
                          (sx * (ax + 0.006), sy * (ay + 0.006), az + 0.006), cast, chamfer=0.005)
            lid.add(geo.carve(cap, (-HX, -HY, -BIG), (HX, HY, Z_TOP)))
            lid.add(geo.prism((sx * (ax - 0.045), sy * (ay + 0.006 + 0.002), 0.5255), "y", 0.008, 0.004,
                              6, zinc, cap_start=sy < 0, cap_end=sy > 0))
            lid.add(geo.prism((sx * (ax + 0.006 + 0.002), sy * (ay - 0.045), 0.5255), "x", 0.008, 0.004,
                              6, zinc, cap_start=sx < 0, cap_end=sx > 0))

    # Rub rails keep stacked crates off the lid paint.
    pan_floor = Z_TOP - 0.008
    for x in (-0.27, 0.27):
        lid.add(geo.box((x - 0.016, -0.165, pan_floor), (x + 0.016, 0.165, Z_TOP + 0.005), zinc,
                        chamfer=0.003, omit=("z-",)))

    # --- rear hinges ---------------------------------------------------------------------
    for x in (-LATCH_X, LATCH_X):
        frame = geo.side_frame("back", HX, HY, along=x, standoff=BAND)
        body.add(geo.box((-0.045, 0.0, 0.357), (0.045, 0.004, 0.390), zinc, omit=("y-",)), frame)
        body.add(geo.prism((0.0, 0.009, 0.396), "x", 0.009, 0.090, 8, zinc, smooth=True), frame)
        lid.add(geo.box((-0.045, 0.0, 0.402), (0.045, 0.004, 0.440), zinc, omit=("y-",)), frame)

    # --- front draw latches ----------------------------------------------------------
    parts = [body, lid]
    moving = []
    for label, x in (("latch_l", -LATCH_X), ("latch_r", LATCH_X)):
        frame = geo.side_frame("front", HX, HY, along=x, standoff=BAND)
        body.add(geo.box((-0.038, 0.0, 0.357), (0.038, 0.005, 0.390), zinc, omit=("y-",)), frame)
        body.add(geo.prism((0.0, 0.012, 0.373), "x", 0.007, 0.044, 6, zinc, smooth=True), frame)
        lid.add(geo.box((-0.034, 0.0, 0.404), (0.034, 0.005, 0.441), zinc, omit=("y-",)), frame)
        lid.add(geo.box((-0.020, 0.005, 0.421), (0.020, 0.019, 0.431), zinc, omit=("y-",)), frame)
        lid.add(geo.box((-0.020, 0.015, 0.431), (0.020, 0.019, 0.441), zinc, omit=("z-",)), frame)

        latch = Part(label, pivot=frame @ Vector(LATCH_PIVOT_LOCAL))
        latch.add(geo.box((-0.021, 0.009, 0.275), (0.021, 0.016, 0.375), zinc), frame)
        tab = geo.box((-0.021, 0.009, 0.250), (0.021, 0.014, 0.278), zinc)
        latch.add(geo.rotate_about(tab, "X", math.radians(25), (0.0, 0.0115, 0.278)), frame)
        for sign in (-1, 1):
            latch.add(geo.box((sign * 0.024, 0.008, 0.335), (sign * 0.031, 0.015, 0.440), zinc), frame)
        latch.add(geo.box((-0.024, 0.008, 0.433), (0.024, 0.015, 0.440), zinc, omit=("x-", "x+")), frame)
        latch.add(geo.prism((0.0, 0.0125, 0.338), "x", 0.0045, 0.064, 6, zinc, smooth=True), frame)
        parts.append(latch)
        moving.append({
            "part": label, "kind": "hinge", "interaction_id": f"{label}_release",
            "pivot": tuple(frame @ Vector(LATCH_PIVOT_LOCAL)),
            "axis": tuple(frame.to_3x3() @ Vector((1.0, 0.0, 0.0))),
            "range_deg": (0.0, 115.0), "rest_deg": 0.0,
            "note": "Positive rotation swings the lever and wire loop outward; release before "
                    "opening the lid. The rigid loop passes through the 4 mm hook lip mid-swing.",
        })

    # --- end handles -----------------------------------------------------------------
    for label, side in (("handle_l", "left"), ("handle_r", "right")):
        frame = geo.side_frame(side, HX, HY)
        body.add(geo.box((-0.130, 0.0, 0.225), (0.130, 0.005, 0.335), zinc, omit=("y-",)), frame)
        for bx in (-0.112, 0.112):
            for bz in (0.241, 0.319):
                body.add(geo.prism((bx, 0.007, bz), "y", 0.008, 0.004, 6, zinc, cap_start=False), frame)
        for sign in (-1, 1):
            body.add(geo.box((sign * 0.076, 0.005, 0.287), (sign * 0.102, 0.035, 0.321), zinc,
                             chamfer=0.004, omit=("y-",), chamfer_axes="xz"), frame)

        handle = Part(label, pivot=frame @ Vector(HANDLE_PIVOT_LOCAL))
        y, zt, zb = HANDLE_PIVOT_LOCAL[1], HANDLE_PIVOT_LOCAL[2], 0.210
        path = [(-0.090, y, zt), (-0.112, y, zt), (-0.120, y, zt - 0.008), (-0.120, y, zb + 0.008),
                (-0.112, y, zb), (0.112, y, zb), (0.120, y, zb + 0.008), (0.120, y, zt - 0.008),
                (0.112, y, zt), (0.090, y, zt)]
        handle.add(geo.tube(path, 0.007, 6, zinc), frame)
        handle.add(geo.prism((0.0, y, zb), "x", 0.012, 0.120, 8, rubber, smooth=True), frame)
        parts.append(handle)
        axis = frame.to_3x3() @ Vector((1.0, 0.0, 0.0))
        moving.append({
            "part": label, "kind": "hinge", "interaction_id": f"{label}_grip",
            "pivot": tuple(frame @ Vector(HANDLE_PIVOT_LOCAL)), "axis": tuple(axis),
            "range_deg": (0.0, 90.0), "rest_deg": 0.0,
            "note": "Bail handle hangs flat at rest and swings outward to carry.",
        })

    # Data plate on the right front stile, below the latch lever.
    plate_frame = geo.side_frame("front", HX, HY, along=LATCH_X)
    body.add(geo.box((-0.030, 0.0, 0.130), (0.030, 0.003, 0.215), M["aluminium_plate"], omit=("y-",)),
             plate_frame)

    moving.insert(0, {
        "part": "lid", "kind": "hinge", "interaction_id": "lid_open",
        "pivot": HINGE_AXIS, "axis": (1.0, 0.0, 0.0),
        "range_deg": (0.0, -105.0), "rest_deg": 0.0,
        "note": "Negative rotation about +X swings the lid up and back over the rear hinges.",
    })
    return parts, moving


# Poses used by review renders and documented for integrators (degrees about each part axis).
POSES = {
    "closed": {},
    "open": {"lid": -100.0, "latch_l": 115.0, "latch_r": 115.0},
}

COLLISION = {
    "note": "Single box over the shell and corner caps. Handles, latches and hinges (<= 35 mm) "
            "are deliberately left non-collidable.",
    "boxes": [{"id": "shell", "min": (-0.472, -0.292, 0.0), "max": (0.472, 0.292, 0.557)}],
    "footprint": {"min": (-0.495, -0.310), "max": (0.495, 0.310)},
}

INTERACTION = {
    "anchors": [
        {"id": "lid_open", "position": (0.0, -0.33, 0.42), "facing": (0.0, -1.0, 0.0),
         "note": "Prompt anchor at the front seam; the player stands on the -Y side."},
        {"id": "contents", "position": (0.0, 0.0, 0.22), "facing": (0.0, 0.0, 1.0),
         "note": "Centre of the interior volume for loot presentation."},
    ],
    "volumes": [
        {"id": "lid_open", "min": (-0.50, -0.36, 0.0), "max": (0.50, 0.32, 0.60)},
        {"id": "interior", "min": (-0.446, -0.266, 0.049), "max": (0.446, 0.266, 0.400)},
    ],
}

PLACEMENT = {
    "anchor": "ground_center",
    "surface": "floor",
    "grid": "free; fits a 1 x 1 block cell lengthwise with 7 mm clearance per end",
    "stackable": "Feet land on the corner caps of an identical crate (stack pitch 0.557 m).",
    "rotation": "any yaw; 90 degree steps recommended for stacks",
}

REVIEW = {
    "views": ["front", "side", "three_quarter", "three_quarter_rear", "top", "closeup_material",
              "open", "context_scale", "minecraft_shading"],
    "closeups": {
        "closeup_material": {"center": (-0.25, -0.30, 0.40), "radius": 0.17, "direction": (-0.45, -1.0, 0.50)},
    },
}

KNOWN_LIMITATIONS = [
    "No LOD mesh yet; 2,110 triangles is the only level.",
    "No Minecraft block-model (Layer C) version; a custom mesh renderer is required.",
    "Each latch is one rigid part: its wire loop passes through the 4 mm hook lip while swinging open.",
    "Corner caps and feet overlap the ends of the lid edge angle and bottom rail, so a few faces are partly hidden.",
    "Lettering under 20 mm cap height (data plate, inventory tag) is not legible, by design.",
    "The mesh is an assembly of open shells and is not watertight; do not use it for boolean or physics-mesh work.",
]

SIGNAL, INK, OCHRE, PAPER = "#C9CDD3", "#17191C", "#B5913C", "#D6D2C4"


def texture_recipe(kit, ppm):
    """Decals and authored wear for the forge. `kit` is tools/texturing/decals, `ppm` the
    sampling resolution. Brand, serials and labels are original fictional designs."""
    olive = ["paint_olive_worn"]
    decals = []

    def place(name, canvas, axis, center, publish=True, **options):
        decals.append({"name": name, "canvas": canvas, "image": canvas.to_array(ppm), "axis": axis,
                       "center": center, "size": (canvas.width, canvas.height), "publish": publish, **options})

    # Lid top: depot stencil between the rub rails.
    lid = kit.Canvas(0.44, 0.22)
    lid.text(0.22, 0.028, "TD-04", 0.075, SIGNAL, anchor="m", stencil=True)
    lid.rect(0.035, 0.128, 0.405, 0.134, SIGNAL)
    lid.text(0.22, 0.156, "TERMINAL DEPOT", 0.024, SIGNAL, anchor="m", stencil=True)
    lid.soften(0.0006)
    place("stencil_depot_td04", lid, "z+", (0.0, 0.0, Z_TOP), materials=olive, opacity=0.92, erode=0.38, seed=11)

    # Front centre pan: manufacturer mark and load data.
    front = kit.Canvas(0.40, 0.17)
    kit.hexagon_mark(front, 0.050, 0.050, 0.040, SIGNAL)
    front.text(0.108, 0.028, "HELVARK", 0.038, SIGNAL, stencil=True)
    front.text(0.108, 0.086, "TRANSIT CASE T4-M", 0.017, SIGNAL, stencil=True)
    front.rect(0.012, 0.118, 0.388, 0.1215, SIGNAL)
    front.text(0.012, 0.134, "MAX 85 KG", 0.020, SIGNAL, stencil=True)
    front.text(0.388, 0.134, "SN 0411739", 0.020, SIGNAL, anchor="r", stencil=True, mono=True)
    front.soften(0.0006)
    place("stencil_helvark_transit_case", front, "y-", (0.0, -HY, 0.222), materials=olive, opacity=0.90,
          erode=0.34, seed=12)

    # Lid front: handling warning sticker.
    warn = kit.Canvas(0.24, 0.044)
    warn.rect(0.0, 0.0, 0.24, 0.044, OCHRE)
    warn.hazard_stripes(0.003, 0.003, 0.052, 0.041, INK, 0.016)
    warn.rect(0.0, 0.0, 0.24, 0.044, None, outline=INK, outline_width=0.0028)
    warn.text(0.146, 0.0135, "HEAVY LIFT", 0.017, INK, anchor="m")
    place("label_heavy_lift", warn, "y-", (0.0, -HY, 0.4725), materials=olive, erode=0.30, seed=13)

    # Rear: inventory stencil.
    rear = kit.Canvas(0.36, 0.10)
    rear.text(0.18, 0.012, "INV 2291-B", 0.040, SIGNAL, anchor="m", stencil=True)
    rear.text(0.18, 0.070, "HELVARK TRANSIT SYSTEMS", 0.014, SIGNAL, anchor="m", stencil=True)
    rear.soften(0.0006)
    place("stencil_inventory_2291b", rear, "y+", (0.0, HY, 0.225), materials=olive, opacity=0.88, erode=0.45, seed=14)

    # Ends: depot code in the lower pan.
    end = kit.Canvas(0.30, 0.044)
    end.text(0.15, 0.005, "TD-04", 0.034, SIGNAL, anchor="m", stencil=True)
    end.soften(0.0006)
    place("stencil_depot_td04_small", end, "x+", (HX, 0.0, 0.145), materials=olive, opacity=0.9, erode=0.36, seed=15)
    place("stencil_depot_td04_small", end, "x-", (-HX, 0.0, 0.145), publish=False, materials=olive, opacity=0.9,
          erode=0.50, seed=16)

    # Riveted aluminium data plate.
    plate = kit.Canvas(0.060, 0.085)
    plate.rect(0.003, 0.003, 0.057, 0.082, None, outline=INK, outline_width=0.0012)
    plate.rect(0.006, 0.008, 0.054, 0.024, INK)
    plate.text(0.030, 0.0115, "HELVARK", 0.0085, "#C4C6C6", anchor="m")
    rows = [("TYPE", "T4-M"), ("SN", "0411739"), ("TARE", "19.5"), ("MAX", "85 KG")]
    for index, (label, value) in enumerate(rows):
        y = 0.031 + index * 0.0115
        plate.text(0.007, y, label, 0.0052, INK)
        plate.rect(0.024, y - 0.0012, 0.054, y + 0.0072, None, outline=INK, outline_width=0.0009)
        plate.text(0.039, y + 0.0004, value, 0.0050, INK, anchor="m", mono=True)
    for cx, cy in ((0.0065, 0.0785), (0.0535, 0.0785)):
        plate.disc(cx, cy, 0.0022, "#55585B")
    place("plate_helvark_data", plate, "y-", (LATCH_X, -HY - 0.003, 0.1725), materials=["aluminium_plate"],
          depth=(-0.002, 0.002), erode=0.12, seed=17)

    # Paper inventory tag on the left stile, half worn away.
    tag = kit.Canvas(0.056, 0.076)
    tag.rect(0.0, 0.0, 0.056, 0.076, PAPER)
    tag.rect(0.0, 0.0, 0.056, 0.014, INK)
    tag.text(0.028, 0.0035, "TD-04", 0.0075, PAPER, anchor="m")
    tag.barcode(0.006, 0.020, 0.050, 0.040, INK, seed=4)
    tag.text(0.028, 0.046, "LOT 2291", 0.0065, INK, anchor="m", mono=True)
    tag.rect(0.006, 0.060, 0.050, 0.0615, INK)
    tag.rect(0.006, 0.066, 0.034, 0.0675, INK)
    place("label_inventory_tag", tag, "y-", (-LATCH_X, -HY, 0.172), materials=olive, opacity=0.96, erode=0.40, seed=18)

    # Stamped detail on hardware too small to model: lever slot and rivets, hinge screws.
    zinc_only = ["steel_hardware_zinc"]
    lever = kit.Canvas(0.042, 0.100)
    lever.rect(0.0025, 0.0025, 0.0395, 0.0975, None, outline="#3F4245", outline_width=0.0022)
    lever.rect(0.0165, 0.034, 0.0255, 0.082, "#2B2D30")
    for cx in (0.011, 0.031):
        lever.disc(cx, 0.016, 0.0042, "#2B2D30")
        lever.disc(cx, 0.016, 0.0022, "#9A9EA4")
    screws = kit.Canvas(0.090, 0.033)
    for cx in (0.013, 0.077):
        screws.disc(cx, 0.0165, 0.0050, "#2B2D30")
        screws.disc(cx, 0.0165, 0.0030, "#8E9298")
        screws.rect(cx - 0.0030, 0.0158, cx + 0.0030, 0.0172, "#2B2D30")
    for x in (-LATCH_X, LATCH_X):
        place("detail_latch_lever", lever, "y-", (x, -HY - BAND - 0.016, 0.325), publish=False,
              materials=zinc_only, depth=(-0.002, 0.002), opacity=0.9)
        for z in (0.3735, 0.421):
            place("detail_hinge_screws", screws, "y+", (x, HY + BAND + 0.004, z), publish=False,
                  materials=zinc_only, depth=(-0.002, 0.002), opacity=0.9)

    streaks = []
    for axis, half in (("y-", HX), ("y+", HX), ("x+", HY), ("x-", HY)):
        # Water sits on the seam band and the lid angle, then runs down the sheet.
        plane = HY if axis[0] == "y" else HX
        streaks.append({"axis": axis, "plane": plane, "range": (-half, half), "z_top": 0.355, "length": 0.21,
                        "strength": 0.55, "kind": "dirt"})
        streaks.append({"axis": axis, "plane": plane, "range": (-half, half), "z_top": Z_ANGLE, "length": 0.05,
                        "strength": 0.50, "kind": "dirt"})
    for axis in ("y-", "y+"):
        for x in (-LATCH_X, LATCH_X):
            streaks.append({"axis": axis, "plane": HY, "range": (x - 0.040, x + 0.040), "z_top": 0.357, "length": 0.23,
                            "strength": 0.85, "kind": "rust"})
    for axis in ("x+", "x-"):
        streaks.append({"axis": axis, "plane": HX, "range": (-0.13, 0.13), "z_top": 0.226, "length": 0.12,
                        "strength": 0.70, "kind": "rust"})

    scratches = [
        # Stacked crates dragged across the lid.
        {"axis": "z+", "plane": Z_TOP, "region": (-0.34, -0.17, 0.34, 0.17), "count": 44, "angle": 0.0,
         "spread": 20.0, "length": (0.05, 0.34), "strength": 1.0, "seed": 31},
        {"axis": "y-", "plane": HY, "region": (-0.40, 0.10, 0.40, 0.34), "count": 14, "angle": 0.0,
         "spread": 10.0, "length": (0.04, 0.22), "strength": 0.8, "seed": 32},
        {"axis": "y+", "plane": HY, "region": (-0.40, 0.10, 0.40, 0.34), "count": 18, "angle": 0.0,
         "spread": 14.0, "length": (0.04, 0.26), "strength": 0.9, "seed": 33},
        {"axis": "x+", "plane": HX, "region": (-0.22, 0.10, 0.22, 0.34), "count": 7, "angle": 0.0,
         "spread": 18.0, "length": (0.03, 0.15), "strength": 0.8, "seed": 34},
        {"axis": "x-", "plane": HX, "region": (-0.22, 0.10, 0.22, 0.34), "count": 9, "angle": 0.0,
         "spread": 18.0, "length": (0.03, 0.15), "strength": 0.8, "seed": 35},
        # Cargo sliding on the interior floor.
        {"axis": "z+", "plane": Z_FLOOR + WALL, "tolerance": 0.004, "region": (-0.42, -0.24, 0.42, 0.24),
         "count": 60, "angle": 0.0, "spread": 55.0, "length": (0.05, 0.30), "strength": 1.0, "seed": 36},
    ]

    grime_spots = [{"center": (x, -HY - 0.02, 0.33), "radius": 0.10, "strength": 0.45} for x in (-LATCH_X, LATCH_X)]
    grime_spots += [{"center": (x, 0.0, 0.26), "radius": 0.17, "strength": 0.38} for x in (-HX - 0.01, HX + 0.01)]

    return {"decals": decals, "streaks": streaks, "scratches": scratches, "grime_spots": grime_spots}
