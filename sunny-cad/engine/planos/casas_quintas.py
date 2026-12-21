"""Planos de la casa 77 de Quintas II de Villacampestre (Barranquilla): cubierta en losa plana.

Hojas: 1) localización, distribución de módulos, estructura lastrada y materiales; 2) rutas DC y AC
en planta; 3) esquema 3D, equipos en la primera losa y recorrido hasta el P.C.; 4) estructura
lastrada en 3D, corte y rutas DC / AC ampliadas.

Geometría (usuario, 2026-12-21): contorno de la vivienda trazado por el usuario sobre la foto de
dron (amarillo) y escalado al perímetro medido en Maps (46,57 m): ≈ 7,9 × 13,9 m; el recuadro rojo
es una parte más alta de la losa. Casa de 2 pisos: cubierta a ≈ 5,6 m. Equipos en la primera losa
(terraza del 2° piso, ≈ 2,8 m), la saliente del costado de la casa: inversor y tablero FV en el
muro lateral, baterías bajo la ventana de la fachada (fotos del usuario). AC sube junto a la
esquina, entra por un pasamuro sobre la ventana, va por el techo del 2° piso y baja por el closet
al tablero existente del 1° piso (usuario).
Marco de la vivienda: x hacia la saliente de la terraza, y hacia el fondo. Supuestos en
`SUPUESTOS`.

Uso: python -m engine.planos.casas_quintas [--fecha AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
from typing import Any

from shapely.geometry import Polygon, box

from engine import validar
from engine.planos import cajetin
from engine.planos import casas_primavera as cp
from engine.planos.casas_primavera import (
    ANCHO_MOD,
    LARGO_MOD,
    NOTAS_RUTA,
    Marco,
    _caja_texto,
    _detalle_dc,
    _escala,
    _filas,
    _fusionar,
    _guia,
    _largos,
    _resumen,
    _titulo_vista,
    _vista,
    caja3d,
    caja_paso,
    corte_lastrada,
    detalle_estructura,
    detalle_lastrada_3d,
    detalle_ruta,
    materiales_obra,
    ruta_planta,
    tabla_materiales_compacta,
    tubo,
    tubo3d,
)
from engine.planos.lamina import Lamina, a_pdf, reservar
from engine.planos.unifilar_casas import (
    SALIDA,
    _disenador,
    _f,
    codigo_plano,
    datos_cajetin,
    datos_casa,
    laminas_casa,
)
from engine.simulacion import pvsyst

# ------------------------------------------------------------------------------- vivienda (mm)
# Contorno amarillo del usuario sobre la foto de dron (píxeles de la imagen ampliada ×3; el frente,
# hacia la vía, abajo) escalado al perímetro medido en Maps (46,57 m). La primera losa (terraza de
# los equipos) es la saliente del costado derecho; el recuadro rojo, una parte más alta de la losa.
_AMARILLO = [(515, 130), (715, 130), (715, 72), (910, 72), (905, 325), (975, 320), (985, 520),
             (915, 520), (915, 768), (585, 768), (583, 720), (518, 718)]  # fmt: skip
_TERRAZA = (910, 985, 320, 520)  # primera losa (x0, x1, y0, y1)
# Parte más alta (recuadro rojo del usuario) y objetos oscuros de la foto (tanque, equipos)
_OBST = [(515, 635, 348, 445), (650, 770, 145, 205), (675, 720, 615, 660)]
_ESC = 46570 / Polygon(_AMARILLO).length  # mm por píxel (≈ 20 mm)
_X0, _YM = min(x for x, _ in _AMARILLO), max(y for _, y in _AMARILLO)
# Marco de la vivienda: la foto con el fondo arriba (+y hacia el fondo, azimut ≈ 137°, Maps;
# +x hacia la saliente de la terraza). Los módulos miran a +y (el fondo, al sureste).
AZ_Y = 137.0  # azimut de +y
AZ_X = (AZ_Y + 90) % 360  # azimut de +x
GIRO_DEG = AZ_Y


def _pt(x, y):
    return ((x - _X0) * _ESC, (_YM - y) * _ESC)


def _caja(x0, x1, y0, y1):
    (a, b), (c, e) = _pt(x0, y1), _pt(x1, y0)
    return box(min(a, c), min(b, e), max(a, c), max(b, e))


CONTORNO = Polygon([_pt(*q) for q in _AMARILLO])  # contorno de la vivienda
TERRAZA = _caja(*_TERRAZA)
CUB = CONTORNO.difference(TERRAZA.buffer(30, join_style=2))  # cubierta (losa del 2° piso)
ALTAS = [_caja(*o) for o in _OBST]  # parte más alta y tanque / equipos (no reciben módulos)
X_FAC = round(TERRAZA.bounds[0])  # fachada de la ventana (cara hacia la terraza)
Y_MURO = round(TERRAZA.bounds[1])  # muro lateral de los equipos (cara hacia la terraza)
X_TER = round(TERRAZA.bounds[2])  # borde exterior de la terraza
Y_TER = round(TERRAZA.bounds[3])  # otro extremo de la terraza
Z_CUB = 5600.0  # cubierta sobre el 2° piso (usuario: 2 pisos)
Z_T = 2800.0  # primera losa (terraza del 2° piso)
H_ALTA = 300.0  # parte más alta, tanque y equipos (esquemático)
VENT = (Y_MURO + 250, Y_MURO + 2050, Z_T + 1250, Z_T + 2300)  # ventana (y0, y1, z0, z1), supuesta
# Equipos (fichas): inversor HP3-10KL2 / 15KL2 595 × 485 × 235; batería BHF-S15 (3 módulos)
# 870 × 1167 × 208,7; tablero FV 400 × 800 × 200 (diagrama unifilar)
EQ = {
    "baterias": (X_FAC, X_FAC + 208.7, Y_MURO + 150, Y_MURO + 1020, Z_T, Z_T + 1167),
    "inversor": (X_FAC + 330, X_FAC + 925, Y_MURO, Y_MURO + 235, Z_T + 1300, Z_T + 1785),
    "tablero": (X_FAC + 430, X_FAC + 830, Y_MURO, Y_MURO + 200, Z_T + 300, Z_T + 1100),
}
# Torre BHF (ficha): alto según los módulos (S10, S15, S20)
ALTO_BHF = {2: 878.5, 3: 1167.0, 4: 1455.0}


def configurar(n_bat: int) -> None:
    """Alto de la torre de baterías según la casa; la ventana va sobre ella (supuesto)."""
    global VENT
    h = ALTO_BHF[n_bat]
    b_ = EQ["baterias"]
    EQ["baterias"] = (*b_[:5], Z_T + h)
    VENT = (VENT[0], VENT[1], max(Z_T + 1250, Z_T + h + 150), VENT[3])


# Casa en espejo (la vecina al otro lado del medianero, usuario): se calcula como la 77 y se
# dibuja reflejada (plantas, 3D, alzado y corte); el norte y los azimuts no cambian
ESPEJO = {"activo": False}
_ALIN = {"izq": "der", "der": "izq", "izq_medio": "der_medio", "der_medio": "izq_medio"}


class _MarcoEspejo(Marco):
    def __call__(self, p):
        u, v = super().__call__(p)
        return (2 * self.px - u, v)


def _marco(geom, area, n_opciones):
    return (_MarcoEspejo if ESPEJO["activo"] else Marco)(geom, area, n_opciones=n_opciones)


def _vista_q(area, pts):
    """Vista isométrica desde la terraza; en espejo, reflejada en el papel."""
    P, prof, k = _vista(area, pts, desde="NE")
    if not ESPEJO["activo"]:
        return P, prof, k
    cx = area[0] + area[2] / 2

    def P2(x, y, z):
        u, v = P(x, y, z)
        return (2 * cx - u, v)

    return P2, prof, k


def _espejar(lam, i0: int, cx: float) -> None:
    """Refleja respecto a x = cx lo dibujado desde la primitiva i0 (textos sin reflejar)."""
    if not ESPEJO["activo"]:
        return
    for pr in lam.primitivas[i0:]:
        if pr["t"] == "polilinea":
            pr["pts"] = [(2 * cx - x, y) for x, y in pr["pts"]]
        elif pr["t"] == "texto":
            pr["p"] = (2 * cx - pr["p"][0], pr["p"][1])
            pr["alinear"] = _ALIN.get(pr["alinear"], pr["alinear"])
        elif pr["t"] == "circulo":
            pr["c"] = (2 * cx - pr["c"][0], pr["c"][1])


Y_E = Y_MURO + 90  # eje de las tuberías sobre el muro lateral
X_DC = X_TER - 90  # la DC baja por el extremo del muro lateral, lejos de la AC
Z_DC = Z_T + 1200  # bajo el inversor, sobre el tablero FV
X_AC = X_FAC + 260  # la AC sube junto a la esquina (foto)
Z_AC = Z_T + 2450  # pasamuro sobre la ventana, junto a la esquina
X_PC = X_FAC - 3000  # closet del 2° piso: la AC baja por él al P.C. del 1° piso (supuesto)
N_EXT = 5  # puntos de la AC por fuera (hasta el pasamuro); el resto va por dentro
PC = (X_PC - 120, X_PC, Y_E - 250, Y_E + 250, 1100.0, 1900.0)  # tablero existente (1° piso)
SUPUESTOS = [
    "Contorno del usuario sobre la foto de dron, escalado al perímetro de Maps (46,57 m); parte "
    "más alta (usuario), tanque y equipos según la foto; alturas 5,6 y 2,8 m: verificar.",
    "Ventana, closet (≈ 3 m dentro) y P.C. del 1° piso supuestos según las fotos del usuario.",
]


def _norte_girado(lam, x, y) -> None:
    """Flecha del norte en el marco de la vivienda (+y apunta al azimut AZ_Y)."""
    t = math.radians(AZ_Y)
    ux, uy = -math.sin(t), math.cos(t)  # norte en el papel
    vx, vy = uy, -ux

    def q(a_, b_):
        return (x + a_ * ux + b_ * vx, y + a_ * uy + b_ * vy)

    lam.polilinea([q(4, 0), q(-3, 2.5), q(-1, 0), q(-3, -2.5)], "TEXTO", True, "#000000")
    lam.texto(q(7, 0), "N", 2.2, "TEXTO", "centro", negrita=True)


def colocar(n: int):
    """Módulos verticales lastrados a 10°, en filas seguidas (2,3 m) a lo largo de x y mirando a
    +y (fondo de la casa, azimut ≈ 137°), fuera de la parte más alta, el tanque y los equipos."""
    mods = cp._reticula(CUB, ALTAS, ANCHO_MOD, LARGO_MOD * cp.COS10, cp.PASO_VERT)
    if len(mods) < n:
        raise ValueError(f"no caben {n} módulos (máximo {len(mods)})")
    # el menor número de filas seguidas que alojan los n módulos, lo más cerca de la terraza; en
    # cada fila, los módulos más cercanos a ella, repartidos por igual
    yc = (Y_MURO + Y_TER) / 2
    filas: dict[int, list] = {}
    for m_ in mods:
        filas.setdefault(round(m_.bounds[1]), []).append(m_)
    ys = sorted(filas)
    paso = cp.PASO_VERT + 1
    mejor = None
    for k in range(1, len(ys) + 1):
        for a in range(len(ys) - k + 1):
            sel = ys[a : a + k]
            if any(b_ - a_ > paso for a_, b_ in zip(sel, sel[1:], strict=False)):
                continue  # filas no seguidas
            if sum(len(filas[y_]) for y_ in sel) < n:
                continue
            centro = (sel[0] + sel[-1]) / 2 + LARGO_MOD * cp.COS10 / 2
            if mejor is None or abs(centro - yc) < mejor[0]:
                mejor = (abs(centro - yc), sel)
        if mejor:
            break
    sel = sorted(mejor[1], key=lambda y_: abs(y_ + LARGO_MOD * cp.COS10 / 2 - yc))
    cuota = {y_: min(len(filas[y_]), -(-n // len(sel))) for y_ in sel}
    while sum(cuota.values()) > n:  # quita de la fila más lejana a la terraza
        y_ = next(y_ for y_ in reversed(sel) if cuota[y_] > 0)
        cuota[y_] -= 1
    while sum(cuota.values()) < n:
        y_ = next(y_ for y_ in sel if cuota[y_] < len(filas[y_]))
        cuota[y_] += 1
    mods = []
    for y_ in sel:
        mods += sorted(filas[y_], key=lambda m_: X_FAC - m_.bounds[2])[: cuota[y_]]
    return sorted(mods, key=lambda m_: (round(m_.bounds[1] / 100), -m_.bounds[0]))


def rutas(mods):
    """DC: caja de paso del arreglo, por la losa hasta el borde sobre el muro lateral, baja por su
    extremo y entra por debajo al inversor. AC: del tablero FV a la esquina, sube, pasamuro sobre
    la ventana, por el techo del 2° piso hasta el closet y baja al P.C. del 1° piso."""
    cerca = min(mods, key=lambda m_: m_.centroid.distance(box(X_FAC, Y_MURO, X_TER, Y_MURO + 1)))
    bx0, by0, bx1, by1 = cerca.bounds
    xc, yc = (bx0 + bx1) / 2, by0 - 150  # caja de paso delante del módulo
    zc = Z_CUB + 150
    inv, tab = EQ["inversor"], EQ["tablero"]
    x_in = inv[1] - 100
    dc = _fusionar([
        (xc, yc, zc), (xc, Y_MURO - 150, zc),  # por la losa hacia el muro de los equipos
        (X_DC, Y_MURO - 150, zc),  # junto al borde hasta el extremo del muro lateral
        (X_DC, Y_E, zc), (X_DC, Y_E, Z_DC),  # pasa el borde y baja por el muro lateral
        (x_in, Y_E, Z_DC), (x_in, Y_E, inv[4]),  # entra por debajo al inversor
    ])  # fmt: skip
    ac = _fusionar([
        (tab[0] + 60, Y_E, Z_T + 700), (X_AC, Y_E, Z_T + 700),  # del tablero FV hacia la esquina
        (X_AC, Y_E, Z_AC),  # sube junto a la esquina
        (X_FAC + 90, Y_E, Z_AC),  # hasta la fachada de la ventana
        (X_FAC - 250, Y_E, Z_AC),  # pasamuro (sobre la ventana, junto a la esquina)
    ])  # fmt: skip
    global N_EXT
    N_EXT = len(ac)
    ac += [
        (X_PC + 60, Y_E, Z_AC),  # por el techo del 2° piso hasta el closet
        (X_PC + 60, Y_E, Z_T - 300),  # baja por el closet y pasa la losa
        (X_PC + 60, Y_E, PC[5]),  # baja al P.C. del 1° piso
    ]
    desc_dc = [
        "Caja de paso del arreglo, por la losa hacia el muro",
        "Junto al borde hasta el extremo del muro lateral",
        "Pasa el borde hacia la terraza",
        "Baja por el muro lateral",
        "Bajo el inversor, sobre el tablero FV",
        "Entra por debajo al inversor",
    ]
    desc_ac = [
        "Sale del tablero FV hacia la esquina",
        "Sube junto a la esquina",
        "Hasta la fachada y pasamuro sobre la ventana",
        "Por el techo del 2° piso hasta el closet",
        "Baja por el closet y pasa la losa",
        "Baja al tablero existente (P.C.)",
    ]
    if len(desc_dc) != len(dc) - 1:
        desc_dc = [f"Tramo {i}" for i in range(1, len(dc))]
    if len(desc_ac) != len(ac) - 1:
        desc_ac = [f"Tramo {i}" for i in range(1, len(ac))]
    n = len(mods)
    filas = _filas(mods)
    fila_m = sum(len(f["mods"]) for f in filas) * (ANCHO_MOD + 20) / 1000
    # puente DC entre los grupos de módulos a los lados de la parte alta (coraza por la losa)
    grupos = sorted({round(m_.bounds[0]) for m_ in mods})
    saltos = [b_ - a_ for a_, b_ in zip(grupos, grupos[1:], strict=False) if b_ - a_ > 1500]
    puente = sum(s_ - ANCHO_MOD for s_ in saltos) / 1000
    L = {
        "dc_total": sum(_largos(dc)) + puente,
        "puente_dc": puente,
        "ac_total": sum(_largos(ac)),
        "dc_vertical": (Z_CUB - Z_DC) / 1000,
        "curvas_ac": len(ac) - 2,
        "ubic_bat": "Bajo la ventana, en la primera losa",
        "obs_ac": "Terraza, techo del 2° piso y closet hasta el P.C.",
        "estructura": {"bloques": 2 * (n + len(filas)), "riel_m": 2 * fila_m,
                       "mid_clamp": 2 * (n - len(filas)), "end_clamp": 4 * len(filas),
                       "fila_m": fila_m},
    }  # fmt: skip
    return dc, ac, desc_dc, desc_ac, L


# ------------------------------------------------------------------------------- planta
def _planta(lam, m: Marco, mods, rotulos=True) -> None:
    def pol(p, capa, rel, trazo="continuo"):
        lam.polilinea([m(q) for q in list(p.exterior.coords)[:-1]], capa, cerrada=True,
                      relleno=rel, trazo=trazo)  # fmt: skip

    def rect(x0, x1, y0, y1, capa, rel, trazo="continuo"):
        pol(box(x0, y0, x1, y1), capa, rel, trazo)

    rect(X_FAC, X_TER, Y_MURO, Y_TER, "CUBIERTA", "#e6e2da")  # primera losa (terraza)
    pol(CUB, "CUBIERTA", "#efeee9")
    for a in ALTAS:
        pol(a, "CUBIERTA", "#d6d2c6")
    for k, col in (("baterias", "#f0c9f0"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a")):
        x0, x1, y0, y1, *_ = EQ[k]
        rect(x0, x1, y0, y1, "EQUIPO", col)
    lam.linea(m((X_FAC, VENT[0])), m((X_FAC, VENT[1])), "AC")
    for i, md in enumerate(mods, 1):
        pol(md, "MODULO", "#b4e8b0")
        if rotulos:
            c = m((md.centroid.x, md.centroid.y))
            lam.texto((c[0], c[1] + 0.6), f"1.1.1.{i}", 1.0, "TEXTO", "centro", negrita=True)
            lam.texto((c[0], c[1] - 1.3), "595 Wp", 0.8, "TEXTO", "centro")
    lam.circulo(m(PC[0:4:2]), 1.0, "ROJO", relleno="#c00000")
    if rotulos:
        lam.texto(m((X_FAC - 3500, CUB.bounds[3] - 900)), "CUBIERTA (losa, 2° piso)", 1.2, "NOTA",
                  "centro", negrita=True)  # fmt: skip
        for a in ALTAS:
            c = a.centroid
            lam.texto(m((c.x, c.y)), "más alta / tanque", 0.8, "NOTA", "centro")
        x0_, _y0, x1_, y1_ = CONTORNO.bounds
        lam.texto(m(((x0_ + x1_) / 2, -650)), "FRENTE · VÍA", 1.1, "NOTA", "centro")
        lam.texto(m((x0_ - 300, (_y0 + y1_) / 2)), "medianero", 0.9, "NOTA",
                  "izq" if ESPEJO["activo"] else "der")  # fmt: skip
        c = m(((X_FAC + X_TER) / 2, (Y_MURO + Y_TER) / 2 + 500))
        lam.texto(c, "PRIMERA", 0.9, "NOTA", "centro", negrita=True)
        lam.texto((c[0], c[1] - 1.8), "LOSA", 0.9, "NOTA", "centro", negrita=True)


def _todo():
    x0, y0, x1, y1 = CUB.bounds
    return box(x0 - 800, y0 - 800, max(x1, X_TER) + 800, max(y1, Y_TER) + 800)


# ------------------------------------------------------------------------------- 3D
def _caras(p, z0, z1):
    pts = list(p.exterior.coords)[:-1]
    if Polygon(pts).exterior.is_ccw is False:
        pts = pts[::-1]
    return [(a, b, z0, z1) for a, b in zip(pts, pts[1:] + pts[:1], strict=True)]


def _escena(lam, P, prof, mods, dc, ac, k_=1.0) -> None:
    """Vista desde el lado de la terraza (+x, +y del marco): volumen, losa, módulos y equipos."""
    x0, y0, x1, y1 = _todo().bounds
    lam.polilinea([P(x0, y0, 0), P(x1, y0, 0), P(x1, y1, 0), P(x0, y1, 0)], "NOTA", cerrada=True,
                  relleno="#e2e8da")  # fmt: skip
    caras = []
    for a, b, za, zb in _caras(CUB, 0, Z_CUB):
        nx, ny = b[1] - a[1], a[0] - b[0]  # normal exterior (contorno antihorario)
        if nx + ny > 0:  # visible desde +x, +y
            caras.append(([(*a, za), (*b, za), (*b, zb), (*a, zb)], "#f4f1ea"))
    ter = [(X_FAC, Y_MURO), (X_TER, Y_MURO), (X_TER, Y_TER), (X_FAC, Y_TER)]
    for a, b in ((ter[1], ter[2]), (ter[2], ter[3])):  # 1° piso bajo la terraza
        caras.append(([(*a, 0), (*b, 0), (*b, Z_T), (*a, Z_T)], "#ebe7df"))
    caras.sort(key=lambda c: -sum(prof(*q) for q in c[0]) / 4)
    for pts, col in caras:
        lam.polilinea([P(*q) for q in pts], "CUBIERTA", cerrada=True, relleno=col)
    lam.polilinea([P(*q, Z_T) for q in ter], "CUBIERTA", cerrada=True, relleno="#d9d6cf")
    # fachada de la ventana y muro lateral hasta la cubierta (sobre la terraza)
    lam.polilinea(
        [
            P(X_FAC, Y_MURO, Z_T),
            P(X_FAC, Y_TER, Z_T),
            P(X_FAC, Y_TER, Z_CUB),
            P(X_FAC, Y_MURO, Z_CUB),
        ],
        "CUBIERTA",
        cerrada=True,
        relleno="#f7f5f0",
    )
    lam.polilinea(
        [
            P(X_FAC, Y_MURO, Z_T),
            P(X_TER, Y_MURO, Z_T),
            P(X_TER, Y_MURO, Z_CUB),
            P(X_FAC, Y_MURO, Z_CUB),
        ],
        "CUBIERTA",
        cerrada=True,
        relleno="#eeebe4",
    )
    v0, v1, w0, w1 = VENT
    lam.polilinea([P(X_FAC + 2, v0, w0), P(X_FAC + 2, v1, w0), P(X_FAC + 2, v1, w1),
                   P(X_FAC + 2, v0, w1)], "NOTA", cerrada=True, relleno="#3f4a52")  # fmt: skip
    lam.polilinea([P(*q, Z_CUB) for q in list(CUB.exterior.coords)[:-1]], "CUBIERTA",
                  cerrada=True, relleno="#e7e5df")  # fmt: skip
    for a in ALTAS:  # partes más altas de la losa: prisma con su forma real
        lados = [
            (q, col)
            for q, col in (
                (
                    [(*a_, Z_CUB), (*b_, Z_CUB), (*b_, Z_CUB + H_ALTA), (*a_, Z_CUB + H_ALTA)],
                    "#cfcabd",
                )
                for a_, b_, _z0, _z1 in _caras(a, 0, 0)
                if (b_[1] - a_[1]) + (a_[0] - b_[0]) > 0
            )
        ]
        for q, col in sorted(lados, key=lambda it: -sum(prof(*v) for v in it[0])):
            lam.polilinea([P(*v) for v in q], "CUBIERTA", cerrada=True, relleno=col)
        lam.polilinea([P(*q, Z_CUB + H_ALTA) for q in list(a.exterior.coords)[:-1]], "CUBIERTA",
                      cerrada=True, relleno="#dedacf")  # fmt: skip
    t = math.radians(10)
    for md in mods:
        mx0, my0, mx1, my1 = md.bounds
        zb, za = Z_CUB + 250, Z_CUB + 250 + (my1 - my0) * math.tan(t)  # mira a +y
        lam.polilinea([P(mx0, my0, za), P(mx1, my0, za), P(mx1, my1, zb), P(mx0, my1, zb)],
                      "MODULO", cerrada=True, relleno="#2f4f7f")  # fmt: skip
        lam.linea(P(mx0, my0, za), P(mx0, my0, Z_CUB), "ESTRUCTURA")
        lam.linea(P(mx1, my1, zb), P(mx1, my1, Z_CUB), "ESTRUCTURA")
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO")):  # fmt: skip
        caja3d(lam, P, EQ[key], col, capa)
    tubo3d(lam, P, dc, 1.5 * k_, "#e74c3c", "DC", abrazadera_mm=1500)
    tubo3d(lam, P, ac[:N_EXT], 1.8 * k_, "#2e86de", "AC", abrazadera_mm=1500)
    lam.polilinea([P(*q) for q in ac[N_EXT - 1 :]], "AC", trazo="discontinuo")  # dentro
    xc, yc, zc = dc[0]
    caja3d(lam, P, (xc - 60, xc + 60, yc - 60, yc + 60, zc - 60, zc + 60), "#f4f4f4", "EQUIPO")
    xa, xb, ya, yb, za, zb = PC
    lam.polilinea([P(xb, ya, za), P(xb, yb, za), P(xb, yb, zb), P(xb, ya, zb)], "EQUIPO",
                  cerrada=True, trazo="discontinuo")  # fmt: skip


def _esquinas():
    x0, y0, x1, y1 = _todo().bounds
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (0, Z_CUB + 1200)]


def isometrico(lam, area, mods, dc, ac) -> None:
    x0, y0, w, h = area
    cp.VISTA["desde"] = "NE"
    P, prof, _k = _vista_q((x0 + 3, y0 + 3, w - 6, h - 6), _esquinas())
    _escena(lam, P, prof, mods, dc, ac)
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]

    def c_(b):
        return P((b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2)

    md = mods[len(mods) // 2]
    rot = [
        (P(md.centroid.x, md.centroid.y, Z_CUB + 400), "Módulos lastrados a 10° sobre la losa", -1),
        (P(*dc[0]), "Caja de paso, salida string S1.1.1", -1),
        (P(X_DC, Y_E, (Z_CUB + Z_DC) / 2), 'DC: coraza 1" baja por el muro lateral', -1),
        (c_(inv), "Inversor Livoltek", -1),
        (c_(tab), "Tablero FV", -1),
        (c_(bat), "Baterías bajo la ventana", -1),
        (P(X_AC, Y_E, (Z_T + Z_AC) / 2 + 300), "AC: sube junto a la esquina", -1),
        (P(X_FAC, Y_E, Z_AC), "Pasamuro sobre la ventana", -1),
        (P(PC[1], (PC[2] + PC[3]) / 2, PC[5]), "P.C. existente (1° piso)", -1),
    ]
    for lado, xcol in ((-1, x0 + 44), (1, x0 + w - 2)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), "Vista desde la terraza. Cubierta a 5,6 m y primera losa a 2,8 m "
              "(supuestos). Punteado: dentro de la casa. Sin escala.", 1.3, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_equipos(lam, x, y, d) -> None:
    """Alzado desde la terraza: muro lateral (equipos) a la izquierda y fachada de la ventana
    desplegada a la derecha de la esquina (foto del usuario), ESC 1:50."""
    b = d["bat"]
    k = 1 / 50
    W1 = (X_TER - X_FAC) * k
    W2 = (Y_TER - Y_MURO) * k
    zt = Z_CUB - Z_T

    def pm(xm, zm):  # muro lateral: la esquina (x = X_FAC) a la derecha
        return (x + (X_TER - xm) * k, y + (zm - Z_T) * k)

    def pf(ym, zm):  # fachada desplegada a la derecha
        return (x + W1 + (ym - Y_MURO) * k, y + (zm - Z_T) * k)

    lam.rect(x, y, W1, zt * k, "CUBIERTA", relleno="#eeebe4")
    lam.rect(x + W1, y, W2, zt * k, "CUBIERTA", relleno="#f7f5f0")
    lam.linea(pf(Y_MURO, Z_T), pf(Y_MURO, Z_CUB), "NOTA", "discontinuo")
    lam.rect(x - 2, y - 1.2, W1 + W2 + 4, 1.2, "CUBIERTA", relleno="#bdbdbd")
    q0, q1 = pf(VENT[0], VENT[2]), pf(VENT[1], VENT[3])
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "NOTA", relleno="#3f4a52")
    lam.texto((x + W1 / 2, y + zt * k + 2), "MURO LATERAL", 1.1, "NOTA", "centro")
    lam.texto((x + W1 + W2 / 2, y + zt * k + 2), "FACHADA (VENTANA)", 1.1, "NOTA", "centro")
    lam.texto((x + 1, y - 3.4), "Primera losa (terraza del 2° piso) · vista desde la terraza",
              0.95, "NOTA")  # fmt: skip

    def r(bx, col, capa, t1, t2="", fachada=False):
        if fachada:
            p0, p1 = pf(bx[2], bx[4]), pf(bx[3], bx[5])
        else:
            p0, p1 = pm(bx[1], bx[4]), pm(bx[0], bx[5])
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        lam.texto((cx, cy + (0.9 if t2 else 0)), t1, 1.0, "TEXTO", "centro", negrita=True)
        if t2:
            lam.texto((cx, cy - 1.4), t2, 0.8, "TEXTO", "centro")

    r(EQ["inversor"], "#e9eef3", "AC", "INV.")
    r(EQ["tablero"], "#e6e6e6", "EQUIPO", "T. FV")
    r(EQ["baterias"], "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód.", fachada=True)
    inv = EQ["inversor"]
    x_in = inv[1] - 100
    tubo(lam, [pm(X_DC, Z_CUB), pm(X_DC, Z_DC), pm(x_in, Z_DC), pm(x_in, inv[4])], 1.0, "DC",
         "#f6c9c4", abrazaderas=3)  # fmt: skip
    tab = EQ["tablero"]
    tubo(lam, [pm(tab[0] + 60, Z_T + 700), pm(X_AC, Z_T + 700), pm(X_AC, Z_AC),
               pm(X_FAC, Z_AC)], 1.3, "AC", "#cfe0f5", abrazaderas=3)  # fmt: skip
    tubo(
        lam,
        [
            pf(EQ["baterias"][2] + 100, EQ["baterias"][5]),
            pf(EQ["baterias"][2] + 100, Z_DC),
            pm(inv[0] + 80, Z_DC),
            pm(inv[0] + 80, inv[4]),
        ],
        0.8,
        "DC",
        "#f6c9c4",
    )
    pmz = pf(Y_E, Z_AC)
    lam.rect(pmz[0] - 1.1, pmz[1] - 1.1, 2.2, 2.2, "ROJO", relleno="#ffffff")
    lam.linea((pmz[0] - 1.1, pmz[1] - 1.1), (pmz[0] + 1.1, pmz[1] + 1.1), "ROJO")
    xl, xr = x - 3, x + W1 + W2 + 3
    _caja_texto(lam, (xl, y + zt * k), ['DC: coraza 1" desde la losa,', "baja por el muro",
                "lateral y entra por debajo"], h=0.95, alinear="der")  # fmt: skip
    _guia(lam, pm(X_DC, Z_CUB - 600), (xl, y + zt * k - 3))
    _caja_texto(lam, (xl, y + 22), [f"Inversor {d['inversor_modelo']}", "Tablero FV (unifilar)",
                'Coraza 1" baterías → inversor'], h=0.95, alinear="der")  # fmt: skip
    _guia(lam, pm((inv[0] + inv[1]) / 2, inv[4] + 100), (xl, y + 19))
    _caja_texto(
        lam,
        (xr, y + zt * k),
        [
            'AC: IMC 2" sube junto a la',
            "esquina y pasamuro sobre",
            f"la ventana (+{(Z_AC - Z_T) / 1000:.2f} m)".replace(".", ","),
        ],
        h=0.95,
    )
    _guia(lam, pmz, (xr, y + zt * k - 3))
    _caja_texto(lam, (xr, y + 18), [f"Batería {b['texto']}",
                f"BHF-S{5 * b['n']}: {b['n']} mód. + BMS", "bajo la ventana"],
                h=0.95)  # fmt: skip
    _guia(lam, pf((EQ["baterias"][2] + EQ["baterias"][3]) / 2, Z_T + 600), (xr, y + 15))


def detalle_punto_conexion(lam, x, y) -> None:
    """Corte por la ruta AC: terraza, pasamuro, techo del 2° piso, closet y bajada al P.C. del
    1° piso (fotos del usuario), ESC 1:85."""
    k = 1 / 85
    xa, xb = X_PC - 700, X_TER + 300

    def px(xm, zm):
        return (x + (xm - xa) * k, y + zm * k)

    def rect(x0, x1, z0, z1, capa, col):
        a, b = px(x0, z0), px(x1, z1)
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], capa, relleno=col)

    rect(xa, X_FAC, 0, Z_CUB, "CUBIERTA", "#fbf8f2")
    rect(xa, X_TER, Z_T - 150, Z_T, "CUBIERTA", "#bdbdbd")  # losa del 1° piso
    rect(xa, X_FAC, Z_CUB - 150, Z_CUB, "CUBIERTA", "#bdbdbd")  # cubierta
    rect(X_FAC - 150, X_FAC, Z_T, Z_CUB, "CUBIERTA", "#d9d4cb")  # fachada de la ventana
    rect(X_FAC - 150, X_FAC, 0, Z_T - 150, "CUBIERTA", "#d9d4cb")
    rect(xa - 100, xb, -150, 0, "CUBIERTA", "#bdbdbd")
    rect(X_PC - 900, X_PC, Z_T, Z_T + 2100, "NOTA", "#f1e7d8")  # closet
    lam.texto(px(X_PC - 450, Z_T + 1000), "closet", 0.9, "NOTA", "centro")
    lam.texto(px(xa + 150, Z_T + 2200), "2° PISO", 1.0, "NOTA")
    lam.texto(px(xa + 150, Z_T - 600), "1° PISO", 1.0, "NOTA")
    lam.texto(px(X_FAC + 100, Z_T + 150), "TERRAZA", 0.9, "NOTA")
    rect(PC[0], PC[1], PC[4], PC[5], "EQUIPO", "#ffffff")
    lam.texto(px(PC[0] - 100, (PC[4] + PC[5]) / 2), "P.C.", 1.0, "ROJO", "der", negrita=True)
    xi = X_PC + 60
    tubo(lam, [px(X_AC, Z_T + 700), px(X_AC, Z_AC), px(X_FAC - 250, Z_AC), px(xi, Z_AC),
               px(xi, Z_T - 300), px(xi, PC[5])], 1.2, "AC", "#cfe0f5")  # fmt: skip
    q = px(X_FAC - 75, Z_AC)
    lam.rect(q[0] - 1.0, q[1] - 1.0, 2.0, 2.0, "ROJO", relleno="#ffffff")
    _caja_texto(lam, (px(xb, 0)[0] + 2, q[1] + 3), ["Pasamuro sellado sobre", "la ventana"], h=0.95)
    _guia(lam, q, (px(xb, 0)[0] + 2, q[1] + 1))
    _caja_texto(lam, (px(xb, 0)[0] + 2, y + 22), ["Por el techo del 2° piso,",
                "baja por el closet,", "pasa la losa y llega", "al P.C. del 1° piso"],
                h=0.95)  # fmt: skip
    _guia(lam, px(xi, Z_T - 75), (px(xb, 0)[0] + 2, y + 19))
    lam.texto((x, y - 5), "Corte esquemático. Closet y P.C. según fotos: verificar en obra.", 1.0,
              "ROJO")  # fmt: skip


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    configurar(int(d["bat"]["n"]))
    ESPEJO["activo"] = bool(CASAS.get(str(d["casa"]), {}).get("espejo"))
    mods = colocar(d["modulos"])
    dc, ac, desc_dc, desc_ac, L = rutas(mods)
    titulo = f"CASA {d['casa']} - QUINTAS II DE VILLACAMPESTRE"
    az = AZ_Y
    orient = f"{az:.0f}° (sureste), 10°"
    filas = _filas(mods)
    reparto = " + ".join(str(len(f["mods"])) for f in filas)
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp) y un inversor "
        f"{d['inversor_modelo']}.",
        f"Estructura lastrada con bloques de concreto, módulos verticales en filas ({reparto}) "
        f"paralelas a la vivienda, mirando a {az:.0f}° a 10°"
        + (
            f'; puente DC entre los dos grupos (≈ {_f(L["puente_dc"])} m) en coraza 1".'
            if L["puente_dc"] > 0
            else "."
        ),
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 4
    todo = _todo()

    def nueva(n, tipo, titulo_lam):
        return Lamina(n, codigo_plano(d, tipo, n), titulo_lam, disciplina="ELE", tipo=tipo,
                      escala="INDICADA", unidad="m")  # fmt: skip

    def cerrar(lam, extra=()):
        lam.notas = notas + list(extra)
        cajetin.dibujar(lam, plantilla, datos_cajetin(d, lam, fecha, disenador,
                        f"{lam.numero}/{total}", plantilla), validar.RAIZ)  # fmt: skip
        out.append(lam)

    # --- Hoja 1 ----------------------------------------------------------------------------
    lam = nueva(1, "DIS", "Localización, distribución de módulos y materiales")
    lam.texto((14, 258), f"DISTRIBUCIÓN DE MÓDULOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 14, 244, 1, "Localización y resumen del sistema")
    area_m2 = _f(round(CONTORNO.area / 1e6))
    lam.texto((22, 239.5), f"Conjunto: {d['lat']:.5f}, {d['lon']:.5f} · Barranquilla · "
              f"≈ {area_m2} m²", 1.4, "NOTA")  # fmt: skip
    _resumen(lam, 14, 234, d, mods, ancho=96, orientacion=orient)
    m = _marco(todo, (112, 128, 138, 112), (75, 100, 125, 150))
    _planta(lam, m, mods)
    _norte_girado(lam, 244, 240)
    lam.texto((244, 230), "Planta girada (fondo arriba)", 1.1, "NOTA", "centro")
    _escala(lam, 116, 124, m.n)
    _titulo_vista(lam, 116, 118, 2, "Distribución de módulos (marco de la vivienda)",
                  f"ESC 1:{m.n}")  # fmt: skip
    detalle_estructura(lam, 96, 62, len(filas[0]["mods"]))
    _titulo_vista(lam, 104, 100, 3, "Detalle estructura lastrada", "ESC 1:40 (cotas en mm)")
    tabla_materiales_compacta(lam, 256, 250, materiales_obra(d, L))
    cerrar(lam, ["Materiales: cableado y canalización sobre la ruta 3D + 10 % de reserva."])

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = _marco(todo, (14, 66, 256, 182), (50, 75, 100, 125))
    _planta(lam, m, mods)

    def en_planta(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    reservar(lam, [m(dc[0][:2]), m(PC[0:4:2])])
    ruta_planta(lam, m, en_planta(dc), "DC", "#f6c9c4", "DC-", pos=0.4)
    ruta_planta(lam, m, en_planta(ac[:N_EXT]), "AC", "#cfe0f5", "AC-", pos=0.5)
    lam.polilinea([m(q[:2]) for q in ac[N_EXT - 1 :]], "AC", trazo="discontinuo")
    caja_paso(lam, m(dc[0][:2]), 2.4)
    _norte_girado(lam, 256, 238)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" por la losa, baja por el muro lateral',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        f"Baja {L['dc_vertical']:.1f} m a la primera losa y entra por debajo",
        f"Longitud total DC: {L['dc_total']:.1f} m",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 80), [
        "RUTA AC (azul)", 'IMC 2" en la terraza; pasamuro sobre la ventana',
        "Por el techo del 2° piso y el closet al P.C. del 1° piso (punteado)",
        "Alimentadores según el unifilar (6 AWG)",
        f"Longitud total AC: {L['ac_total']:.1f} m",
    ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, "Baja por el muro lateral a la primera losa")
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC.",
                 "Planta en el marco de la vivienda (fondo arriba); la flecha indica el "
                 "norte."])  # fmt: skip

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 190, 186), mods, dc, ac)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    i0 = len(lam.primitivas)
    detalle_equipos(lam, 270, 170, d)
    _espejar(lam, i0, 270 + ((X_TER - X_FAC) + (Y_TER - Y_MURO)) / 100)
    _titulo_vista(lam, 222, 248, 2, "Equipos en la primera losa (vista desde la terraza)",
                  "ESC 1:50")  # fmt: skip
    i0 = len(lam.primitivas)
    detalle_punto_conexion(lam, 232, 70)
    _espejar(lam, i0, 232 + (X_TER + 300 - X_PC + 700) / 170)
    _titulo_vista(lam, 222, 152, 3, "Recorrido AC hasta el P.C. (corte)", "ESC 1:85")
    cerrar(lam, ["Alimentador AC en 6 AWG Cu hasta el punto final del tablero de conexión."])

    # --- Hoja 4 ----------------------------------------------------------------------------
    lam = nueva(4, "DET", "Detalles de estructura lastrada y rutas DC / AC")
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, f"Estructura lastrada: {d['modulos']} módulos ({reparto})",
                  "SIN ESCALA (cotas en mm)")  # fmt: skip
    detalle_lastrada_3d(lam, (14, 150, 214, 92), mods=mods, sep=20.0)
    _titulo_vista(lam, 234, 248, 2, "Corte lateral de la estructura", "ESC 1:20 (cotas en mm)")
    corte_lastrada(lam, 236, 186)

    def escena(lam_, P, prof, k_):
        _escena(lam_, P, prof, mods, dc, ac, k_)

    def vista(area, pts):
        return _vista_q(area, pts)

    _titulo_vista(lam, 16, 146, 3, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (14, 58, 196, 84), dc, desc_dc, "dc", vista, escena, NOTAS_RUTA["dc"][:5])
    _titulo_vista(lam, 214, 146, 4, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", vista, escena, [
        "C1 a C{nc}: {nc} curvas IMC de 90° (fabricadas).",
        "Uniones cada 3 m; abrazaderas cada 1,5 m",
        "y a 30 cm de cada curva y de cada caja.",
        "Pasamuro sellado sobre la ventana.",
        "Recorrido interior: verificar en obra.",
    ])  # fmt: skip
    cerrar(lam, [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "Bloques de concreto esquemáticos: dimensiones, peso y cantidad según proveedor.",
    ])  # fmt: skip
    return out


# Casas del usuario (no están en el Excel de seguimiento); misma forma (usuario, 2026-12-21)
_BASE = {"ciudad": "BARRANQUILLA", "proyecto": "Quintas II de Villacampestre", "tipo": "Trifasico",
         "smartguard": "N/A", "lat": 11.02, "lon": -74.86}  # fmt: skip
CASAS = {
    "77": {**_BASE, "casa": "77", "inversor": "Livoltek 10kW", "modulos": 7, "baterias": 3,
           "bms": 1, "kwp_excel": 4.165},
    "78": {**_BASE, "casa": "78", "inversor": "Livoltek 15kW", "modulos": 9, "baterias": 4,
           "bms": 1, "kwp_excel": 5.355, "espejo": True},  # vecina, en espejo (usuario)
}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_quintas")
    p.add_argument("--casa", default="77", choices=sorted(CASAS))
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    c = CASAS[args.casa]
    filas, _ = pvsyst.plan([c], modulo)
    d = datos_casa(c, filas[0], bib)
    dis = _disenador()
    ruta = SALIDA / f"PRO-ELE-QUINTAS-C{c['casa']}-PLANOS.pdf"
    print(a_pdf(laminas(d, args.fecha, dis), ruta))
    u = laminas_casa(d, args.fecha, dis)
    print(a_pdf(u, SALIDA / f"{u[0].codigo}.pdf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
