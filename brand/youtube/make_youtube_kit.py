#!/usr/bin/env python3
"""YouTube channel art for IIS Daharki: profile (800x800), banner (2560x1440), watermark (150x150).

Re-run after the real logo is placed at brand/logo/logo.png — it replaces the IIS monogram.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(ROOT, "brand", "fonts")
LOGO = os.path.join(ROOT, "brand", "logo", "logo.png")
GREEN, DEEP, GOLD, CREAM = (10, 58, 42), (6, 38, 27), (226, 186, 104), (252, 244, 225)
NAME_UR = "ادارہ علوم اسلامیہ ڈہرکی"
NAME_EN = "INSTITUTE OF ISLAMIC STUDIES DAHARKI"
TAG_UR = "قرآن · علم · تربیت"
TAG_EN = "Quran  ·  Knowledge  ·  Character"


def ur(size):
    return ImageFont.truetype(os.path.join(FONTS, "NotoNastaliqUrdu.ttf"), size, layout_engine=ImageFont.Layout.RAQM)


def en(size, w=b"Bold"):
    f = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Variable.ttf"), size)
    f.set_variation_by_name(w)
    return f


def text(d, xy, s, font, fill, anchor="mm", spacing=0):
    rtl = any("\u0600" <= c <= "\u06ff" for c in s)
    if spacing and not rtl:  # letter-spaced Latin
        total = sum(font.getlength(c) for c in s) + spacing * (len(s) - 1)
        x = xy[0] - total / 2
        for c in s:
            d.text((x, xy[1]), c, font=font, fill=fill, anchor="lm")
            x += font.getlength(c) + spacing
        return
    d.text(xy, s, font=font, fill=fill, anchor=anchor, **({"direction": "rtl"} if rtl else {}))


def star_pattern(w, h, tile, color, width=2):
    """Islamic 8-point star lattice (two rotated squares per cell)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = tile * 0.42
    for cy in range(0, h + tile, tile):
        for cx in range(0, w + tile, tile):
            for rot in (0, 45):
                pts = [(cx + r * math.cos(math.radians(a + rot)), cy + r * math.sin(math.radians(a + rot)))
                       for a in (45, 135, 225, 315)]
                d.polygon(pts, outline=color, width=width)
            d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=color)
    return im


def emblem(d_px):
    """Round emblem: gold ring + logo, or an IIS monogram until the logo arrives."""
    s = 4  # supersample
    D = d_px * s
    im = Image.new("RGBA", (D, D), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse([0, 0, D - 1, D - 1], fill=GOLD)
    ring = D // 26
    dr.ellipse([ring, ring, D - 1 - ring, D - 1 - ring], fill=GREEN)
    inner = D - 2 * ring
    if os.path.isfile(LOGO):
        dr.ellipse([ring * 2, ring * 2, D - 1 - ring * 2, D - 1 - ring * 2], fill=CREAM)
        lg = Image.open(LOGO).convert("RGBA")
        lg.thumbnail((int(inner * 0.78), int(inner * 0.78)), Image.LANCZOS)
        im.alpha_composite(lg, ((D - lg.width) // 2, (D - lg.height) // 2))
    else:
        pat = star_pattern(D, D, D // 6, GOLD + (38,), width=s * 2)
        mask = Image.new("L", (D, D), 0)
        ImageDraw.Draw(mask).ellipse([ring, ring, D - 1 - ring, D - 1 - ring], fill=255)
        im.paste(pat, (0, 0), Image.composite(pat.getchannel("A"), Image.new("L", (D, D), 0), mask))
        dr = ImageDraw.Draw(im)
        dr.ellipse([ring * 3, ring * 3, D - 1 - ring * 3, D - 1 - ring * 3], outline=GOLD + (150,), width=s * 3)
        text(dr, (D // 2, int(D * 0.44)), "IIS", en(int(D * 0.30), b"ExtraBold"), GOLD)
        text(dr, (D // 2, int(D * 0.70)), "ڈہرکی", ur(int(D * 0.11)), CREAM)
    return im.resize((d_px, d_px), Image.LANCZOS)


def profile():
    im = Image.new("RGBA", (800, 800), GREEN + (255,))
    im.alpha_composite(emblem(800))
    im.convert("RGB").save(os.path.join(HERE, "profile_800x800.png"))


def watermark():
    emblem(150).save(os.path.join(HERE, "watermark_150x150.png"))


def banner():
    W, H = 2560, 1440
    im = Image.new("RGBA", (W, H), DEEP + (255,))
    # soft radial green light toward the centre
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W // 2 - 1100, H // 2 - 600, W // 2 + 1100, H // 2 + 600], fill=GREEN + (255,))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(220)))
    im.alpha_composite(star_pattern(W, H, 150, GOLD + (26,), width=2))
    # gold light behind the text
    g2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(g2).ellipse([W // 2 - 520, H // 2 - 170, W // 2 + 520, H // 2 + 170], fill=GOLD + (60,))
    im.alpha_composite(g2.filter(ImageFilter.GaussianBlur(140)))
    d = ImageDraw.Draw(im)
    # safe area (all devices): 1546 x 423 centred -> x 507..2053, y 508..931
    cy = H // 2
    for y in (cy - 238, cy + 236):  # gold rules just outside the safe text block
        d.rectangle([W // 2 - 900, y, W // 2 + 900, y + 3], fill=GOLD + (200,))
        for x in (W // 2 - 900, W // 2 + 900):
            d.regular_polygon((x, y + 1, 12), 4, rotation=45, fill=GOLD)
    em = 300
    im.alpha_composite(emblem(em), (530, cy - em // 2))
    tx = 530 + em + (2053 - 530 - em) // 2 + 10
    text(d, (tx, cy - 70), NAME_UR, ur(112), GOLD)
    text(d, (tx, cy + 78), NAME_EN, en(40), CREAM, spacing=5)
    text(d, (tx, cy + 152), TAG_EN, en(30, b"Medium"), GOLD + (230,))
    im.convert("RGB").save(os.path.join(HERE, "banner_2560x1440.png"), quality=95)
    # check image with the device safe areas drawn in
    chk = im.copy()
    c = ImageDraw.Draw(chk)
    c.rectangle([507, 508, 2053, 931], outline=(255, 0, 0, 255), width=4)        # all devices
    c.rectangle([0, 508, W, 931], outline=(0, 160, 255, 255), width=3)          # desktop max
    chk.convert("RGB").resize((1280, 720)).save(os.path.join(HERE, "_check_banner_safe_area.jpg"))


if __name__ == "__main__":
    profile()
    banner()
    watermark()
    print("ok")
