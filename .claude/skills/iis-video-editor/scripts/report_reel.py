#!/usr/bin/env python3
"""انفرادی کارکردگی رپورٹ — reusable student report reel (IIS Daharki).

One fixed template, driven by a JSON config:

{
  "number": "001",
  "name": "عاقب",
  "logo": "raw/logo.png",
  "speech": [{"file": "raw/VID_1.mp4", "in": 0, "out": null, "label": "تقریر"}],
  "broll": [
    {"file": "raw/quran.jpg", "label": "قرآن کریم کی کلاس", "at": 12.0, "dur": 3.5},
    {"file": "raw/clip.mp4",  "label": "کھیل کا میدان", "clip_in": 2}
  ],
  "formats": ["9x16", "1x1"],
  "out_dir": "projects/2026-12-17-report-001-aqib"
}

- speech: the student's own videos, joined; their audio is the whole soundtrack (no music).
- broll: photos/clips shown over the speech; "at" (seconds on the speech timeline) is optional —
  items without it are spaced evenly. Clip audio is not used.
- Speech stretches are cut every 2–5 s with alternating punch-ins so it never feels static.

Usage: report_reel.py config.json [--preview 20]   (preview = render only the first N seconds)
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
FONTS = os.path.join(ROOT, "brand", "fonts")
URDU_FONT = os.path.join(FONTS, "NotoNastaliqUrdu.ttf")
LATIN_FONT = os.path.join(FONTS, "Montserrat-Variable.ttf")

GREEN, GOLD, CREAM, WHITE = (10, 58, 42), (226, 186, 104), (252, 244, 225), (255, 255, 255)
INST_UR = "ادارہ علوم اسلامیہ ڈہرکی"
INST_EN = "INSTITUTE OF ISLAMIC STUDIES DAHARKI"
FPS = 30
INTRO, OUTRO = 3.2, 2.8
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".webp")


# ---------- helpers ----------
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(r.stderr[-3000:])
        raise SystemExit(f"ffmpeg failed: {' '.join(cmd[:8])} ...")


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                         capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    rot = 0
    for sd in v.get("side_data_list", []):
        rot = int(sd.get("rotation", 0) or 0)
    return {"dur": float(info["format"].get("duration", 0)),
            "has_audio": any(s["codec_type"] == "audio" for s in info["streams"]), "rotation": rot}


def ur(size):
    return ImageFont.truetype(URDU_FONT, size, layout_engine=ImageFont.Layout.RAQM)


def en(size, weight=b"Bold"):
    f = ImageFont.truetype(LATIN_FONT, size)
    f.set_variation_by_name(weight)
    return f


def text_c(draw, xy, text, font, fill, anchor="mm", **kw):
    kw.setdefault("direction", "rtl" if any("\u0600" <= c <= "\u06ff" for c in text) else None)
    if kw["direction"] is None:
        kw.pop("direction")
    draw.text(xy, text, font=font, fill=fill, anchor=anchor, **kw)


def fit(font_fn, text, max_w, size):
    while size > 12:
        f = font_fn(size)
        if f.getlength(text) <= max_w:
            return f
        size -= 2
    return font_fn(size)


def round_logo(logo_path, d):
    """Logo in a circle with a gold ring."""
    canvas = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    dr = ImageDraw.Draw(canvas)
    ring = max(4, d // 22)
    dr.ellipse([0, 0, d - 1, d - 1], fill=GOLD)
    dr.ellipse([ring, ring, d - 1 - ring, d - 1 - ring], fill=WHITE)
    inner = d - 2 * ring
    if logo_path and os.path.isfile(logo_path):
        lg = Image.open(logo_path).convert("RGBA")
        lg.thumbnail((int(inner * 0.86), int(inner * 0.86)), Image.LANCZOS)
        canvas.alpha_composite(lg, ((d - lg.width) // 2, (d - lg.height) // 2))
    else:  # placeholder until the real logo is supplied
        text_c(dr, (d // 2, d // 2), "IIS", en(d // 4), GREEN)
    mask = Image.new("L", (d, d), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, d - 1, d - 1], fill=255)
    canvas.putalpha(Image.composite(canvas.getchannel("A"), mask, mask))
    return canvas


# ---------- layout ----------
class Layout:
    def __init__(self, fmt):
        if fmt == "9x16":
            self.W, self.H = 1080, 1920
            self.top, self.bottom = 250, 190
            self.logo_d = 176
            self.fs = dict(title=62, name=50, inst_ur=54, inst_en=28, chip=52)
        else:  # 1x1
            self.W, self.H = 1080, 1080
            self.top, self.bottom = 170, 120
            self.logo_d = 124
            self.fs = dict(title=46, name=38, inst_ur=38, inst_en=22, chip=40)
        pad = 44 if fmt == "9x16" else 40
        self.border = 14
        self.radius = 44
        avail_h = self.H - self.top - self.bottom - 2 * pad
        self.fw = self.W - 2 * pad                     # frame outer size
        self.fh = avail_h
        self.fx, self.fy = pad, self.top + pad
        self.mw, self.mh = self.fw - 2 * self.border, self.fh - 2 * self.border   # media size
        self.mw -= self.mw % 2
        self.mh -= self.mh % 2
        self.mx, self.my = self.fx + self.border, self.fy + self.border


def make_template(L, cfg, out_png, mask_png):
    W, H = L.W, L.H
    im = Image.new("RGBA", (W, H), CREAM + (255,))
    d = ImageDraw.Draw(im)
    # subtle cream pattern dots
    for y in range(L.top + 20, H - L.bottom, 46):
        for x in range((y // 46) % 2 * 23, W, 46):
            d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(240, 226, 196, 255))
    # top strip
    d.rectangle([0, 0, W, L.top], fill=GREEN)
    d.rectangle([0, L.top - 6, W, L.top], fill=GOLD)
    logo = round_logo(cfg.get("logo"), L.logo_d)
    lx = W - L.logo_d - 36
    im.alpha_composite(logo, (lx, (L.top - L.logo_d) // 2))
    tx = lx - 36
    text_c(d, (tx, L.top * 0.36), f"انفرادی کارکردگی رپورٹ {cfg['number']}",
           fit(ur, f"انفرادی کارکردگی رپورٹ {cfg['number']}", tx - 40, L.fs["title"]), GOLD, anchor="rm")
    text_c(d, (tx, L.top * 0.74), f"طالب علم {cfg['name']}", ur(L.fs["name"]), CREAM, anchor="rm")
    # bottom strip
    d.rectangle([0, H - L.bottom, W, H], fill=GREEN)
    d.rectangle([0, H - L.bottom, W, H - L.bottom + 6], fill=GOLD)
    text_c(d, (W // 2, H - L.bottom * 0.62), INST_UR, ur(L.fs["inst_ur"]), CREAM)
    text_c(d, (W // 2, H - L.bottom * 0.2), INST_EN, en(L.fs["inst_en"]), GOLD)
    # white rounded frame with soft shadow
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([L.fx + 6, L.fy + 12, L.fx + L.fw + 6, L.fy + L.fh + 12],
                                         L.radius, fill=(10, 58, 42, 70))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    d.rounded_rectangle([L.fx, L.fy, L.fx + L.fw, L.fy + L.fh], L.radius, fill=WHITE)
    im.convert("RGB").save(out_png)
    # media mask (rounded)
    m = Image.new("L", (L.mw, L.mh), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, L.mw - 1, L.mh - 1], L.radius - L.border, fill=255)
    m.save(mask_png)


def make_chip(L, label, path):
    f = ur(L.fs["chip"])
    w = int(f.getlength(label)) + 2 * int(L.fs["chip"] * 0.9)
    h = int(L.fs["chip"] * 2.0)
    im = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([8, 12, w + 8, h + 10], h // 2, fill=(0, 0, 0, 90))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([8, 8, w + 8, h + 8], h // 2, fill=GOLD, outline=GREEN, width=3)
    text_c(d, (8 + w // 2, 8 + h // 2 + 2), label, f, GREEN)
    im.save(path)
    return im.size


def make_card(L, cfg, bg_frame, path, kind):
    W, H = L.W, L.H
    if bg_frame and os.path.isfile(bg_frame):
        bg = Image.open(bg_frame).convert("RGB")
        s = max(W / bg.width, H / bg.height)
        bg = bg.resize((math.ceil(bg.width * s), math.ceil(bg.height * s)))
        bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
        bg = bg.filter(ImageFilter.GaussianBlur(28))
    else:
        bg = Image.new("RGB", (W, H), GREEN)
    im = Image.blend(bg, Image.new("RGB", (W, H), GREEN), 0.62).convert("RGBA")
    # gold light
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = W // 2, int(H * 0.40)
    for r, a in ((int(W * 0.75), 40), (int(W * 0.5), 55), (int(W * 0.3), 70)):
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GOLD + (a,))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(120)))
    d = ImageDraw.Draw(im)
    sc = H / 1920 if H > W else H / 1300
    ld = int(300 * sc)
    im.alpha_composite(round_logo(cfg.get("logo"), ld), ((W - ld) // 2, int(H * 0.40 - ld * 0.95)))
    y = H * 0.40 + ld * 0.25
    if kind == "intro":
        text_c(d, (W // 2, y + 70 * sc), "انفرادی کارکردگی رپورٹ", ur(int(88 * sc)), GOLD)
        text_c(d, (W // 2, y + 250 * sc), cfg["number"], en(int(190 * sc), b"ExtraBold"), CREAM)
        d.rounded_rectangle([W // 2 - 90 * sc, y + 360 * sc, W // 2 + 90 * sc, y + 366 * sc], 3, fill=GOLD)
        text_c(d, (W // 2, y + 450 * sc), f"طالب علم {cfg['name']}", ur(int(76 * sc)), CREAM)
    else:
        text_c(d, (W // 2, y + 80 * sc), INST_UR, ur(int(80 * sc)), GOLD)
        text_c(d, (W // 2, y + 200 * sc), INST_EN, en(int(34 * sc)), CREAM)
        d.rounded_rectangle([W // 2 - 90 * sc, y + 260 * sc, W // 2 + 90 * sc, y + 266 * sc], 3, fill=GOLD)
        text_c(d, (W // 2, y + 340 * sc), "جزاکم اللہ خیرا", ur(int(60 * sc)), CREAM)
    im.convert("RGB").save(path)


# ---------- timeline ----------
def plan(cfg, speech_dur):
    """List of scenes (start, dur, kind, src, label, src_in) on the speech timeline."""
    broll = [dict(b) for b in cfg.get("broll", [])]
    free = [b for b in broll if b.get("at") is None]
    if free:  # space evenly, leaving the first 3 s to the speaker
        span = max(speech_dur - 6, 1)
        for i, b in enumerate(free):
            b["at"] = 3 + span * (i + 0.5) / len(free)
    for b in broll:
        b.setdefault("dur", 3.5)
        b["at"] = max(0.0, min(b["at"], speech_dur - b["dur"]))
    broll.sort(key=lambda b: b["at"])
    scenes, t, i, zoom = [], 0.0, 0, False
    speech_label = cfg.get("speech_label", "تقریر")
    while t < speech_dur - 0.05:
        if i < len(broll) and broll[i]["at"] <= t + 0.3:
            b = broll[i]
            dur = min(b["dur"], speech_dur - t)
            kind = "photo" if b["file"].lower().endswith(PHOTO_EXT) else "clip"
            scenes.append(dict(start=t, dur=dur, kind=kind, src=b["file"], label=b["label"],
                               src_in=b.get("clip_in", 0)))
            t += dur
            i += 1
            continue
        nxt = broll[i]["at"] if i < len(broll) else speech_dur
        seg = min(nxt - t, 3.0 + (len(scenes) % 3) * 0.8)       # 3.0 / 3.8 / 4.6 s rhythm
        if nxt - (t + seg) < 1.6:                               # don't leave a sliver
            seg = nxt - t
        scenes.append(dict(start=t, dur=seg, kind="speech", src=None, label=speech_label, zoom=zoom))
        zoom = not zoom
        t += seg
    return scenes


def build(cfg_path, preview=None):
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(cfg_path))
    rel = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    if cfg.get("logo"):
        cfg["logo"] = rel(cfg["logo"])
    for b in cfg.get("broll", []):
        b["file"] = rel(b["file"])
    out_dir = rel(cfg.get("out_dir", "."))
    work = os.path.join(out_dir, "_work")
    os.makedirs(work, exist_ok=True)

    # 1. speech track: join speech videos (video+audio), normalised
    parts = []
    for k, s in enumerate(cfg["speech"]):
        src = rel(s["file"])
        p = os.path.join(work, f"speech{k}.mp4")
        tin, tout = s.get("in", 0), s.get("out")
        cut = ["-ss", str(tin)] + (["-to", str(tout)] if tout else [])
        run(["ffmpeg", "-y", "-loglevel", "error", *cut, "-i", src,
             "-vf", f"scale=-2:1920:flags=lanczos,fps={FPS},format=yuv420p", "-c:v", "libx264", "-crf", "16",
             "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", p])
        parts.append(p)
    speech = os.path.join(work, "speech.mp4")
    with open(os.path.join(work, "speech.txt"), "w") as f:
        f.writelines(f"file '{p}'\n" for p in parts)
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(work, "speech.txt"),
         "-c", "copy", speech])
    sdur = probe(speech)["dur"]
    if preview:
        sdur = min(sdur, preview)
    scenes = plan(cfg, sdur)
    json.dump(scenes, open(os.path.join(work, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # audio: speaker only, cleaned and levelled
    audio = os.path.join(work, "audio.m4a")
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", speech, "-t", f"{sdur:.3f}", "-vn",
         "-af", "highpass=f=80,afftdn=nr=10:nf=-35,acompressor=threshold=-20dB:ratio=2.5:attack=15:release=200,"
                "loudnorm=I=-15:TP=-1.5:LRA=9",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", audio])
    first = os.path.join(work, "first.jpg")
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", speech, "-frames:v", "1", first])

    outputs = []
    for fmt in cfg.get("formats", ["9x16"]):
        L = Layout(fmt)
        tpl, mask = os.path.join(work, f"tpl_{fmt}.png"), os.path.join(work, f"mask_{fmt}.png")
        make_template(L, cfg, tpl, mask)
        intro_png, outro_png = os.path.join(work, f"intro_{fmt}.png"), os.path.join(work, f"outro_{fmt}.png")
        make_card(L, cfg, first, intro_png, "intro")
        make_card(L, cfg, first, outro_png, "outro")
        chips = {}
        clips = [card_clip(intro_png, INTRO, os.path.join(work, f"intro_{fmt}.mp4"), L, zoom_in=True)]
        for n, sc in enumerate(scenes):
            if sc["label"] not in chips:
                cp = os.path.join(work, f"chip_{fmt}_{len(chips)}.png")
                chips[sc["label"]] = (cp, make_chip(L, sc["label"], cp))
            clips.append(scene_clip(sc, speech, L, tpl, mask, chips[sc["label"]],
                                    os.path.join(work, f"s_{fmt}_{n:03d}.mp4")))
        clips.append(card_clip(outro_png, OUTRO, os.path.join(work, f"outro_{fmt}.mp4"), L, zoom_in=False))
        lst = os.path.join(work, f"list_{fmt}.txt")
        with open(lst, "w") as f:
            f.writelines(f"file '{c}'\n" for c in clips)
        name = f"IIS-Daharki_Report-{cfg['number']}_{fmt}{'_preview' if preview else ''}.mp4"
        out = os.path.join(out_dir, name)
        total = INTRO + sdur + OUTRO
        run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", audio,
             "-filter_complex", f"[1:a]adelay={int(INTRO * 1000)}:all=1,apad,afade=t=out:st={INTRO + sdur - 0.5:.2f}:d=0.5[a]",
             "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
        outputs.append(out)
        print("Done:", out)
    return outputs


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]


def card_clip(png, dur, out, L, zoom_in):
    z = "1+0.04*t/{d}" if zoom_in else "1.04-0.04*t/{d}"
    z = z.format(d=dur)
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", str(dur), "-i", png,
         "-vf", f"scale=w='trunc({L.W}*({z})/2)*2':h=-2:eval=frame,crop={L.W}:{L.H},"
                f"fade=t=in:st=0:d=0.35,fade=t=out:st={dur - 0.35}:d=0.35",
         *ENC, "-t", str(dur), out])
    return out


def scene_clip(sc, speech, L, tpl, mask, chip, out):
    mw, mh, dur = L.mw, L.mh, sc["dur"]
    cover = f"scale={mw}:{mh}:force_original_aspect_ratio=increase:flags=lanczos,crop={mw}:{mh}"
    if sc["kind"] == "speech":
        src = ["-ss", f"{sc['start']:.3f}", "-t", f"{dur:.3f}", "-i", speech]
        z = 1.12 if sc.get("zoom") else 1.0
        media = (f"[1:v]scale={int(mw * z) // 2 * 2}:{int(mh * z) // 2 * 2}:force_original_aspect_ratio=increase:"
                 f"flags=lanczos,crop={mw}:{mh}:(iw-{mw})/2:(ih-{mh})*0.35,setsar=1[m]")
    elif sc["kind"] == "photo":
        src = ["-loop", "1", "-t", f"{dur:.3f}", "-i", sc["src"]]
        # slow Ken Burns push-in
        media = (f"[1:v]scale={mw * 2}:{mh * 2}:force_original_aspect_ratio=increase,crop={mw * 2}:{mh * 2},"
                 f"zoompan=z='1+0.08*on/({dur * FPS})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                 f"d=1:s={mw}x{mh}:fps={FPS},setsar=1[m]")
    else:
        src = ["-ss", str(sc.get("src_in", 0)), "-t", f"{dur:.3f}", "-i", sc["src"]]
        media = f"[1:v]{cover},setsar=1[m]"
    chip_png, (cw, ch) = chip
    cx = L.fx + 40
    cy = L.fy + L.fh - ch // 2 - 8
    fc = ";".join([
        media,
        f"[2:v]format=gray[mk]",
        f"[m]fps={FPS},format=rgba[mr]", "[mr][mk]alphamerge[ma]",
        f"[0:v][ma]overlay={L.mx}:{L.my}[b]",
        f"[3:v]format=rgba,fade=t=in:st=0:d=0.25:alpha=1[cp]",
        f"[b][cp]overlay={cx}:{cy}:shortest=1,format=yuv420p[v]",
    ])
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", f"{dur:.3f}", "-i", tpl, *src,
         "-loop", "1", "-t", f"{dur:.3f}", "-i", mask, "-loop", "1", "-t", f"{dur:.3f}", "-i", chip_png,
         "-filter_complex", fc, "-map", "[v]", *ENC, "-t", f"{dur:.3f}", out])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--preview", type=float, help="render only the first N seconds of speech")
    a = ap.parse_args()
    build(a.config, a.preview)
