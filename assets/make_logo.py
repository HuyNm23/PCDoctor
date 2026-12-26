"""Tạo logo TH² (assets/logo.png + assets/logo.ico). Chạy: python assets/make_logo.py"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024  # vẽ to rồi thu nhỏ cho mịn


def font(size):
    for name in ("seguibl.ttf", "segoeuib.ttf", "arialbd.ttf"):
        p = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make():
    # Nền gradient chéo xanh dương -> tím
    grad = Image.new("RGB", (S, S))
    px = grad.load()
    c1, c2 = (37, 99, 235), (139, 61, 255)
    for y in range(S):
        for x in range(S):
            t = (x + y) / (2 * S - 2)
            px[x, y] = tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))

    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((24, 24, S - 24, S - 24), radius=220, fill=255)
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    # Viền sáng nhẹ phía trên
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse((-200, -620, S + 200, 430), fill=(255, 255, 255, 38))
    img = Image.alpha_composite(img, Image.composite(gloss, Image.new("RGBA", (S, S)), mask))

    # Chữ TH + số mũ 2
    big, small = font(420), font(230)
    d = ImageDraw.Draw(img)
    tw = d.textbbox((0, 0), "TH", font=big)
    sw = d.textbbox((0, 0), "2", font=small)
    w_th, w_2 = tw[2] - tw[0], sw[2] - sw[0]
    gap = 18
    x0 = (S - (w_th + gap + w_2)) // 2 - tw[0]
    y0 = (S - (tw[3] - tw[1])) // 2 - tw[1] + 20

    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.text((x0 + 10, y0 + 16), "TH", font=big, fill=(10, 10, 40, 150))
    sx = x0 + tw[2] + gap - sw[0]
    sy = y0 + tw[1] - sw[1] - 30
    sd.text((sx + 8, sy + 12), "2", font=small, fill=(10, 10, 40, 150))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(14)))

    d = ImageDraw.Draw(img)
    d.text((x0, y0), "TH", font=big, fill="white")
    d.text((sx, sy), "2", font=small, fill=(255, 214, 102))

    png = img.resize((512, 512), Image.LANCZOS)
    png.save(os.path.join(HERE, "logo.png"))
    img.save(os.path.join(HERE, "logo.ico"),
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("OK:", HERE)


if __name__ == "__main__":
    make()
