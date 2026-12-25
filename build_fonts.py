#!/usr/bin/env python3
"""
Generate HD, razor-sharp, condensed Fallout 3 Cyrillic (Windows-1251, full Ukrainian)
.fnt + .tex fonts.

Key quality features:
- True 2x HD texel density: glyphs are rendered directly at 2x resolution into a
  1024x1024 .tex atlas while .fnt stores 1x logical screen quad metrics. On 1080p/1440p
  displays and the 3D Pip-Boy screen, DirectX samples crisp HD glyphs instead of
  upscaling blurry low-res bitmaps.
- Uses ARIALNB.TTF (Arial Narrow Bold) for thick, solid, high-contrast strokes
  similar to original Monofonto (~65% solid alpha) with zero Gaussian blur.
- Clean non-overlapping lead/trail metrics.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# (name, point_size, ttf_name, logical_px, scale_x, tracking, tex_scale, y_shift)
# Fonts 1-3 are Pip-Boy fonts (unchanged size, tighter tracking).
# Fonts 4-7 are in-game dialogs/terminals/HUD (scaled down 1.5x, vertically centered, tighter tracking).
# Font 8 is Main Menu (scaled down, narrower, vertically centered, tighter tracking).
FONT_SPECS = [
    ("UKR_Glow_Monofonto_Large", 31.0, "ARIALNB.TTF", 25, 0.88, -0.6, 2.0, 0.0),
    ("UKR_Monofonto_Large", 31.0, "ARIALNB.TTF", 24, 0.86, -0.6, 2.0, 0.0),
    ("UKR_Glow_Monofonto_Medium", 26.0, "ARIALNB.TTF", 22, 0.86, -0.6, 2.0, 0.0),
    ("UKR_Monofonto_VeryLarge02_Dialogs2", 24.0, "ARIALNB.TTF", 19, 0.90, -0.8, 2.0, 0.5),
    ("UKR_Fixedsys_Comp_uniform_width", 17.0, "consolab.ttf", 15, 0.82, -0.8, 2.0, 1.5),
    ("UKR_Glow_Monofonto_VL_Dialogs", 23.0, "ARIALNB.TTF", 19, 0.90, -0.8, 2.0, 0.5),
    ("UKR_Baked-in_Monofonto_Large", 24.0, "ARIALNB.TTF", 19, 0.80, -1.2, 2.0, 3.5),
    ("UKR_Glow_Futura_Caps_Large", 34.0, "ARIALNB.TTF", 27, 0.72, -1.5, 2.0, 3.5),
]

WIN_FONTS_DIR = Path(r"C:\Windows\Fonts")
ATLAS_SIZE = 1024


def cp1251_char(byte_val: int) -> str | None:
    if byte_val < 0x20 or byte_val == 0x7F:
        return None
    try:
        return bytes([byte_val]).decode("cp1251")
    except UnicodeDecodeError:
        return None


def sharpen_alpha(img: Image.Image) -> Image.Image:
    """Crisp alpha ramp with solid white RGB for clean Pip-Boy/HUD tinting."""
    _, _, _, a = img.split()
    a = a.point(lambda v: 0 if v < 28 else min(255, int((v - 28) * 1.35)))
    white = Image.new("L", img.size, 255)
    return Image.merge("RGBA", (white, white, white, a))


def build_font_pair(
    name: str,
    point_size: float,
    ttf_name: str,
    logical_px: int,
    scale_x: float,
    tracking: float,
    tex_scale: float,
    y_shift: float,
    out_dir: Path,
) -> tuple[Path, Path]:
    ttf_path = WIN_FONTS_DIR / ttf_name
    hi_px = int(round(logical_px * tex_scale))
    font_hi = ImageFont.truetype(str(ttf_path), hi_px)

    atlas = Image.new("RGBA", (ATLAS_SIZE, ATLAS_SIZE), (0, 0, 0, 0))
    glyph_records: list[tuple[float, ...]] = [(0.0,) * 14] * 256

    cursor_x = 2
    cursor_y = 2
    row_height = 0

    space_adv = (font_hi.getlength(" ") / tex_scale) * scale_x * 0.72
    if space_adv < 3.0:
        space_adv = logical_px * 0.28

    for b in range(256):
        if b == 0x20:
            glyph_records[b] = (
                0.0,
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                0.0, 0.0, 0.0, float(round(space_adv, 2)), 0.0,
            )
            continue

        ch = cp1251_char(b)
        if ch is None:
            continue

        raw_adv = font_hi.getlength(ch) / tex_scale
        bbox = font_hi.getbbox(ch, anchor="ls")
        if bbox is None:
            continue
        left_hi, top_hi, right_hi, bottom_hi = bbox
        gw_hi = right_hi - left_hi
        gh_hi = bottom_hi - top_hi
        if gw_hi <= 0 or gh_hi <= 0:
            adv = max(1.0, raw_adv * scale_x + tracking)
            glyph_records[b] = (
                0.0,
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                0.0, 0.0, 0.0, float(round(adv, 2)), 0.0,
            )
            continue

        pad_hi = 2
        hi_w = gw_hi + pad_hi * 2
        hi_h = gh_hi + pad_hi * 2

        hi_cell = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(hi_cell)
        draw.text(
            (pad_hi - left_hi, pad_hi - top_hi),
            ch,
            font=font_hi,
            fill=(255, 255, 255, 255),
            anchor="ls",
        )

        # Store FULL HD resolution in the .tex atlas (only apply mild scale_x if < 1.0)
        tex_w = max(1, int(round(hi_w * scale_x))) if scale_x < 0.999 else hi_w
        tex_h = hi_h
        cell = hi_cell.resize((tex_w, tex_h), Image.Resampling.LANCZOS) if tex_w != hi_w else hi_cell
        cell = sharpen_alpha(cell)

        if cursor_x + tex_w + 3 > ATLAS_SIZE:
            cursor_x = 2
            cursor_y += row_height + 3
            row_height = 0
        if cursor_y + tex_h + 3 > ATLAS_SIZE:
            raise RuntimeError(f"Atlas overflow for font {name} at byte 0x{b:02X}")

        atlas.paste(cell, (cursor_x, cursor_y), cell)

        # UV coordinates map the FULL HD glyph in the 1024x1024 .tex
        u0 = cursor_x / ATLAS_SIZE
        v0 = cursor_y / ATLAS_SIZE
        u1 = (cursor_x + tex_w) / ATLAS_SIZE
        v1 = (cursor_y + tex_h) / ATLAS_SIZE

        # Logical 1x quad dimensions in Fallout 3 UI space
        log_w = tex_w / tex_scale
        log_h = tex_h / tex_scale
        scaled_left = ((left_hi - pad_hi) / tex_scale) * scale_x
        adv = max(log_w - 2.0, raw_adv * scale_x + tracking)
        lead = scaled_left
        trail = adv - scaled_left - log_w
        y_offset = (pad_hi - top_hi) / tex_scale - y_shift

        glyph_records[b] = (
            0.0,
            u0, v0,
            u1, v0,
            u0, v1,
            u1, v1,
            float(round(log_w, 2)),
            float(round(log_h, 2)),
            float(round(lead, 2)),
            float(round(trail, 2)),
            float(round(y_offset, 2)),
        )

        cursor_x += tex_w + 3
        if tex_h > row_height:
            row_height = tex_h

    tex_name = f"{name}_0_Lod_A"
    tex_path = out_dir / f"{tex_name}.tex"
    tex_bytes = struct.pack("<ii", ATLAS_SIZE, ATLAS_SIZE) + atlas.tobytes("raw", "RGBA")
    tex_path.write_bytes(tex_bytes)

    fnt_path = out_dir / f"{name}.fnt"
    tex_name_b = tex_name.encode("ascii")[:283].ljust(284, b"\x00")
    buf = bytearray()
    buf += struct.pack("<fii", float(point_size), 1, 1)
    buf += tex_name_b
    for rec in glyph_records:
        buf += struct.pack("<14f", *rec)
    assert len(buf) == 14632, f"Unexpected FNT size: {len(buf)}"
    fnt_path.write_bytes(buf)

    return fnt_path, tex_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 2x HD crisp bold condensed Ukrainian Fallout 3 fonts.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("output/fonts"),
        help="Output directory for .fnt and .tex files.",
    )
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for name, pt, ttf, lpx, sx, trk, tscale, ysh in FONT_SPECS:
        fnt_p, tex_p = build_font_pair(name, pt, ttf, lpx, sx, trk, tscale, ysh, args.out_dir)
        print(
            f"Generated {fnt_p.name:40s} (ttf={ttf}, log_px={lpx}, hd={tscale}x, sx={sx}, trk={trk}, ysh={ysh}) "
            f"+ {tex_p.name}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
