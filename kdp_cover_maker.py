#!/usr/bin/env python3
"""KDP Cover Maker — print-ready full-wrap paperback covers, calculated for you.

The part of self-publishing that trips up almost every first-time KDP author
is the cover file: it is not just the front cover. KDP wants ONE file that
wraps the whole book — back cover + spine + front cover — with 0.125 inch
bleed on every outside edge, and a spine width that depends on your page
count and paper type. Get it wrong and KDP rejects the upload, or worse,
prints a cover where the spine text drifts onto the front.

This tool does the maths and renders the file:

  * spine width from page count + paper type (KDP's published factors)
  * full-wrap size with bleed, in inches and in pixels at 300 DPI
  * a designed cover: title, subtitle, author, badge pill, optional front
    artwork, back-cover blurb, spine text, and a clear barcode keep-out box
  * output as a print-ready PDF (exact page size) plus a PNG preview
  * an optional guide overlay preview so you can SEE the bleed, trim, spine
    and safe areas before you upload

Examples
--------
    # Just the numbers (no rendering)
    python3 kdp_cover_maker.py --calc --trim 8.5x11 --pages 60

    # A complete cover
    python3 kdp_cover_maker.py --title "Fun Vehicles" \\
        --subtitle "A Coloring Book for Kids Ages 4-8" \\
        --author "Stickman Color Studio" --badge "50+ Fun Pages" \\
        --trim 8.5x11 --pages 60 --paper white \\
        --blurb "Big, bold vehicles to colour..." -o fun-vehicles-cover

    # With your own front artwork
    python3 kdp_cover_maker.py --title "Cute Dinosaurs" \\
        --author "Stickman Color Studio" --front-art dino.png \\
        --trim 8.5x11 --pages 52 -o dino-cover

    # No book handy? Generate a sample cover + guide preview
    python3 kdp_cover_maker.py --demo

Notes
-----
Paperback only. Spine factors are KDP's published values; always sanity-check
the final size against KDP's own cover calculator/template for your exact
trim, paper and page count before publishing, because KDP can update its
specs. The barcode box is left blank on purpose: KDP prints the barcode there
(or you place your own ISBN barcode inside that area).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import textwrap

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    sys.exit("Pillow is required:  pip install Pillow")

DPI = 300
BLEED_IN = 0.125
SAFE_IN = 0.25  # keep important content this far inside the trim edge

# KDP published spine-width factors (inches of spine per page), paperback.
SPINE_FACTOR = {
    "white": 0.002252,   # black & white interior, white paper
    "cream": 0.0025,     # black & white interior, cream paper
    "color": 0.002347,   # colour interior paper
}

# Common KDP paperback trims (width x height, inches).
TRIM_PRESETS = {
    "5x8": (5.0, 8.0),
    "5.5x8.5": (5.5, 8.5),
    "6x9": (6.0, 9.0),
    "7x10": (7.0, 10.0),
    "8x10": (8.0, 10.0),
    "8.5x8.5": (8.5, 8.5),
    "8.5x11": (8.5, 11.0),
}

THEMES = {
    "sunny":   {"top": (255, 183, 71),  "bottom": (255, 107, 107),
                "ink": (43, 32, 64),    "accent": (255, 255, 255),
                "pill": (43, 32, 64),   "pill_ink": (255, 255, 255)},
    "ocean":   {"top": (56, 189, 248),  "bottom": (37, 99, 235),
                "ink": (255, 255, 255), "accent": (224, 242, 254),
                "pill": (255, 255, 255), "pill_ink": (30, 64, 175)},
    "forest":  {"top": (74, 222, 128),  "bottom": (21, 128, 61),
                "ink": (255, 255, 255), "accent": (220, 252, 231),
                "pill": (20, 83, 45),   "pill_ink": (255, 255, 255)},
    "grape":   {"top": (192, 132, 252), "bottom": (109, 40, 217),
                "ink": (255, 255, 255), "accent": (243, 232, 255),
                "pill": (255, 255, 255), "pill_ink": (91, 33, 182)},
    "paper":   {"top": (255, 251, 235), "bottom": (254, 243, 199),
                "ink": (69, 26, 3),     "accent": (146, 64, 14),
                "pill": (217, 119, 6),  "pill_ink": (255, 255, 255)},
}

FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
FONT_CANDIDATES_REGULAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


# ---------------------------------------------------------------- maths ---

def parse_trim(text: str) -> tuple[float, float]:
    """'8.5x11' -> (8.5, 11.0). Accepts presets and any WxH in inches."""
    key = text.strip().lower().replace(" ", "").replace('"', "")
    if key in TRIM_PRESETS:
        return TRIM_PRESETS[key]
    try:
        w, h = key.split("x")
        w, h = float(w), float(h)
    except (ValueError, AttributeError):
        raise ValueError(
            f"trim must look like 8.5x11 (got {text!r}); "
            f"presets: {', '.join(sorted(TRIM_PRESETS))}")
    if not (3.0 <= w <= 12.0 and 4.0 <= h <= 14.0):
        raise ValueError(f"trim {w}x{h} in is outside KDP paperback range")
    return w, h


def cover_dimensions(trim_w: float, trim_h: float, pages: int,
                     paper: str = "white") -> dict:
    """Full-wrap cover size for a KDP paperback.

    Layout, left to right:  bleed | back cover | spine | front cover | bleed
    Height:                 bleed + trim height + bleed
    """
    if paper not in SPINE_FACTOR:
        raise ValueError(f"paper must be one of {sorted(SPINE_FACTOR)}")
    if pages < 24:
        raise ValueError("KDP paperbacks need at least 24 pages")
    spine = pages * SPINE_FACTOR[paper]
    full_w = BLEED_IN + trim_w + spine + trim_w + BLEED_IN
    full_h = BLEED_IN + trim_h + BLEED_IN
    return {
        "trim_in": [trim_w, trim_h],
        "pages": pages,
        "paper": paper,
        "spine_in": round(spine, 4),
        "bleed_in": BLEED_IN,
        "full_cover_in": [round(full_w, 4), round(full_h, 4)],
        "full_cover_px_300dpi": [round(full_w * DPI), round(full_h * DPI)],
        # x-offsets (inches from the left edge of the file) of each panel
        "panels_in": {
            "back":  [BLEED_IN, BLEED_IN + trim_w],
            "spine": [round(BLEED_IN + trim_w, 4),
                      round(BLEED_IN + trim_w + spine, 4)],
            "front": [round(BLEED_IN + trim_w + spine, 4),
                      round(BLEED_IN + trim_w + spine + trim_w, 4)],
        },
        "spine_text_ok": spine >= 0.25,
        "warnings": _warnings(spine, pages),
    }


def _warnings(spine: float, pages: int) -> list[str]:
    out = []
    if spine < 0.25:
        out.append(
            f"Spine is only {spine:.3f} in wide — too narrow for spine text. "
            "Leave the spine blank (KDP also requires enough pages before "
            "spine text is allowed).")
    if pages % 2:
        out.append("Page count is odd — interiors are printed in sheets, "
                   "so KDP counts an even number of pages.")
    return out


# -------------------------------------------------------------- drawing ---

def _font(size_px: int, bold: bool = False, path: str | None = None):
    candidates = ([path] if path else []) + (
        FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REGULAR)
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return ImageFont.truetype(candidate, size_px)
    return ImageFont.load_default()


def _gradient(size: tuple[int, int], top, bottom) -> Image.Image:
    """Vertical gradient, built small and stretched (fast at 300 DPI)."""
    strip = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        strip.putpixel((0, y), tuple(
            round(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return strip.resize(size)


def _wrap(draw, text, font, max_width_px):
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width_px or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _fit_font(draw, text, max_width_px, start_px, bold=True, path=None):
    """Largest font (<= start_px) whose wrapped lines fit max_width_px."""
    size = start_px
    while size > 24:
        font = _font(size, bold=bold, path=path)
        longest_word = max(text.split(), key=len, default="")
        if draw.textlength(longest_word, font=font) <= max_width_px:
            return font, size
        size = int(size * 0.92)
    return _font(size, bold=bold, path=path), size


def _draw_centered(draw, lines, font, cx, y, fill, line_spacing=1.12):
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text((cx - w / 2, y), line, font=font, fill=fill)
        y += font.size * line_spacing
    return y


def _cover_fit(image: Image.Image, box_w: int, box_h: int) -> Image.Image:
    """Resize+crop so the image fills the box exactly (like CSS cover)."""
    scale = max(box_w / image.width, box_h / image.height)
    resized = image.resize(
        (math.ceil(image.width * scale), math.ceil(image.height * scale)),
        Image.LANCZOS)
    x = (resized.width - box_w) // 2
    y = (resized.height - box_h) // 2
    return resized.crop((x, y, x + box_w, y + box_h))


def render_cover(*, title, subtitle="", author="", badge="", blurb="",
                 bullets=(), trim_w=8.5, trim_h=11.0, pages=60,
                 paper="white", theme="sunny", front_art=None,
                 font_path=None, barcode_box=True) -> tuple[Image.Image, dict]:
    dims = cover_dimensions(trim_w, trim_h, pages, paper)
    W, H = dims["full_cover_px_300dpi"]
    t = THEMES[theme]
    img = _gradient((W, H), t["top"], t["bottom"])
    draw = ImageDraw.Draw(img, "RGBA")

    def px(inches):  # inches -> pixels
        return round(inches * DPI)

    bleed, safe = px(BLEED_IN), px(SAFE_IN)
    back_x0, back_x1 = (px(v) for v in dims["panels_in"]["back"])
    spine_x0, spine_x1 = (px(v) for v in dims["panels_in"]["spine"])
    front_x0, front_x1 = (px(v) for v in dims["panels_in"]["front"])
    front_cx = (front_x0 + front_x1) // 2
    front_text_w = (front_x1 - front_x0) - 2 * safe

    # Decorative soft circles on the front (kept inside the bleed-safe area
    # visually, but they may run off the trim edge — that is what bleed is for).
    for (cx, cy, r, alpha) in [
            (front_x1 - px(0.6), px(1.1), px(1.5), 46),
            (front_x0 + px(0.4), H - px(1.4), px(1.9), 36),
            (back_x0 + px(0.8), H - px(1.0), px(1.6), 32)]:
        draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                     fill=(255, 255, 255, alpha))

    # ---- front cover -----------------------------------------------------
    y = bleed + safe + px(0.35)
    if badge:
        font = _font(px(0.30), bold=True, path=font_path)
        tw = draw.textlength(badge.upper(), font=font)
        pad_x, pad_y = px(0.28), px(0.14)
        box = [front_cx - tw / 2 - pad_x, y,
               front_cx + tw / 2 + pad_x, y + font.size + 2 * pad_y]
        draw.rounded_rectangle(box, radius=(box[3] - box[1]) // 2,
                               fill=t["pill"] + (255,))
        draw.text((front_cx - tw / 2, y + pad_y - px(0.02)),
                  badge.upper(), font=font, fill=t["pill_ink"])
        y = box[3] + px(0.45)

    title_font, _ = _fit_font(draw, title, front_text_w, px(1.05),
                              bold=True, path=font_path)
    y = _draw_centered(draw, _wrap(draw, title, title_font, front_text_w),
                       title_font, front_cx, y, t["ink"])
    if subtitle:
        y += px(0.18)
        sub_font, _ = _fit_font(draw, subtitle, front_text_w, px(0.40),
                                bold=False, path=font_path)
        y = _draw_centered(
            draw, _wrap(draw, subtitle, sub_font, front_text_w),
            sub_font, front_cx, y, t["accent"]
            if theme == "paper" else t["ink"])

    if front_art:
        art = Image.open(front_art).convert("RGB")
        art_top = int(y + px(0.45))
        art_bottom = H - bleed - safe - px(1.05)  # leave room for author
        art_w = front_text_w
        art_h = max(px(1.0), art_bottom - art_top)
        fitted = _cover_fit(art, art_w, art_h)
        mask = Image.new("L", (art_w, art_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [0, 0, art_w, art_h], radius=px(0.18), fill=255)
        img.paste(fitted, (front_cx - art_w // 2, art_top), mask)
        draw = ImageDraw.Draw(img, "RGBA")

    if not front_art:
        # Gentle confetti so a text-only cover does not look unfinished.
        import random
        rng = random.Random(title or "cover")
        top = int(y + px(0.7))
        bottom = H - bleed - safe - px(1.3)
        if bottom > top:
            for _ in range(46):
                cx = rng.randint(front_x0 + safe, front_x1 - safe)
                cy = rng.randint(top, bottom)
                r = rng.randint(px(0.05), px(0.16))
                draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                             fill=(255, 255, 255, rng.randint(40, 110)))

    if author:
        font, _ = _fit_font(draw, author, front_text_w, px(0.42),
                            bold=True, path=font_path)
        _draw_centered(draw, [author], font, front_cx,
                       H - bleed - safe - px(0.62), t["ink"])

    # ---- spine ------------------------------------------------------------
    if dims["spine_text_ok"] and title:
        spine_w = spine_x1 - spine_x0
        font = _font(min(px(0.30), int(spine_w * 0.55)), bold=True,
                     path=font_path)
        label = f"{title}   ·   {author}" if author else title
        strip = Image.new("RGBA", (H, spine_w), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(strip)
        tw = sdraw.textlength(label, font=font)
        sdraw.text(((H - tw) / 2, (spine_w - font.size) / 2 - px(0.02)),
                   label, font=font, fill=t["ink"] + (255,))
        img.paste(strip.rotate(-90, expand=True), (spine_x0, 0),
                  strip.rotate(-90, expand=True))
        draw = ImageDraw.Draw(img, "RGBA")

    # ---- back cover -------------------------------------------------------
    back_cx = (back_x0 + back_x1) // 2
    back_text_w = (back_x1 - back_x0) - 2 * safe
    y = bleed + safe + px(0.45)
    if title:
        font, _ = _fit_font(draw, title, back_text_w, px(0.52),
                            bold=True, path=font_path)
        y = _draw_centered(draw, _wrap(draw, title, font, back_text_w),
                           font, back_cx, y, t["ink"]) + px(0.30)
    body_font = _font(px(0.27), bold=False, path=font_path)
    if blurb:
        for paragraph in blurb.split("\n"):
            if paragraph.strip():
                y = _draw_centered(
                    draw, _wrap(draw, paragraph.strip(), body_font,
                                back_text_w),
                    body_font, back_cx, y, t["ink"],
                    line_spacing=1.35) + px(0.18)
    for bullet in bullets:
        lines = _wrap(draw, f"★  {bullet}", body_font, back_text_w)
        y = _draw_centered(draw, lines, body_font, back_cx, y, t["ink"],
                           line_spacing=1.35) + px(0.10)

    if barcode_box:
        # KDP barcode area: 2 x 1.2 in, bottom-right of the back cover,
        # kept 0.25 in from the trim edges. Left blank for KDP's barcode.
        bw, bh = px(2.0), px(1.2)
        bx1, by1 = back_x1 - safe, H - bleed - safe
        draw.rounded_rectangle([bx1 - bw, by1 - bh, bx1, by1],
                               radius=px(0.06), fill=(255, 255, 255, 255))
        small = _font(px(0.16), bold=False, path=font_path)
        note = "BARCODE"
        draw.text((bx1 - bw / 2 - draw.textlength(note, font=small) / 2,
                   by1 - bh / 2 - small.size / 2),
                  note, font=small, fill=(120, 120, 120))

    return img, dims


def render_guides(cover: Image.Image, dims: dict) -> Image.Image:
    """Preview copy with bleed / trim / spine / safe guides drawn on top.

    Never upload this file — it exists so you can check the layout.
    """
    img = cover.copy()
    draw = ImageDraw.Draw(img, "RGBA")
    W, H = img.size
    bleed, safe = round(BLEED_IN * DPI), round(SAFE_IN * DPI)
    red, blue, green = (220, 38, 38), (37, 99, 235), (22, 163, 74)
    draw.rectangle([2, 2, W - 3, H - 3], outline=red, width=6)          # file edge
    draw.rectangle([bleed, bleed, W - bleed, H - bleed],
                   outline=red, width=4)                                 # trim
    for panel in ("back", "spine", "front"):
        x0, x1 = (round(v * DPI) for v in dims["panels_in"][panel])
        draw.line([x0, 0, x0, H], fill=blue, width=4)
        draw.line([x1, 0, x1, H], fill=blue, width=4)
        if panel != "spine":
            draw.rectangle([x0 + safe, bleed + safe,
                            x1 - safe, H - bleed - safe],
                           outline=green, width=3)                       # safe
    font = _font(64, bold=True)
    for text, x, colour in [("BACK", round(dims["panels_in"]["back"][0] * DPI) + 30, blue),
                            ("SPINE", round(dims["panels_in"]["spine"][0] * DPI) + 10, blue),
                            ("FRONT", round(dims["panels_in"]["front"][0] * DPI) + 30, blue)]:
        draw.text((x, 30), text, font=font, fill=colour)
    return img


# ------------------------------------------------------------------ CLI ---

def _save(img: Image.Image, out_base: str) -> tuple[str, str]:
    png_path = f"{out_base}.png"
    pdf_path = f"{out_base}.pdf"
    img.save(png_path, dpi=(DPI, DPI))
    # Pillow writes the PDF page at image_px / dpi inches = exact cover size.
    img.save(pdf_path, "PDF", resolution=float(DPI))
    return pdf_path, png_path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Render a print-ready KDP paperback full-wrap cover "
                    "(back + spine + front, with bleed) as PDF + PNG.")
    p.add_argument("--title", default="")
    p.add_argument("--subtitle", default="")
    p.add_argument("--author", default="")
    p.add_argument("--badge", default="", help='pill text, e.g. "50+ Fun Pages"')
    p.add_argument("--blurb", default="", help="back-cover description")
    p.add_argument("--bullet", action="append", default=[],
                   help="back-cover bullet (repeatable)")
    p.add_argument("--trim", default="8.5x11",
                   help="trim size in inches, e.g. 8.5x11, 6x9, 8x10")
    p.add_argument("--pages", type=int, default=60)
    p.add_argument("--paper", choices=sorted(SPINE_FACTOR), default="white")
    p.add_argument("--theme", choices=sorted(THEMES), default="sunny")
    p.add_argument("--front-art", default=None,
                   help="image to place on the front cover")
    p.add_argument("--font", default=None, help="path to a .ttf font file")
    p.add_argument("--no-barcode-box", action="store_true",
                   help="do not reserve the blank barcode area")
    p.add_argument("--guides", action="store_true",
                   help="also save a *_guides.png layout preview (do not upload)")
    p.add_argument("--calc", action="store_true",
                   help="only print the dimensions as JSON, render nothing")
    p.add_argument("--demo", action="store_true",
                   help="generate a sample cover (with guides) in ./demo-cover.*")
    p.add_argument("-o", "--out", default="cover",
                   help="output base name (writes <out>.pdf and <out>.png)")
    args = p.parse_args(argv)

    try:
        trim_w, trim_h = parse_trim(args.trim)
        dims = cover_dimensions(trim_w, trim_h, args.pages, args.paper)
    except ValueError as exc:
        p.error(str(exc))

    if args.calc:
        print(json.dumps(dims, indent=2))
        return 0

    if args.demo:
        args.title = args.title or "Fun Vehicles"
        args.subtitle = args.subtitle or "A Coloring Book for Kids Ages 4–8"
        args.author = args.author or "Stickman Color Studio"
        args.badge = args.badge or "50+ Fun Pages"
        args.blurb = args.blurb or (
            "Trucks, trains, planes and diggers — big bold outlines that "
            "little hands can colour with confidence.\n"
            "Every picture is printed on its own page, so markers "
            "won't spoil the next one.")
        args.bullet = args.bullet or [
            "Single-sided pages — no bleed-through worries",
            "Bold, simple outlines for ages 4–8",
            "Great for travel, rainy days and quiet time",
        ]
        if args.out == "cover":
            args.out = "demo-cover"
        args.guides = True

    if not args.title:
        p.error("--title is required (or use --demo / --calc)")

    cover, dims = render_cover(
        title=args.title, subtitle=args.subtitle, author=args.author,
        badge=args.badge, blurb=args.blurb, bullets=args.bullet,
        trim_w=trim_w, trim_h=trim_h, pages=args.pages, paper=args.paper,
        theme=args.theme, front_art=args.front_art, font_path=args.font,
        barcode_box=not args.no_barcode_box)
    pdf_path, png_path = _save(cover, args.out)

    print(f"Trim {trim_w}x{trim_h} in · {args.pages} pages · {args.paper} paper")
    print(f"Spine: {dims['spine_in']} in")
    print(f"Full cover: {dims['full_cover_in'][0]} x {dims['full_cover_in'][1]} in "
          f"({dims['full_cover_px_300dpi'][0]} x {dims['full_cover_px_300dpi'][1]} px @ 300 DPI)")
    for warning in dims["warnings"]:
        print(f"Warning: {warning}")
    print(f"Upload this to KDP:  {pdf_path}")
    print(f"Preview:             {png_path}")
    if args.guides:
        guides_path = f"{args.out}_guides.png"
        render_guides(cover, dims).save(guides_path, dpi=(DPI, DPI))
        print(f"Layout guides:       {guides_path}  (preview only — do not upload)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
