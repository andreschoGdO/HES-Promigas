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


# ------------------------------------------------------------------------------- vista oblicua
FOTO_OBL = SALIDA / "insumos" / "poblado13_150.png"
ESC_OBL = 4  # la foto oblicua es pequeña: se trabaja a 4× y se entrega a 3×
# calibración de la teja este (plano de la corona, z = 0) en la foto a 4×
PUNTOS_OBL = {
    (cp.X_LS, 0.0): (640.0, 795.0),
    (cp.W_C, 0.0): (930.0, 830.0),
    (cp.W_C, cp.D_T): (915.0, 300.0),
    (cp.X_LS, cp.D_T): (655.0, 300.0),
}
VERT = 0.72  # px verticales por px horizontales (cámara a ≈ 44° sobre el horizonte)


def _homografia(src, dst) -> np.ndarray:
    filas, b = [], []
    for (x, y), (u, v) in zip(src, dst, strict=True):
        filas.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        filas.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    h = np.linalg.solve(np.array(filas, float), np.array(b, float))
    return np.append(h, 1).reshape(3, 3)


H_OBL = _homografia(list(PUNTOS_OBL), list(PUNTOS_OBL.values()))


def po(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    """Punto del modelo (mm; z sobre la corona del muro este) → foto oblicua a 4×."""
    q = H_OBL @ np.array([x, y, 1.0])
    u, v = q[0] / q[2], q[1] / q[2]
    q2 = H_OBL @ np.array([x + 1000, y, 1.0])
    esc = math.hypot(q2[0] / q2[2] - u, q2[1] / q2[2] - v)  # px por metro en ese punto
    return u, v - z / 1000 * esc * VERT


def _coef_perspectiva(dst, src) -> list[float]:
    """Coeficientes de PIL (salida → entrada) para llevar el cuadrilátero src a dst."""
    h = _homografia(dst, src)
    return list((h / h[2, 2]).flatten()[:8])


def montaje_oblicuo() -> Image.Image:
    foto = Image.open(FOTO_OBL).convert("RGB")
    foto = foto.resize((foto.width * ESC_OBL, foto.height * ESC_OBL), Image.LANCZOS)
    W, H = foto.size
    zr = cp.Z_PR
    zm = cp.z_mod(cp.P_Y[0]) - zr  # cara inferior de los módulos sobre la corona
    zc = cp.z_cab(cp.P_Y[0]) - zr
    x0m, x1m = cp.modulos()[0][0], cp.modulos()[0][2]
    y0m, y1m = cp.Y0, cp.Y0 + cp.L_FILA
    # sombra sobre la teja (sol del oeste: hacia el este), recortada a la teja
    s_ = Image.new("L", (W, H), 0)
    ds = ImageDraw.Draw(s_)
    dx = 700
    zt = cp.Z_FIB - zr
    ds.polygon([po(x0m + dx, y0m, zt), po(min(x1m + dx, cp.W_C - 150), y0m, zt),
                po(min(x1m + dx, cp.W_C - 150), min(y1m, cp.D_T), zt),
                po(x0m + dx, min(y1m, cp.D_T), zt)], fill=190)  # fmt: skip
    ds.polygon([po(cp.X_LS, 0, zt), po(x0m + dx, 0, zt), po(x0m + dx, cp.D_T, zt),
                po(cp.X_LS, cp.D_T, zt)], fill=90)  # fmt: skip
    s_ = s_.filter(ImageFilter.GaussianBlur(6))
    foto = Image.composite(Image.blend(foto, Image.new("RGB", (W, H), (30, 30, 34)), 0.6), foto,
                           s_)  # fmt: skip
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(capa)
    gal, gal_osc, gal_cla = (168, 174, 180, 255), (118, 123, 128, 255), (205, 210, 214, 255)
    # columnas (de atrás hacia adelante) y vigas
    for yp in sorted(cp.P_Y, reverse=True):
        for x, y, _ in [c for c in cp.estructura()["columnas"] if c[1] == yp]:
            zb = cp.base(y) - zr
            d.polygon([po(x - 50, y - 50, zb), po(x + 50, y - 50, zb), po(x + 50, y - 50, zc),
                       po(x - 50, y - 50, zc)], fill=gal, outline=gal_osc)  # fmt: skip
            d.polygon([po(x + 50, y - 50, zb), po(x + 50, y + 50, zb), po(x + 50, y + 50, zc),
                       po(x + 50, y - 50, zc)], fill=gal_osc)  # fmt: skip
        xv = cp.x_viga(yp)
        d.polygon([po(xv, yp - 25, zc + 150), po(cp.W_C, yp - 25, zc + 150),
                   po(cp.W_C, yp + 25, zc + 150), po(xv, yp + 25, zc + 150)],
                  fill=gal_cla)  # fmt: skip
        d.polygon([po(xv, yp - 25, zc), po(cp.W_C, yp - 25, zc), po(cp.W_C, yp - 25, zc + 150),
                   po(xv, yp - 25, zc + 150)], fill=gal, outline=gal_osc)  # fmt: skip
        if yp < cp.D_T:  # platina P3 sobre la losa
            d.polygon([po(cp.X_LS - cp.APOYO, yp - 150, zc - 10), po(cp.X_LS, yp - 150, zc - 10),
                       po(cp.X_LS, yp - 150, zc), po(cp.X_LS - cp.APOYO, yp - 150, zc)],
                      fill=(90, 92, 96, 255))  # fmt: skip
    # coraza DC: baja por la columna P3 y por la fachada
    xd, yd = cp.X_COL[-1] + 60, cp.Y_DC
    d.line([po(xd, yd, zc - 80), po(xd, yd, 0), po(cp.W_C + 40, yd, 0), po(cp.W_C + 40, yd, -2500)],
           fill=(128, 128, 124, 255), width=5)  # fmt: skip
    foto = Image.alpha_composite(foto.convert("RGBA"), capa)
    # campo de módulos: textura en planta llevada en perspectiva
    k = 0.25  # px de textura por mm
    tw, th = round((x1m - x0m) * k), round((y1m - y0m) * k)
    tex = Image.new("RGB", (tw, th), (40, 44, 50))
    for i, (_, ya, _, yb) in enumerate(cp.modulos()):
        h_ = round((yb - ya) * k)
        m = _modulo(tw * 2, h_ * 2, 31 + i).resize((tw, h_), Image.LANCZOS)
        tex.paste(m, (0, round((y1m - yb) * k)))
    t = np.asarray(tex, float)
    yy, xx = np.mgrid[0:th, 0:tw]
    f = (
        0.12 + 0.30 * (1 - yy / th) + 0.05 * xx / tw
    )  # más cielo al fondo
    vid = (t.mean(axis=2) < 110)[..., None]
    t = np.where(vid, t * (1 - f[..., None]) + np.array([188, 200, 216]) * f[..., None], t)
    tex = Image.fromarray(np.clip(t, 0, 255).astype(np.uint8))
    dst = [po(x0m, y1m, zm + 35), po(x1m, y1m, zm + 35), po(x1m, y0m, zm + 35),
           po(x0m, y0m, zm + 35)]  # fmt: skip
    src = [(0, 0), (tw, 0), (tw, th), (0, th)]
    plano = tex.transform((W, H), Image.PERSPECTIVE, _coef_perspectiva(dst, src), Image.BICUBIC)
    masc = Image.new("L", (W, H), 0)
    ImageDraw.Draw(masc).polygon(dst, fill=255)
    out = foto.convert("RGB")
    out.paste(plano, (0, 0), masc)
    # canto frontal del campo (marco del módulo) y leve desenfoque para igualar la foto
    d2 = ImageDraw.Draw(out)
    d2.polygon([po(x0m, y0m, zm), po(x1m, y0m, zm), po(x1m, y0m, zm + 35), po(x0m, y0m, zm + 35)],
               fill=(150, 155, 160))  # fmt: skip
    bx = [round(min(p[0] for p in dst)) - 60, round(min(p[1] for p in dst)) - 20,
          round(max(p[0] for p in dst)) + 80, round(max(p[1] for p in dst)) + 160]  # fmt: skip
    zona = out.crop(bx).filter(ImageFilter.GaussianBlur(1.6))
    out.paste(zona, bx[:2])
    return out.resize((W * 3 // 4, H * 3 // 4), Image.LANCZOS)


def main() -> int:
    for nombre, f in (("FOTOMONTAJE", montaje), ("FOTOMONTAJE-OBLICUO", montaje_oblicuo)):
        ruta = SALIDA / f"PRO-ELE-POBLADOVILLA-C13-{nombre}.jpg"
        f().save(ruta, quality=93)
        print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
