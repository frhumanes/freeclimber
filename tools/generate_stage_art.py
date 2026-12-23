#!/usr/bin/env python3
"""Genera los gráficos del escenario, el menú y el marcador con un estilo unificado.

Estilo de referencia: la escaladora (cel shading anime) -> contorno oscuro
fino, color plano con una sombra dura, luz desde arriba a la derecha y sombra
proyectada hacia la izquierda.

Uso:   python3 tools/generate_stage_art.py [directorio_salida]
Requiere pycairo, numpy y Pillow (solo para generar; el juego no los necesita).

GEOMETRÍA QUE NO SE DEBE ROMPER (celda de 256x224, el mismo lienzo siempre):
  - Hueco de la ventana: x 63..191, y 28..137.
  - Los guantes agarran en y=138 y los pies apoyan en y=131: ahí está la
    cornisa (alféizar), continua entre celdas para los pasos laterales.
  - A medio paso la mano llega a y=26: ahí está el dintel.
  - glass.png se desliza 112 px (media celda): su dibujo solo puede ocupar
    y 26..137 para no asomar por la ventana del piso superior.
"""

import math
import os
import random
import sys

import cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 3  # supermuestreo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "freeclimber", "data", "images", "stages", "default")
IMAGES = os.path.join(ROOT, "freeclimber", "data", "images")
COMMON = os.path.join(IMAGES, "common")
MENU = os.path.join(IMAGES, "menu")
CLIMBER = os.path.join(IMAGES, "climber")
FONT = os.path.join(ROOT, "freeclimber", "data", "fonts", "TUFFY.TTF")

# --- Paleta -----------------------------------------------------------------
INK = "#2b1a1e"
BRICK, BRICK_D, BRICK_L, MORTAR = "#d98a6c", "#cd7b5f", "#e39a7b", "#b96a52"
BRICK_SH = "#a8584a"
STONE, STONE_D, STONE_L = "#f3e3c3", "#cfae8c", "#fff7e2"
ROOF, ROOF_D, ROOF_L = "#b5443c", "#8a2c33", "#d8654e"
GOLD, GOLD_D, GOLD_L = "#ffc933", "#e0881c", "#fff0a0"
GLASS, GLASS_D, GLASS_L = "#4fb4ea", "#2f8fd0", "#a8e4ff"
WOOD, WOOD_D, WOOD_L = "#a4581c", "#74380f", "#c97a34"
LEAF, LEAF_D, LEAF_L = "#4fae4a", "#2c7a40", "#8fd564"
RED, RED_D, RED_L = "#e5272e", "#a5132b", "#ff7a6b"
STEEL, STEEL_D, STEEL_L = "#8d9ab0", "#5f6b86", "#c9d3e2"


def rgb(c, a=1.0):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def mix(a, b, t):
    A, B = rgb(a), rgb(b)
    return "#%02x%02x%02x" % tuple(
        int(round(255 * (A[i] * (1 - t) + B[i] * t))) for i in range(3))


class Art:
    """Lienzo cairo con ayudas para dibujar en estilo cel."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * SS, h * SS)
        self.c = cairo.Context(self.s)
        self.c.scale(SS, SS)
        self.c.set_line_join(cairo.LINE_JOIN_ROUND)
        self.c.set_line_cap(cairo.LINE_CAP_ROUND)

    # trazados
    def poly(self, pts, close=True):
        self.c.new_path()
        for p in pts:
            self.c.line_to(*p)
        if close:
            self.c.close_path()
        return self

    def rect(self, x, y, w, h, r=0):
        c = self.c
        c.new_path()
        if r <= 0:
            c.rectangle(x, y, w, h)
        else:
            r = min(r, w / 2, h / 2)
            c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
            c.close_path()
        return self

    def ell(self, x, y, rx, ry=None, ang=0):
        c = self.c
        c.new_path()
        c.save()
        c.translate(x, y)
        c.rotate(ang)
        c.scale(max(rx, .01), max(ry if ry is not None else rx, .01))
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.close_path()
        c.restore()
        return self

    def curve(self, start, *segs, close=False):
        """segs: tuplas de 6 (bezier) o 2 (recta)."""
        self.c.new_path()
        self.c.move_to(*start)
        for s in segs:
            (self.c.curve_to if len(s) == 6 else self.c.line_to)(*s)
        if close:
            self.c.close_path()
        return self

    # pintura (conservan el trazado para encadenar)
    def fill(self, col, a=1.0):
        self.c.set_source_rgba(*rgb(col, a))
        self.c.fill_preserve()
        return self

    def grad(self, x0, y0, x1, y1, *stops):
        g = cairo.LinearGradient(x0, y0, x1, y1)
        for t, col, a in stops:
            g.add_color_stop_rgba(t, *rgb(col, a))
        self.c.set_source(g)
        self.c.fill_preserve()
        return self

    def line(self, col=INK, w=3.0, a=1.0):
        self.c.set_source_rgba(*rgb(col, a))
        self.c.set_line_width(w)
        self.c.stroke_preserve()
        return self

    def clip(self):
        self.c.save()
        self.c.clip()
        return self

    def unclip(self):
        self.c.restore()
        return self

    def image(self):
        a = np.ndarray((self.h * SS, self.w * SS, 4), np.uint8,
                       self.s.get_data(), strides=(self.s.get_stride(),) + ()
                       + (4, 1)).copy()
        im = Image.fromarray(a[..., [2, 1, 0, 3]], "RGBA")
        im = im.resize((self.w, self.h), Image.BOX)  # premultiplicado
        return im


def unpremul(im):
    """Premultiplicado -> alfa recto, extendiendo el color a lo transparente."""
    a = np.asarray(im).astype(float)
    al = a[..., 3:4]
    col = np.where(al > 0, a[..., :3] * 255 / np.maximum(al, 1), 0)
    out = np.concatenate([np.clip(col, 0, 255), al], 2)
    # sangrado: evita halos al filtrar/reducir en el juego
    known = al[..., 0] > 0
    if known.any() and not known.all():
        rgbx = out[..., :3]
        for _ in range(6):
            acc = np.zeros_like(rgbx)
            n = np.zeros(known.shape)
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                k = np.roll(known, (dy, dx), (0, 1))
                acc += np.roll(rgbx, (dy, dx), (0, 1)) * k[..., None]
                n += k
            new = ~known & (n > 0)
            rgbx[new] = acc[new] / n[new][:, None]
            known = known | new
    return Image.fromarray(out.round().astype(np.uint8), "RGBA")


def shadow(im, dx=-7, dy=5, blur=4, a=.42):
    """Sombra proyectada a la izquierda, como la de la escaladora."""
    al = im.getchannel("A")
    sh = Image.new("L", im.size, 0)
    sh.paste(al, (dx, dy))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    s = np.asarray(sh).astype(float) / 255 * a
    src = np.asarray(im).astype(float)
    k = 1 - src[..., 3:4] / 255
    out = src.copy()
    out[..., 3:4] += s[..., None] * 255 * k
    ink = np.array([24, 14, 30.])
    out[..., :3] += ink * s[..., None] * k
    return Image.fromarray(np.clip(out, 0, 255).round().astype(np.uint8), "RGBA")


def save(im, name, straight=False):
    p = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    (im if straight else unpremul(im)).save(p, optimize=True)


# ---------------------------------------------------------------------------
# Edificio
# ---------------------------------------------------------------------------

def bricks(a, x0, y0, x1, y1, seed=7, row=28, bw=64):
    """Ladrillo tileable (4 por hilada en 256 px, 8 hiladas en 224 px)."""
    a.rect(x0, y0, x1 - x0, y1 - y0).fill(MORTAR).clip()
    nrow = 224 // row
    for j in range(int(y0 // row) - 1, int(y1 // row) + 2):
        off = bw / 2 if j % 2 else 0
        for i in range(-1, 6):
            r = random.Random("%d-%d-%d" % (seed, j % nrow, i % 4))
            col = r.choice([BRICK] * 5 + [BRICK_D, BRICK_D, BRICK_L])
            x, y = i * bw + off, j * row
            a.rect(x + 1.5, y + 1.5, bw - 3, row - 3, 3).fill(col)
            # canto iluminado (arriba-derecha)
            a.poly([(x + 6, y + 4), (x + bw - 5, y + 4),
                    (x + bw - 5, y + row - 8)], False).line(
                        mix(col, "#ffffff", .28), 2)
    a.unclip()


def ledge(a, x0, x1, y, h, lip=3, over=6, shade_from=-99):
    """Cornisa de piedra. Si x0<0 o x1>256 continúa en la celda vecina."""
    # sombra dura debajo
    s0 = max(x0 - 5, shade_from)
    a.poly([(s0, y + h), (x1 - 5, y + h), (x1 - 9, y + h + over + 3),
            (max(s0 - 4, shade_from), y + h + over + 3)]).fill("#5b2430", .42)
    a.rect(x0, y, x1 - x0, h, 3).fill(STONE).clip()
    a.rect(x0, y + h * .58, x1 - x0, h).fill(STONE_D)
    a.rect(x0, y, x1 - x0, lip + 1).fill(STONE_L)
    a.unclip()
    a.rect(x0, y, x1 - x0, h, 3).line(INK, 3)


HOLE = (63, 28, 128, 109)  # x, y, w, h


def window():
    a = Art(256, 224)
    bricks(a, 0, 0, 256, 224)
    # cornisa continua: agarre para el paso lateral
    ledge(a, -10, 266, 141, 11)
    # marco de piedra
    a.poly([(47, 26), (47, 137), (41, 137), (41, 32)]).fill("#5b2430", .4)
    a.rect(48, 22, 160, 118).fill(STONE)
    a.rect(48, 22, 8, 118).fill(STONE_D)
    for y in (52, 82, 112):
        a.poly([(49, y), (63, y)], False).line(STONE_D, 2)
        a.poly([(192, y), (207, y)], False).line(STONE_D, 2)
    a.rect(48, 22, 160, 118).line(INK, 3)
    # dintel (mano a medio paso) con clave central
    ledge(a, 40, 216, 9, 16, over=4)
    a.poly([(114, 5), (142, 5), (138, 28), (118, 28)]).fill(STONE_L)
    a.poly([(114, 5), (121, 5), (123, 28), (118, 28)]).fill(STONE_D)
    a.poly([(114, 5), (142, 5), (138, 28), (118, 28)]).line(INK, 3)
    # alféizar: agarre principal
    ledge(a, 38, 218, 137, 20, lip=4)
    for x in (54, 188):  # ménsulas
        a.poly([(x, 157), (x + 16, 157), (x + 12, 171), (x + 4, 171)])\
            .fill(STONE_D).line(INK, 2.5)
    # hueco
    x, y, w, h = HOLE
    a.c.set_operator(cairo.OPERATOR_CLEAR)
    a.rect(x, y, w, h).fill("#000000")
    a.c.set_operator(cairo.OPERATOR_OVER)
    # sombra interior del marco sobre la habitación + contorno
    a.rect(x, y, w, 7).fill("#1c1030", .38)
    a.rect(x + w - 6, y + 7, 6, h - 7).fill("#1c1030", .22)
    a.rect(x, y, w, h).line(INK, 3)
    save(a.image(), "window.png")


def glass():
    """Hoja que baja. Azul opaco + travesaño rojo: 'ventana cerrada'."""
    a = Art(256, 224)
    x0, y0, x1, y1 = 60, 27, 195, 137
    a.rect(x0, y0, x1 - x0, y1 - y0).fill(GLASS)
    a.poly([(x0, y0), (x0 + 60, y0), (x0, y0 + 74)]).fill(GLASS_D)
    a.rect(x0, y0, x1 - x0, y1 - y0).clip()
    for off, w in ((78, 17), (104, 7)):
        a.poly([(x0 + off + 30, y0), (x0 + off + 30 + w, y0),
                (x0 + off - 40 + w, y1), (x0 + off - 40, y1)]).fill(GLASS_L, .9)
    a.unclip()
    # bastidor blanco
    for r in ((x0, y0, 10, y1 - y0), (x1 - 10, y0, 10, y1 - y0),
              (x0, y0, x1 - x0, 8), (123, y0, 9, y1 - y0),
              (x0, 74, x1 - x0, 8)):
        a.rect(*r).fill("#ffffff")
    a.rect(x0, y0, 4, y1 - y0).fill("#b9c6dc")
    a.rect(123, y0 + 8, 3, y1 - y0).fill("#b9c6dc")
    a.rect(x0, 79, x1 - x0, 3).fill("#b9c6dc")
    for r in ((70, 35, 53, 39), (132, 35, 53, 39), (70, 82, 53, 42),
              (132, 82, 53, 42)):
        a.rect(*r).line(INK, 2.5)
    # travesaño inferior rojo
    a.rect(x0, y1 - 14, x1 - x0, 12.5).fill(RED)
    a.rect(x0, y1 - 14, x1 - x0, 4).fill(RED_L)
    a.rect(x0, y1 - 5, x1 - x0, 3.5).fill(RED_D)
    a.rect(x0, y1 - 14, x1 - x0, 12.5).line(INK, 2.5)
    a.rect(x0 + 1.5, y0 + 1.5, x1 - x0 - 3, y1 - y0 - 3).line(INK, 2.5)
    im = np.asarray(a.image()).copy()
    im[:26] = 0
    im[137:] = 0
    save(Image.fromarray(im, "RGBA"), "glass.png")


def room():
    """Interior cálido y claro; el juego lo tiñe para encender/apagar la luz."""
    a = Art(256, 224)
    a.rect(0, 0, 256, 224).fill("#c7a9b4")
    for i in range(0, 256, 32):
        a.rect(i, 0, 14, 224).fill("#bd9caa")
    a.rect(0, 118, 256, 106).fill("#96707f")
    a.poly([(0, 118), (256, 118)], False).line(INK, 2.5)
    # cortinas recogidas a los lados
    cur, cur_d = "#fbf1de", "#d9bfae"
    for s in (1, -1):
        def X(v):
            return v if s == 1 else 254 - v
        a.curve((X(46), 14), (X(112), 14),
                (X(108), 60, X(88), 84, X(74), 96),
                (X(84), 112, X(90), 130, X(90), 160), (X(46), 160),
                close=True).fill(cur).clip()
        for q in (62, 76, 92):
            a.curve((X(q + 8), 14), (X(q + 4), 58, X(q - 10), 84, X(66), 96),
                    (X(60), 96), (X(q - 14), 80, X(q - 2), 54, X(q), 14),
                    close=True).fill(cur_d)
        for q in (66, 80):
            a.curve((X(70), 98), (X(q), 116, X(q), 130, X(q), 160),
                    (X(q + 5), 160), (X(q + 5), 128, X(q + 3), 114, X(72), 98),
                    close=True).fill(cur_d)
        a.unclip()
        a.curve((X(112), 14), (X(108), 60, X(88), 84, X(74), 96),
                (X(84), 112, X(90), 130, X(90), 160)).line(INK, 2.5)
        a.rect(min(X(56), X(80)), 91, 24, 9, 4).fill(GOLD).line(INK, 2.5)
    save(a.image(), "room.png")


def corner(a, left, y0, y1):
    """Esquina del edificio: ladrillo con sillares alternos."""
    # x en coordenadas del lado izquierdo; se refleja para el derecho
    def R(x, y, w, h, r=0):
        return a.rect(x if left else 256 - x - w, y, w, h, r)
    bricks(a, 170 if left else 0, y0, 256 if left else 86, y1)
    h = 28
    for j in range(int(y0 // h), int(math.ceil(y1 / h))):
        y = j * h
        w = 46 if j % 2 == 0 else 32
        R(168, y, w, h).fill(STONE)
        # luz a la derecha, sombra a la izquierda y abajo
        a.rect((168 if left else 256 - 168 - w), y, 6, h).fill(STONE_D)
        R(168, y + h - 6, w, 6).fill(STONE_D)
        R(168, y, w, h).line(INK, 2.2)
    x = 168 if left else 88
    a.poly([(x, y0), (x, y1)], False).line(INK, 3.5)


def borders():
    for left, name in ((True, "lborder.png"), (False, "rborder.png")):
        a = Art(256, 224)
        corner(a, left, 0, 224)
        if left:
            ledge(a, 161, 270, 141, 11, shade_from=168)
        else:
            ledge(a, -10, 95, 141, 11)
        save(a.image(), name)


def roof(a, x0, x1, left_end=False, right_end=False):
    """Peto y tejas. El borde superior (y=140) es agarre."""
    a.rect(x0, 142, x1 - x0, 82).fill(ROOF_D).clip()
    for row, y in enumerate((146, 164, 182)):
        for i in range(-1, 9):
            x = i * 32 + (16 if row % 2 else 0)
            a.curve((x, y), (x, y + 20), (x + 2, y + 31, x + 30, y + 31,
                                         x + 32, y + 20), (x + 32, y),
                    close=True).fill(ROOF)
            a.curve((x, y), (x, y + 20), (x + 1, y + 26, x + 5, y + 28,
                                         x + 9, y + 28), (x + 9, y),
                    close=True).fill(ROOF_D)
            a.poly([(x + 23, y + 6), (x + 23, y + 19)], False)\
                .line(ROOF_L, 4)
            a.curve((x, y), (x, y + 20), (x + 2, y + 31, x + 30, y + 31,
                                         x + 32, y + 20), (x + 32, y))\
                .line(INK, 2.4)
    a.unclip()
    if left_end:
        a.poly([(x0, 146), (x0, 212)], False).line(INK, 3.5)
    if right_end:
        a.poly([(x1, 146), (x1, 212)], False).line(INK, 3.5)
    e0 = x0 - 7 if left_end else x0 - 10
    e1 = x1 + 7 if right_end else x1 + 10
    ledge(a, e0, e1, 139, 13, shade_from=x0)
    a.rect(e0, 208, e1 - e0, 16).fill(STONE)
    a.rect(e0, 217, e1 - e0, 7).fill(STONE_D)
    a.poly([(e0, 208), (e1, 208)], False).line(INK, 3)
    a.poly([(e0, 223), (e1, 223)], False).line(INK, 3)
    for x, on in ((e0, left_end), (e1, right_end)):
        if on:
            a.poly([(x, 208), (x, 224)], False).line(INK, 3)


def roofs():
    a = Art(256, 224)
    roof(a, 0, 256)
    save(a.image(), "ctop.png")
    a = Art(256, 224)
    roof(a, 168, 256, left_end=True)
    save(a.image(), "ltop.png")
    a = Art(256, 224)
    roof(a, 0, 88, right_end=True)
    save(a.image(), "rtop.png")


def cornice(a, x0, x1, shade_from=-99):
    ledge(a, x0, x1, 152, 24, lip=5, over=8, shade_from=shade_from)


def ground_floor():
    # soportal: arco de piedra con puerta de cristal
    a = Art(256, 600)
    bricks(a, 0, 152, 256, 600)
    a.rect(0, 520, 256, 80).fill(STONE_D)           # zócalo
    a.rect(0, 524, 256, 10).fill(STONE)
    a.poly([(0, 520), (256, 520)], False).line(INK, 3)

    def arch(m, top):
        """Contorno de arco con margen m respecto al hueco."""
        x0, x1 = 58 - m, 198 + m
        r = (x1 - x0) / 2
        a.c.new_path()
        a.c.move_to(x0, 602)
        a.c.line_to(x0, top + 70)
        a.c.arc(128, top + 70, r, math.pi, 2 * math.pi)
        a.c.line_to(x1, 602)
        a.c.close_path()
        return a
    top = 236
    a.c.save()
    a.c.translate(-9, 5)
    arch(24, top).fill("#5b2430", .4)
    a.c.restore()
    arch(24, top).fill(STONE).clip()
    a.rect(34, 200, 9, 420).fill(STONE_D)
    for k in range(1, 9):                            # dovelas
        t = math.pi + k * math.pi / 9
        a.poly([(128 + 70 * math.cos(t), top + 70 + 70 * math.sin(t)),
                (128 + 96 * math.cos(t), top + 70 + 96 * math.sin(t))],
               False).line(mix(STONE_D, INK, .35), 2.5)
    for y in (360, 420, 480, 540):
        a.poly([(30, y), (58, y)], False).line(mix(STONE_D, INK, .35), 2.5)
        a.poly([(198, y), (226, y)], False).line(mix(STONE_D, INK, .35), 2.5)
    a.unclip()
    arch(24, top).line(INK, 3.5)
    arch(0, top).fill("#25516f").clip()              # cristal
    a.poly([(58, 200), (150, 200), (58, 420)]).fill("#1d3d5c")
    a.poly([(176, 230), (198, 230), (100, 602), (70, 602)]).fill("#4f8fae", .75)
    a.poly([(198, 330), (198, 380), (138, 602), (124, 602)]).fill("#4f8fae", .6)
    a.unclip()
    # carpintería verde
    dg, dgl = "#2f6b5c", "#4f9a80"
    a.rect(58, 300, 140, 14).fill(dg)
    a.rect(58, 300, 140, 5).fill(dgl)
    a.rect(58, 300, 140, 14).line(INK, 3)
    for t in (-math.pi / 2, -math.pi / 2 - .75, -math.pi / 2 + .75):
        p = [(128, 300), (128 + 70 * math.cos(t), top + 70 + 70 * math.sin(t))]
        a.poly(p, False).line(INK, 9)
        a.poly(p, False).line(dg, 4.5)
    for x in (58, 128):
        a.rect(x, 314, 70, 288).line(INK, 13)
    for x in (58, 128):
        a.rect(x, 314, 70, 288).line(dg, 8)
        a.rect(x + 2, 520, 66, 80).fill(dg).line(INK, 2.5)
        a.rect(x + 14, 534, 42, 50).fill(mix(dg, INK, .25)).line(INK, 2)
        a.poly([(x + 6, 524), (x + 64, 524)], False).line(dgl, 3)
    arch(0, top).line(INK, 3.5)
    for x in (114, 142):                             # tiradores
        a.poly([(x, 440), (x, 490)], False).line(INK, 11)
        a.poly([(x, 440), (x, 490)], False).line(GOLD, 6)
    cornice(a, -10, 266)
    a.poly([(0, 598.5), (256, 598.5)], False).line(INK, 3)
    save(a.image(), "cbottom.png")

    for left, name in ((True, "lbottom.png"), (False, "rbottom.png")):
        a = Art(256, 600)
        corner(a, left, 152, 600)
        # corner() dibuja hiladas completas: recorta lo que sobra por arriba
        a.c.set_operator(cairo.OPERATOR_CLEAR)
        a.rect(0, 0, 256, 152).fill("#000000")
        a.c.set_operator(cairo.OPERATOR_OVER)
        x = 162 if left else 0
        a.rect(x, 520, 94, 80).fill(STONE_D)
        a.rect(x, 524, 94, 10).fill(STONE)
        a.rect(x if left else -10, 520, 94 if not left else 110, 78.5)\
            .line(INK, 3)
        cornice(a, *((158, 270, 168) if left else (-10, 98)))
        save(a.image(), name)


# ---------------------------------------------------------------------------
# Obstáculo eléctrico
# ---------------------------------------------------------------------------

BOLT = [(12, -44), (-26, 8), (-4, 8), (-14, 44), (26, -10), (4, -10)]


def static_enemy():
    n = 13
    for f in range(n):
        a = Art(256, 224)
        bricks(a, 0, 0, 256, 224)
        ledge(a, -10, 266, 141, 11)
        # tubos que llegan a las celdas vecinas
        for y in (52,):
            a.rect(-6, y, 268, 14).fill(STEEL)
            a.rect(-6, y + 8, 268, 6).fill(STEEL_D)
            a.rect(-6, y, 268, 14).line(INK, 3)
        # armario
        a.rect(38, 24, 168, 176, 8).fill("#5b2430", .45)
        a.rect(48, 16, 168, 176, 8).fill(STEEL).clip()
        a.rect(48, 16, 12, 176).fill(STEEL_D)
        a.rect(48, 178, 168, 14).fill(STEEL_D)
        a.rect(60, 16, 156, 6).fill(STEEL_L)
        # franja de peligro
        a.rect(48, 146, 168, 30).fill(GOLD)
        for i in range(-1, 9):
            a.poly([(48 + i * 28, 176), (62 + i * 28, 176),
                    (82 + i * 28, 146), (68 + i * 28, 146)]).fill(INK)
        a.poly([(48, 146), (216, 146)], False).line(INK, 3)
        a.poly([(48, 176), (216, 176)], False).line(INK, 3)
        a.unclip()
        a.rect(48, 16, 168, 176, 8).line(INK, 3.5)
        # triángulo con rayo que late
        k = .5 - .5 * math.cos(2 * math.pi * f / n * 3)
        a.ell(132, 86, 62, 56).fill("#9ff2ff", .12 + .4 * k)
        tri = [(132, 32), (190, 134), (74, 134)]
        a.poly(tri).line(INK, 13).fill(mix(GOLD, "#fffbe0", .55 * k))\
            .line(mix(GOLD, "#fffbe0", .55 * k), 6)
        a.c.save()
        a.c.translate(132, 97)
        a.c.scale(.72, .72)
        a.poly(BOLT).fill(INK).line(INK, 3)
        a.c.restore()
        # pilotos
        for i, x in enumerate((70, 194)):
            on = (f + i) % 2 == 0
            a.ell(x, 40, 9).fill(RED_L if on else RED_D).line(INK, 3)
            if on:
                a.ell(x + 3, 37, 2.8).fill("#ffffff")
        save(a.image(), "staticenemy_%02d.png" % f)


def zigzag(r, p0, p1, amp, n):
    pts = [p0]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy) or 1
    for i in range(1, n):
        t = i / n
        o = (amp if i % 2 else -amp) * r.uniform(.5, 1)
        pts.append((p0[0] + dx * t - dy / L * o, p0[1] + dy * t + dx / L * o))
    return pts + [p1]


def spark(a, lines, w=1.0):
    for col, lw in ((INK, 13), ("#1f7fe0", 9.5), ("#5fe3ff", 6.5),
                    ("#ffffff", 2.8)):
        for ln, k in lines:
            a.poly(ln, False).line(col, lw * w * k)


def electricity():
    # chispa que recorre el contorno del armario en sentido horario
    box = [(48, 16), (216, 16), (216, 192), (48, 192)]
    per = [168, 176, 168, 176]

    def at(d):
        d %= sum(per)
        for i, L in enumerate(per):
            if d <= L:
                (x0, y0), (x1, y1) = box[i], box[(i + 1) % 4]
                return x0 + (x1 - x0) * d / L, y0 + (y1 - y0) * d / L
            d -= L
    for f in range(10):
        r = random.Random(40 + f)
        a = Art(256, 224)
        d0 = f * sum(per) / 10
        pts = []
        for i in range(8):
            x, y = at(d0 + i * 15)
            pts.append((x + r.uniform(-9, 9), y + r.uniform(-9, 9)))
        lines = [(pts, 1)]
        for i in (2, 5):
            x, y = pts[i]
            lines.append(([(x, y), (x + r.uniform(-16, 16), y + r.uniform(-14, 14)),
                           (x + r.uniform(-24, 24), y + r.uniform(-18, 18))], .7))
        spark(a, lines)
        save(a.image(), "sefx_%02d.png" % f)

    # descarga en la celda vecina: crece y se apaga (11 fotogramas)
    size = [.3, .55, .8, 1, .94, 1, .9, 1, .8, .55, .3]
    for f, k in enumerate(size):
        r = random.Random(90 + f)
        a = Art(256, 224)
        cx, cy = 128, 112
        lines = []
        for i in range(8):
            t = i * math.pi / 4 + r.uniform(-.2, .2)
            R = k * r.uniform(76, 98)
            e = (cx + math.cos(t) * R * 1.1, cy + math.sin(t) * R)
            z = zigzag(r, (cx, cy), e, 11 * k, 5)
            lines.append((z, 1))
            b = z[3]
            q = t + r.choice((-.8, .8))
            lines.append(([b, (b[0] + math.cos(q) * 26 * k,
                               b[1] + math.sin(q) * 26 * k)], .65))
        spark(a, lines, .75 + .25 * k)
        star = []
        for i in range(16):
            R = (34 if i % 2 == 0 else 17) * k
            star.append((cx + R * math.cos(i * math.pi / 8 + f),
                         cy + R * math.sin(i * math.pi / 8 + f)))
        a.poly(star).line(INK, 6).fill("#5fe3ff")
        a.ell(cx, cy, 15 * k).fill("#ffffff")
        save(a.image(), "ray_%02d.png" % f)


# ---------------------------------------------------------------------------
# Objetos
# ---------------------------------------------------------------------------

def flower(a, x, y, r, col, dark, n=6, rot=0):
    for pas in (0, 1):
        for i in range(n):
            t = rot + i * 2 * math.pi / n
            a.ell(x + math.cos(t) * r * .62, y + math.sin(t) * r * .62,
                  r * .5, r * .36, t)
            if pas == 0:
                a.line(INK, 4.5)
            else:
                a.fill(col if math.cos(t) > -.3 else dark)
    a.ell(x, y, r * .34).fill(GOLD).line(INK, 2)


def leaf(a, x, y, t, L, w):
    c, s = math.cos(t), math.sin(t)

    def P(u, v):
        return x + c * u - s * v, y + s * u + c * v
    tip = P(L, 0)
    a.curve((x, y), P(L * .3, w) + P(L * .7, w) + tip,
            P(L * .7, -w) + P(L * .3, -w) + (x, y), close=True)\
        .fill(LEAF).line(INK, 2.8)
    a.poly([P(L * .15, 0), P(L * .8, 0)], False).line(LEAF_D, 2)


def stem(a, x0, y0, x1, y1):
    seg = (x0, y0 - 20, x1, y1 + 24, x1, y1)
    a.curve((x0, y0), seg).line(INK, 7.5).line(LEAF_D, 3.6)


def pot(a, col, dark, light):
    body = [(46, 100), (114, 100), (105, 156), (55, 156)]
    a.poly(body).fill(col).clip()
    a.poly([(46, 100), (66, 100), (70, 156), (55, 156)]).fill(dark)
    a.rect(40, 100, 80, 7).fill(dark)
    a.poly([(100, 110), (96, 146)], False).line(light, 5)
    a.unclip()
    a.poly(body).line(INK, 3.5)
    a.rect(40, 84, 80, 18, 5).fill(col).clip()
    a.rect(40, 84, 18, 18).fill(dark)
    a.rect(60, 86, 54, 4.5).fill(light)
    a.unclip()
    a.rect(40, 84, 80, 18, 5).line(INK, 3.5)


def plants():
    # 1: geranio rojo; 2: margaritas; 3: cactus
    a = Art(160, 160)
    for x, y in ((80, 28), (56, 46), (106, 48)):
        stem(a, 80, 88, x, y)
    for t, L in ((-2.6, 40), (-.5, 40), (-2.1, 32), (-1.0, 32)):
        leaf(a, 80, 86, t, L, 13)
    for x, y in ((56, 46), (106, 48), (80, 28)):
        flower(a, x, y, 20, RED, RED_D, 6, x)
    pot(a, "#d9772f", "#a94e1c", "#f7a860")
    save(shadow(a.image()), "maceta1.png")

    a = Art(160, 160)
    for x, y in ((82, 36), (54, 50), (108, 54)):
        stem(a, 80, 88, x, y)
    for t, L in ((-2.8, 38), (-.35, 38), (-2.2, 34), (-.95, 34), (-1.57, 34)):
        leaf(a, 80, 88, t, L, 11)
    for x, y in ((54, 50), (108, 54), (82, 36)):
        flower(a, x, y, 21, "#ffffff", "#c9cfea", 8, y)
    pot(a, "#3f7fd0", "#26549c", "#8fc0f5")
    save(shadow(a.image()), "maceta2.png")

    a = Art(160, 160)

    def cactus(x, y, w, h):
        a.rect(x - w / 2, y, w, h, w / 2).fill(LEAF).clip()
        a.rect(x - w / 2, y, w * .34, h).fill(LEAF_D)
        a.rect(x + w * .18, y + w * .3, w * .12, h).fill(LEAF_L)
        a.unclip()
        a.rect(x - w / 2, y, w, h, w / 2).line(INK, 3.5)
    a.poly([(80, 68), (52, 68), (52, 54)], False).line(INK, 20)
    a.poly([(80, 68), (52, 68), (52, 54)], False).line(LEAF, 13)
    a.poly([(80, 60), (108, 60), (108, 44)], False).line(INK, 20)
    a.poly([(80, 60), (108, 60), (108, 44)], False).line(LEAF, 13)
    cactus(80, 20, 34, 74)
    for x, y in ((74, 40), (86, 52), (75, 66), (87, 76)):
        a.poly([(x - 4, y - 3), (x, y), (x + 4, y - 3)], False)\
            .line("#ffffff", 2)
    flower(a, 82, 18, 14, "#ff7ab8", "#c93f86", 6, .4)
    pot(a, "#d9772f", "#a94e1c", "#f7a860")
    a.poly([(50, 118), (60, 128), (70, 118), (80, 128), (90, 118), (100, 128),
            (108, 120)], False).line("#fff1d0", 4)
    save(shadow(a.image()), "maceta3.png")


def heart_path(a, x, y, s):
    return a.curve((x, y + s), (x - s * .5, y + s * .55, x - s * 1.1, y + s * .1,
                                x - s * 1.05, y - s * .38),
                   (x - s, y - s * .95, x - s * .25, y - s * 1.05, x,
                    y - s * .42),
                   (x + s * .25, y - s * 1.05, x + s, y - s * .95,
                    x + s * 1.05, y - s * .38),
                   (x + s * 1.1, y + s * .1, x + s * .5, y + s * .55, x,
                    y + s), close=True)


def powerups():
    a = Art(112, 112)
    # vida extra: corazón
    heart_path(a, 57, 54, 43).fill(RED_D).clip()
    heart_path(a, 63, 49, 40).fill(RED)
    a.unclip()
    a.ell(82, 32, 9, 5.5, .6).fill("#ffffff")
    a.ell(92, 45, 3).fill("#ffffff")
    heart_path(a, 57, 54, 43).line(INK, 4)
    save(shadow(a.image(), -4, 3, 3), "1up.png")

    # bonus: moneda con una cima. Mismos anchos que la animación original.
    for f in range(13):
        t = f * math.pi / 12
        k = abs(math.cos(t))
        a = Art(112, 112)
        rx = max(44 * k, 4)
        th = 9 * math.sin(t)            # canto
        cx = 57
        a.ell(cx - th / 2, 55, rx, 46).fill(GOLD_D).line(INK, 4)
        if th > 1:
            a.rect(cx - th / 2, 9, th, 92).fill(GOLD_D)
            a.poly([(cx - th / 2, 9), (cx + th / 2, 9)], False).line(INK, 4)
            a.poly([(cx - th / 2, 101), (cx + th / 2, 101)], False).line(INK, 4)
        fx = cx + th / 2
        a.ell(fx, 55, rx, 46).fill(GOLD).clip()
        a.ell(fx - rx * .16, 60, rx, 46).fill(GOLD)
        a.unclip()
        if k > .12:
            a.c.save()
            a.c.translate(fx, 55)
            a.c.scale(k, 1)
            a.ell(0, 0, 35, 37).fill("#f2a91f").line(GOLD_D, 3)
            a.poly([(-28, 20), (-6, -22), (5, -4), (12, -13), (28, 20)])\
                .fill(GOLD_L).line(INK, 3)
            a.poly([(-28, 20), (-6, -22), (-9, 0), (-3, 20)]).fill(GOLD_D)
            a.poly([(-28, 20), (-6, -22), (5, -4), (12, -13), (28, 20)])\
                .line(INK, 3)
            a.poly([(16, -36), (30, -24), (36, -8)], False).line("#ffffff", 5)
            a.c.restore()
        a.ell(fx, 55, rx, 46).line(INK, 4)
        save(shadow(a.image(), -4, 3, 3), "bonus_%02d.png" % f)

    # invencibilidad: estrella con aura giratoria
    for f in range(13):
        a = Art(112, 112)
        cx, cy = 57, 54
        ph = f * 2 * math.pi / 13
        for i in range(8):
            t = i * math.pi / 4 + ph / 8 * 1.0
            a.poly([(cx + 26 * math.cos(t - .22), cy + 26 * math.sin(t - .22)),
                    (cx + 51 * math.cos(t), cy + 51 * math.sin(t)),
                    (cx + 26 * math.cos(t + .22), cy + 26 * math.sin(t + .22))])\
                .line(INK, 4).fill("#7be04c" if i % 2 else "#d6ff6b")
        pu = 1 + .05 * math.sin(ph)
        pts = []
        for i in range(10):
            R = (40 if i % 2 == 0 else 21) * pu
            t = -math.pi / 2 + i * math.pi / 5
            pts.append((cx + R * math.cos(t), cy + R * math.sin(t)))
        a.poly(pts).line(INK, 9).fill(GOLD)
        for i in range(0, 10):
            q = [(cx, cy), pts[i], pts[(i + 1) % 10]]
            if i in (5, 7, 8, 6, 9):
                if i % 2:
                    a.poly(q).fill(GOLD_D)
        a.poly(pts).line(GOLD, 2)
        for x in (-7, 7):
            a.ell(cx + x, cy - 1, 3, 6.5).fill(INK)
        # destello que recorre la estrella
        s = (f % 13) / 13 * 90 - 45
        a.poly(pts).clip()
        a.poly([(cx + s, cy - 45), (cx + s + 9, cy - 45), (cx + s - 14, cy + 45),
                (cx + s - 23, cy + 45)]).fill("#ffffff", .65)
        a.unclip()
        save(shadow(a.image(), -4, 3, 3), "invincibility_%02d.png" % f)

    # bomba: la mecha se consume en 10 fotogramas
    for f in range(10):
        a = Art(112, 112)
        k = f / 9
        fuse = []
        for i in range(21):
            u = i / 20 * (1 - .72 * k)
            x = ((1 - u) ** 3 * 72 + 3 * (1 - u) ** 2 * u * 76
                 + 3 * (1 - u) * u * u * 98 + u ** 3 * 96)
            y = ((1 - u) ** 3 * 27 + 3 * (1 - u) ** 2 * u * 13
                 + 3 * (1 - u) * u * u * 13 + u ** 3 * 36)
            fuse.append((x, y))
        a.poly(fuse, False).line(INK, 7.5).line("#e9c58d", 3.6)
        a.c.save()
        a.c.translate(68, 30)
        a.c.rotate(.42)
        a.rect(-11, -8, 22, 18, 3).fill(STEEL)
        a.rect(-11, -8, 8, 18, 3).fill(STEEL_D)
        a.rect(-11, -8, 22, 18, 3).line(INK, 3.5)
        a.c.restore()
        a.ell(50, 65, 37).fill("#23253c").clip()
        a.ell(58, 58, 35).fill("#3a3f63")
        a.unclip()
        a.ell(66, 48, 9, 6, .7).fill("#dfe8ff")
        a.ell(74, 60, 3, 4).fill("#dfe8ff")
        a.ell(50, 65, 37).line(INK, 4)
        x, y = fuse[-1]
        R = 13 + 3 * (f % 2)
        st = [(x + (R if i % 2 == 0 else R * .45) * math.cos(i * math.pi / 6 + f),
               y + (R if i % 2 == 0 else R * .45) * math.sin(i * math.pi / 6 + f))
              for i in range(12)]
        a.poly(st).line(INK, 5).fill("#ff8a1f")
        a.ell(x, y, 6).fill(GOLD_L)
        save(shadow(a.image(), -4, 3, 3), "bomb_%02d.png" % f)


# ---------------------------------------------------------------------------
# Calle
# ---------------------------------------------------------------------------

def ground():
    a = Art(1920, 300)
    r = random.Random(5)
    # seto al fondo
    for col, dy, seed in ((LEAF_D, 0, 1), (LEAF, 9, 2)):
        q = random.Random(seed)
        blobs = []
        x = -30
        while x < 1960:
            R = q.uniform(24, 36)
            blobs.append((x, 72 + dy + q.uniform(-5, 5), R))
            x += R * 1.15
        for b in blobs:
            a.ell(*b).line(INK, 6)
        for b in blobs:
            a.ell(*b).fill(col)
        if dy:
            for x, y, R in blobs:
                a.c.new_path()
                a.c.arc(x, y, R * .66, -1.35, -.35)
                a.line(LEAF_L, 4)
    # acera
    a.rect(0, 96, 1920, 130).fill("#d9cdbf")
    a.rect(0, 96, 1920, 16).fill("#a99a9b")
    a.poly([(0, 96), (1920, 96)], False).line(INK, 3.5)
    joint = "#b3a59f"
    for y in (128, 156, 188):
        a.poly([(0, y), (1920, y)], False).line(joint, 2.5)
    ys = (112, 128, 156, 188, 224)
    for j in range(4):
        for i in range(-2, 34):
            def P(y, i=i, j=j):
                return 960 + (i * 72 - 1100 + (36 if j % 2 else 0)) \
                    * (1 + (y - 112) / 420)
            if r.random() < .16:
                a.poly([(P(ys[j]), ys[j]), (P(ys[j]) + 72 * (1 + (ys[j] - 112) / 420), ys[j]),
                        (P(ys[j + 1]) + 72 * (1 + (ys[j + 1] - 112) / 420), ys[j + 1]),
                        (P(ys[j + 1]), ys[j + 1])]).fill("#cdbfb3")
            a.poly([(P(ys[j]), ys[j]), (P(ys[j + 1]), ys[j + 1])], False)\
                .line(joint, 2.5)
    # tapa de registro
    for x in (400, 1080):
        a.ell(x, 172, 62, 20).fill(STEEL_D).line(INK, 3.5)
        a.ell(x + 2, 169, 50, 14).fill(STEEL).line(INK, 2.5)
        for d in (-24, 0, 24):
            a.poly([(x + d - 6, 169), (x + d + 8, 169)], False).line(INK, 4)
    # bordillo
    a.rect(0, 222, 1920, 14).fill("#f3ebdd")
    a.rect(0, 236, 1920, 26).fill("#b9aca8")
    a.poly([(0, 236), (1920, 236)], False).line(mix("#b9aca8", INK, .3), 2.5)
    for x in range(0, 1921, 160):
        a.poly([(x, 222), (x, 262)], False).line(INK, 2.5)
    a.poly([(0, 222), (1920, 222)], False).line(INK, 3)
    # calzada
    a.rect(0, 262, 1920, 38).fill("#5d6076")
    a.rect(0, 262, 1920, 9).fill("#454760")
    a.poly([(0, 262), (1920, 262)], False).line(INK, 3.5)
    for x in range(60, 1920, 240):
        a.poly([(x, 286), (x + 120, 286), (x + 112, 296), (x - 8, 296)])\
            .fill("#f3ebdd")
    save(a.image(), "ground.png")


def hero():
    """El superhéroe que cruza volando al coger la invencibilidad."""
    a = Art(307, 269)
    grn, grn_d = "#4fae4a", "#2c7a40"

    def limb(pts, col, w):
        a.poly(pts, False).line(INK, w + 7).line(col, w)
    limb([(150, 168), (138, 205), (140, 222)], grn_d, 17)     # piernas
    limb([(139, 220), (140, 250)], GOLD_D, 20)
    limb([(168, 168), (180, 192), (176, 204)], grn, 17)
    limb([(177, 202), (174, 226)], GOLD, 20)
    limb([(182, 98), (204, 122), (196, 146)], grn, 14)        # brazo doblado
    a.ell(195, 150, 11).fill(GOLD).line(INK, 3.5)
    limb([(134, 98), (118, 68), (126, 42)], grn_d, 14)        # brazo en alto
    limb([(126, 44), (130, 30)], GOLD, 17)
    a.ell(134, 22, 13).fill(GOLD).line(INK, 3.5)
    a.ell(160, 62, 21, 23).fill(grn).clip()                   # cabeza
    a.ell(146, 66, 16, 26).fill(grn_d)
    a.unclip()
    a.ell(160, 62, 21, 23).line(INK, 3.5)
    a.poly([(140, 60), (180, 60)], False).line(INK, 9).line(GOLD, 4)
    cape = ((136, 86), (150, 80, 170, 80, 184, 86),
            (190, 120, 200, 160, 214, 186), (204, 196, 196, 180, 186, 192),
            (176, 202, 168, 184, 156, 196), (144, 204, 134, 186, 120, 194),
            (106, 198, 104, 190, 100, 184), (120, 158, 130, 120, 136, 86))
    a.curve(*cape, close=True).fill("#c93fc4").clip()
    a.curve((136, 80), (132, 130, 122, 160, 96, 200), (128, 204),
            (140, 160, 146, 120, 148, 80), close=True).fill("#8a2397")
    a.curve((176, 90), (178, 130, 184, 160, 194, 184)).line("#8a2397", 4)
    a.curve((162, 100), (162, 130, 162, 160, 160, 184)).line("#8a2397", 3)
    a.unclip()
    a.curve(*cape, close=True).line(INK, 4)
    star = [(163 + (19 if i % 2 == 0 else 9) * math.sin(i * math.pi / 5),
             130 - (19 if i % 2 == 0 else 9) * math.cos(i * math.pi / 5))
            for i in range(10)]
    a.poly(star).line(INK, 6).fill(GOLD)
    save(shadow(a.image(), -8, 5, 5), os.path.join(COMMON, "super.png"))


# ---------------------------------------------------------------------------
# Rótulos, menú y marcador
# ---------------------------------------------------------------------------

def lettering(w, h, letters, bold=.034, ink=.06):
    """Rótulo cel. letters: (texto, x, y, cuerpo, giro, color, sombra, luz)
    con (x, y) en el centro de cada letra."""
    k = 1 if letters[0][3] > 250 else 2     # las letras enormes ya salen finas
    out = np.zeros((h * k, w * k, 4), np.float32)
    for ch, x, y, size, rot, col, dark, light in letters:
        f = ImageFont.truetype(FONT, int(size * k))
        n = int(size * k * 1.8)
        px, py = int(x * k) - n // 2, int(y * k) - n // 2
        x0, y0 = max(px, 0), max(py, 0)
        x1, y1 = min(px + n, w * k), min(py + n, h * k)
        view = out[y0:y1, x0:x1]
        b, i = int(size * k * bold), int(size * k * ink)

        def mask(sw):
            m = Image.new("L", (n, n), 0)
            ImageDraw.Draw(m).text((n // 2, n // 2), ch, 255, f, anchor="mm",
                                   stroke_width=sw)
            m = m.rotate(rot, Image.BICUBIC)
            m = m.crop((x0 - px, y0 - py, x1 - px, y1 - py))
            return np.asarray(m).astype(np.float32) / 255

        def over(m, c):
            m = m[..., None]
            view[..., :3] = view[..., :3] * (1 - m) \
                + np.array(rgb(c)[:3]) * 255 * m
            view[..., 3:] = view[..., 3:] * (1 - m) + 255 * m
        body = mask(b)
        d = max(2, int(size * k * .035))
        over(mask(b + i), INK)
        over(body, dark)
        # la cara iluminada es el cuerpo desplazado arriba-derecha
        lit = body * np.roll(body, (-d, d), (0, 1))
        over(lit, col)
        # brillo en la mitad superior
        core = mask(max(0, b - d))
        edge = core * (1 - np.roll(core, (d, -d), (0, 1)))
        edge[int((y - size * .02) * k) - y0:] = 0
        over(edge, light)
    im = Image.fromarray(out.round().astype(np.uint8), "RGBA")
    return im.resize((w, h), Image.BOX)


def advances(f, text, sizes, gap):
    """Ancho de avance de cada letra con el kerning propio de la fuente."""
    res = []
    for i, (c, s) in enumerate(zip(text, sizes)):
        nxt = text[i + 1:i + 2]
        res.append((f.getlength(c + nxt) - f.getlength(nxt)) * s / 200 + gap)
    return res


def word(text, cx, cy, size, gap, color, wave=0, tilt=0):
    """Reparte las letras centradas en cx, con ligero vaivén."""
    f = ImageFont.truetype(FONT, 200)
    ws = advances(f, text, [size] * len(text), gap)
    x = cx - (sum(ws) - gap) / 2
    res = []
    for i, (c, lw) in enumerate(zip(text, ws)):
        if c != " ":
            s = -1 if i % 2 else 1
            res.append((c, x + (lw - gap) / 2, cy + s * wave, size, s * tilt) + color)
        x += lw
    return res


def titles():
    gold = (GOLD, GOLD_D, "#fff6c2")
    red = (RED, RED_D, "#ffb0a4")
    white = ("#ffffff", "#b9bdd0", "#ffffff")
    # El rótulo de victoria es blanco: el juego lo tiñe con el color del jugador
    save(shadow(lettering(1024, 400, word("¡CIMA!", 512, 200, 160, 14, white,
                                          3, 1.5)), -9, 7, 5),
         os.path.join(COMMON, "winner.png"))
    save(shadow(lettering(1024, 400, word("GAME OVER", 512, 200, 144, 14, red,
                                          3, 1.5)), -9, 7, 5),
         os.path.join(COMMON, "gameover.png"))
    for n, c in ((3, red), (2, gold),
                 (1, (LEAF, LEAF_D, "#d6f7b8"))):
        save(shadow(lettering(800, 800, word(str(n), 400, 400, 480, 0, c, 0, 6)),
                    -16, 12, 9), os.path.join(COMMON, "%d.png" % n))
    save(shadow(lettering(800, 674, word("¡YA!", 400, 337, 340, 32, gold, 6,
                                         3)), -14, 10, 8),
         os.path.join(COMMON, "0.png"))

    # logotipo: las letras escalan alternando y una cima hace de tilde
    letters = []
    f = ImageFont.truetype(FONT, 200)
    txt = "FREECLIMBER"
    sizes = [134] + [106] * 9 + [134]
    cols = [red if i < 4 else gold for i in range(11)]
    gap = 11
    ws = advances(f, txt, sizes, gap)
    x = 450 - (sum(ws) - gap) / 2
    for i, (c, s, lw) in enumerate(zip(txt, sizes, ws)):
        t = (i - 5) / 5
        y = 112 + 12 * t * t - 6 + (3 if i % 2 else -3)
        letters.append((c, x + (lw - gap) / 2, y, s,
                        -2 * t + (1.5 if i % 2 else -1.5))
                       + cols[i])
        x += lw
    save(shadow(lettering(900, 220, letters), -7, 6, 4),
         os.path.join(MENU, "freeclimber.png"))


def menu_background():
    """Azotea al atardecer. La escaladora pisa hacia el 85 % de la altura."""
    global SS
    keep, SS = SS, 2
    W, H = 1920, 1280
    a = Art(W, H)
    a.rect(0, 0, W, H).grad(0, 0, 0, 960, (0, "#3b2f86", 1), (.35, "#9a4aa0", 1),
                            (.65, "#f0776a", 1), (.9, "#ffc56b", 1),
                            (1, "#ffe6a0", 1))
    r = random.Random(8)
    for i in range(70):
        x, y = r.uniform(0, W), r.uniform(0, 380)
        a.ell(x, y, r.uniform(1.2, 3.2)).fill("#ffffff", .8 - y / 520)
    for R, al in ((430, .13), (330, .18), (240, .3)):
        a.ell(960, 700, R).fill("#fff0a8", al)
    a.ell(960, 700, 165).fill("#fff3bd")
    for _ in range(12):
        x, y = r.uniform(-100, W), r.uniform(180, 640)
        L = r.uniform(120, 330)
        for i in range(3):
            a.ell(x + r.uniform(-60, 60), y + i * 9, L * r.uniform(.4, 1), 6)\
                .fill("#ffd9b0", .3)

    def skyline(col, line, seed, top0, top1, lw, litp):
        q = random.Random(seed)
        x = -30
        while x < W:
            w = q.uniform(100, 190)
            # los edificios bajan hacia el centro para dejar sitio al sol
            c = 1 - abs((x + w / 2) / W - .5) * 2
            y = top0 + (top1 - top0) * c + q.uniform(-60, 60)
            a.rect(x, y, w, H - y).fill(col)
            a.rect(x, y, 13, H - y).fill(mix(col, "#1d1546", .35))
            a.rect(x + w - 8, y, 8, H - y).fill(mix(col, "#ffb27a", .55))
            nx = int(w // 30)
            for yy in range(int(y + 26), 990, 34):
                for i in range(nx - 1):
                    lit = q.random() < litp
                    a.rect(x + 22 + i * (w - 34) / (nx - 1), yy, 15, 19)\
                        .fill("#ffe48a" if lit else mix(col, "#1d1546", .3))
            a.rect(x, y, w, H - y).line(line, lw)
            a.rect(x - 5, y - 9, w + 10, 13).fill(mix(col, "#ffb27a", .4))\
                .line(line, lw)
            if q.random() < .4:
                h = q.uniform(50, 100)
                a.poly([(x + w / 2, y - 9), (x + w / 2, y - h)], False)\
                    .line(line, lw + 1.5)
                a.ell(x + w / 2, y - h, 6).fill(RED_L).line(line, lw - 1)
            x += w + q.uniform(-4, 14)
    skyline("#b0628f", "#7a3f78", 4, 430, 760, 3, .15)
    skyline("#5f4a92", "#2f2358", 9, 560, 850, 4, .32)

    a.c.translate(0, -74)
    # azotea: peto de piedra y suelo de baldosa en perspectiva
    a.rect(0, 1010, W, 344).fill("#a8564f").clip()
    ys = (1010, 1036, 1070, 1114, 1172, 1250, 1360)
    for j in range(6):
        for i in range(-16, 17):
            def P(i, y):
                return 960 + i * 118 * (1 + (y - 1010) / 210)
            if (i + j) % 2:
                a.poly([(P(i, ys[j]), ys[j]), (P(i + 1, ys[j]), ys[j]),
                        (P(i + 1, ys[j + 1]), ys[j + 1]),
                        (P(i, ys[j + 1]), ys[j + 1])]).fill("#984a49")
    a.rect(0, 1010, W, 20).fill("#5b2430", .5)
    a.unclip()
    a.rect(0, 916, W, 96).fill("#d9a889")
    for x in range(-20, W, 120):                     # balaustres
        a.rect(x + 22, 946, 76, 66).fill("#8f5a68")
        a.rect(x + 22, 946, 76, 9).fill("#6e3f55")
        a.rect(x + 22, 946, 76, 66).line(INK, 3)
        a.poly([(x + 100, 948), (x + 100, 1008)], False).line("#f2cda6", 5)
    a.rect(-9, 900, W + 18, 30).fill("#ffe0b5")
    a.rect(-9, 918, W + 18, 12).fill("#c98f78")
    a.rect(-9, 900, W + 18, 30).line(INK, 4)
    a.poly([(0, 1011), (W, 1011)], False).line(INK, 4)
    p = os.path.join(MENU, "main-bg.jpg")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    a.image().convert("RGB").save(p, quality=92, subsampling=0)
    SS = keep
    # sombra de la escaladora, aparte porque su posición depende del formato
    a = Art(400, 100)
    a.ell(200, 50, 190, 42).fill("#3a1730", .36)
    save(a.image(), os.path.join(MENU, "shadow.png"))


def spark():
    """Chispa luminosa: el juego la tiñe y la pinta sumando luz."""
    y, x = np.mgrid[:32, :32]
    r = np.hypot(x - 15.5, y - 15.5) / 15.5
    glow = np.clip(1 - r, 0, 1) ** 2 * .75 + np.clip((.34 - r) * 6, 0, 1)
    out = np.full((32, 32, 4), 255, np.uint8)
    out[..., 3] = (np.clip(glow, 0, 1) * 255).astype(np.uint8)
    save(Image.fromarray(out, "RGBA"), os.path.join(COMMON, "spark.png"),
         straight=True)


def hud():
    # panel del marcador
    a = Art(519, 275)
    a.rect(12, 12, 495, 251, 44).fill(INK)
    a.rect(20, 20, 479, 235, 37).fill(STONE).clip()
    a.rect(20, 238, 479, 20).fill(STONE_D)
    a.rect(20, 20, 9, 240).fill(STONE_D)
    a.unclip()
    a.rect(37, 37, 445, 199, 24).fill("#33407c").clip()
    a.rect(37, 37, 445, 62).fill("#4656a0")
    a.rect(37, 214, 445, 30).fill("#262f61")
    a.unclip()
    a.rect(37, 37, 445, 199, 24).line(INK, 7)
    save(a.image(), os.path.join(COMMON, "status.png"))

    # fondos del retrato: el tono de cada jugador en dos planos
    def out(name):
        return os.path.join(CLIMBER_OUT, name)
    for name, col in (("blue", "#3f7fe0"), ("green", "#4fc24a"),
                      ("orange", "#ff9a2e"), ("pink", "#ff8fd0"),
                      ("red", "#e8453f"), ("violet", "#9a5fe0"),
                      ("white", "#eef1fb"), ("yellow", "#ffd23f")):
        a = Art(300, 300)
        a.ell(150, 150, 147).fill(mix(col, "#2a1a50", .3)).clip()
        a.ell(178, 124, 142).fill(col)
        a.ell(205, 92, 82).fill(mix(col, "#ffffff", .22))
        a.unclip()
        save(a.image(), out("mini_b_%s.png" % name))

    def ring():
        a = Art(300, 300)
        a.ell(150, 150, 141).line(INK, 17)
        a.ell(150, 150, 141).line(GOLD_D, 10)
        a.c.new_path()
        a.c.arc(150, 150, 141, -2.5, .95)
        a.line(GOLD, 10)
        a.c.new_path()
        a.c.arc(150, 150, 142, -1.3, -.35)
        a.line(GOLD_L, 4)
        return np.asarray(unpremul(a.image())).astype(float)
    rg = ring()
    save(Image.fromarray(rg.astype(np.uint8), "RGBA"), out("mini_shadow.png"),
         straight=True)
    # retratos: solo se repinta el aro exterior, la cara no se toca
    yy, xx = np.mgrid[0:300, 0:300]
    # borde interior duro: así regenerar no acumula semitransparencias
    outer = np.hypot(xx + .5 - 150, yy + .5 - 150) > 133.5
    rg[~outer, 3] = 0
    fem = os.path.join(CLIMBER, "female")
    for n in sorted(os.listdir(fem)):
        if not n.startswith("miniclimber"):
            continue
        im = np.asarray(Image.open(os.path.join(fem, n)).convert("RGBA"))\
            .astype(float).copy()
        im[outer, 3] = 0
        al = rg[..., 3:] / 255
        oa = al + im[..., 3:] / 255 * (1 - al)
        col = (rg[..., :3] * al + im[..., :3] * im[..., 3:] / 255 * (1 - al)) \
            / np.maximum(oa, 1e-6)
        res = np.concatenate([col, oa * 255], 2).round().astype(np.uint8)
        save(Image.fromarray(res, "RGBA"), out(os.path.join("female", n)),
             straight=True)


def furniture():
    # papelera
    a = Art(192, 175)
    for x in (94, 172):
        a.poly([(x, 52), (x, 164)], False).line(INK, 12)
        a.poly([(x, 52), (x, 164)], False).line(STEEL_D, 6)
        a.poly([(x - 9, 166), (x + 9, 166)], False).line(INK, 9)
    body = [(102, 48), (164, 48), (158, 144), (108, 144)]
    a.poly(body).fill("#3f9a72").clip()
    a.poly([(102, 48), (120, 48), (122, 144), (108, 144)]).fill("#28705a")
    a.poly([(152, 60), (148, 134)], False).line("#86d3a4", 5)
    a.rect(98, 84, 70, 13).fill("#f3ebdd")
    a.unclip()
    a.poly(body).line(INK, 3.5)
    a.ell(133, 48, 33, 9).fill("#28705a").line(INK, 3.5)
    a.ell(133, 49, 24, 5).fill(INK)
    save(shadow(a.image(), -16, 5, 5, .4), "bin.png")

    # banco
    a = Art(415, 235)
    for x in (88, 300):
        a.poly([(x, 176), (x - 6, 210)], False).line(INK, 14).line(STEEL_D, 7)
        a.poly([(x + 26, 160), (x + 26, 194)], False).line(INK, 14)\
            .line(STEEL_D, 7)
        a.poly([(x + 28, 158), (x + 38, 66)], False).line(INK, 14)\
            .line(STEEL_D, 7)

    def plank(p):
        a.poly(p).fill(WOOD).clip()
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = p
        a.poly([(x0, y0), (x1, y1), (x1, y1 + 5), (x0, y0 + 5)]).fill(WOOD_L)
        a.poly([(x3, y3), (x2, y2), (x2, y2 - 6), (x3, y3 - 6)]).fill(WOOD_D)
        a.unclip()
        a.poly(p).line(INK, 3.5)
    plank([(82, 70), (364, 70), (362, 90), (80, 90)])
    plank([(78, 98), (360, 98), (358, 118), (76, 118)])
    plank([(84, 140), (366, 140), (362, 154), (76, 154)])
    plank([(74, 157), (360, 157), (355, 172), (64, 172)])
    plank([(62, 175), (353, 175), (351, 189), (60, 189)])
    save(shadow(a.image(), -18, 6, 6, .4), "banco.png")


# ---------------------------------------------------------------------------
# Cielo, nubes y ciudad (contornos más suaves: perspectiva atmosférica)
# ---------------------------------------------------------------------------

def cloud_art(a, w, h, seed, line="#6f92cf", lw=3.0,
              pal=("#a9c6f0", "#b9d1f5", "#dfebfd", "#ffffff")):
    r = random.Random(seed)
    m = 8
    base = h - m - h * .16
    n = max(4, int(w / 62))
    blobs = []
    for i in range(n):
        t = (i + .5) / n
        env = math.sin(math.pi * t) ** .7
        R = h * (.13 + .24 * env) * r.uniform(.9, 1.12)
        blobs.append((m + R + (w - 2 * m - 2 * R) * t, base - R * .45, R))
    for i in range(max(2, n // 2)):
        t = .5 + (i - (n // 2 - 1) / 2) * .17 + r.uniform(-.04, .04)
        R = h * r.uniform(.2, .27)
        y = max(m + R, base - h * (.42 - abs(t - .5) * .5))
        blobs.append((w * t, y, R))

    def shape():
        a.c.new_path()
        for x, y, R in blobs:
            a.c.new_sub_path()
            a.c.arc(x, y, R, 0, 2 * math.pi)
        x0, x1 = blobs[0][0], blobs[n - 1][0]
        rr = h * .1
        a.c.new_sub_path()
        a.c.arc(x1, base, rr, -math.pi / 2, math.pi / 2)
        a.c.arc(x0, base, rr, math.pi / 2, 1.5 * math.pi)
        a.c.close_path()
        return a
    shape().line(line, lw * 2)
    shape().fill(pal[0]).clip()                       # sombra
    # cada bola se pinta de atrás adelante con su luz arriba a la derecha
    for x, y, R in sorted(blobs, key=lambda b: b[1]):
        a.ell(x, y, R).fill(pal[1])
        a.ell(x + R * .07, y - R * .10, R * .93).fill(pal[2])
        a.ell(x + R * .15, y - R * .20, R * .82).fill(pal[3])
    a.rect(0, 0, w, h).grad(0, base - h * .12, 0, base + h * .1,
                            (0, pal[0], 0), (1, pal[0], .9))
    a.unclip()


def clouds():
    for name, w, h, seed in (("cloud", 450, 157, 3), ("cloud_00", 458, 239, 11),
                             ("cloud_01", 514, 196, 21),
                             ("cloud_02", 338, 171, 33),
                             ("cloud_03", 199, 122, 41)):
        a = Art(w, h)
        cloud_art(a, w, h, seed)
        save(a.image(), name + ".png")


# nombre, degradado, cirros, nubes (paleta, contorno, opacidad)
SKIES = (
    ("tile", ((0, "#2f7fd6", 1), (.45, "#6bb6ee", 1), (.8, "#bfe6f7", 1),
              (1, "#fff0d2", 1)), "#ffffff",
     ("#a9c6f0", "#b9d1f5", "#dfebfd", "#ffffff"), "#c4ddf6", .55),
    ("tile_sunset", ((0, "#46378f", 1), (.35, "#b3559a", 1),
                     (.68, "#ff8f6b", 1), (.88, "#ffc977", 1),
                     (1, "#ffe9b0", 1)), "#ffd2b0",
     ("#c56a98", "#e58a94", "#ffb799", "#ffdcb0"), "#f0a09a", .6),
    ("tile_night", ((0, "#090d2c", 1), (.45, "#182358", 1),
                    (.8, "#333c7c", 1), (1, "#5b5593", 1)), "#7f8fd0",
     ("#2c3670", "#364180", "#424f92", "#5562a6"), "#4a5698", .5),
)


def sky():
    """Mismas nubes en los tres cielos: el juego funde uno sobre otro."""
    global SS
    keep, SS = SS, 1
    for ratio, w, h in (("4:3", 2048, 1640), ("16:9", 1920, 1080),
                        ("16:10", 1638, 1024), ("10:16", 900, 1440),
                        ("9:16", 1080, 1920)):
        for name, stops, cirrus, pal, line, alpha in SKIES:
            if name != "tile" and ratio not in ("4:3", "16:9"):
                continue                 # el juego solo usa estos dos
            a = Art(w, h)
            a.rect(0, 0, w, h).grad(0, 0, 0, h, *stops)
            if name == "tile":           # haces de luz
                for t0, t1 in ((1.75, 1.83), (1.93, 2.06), (2.18, 2.24),
                               (2.38, 2.5)):
                    L = 2 * max(w, h)
                    a.poly([(w * 1.02, -h * .08),
                            (w * 1.02 + L * math.cos(t0), L * math.sin(t0)),
                            (w * 1.02 + L * math.cos(t1), L * math.sin(t1))])\
                        .fill("#ffffff", .07)
            elif name == "tile_sunset":  # resplandor en el horizonte
                for R, al in ((.6, .1), (.45, .12), (.3, .16)):
                    a.ell(w * .9, h * .8, R * h).fill("#fff0a8", al)
            else:
                q = random.Random(77)
                for _ in range(230):
                    y = q.random() ** 1.4 * h * .8
                    a.ell(q.uniform(0, w), y, q.choice((1.2, 1.6, 2.2, 3.2)))\
                        .fill("#ffffff", q.uniform(.45, .95) * (1 - y / h))
                x, y, R = w * .87, h * .3, h * .055
                for k, al in ((2.4, .06), (1.7, .1)):
                    a.ell(x, y, R * k).fill("#dfe6ff", al)
                a.ell(x, y, R).fill("#f6f1d8")
                for dx, dy, k in ((-.3, -.2, .24), (.25, .3, .18),
                                  (.3, -.4, .12)):
                    a.ell(x + dx * R, y + dy * R, k * R).fill("#ddd5b8")
            r = random.Random(w)
            for _ in range(15):          # cirros
                x, y = r.uniform(-.1, 1) * w, r.uniform(.05, .78) * h
                L, H = r.uniform(.12, .34) * w, r.uniform(.006, .014) * h
                for i in range(3):
                    q = L * r.uniform(.4, 1)
                    a.ell(x + r.uniform(-.1, .4) * L + q / 2, y + i * H * .9,
                          q / 2, H * .6, -.03).fill(cirrus, .22)
            for i in range(7):           # cúmulos en el horizonte
                cw, ch = r.uniform(.2, .34) * w, r.uniform(.1, .16) * h
                a.c.save()
                a.c.translate(i / 6.5 * w - cw * .4,
                              h * r.uniform(.70, .78) - ch)
                a.c.push_group()
                cloud_art(a, int(cw), int(ch), i + w, line=line, lw=1.5,
                          pal=pal)
                a.c.pop_group_to_source()
                a.c.paint_with_alpha(alpha)
                a.c.restore()
            p = os.path.join(OUT, ratio, name + ".jpg")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            a.image().convert("RGB").save(p, quality=92, subsampling=0)
    SS = keep


CINK = "#3d4a7a"
GLOW = False


def tower(a, x, w, top, bottom, col, seed, cols, step, side=0, lit=.22,
          style="grid"):
    """Rascacielos cel; side>0 añade la cara en sombra a la izquierda."""
    dark, light = mix(col, "#34407a", .38), mix(col, "#ffffff", .35)
    r = random.Random(seed)
    if GLOW:
        # Capa nocturna: solo ventanas encendidas. Borra lo que tapa detrás.
        a.c.set_operator(cairo.OPERATOR_CLEAR)
        a.rect(x - side - 5, top - 9, w + side + 10, bottom - top + 9)\
            .fill("#000000")
        a.c.set_operator(cairo.OPERATOR_OVER)
        cw = (w - 22) / cols
        for y in range(int(top + 26), int(bottom - step), step):
            for i in range(cols):
                if r.random() < .42:
                    a.rect(x + 9 + i * cw, y, cw * (.62 if style == "grid"
                                                    else .8), step * .5)\
                        .fill(r.choice(("#ffe48a", "#ffd166", "#fff2bd")))
        return
    if side:
        p = [(x - side, top + side * .45), (x, top), (x, bottom),
             (x - side, bottom)]
        a.poly(p).fill(dark)
        for y in range(int(top + step), int(bottom), step):
            a.poly([(x - side + 5, y + side * .25), (x - 6, y),
                    (x - 6, y + step * .42),
                    (x - side + 5, y + side * .25 + step * .42)])\
                .fill(mix(dark, "#34407a", .4))
        a.poly(p).line(CINK, 4)
    a.rect(x, top, w, bottom - top).fill(col)
    a.rect(x + w - 9, top, 9, bottom - top).fill(light)
    g = w - 22
    cw = g / cols
    for j, y in enumerate(range(int(top + 26), int(bottom - step), step)):
        if style == "band":
            a.rect(x + 9, y, w - 26, step * .5).fill("#6f9fd4")
            a.rect(x + 9, y, w - 26, step * .16).fill("#a9d2f0")
            for i in range(1, cols):
                a.poly([(x + 9 + i * (w - 26) / cols, y),
                        (x + 9 + i * (w - 26) / cols, y + step * .5)], False)\
                    .line(col, 3)
        else:
            for i in range(cols):
                on = r.random() < lit
                a.rect(x + 9 + i * cw, y, cw * .62, step * .58)\
                    .fill("#ffe48a" if on else mix(dark, "#5f8fd0", .45))
                if not on:
                    a.rect(x + 9 + i * cw + cw * .4, y, cw * .22, step * .58)\
                        .fill("#9cc6ec")
    a.rect(x, top, w, bottom - top).line(CINK, 4)
    a.rect(x - 5, top - 9, w + 10, 13).fill(light).line(CINK, 4)


def antenna(a, x, y, h):
    if not GLOW:
        a.poly([(x, y), (x, y - h)], False).line(CINK, 6)
    a.ell(x, y - h, 6).fill(RED).line(CINK, 3)


def city():
    """Ciudad de fondo y, aparte, sus luces nocturnas."""
    global GLOW
    for GLOW, suffix in ((False, ""), (True, "-lights")):
        city_pair(suffix)
    GLOW = False


def city_pair(suffix):
    a = Art(430, 1500)
    antenna(a, 214, 100, 58)
    tower(a, 286, 136, 210, 1510, "#b9c3e6", 1, 5, 38, lit=.05)
    if not GLOW:
        a.rect(320, 168, 58, 42).fill("#9aa6d4").line(CINK, 4)
    tower(a, 150, 138, 108, 1510, "#d7c9dd", 2, 4, 44, side=34, style="band")
    tower(a, 40, 92, 330, 1510, "#a9c9e2", 3, 3, 40, side=38, lit=.05)
    if not GLOW:
        a.poly([(40, 321), (132, 321), (132, 270)]).fill("#c9e2f2").line(CINK, 4)
    save(a.image(), "left-city%s.png" % suffix)

    a = Art(453, 1200)
    antenna(a, 232, 130, 86)
    if not GLOW:
        a.poly([(188, 190), (206, 122), (258, 122), (276, 190)])\
            .fill("#c8cdea").line(CINK, 4)
        a.poly([(188, 190), (206, 122), (222, 122), (214, 190)])\
            .fill("#8f9ccc")
        a.poly([(188, 190), (206, 122), (258, 122), (276, 190)]).line(CINK, 4)
    tower(a, 340, 106, 330, 1210, "#d9c3cf", 7, 4, 36, lit=.05)
    tower(a, 142, 180, 190, 1210, "#b4c4ea", 8, 5, 46, side=44, style="band")
    tower(a, 48, 104, 440, 1210, "#c9d6ea", 9, 4, 38, side=40, lit=.05)
    # depósito de agua
    if not GLOW:
        a.rect(74, 382, 54, 42, 5).fill("#c98f6b").line(CINK, 4)
        a.poly([(68, 384), (101, 358), (134, 384)]).fill("#a5654f")\
            .line(CINK, 4)
    save(a.image(), "right-city%s.png" % suffix)


ALL = (spark, titles, menu_background, hud, hero, window, glass, room, borders, roofs, ground_floor, static_enemy,
       electricity, plants, powerups, ground, furniture, clouds, sky, city)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        OUT = COMMON = MENU = sys.argv[1]
        CLIMBER_OUT = os.path.join(sys.argv[1], "climber")
    else:
        CLIMBER_OUT = CLIMBER
    from multiprocessing import get_context
    with get_context("fork").Pool(min(4, os.cpu_count() or 1)) as pool:
        jobs = [(fn, pool.apply_async(fn)) for fn in ALL]
        for fn, job in jobs:
            job.get()
            print("  %s" % fn.__name__)
    print("Gráficos generados en", OUT)
