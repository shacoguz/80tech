"""CityCo uygulama simgesini (assets/cityco.ico) üretir.

Tasarım, arayüzdeki marka kimliğinden alınmıştır: koyu lacivert zemin (açılış ekranı), zümrüt → gök mavisi
geçişli "c" harfi (başlık geçişi) ve konum noktası. Yalnızca simgeyi yeniden üretmek için gerekir (Pillow);
uygulamanın çalışma bağımlılığı değildir:  python scripts/windows/make_icon.py
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "cityco.ico"
S = 1024  # süper örnekleme tuvali

NAVY_TOP = (6, 18, 44)
NAVY_BOTTOM = (4, 52, 64)
EMERALD = (16, 185, 129)
SKY = (56, 189, 248)


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def vertical_gradient(size, top, bottom):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        c = lerp(top, bottom, y / (size - 1))
        for x in range(size):
            px[x, y] = c
    return img


def diagonal_gradient(size, a, b):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = min(1.0, max(0.0, (x + (size - y)) / (2 * size)))
            px[x, y] = lerp(a, b, t)
    return img


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return m


def build() -> Image.Image:
    base = vertical_gradient(S, NAVY_TOP, NAVY_BOTTOM).convert("RGBA")

    # Hafif ufuk parıltısı (açılış ekranındaki dünya görseline gönderme)
    glow = Image.new("L", (S, S), 0)
    ImageDraw.Draw(glow).ellipse((-S * 0.35, S * 0.62, S * 1.35, S * 1.9), fill=150)
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.06))
    base = Image.composite(Image.new("RGBA", (S, S), (16, 185, 129, 255)), base,
                           glow.point(lambda v: int(v * 0.35)))

    # "c" harfi: kalın yay, açıklığı sağda
    ring = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(ring)
    cx, cy, r_out, width = S * 0.47, S * 0.5, S * 0.33, S * 0.135
    box = (cx - r_out, cy - r_out, cx + r_out, cy + r_out)
    d.arc(box, start=40, end=320, fill=255, width=int(width))
    # yuvarlatılmış uçlar
    r_mid = r_out - width / 2
    for ang in (40, 320):
        a = math.radians(ang)
        ex, ey = cx + r_mid * math.cos(a), cy + r_mid * math.sin(a)
        d.ellipse((ex - width / 2, ey - width / 2, ex + width / 2, ey + width / 2), fill=255)

    # konum noktası (c'nin açıklığında)
    dot_r = S * 0.075
    dx, dy = cx + r_out * 0.95, cy
    d.ellipse((dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r), fill=255)

    fg = diagonal_gradient(S, EMERALD, SKY).convert("RGBA")
    shadow = ring.filter(ImageFilter.GaussianBlur(S * 0.02)).point(lambda v: int(v * 0.55))
    base = Image.composite(Image.new("RGBA", (S, S), (0, 0, 0, 255)), base,
                           ImageChops.offset(shadow, 0, int(S * 0.012)))
    base = Image.composite(fg, base, ring)

    # parlak çekirdek (nokta içinde)
    core = Image.new("L", (S, S), 0)
    cr = dot_r * 0.42
    ImageDraw.Draw(core).ellipse((dx - cr, dy - cr, dx + cr, dy + cr), fill=255)
    base = Image.composite(Image.new("RGBA", (S, S), (240, 253, 250, 255)), base, core)

    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(base, (0, 0), rounded_mask(S, int(S * 0.22)))
    return out


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    art = build()
    sizes = [256, 128, 64, 48, 32, 24, 16]
    art.resize((256, 256), Image.LANCZOS).save(OUT, format="ICO", sizes=[(s, s) for s in sizes])
    art.resize((512, 512), Image.LANCZOS).save(OUT.with_suffix(".png"))
    print(f"yazıldı: {OUT}")


if __name__ == "__main__":
    main()
