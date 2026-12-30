"""Terraza Riomar (torre Park View, Barranquilla): planos, unifilar on-grid y escena del render.

Geometría del plano estructural 1038-EST-PARK_VIEW (pérgola de acero, losas y vacío de la
escalera) y de la foto del usuario (2026-12-29). Marco local en mm: +x a lo largo del muro de la
terraza alta hacia el noroeste, +y desde ese muro hacia la terraza (suroeste), z = 0 en el piso
terminado (NE +74,35); x = 0 en el eje A'' del plano estructural.

El bloque de la escalera (construcción existente) sobresale del muro; los equipos van en su cara
noroeste (marca del usuario), detrás del buitrón. Sistema on-grid con batería: sin respaldo.

Uso: python -m engine.planos.casas_riomar [--fecha AAAA-MM-DD] [--escena salida.json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, Polygon, box

from engine import validar
from engine.planos import cajetin
from engine.planos.casas_primavera import (
    Marco,
    _caja_texto,
    _cota,
    _detalle_dc,
    _escala,
    _fusionar,
    _guia,
    _largos,
    _resumen,
    _titulo_vista,
    caja_paso,
    etiqueta_tramo,
    rotulos_string,
    ruta_planta,
    tabla_materiales_compacta,
    tabla_tramos,
    tubo,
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
from engine.planos.vista_render import cota, poner, rotulo
from engine.simulacion import pvsyst

CASA = {
    "ciudad": "BARRANQUILLA", "proyecto": "RIOMAR", "casa": "TERRAZA",
    "inversor": "Livoltek 15 kW", "tipo": "Trifasico", "modulos": 15, "baterias": 2, "bms": 1,
    "smartguard": "N/A", "kwp_excel": 8.93, "lat": 11.01, "lon": -74.81,
    "tmin_c": 15.0,  # confirmada por el usuario (proyecto.json)
}  # fmt: skip

# ------------------------------------------------------------------------- terraza (mm)
AZ_X = 320.8  # azimut de +x (noroeste)
AZ_Y = 230.8  # azimut de +y (suroeste)
TERRAZA = [(-6000, -100), (-3890, 9530), (4450, 9530), (4450, 9900), (9130, 9900), (9130, -100)]
Z_ALTA, Z_BAJA = 2800.0, 2100.0  # losas NE +77,15 y +76,45 (plano estructural)
F_ALTA = 3360.0  # fondo de la losa alta (esquema 3D del plano estructural)
ALTA = (-250.0, 7000.0, -F_ALTA, 0.0)
BAJA_SE = (-3050.0, -250.0, -F_ALTA, 0.0)
BAJA_NO = (7000.0, 9200.0, -F_ALTA, 0.0)
VACIO = (-250.0, 3550.0, 155.0, 2550.0)  # vacío de la escalera en la losa (plano estructural)
X_EQ = 3700.0  # cara noroeste del bloque de la escalera (muro de los equipos)
# Contorno exterior del bloque: vacío + muros de 15 cm. En 3D se dibuja hasta Y_BLQ_3D porque el
# marco de la pérgola empieza en y = 2370 (cruce que se debe verificar en obra).
BLOQUE = (-400.0, X_EQ, 0.0, 2700.0)
Y_BLQ_3D = 2240.0
H_PRETIL, E_PRETIL = 1200.0, 150.0
MURETE = (5300.0, 9130.0, 350.0, 500.0)  # muro bajo de ladrillo frente a la terraza alta (foto)
BUITRON = (4040.0, 4540.0, 3400.0, 4800.0, 1700.0)  # sobre los pases de la losa; alto del usuario

# ------------------------------------------------------------------------- pérgola (plano 03/04)
PX0, PX1, PY0, PY1 = -1380.0, 6570.0, 2370.0, 6710.0
Z_FB, Z_FA = 2590.0, 3020.0  # tope del marco: NE +76,94 y +77,37
PEND = math.degrees(math.atan((Z_FA - Z_FB) / (PX1 - PX0)))  # 3,1°
COL_X = (-1095.0, 3695.0, 6125.0)
COL_Y = (2945.0, 5655.0)
PEDESTAL = {(-1095.0, 2945.0), (6125.0, 2945.0)}  # dados D1 45x45x10
C_COL = 150.0
X_V2 = 5500.0  # HSS 100x200x3 al muro (ménsula tipo 2)


def z_marco(x: float) -> float:
    return Z_FB + (x - PX0) * (Z_FA - Z_FB) / (PX1 - PX0)


def vigas() -> list[tuple[str, tuple, tuple, float, float]]:
    """(marca, extremo a, extremo b, ancho, alto) en planta; el tope sigue la pendiente."""
    v = []
    for x in COL_X:  # V1: transversales 150x250x5 sobre columnas (la central llega al muro)
        v.append(("V1", (x, 0.0 if x == 3695.0 else PY0 + 100), (x, PY1 - 100), 150, 250))
    for y in COL_Y:  # V1: longitudinales sobre columnas
        v.append(("V1", (PX0 + 100, y), (PX1 - 100, y), 150, 250))
    for y in (PY0 + 50, PY0 + 1490, PY0 + 2380, PY1 - 50):  # V2: longitudinales 100x250x3
        r = 0.0 if y in (PY0 + 50, PY1 - 50) else 100.0  # las interiores llegan a los remates
        v.append(("V2", (PX0 + r, y), (PX1 - r, y), 100, 250))
    for x in (PX0 + 50, PX1 - 50):  # V2: remates cortos
        v.append(("V2", (x, PY0 + 100), (x, PY1 - 100), 100, 250))
    v.append(("V2", (3770.0, 1180.0), (5450.0, 1180.0), 100, 250))
    v.append(("V3", (X_V2, 0.0), (X_V2, PY0), 100, 200))
    return v


# ------------------------------------------------------------------------- módulos
L_M, W_M, E_M = 2278.0, 1134.0, 30.0
SEP_P, SEP_L = 10.0, 30.0
H_RIEL = 50.0
INCL_L = 5.0  # módulos de la losa
Z_L0 = Z_ALTA + 150.0  # borde bajo sobre la losa (supuesto)
COS_P = math.cos(math.radians(PEND))
FX = 3 * L_M + 2 * SEP_P  # largo del campo de la pérgola (3 módulos sobre la pendiente)
FY = 4 * W_M + 3 * SEP_P
X_M0 = (PX0 + PX1) / 2 - FX * COS_P / 2
Y_M0 = (PY0 + PY1) / 2 - FY / 2
X_L0, Y_L0 = 0.0, -150.0  # campo de la losa sobre el bloque de la escalera


def modulos() -> list[dict[str, Any]]:
    """15 módulos en orden de string: S1.1.1 (8, pérgola) y S1.2.1 (3 en la losa + 4 pérgola)."""

    def p(f, c):
        x = X_M0 + f * (L_M + SEP_P) * COS_P
        y = Y_M0 + c * (W_M + SEP_P)
        return {"x0": x, "x1": x + L_M * COS_P, "y0": y, "y1": y + W_M, "zona": "pergola",
                "z0": z_marco(x) + H_RIEL, "z1": z_marco(x + L_M * COS_P) + H_RIEL}  # fmt: skip

    def l_(f):
        c, s = math.cos(math.radians(INCL_L)), math.sin(math.radians(INCL_L))
        d0 = f * (W_M + SEP_L)
        return {"x0": X_L0 + d0 * c, "x1": X_L0 + (d0 + W_M) * c, "y0": Y_L0, "y1": Y_L0 + L_M,
                "zona": "losa", "z0": Z_L0 + d0 * s, "z1": Z_L0 + (d0 + W_M) * s}  # fmt: skip

    return ([p(2, c) for c in range(4)] + [p(1, c) for c in (3, 2, 1, 0)]
            + [l_(f) for f in (2, 1, 0)] + [p(0, c) for c in range(4)])  # fmt: skip


def rieles_pergola() -> list[float]:
    """Ejes x de los 6 rieles, a 542 mm de los bordes del módulo."""
    return [X_M0 + (f * (L_M + SEP_P) + q) * COS_P for f in range(3) for q in (542.0, L_M - 542.0)]


# ------------------------------------------------------------------------- equipos y rutas
# (x0, x1, y0, y1, z0, z1): dimensiones de ficha; adosados al muro x = X_EQ. De la esquina interior
# (izquierda, y = 0) hacia la pérgola: tablero FV, inversor y batería.
TABLERO = (X_EQ, X_EQ + 200, 150.0, 550.0, 950.0, 1750.0)
INVERSOR = (X_EQ, X_EQ + 235, 650.0, 1245.0, 1257.5, 1742.5)
BATERIA = (X_EQ + 20, X_EQ + 229, 1325.0, 2195.0, 0.0, 878.5)
# Recorrido hasta el tablero existente (usuario): 17 m, dos pisos por el buitrón
L_AC, L_METER, H_PISO = 17.0, 17.0, 3000.0

DESC_DC = ["Bajo la viga central, desde la caja de paso", "Baja por el muro de los equipos",
           "Bajo el inversor", "Entra por debajo al inversor (DC)"]  # fmt: skip
DESC_AC = ["Sale del tablero FV y sube por el muro", "Por el costado de la viga central",
           "Por la viga secundaria hasta el buitrón", "Baja al buitrón"]  # fmt: skip


def rutas() -> dict[str, list[tuple[float, float, float]]]:
    xd = X_EQ + 40
    dc = [(xd, 2600, 2560), (xd, 1420, 2560), (xd, 1420, 1090), (xd, 1190, 1090),
          (xd, 1190, INVERSOR[4])]  # fmt: skip
    xa, ya = X_EQ + 95, 3780.0
    ac = [(xa, 350, TABLERO[5]), (xa, 350, 2680), (xa, ya, 2680), (4290, ya, 2680),
          (4290, ya, BUITRON[4])]  # fmt: skip
    xe = X_EQ + 90
    enlace = [(xe, 780, INVERSOR[4]), (xe, 780, 820), (xe, 350, 820), (xe, 350, TABLERO[4])]
    bat = [(xe, 1040, INVERSOR[4]), (xe, 1040, 980), (xe, 1560, 980), (xe, 1560, BATERIA[5])]
    return {"dc": dc, "ac": ac, "enlace": enlace, "bat": bat}


def largo_bajo_modulos() -> list[float]:
    """Cable FV por string bajo los módulos (m): tramo del extremo más lejano a la caja de paso."""
    caja = rutas()["dc"][0]
    m = modulos()

    def lejos(q):
        return abs((q["x0"] + q["x1"]) / 2 - caja[0]) + abs((q["y0"] + q["y1"]) / 2 - caja[1])

    return [round(max(lejos(a), lejos(b)) / 1000, 1) for a, b in ((m[0], m[7]), (m[8], m[14]))]


SUPUESTOS = [
    "Pérgola, losas y vacío de la escalera según el plano estructural 1038-EST-PARK_VIEW (v01); "
    "equipos y buitrón según la foto del usuario.",
    "VERIFICAR EN OBRA: el marco de la pérgola y las vigas al muro cruzan el contorno del bloque "
    "de la escalera, que el plano estructural no dibuja (alto libre bajo el marco: 2,34 m).",
    "Supuestos: muros de 15 cm, alto del bloque +2,80 m, medidas del tablero FV y altura de piso "
    "de 3,0 m.",
]


# ------------------------------------------------------------------------- planta
def _norte_girado(lam, x, y, az=None) -> None:
    t = math.radians(AZ_Y if az is None else az)
    ux, uy = -math.sin(t), math.cos(t)
    vx, vy = uy, -ux

    def q(a_, b_):
        return (x + a_ * ux + b_ * vx, y + a_ * uy + b_ * vy)

    lam.polilinea([q(4, 0), q(-3, 2.5), q(-1, 0), q(-3, -2.5)], "TEXTO", True, "#000000")
    lam.texto(q(7, 0), "N", 2.2, "TEXTO", "centro", negrita=True)


def _rect(lam, m, c, capa, rel=None, trazo="continuo") -> None:
    m.pol(lam, box(c[0], c[2], c[1], c[3]), capa, rel, trazo)


def _planta(lam, m: Marco, con_modulos=True, equipos=True, rotulos=True) -> None:
    todo = box(-7000, Y_CORTE, 10000, 11000)
    m.pol(lam, Polygon(TERRAZA), "CUBIERTA", "#f3f1ec")
    for (x0, y0), (x1, y1) in zip(TERRAZA[:-1], TERRAZA[1:], strict=True):  # pretil
        ln = math.hypot(x1 - x0, y1 - y0)
        nx, ny = (y1 - y0) / ln * E_PRETIL, -(x1 - x0) / ln * E_PRETIL
        m.pol(lam, Polygon([(x0, y0), (x1, y1), (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)]),
              "CUBIERTA", "#d8b9a6")  # fmt: skip
    for c, col in ((BAJA_SE, "#e6d3a3"), (ALTA, "#d9dde2"), (BAJA_NO, "#e6d3a3")):
        m.pol(lam, box(c[0], c[2], c[1], c[3]).intersection(todo), "CUBIERTA", col)
    _rect(lam, m, MURETE, "CUBIERTA", "#d8b9a6")
    _rect(lam, m, BLOQUE, "CUBIERTA", "#d9dde2")
    _rect(lam, m, VACIO, "NOTA", None, "discontinuo")
    _rect(lam, m, BUITRON, "CUBIERTA", "#c9b3a6")
    lam.linea(m((BUITRON[0], BUITRON[2])), m((BUITRON[1], BUITRON[3])), "NOTA")
    lam.linea(m((BUITRON[1], BUITRON[2])), m((BUITRON[0], BUITRON[3])), "NOTA")
    for _mk, a, b, an, _h in vigas():
        if abs(a[0] - b[0]) < 1:
            c = (a[0] - an / 2, a[0] + an / 2, a[1], b[1])
        else:
            c = (a[0], b[0], a[1] - an / 2, a[1] + an / 2)
        _rect(lam, m, c, "ESTRUCTURA", "#eadfd2")
    for x in COL_X:
        for y in COL_Y:
            _rect(lam, m, (x - 75, x + 75, y - 75, y + 75), "ESTRUCTURA", "#6b4a33")
    if con_modulos:
        rot = rotulos_string([8, 7], 15)
        for q, t in zip(modulos(), rot, strict=True):
            _rect(lam, m, (q["x0"], q["x1"], q["y0"], q["y1"]), "MODULO",
                  "#a9c4ea" if t.startswith("1.1") else "#b4e3c4")  # fmt: skip
            if rotulos:
                lam.texto(m(((q["x0"] + q["x1"]) / 2, (q["y0"] + q["y1"]) / 2)), t, 1.3, "TEXTO",
                          "centro")  # fmt: skip
        _rect(lam, m, BUITRON, "ROJO", None, "discontinuo")  # bajo los módulos
    if equipos:
        for c, col in ((TABLERO, "#f7d9a8"), (INVERSOR, "#f4b6b0"), (BATERIA, "#c8e6c9")):
            _rect(lam, m, c, "EQUIPO", col)


Y_CORTE = -1900.0  # hasta dónde se dibuja la terraza alta en planta
AREA = box(-6200, Y_CORTE, 9400, 10100)


def _rotulos_planta(lam, m) -> None:
    lam.texto(m((5400, -1000)), "TERRAZA ALTA +2,80", 1.5, "TEXTO", "centro", negrita=True)
    lam.texto(m((-1700, -1000)), "LOSA +2,10", 1.3, "TEXTO", "centro")
    lam.texto(m((8150, -1000)), "LOSA +2,10", 1.3, "TEXTO", "centro")
    lam.texto(m((1200, 8300)), "TERRAZA ±0,00 (NE +74,35)", 1.6, "TEXTO", "centro", negrita=True)


# ------------------------------------------------------------------------- alzado de equipos
def alzado(lam, x, y, k) -> None:
    """Muro de los equipos visto de frente (mirando al sureste): izquierda, la esquina interior."""

    def p(yy, z):
        return (x + yy * k, y + z * k)

    def r(y0, y1, z0, z1, capa, rel, trazo="continuo"):
        lam.rect(*p(y0, z0), (y1 - y0) * k, (z1 - z0) * k, capa, rel, trazo)

    r(-350, 0, 0, Z_ALTA, "CUBIERTA", "#c4a08c")  # terraza alta en corte
    r(0, 2700, 0, Z_ALTA, "CUBIERTA", "#efe0d6")
    r(0, 2700, Z_ALTA - 350, Z_ALTA, "CUBIERTA", "#e2cbbd")
    lam.linea(p(-350, 0), p(5000, 0), "CUBIERTA")
    r(-350, 5000, -120, 0, "CUBIERTA", "#d6d1c8")
    zt = z_marco(3695)
    r(2870, 3020, 25, zt - 250, "ESTRUCTURA", "#cdd2d6")
    r(2795, 3095, 0, 25, "ESTRUCTURA", "#7d848b")
    r(0, 4850, zt - 250, zt, "ESTRUCTURA", "#dfe3e6")
    r(BUITRON[2], BUITRON[3], 0, BUITRON[4], "CUBIERTA", "#d9c2b5")
    r(BUITRON[2] - 60, BUITRON[3] + 60, BUITRON[4], BUITRON[4] + 80, "CUBIERTA", "#b3a79d")
    rt = rutas()
    azul, rojo = "#cfe0f5", "#f6c9c4"
    for n_, d_, capa, col in (("enlace", 1.7, "AC", azul), ("bat", 1.3, "DC", rojo),
                              ("dc", 1.5, "DC", rojo), ("ac", 2.2, "AC", azul)):  # fmt: skip
        pts = [p(q[1], q[2]) for q in rt[n_]]
        pts = [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 0.1]
        tubo(lam, pts, d_, capa, col, abrazaderas=1000 * k)
    for c, col, t in ((TABLERO, "#fdf3dd", ["TABLERO", "FV AC", "40×80×20 cm"]),
                      (INVERSOR, "#fdeceb", ["INVERSOR", "HP3-15KL2", "595×485×235"]),
                      (BATERIA, "#eaf6eb", ["BATERÍA BHF-S10", "10,24 kWh · 204,8 V",
                                            "870×878,5×208,7"])):  # fmt: skip
        r(c[2], c[3], c[4], c[5], "EQUIPO", col)
        cx, cz = p((c[2] + c[3]) / 2, (c[4] + c[5]) / 2)
        h = 1.35 if c is not TABLERO else 1.15
        for i, s in enumerate(t):
            lam.texto((cx, cz + 2.4 - i * 2.4), s, h, "TEXTO", "centro", negrita=i == 0)
    caja_paso(lam, p(2600, 2560), 3.0)
    # cotas horizontales (bajo el piso) y verticales
    ys = [0, TABLERO[2], TABLERO[3], INVERSOR[2], INVERSOR[3], BATERIA[2], BATERIA[3], 2700,
          BUITRON[2], BUITRON[3]]  # fmt: skip
    for i, (a, b) in enumerate(zip(ys[:-1], ys[1:], strict=True)):
        _cota(lam, p(a, -120), p(b, -120), _f((b - a) / 1000), -(3.5 if i % 2 == 0 else 7.0), 1.15)
    _cota(lam, p(0, -120), p(2700, -120), "2,70 muro de equipos", -12, 1.3)
    _cota(lam, p(-350, 0), p(-350, Z_ALTA), "2,80 (+77,15)", 4, 1.3)
    _cota(lam, p(5000, 0), p(5000, zt - 250), "2,61 libre", -4, 1.3)
    _cota(lam, p(BUITRON[3] + 60, 0), p(BUITRON[3] + 60, BUITRON[4]), "1,70", -2, 1.2)
    lam.texto(p(4100, 700), "BUITRÓN", 1.6, "TEXTO", "centro", negrita=True)
    lam.texto(p(4100, 560), "baja 2 pisos al", 1.1, "TEXTO", "centro")
    lam.texto(p(4100, 440), "tablero existente", 1.1, "TEXTO", "centro")
    lam.texto(p(4100, 1450), "(en primer plano)", 1.0, "NOTA", "centro")
    lam.texto(p(1350, zt + 70), "V1 · HSS 150×250×5 (viga central de la pérgola)", 1.2, "TEXTO",
              "centro")  # fmt: skip


# ------------------------------------------------------------------------- estructura
def planta_estructura(lam, m: Marco) -> None:
    _planta(lam, m, con_modulos=False, equipos=False)
    for x in rieles_pergola():
        _rect(lam, m, (x - 20, x + 20, Y_M0 - 40, Y_M0 + FY + 40), "MODULO", "#5d83c4")
    for q in modulos():
        _rect(lam, m, (q["x0"], q["x1"], q["y0"], q["y1"]), "MODULO", None, "discontinuo")
    xs = [PX0, COL_X[0], COL_X[1], COL_X[2], PX1]
    for a, b in zip(xs[:-1], xs[1:], strict=True):
        _cota(lam, m((a, PY1)), m((b, PY1)), _f((b - a) / 1000), 6, 1.2)
    _cota(lam, m((PX0, PY1)), m((PX1, PY1)), "7,95", 11, 1.3)
    ys = [0, PY0, COL_Y[0], COL_Y[1], PY1]
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        _cota(lam, m((PX1, b)), m((PX1, a)), _f((b - a) / 1000), 6, 1.2)
    _cota(lam, m((PX1, PY1)), m((PX1, PY0)), "4,34", 11, 1.3)
    # cruce del marco con el bloque de la escalera
    c = (BLOQUE[0], BLOQUE[1], PY0, BLOQUE[3])
    _rect(lam, m, c, "ROJO", None)
    n = 26
    for i in range(n):
        x = c[0] + (c[1] - c[0]) * i / n
        lam.linea(m((x, c[2])), m((x + (c[1] - c[0]) / n, c[3])), "ROJO")


def corte_long(lam, x, y, k) -> None:
    """Corte por la fila de columnas de y = 5,66 m, mirando al muro: pendiente de 3,1°."""

    def p(xx, z):
        return (x + (xx - PX0) * k, y + z * k)

    lam.rect(*p(PX0 - 300, -150), (PX1 - PX0 + 600) * k, 150 * k, "CUBIERTA", "#d6d1c8")
    for xc in COL_X:
        lam.rect(*p(xc - 150, 0), 300 * k, max(25 * k, 0.5), "ESTRUCTURA", "#7d848b")
        lam.rect(*p(xc - 75, 25), 150 * k, (z_marco(xc) - 275) * k, "ESTRUCTURA", "#c9ced3")
    lam.polilinea([p(PX0, Z_FB - 250), p(PX1, Z_FA - 250), p(PX1, Z_FA), p(PX0, Z_FB)],
                  "ESTRUCTURA", True, "#dfe3e6")  # fmt: skip
    for xr in rieles_pergola():
        lam.rect(*p(xr - 25, z_marco(xr)), 50 * k, H_RIEL * k, "MODULO", "#5d83c4")
    for f in range(3):
        a = X_M0 + f * (L_M + SEP_P) * COS_P
        b = a + L_M * COS_P
        za, zb = z_marco(a) + H_RIEL, z_marco(b) + H_RIEL
        lam.polilinea(
            [p(a, za), p(b, zb), p(b, zb + E_M), p(a, za + E_M)], "MODULO", True, "#27406e"
        )
    _cota(lam, p(PX0 - 300, 0), p(PX0 - 300, Z_FB - 250), "2,34", 4, 1.2)
    _cota(lam, p(PX1 + 300, 0), p(PX1 + 300, Z_FA - 250), "2,77", -4, 1.2)
    xs = [PX0, *COL_X, PX1]
    for a, b in zip(xs[:-1], xs[1:], strict=True):
        _cota(lam, p(a, -150), p(b, -150), _f((b - a) / 1000), -4, 1.2)
    lam.texto(p(2600, 3180), "Pendiente 3,1° hacia el sureste · módulos coplanares sobre riel", 1.3,
              "TEXTO", "centro")  # fmt: skip


def corte_trans(lam, x, y, k) -> None:
    """Corte transversal por la viga central, mirando al sureste (muro a la izquierda)."""

    def p(yy, z):
        return (x + yy * k, y + z * k)

    zt = z_marco(3695)
    lam.rect(*p(-600, -150), 7700 * k, 150 * k, "CUBIERTA", "#d6d1c8")
    lam.rect(*p(-600, 0), 600 * k, Z_ALTA * k, "CUBIERTA", "#d3b09c")
    lam.rect(*p(0, 0), 2700 * k, Z_ALTA * k, "NOTA", None, "discontinuo")
    lam.texto(p(1350, 1500), "Bloque de escalera", 1.2, "NOTA", "centro")
    lam.texto(p(1350, 1250), "(existente, detrás)", 1.1, "NOTA", "centro")
    for yc in COL_Y:
        lam.rect(*p(yc - 150, 0), 300 * k, max(25 * k, 0.5), "ESTRUCTURA", "#7d848b")
        lam.rect(*p(yc - 75, 25), 150 * k, (zt - 275) * k, "ESTRUCTURA", "#c9ced3")
    lam.rect(*p(0, zt - 250), PY1 * k, 250 * k, "ESTRUCTURA", "#dfe3e6")
    lam.polilinea([p(0, zt - 250), p(250, zt - 250), p(0, zt - 500)], "ESTRUCTURA", True, "#8d9399")
    for yv in (PY0 + 50, PY0 + 1490, PY0 + 2380, PY1 - 50):
        lam.rect(*p(yv - 50, zt - 250), 100 * k, 250 * k, "ESTRUCTURA", "#b5bbc1")
    lam.rect(*p(Y_M0 - 40, zt), (FY + 80) * k, H_RIEL * k, "MODULO", "#5d83c4")
    for c in range(4):
        a = Y_M0 + c * (W_M + SEP_P)
        lam.rect(*p(a, zt + H_RIEL), W_M * k, E_M * k, "MODULO", "#27406e")
    _cota(lam, p(0, -150), p(PY0, -150), "2,37", -4, 1.2)
    _cota(lam, p(PY0, -150), p(COL_Y[0], -150), _f((COL_Y[0] - PY0) / 1000), -4, 1.2)
    _cota(lam, p(COL_Y[0], -150), p(COL_Y[1], -150), "2,71", -4, 1.2)
    _cota(lam, p(COL_Y[1], -150), p(PY1, -150), _f((PY1 - COL_Y[1]) / 1000), -4, 1.2)
    _cota(lam, p(7000, 0), p(7000, zt - 250), "2,61", -3, 1.2)
    _guia(lam, p(120, zt - 330), p(600, 3400))
    lam.texto((p(600, 3400)[0] + 1, p(600, 3400)[1]), "Ménsula tipo 1 (plano estructural 04)", 1.15,
              "TEXTO", "izq_medio")  # fmt: skip


ELEMENTOS = [
    ("C1", "Columna", "HSS 150×150×4", 6, "Placa base PL 300×300×25,4 A36; dos sobre dado D1"),
    ("V1", "Viga principal", "HSS 150×250×5", 5, "3 transversales (una llega al muro) y 2 long."),
    ("V2", "Viga secundaria", "HSS 100×250×3", 7, "4 longitudinales, 2 remates y 1 amarre"),
    ("V3", "Viga al muro", "HSS 100×200×3", 1, "Con ménsula tipo 2"),
    ("D1", "Dado de concreto", "450×450×100", 2, "f'c 28 MPa, puente de adherencia epóxico"),
    ("R1", "Riel de aluminio", "L = 4,65 m", 6, "Perpendicular a V1/V2; a 542 mm de los bordes"),
]


def tabla_elementos(lam, x, y) -> float:
    cols = [("MARCA", 12), ("ELEMENTO", 28), ("PERFIL", 28), ("CANT.", 11), ("OBSERVACIÓN", 78)]
    h = 4.0
    for i, f in enumerate([tuple(t for t, _ in cols), *ELEMENTOS]):
        xx = x
        for (_, w), v in zip(cols, f, strict=True):
            lam.rect(xx, y - h, w, h, "CAJETIN", "#d9d9d9" if i == 0 else None)
            c = w < 13 or i == 0
            lam.texto((xx + (w / 2 if c else 1), y - h / 2), str(v), 1.2, "TEXTO",
                      "centro" if c else "izq_medio", negrita=c)  # fmt: skip
            xx += w
        y -= h
    return y


def detalle_fijacion(lam, x, y, k=1 / 5) -> None:
    """Riel sobre la viga tubular y módulos con mid clamp, ESC 1:5 (sección paralela al riel)."""
    lam.rect(x, y, 100 * k, 250 * k, "ESTRUCTURA", "#c9ced3")
    lam.rect(x + 3 * k, y + 3 * k, 94 * k, 244 * k, "ESTRUCTURA", "#ffffff")
    yr = y + 250 * k
    lam.rect(x - 40, yr, 100, H_RIEL * k, "MODULO", "#d9dfe6")
    lam.rect(x + 100 * k, yr - 12, 1.2, 12 + 8, "ESTRUCTURA", "#888888")  # pie en L
    lam.rect(x + 100 * k, yr - 12, 7, 1.2, "ESTRUCTURA", "#888888")
    lam.circulo((x + 100 * k + 0.6, yr + 5), 0.9, "ROJO", "#ffffff")
    lam.circulo((x + 100 * k - 0.6, yr - 7), 0.9, "ROJO", "#ffffff")
    ym = yr + H_RIEL * k
    xc = x + 34
    lam.rect(x - 40, ym, xc - 1 - x + 40, E_M * k, "MODULO", "#27406e")
    lam.rect(xc + 1, ym, x + 60 - xc - 1, E_M * k, "MODULO", "#27406e")
    lam.rect(xc - 3, ym + E_M * k, 6, 1.0, "ESTRUCTURA", "#777777")
    lam.rect(xc - 0.4, ym - 3, 0.8, E_M * k + 4, "ROJO", "#e6b0aa")
    for (px, py), (qx, qy), t in (
        ((xc + 2, ym + E_M * k + 1), (x + 36, ym + 11), "Mid clamp con grounding"),
        ((x - 20, ym + 3), (x - 36, ym + 11), "Módulo JAM72D40-595/MB (30 mm)"),
        ((x + 50, yr + 5), (x + 44, yr - 10), "R1: riel de aluminio"),
        ((x + 100 * k + 4, yr - 11.4), (x + 44, yr - 20), "Pie en L y perno autoperforante"),
        ((x + 100 * k - 0.6, y + 12), (x + 44, yr - 30), "V2: HSS 100×250×3 (sección)"),
    ):
        _guia(lam, (px, py), (qx, qy))
        lam.texto((qx + 0.8, qy), t, 1.25, "TEXTO", "izq_medio")


# ------------------------------------------------------------------------- datos y láminas
def materiales(d, L) -> list[tuple]:
    def m_(v):
        return math.ceil(v * 1.10)

    fv = sum(L["cable_fv"])
    return [
        ("GENERACIÓN FV", "Módulo FV JAM72D40-595/MB 595 Wp", "und", 15, "12 pérgola + 3 losa"),
        ("", "Inversor híbrido Livoltek HP3-15KL2", "und", 1, "Operación on-grid"),
        ("ALMACENAMIENTO", "Batería Livoltek BHF-S10 (2 × 5,12 kWh)", "und", 1, "204,8 V"),
        ("", "BMS de la torre y base", "und", 1, "Sobre el piso"),
        ("ESTRUCTURA", "Pérgola de acero (plano estructural 1038)", "und", 1, "Por otros"),
        ("", "Riel de aluminio de 4,65 m (pérgola)", "und", 6, "2 por fila de 4"),
        ("", "Riel de aluminio de 3,60 m (losa)", "und", 2, "3 módulos"),
        ("", "Pie en L con perno para HSS", "und", 36, "6 rieles × 6 vigas"),
        ("", "Soporte lastrado 5° (losa)", "und", 6, "Lastre: cálculo de viento"),
        ("", "Mid clamp con grounding", "und", 22, ""),
        ("", "End clamp con grounding", "und", 16, ""),
        ("CABLEADO DC", "Cable FV 4 mm² 1,8 kVdc (rojo +)", "m", m_(fv), "S1.1.1 y S1.2.1"),
        ("", "Cable FV 4 mm² 1,8 kVdc (negro -)", "m", m_(fv), ""),
        ("", "Cable Cu 8 AWG verde (tierra)", "m", m_(L["dc"] + 16), "Equipotencialización"),
        ("", "Conector MC4 (par)", "par", 4, ""),
        ("", 'Coraza americana 1" (DC)', "m", m_(L["dc"]), "Bajo la viga y por el muro"),
        ("", "Caja de paso 10×10 cm IP66", "und", 1, "Salida del arreglo"),
        ("ACOMETIDA AC", "Cable Cu 6 AWG THHN/THWN-2 (3F + N)", "m", m_(4 * L_AC), "17 m de obra"),
        ("", "Cable Cu 8 AWG THHN/THWN-2 verde (T)", "m", m_(L_AC), ""),
        ("", 'Tubería IMC 1½" (tramos de 3 m)', "und", math.ceil(L_AC * 1.1 / 3), "Viga y buitrón"),
        ("", 'Curva IMC 1½" 90°', "und", 6, ""),
        ("", "Interruptor 3×50 A en el tablero existente", "und", 1, "Punto de conexión"),
        ("TABLERO FV", "Tablero FV AC on-grid IP66 (sin K1)", "und", 1, "Según unifilar"),
        ("", "Medidor DTSY23S y módem IN1043", "und", 1, "Energía solar"),
        ("COMUNICACIONES", "METER Livoltek en la frontera", "und", 1, "Tablero existente"),
        ("", "Cable UTP Cat 6 apantallado", "m", m_(L_METER), "Inversor - METER"),
        ("", 'Coraza ¾" (comunicaciones)', "m", m_(L_METER), "Separada de la potencia"),
        ("SEÑALIZACIÓN", "Kit de rótulos (doble fuente, peligro)", "und", 1, "Según unifilar"),
    ]  # fmt: skip


def longitudes() -> dict[str, Any]:
    dc = sum(_largos(_fusionar(rutas()["dc"])))
    return {"dc": round(dc, 1), "bajo": largo_bajo_modulos(),
            "cable_fv": [round(dc + b, 1) for b in largo_bajo_modulos()]}  # fmt: skip


def datos() -> dict[str, Any]:
    bib = validar.cargar_biblioteca()
    mod = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan([CASA], mod)
    d = datos_casa(CASA, filas[0], bib)
    if d["strings"] != [8, 7]:
        raise ValueError(f"se esperaban strings 8 + 7 y el plan da {d['strings']}")
    L = longitudes()
    rho = 0.02097  # Ω·mm²/m, Cu a 75 °C (templates/criterios_electricos.json)
    i_ac = d["inv"]["corriente_max_salida_ac_a"]
    dv_ac = 100 * math.sqrt(3) * i_ac * rho * L_AC / 13.3 / 220
    dv_en = 100 * math.sqrt(3) * i_ac * rho * 1.0 / 13.3 / 220
    dv_dc = [100 * 2 * lg * d["imp"] * rho / 4 / v
             for lg, v in zip(L["cable_fv"], d["vmp_60"], strict=True)]  # fmt: skip
    imc = 'Tubería IMC 1½"'
    d["ongrid"] = {
        "l_ac": L_AC, "l_meter": L_METER, "l_dc": L["dc"],
        "acometida": ["3N° 6 AWG (F) Cu - THHN/THWN-2 @90°C - 0.6 kV",
                      "1N° 6 AWG (N) Cu - THHN/THWN-2 @90°C - 0.6 kV",
                      "1N° 8 AWG (T) Cu - THHN/THWN-2 verde",
                      f"{imc} por viga y buitrón (2 pisos)"],
        "punto": ["del apartamento, dos pisos abajo"],
        "tramos": [
            *[(f"S1.{i + 1}.1 → inversor", "2×4 mm² FV + 1×8 AWG Cu (T)", 'Coraza 1"',
               _f(L["cable_fv"][i], 1), _f(dv_dc[i])) for i in range(2)],
            ("Batería → inversor", "Cable de fábrica EP 2.0 (+/-)", 'Coraza 1"', "1,5", "—"),
            ("BMS → inversor", "RS485 / CAN de fábrica", 'Coraza ½"', "1,5", "—"),
            ("Inversor → tablero FV", "3F+N 6 AWG + T 8 AWG Cu", 'Coraza 1½"', "1,0", _f(dv_en)),
            ("Tablero FV → P.C.", "3F+N 6 AWG + T 8 AWG Cu", 'IMC 1½"', _f(L_AC, 1), _f(dv_ac)),
            ("METER → inversor", "UTP Cat 6 apantallado", 'Coraza ¾"', _f(L_METER, 1), "—"),
        ],
        "notas": [
            f"DC: {_f(L['dc'], 1)} m de coraza + tramo bajo los módulos. ΔV con Cu a 75 °C e Imáx.",
            "P.C.: punto de conexión en el tablero existente. 17 m: 2 pisos por el buitrón.",
        ],
    }  # fmt: skip
    # el enlace inversor → tablero FV mide 1 m en este montaje
    d["fam"] = {**d["fam"], "alim_inversor": [*(t.replace(" - 0.6 kV - SR", "") for t in
                                                d["fam"]["alim_inversor"][:3]),
                                              'Coraza 1½"   L=1,0 metros']}  # fmt: skip
    d["localizacion"] = "Barranquilla (11.01, -74.81)"
    d["titulo_unifilar"] = "DIAGRAMA UNIFILAR ON-GRID - TERRAZA RIOMAR (PARK VIEW)"
    d["titulo_proyecto"] = f"Solar FV on-grid + BESS Terraza Riomar – {_f(d['kwp'])} kWp"
    d["notas_unifilar"] = [
        "Sistema on-grid: inversor en paralelo con la red, sin cargas de respaldo; puerto LOAD "
        "sin uso y sin transferencia K1.",
        "Un medidor DTSY23S (solar) en el tablero FV; METER del inversor en la frontera, aguas "
        "abajo del totalizador.",
        "Sin red el inversor no alimenta la vivienda; la batería es para autoconsumo.",
        "Acometida FV en 6 AWG Cu, 17 m; interruptores de 3×50 A (39,4 A × 1,25).",
        "Confirmar la capacidad del totalizador y del barraje existente antes de conectar.",
        "Equipos y materiales según RETIE vigente.",
    ]
    d["L"] = L
    return d


RENDERS = Path(__file__).resolve().parents[2] / "projects/riomar-terraza-barranquilla/salidas"


def _camara(posicion, objetivo, lente):
    return {"posicion": posicion, "objetivo": objetivo, "lente": lente}


VISTAS = {
    "equipos": _camara((7100, 2200, 1650), (3700, 1350, 1300), 25),
    "ruta": _camara((8400, 5300, 1700), (3300, 1900, 1500), 22),
    "aerea_oeste": _camara((15000, 15500, 10500), (2000, 2900, 700), 33),
    "terraza": _camara((8600, 9200, 1750), (2600, 1700, 1550), 24),
    "pergola": _camara((-3400, 8800, 1600), (3000, 2600, 1750), 24),
    "aerea_sur": _camara((-9500, 16500, 9000), (1700, 2900, 900), 33),
    "superior": _camara((1600, 3400, 27000), (1600, 3400, 0), 44),
}


def _rot(lam, area, P, punto, uv, textos, capa="TEXTO"):
    """Rótulo en la fracción uv (0–1) de la imagen, con guía al punto 3D."""
    rotulo(lam, P(*punto), (area[0] + uv[0] * area[2], area[1] + uv[1] * area[3]), textos, capa)


def vista_equipos(lam, area) -> None:
    P = poner(lam, RENDERS / "render_equipos.jpg", VISTAS["equipos"], area)
    t, i, b, rt = TABLERO, INVERSOR, BATERIA, rutas()
    dc, ac = rt["dc"], rt["ac"]
    _rot(lam, area, P, (t[1], 300, 1650), (0.10, 0.75), ["TABLERO FV", "40×80×20 cm"])
    _rot(lam, area, P, (i[1], 1150, 1650), (0.52, 0.72), ["INVERSOR", "HP3-15KL2"])
    _rot(lam, area, P, (b[1], 1900, 700), (0.86, 0.13), ["BATERÍA", "BHF-S10"])
    _rot(lam, area, P, (ac[0][0], ac[0][1], 2300), (0.10, 0.93), 'AC: IMC 1½"', "AC")
    _rot(lam, area, P, (dc[1][0], dc[1][1], 2200), (0.68, 0.90), 'DC: coraza 1"', "DC")
    x = X_EQ + 40
    cota(lam, P(x, 350, 0), P(x, 350, t[4]), "0,95", pos=0.45)
    cota(lam, P(x, 900, 0), P(x, 900, i[4]), "1,26", pos=0.35)
    cota(lam, P(b[1], b[3] + 60, 0), P(b[1], b[3] + 60, b[5]), "0,88")


def vista_ruta(lam, area) -> None:
    P = poner(lam, RENDERS / "render_ruta.jpg", VISTAS["ruta"], area)
    ac, z = rutas()["ac"], BUITRON[4]
    _rot(lam, area, P, (INVERSOR[1], 900, 1500), (0.17, 0.12), ["EQUIPOS", "muro del bloque"])
    _rot(
        lam,
        area,
        P,
        (ac[-2][0], ac[-2][1], 2250),
        (0.85, 0.72),
        ["ACOMETIDA AC", "IMC 1½ in, 6 AWG"],
        "AC",
    )
    _rot(lam, area, P, (BUITRON[1], 4300, 900), (0.70, 0.12), ["BUITRÓN", "baja 2 pisos"])
    _rot(lam, area, P, (X_V2, 60, 2500), (0.12, 0.93), ["Ménsula al muro", "(plano 1038)"])
    cota(lam, P(BUITRON[1], 3400, 0), P(BUITRON[1], 3400, z), "1,70")


def vista_aerea(lam, area) -> None:
    P = poner(lam, RENDERS / "render_aerea_oeste.jpg", VISTAS["aerea_oeste"], area)
    z = Z_FA + 60
    _rot(lam, area, P, (2600, 4000, 2950), (0.86, 0.86), ["PÉRGOLA: 12 MÓDULOS", "3,1° al sureste"])
    _rot(lam, area, P, (1500, 1200, 3000), (0.44, 0.92), ["LOSA: 3 MÓDULOS", "5° al sureste"])
    _rot(
        lam,
        area,
        P,
        (BATERIA[1], 1900, 650),
        (0.12, 0.75),
        ["EQUIPOS", "muro de la escalera"],
    )
    _rot(
        lam,
        area,
        P,
        (BUITRON[1], BUITRON[3] - 200, 500),
        (0.62, 0.20),
        ["BUITRÓN", "baja 2 pisos"],
    )
    _rot(lam, area, P, (COL_X[2], COL_Y[1], 500), (0.30, 0.13), ["COLUMNA C1", "HSS 150×150×4"])
    cota(lam, P(PX0, PY1, Z_FB), P(PX1, PY1, z), "7,95", pos=0.4)
    cota(lam, P(PX1, PY0, z), P(PX1, PY1, z), "4,34")


def vistas_obra(lam) -> None:
    """Cuatro vistas de obra con cotas (hoja 6)."""
    a = [(x, y, 132.8, 83) for y in (157, 58) for x in (14, 156)]
    n = [("terraza", "Desde la esquina oeste"), ("pergola", "Desde el sur"),
         ("aerea_sur", "Aérea desde el sur"), ("superior", "Superior")]  # fmt: skip
    P = {}
    for i, ((k, t), ar) in enumerate(zip(n, a, strict=True)):
        _titulo_vista(lam, ar[0], 248 if i < 2 else 149, i + 1, t)
        P[k] = poner(lam, RENDERS / f"render_{k}.jpg", VISTAS[k], ar)
    q, x1, _, x3 = P["terraza"], *COL_X
    y = PY1
    cota(lam, q(x3, COL_Y[1], 0), q(x3, COL_Y[1], 2745), "2,75", pos=0.4)
    _rot(lam, a[0], q, (x3, COL_Y[1], 40), (0.20, 0.08), ["PLACA BASE", "300×300×25,4 · 8 pernos"])
    _rot(lam, a[0], q, (x3, COL_Y[0], 60), (0.12, 0.93), ["DADO D1", "450×450×100"])
    _rot(lam, a[0], q, (BUITRON[1], 4000, 900), (0.62, 0.10), "BUITRÓN 1,70 m")
    q = P["pergola"]
    cota(lam, q(x1, COL_Y[1], 0), q(x1, COL_Y[1], 2355), "2,36", pos=0.4)
    _rot(lam, a[1], q, (PX0, 4800, 2480), (0.85, 0.90), ["V2 · HSS 100×250×3"])
    _rot(lam, a[1], q, (1500, y, 2650), (0.25, 0.90), ["V2 · borde", "HSS 100×250×3"])
    _rot(lam, a[1], q, (-250, 2000, 1200), (0.60, 0.10), "BLOQUE DE ESCALERA")
    q = P["aerea_sur"]
    cota(lam, q(PX0, PY0, Z_FB), q(PX0, PY1, Z_FB), "4,34")
    cota(lam, q(PX0, PY1, Z_FB), q(PX1, PY1, Z_FA), "7,95")
    _rot(lam, a[2], q, (1500, 1200, 3000), (0.85, 0.90), "3 módulos en la losa")
    q = P["superior"]
    z = Z_FA
    cota(lam, q(PX0, PY1 + 250, z), q(PX1, PY1 + 250, z), "7,95")
    cota(lam, q(PX1 + 250, PY0, z), q(PX1 + 250, PY1, z), "4,34")
    cota(lam, q(PX1 + 250, 0, z), q(PX1 + 250, PY0, z), "2,37")
    _rot(lam, a[3], q, (3900, 900, 1750), (0.86, 0.10), "EQUIPOS")
    filas = [("Marco de la pérgola", "7,95 × 4,34 m"), ("Borde del marco al muro alto", "2,37 m"),
             ("Alto libre, lado sureste", "2,34 m"), ("Alto libre, lado noroeste", "2,77 m"),
             ("Pendiente", "3,1° al sureste"), ("Ejes de columnas (largo)", "4,79 + 2,43 m"),
             ("Ejes de columnas (ancho)", "2,71 m"), ("Riel al borde del módulo", "0,542 m"),
             ("Base del tablero FV", "0,95 m"), ("Base del inversor", "1,26 m"),
             ("Alto de la batería", "0,88 m"), ("Esquina interior al tablero FV", "0,15 m"),
             ("Tablero FV al inversor", "0,10 m"), ("Alto del buitrón", "1,70 m"),
             ("Coraza DC 1 in", f"{_f(longitudes()['dc'], 1)} m"),
             ("Acometida AC, IMC 1½ in", f"{_f(L_AC, 1)} m")]  # fmt: skip
    lam.texto((302, 246), "MEDIDAS PARA OBRA", 1.8, "TEXTO", negrita=True)
    for i, (t, v) in enumerate(filas):
        y = 236 - i * 6.2
        lam.rect(302, y, 66, 6.2, "CAJETIN")
        lam.rect(368, y, 38, 6.2, "CAJETIN")
        lam.texto((303.5, y + 2.3), t, 1.5, "TEXTO")
        lam.texto((387, y + 3.1), v, 1.5, "TEXTO", "centro", negrita=True)
    _caja_texto(lam, (302, 130), ["Renders del modelo con las medidas de los planos.",
                                  "Las cotas mandan sobre la imagen. Mobiliario, ciudad",
                                  "y mar son ambientación."], h=1.35)  # fmt: skip


def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    L = d["L"]
    rt = {k: _fusionar(v) for k, v in rutas().items()}
    out: list[Lamina] = []
    total = 6

    def nueva(n, tipo, t):
        return Lamina(n, codigo_plano(d, tipo, n), t, disciplina="ELE", tipo=tipo,
                      escala="INDICADA", unidad="m", en_orden=True)  # fmt: skip

    def cerrar(lam, notas):
        lam.notas = list(notas)
        cajetin.dibujar(lam, plantilla, datos_cajetin(d, lam, fecha, disenador,
                        f"{lam.numero}/{total}", plantilla), validar.RAIZ)  # fmt: skip
        out.append(lam)

    def titulo(lam, t):
        lam.texto((14, 258), f"{t} · TERRAZA RIOMAR (PARK VIEW)", 3.0, "TEXTO", negrita=True)

    # --- 1 -------------------------------------------------------------------------------
    lam = nueva(1, "DIS", "Localización, distribución de módulos y materiales")
    titulo(lam, "DISTRIBUCIÓN DE MÓDULOS")
    _titulo_vista(lam, 14, 248, 1, "Distribución de módulos (cubierta)", "ESC 1:75")
    m = Marco(AREA, (8, 66, 218, 178), n_opciones=(75, 100))
    _planta(lam, m)
    _rotulos_planta(lam, m)
    _norte_girado(lam, 236, 236)
    _escala(lam, 16, 60, m.n)
    ref = [
        (m((X_M0 + FX, PY1 - 900)), (227, 178), ["PÉRGOLA:", "12 módulos,", "3,1° al SE"]),
        (m((9130, 8000)), (227, 206), ["Pretil"]),
        (m((BUITRON[1], 4500)), (227, 160), ["Buitrón"]),
        (m((INVERSOR[1], 950)), (227, 132), ["Equipos en el", "muro del bloque", "de escalera"]),
    ]
    for a, b, t in ref:
        _guia(lam, a, b)
        _caja_texto(lam, (b[0], b[1] + 2), t, h=1.15)
    _guia(lam, m((X_L0 + 600, 300)), (100, 70))
    _caja_texto(lam, (100, 71), ["LOSA: 3 módulos, 5° al SE, sobre el bloque de escalera"], h=1.15)
    _resumen(lam, 268, 256, d, modulos(), ancho=138, orientacion="Sureste (140,8°)",
             estructura="Pérgola de acero (12) y soporte sobre losa (3)")  # fmt: skip
    tabla_materiales_compacta(lam, 256, 217, materiales(d, L))
    cerrar(lam, [
        "15 módulos JA Solar de 595 Wp (8,93 kWp), inversor Livoltek HP3-15KL2 y batería BHF-S10.",
        "Cantidades de cable y canalización con 10 % de reserva.", *SUPUESTOS])  # fmt: skip

    # --- 2 -------------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    titulo(lam, "RUTAS DE CABLEADO DC Y AC")
    _titulo_vista(lam, 14, 248, 1, "Planta de rutas", "ESC 1:50")
    m = Marco(box(-1700, -700, 7000, 7000), (12, 62, 210, 180), n_opciones=(50, 75))
    recorte = Marco(box(-1700, -700, 7000, 7000), (12, 62, 210, 180), n_opciones=(50, 75))
    _planta_recortada(lam, recorte, (-2300, 7400, -900, 7100))

    def plano(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    ruta_planta(lam, m, plano(rt["dc"]), "DC", "#f6c9c4", "DC-", diam=1.6)
    pa = plano(rt["ac"])
    tubo(lam, [m(q) for q in pa], 2.0, "AC", "#cfe0f5")
    for i, (a, b) in enumerate(zip(pa[:-1], pa[1:], strict=True)):  # AC-1 sube: no sale en planta
        etiqueta_tramo(lam, m(a), m(b), f"AC-{i + 2}: {math.dist(a, b) / 1000:.1f} m", "AC", 0.6)
    caja_paso(lam, m(rt["dc"][0][:2]), 3)
    for q, t in (((TABLERO[1], 350), "Tablero FV"), ((INVERSOR[1], 950), "Inversor"),
                 ((BATERIA[1], 1760), "Batería BHF-S10")):  # fmt: skip
        a = m(q)
        _guia(lam, (a[0] - 1, a[1]), (a[0] + 12, a[1]))
        lam.texto((a[0] + 12.8, a[1]), t, 1.4, "TEXTO", "izq_medio", negrita=True)
    lam.texto(m((4290, 5000)), "BUITRÓN", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(m((-1200, 1200)), "BLOQUE DE", 1.3, "TEXTO", "centro", negrita=True)
    lam.texto(m((-1200, 1060)), "ESCALERA", 1.3, "TEXTO", "centro", negrita=True)
    _norte_girado(lam, 212, 238)
    _escala(lam, 16, 60, m.n)
    _detalle_dc(lam, 250, 122, d, "Bajo la viga central y por el muro de los equipos")
    _caja_texto(lam, (250, 112), [
        "RUTA DC (rojo)", 'Coraza 1" bajo la viga central y por el muro de los equipos',
        f"Coraza: {_f(L['dc'], 1)} m; cable hasta el módulo más lejano: S1.1.1 "
        f"{_f(L['cable_fv'][0], 1)} m · S1.2.1 {_f(L['cable_fv'][1], 1)} m",
        "Los 3 módulos de la losa se unen al string S1.2.1 con un puente DC",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (250, 98), [
        "RUTA AC (azul)", 'IMC 1½" adosada a la viga central y a la viga secundaria',
        "3F + N 6 AWG + T 8 AWG Cu, entra por arriba al buitrón y baja dos pisos",
        "Longitud hasta el punto de conexión: 17,0 m",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (250, 84), [
        "COMUNICACIONES", 'UTP Cat 6 apantallado en coraza ¾", paralelo a la AC: 17,0 m',
        "Del puerto METER del inversor al METER en la frontera del cliente",
    ], h=1.25)  # fmt: skip
    cerrar(lam, ["Tuberías siempre adosadas a vigas y muros; sellar las entradas del buitrón.",
                 *SUPUESTOS])  # fmt: skip

    # --- 3 -------------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Ubicación de equipos: alzado y vistas")
    titulo(lam, "UBICACIÓN DE EQUIPOS")
    _titulo_vista(lam, 14, 248, 1, "Alzado del muro de equipos (mirando al sureste)", "ESC 1:25")
    alzado(lam, 36, 112, 1 / 25)
    _titulo_vista(lam, 262, 248, 2, "Equipos instalados")
    vista_equipos(lam, (262, 157, 132.8, 83))
    _titulo_vista(lam, 262, 149, 3, "Ruta de la AC al buitrón")
    vista_ruta(lam, (262, 58, 132.8, 83))
    _caja_texto(lam, (16, 88), [
        "Rojo: DC (string y batería). Azul: AC. La AC va por el costado de la viga y la DC debajo:",
        "no se cruzan. Inversor IP65 y batería IP65, a la intemperie en el mismo muro de la marca",
        "del usuario. Dimensiones de equipos de ficha, en mm; cotas en m.",
    ], h=1.3)  # fmt: skip
    cerrar(lam, ["Dejar libre el frente de los equipos (el buitrón queda a 1,2 m de la batería).",
                 *SUPUESTOS])  # fmt: skip

    # --- 4 -------------------------------------------------------------------------------
    lam = nueva(4, "EST", "Pérgola: planta, cortes y fijación de módulos")
    titulo(lam, "PÉRGOLA Y FIJACIÓN DE MÓDULOS")
    _titulo_vista(lam, 14, 248, 1, "Planta de la pérgola y rieles", "ESC 1:75")
    m = Marco(box(-2600, -900, 8400, 8300), (12, 122, 170, 122), n_opciones=(75, 100))
    planta_estructura_recortada(lam, m)
    marcas = [("V1", 1100, COL_Y[0]), ("V1", 1100, COL_Y[1]), ("V1", COL_X[1], 1700),
              ("V2", 2900, PY0 + 1490), ("V2", 2900, PY1 - 50), ("V2", PX0 + 50, 4500),
              ("V2", 4600, 1180), ("V3", X_V2, 700), ("R1", rieles_pergola()[0], 5400)]  # fmt: skip
    marcas += [("C1", x - 420, y + 330) for x in COL_X[:2] for y in COL_Y]
    for t, x, y in marcas:
        q = m((x, y))
        lam.rect(q[0] - 1.7, q[1] - 1, 3.4, 2, "CAJETIN", relleno="#ffffff")
        lam.texto(q, t, 1.15, "TEXTO", "centro", negrita=True)
    _titulo_vista(lam, 196, 248, 2, "Corte longitudinal (pendiente)", "ESC 1:50")
    corte_long(lam, 218, 172, 1 / 50)
    _titulo_vista(lam, 196, 156, 3, "Corte por la viga central", "ESC 1:50")
    corte_trans(lam, 212, 82, 1 / 50)
    lam.texto((14, 113), "ELEMENTOS (según plano estructural 1038-EST-PARK_VIEW)", 1.6, "TEXTO",
              negrita=True)  # fmt: skip
    yy = tabla_elementos(lam, 14, 110)
    _caja_texto(lam, (14, yy - 3), [
        "Zona roja: el marco y las vigas al muro cruzan 0,33 m el bloque de la escalera",
        "(existente), que el plano estructural no dibuja. Definir con el ingeniero estructural",
        "antes de fabricar.",
    ], "ROJO", h=1.3)  # fmt: skip
    cerrar(lam, ["La estructura es del plano 1038 (ingeniería estructural); aquí solo se ubican "
                 "los módulos y rieles.", *SUPUESTOS])  # fmt: skip

    # --- 5 -------------------------------------------------------------------------------
    lam = nueva(5, "DET", "Vista 3D, tramos y detalle de fijación")
    titulo(lam, "VISTA 3D Y DETALLES")
    _titulo_vista(lam, 14, 248, 1, "Vista 3D de la terraza (desde el oeste)")
    vista_aerea(lam, (14, 79, 256, 160))
    _titulo_vista(lam, 280, 248, 2, "Tramos de las rutas")
    lam.texto((280, 241), "DC: caja de paso → inversor", 1.4, "TEXTO", negrita=True)
    tabla_tramos(lam, 280, 239, [(f"DC-{i + 1}", t, v) for i, (t, v) in enumerate(
        zip(DESC_DC, _largos(rt["dc"]), strict=True))], "TOTAL CORAZA DC")  # fmt: skip
    lam.texto((280, 210), "AC: tablero FV → punto de conexión", 1.4, "TEXTO", negrita=True)
    la = _largos(rt["ac"])
    tr = [(f"AC-{i + 1}", t, v) for i, (t, v) in enumerate(zip(DESC_AC, la, strict=True))]
    tr.append((f"AC-{len(tr) + 1}", "Dentro del buitrón (2 pisos) y hasta el P.C.", L_AC - sum(la)))
    tabla_tramos(lam, 280, 208, tr, "TOTAL ACOMETIDA AC")
    _titulo_vista(lam, 280, 170, 3, "Fijación del riel y los módulos en la pérgola", "ESC 1:5")
    detalle_fijacion(lam, 322, 84)
    cerrar(lam, ["Rieles perpendiculares a las vigas: cada uno apoya en las 6 longitudinales.",
                 *SUPUESTOS])  # fmt: skip

    # --- 6 -------------------------------------------------------------------------------
    lam = nueva(6, "OBR", "Vistas de obra con medidas")
    titulo(lam, "VISTAS DE OBRA")
    vistas_obra(lam)
    cerrar(lam, SUPUESTOS)
    return out


def _recorta(lam, i0: int, m: Marco, c) -> None:
    """Recorta a la ventana c lo dibujado desde la primitiva i0 (rellenos y líneas)."""
    (ax, ay), (bx, by) = m((c[0], c[2])), m((c[1], c[3]))
    v = box(ax, ay, bx, by)
    nuevas = []
    for pr in lam.primitivas[i0:]:
        if pr["t"] == "texto":
            if v.contains(box(*pr["p"], *pr["p"])) or (
                ax < pr["p"][0] < bx and ay < pr["p"][1] < by
            ):
                nuevas.append(pr)
            continue
        if pr["t"] != "polilinea":
            nuevas.append(pr)
            continue
        g = Polygon(pr["pts"]) if pr["cerrada"] and len(pr["pts"]) > 2 else LineString(pr["pts"])
        r = g.intersection(v)
        for q in getattr(r, "geoms", [r]):
            if q.is_empty or q.geom_type == "Point":
                continue
            pts = list(q.exterior.coords)[:-1] if q.geom_type == "Polygon" else list(q.coords)
            nuevas.append({**pr, "pts": pts})
    lam.primitivas[i0:] = nuevas


def _planta_recortada(lam, m, c) -> None:
    i0 = len(lam.primitivas)
    _planta(lam, m)
    _recorta(lam, i0, m, c)
    reservar(lam, [m((x, y)) for x in COL_X for y in COL_Y], 1.5)


def planta_estructura_recortada(lam, m) -> None:
    i0 = len(lam.primitivas)
    planta_estructura(lam, m)
    _recorta(lam, i0, m, (-2700, 8500, -900, 8300))


# ------------------------------------------------------------------------- escena del render
def escena() -> dict[str, Any]:
    """Geometría para Blender (mm, marco local): la misma de los planos."""

    def anillo(g):  # sin las astillas que deja la esquina oblicua
        g = max(getattr(g, "geoms", [g]), key=lambda k: k.area)
        return list(g.exterior.coords)[:-1]

    borde = LineString(TERRAZA)
    pretil = borde.buffer(E_PRETIL, cap_style=2, join_style=2).difference(Polygon(TERRAZA))
    tapa = borde.buffer(E_PRETIL + 30, cap_style=2, join_style=2).difference(
        Polygon(TERRAZA).buffer(-30, join_style=2))  # fmt: skip
    return {
        "pretil_planta": anillo(pretil),
        "tapa_planta": anillo(tapa),
        "vistas": VISTAS,
        "terraza": TERRAZA, "pretil": [H_PRETIL, E_PRETIL], "z_alta": Z_ALTA, "z_baja": Z_BAJA,
        "alta": ALTA, "bajas": [BAJA_SE, BAJA_NO], "bloque": [*BLOQUE[:3], Y_BLQ_3D],
        "murete": MURETE, "buitron": BUITRON,
        "columnas": [[x, y, 100.0 if (x, y) in PEDESTAL else 0.0, z_marco(x) - 250]
                     for x in COL_X for y in COL_Y],
        "vigas": [[*a, z_marco(a[0]), *b, z_marco(b[0]), an, al] for _m, a, b, an, al in vigas()],
        "modulos": [{**q, "e": E_M} for q in modulos()],
        "rieles": [[x, Y_M0 - 40, Y_M0 + FY + 40, z_marco(x)] for x in rieles_pergola()],
        "tablero": TABLERO, "inversor": INVERSOR, "bateria": BATERIA, "rutas": rutas(),
        "az_x": AZ_X,
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_riomar")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    p.add_argument("--escena", type=Path, help="solo escribe la escena para el render")
    args = p.parse_args(argv)
    if args.escena:
        args.escena.write_text(json.dumps(escena()), encoding="utf-8")
        print(args.escena)
        return 0
    d, dis = datos(), _disenador()
    print(a_pdf(laminas(d, args.fecha, dis), SALIDA / "PRO-ELE-RIOMAR-CTERRAZA-PLANOS.pdf"))
    u = laminas_casa(d, args.fecha, dis)
    print(a_pdf(u, SALIDA / f"{u[0].codigo}.pdf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
