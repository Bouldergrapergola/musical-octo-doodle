"""Original decal artwork toolkit (Pillow).

Decals are drawn in metres on a supersampled canvas and stored as straight-alpha RGBA.
Asset recipes project them onto surfaces before wear is applied, so paint chips, rust
and grime sit on top of them. The same images are published in textures/decals for
renderers that support real decal quads.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
DRAW_PPM = 2400            # authoring resolution, pixels per metre
STENCIL_BRIDGED = set("ABDOPQR04689")


def rgb(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


class Canvas:
    """A decal sheet `width` x `height` metres. y runs downward from the top edge."""

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.size = (max(int(round(width * DRAW_PPM)), 1), max(int(round(height * DRAW_PPM)), 1))
        self.image = Image.new("RGBA", self.size, (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)

    def px(self, metres):
        return metres * DRAW_PPM

    def _font(self, cap_height, mono=False):
        # DejaVu capitals are 0.729 em tall.
        return ImageFont.truetype(FONT_MONO if mono else FONT_BOLD, max(int(round(self.px(cap_height) / 0.729)), 4))

    def rect(self, x0, y0, x1, y1, color, alpha=255, outline=None, outline_width=0.0):
        self.draw.rectangle([self.px(x0), self.px(y0), self.px(x1), self.px(y1)],
                            fill=(*rgb(color), alpha) if color else None,
                            outline=(*rgb(outline), 255) if outline else None,
                            width=max(int(self.px(outline_width)), 1) if outline else 0)

    def polygon(self, points, color, alpha=255):
        self.draw.polygon([(self.px(x), self.px(y)) for x, y in points], fill=(*rgb(color), alpha))

    def disc(self, cx, cy, radius, color, alpha=255):
        self.draw.ellipse([self.px(cx - radius), self.px(cy - radius), self.px(cx + radius), self.px(cy + radius)],
                          fill=(*rgb(color), alpha))

    def line(self, x0, y0, x1, y1, color, width, alpha=255):
        self.draw.line([self.px(x0), self.px(y0), self.px(x1), self.px(y1)], fill=(*rgb(color), alpha),
                       width=max(int(self.px(width)), 1))

    def text(self, x, y, string, cap_height, color, anchor="l", stencil=False, mono=False, tracking=0.06):
        """Draw text with its cap-top at y. anchor: l / m / r. Returns the drawn width in metres."""
        font = self._font(cap_height, mono)
        gap = self.px(cap_height) * tracking
        widths = [font.getlength(ch) for ch in string]
        total = sum(widths) + gap * (len(string) - 1)
        cursor = self.px(x) - {"l": 0.0, "m": total / 2, "r": total}[anchor]
        ascent_to_cap = font.getbbox("H")[1]
        top = self.px(y) - ascent_to_cap
        bridge = max(self.px(cap_height) * 0.09, 2.0)
        for ch, width in zip(string, widths):
            glyph = Image.new("L", (int(width + 4), int(font.size * 1.4)), 0)
            ImageDraw.Draw(glyph).text((2, 0), ch, font=font, fill=255)
            if stencil and ch in STENCIL_BRIDGED:
                centre = 2 + width / 2
                ImageDraw.Draw(glyph).rectangle([centre - bridge / 2, 0, centre + bridge / 2, glyph.size[1]], fill=0)
            layer = Image.new("RGBA", glyph.size, (*rgb(color), 255))
            self.image.paste(layer, (int(round(cursor - 2)), int(round(top))), glyph)
            cursor += width + gap
        return total / DRAW_PPM

    def hazard_stripes(self, x0, y0, x1, y1, dark, pitch):
        """Diagonal warning stripes clipped to a rectangle (the light colour is the background)."""
        mask = Image.new("L", self.size, 0)
        pen = ImageDraw.Draw(mask)
        height = y1 - y0
        x = x0 - height
        while x < x1:
            pen.polygon([(self.px(x), self.px(y1)), (self.px(x + pitch / 2), self.px(y1)),
                         (self.px(x + pitch / 2 + height), self.px(y0)), (self.px(x + height), self.px(y0))], fill=255)
            x += pitch
        clip = Image.new("L", self.size, 0)
        ImageDraw.Draw(clip).rectangle([self.px(x0), self.px(y0), self.px(x1), self.px(y1)], fill=255)
        mask = Image.composite(mask, Image.new("L", self.size, 0), clip)
        self.image.paste(Image.new("RGBA", self.size, (*rgb(dark), 255)), (0, 0), mask)

    def barcode(self, x0, y0, x1, y1, color, seed):
        rng = np.random.default_rng(seed)
        x = x0
        while x < x1:
            bar = float(rng.choice([0.0006, 0.0012, 0.0018]))
            if rng.random() < 0.55:
                self.rect(x, y0, min(x + bar, x1), y1, color)
            x += bar

    def soften(self, radius_m):
        """Slight overspray / print softness."""
        self.image = self.image.filter(ImageFilter.GaussianBlur(self.px(radius_m)))
        self.draw = ImageDraw.Draw(self.image)

    def to_array(self, ppm):
        """Straight-alpha float RGBA resampled to `ppm` pixels per metre (area filtered)."""
        target = (max(int(round(self.width * ppm)), 2), max(int(round(self.height * ppm)), 2))
        premultiplied = np.asarray(self.image, dtype=np.float32) / 255.0
        premultiplied[..., :3] *= premultiplied[..., 3:4]
        channels = [Image.fromarray(premultiplied[..., i]).resize(target, Image.Resampling.BOX) for i in range(4)]
        out = np.stack([np.asarray(c) for c in channels], axis=-1)
        alpha = np.maximum(out[..., 3:4], 1e-6)
        out[..., :3] = np.clip(out[..., :3] / alpha, 0.0, 1.0)
        return out

    def save(self, path, ppm=1024):
        array = self.to_array(ppm)
        Image.fromarray((np.clip(array, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(path, optimize=True)


def hexagon_mark(canvas, cx, cy, radius, color):
    """HELVARK brand mark: a flat-top hexagon ring holding two stacked chevrons (original design)."""
    import math
    outer = [(cx + radius * math.cos(math.radians(60 * k)), cy + radius * math.sin(math.radians(60 * k))) for k in range(6)]
    inner = [(cx + radius * 0.74 * math.cos(math.radians(60 * k)), cy + radius * 0.74 * math.sin(math.radians(60 * k))) for k in range(6)]
    canvas.polygon(outer, color)
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).polygon([(canvas.px(x), canvas.px(y)) for x, y in inner], fill=255)
    canvas.image.paste(Image.new("RGBA", canvas.size, (0, 0, 0, 0)), (0, 0), mask)
    canvas.draw = ImageDraw.Draw(canvas.image)
    for offset in (-0.16, 0.22):
        y = cy + radius * offset
        w, t = radius * 0.42, radius * 0.17
        canvas.polygon([(cx - w, y + t), (cx, y - t), (cx + w, y + t), (cx + w, y + 2 * t), (cx, y), (cx - w, y + 2 * t)], color)
