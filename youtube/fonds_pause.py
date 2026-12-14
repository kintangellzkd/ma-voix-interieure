"""Fonds animés verticaux pour les Shorts « Pause », un par message.

Rendus en 540x960 (doux, sans détail fin) puis agrandis en 1080x1920 par ffmpeg.
Chaque scène : image(t, duree, b) -> tableau float32 HxWx3 dans [0, 1], où b (0..1)
est le souffle : 1 = poumons pleins. L'image respire avec le guide.
"""
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H, FPS = 540, 960, 30
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)


def degrade(haut, bas, courbe=1.0, h=H):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None] ** courbe
    c = np.float32(haut) / 255 * (1 - t) + np.float32(bas) / 255 * t
    return np.repeat(c, W, axis=1)


def halo(img, cx, cy, r, coul, force):
    img += np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / r ** 2)[..., None] * np.float32(coul) / 255 * force


def bruit_periodique(rng, h, w, sigma, ratio=1.0):
    b = rng.standard_normal((h, w))
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.fftfreq(w)[None, :]
    f = np.exp(-(fx ** 2 * (w / sigma) ** 2 + fy ** 2 * (h / sigma * ratio) ** 2))
    t = np.real(np.fft.ifft2(np.fft.fft2(b) * f))
    return ((t - t.min()) / (t.max() - t.min())).astype(np.float32)


def vers_np(pil):
    return np.asarray(pil, np.float32)[..., :3] / 255


# 1 -------------------------------------------------------------- lever de soleil
class Lever:
    def __init__(self):
        rng = np.random.default_rng(1)
        self.hor = int(H * 0.60)
        xs = np.arange(W)
        m = sum(rng.uniform(6, 22) * np.sin(xs / W * np.pi * k + rng.uniform(0, 6)) for k in (1, 2.3, 4.1))
        self.crete = (self.hor - 28 - m).astype(np.int32)
        self.ondes = bruit_periodique(rng, H, W, 40, ratio=0.15)

    def image(self, t, d, b=0.0):
        p = t / d
        chaud = 0.55 + 0.45 * p
        ciel = degrade((30, 40, 80), (int(240 * chaud), int(150 * chaud + 40), int(110 * chaud)), 1.6,
                       h=self.hor)
        img = np.zeros((H, W, 3), np.float32)
        img[: self.hor] = ciel
        sy = self.hor - 10 - 200 * p - 70 * b              # le soleil monte, et plus encore à l'inspiration
        halo(img, W / 2, sy, 160 + 60 * b, (255, 170, 90), 0.5 + 0.25 * b)
        disque = np.clip(42 - np.hypot(X - W / 2, Y - sy), 0, 1.5)[..., None] / 1.5
        img = np.clip(img, 0, 1) * (1 - disque) + disque * np.float32([1.0, 0.97, 0.86])
        for x in range(W):                                  # montagnes au loin
            img[self.crete[x]: self.hor, x] = np.float32([0.16, 0.12, 0.16]) * (0.8 + 0.4 * p)
        # eau : reflet du ciel, assombri, avec une colonne de soleil qui scintille
        ref = img[self.hor - 1:: -1][: H - self.hor] * 0.55
        ond = np.roll(self.ondes, int(t * 20), axis=0)[: H - self.hor]
        col = np.exp(-((X[: H - self.hor] - W / 2) / (40 + 0.25 * Y[: H - self.hor])) ** 2)
        scint = col * np.clip(ond * 2.2 - 0.9, 0, 1) * (0.9 + 0.6 * b)
        img[self.hor:] = ref + scint[..., None] * np.float32([1.0, 0.8, 0.55])
        return np.clip(img * 0.85, 0, 1)


# 2 -------------------------------------------------------------- plume
class Plume:
    def __init__(self):
        rng = np.random.default_rng(2)
        L = 300
        im = Image.new("RGBA", (160, L + 20), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        pts = [(80 + 10 * np.sin(i / L * 2.5), 10 + i) for i in range(L)]
        for i in range(20, L - 10, 3):
            x, y = pts[i]
            larg = 62 * np.sin(np.pi * (i - 20) / (L - 30)) ** 0.7
            for s in (-1, 1):
                dr.line([(x, y), (x + s * larg, y - 34 + rng.uniform(-4, 4))], fill=(245, 240, 235, 150), width=2)
        dr.line(pts, fill=(250, 248, 240, 230), width=3)
        self.plume = im.filter(ImageFilter.GaussianBlur(0.8))
        self.bokeh = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(20, 60), rng.uniform(0.08, 0.2))
                      for _ in range(18)]

    def image(self, t, d, b=0.0):
        img = degrade((70, 60, 105), (175, 135, 150), 0.9)
        for bx, by, r, a in self.bokeh:
            halo(img, bx, (by - t * 8) % H, r * (1 + 0.4 * b), (255, 225, 230), a * (1 + b))
        base = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        ang = 25 * np.sin(t * 0.7)
        pl = self.plume.rotate(ang + 20, resample=Image.BICUBIC, expand=True)
        x = W / 2 + 90 * np.sin(t * 0.55) - pl.width / 2
        y = -60 + (H * 0.55) * t / d - 180 * b
        base.alpha_composite(pl, (int(x), int(y)))
        return np.clip(vers_np(base) * 0.85, 0, 1)


# 3 -------------------------------------------------------------- sablier
class Sablier:
    def image(self, t, d, b=0.0):
        img = degrade((30, 24, 22), (70, 50, 38))
        halo(img, W * 0.5, H * 0.80, 220 + 160 * b, (255, 190, 130), 0.25 + 0.55 * b)
        base = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
        dr = ImageDraw.Draw(base, "RGBA")
        cx, haut, bas, lg = W / 2, H * 0.64, H * 0.95, 120
        mil = (haut + bas) / 2
        p = 0.15 + 0.7 * t / d
        # sable du haut (triangle qui se vide) et du bas (tas qui monte)
        hs = (mil - haut - 12) * (1 - p)
        k = hs / (mil - haut)
        dr.polygon([(cx - lg * k, mil - hs - 6), (cx + lg * k, mil - hs - 6), (cx, mil - 6)], fill=(215, 175, 115))
        hb = (bas - mil - 14) * p
        dr.polygon([(cx - lg + 8, bas - 8), (cx + lg - 8, bas - 8), (cx + lg * 0.25, bas - 8 - hb),
                    (cx - lg * 0.25, bas - 8 - hb)], fill=(215, 175, 115))
        fl = 1 + 0.5 * np.sin(t * 40)
        dr.line([(cx, mil - 6), (cx, bas - 8 - hb)], fill=(225, 185, 125, 200), width=int(2 + fl))
        verre = [(cx - lg, haut), (cx + lg, haut), (cx + 8, mil), (cx + lg, bas), (cx - lg, bas), (cx - 8, mil)]
        dr.line(verre + [verre[0]], fill=(240, 225, 210, 150), width=3)
        for yy in (haut - 10, bas + 10):
            dr.rounded_rectangle([cx - lg - 22, yy - 9, cx + lg + 22, yy + 9], 5, fill=(95, 62, 40))
        return np.clip(vers_np(base) * 0.95, 0, 1)


# 4 -------------------------------------------------------------- ronds dans l'eau
class Ronds:
    def __init__(self):
        rng = np.random.default_rng(4)
        self.gouttes = [(t0, rng.uniform(0.2, 0.8) * W, rng.uniform(0.55, 0.9) * H)
                        for t0 in np.arange(0.5, 80, 4.5) + rng.uniform(0, 1.5, 18)]
        self.caust = bruit_periodique(rng, H, W, 8)

    def image(self, t, d, b=0.0):
        img = degrade((18, 52, 66), (8, 26, 36))
        c = np.roll(self.caust, (int(t * 6), int(t * 4)), axis=(0, 1))
        img += (np.clip(c * 2 - 1.0, 0, 1) * 0.06)[..., None] * np.float32([0.6, 0.9, 1.0])
        for t0, gx, gy in self.gouttes:
            a = t - t0
            if a < 0 or a > 9:
                continue
            dist = np.hypot(X - gx, (Y - gy) * 1.9)          # légère perspective
            for j in range(3):
                r = a * 55 - j * 28
                if r <= 0:
                    continue
                img += (np.exp(-((dist - r) / 5) ** 2) * 0.5 * np.exp(-a / 3.5) * (1 - 0.25 * j))[..., None] \
                    * np.float32([0.8, 0.95, 1.0])
        if b > 0.01:
            dist = np.hypot(X - W / 2, (Y - H * 0.70) * 1.9)
            for j, k in enumerate((1.0, 0.82, 0.64)):
                r = 30 + 230 * b * k
                img += (np.exp(-((dist - r) / 7) ** 2) * 0.55 * b * (1 - 0.25 * j))[..., None] \
                    * np.float32([0.85, 0.97, 1.0])
        return np.clip(img, 0, 1)


# 5 -------------------------------------------------------------- nuages
class Nuages:
    def __init__(self):
        rng = np.random.default_rng(5)
        self.n1 = bruit_periodique(rng, H, W * 2, 9, ratio=0.45)
        self.n2 = bruit_periodique(rng, H, W * 2, 4, ratio=0.45)

    def image(self, t, d, b=0.0):
        img = degrade((55, 105, 170), (165, 195, 225), 1.2)
        n = 0.6 * np.roll(self.n1, int(t * 14), axis=1)[:, :W] + 0.4 * np.roll(self.n2, int(t * 7), axis=1)[:, :W]
        a = np.clip((n - 0.5) * 3.5, 0, 1)[..., None]
        ombre = np.clip((n - 0.68) * 3, 0, 1)[..., None]
        nuage = np.float32([0.97, 0.97, 1.0]) * (1 - 0.25 * ombre)
        halo(img, W * 0.5, H * 0.14, 100 + 110 * b, (255, 230, 180), 0.55 * b)
        a = a * (1 - 0.45 * b)
        img = img * (1 - a) + nuage * a
        bande = 1 - 0.45 * np.exp(-((Y - H * 0.42) / 150) ** 2) - 0.3 * np.exp(-((Y - H * 0.62) / 120) ** 2)
        return np.clip(img * (0.78 + 0.14 * b) * bande[..., None], 0, 1)


# 6 -------------------------------------------------------------- tasse fumante
class Tasse:
    def __init__(self):
        self.rng = np.random.default_rng(6)
        self.vols = [(self.rng.uniform(0, 6), self.rng.uniform(-30, 30)) for _ in range(4)]

    def image(self, t, d, b=0.0):
        img = degrade((32, 24, 20), (78, 52, 36))
        halo(img, W * 0.85, H * 0.15, 300, (255, 200, 140), 0.22)
        halo(img, W * 0.5, H * 0.86, 230 + 120 * b, (255, 180, 110), 0.18 + 0.3 * b)
        base = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        cx, top = W / 2, H * 0.80
        vap = Image.new("L", (W, H), 0)
        dv = ImageDraw.Draw(vap)
        for ph, dx in self.vols:
            pts = []
            ht = H * (0.58 - 0.22 * b)
            for yy in np.arange(top - 10, ht, -6):
                hgt = (top - yy) / (top - ht)
                x = cx + dx * (1 - hgt) + 28 * hgt * np.sin(yy * 0.025 + t * 1.3 + ph)
                pts.append((x, yy))
            for i in range(len(pts) - 1):
                a = int((140 + 100 * b) * (1 - i / len(pts)) * min(1, i / 4 + 0.2))
                dv.line([pts[i], pts[i + 1]], fill=a, width=10)
        vap = vap.filter(ImageFilter.GaussianBlur(9))
        blanc = Image.new("RGBA", (W, H), (245, 235, 225, 0))
        blanc.putalpha(vap)
        base.alpha_composite(blanc)
        dr = ImageDraw.Draw(base)
        dr.ellipse([cx - 175, H * 0.955 - 18, cx + 175, H * 0.955 + 18], fill=(30, 20, 16))     # soucoupe
        dr.rounded_rectangle([cx - 115, top, cx + 115, H * 0.95], 40, fill=(222, 210, 195))   # tasse
        dr.ellipse([cx + 92, top + 30, cx + 168, top + 110], outline=(222, 210, 195), width=14)
        dr.ellipse([cx - 115, top - 18, cx + 115, top + 18], fill=(205, 192, 178))
        dr.ellipse([cx - 102, top - 12, cx + 102, top + 12], fill=(95, 55, 30))                 # thé
        return np.clip(vers_np(base) * 0.92, 0, 1)


SCENES = {"lever": Lever, "plume": Plume, "sablier": Sablier, "ronds": Ronds, "nuages": Nuages,
          "tasse": Tasse}


def pil(img):
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).convert("RGBA")


def lisse(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# 7 -------------------------------------------------------------- vague sur le sable
class Vague:
    def __init__(self):
        rng = np.random.default_rng(7)
        self.pas = []
        for k in range(9):                                  # empreintes en diagonale
            y = H * (0.97 - 0.035 * k)
            x = W * (0.30 + 0.05 * k) + (18 if k % 2 else -18)
            self.pas.append((x, y, 0.55 + 0.05 * k))
        self.ecume = bruit_periodique(rng, H, W, 25)

    def image(self, t, d, b=0.0):
        img = np.zeros((H, W, 3), np.float32)
        mer_h, sable_h = int(H * 0.36), int(H * 0.54)
        img[:mer_h] = degrade((95, 120, 160), (235, 190, 160), 1.2, h=mer_h)
        img[mer_h:sable_h] = degrade((60, 110, 140), (110, 160, 170), 1.0, h=sable_h - mer_h)
        img[sable_h:] = degrade((215, 190, 150), (190, 160, 120), 1.0, h=H - sable_h)
        halo(img, W * 0.5, mer_h - 20, 120, (255, 220, 170), 0.35)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        efface = lisse((t - d * 0.25) / (d * 0.5))           # hier s'efface peu à peu
        for x, y, s in self.pas:
            a = int(110 * (1 - efface))
            if a > 2:
                dr.ellipse([x - 9 * s * 1.6, y - 16 * s * 1.6, x + 9 * s * 1.6, y + 16 * s * 1.6], fill=(120, 95, 70, a))
        # la vague monte à l'inspiration et redescend à l'expiration
        front = sable_h + H * (0.04 + 0.30 * b) + 10 * np.sin(t * 0.9)
        xs = np.arange(0, W + 10, 10)
        bord = [(x, front + 9 * np.sin(x * 0.025 + t * 1.4)) for x in xs]
        dr.polygon([(0, sable_h)] + bord + [(W, sable_h)], fill=(120, 175, 185, 150))
        dr.line(bord, fill=(250, 250, 245, 220), width=5)
        img = vers_np(base.filter(ImageFilter.GaussianBlur(1.2)))
        return np.clip(img * 0.82, 0, 1)


# 8 -------------------------------------------------------------- bougie
class Bougie:
    def image(self, t, d, b=0.0):
        img = degrade((22, 16, 18), (55, 35, 28))
        cx, top = W / 2, H * 0.74
        fl = 1 + 0.06 * np.sin(t * 13) + 0.04 * np.sin(t * 7.3)
        hf = (58 + 34 * b) * fl
        halo(img, cx, top - hf * 0.6, 150 + 140 * b, (255, 170, 80), 0.45 + 0.5 * b)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        dr.rounded_rectangle([cx - 55, top, cx + 55, H * 0.97], 10, fill=(235, 225, 205, 255))
        dr.ellipse([cx - 55, top - 10, cx + 55, top + 10], fill=(245, 238, 222, 255))
        dr.line([(cx, top), (cx, top - 14)], fill=(40, 30, 25, 255), width=3)
        sw = 4 * np.sin(t * 2.1)
        for k, (coul, s) in enumerate((((255, 190, 90, 120), 1.0), ((255, 225, 150, 230), 0.7),
                                       ((255, 250, 225, 255), 0.4))):
            w, h = 18 * s * (1 + 0.2 * b), hf * s
            y0 = top - 12
            dr.polygon([(cx - w, y0 - h * 0.25), (cx + sw * s, y0 - h), (cx + w, y0 - h * 0.25),
                        (cx + w * 0.6, y0), (cx - w * 0.6, y0)], fill=coul)
        return np.clip(vers_np(base.filter(ImageFilter.GaussianBlur(1.5))), 0, 1)


# 9 -------------------------------------------------------------- pousse qui grandit
class Pousse:
    def image(self, t, d, b=0.0):
        img = degrade((40, 55, 45), (120, 140, 105))
        halo(img, W * 0.5, H * 0.30, 260, (255, 235, 180), 0.25 + 0.35 * b)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        sol = H * 0.90
        dr.ellipse([W * 0.15, sol - 30, W * 0.85, sol + 90], fill=(70, 50, 35, 255))
        croit = 0.35 + 0.65 * lisse(t / d)
        haut = (230 * croit) + 50 * b
        sw = 10 * np.sin(t * 0.8)
        pts = [(W / 2 + sw * (k / 20) ** 2, sol - 10 - haut * k / 20) for k in range(21)]
        dr.line(pts, fill=(95, 160, 80, 255), width=9)
        tx, ty = pts[-1]
        ouvre = 65 - 45 * b - 10 * croit                     # angle vers le haut : plus petit = feuilles ouvertes
        for s in (-1, 1):
            f = Image.new("RGBA", (140, 60), (0, 0, 0, 0))
            ImageDraw.Draw(f).ellipse([0, 8, 130, 52], fill=(120, 190, 95, 255))
            f = f.rotate(s * ouvre if s > 0 else 180 - ouvre, expand=True, resample=Image.BICUBIC)
            k = 0.55 + 0.45 * croit
            f = f.resize((int(f.width * k), int(f.height * k)))
            px = tx if s > 0 else tx - f.width
            base.alpha_composite(f, (int(px), int(ty - f.height / 2)))
        return np.clip(vers_np(base) * 0.9, 0, 1)


# 10 ------------------------------------------------------------- pierres sur l'eau
class Pierres:
    def __init__(self):
        rng = np.random.default_rng(10)
        self.eau = bruit_periodique(rng, H, W, 12)
        self.pierres = []
        for k in range(6):
            p = k / 5
            y = H * (0.95 - 0.32 * p)
            x = W * 0.5 + np.sin(k * 1.3) * (110 - 70 * p)
            r = 70 - 48 * p
            self.pierres.append((x, y, r))

    def image(self, t, d, b=0.0):
        img = degrade((20, 40, 50), (30, 70, 80))
        e = np.roll(self.eau, int(t * 10), axis=0)
        img += (np.clip(e * 2 - 1.2, 0, 1) * 0.10)[..., None]
        actif = min(5, int(t / d * 6))
        for k, (x, y, r) in enumerate(self.pierres):
            if k == actif:
                halo(img, x, y - 10, r * (2.2 + 1.5 * b), (255, 220, 160), 0.35 + 0.5 * b)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        for k, (x, y, r) in enumerate(self.pierres):
            c = (150, 140, 125) if k <= actif else (95, 95, 92)
            dr.ellipse([x - r, y - r * 0.42, x + r, y + r * 0.42], fill=c + (255,))
            dr.ellipse([x - r * 0.7, y - r * 0.38, x + r * 0.5, y - r * 0.05], fill=(min(c[0] + 30, 255),) * 3 + (110,))
        return np.clip(vers_np(base.filter(ImageFilter.GaussianBlur(1))), 0, 1)


# 11 ------------------------------------------------------------- lotus qui s'ouvre
class Lotus:
    def image(self, t, d, b=0.0):
        img = degrade((30, 25, 55), (25, 50, 70))
        cx, cy = W / 2, H * 0.80
        halo(img, cx, cy - 40, 150 + 120 * b, (255, 190, 220), 0.25 + 0.45 * b)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        for px, py, r in ((W * 0.18, H * 0.90, 70), (W * 0.84, H * 0.86, 55)):
            dr.ellipse([px - r, py - r * 0.35, px + r, py + r * 0.35], fill=(45, 90, 60, 255))
        ouvre = 0.35 + 0.35 * lisse(t / d) + 0.3 * b          # 0 = fermé, 1 = ouvert
        for couche, (n, L, coul) in enumerate(((8, 120, (225, 140, 175)), (6, 95, (240, 170, 200)),
                                              (5, 65, (250, 210, 225)))):
            for i in range(n):
                ang = (i - (n - 1) / 2) / ((n - 1) / 2) * (25 + 60 * ouvre) * (1 - 0.2 * couche)
                p = Image.new("RGBA", (L * 2, L * 2), (0, 0, 0, 0))
                ImageDraw.Draw(p).ellipse([L - 30, 0, L + 30, L], fill=coul + (235,))
                p = p.rotate(-ang, resample=Image.BICUBIC, center=(L, L))
                base.alpha_composite(p, (int(cx - L), int(cy - L)))
        return np.clip(vers_np(base.filter(ImageFilter.GaussianBlur(0.8))) * 0.95, 0, 1)


# 12 ------------------------------------------------------------- verre d'eau
class Verre:
    def __init__(self):
        rng = np.random.default_rng(12)
        self.bulles = [(rng.uniform(-60, 60), rng.uniform(0, 1), rng.uniform(3, 8), rng.uniform(0.6, 1.4))
                       for _ in range(40)]

    def image(self, t, d, b=0.0):
        img = degrade((150, 180, 200), (70, 100, 125))
        halo(img, W * 0.75, H * 0.2, 260, (255, 255, 235), 0.25)
        cx, haut, bas = W / 2, H * 0.62, H * 0.95
        halo(img, cx, (haut + bas) / 2, 160 + 80 * b, (200, 240, 255), 0.2 + 0.35 * b)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        lh, lb = 120, 95
        niv = haut + 45 - 12 * b
        k = (niv - haut) / (bas - haut)
        dr.polygon([(cx - lh + (lh - lb) * k, niv), (cx + lh - (lh - lb) * k, niv), (cx + lb, bas), (cx - lb, bas)],
                   fill=(120, 190, 230, 150))
        for x, y0, r, v in self.bulles:
            y = bas - ((y0 + t * 0.08 * v * (1 + 1.5 * b)) % 1) * (bas - niv)
            dr.ellipse([cx + x - r, y - r, cx + x + r, y + r], outline=(235, 250, 255, 200), width=2)
        dr.line([(cx - lh, haut), (cx - lb, bas), (cx + lb, bas), (cx + lh, haut)], fill=(240, 248, 255, 220), width=5)
        dr.line([(cx - lh * 0.8, haut + 20), (cx - lb * 0.82, bas - 20)], fill=(255, 255, 255, 120), width=8)
        return np.clip(vers_np(base.filter(ImageFilter.GaussianBlur(0.8))) * 0.82, 0, 1)


# 13 ------------------------------------------------------------- fenêtre et rideaux
class Fenetre:
    def __init__(self):
        rng = np.random.default_rng(13)
        self.n = bruit_periodique(rng, H, W * 2, 6, ratio=0.4)

    def image(self, t, d, b=0.0):
        mur = degrade((45, 38, 40), (70, 58, 55))
        x0, x1, y0, y1 = W * 0.12, W * 0.88, H * 0.52, H * 0.94
        ciel = degrade((110, 160, 210), (235, 215, 190), 1.0)
        nu = np.roll(self.n, int(t * 10), axis=1)[:, :W]
        a = np.clip((nu - 0.55) * 3, 0, 1)[..., None]
        ciel = ciel * (1 - a) + a * 0.97
        ciel *= 0.78 + 0.1 * b
        m = ((X > x0) & (X < x1) & (Y > y0) & (Y < y1))[..., None]
        img = np.where(m, ciel, mur)
        halo(img, W / 2, (y0 + y1) / 2, 200 + 100 * b, (255, 230, 190), 0.08 + 0.14 * b)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        dr.rectangle([x0, y0, x1, y1], outline=(225, 215, 200, 255), width=12)
        dr.line([(W / 2, y0), (W / 2, y1)], fill=(225, 215, 200, 255), width=8)
        dr.line([(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)], fill=(225, 215, 200, 255), width=8)
        larg = (W / 2 - x0 + 30) * (0.50 - 0.38 * b)        # les rideaux s'écartent à l'inspiration
        for s_ in (-1, 1):
            bord_ext = x0 - 30 if s_ < 0 else x1 + 30
            bord_int = bord_ext - s_ * larg
            vague = [(bord_int + 10 * np.sin(yy * 0.03 + t * 1.2), yy) for yy in np.linspace(y0 - 40, H, 14)]
            dr.polygon([(bord_ext, y0 - 40)] + vague + [(bord_ext, H)], fill=(150, 90, 80, 245))
        dr.rectangle([0, y0 - 52, W, y0 - 40], fill=(90, 60, 45, 255))
        return np.clip(vers_np(base.filter(ImageFilter.GaussianBlur(0.8))) * 0.9, 0, 1)


# 14 ------------------------------------------------------------- étoiles à l'aube
class Etoiles:
    def __init__(self):
        rng = np.random.default_rng(14)
        self.et = [(rng.uniform(0, W), rng.uniform(0, H * 0.8), rng.uniform(0.8, 2.2), rng.uniform(0, 6))
                   for _ in range(160)]
        xs = np.arange(W)
        self.crete = (H * 0.86 - sum(rng.uniform(8, 25) * np.sin(xs / W * np.pi * k + rng.uniform(0, 6))
                                     for k in (1, 2.4, 5))).astype(int)

    def image(self, t, d, b=0.0):
        img = degrade((10, 14, 40), (120, 80, 90), 1.4)
        halo(img, W / 2, H * 0.95, 260, (255, 170, 120), 0.25 + 0.15 * t / d)
        base = pil(img)
        dr = ImageDraw.Draw(base, "RGBA")
        for x, y, r, ph in self.et:
            a = int(np.clip((0.45 + 0.35 * np.sin(t * 1.7 + ph) + 0.5 * b) * 255, 0, 255))
            rr = r * (1 + 0.5 * b)
            dr.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 250, 235, a))
        cyc = (t % 9) / 1.2                                   # étoile filante toutes les 9 s
        if cyc < 1:
            sx, sy = W * 0.85 - cyc * 260, H * 0.12 + cyc * 120
            dr.line([(sx, sy), (sx + 90, sy - 42)], fill=(255, 255, 240, int(220 * (1 - cyc))), width=3)
        for x in range(W):
            dr.line([(x, self.crete[x]), (x, H)], fill=(18, 16, 28, 255))
        return np.clip(vers_np(base.filter(ImageFilter.GaussianBlur(0.7))), 0, 1)


SCENES.update({"vague": Vague, "bougie": Bougie, "pousse": Pousse, "pierres": Pierres, "lotus": Lotus,
               "verre": Verre, "fenetre": Fenetre, "etoiles": Etoiles})


def rendre(nom, duree, dst, souffle=lambda t: 0.0):
    sc = SCENES[nom]()
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-vf", "scale=1080:1920:flags=bicubic", "-c:v", "libx264", "-preset", "medium",
                          "-crf", "16", "-pix_fmt", "yuv420p", "-an", dst], stdin=subprocess.PIPE)
    for k in range(int(duree * FPS)):
        p.stdin.write((sc.image(k / FPS, duree, souffle(k / FPS)) * 255 + 0.5).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg a échoué")


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    planche = Image.new("RGB", (W * 6 // 2, H // 2))
    for i, nom in enumerate(SCENES):
        im = SCENES[nom]().image(20, 40)
        planche.paste(Image.fromarray((im * 255).astype(np.uint8)).resize((W // 2, H // 2)), (i * W // 2, 0))
    planche.save(f"{out}/fonds-pause.jpg", quality=88)
