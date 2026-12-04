#!/usr/bin/env python3
"""ZEK texture forge: turns dumped mesh data + AO into game-ready albedo and optional ORM maps.

  /opt/zek/venv/bin/python tools/texturing/forge.py <asset.py>

Inputs  build/<asset>/mesh_data.npz, ao_assembled.npy, ao_isolated.npy
Outputs textures/assets/<category>/<asset>_albedo.png      high tier (AO baked in)
        textures/assets/<category>/<asset>_albedo_<n>.png  standard tier (half size, same UVs)
        textures/assets/<category>/<asset>_orm.png         optional occlusion/roughness/metallic
        build/<asset>/texture_report.json, uv_layout.png

Every texel knows its 3D position, normal, semantic material, distance to the nearest
sharp convex / concave edge and ambient occlusion, so wear is placed where it would
physically occur instead of being scattered at random.
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))

import decals as decal_kit  # noqa: E402
from noise import fbm, smoothstep, value_noise  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PADDING_PX = 8

AXES = {  # projection axis -> (outward normal, text-right direction, text-up direction)
    "y-": ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    "y+": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    "x+": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "x-": ((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
    "z+": ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
}

RUST_DARK, RUST_MID, RUST_BRIGHT = "#3A2217", "#6E4A32", "#99623A"
GRIME, DUST = "#231F1B", "#8A8577"


def hex_rgb(value):
    return np.array([int(value[i:i + 2], 16) / 255.0 for i in (1, 3, 5)])


def mix(a, b, t):
    t = np.asarray(t)
    if t.ndim == 1:
        t = t[:, None]
    return a * (1.0 - t) + b * t


def load_module(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- rasterisation

def rasterize(tri_uv, size):
    """Map every texel to a triangle and barycentric weights.

    Pass 1 takes texels whose centre is strictly inside a triangle and counts overlaps.
    Pass 2 conservatively claims the remaining border texels (centre within 0.75 px).
    Rows follow UV space: row 0 is v = 0.
    """
    tri_index = np.full((size, size), -1, dtype=np.int32)
    weights = np.zeros((size, size, 3), dtype=np.float64)
    hits = np.zeros((size, size), dtype=np.uint16)
    px = tri_uv * size
    for conservative in (False, True):
        for t in range(len(px)):
            (x0, y0), (x1, y1), (x2, y2) = px[t]
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(area) < 1e-9:
                continue
            lo_x = max(int(np.floor(min(x0, x1, x2) - 1.0)), 0)
            hi_x = min(int(np.ceil(max(x0, x1, x2) + 1.0)), size - 1)
            lo_y = max(int(np.floor(min(y0, y1, y2) - 1.0)), 0)
            hi_y = min(int(np.ceil(max(y0, y1, y2) + 1.0)), size - 1)
            if hi_x < lo_x or hi_y < lo_y:
                continue
            gx, gy = np.meshgrid(np.arange(lo_x, hi_x + 1) + 0.5, np.arange(lo_y, hi_y + 1) + 0.5)
            w0 = ((x1 - gx) * (y2 - gy) - (x2 - gx) * (y1 - gy)) / area
            w1 = ((x2 - gx) * (y0 - gy) - (x0 - gx) * (y2 - gy)) / area
            w2 = 1.0 - w0 - w1
            window = (slice(lo_y, hi_y + 1), slice(lo_x, hi_x + 1))
            if not conservative:
                inside = (w0 > 1e-7) & (w1 > 1e-7) & (w2 > 1e-7)
                hits[window] += inside.astype(np.uint16)
            else:
                # Barycentric weight times triangle height = signed distance to that edge in px.
                doubled = abs(area)
                h0 = doubled / max(np.hypot(x2 - x1, y2 - y1), 1e-9)
                h1 = doubled / max(np.hypot(x0 - x2, y0 - y2), 1e-9)
                h2 = doubled / max(np.hypot(x1 - x0, y1 - y0), 1e-9)
                inside = (w0 * h0 > -0.75) & (w1 * h1 > -0.75) & (w2 * h2 > -0.75) & (tri_index[window] < 0)
            if not inside.any():
                continue
            w = np.stack([w0, w1, w2], axis=-1)[inside]
            w = np.clip(w, 0.0, None)
            w /= w.sum(axis=1, keepdims=True)
            region_index, region_weights = tri_index[window], weights[window]
            region_index[inside] = t
            region_weights[inside] = w
    return tri_index, weights, hits


def edge_distances(positions, poly_ids, data):
    """Distance from each texel to the nearest sharp convex / concave edge of its own polygon."""
    convex = np.full(len(positions), np.inf)
    concave = np.full(len(positions), np.inf)
    order = np.argsort(poly_ids, kind="stable")
    sorted_poly = poly_ids[order]
    seg_order = np.argsort(data["seg_poly"], kind="stable")
    seg_poly = data["seg_poly"][seg_order]
    seg_a, seg_b, seg_kind = data["seg_a"][seg_order], data["seg_b"][seg_order], data["seg_kind"][seg_order]
    for poly in np.unique(seg_poly):
        t0, t1 = np.searchsorted(sorted_poly, [poly, poly + 1])
        if t1 == t0:
            continue
        s0, s1 = np.searchsorted(seg_poly, [poly, poly + 1])
        texels = order[t0:t1]
        p = positions[texels][:, None, :]
        a, b = seg_a[s0:s1][None], seg_b[s0:s1][None]
        ab = b - a
        t = np.clip(((p - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-12), 0.0, 1.0)
        dist = np.linalg.norm(p - (a + t[..., None] * ab), axis=-1)
        kinds = seg_kind[s0:s1]
        if (kinds > 0).any():
            convex[texels] = dist[:, kinds > 0].min(axis=1)
        if (kinds < 0).any():
            concave[texels] = dist[:, kinds < 0].min(axis=1)
    return convex, concave


# --------------------------------------------------------------------------- authored wear inputs

def project_decals(ctx, placements, material_names):
    """Composite projected decals into one straight-alpha RGBA layer per texel."""
    layer = np.zeros((len(ctx["pos"]), 4))
    for placement in placements:
        normal, right, up = (np.array(v, dtype=np.float64) for v in AXES[placement["axis"]])
        rel = ctx["pos"] - np.array(placement["center"])
        width, height = placement["size"]
        a = rel @ right / width + 0.5
        b = rel @ up / height + 0.5
        depth = rel @ normal
        lo, hi = placement.get("depth", (-0.012, 0.003))
        allowed = np.isin(ctx["mat"], [material_names.index(m) for m in placement["materials"]])
        mask = ((ctx["nrm"] @ normal > 0.8) & (a >= 0) & (a <= 1) & (b >= 0) & (b <= 1)
                & (depth >= lo) & (depth <= hi) & allowed)
        if not mask.any():
            print(f"[forge] warning: decal {placement['name']} hit no texels")
            continue
        image = placement["image"][::-1]
        rows = b[mask] * (image.shape[0] - 1)
        cols = a[mask] * (image.shape[1] - 1)
        sample = np.stack([ndimage.map_coordinates(image[..., c], [rows, cols], order=1, mode="nearest")
                           for c in range(4)], axis=-1)
        alpha = sample[:, 3] * placement.get("opacity", 1.0)
        erode = placement.get("erode", 0.0)
        if erode > 0:
            p = ctx["pos"][mask]
            # Mostly fine abrasion; the broad term only thins the paint, it never deletes glyphs.
            worn = fbm(p, 95.0, 2, seed=placement.get("seed", 5))
            blotch = fbm(p, 9.0, 3, seed=placement.get("seed", 5) + 3)
            alpha *= 1.0 - smoothstep(0.70 - 0.30 * erode, 0.86 - 0.30 * erode, worn * 0.75 + blotch * 0.25) * 0.9
            alpha *= 1.0 - smoothstep(0.45, 0.80, blotch) * 0.55 * erode
        previous = layer[mask]
        out_alpha = alpha + previous[:, 3] * (1 - alpha)
        colour = (sample[:, :3] * alpha[:, None] + previous[:, :3] * (previous[:, 3] * (1 - alpha))[:, None])
        layer[mask] = np.concatenate([colour / np.maximum(out_alpha, 1e-6)[:, None], out_alpha[:, None]], axis=1)
    return layer


def streak_masks(ctx, streaks):
    """Run-off streaks below water traps such as bands, hinges and bolts."""
    rust, dirt = np.zeros(len(ctx["pos"])), np.zeros(len(ctx["pos"]))
    for index, streak in enumerate(streaks):
        normal, right, _ = (np.array(v, dtype=np.float64) for v in AXES[streak["axis"]])
        along = ctx["pos"] @ right
        z = ctx["pos"][:, 2]
        t = (streak["z_top"] - z) / streak["length"]
        mask = (ctx["nrm"] @ normal > 0.8) & (along >= streak["range"][0]) & (along <= streak["range"][1]) & (t >= 0) & (t <= 1)
        if "plane" in streak:
            # Keep run-off on the named outer surface; interior walls share the same normal.
            mask &= np.abs(ctx["pos"] @ normal - streak["plane"]) < 0.03
        if not mask.any():
            continue
        coords = np.stack([along[mask], np.zeros(mask.sum()), z[mask]], axis=1)
        columns = fbm(coords, (streak.get("frequency", 75.0), 1.0, 2.5), 3, seed=90 + index)
        breakup = fbm(coords, (22.0, 1.0, 14.0), 2, seed=190 + index)
        falloff = (1.0 - t[mask]) ** 1.4
        value = smoothstep(0.50, 0.74, columns * 0.8 + breakup * 0.2 + falloff * 0.22) * falloff * streak["strength"]
        target = rust if streak["kind"] == "rust" else dirt
        target[mask] = np.maximum(target[mask], value)
    return rust, dirt


def scratch_mask(ctx, scratch_sets):
    """Individual straight scratches placed by the asset recipe (stacking, dragging, tool contact)."""
    depth = np.zeros(len(ctx["pos"]))
    for index, group in enumerate(scratch_sets):
        rng = np.random.default_rng(group.get("seed", 100 + index))
        normal, right, up = (np.array(v, dtype=np.float64) for v in AXES[group["axis"]])
        mask = ctx["nrm"] @ normal > 0.8
        if "plane" in group:
            # Restrict the set to one surface height along the projection axis.
            mask &= np.abs(ctx["pos"] @ normal - group["plane"]) < group.get("tolerance", 0.012)
        if not mask.any():
            continue
        u, v = ctx["pos"][mask] @ right, ctx["pos"][mask] @ up
        u0, v0, u1, v1 = group["region"]
        best = np.zeros(mask.sum())
        for _ in range(group["count"]):
            cu, cv = rng.uniform(u0, u1), rng.uniform(v0, v1)
            angle = np.radians(group.get("angle", 0.0) + rng.normal(0.0, group.get("spread", 15.0)))
            length = rng.uniform(*group["length"])
            du, dv = np.cos(angle), np.sin(angle)
            along = (u - cu) * du + (v - cv) * dv
            across = np.abs(-(u - cu) * dv + (v - cv) * du)
            width = group.get("width", 0.0014) * rng.uniform(0.7, 1.5)
            taper = np.clip(1.0 - np.abs(along) / (length / 2), 0.0, 1.0) ** 0.5
            line = np.clip(1.0 - across / width, 0.0, 1.0) * (np.abs(along) < length / 2) * taper
            best = np.maximum(best, line * rng.uniform(0.35, 1.0) * group.get("strength", 1.0))
        depth[mask] = np.maximum(depth[mask], best)
    return depth


def spot_mask(ctx, spots):
    """Soft grime patches where hands and gloves touch (around latches and handles)."""
    value = np.zeros(len(ctx["pos"]))
    for spot in spots:
        distance = np.linalg.norm(ctx["pos"] - np.array(spot["center"]), axis=1)
        value = np.maximum(value, np.clip(1.0 - distance / spot["radius"], 0.0, 1.0) ** 1.5 * spot["strength"])
    return value


# --------------------------------------------------------------------------- material recipes

def shared_weathering(rgb, rough, c, w, seed, dust_scale=1.0):
    """Grime in creases, settled dust, ground splash, baked AO and a faint edge catch-light."""
    pos, nz = c["pos"], c["nrm"][:, 2]
    cavity = np.clip((0.80 - c["ao"]) / 0.55, 0.0, 1.0)
    crease = np.clip(1.0 - c["d_concave"] / 0.010, 0.0, 1.0)
    gn = fbm(pos, 13.0, 3, seed + 41)
    grime = smoothstep(0.25, 0.85, cavity * 1.25 + (gn - 0.5) * 0.5) * 0.50
    grime = np.maximum(grime, crease * (0.25 + 0.5 * gn))
    grime = np.clip((grime + c["spots"] * (0.4 + 0.6 * gn) + c["streak_dirt"] * 0.75) * w["grime"], 0.0, 0.85)
    rgb = mix(rgb, hex_rgb(GRIME), grime)

    dn = fbm(pos, 8.0, 4, seed + 42)
    settle = smoothstep(0.55, 1.0, nz) * (0.30 + 0.70 * smoothstep(0.35, 0.70, dn)) * 0.34
    settle = settle + smoothstep(0.55, 1.0, nz) * crease * 0.30
    splash = (1.0 - np.abs(nz)) * np.clip(1.0 - pos[:, 2] / 0.11, 0.0, 1.0) ** 2 * (0.25 + 0.5 * dn)
    dust = np.clip((settle + splash) * w["dust"] * dust_scale, 0.0, 0.60)
    rgb = mix(rgb, hex_rgb(DUST), dust)
    rough = rough + 0.25 * dust + 0.15 * grime

    rgb = rgb * (1.0 - 0.58 * (1.0 - np.clip(c["ao"], 0.0, 1.0)) ** 0.9)[:, None]
    return rgb, np.clip(rough, 0.05, 1.0)


def painted_metal(c, p, w, seed):
    pos, nz, z = c["pos"], c["nrm"][:, 2], c["pos"][:, 2]
    tone = fbm(pos, 2.4, 4, seed)
    rgb = hex_rgb(p["color"])[None, :] * (1.0 + (tone - 0.5) * 2.0 * p["tone_variation"])[:, None]
    up = np.clip(nz, 0.0, 1.0)
    fade = smoothstep(0.42, 0.80, fbm(pos, 5.5, 4, seed + 11) + 0.22 * up) * (0.30 + 0.40 * up) * w["fade"]
    rgb = mix(rgb, hex_rgb(p["fade_color"]), fade)
    rgb = rgb * (1.0 + (value_noise(pos, 300.0, seed + 12) - 0.5) * 0.07)[:, None]
    rough = p["roughness"] + (tone - 0.5) * 0.12 + fade * 0.15
    metal = np.zeros(len(pos))

    # Stencils and stickers sit on the paint, under every wear layer.
    alpha = c["decal"][:, 3]
    rgb = mix(rgb, c["decal"][:, :3], alpha)

    # Scratches: shallow ones burnish the paint, deep ones reach primer.
    scratch = c["scratch"] * p["scratches"] * w["scratches"] * 1.6
    rgb = mix(rgb, mix(rgb, hex_rgb(p["fade_color"]) * 1.25, 0.8), np.clip(scratch * 1.4, 0.0, 0.85))
    rgb = mix(rgb, hex_rgb(p["primer"]), smoothstep(0.55, 0.80, scratch))

    # Chipping follows convex edges, with rare isolated chips on open panels.
    # Wear zones keep long stretches of edge intact, so chips cluster instead of forming a
    # regular dashed line.
    amount = p["chips"] * w["chips"]
    zone = smoothstep(0.38, 0.68, fbm(pos, 5.0, 3, seed + 20))
    edge = np.clip(1.0 - c["d_convex"] / (0.008 + 0.007 * zone), 0.0, 1.0)
    fine = fbm(pos, 70.0, 2, seed + 21) * 0.55 + fbm(pos, 24.0, 2, seed + 23) * 0.45
    broad = fbm(pos, 13.0, 3, seed + 22)
    field = edge ** 1.5 * (0.18 + 0.78 * zone) * amount + (broad - 0.5) * 0.46 * amount + fine * 0.58
    chip = smoothstep(0.585, 0.61, field)
    core = smoothstep(0.625, 0.655, field)
    rgb = mix(rgb, hex_rgb(p["primer"])[None, :] * (0.85 + 0.3 * fine)[:, None], chip)
    rgb = mix(rgb, hex_rgb(p["substrate"])[None, :] * (0.8 + 0.4 * broad)[:, None], core)
    rough = mix(rough[:, None], 0.75, chip)[:, 0]
    rough = mix(rough[:, None], 0.42, core)[:, 0]
    metal = np.maximum(metal, core)

    # Rust needs standing moisture: ground contact, occluded creases, run-off paths, exposed steel.
    low = np.clip(1.0 - z / 0.13, 0.0, 1.0)
    cavity = np.clip((0.78 - c["ao"]) / 0.5, 0.0, 1.0)
    rn = fbm(pos, 10.0, 4, seed + 31)
    rf = fbm(pos, 55.0, 3, seed + 32)
    rust_amount = p["rust"] * w["rust"]
    wet = low ** 1.4 * 0.70 + cavity * 0.38 + core * 0.30 + c["streak_rust"] * 0.9
    rust_field = wet * rust_amount * 1.7 + (rn - 0.5) * 0.50 + (rf - 0.5) * 0.28
    rust = smoothstep(0.40, 0.47, rust_field)
    halo = smoothstep(0.24, 0.40, rust_field) * (1.0 - rust)
    rust_colour = mix(hex_rgb(RUST_DARK)[None, :], hex_rgb(RUST_MID)[None, :], smoothstep(0.3, 0.7, rf))
    rust_colour = mix(rust_colour, hex_rgb(RUST_BRIGHT)[None, :], smoothstep(0.66, 0.80, rn * 0.5 + rf * 0.5))
    rgb = mix(rgb, hex_rgb(RUST_MID), halo * 0.38)
    rgb = mix(rgb, rust_colour, rust)
    stain = np.clip(c["streak_rust"] * rust_amount * 1.5, 0.0, 0.62) * (1.0 - rust)
    rgb = mix(rgb, hex_rgb(RUST_MID) * 0.9, stain)
    rough = mix(rough[:, None], 0.92, rust)[:, 0]
    metal = metal * (1.0 - rust)

    rgb, rough = shared_weathering(rgb, rough, c, w, seed)
    highlight = np.clip(1.0 - c["d_convex"] / 0.0042, 0.0, 1.0) * (1.0 - chip) * (1.0 - rust)
    rgb = mix(rgb, rgb * 1.38 + 0.015, highlight * 0.5)
    return rgb, rough, metal


def bare_metal(c, p, w, seed):
    pos, z = c["pos"], c["pos"][:, 2]
    mottle = fbm(pos, 32.0, 3, seed)
    brushed = value_noise(pos, (6.0, 6.0, 210.0), seed + 3)
    rgb = hex_rgb(p["color"])[None, :] * (1.0 + (mottle - 0.5) * 2.0 * p["mottle"] + (brushed - 0.5) * 0.07)[:, None]
    rough = p["roughness"] + (mottle - 0.5) * 0.2
    metal = np.full(len(pos), p["metallic"])

    alpha = c["decal"][:, 3]
    rgb = mix(rgb, c["decal"][:, :3], alpha)

    # Tarnish blotches and handling polish on exposed edges.
    tarnish = smoothstep(0.40, 0.72, fbm(pos, 17.0, 4, seed + 5))
    rgb = mix(rgb, rgb * 0.62, tarnish * p.get("tarnish", 0.5))
    polish = np.clip(1.0 - c["d_convex"] / 0.0038, 0.0, 1.0)
    rgb = mix(rgb, hex_rgb(p["highlight"]), polish * (0.25 + 0.45 * mottle))
    rough = rough - polish * 0.12 + tarnish * 0.15

    low = np.clip(1.0 - z / 0.11, 0.0, 1.0)
    cavity = np.clip((0.75 - c["ao"]) / 0.5, 0.0, 1.0)
    rn, rf = fbm(pos, 14.0, 4, seed + 31), fbm(pos, 60.0, 3, seed + 32)
    rust_amount = p["rust"] * w["rust"]
    rust_field = (low ** 1.3 * 0.75 + cavity * 0.40) * rust_amount * 1.7 + (rn - 0.5) * 0.55 + (rf - 0.5) * 0.30
    rust_field = rust_field + (0.10 if rust_amount > 0 else -1.0)
    rust = smoothstep(0.42, 0.50, rust_field)
    halo = smoothstep(0.28, 0.42, rust_field) * (1.0 - rust)
    rust_colour = mix(hex_rgb(RUST_DARK)[None, :], hex_rgb(RUST_MID)[None, :], smoothstep(0.3, 0.7, rf))
    rgb = mix(rgb, hex_rgb(RUST_MID), halo * 0.30)
    rgb = mix(rgb, rust_colour, rust)
    rough = mix(rough[:, None], 0.92, rust)[:, 0]
    metal = metal * (1.0 - rust)

    rgb, rough = shared_weathering(rgb, rough, c, w, seed, dust_scale=0.7)
    return rgb, rough, metal


def rubber(c, p, w, seed):
    pos = c["pos"]
    grain = fbm(pos, 120.0, 2, seed)
    rgb = hex_rgb(p["color"])[None, :] * (1.0 + (grain - 0.5) * 0.25)[:, None]
    worn = np.clip(1.0 - c["d_convex"] / 0.006, 0.0, 1.0) * 0.5 + smoothstep(0.55, 0.8, fbm(pos, 25.0, 3, seed + 2)) * 0.35
    rgb = mix(rgb, hex_rgb(p["highlight"]), worn)
    rough = np.full(len(pos), p["roughness"])
    rgb, rough = shared_weathering(rgb, rough, c, w, seed, dust_scale=1.2)
    return rgb, rough, np.zeros(len(pos))


RECIPES = {"painted_metal": painted_metal, "bare_metal": bare_metal, "rubber": rubber}


# --------------------------------------------------------------------------- output helpers

def pad_islands(image, covered, padding):
    """Extend island colours outward so bilinear filtering and mipmaps never pick up background."""
    distance, indices = ndimage.distance_transform_edt(~covered, return_indices=True)
    filled = image[indices[0], indices[1]]
    # Beyond the padding band, fall back to the average colour: neutral for the lowest mips.
    mean = image[covered].mean(axis=0)
    filled[distance > padding * 3] = mean
    return filled


def save_png(array, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(array[::-1], 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    Image.fromarray(data, "RGB").save(path, optimize=True)


def island_gap(covered):
    """Smallest texel gap between two different UV islands (Voronoi boundary of the coverage)."""
    labels, count = ndimage.label(covered, structure=np.ones((3, 3)))
    distance, indices = ndimage.distance_transform_edt(~covered, return_indices=True)
    nearest = labels[indices[0], indices[1]]
    gap = np.inf
    for axis in (0, 1):
        a = np.take(nearest, np.arange(nearest.shape[axis] - 1), axis=axis)
        b = np.take(nearest, np.arange(1, nearest.shape[axis]), axis=axis)
        da = np.take(distance, np.arange(nearest.shape[axis] - 1), axis=axis)
        db = np.take(distance, np.arange(1, nearest.shape[axis]), axis=axis)
        boundary = a != b
        if boundary.any():
            gap = min(gap, float((da + db)[boundary].min()))
    return count, gap


def texel_density(data, size, material_names, half_density_materials):
    px = data["tri_uv"] * size
    uv_area = 0.5 * np.abs((px[:, 1, 0] - px[:, 0, 0]) * (px[:, 2, 1] - px[:, 0, 1])
                           - (px[:, 2, 0] - px[:, 0, 0]) * (px[:, 1, 1] - px[:, 0, 1]))
    p = data["tri_pos"]
    area = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    valid = area > 1e-10
    density = np.sqrt(uv_area[valid] / area[valid])
    reduced = np.isin(data["tri_mat"][valid], [material_names.index(m) for m in half_density_materials])

    def summary(mask):
        if not mask.any():
            return None
        order = np.argsort(density[mask])
        d, weight = density[mask][order], area[valid][mask][order]
        cumulative = np.cumsum(weight) / weight.sum()
        return {name: round(float(d[np.searchsorted(cumulative, q)]), 1)
                for name, q in (("p05", 0.05), ("median", 0.5), ("p95", 0.95))}

    return {"unit": "texels per metre at the high tier", "exterior": summary(~reduced),
            "reduced_density_faces": summary(reduced), "surface_area_m2": round(float(area.sum()), 4)}


# --------------------------------------------------------------------------- main

def forge(asset_path):
    module = load_module(asset_path)
    spec = module.ASSET
    size = spec["texture_size"]
    build = ROOT / "build" / spec["name"]
    data = dict(np.load(build / "mesh_data.npz"))
    library = json.loads((ROOT / "source/materials/zek_materials.json").read_text())
    wear = library["wear_states"][spec["wear_state"]]
    names = module.MATERIALS

    tri_index, weights, hits = rasterize(data["tri_uv"], size)
    covered = tri_index >= 0
    tris = tri_index[covered]
    w = weights[covered]
    ctx = {
        "pos": np.einsum("nk,nkc->nc", w, data["tri_pos"][tris]),
        "nrm": data["tri_nrm"][tris],
        "mat": data["tri_mat"][tris],
        "part": data["tri_part"][tris],
    }
    ctx["d_convex"], ctx["d_concave"] = edge_distances(ctx["pos"], data["tri_poly"][tris], data)

    ao = np.load(build / "ao_assembled.npy").astype(np.float64)
    ao_isolated = np.load(build / "ao_isolated.npy").astype(np.float64)
    isolated_ids = [names.index(m) for m in getattr(module, "AO_ISOLATED", {}).get("materials", [])]
    ctx["ao"] = np.where(np.isin(ctx["mat"], isolated_ids), ao_isolated[covered], ao[covered])

    density = texel_density(data, size, names, list(getattr(module, "UV_SCALE", {})))
    recipe = module.texture_recipe(decal_kit, density["exterior"]["median"] * 1.6)
    ctx["decal"] = project_decals(ctx, recipe.get("decals", []), names)
    ctx["streak_rust"], ctx["streak_dirt"] = streak_masks(ctx, recipe.get("streaks", []))
    ctx["scratch"] = scratch_mask(ctx, recipe.get("scratches", []))
    ctx["spots"] = spot_mask(ctx, recipe.get("grime_spots", []))

    rgb = np.zeros((len(tris), 3))
    rough, metal = np.zeros(len(tris)), np.zeros(len(tris))
    for index, name in enumerate(names):
        selection = ctx["mat"] == index
        if not selection.any():
            continue
        params = library["materials"][name]
        subset = {key: value[selection] for key, value in ctx.items()}
        rgb[selection], rough[selection], metal[selection] = RECIPES[params["kind"]](subset, params, wear, seed=index * 101 + 7)

    albedo = np.zeros((size, size, 3))
    albedo[covered] = np.clip(rgb, 0.0, 1.0)
    orm = np.zeros((size, size, 3))
    orm[covered] = np.stack([np.clip(ctx["ao"], 0, 1), np.clip(rough, 0, 1), np.clip(metal, 0, 1)], axis=1)
    albedo, orm = pad_islands(albedo, covered, PADDING_PX), pad_islands(orm, covered, PADDING_PX)

    out_dir = ROOT / "textures" / "assets" / spec["category"]
    save_png(albedo, out_dir / f"{spec['name']}_albedo.png")
    save_png(orm, out_dir / f"{spec['name']}_orm.png")
    half = size // 2
    standard = albedo.reshape(half, 2, half, 2, 3).mean(axis=(1, 3))
    save_png(standard, out_dir / f"{spec['name']}_albedo_{half}.png")

    for decal in recipe.get("decals", []):
        if decal.get("publish"):
            decal["canvas"].save(ROOT / "textures" / "decals" / f"{decal['name']}.png")

    layout = np.full((size, size, 3), 0.08)
    palette = np.array([hex_rgb(library["materials"][n]["color"]) for n in names])
    layout[covered] = palette[ctx["mat"]] * (0.55 + 0.45 * np.clip(ctx["ao"], 0, 1))[:, None]
    layout[hits > 1] = (1.0, 0.0, 1.0)
    save_png(layout, build / "uv_layout.png")

    islands, gap = island_gap(covered)
    report = {
        "asset": spec["id"],
        "texture_size": size,
        "standard_tier_size": half,
        "wear_state": spec["wear_state"],
        "coverage_percent": round(float(covered.mean() * 100.0), 2),
        "overlapping_texels": int((hits > 1).sum()),
        "uv_islands": int(islands),
        "min_island_gap_px": None if not np.isfinite(gap) else round(gap, 2),
        "padding_px": PADDING_PX,
        "texel_density": density,
        "uv_out_of_range": bool((data["tri_uv"].min() < 0.0) or (data["tri_uv"].max() > 1.0)),
        "decals": sorted({d["name"] for d in recipe.get("decals", [])}),
        "outputs": {
            "albedo": f"textures/assets/{spec['category']}/{spec['name']}_albedo.png",
            "albedo_standard": f"textures/assets/{spec['category']}/{spec['name']}_albedo_{half}.png",
            "orm_optional": f"textures/assets/{spec['category']}/{spec['name']}_orm.png",
        },
    }
    (build / "texture_report.json").write_text(json.dumps(report, indent=2))
    print("[forge]", json.dumps({k: report[k] for k in ("coverage_percent", "overlapping_texels", "uv_islands",
                                                         "min_island_gap_px", "texel_density")}))
    return report


if __name__ == "__main__":
    forge(sys.argv[1])
