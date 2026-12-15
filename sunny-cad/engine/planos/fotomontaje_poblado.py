"""Fotomontaje de Poblado Villa Campestre 13: carport y módulos sobre la foto de dron del usuario.

No es un plano: es una imagen de cómo se vería la instalación terminada, para el cliente. La foto
(cenital) y el resultado quedan en `unifilares/privado/` (fuera de git). La geometría sale del
modelo de `casas_poblado` (mm) y se lleva a la foto con la calibración de la teja este:
x = 5930 → 1098 px, x = 9100 → 1335 px; y = 0 (fachada) → 935 px, y = 8050 → 325 px.

Uso: python -m engine.planos.fotomontaje_poblado
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from engine.planos import casas_poblado as cp
from engine.planos.casas_primavera import LARGO_MOD
from engine.planos.unifilar_casas import SALIDA

FOTO = SALIDA / "insumos" / "poblado13_146.jpg"
# calibración (px de la foto por mm del modelo) sobre la teja este
KX = (1335 - 1098) / (cp.W_C - cp.X_LS)
KY = (935 - 325) / cp.D_T
CENTRO = (1000.0, 562.0)  # punto principal de la foto (centro)
DESPL = 0.045  # desplazamiento radial de lo que está ≈ 1,2 m sobre la teja (perspectiva del dron)
SOMBRA = (30, 8)  # sombra del carport sobre la teja (px): sol del oeste, según la foto
SS = 4  # sobremuestreo


def px(x: float, y: float, alto: bool = False) -> tuple[float, float]:
    u, v = 1098 + (x - cp.X_LS) * KX, 935 - y * KY
    if alto:
        u += DESPL * (u - CENTRO[0])
        v += DESPL * (v - CENTRO[1])
    return u, v


def _modulo(w: int, h: int, semilla: int) -> Image.Image:
    """Módulo bifacial de doble vidrio (144 medias celdas, 24 × 6) visto desde arriba, con el
    largo en horizontal: marco de aluminio, celdas oscuras, juntas translúcidas y reflejo del
    cielo."""
    rng = np.random.default_rng(semilla)
    a = np.zeros((h, w, 3), float)
    a[:] = (44, 48, 54)  # juntas: se ve la sombra de la teja a través del vidrio
    marco = max(2, round(35 * w / LARGO_MOD))
    nx, ny = 24, 6
    gx = (w - 2 * marco) / nx
    gy = (h - 2 * marco) / ny
    jt = max(1.0, 2.5 * w / LARGO_MOD * 1.2)  # junta entre celdas
    yy, xx = np.mgrid[0:h, 0:w]
    base = np.array([17, 23, 37], float) + rng.normal(0, 1.2, 3)
    for i in range(nx):
        for j in range(ny):
            x0 = marco + i * gx + jt / 2 + (gx * 0.35 if i >= nx // 2 else 0) * 0
            y0 = marco + j * gy + jt / 2
            x1, y1 = marco + (i + 1) * gx - jt / 2, marco + (j + 1) * gy - jt / 2
            if i == nx // 2:  # caja de conexión central (medias celdas): junta algo mayor
                x0 += jt
            m = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
            c = base + rng.normal(0, 1.6, 3)
            a[m] = c
    # busbars (hilos finos a lo largo del lado corto de cada celda)
    for i in range(nx):
        for k in range(1, 4):
            xb = marco + i * gx + k * gx / 4
            m = (np.abs(xx - xb) < max(0.5, w / 2000)) & (yy > marco) & (yy < h - marco)
            a[m] = a[m] * 0.88 + np.array([110, 116, 124]) * 0.12
    # marco de aluminio anodizado (visto desde arriba, con la luz del oeste)
    fm = (xx < marco) | (xx >= w - marco) | (yy < marco) | (yy >= h - marco)
    a[fm] = (158, 163, 168)
    a[(xx < marco) & fm] = (178, 182, 186)
    borde = (xx < 1) | (xx >= w - 1) | (yy < 1) | (yy >= h - 1)
    a[borde] = (70, 72, 76)
    interior = (((xx == marco) | (xx == w - marco - 1)) & (yy >= marco) & (yy < h - marco)) | (
        ((yy == marco) | (yy == h - marco - 1)) & (xx >= marco) & (xx < w - marco)
    )
    a[interior] = (95, 98, 102)
    a += rng.normal(0, 1.6, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def montaje() -> Image.Image:
    foto = Image.open(FOTO).convert("RGB")
    W, H = foto.size
    # --- sombra del carport sobre la teja (recortada a la cubierta) -------------------------
    sombra = Image.new("L", (W * SS, H * SS), 0)
    ds = ImageDraw.Draw(sombra)
    x0m, y0m, x1m, y1m = cp.modulos()[0][0], cp.Y0, cp.modulos()[0][2], cp.Y0 + cp.L_FILA
    a, b = px(x0m, y1m, True), px(x1m, y0m, True)
    ds.rectangle([(a[0] + SOMBRA[0]) * SS, (a[1] + SOMBRA[1]) * SS, (b[0] + SOMBRA[0]) * SS,
                  (b[1] + SOMBRA[1]) * SS], fill=215)  # fmt: skip
    for yp in cp.P_Y:  # sombras de las vigas al oeste de los módulos
        a, b = px(cp.x_viga(yp), yp + 40), px(x0m, yp - 40)
        ds.rectangle([(a[0] + SOMBRA[0]) * SS, a[1] * SS, (b[0] + SOMBRA[0]) * SS,
                      (b[1] + SOMBRA[1]) * SS], fill=140)  # fmt: skip
    sombra = sombra.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(5))
    techo = Image.new("L", (W, H), 0)  # solo sobre la cubierta (no en el patio, 6 m abajo)
    ImageDraw.Draw(techo).rectangle([1060, 140, 1336, 935], fill=255)
    sombra = Image.fromarray((np.asarray(sombra, float) * np.asarray(techo) / 255).astype(np.uint8))
    oscuro = Image.blend(foto, Image.new("RGB", (W, H), (25, 27, 32)), 0.62)
    foto = Image.composite(oscuro, foto, sombra)
    capa = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)

    def caja(x0, y0, x1, y1, color, alto=True, borde=None):
        a, b = px(x0, y1, alto), px(x1, y0, alto)
        d.rectangle([a[0] * SS, a[1] * SS, b[0] * SS, b[1] * SS], fill=color, outline=borde,
                    width=SS)  # fmt: skip

    # --- columnas (cabeza bajo la viga), amarre y platinas P3 -------------------------------
    for x, y, _ in cp.estructura()["columnas"]:
        caja(x - 50, y - 50, x + 50, y + 50, (150, 156, 162, 255), True, (90, 94, 98, 255))
    xa = cp.X_COL[-1] - 75
    caja(xa - 25, cp.P_Y[0], xa + 25, cp.P_Y[-1], (175, 180, 186, 255), True)
    for yp in cp.P_Y:
        if yp < cp.D_T:
            caja(cp.X_LS - cp.APOYO, yp - 150, cp.X_LS, yp + 150, (105, 108, 112, 255), False,
                 (70, 72, 75, 255))  # fmt: skip
    # --- vigas C 150×50 galvanizadas (brillo en el ala superior) ----------------------------
    for yp in cp.P_Y:
        caja(cp.x_viga(yp), yp - 25, cp.W_C - 60, yp + 25, (186, 192, 198, 255), True,
             (110, 114, 118, 255))  # fmt: skip
        caja(cp.x_viga(yp), yp + 5, cp.W_C - 60, yp + 15, (225, 229, 233, 255), True)
    # --- caja de paso y coraza DC hacia la fachada ------------------------------------------
    yd = cp.Y_DC
    caja(cp.X_COL[-1] - 60, yd - 60, cp.X_COL[-1] + 60, yd + 60, (210, 210, 205, 255), True,
         (120, 120, 118, 255))  # fmt: skip
    caja(cp.X_COL[-1], yd - 15, cp.W_C + 40, yd + 15, (150, 150, 146, 255), False)
    capa = capa.resize((W, H), Image.LANCZOS)
    foto = Image.alpha_composite(foto.convert("RGBA"), capa)
    # --- módulos -----------------------------------------------------------------------------
    for i, (x0, y0, x1, y1) in enumerate(cp.modulos()):
        a, b = px(x0, y1, True), px(x1, y0, True)
        w, h = round(b[0] - a[0]), round(b[1] - a[1])
        m = _modulo(w * SS, h * SS, 13 + i).resize((w, h), Image.LANCZOS)
        foto.paste(m, (round(a[0]), round(a[1])))
    # reflejo del cielo sobre el vidrio: degradado y nubes suaves (baja frecuencia) en todo el campo
    a, b = px(x0m, y1m, True), px(x1m, y0m, True)
    caja_f = (round(a[0]), round(a[1]), round(b[0]), round(b[1]))
    wf, hf = caja_f[2] - caja_f[0], caja_f[3] - caja_f[1]
    rng = np.random.default_rng(7)
    nubes = np.asarray(Image.fromarray((rng.random((6, 3)) * 255).astype(np.uint8)).resize(
        (wf, hf), Image.BICUBIC), float) / 255  # fmt: skip
    yy, xx = np.mgrid[0:hf, 0:wf]
    t = 0.10 + 0.14 * (1 - yy / hf) * (0.6 + 0.4 * xx / wf) + 0.07 * nubes
    reg = np.asarray(foto.crop(caja_f).convert("RGB"), float)
    vidrio = (reg.mean(axis=2) < 120)[..., None]  # solo el vidrio, no los marcos
    cielo = np.array([182, 196, 214], float)
    reg = np.where(vidrio, reg * (1 - t[..., None]) + cielo * t[..., None], reg)
    foto.paste(Image.fromarray(np.clip(reg, 0, 255).astype(np.uint8)).convert("RGBA"), caja_f[:2])
    # armonizar con la foto: leve desenfoque y grano
    out = foto.convert("RGB")
    caja_m = (1060, 180, 1345, 935)
    zona = out.crop(caja_m).filter(ImageFilter.GaussianBlur(0.45))
    arr = np.asarray(zona, float) + np.random.default_rng(1).normal(0, 2.5, (*zona.size[::-1], 3))
    out.paste(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), caja_m[:2])
    return out


# ------------------------------------------------------------------------------- vistas oblicuas
VERT = 0.72  # px verticales por px horizontales (cámara a ≈ 45° sobre el horizonte)
# Calibración de la teja este (plano de la corona, z = 0) en cada foto oblicua, en px de la foto
# original: (x, y) del modelo → (u, v). Esquinas: fachada (y = 0) y fin de la teja (y = D_T).
VISTAS = {
    "OBLICUO": ("poblado13_150.png", {(cp.X_LS, 0.0): (160.0, 198.75),
                                     (cp.W_C, 0.0): (232.5, 207.5),
                                     (cp.W_C, cp.D_T): (228.75, 75.0),
                                     (cp.X_LS, cp.D_T): (163.75, 75.0)}),
    "NORTE": ("poblado13_152.webp", {(cp.W_C, 0.0): (165.0, 78.0), (cp.X_LS, 0.0): (215.0, 80.0),
                                    (cp.W_C, cp.D_T): (150.0, 190.0),
                                    (cp.X_LS, cp.D_T): (218.0, 190.0)}),
    "SUROESTE": ("poblado13_153.webp", {(cp.X_LS, 0.0): (393.0, 158.0),
                                       (cp.W_C, 0.0): (472.0, 162.0),
                                       (cp.W_C, cp.D_T): (408.0, 62.0),
                                       (cp.X_LS, cp.D_T): (335.0, 58.0)}),
    "ESTE": ("poblado13_154.webp", {(cp.W_C, 0.0): (154.0, 177.5), (cp.X_LS, 0.0): (205.0, 145.0),
                                   (cp.W_C, cp.D_T): (317.5, 265.0),
                                   (cp.X_LS, cp.D_T): (355.0, 227.5)}),
}  # fmt: skip
ESC_OBL = 4  # las fotos oblicuas son pequeñas: se trabaja a 4× y se entrega a 3×


def _homografia(src, dst) -> np.ndarray:
    filas, b = [], []
    for (x, y), (u, v) in zip(src, dst, strict=True):
        filas.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        filas.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    h = np.linalg.solve(np.array(filas, float), np.array(b, float))
    return np.append(h, 1).reshape(3, 3)


def _coef_perspectiva(dst, src) -> list[float]:
    """Coeficientes de PIL (salida → entrada) para llevar el cuadrilátero src a dst."""
    h = _homografia(dst, src)
    return list((h / h[2, 2]).flatten()[:8])


class Camara:
    """Proyección aproximada: homografía del plano de la corona y vertical de la foto."""

    def __init__(self, puntos: dict, esc: float):
        self.h = _homografia(list(puntos), [(u * esc, v * esc) for u, v in puntos.values()])

    def _plano(self, x, y):
        q = self.h @ np.array([x, y, 1.0])
        return q[0] / q[2], q[1] / q[2]

    def __call__(self, x: float, y: float, z: float = 0.0) -> tuple[float, float]:
        u, v = self._plano(x, y)
        u2, v2 = self._plano(x + 1000, y)
        u3, v3 = self._plano(x, y + 1000)
        esc = (math.hypot(u2 - u, v2 - v) + math.hypot(u3 - u, v3 - v)) / 2  # px por metro
        return u, v - z / 1000 * esc * VERT


def _area(pts) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True))


def _caja(d, P, caja, color, signo, tapa=True) -> None:
    """Caja (x0, x1, y0, y1, z0, z1) con sus caras visibles (orientación) y sombreado: luz del
    oeste y de arriba."""
    x0, x1, y0, y1, z0, z1 = caja
    caras = [
        ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], 0.80),  # sur
        ([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], 0.72),  # norte
        ([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], 0.62),  # este (sombra)
        ([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], 0.95),  # oeste (sol)
    ]
    if tapa:
        caras.append(([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], 1.0))
    for pts, f in caras:
        q = [P(*p) for p in pts]
        if _area(q) * signo > 0:
            c = tuple(min(255, round(v * f)) for v in color[:3]) + (255,)
            d.polygon(q, fill=c, outline=tuple(round(v * 0.6) for v in color[:3]) + (255,))


def montaje_vista(nombre: str) -> Image.Image:
    archivo, puntos = VISTAS[nombre]
    foto = Image.open(SALIDA / "insumos" / archivo).convert("RGB")
    foto = foto.resize((foto.width * ESC_OBL, foto.height * ESC_OBL), Image.LANCZOS)
    W, H = foto.size
    P = Camara(puntos, ESC_OBL)
    signo = 1 if _area([P(0, 0, 0), P(1000, 0, 0), P(1000, 1000, 0), P(0, 1000, 0)]) > 0 else -1
    zr = cp.Z_PR
    zm = cp.z_mod(cp.P_Y[0]) - zr  # cara inferior de los módulos sobre la corona
    zc = cp.z_cab(cp.P_Y[0]) - zr
    x0m, x1m = cp.modulos()[0][0], cp.modulos()[0][2]
    y0m, y1m = cp.Y0, cp.Y0 + cp.L_FILA
    # sombra sobre la teja (sol del oeste: hacia el este), recortada a la teja
    s_ = Image.new("L", (W, H), 0)
    zt, dx = cp.Z_FIB - zr, 700
    xs1 = min(x1m + dx, cp.W_C - cp.E_M)
    ImageDraw.Draw(s_).polygon([P(x0m + dx, y0m, zt), P(xs1, y0m, zt), P(xs1, cp.D_T, zt),
                                P(x0m + dx, cp.D_T, zt)], fill=185)  # fmt: skip
    s_ = s_.filter(ImageFilter.GaussianBlur(5))
    foto = Image.composite(Image.blend(foto, Image.new("RGB", (W, H), (30, 30, 34)), 0.6), foto,
                           s_)  # fmt: skip
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    gal = (178, 184, 190)
    cajas = []
    for x, y, _ in cp.estructura()["columnas"]:
        cajas.append(((x - 50, x + 50, y - 50, y + 50, cp.base(y) - zr, zc), gal))
    for yp in cp.P_Y:
        cajas.append(((cp.x_viga(yp), cp.W_C, yp - 25, yp + 25, zc, zc + cp.H_VIGA), gal))
        if yp < cp.D_T:
            cajas.append(((cp.X_LS - cp.APOYO, cp.X_LS, yp - 150, yp + 150, zc - 10, zc),
                          (95, 98, 102)))  # fmt: skip
    xa = cp.X_COL[-1] - 75
    cajas.append(((xa - 25, xa + 25, cp.P_Y[0], cp.P_Y[-1], zc - cp.H_AMARRE, zc), gal))
    yd = cp.Y_DC  # coraza DC: baja por la columna P3 y por la fachada
    cajas.append(((cp.X_COL[-1] + 50, cp.X_COL[-1] + 80, yd - 15, yd + 15, 0, zc - 80),
                  (130, 130, 126)))  # fmt: skip
    cajas.append(((cp.W_C, cp.W_C + 30, yd - 15, yd + 15, -2500, 0), (130, 130, 126)))
    for c, col in sorted(
        cajas, key=lambda it: P((it[0][0] + it[0][1]) / 2, (it[0][2] + it[0][3]) / 2, it[0][5])[1]
    ):
        _caja(d, P, c, col, signo)
    # canto del campo de módulos (marco), luego la cara superior con la textura
    _caja(d, P, (x0m, x1m, y0m, y1m, zm, zm + 35), (160, 165, 170), signo, tapa=False)
    foto = Image.alpha_composite(foto.convert("RGBA"), capa)
    k = 0.25  # px de textura por mm
    tw, th = round((x1m - x0m) * k), round((y1m - y0m) * k)
    tex = Image.new("RGB", (tw, th), (40, 44, 50))
    for i, (_, ya, _, yb) in enumerate(cp.modulos()):
        h_ = round((yb - ya) * k)
        m = _modulo(tw * 2, h_ * 2, 31 + i).resize((tw, h_), Image.LANCZOS)
        tex.paste(m, (0, round((y1m - yb) * k)))
    t = np.asarray(tex, float)
    yy, xx = np.mgrid[0:th, 0:tw]
    dst = [P(x0m, y1m, zm + 35), P(x1m, y1m, zm + 35), P(x1m, y0m, zm + 35), P(x0m, y0m, zm + 35)]
    lejos = 1 - yy / th if dst[0][1] < dst[3][1] else yy / th  # el borde más alto en la foto
    f = 0.12 + 0.28 * lejos + 0.05 * xx / tw  # más cielo reflejado en lo lejano (ángulo rasante)
    vid = (t.mean(axis=2) < 110)[..., None]
    t = np.where(vid, t * (1 - f[..., None]) + np.array([188, 200, 216]) * f[..., None], t)
    tex = Image.fromarray(np.clip(t, 0, 255).astype(np.uint8))
    src = [(0, 0), (tw, 0), (tw, th), (0, th)]
    plano = tex.transform((W, H), Image.PERSPECTIVE, _coef_perspectiva(dst, src), Image.BICUBIC)
    masc = Image.new("L", (W, H), 0)
    ImageDraw.Draw(masc).polygon(dst, fill=255)
    out = foto.convert("RGB")
    out.paste(plano, (0, 0), masc)
    # igualar la nitidez de la foto ampliada
    todos = dst + [P(cp.X_LS - cp.APOYO, cp.P_Y[0], 0), P(cp.W_C, cp.P_Y[0], -2500)]
    bx = [
        max(0, round(min(p[0] for p in todos)) - 40),
        max(0, round(min(p[1] for p in todos)) - 40),
        min(W, round(max(p[0] for p in todos)) + 40),
        min(H, round(max(p[1] for p in todos)) + 40),
    ]
    out.paste(out.crop(bx).filter(ImageFilter.GaussianBlur(1.6)), bx[:2])
    return out.resize((W * 3 // 4, H * 3 // 4), Image.LANCZOS)


def main() -> int:
    trabajos = [("FOTOMONTAJE", montaje)] + [
        (f"FOTOMONTAJE-{v}", lambda v=v: montaje_vista(v)) for v in VISTAS
    ]
    for nombre, f in trabajos:
        ruta = SALIDA / f"PRO-ELE-POBLADOVILLA-C13-{nombre}.jpg"
        f().save(ruta, quality=93)
        print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
