#!/usr/bin/env python3
"""Build the catalogue thumbnail and a labelled contact sheet from an asset's review renders.

  /opt/zek/venv/bin/python tools/make_contact_sheet.py <asset.py>
"""
import importlib.util
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CELL = 640


def main(asset_path):
    spec = importlib.util.spec_from_file_location(Path(asset_path).stem, asset_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    name = module.ASSET["name"]
    render_dir = ROOT / "previews" / "studio" / name
    views = [v for v in module.REVIEW["views"] if (render_dir / f"{name}_{v}.jpg").exists()]
    if not views:
        sys.exit("[sheet] no review renders found")

    hero = Image.open(render_dir / f"{name}_three_quarter.jpg").convert("RGB")
    thumb_path = ROOT / "previews" / "thumbnails" / f"{name}.png"
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    hero.resize((256, 256), Image.Resampling.LANCZOS).save(thumb_path, optimize=True)

    columns = 3
    rows = (len(views) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * CELL, rows * CELL), (40, 42, 45))
    font = ImageFont.truetype(FONT, 22)
    for index, view in enumerate(views):
        image = Image.open(render_dir / f"{name}_{view}.jpg").convert("RGB").resize((CELL, CELL), Image.Resampling.LANCZOS)
        x, y = (index % columns) * CELL, (index // columns) * CELL
        sheet.paste(image, (x, y))
        draw = ImageDraw.Draw(sheet)
        draw.rectangle([x, y, x + CELL - 1, y + 34], fill=(18, 21, 26))
        draw.text((x + 10, y + 5), f"{module.ASSET['id']}  /  {view}", font=font, fill=(201, 205, 211))
    sheet_path = ROOT / "previews" / "contact_sheets" / f"{name}.jpg"
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(sheet_path, quality=90)
    print(f"[sheet] wrote {thumb_path.relative_to(ROOT)} and {sheet_path.relative_to(ROOT)} ({len(views)} views)")


if __name__ == "__main__":
    main(sys.argv[1])
