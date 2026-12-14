"""Planos de la vivienda Alameda de Cañasgorda 21 (Cali): teja española, losa central de equipos.

Hojas: 1) localización, distribución de módulos, planta de fijación y materiales; 2) rutas DC y AC
en planta; 3) esquema 3D, equipos en la losa y detalle hasta el punto de conexión (P.C.) con el
autotransformador; 4) detalles: corte por un anclaje de la teja y rutas DC / AC ampliadas.

Geometría (usuario): captura de Google Maps con "Medir distancia" (73,81 m sobre la ruta medida
→ ≈ 0,115 m/px). Tipología similar a Portón de la Ribera: dos cubiertas de teja con una losa de
equipos entre ellas; las dos aguas caen hacia afuera (borde alto en la losa). Módulos sobre la
cubierta sur; equipos en la misma losa; la DC cruza por encima del muro oeste (el de la ventana)
y baja por la columna naranja (foto); la losa tiene dos niveles y la AC baja por el escalón entre
ellos, entra por un pase en la losa y llega al P.C., donde va el autotransformador (foto).
Supuestos marcados en `SUPUESTOS`.

Uso: python -m engine.planos.casas_alameda <excel> [--casa 21] [--fecha AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import box

from engine import validar
from engine.planos import cajetin
from engine.planos import casas_primavera as cp
from engine.planos.casas_porton import corte_teja
from engine.planos.casas_primavera import (
    ANCHO_MOD,
    INSUMOS,
    LARGO_MOD,
    NOTAS_RUTA,
    Marco,
    _caja_texto,
    _cota,
    _detalle_dc,
    _escala,
    _fusionar,
    _guia,
    _largos,
    _norte,
    _resumen,
    _titulo_vista,
    _vista,
    caja3d,
    caja_paso,
    detalle_ruta,
    materiales_obra,
    ruta_planta,
    tabla_materiales_compacta,
    tubo,
    tubo3d,
)
from engine.planos.distancias import distancias
from engine.planos.lamina import Lamina, a_pdf, reservar
from engine.planos.unifilar_casas import (
    SALIDA,
    _disenador,
    _f,
    _slug,
    codigo_plano,
    datos_cajetin,
    datos_casa,
)
from engine.simulacion import pvsyst

# ------------------------------------------------------------------------------- vivienda (mm)
# Marco de la vivienda: x al este (frente de 10 m, muros medianeros a los lados), y al norte (vía),
# origen al suroeste. Cubierta sur y = 0..Y_S (cae al sur), losa Y_S..Y_N, cubierta norte
# Y_N..Y_FIN (cae al norte). Medidas de la captura (≈ 0,115 m/px), rectificadas.
W = 10000.0
Y_S, Y_N, Y_FIN = 6900.0, 9400.0, 15000.0
INCL = 15.0  # teja (supuesto, como Portón)
TAN = math.tan(math.radians(INCL))
COS = math.cos(math.radians(INCL))
Z_LOSA = 5600.0  # losa de equipos (supuesto: dos pisos)
Z_ALTO = Z_LOSA + 2400  # borde alto de las dos cubiertas sobre la losa (foto: ≈ 2,4 m; supuesto)
Z_CIELO = 2400.0  # techo del 1° piso donde entra la AC (supuesto)
E_MURO = 150.0
COLUMNA = (0.0, 400.0, Y_N - 300, Y_N)  # columna naranja en la esquina noroeste de la losa (foto)
VENTANA = (Y_S + 700, Y_S + 1800, Z_LOSA + 1000, Z_LOSA + 2000)  # en el muro oeste (y0, y1, z)
# Losa de equipos en dos niveles (usuario): el nivel 1 (equipos) es más corto; el nivel 2, más
# bajo, se extiende más pero no llega al fondo (muro este). La AC baja por el escalón entre ellos.
L1, L2 = 3500.0, 8000.0  # fin del nivel 1 y del nivel 2 (supuestos)
Z_LOSA2 = Z_LOSA - 1900.0  # nivel 2 de la losa: casi 2 m más abajo que el nivel 1 (usuario)
# Módulos verticales sobre la cubierta sur, en hileras desde el borde alto (junto a la losa)
MARGEN = 250.0
RETIRO = 300.0  # del borde alto a la primera hilera
SEP = 20.0
H_MOD = 160.0  # cara superior del módulo sobre la teja (supuesto)
RIEL_DESDE_BORDE = LARGO_MOD / 4
PASO_ANCLAJE = 1200.0
# Equipos contra el muro sur de la losa (cara y = Y_S, mirando al norte). Fichas: inversor
# SUN2000-10K-LC0 425 × 376,5 × 150 mm; SmartGuard-63A-S0 485 × 150 × 355 mm (se dibuja de
# 485 × 355 de alto); baterías LUNA2000-7-E1 esquemáticas (sin ficha en la biblioteca).
Y_EQ = Y_S + 90  # eje de las tuberías sobre el muro sur
EQ = {
    "baterias": (500.0, 1100.0, Y_S, Y_S + 250, Z_LOSA, Z_LOSA + 900),
    "inversor": (587.5, 1012.5, Y_S, Y_S + 150, Z_LOSA + 1150, Z_LOSA + 1526.5),
    "tablero": (1500.0, 1985.0, Y_S, Y_S + 150, Z_LOSA + 1100, Z_LOSA + 1455),  # SmartGuard
}
X_DC = 230.0  # la DC baja junto a la columna y va al pie del muro oeste
X_BAT = 900.0  # coraza baterías → inversor
X_AC = 1900.0  # la AC baja del SmartGuard y va por el piso del nivel 1 hasta el escalón
X_PASE = L1 + 300  # pase en la losa del nivel 2, junto al escalón
# P.C. en el 1° piso (interior), con el autotransformador al lado (supuesto)
PC = (L1 + 900, Y_S)
Z_PC = (1300.0, 1900.0)
AUTO = (L1 + 1300, L1 + 1514, Y_S, Y_S + 110, 1200.0, 1660.0)  # Victron 460×214×110 (ficha)
SUPUESTOS = [
    "Cubierta según Maps (≈ 0,115 m/px por la medición de 73,81 m): frente 10 m, cubierta sur "
    "6,9 m, losa 2,5 m, cubierta norte 5,6 m; teja a 15° con el borde alto en la losa; losa a "
    "5,6 m (nivel 1) y 3,7 m (nivel 2, ≈ 1,9 m más abajo) y borde de la teja 2,4 m sobre la "
    "losa; verificar en obra.",
    "Anclajes en L para teja, riel y tornillería según el fabricante; retirar y reponer la teja "
    "en cada anclaje y sellar la perforación.",
]


def z_sur(y: float) -> float:
    """Cota de la teja de la cubierta sur (borde alto en y = Y_S, cae al sur)."""
    return Z_ALTO - (Y_S - y) * TAN


def z_norte(y: float) -> float:
    return Z_ALTO - (y - Y_N) * TAN


def hileras(n: int) -> list[dict[str, Any]]:
    """Hileras de módulos verticales desde el borde alto de la cubierta sur, pegadas al oeste
    (lado de los equipos), con columnas alineadas."""
    prof = LARGO_MOD * COS
    cabe = math.floor((W - 2 * MARGEN + SEP) / (ANCHO_MOD + SEP))
    out, resto, yb = [], n, Y_S - RETIRO
    n_h = math.ceil(n / cabe)
    por = math.ceil(n / n_h)
    while resto > 0:
        k = min(por, resto)
        ya = yb - prof
        if ya < MARGEN:
            raise ValueError(f"no caben {n} módulos en la cubierta sur")
        out.append({"n": k, "x0": MARGEN, "ya": ya, "yb": yb,
                    "largo": k * ANCHO_MOD + (k - 1) * SEP})  # fmt: skip
        resto -= k
        yb = ya - SEP
    return out


def modulos(filas) -> list[tuple[float, float, float, float]]:
    paso = ANCHO_MOD + SEP
    return [(f["x0"] + i * paso, f["ya"], f["x0"] + i * paso + ANCHO_MOD, f["yb"])
            for f in filas for i in range(f["n"])]  # fmt: skip


def anclajes(f) -> list[float]:
    a, b = f["x0"] + 200, f["x0"] + f["largo"] - 200
    k = max(1, math.ceil((b - a) / PASO_ANCLAJE))
    return [a + (b - a) * i / k for i in range(k + 1)]


def rutas(filas):
    """Rutas 3D (mm) y longitudes (m). DC de la hilera alta al oeste, por encima del muro oeste,
    baja por la columna y al pie de los muros hasta el inversor; AC del SmartGuard por el piso de
    la losa hasta el escalón, baja al nivel 2, pase en la losa y por el interior al techo del 1°
    piso hasta el autotransformador junto al P.C."""
    f = filas[0]
    xm = f["x0"] + ANCHO_MOD / 2
    yc = Y_S - 150  # caja de paso entre el borde alto del módulo y la losa
    inv = EQ["inversor"]
    x_in = inv[0] + 112.5
    dc = _fusionar([
        (xm, yc, z_sur(yc) + 80), (X_DC, yc, z_sur(yc) + 80),  # por la teja al oeste
        (X_DC, yc, Z_ALTO + 150), (E_MURO / 2, yc, Z_ALTO + 150),  # sube al muro oeste
        (E_MURO / 2, COLUMNA[2] - 60, Z_ALTO + 150),  # por la corona del muro oeste
        (X_DC, COLUMNA[2] - 60, Z_ALTO + 150), (X_DC, COLUMNA[2] - 60, Z_LOSA + 150),  # columna
        (X_DC, Y_EQ, Z_LOSA + 150),  # al pie del muro oeste hasta el muro sur
        (EQ["baterias"][0] - 50, Y_EQ, Z_LOSA + 150),  # al pie del muro sur
        (EQ["baterias"][0] - 50, Y_EQ, Z_LOSA + 1020), (x_in, Y_EQ, Z_LOSA + 1020),
        (x_in, Y_EQ, inv[4]),  # entra por debajo al inversor
    ])  # fmt: skip
    tab = EQ["tablero"]
    xa = AUTO[0] + 107
    ac = _fusionar([
        (X_AC, Y_EQ, tab[4]), (X_AC, Y_EQ, Z_LOSA + 150),  # baja del SmartGuard al piso
        (L1 + 90, Y_EQ, Z_LOSA + 150),  # por el piso del nivel 1 hasta el escalón
        (L1 + 90, Y_EQ, Z_LOSA2 + 150),  # baja por el escalón al nivel 2
        (X_PASE, Y_EQ, Z_LOSA2 + 150),  # sobre el piso del nivel 2
        (X_PASE, Y_EQ, Z_CIELO),  # pase en la losa y baja por el interior al 1° piso
        (xa, Y_EQ, Z_CIELO), (xa, Y_EQ, AUTO[5]),  # bajo el techo hasta el autotransformador
    ])  # fmt: skip
    enlace = [(inv[1], Y_EQ, Z_LOSA + 1300), (tab[0], Y_EQ, Z_LOSA + 1300)]
    desc_dc = [
        "Caja de paso del arreglo, por la teja hacia el oeste",
        "Sube al muro oeste",
        "Sobre el muro oeste",
        "Por la corona del muro oeste hasta la columna",
        "Hacia la cara de la columna",
        "Baja por la columna a la losa",
        "Al pie del muro oeste hasta el muro sur",
        "Al pie del muro sur hasta las baterías",
        "Sube junto a las baterías",
        "Bajo el inversor",
        "Entra por debajo al inversor",
    ]
    desc_ac = [
        "Baja del SmartGuard al piso del nivel 1",
        "Por el piso del nivel 1 hasta el escalón",
        "Baja por el escalón al nivel 2",
        "Sobre el piso del nivel 2 hasta el pase",
        "Pase en la losa y baja por el interior al 1° piso",
        "Bajo el techo del 1° piso hasta el autotransformador",
        "Baja al autotransformador (junto al P.C.)",
    ]
    if len(desc_dc) != len(dc) - 1:
        desc_dc = [f"Tramo {i}" for i in range(1, len(dc))]
    if len(desc_ac) != len(ac) - 1:
        desc_ac = [f"Tramo {i}" for i in range(1, len(ac))]
    n_anc = sum(2 * len(anclajes(f_)) for f_ in filas)
    riel = sum(2 * (f_["largo"] + 120) / 1000 for f_ in filas)
    mid = sum(2 * (f_["n"] - 1) for f_ in filas)
    L = {
        "dc_total": sum(_largos(dc)),
        "ac_total": sum(_largos(ac)) + sum(_largos(enlace)),
        "dc_vertical": (Z_ALTO - Z_LOSA) / 1000,
        "curvas_ac": len(ac) - 2,
        "ubic_bat": "En la losa, contra el muro sur",
        "obs_ac": "Losa (dos niveles), pase e interior hasta el P.C.",
        "estructura": {"fila_m": sum(f_["largo"] for f_ in filas) / 1000},
        "filas_estructura": [
            ("ESTRUCTURA RIEL", "Riel de aluminio para módulos", "m", math.ceil(riel),
             "2 rieles por hilera"),
            ("", "Anclaje en L para teja española (varilla roscada)", "und", n_anc,
             f"c/ ≤ {PASO_ANCLAJE / 1000:.1f} m por riel"),
            ("", "Mid clamp (con grounding)", "und", mid, ""),
            ("", "End clamp (con grounding)", "und", 4 * len(filas), ""),
            ("", "Grounding lug para estructura", "und", 2, ""),
            ("", "Sellante / cinta butílica para la teja", "und", 2, "Perforaciones"),
        ],
    }  # fmt: skip
    return dc, ac, enlace, desc_dc, desc_ac, L


# ------------------------------------------------------------------------------- planta
def _planta(lam, m: Marco, filas, rotulos=True) -> None:
    def rect(x0, x1, y0, y1, capa, rel, trazo="continuo"):
        lam.polilinea([m(q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], capa,
                      cerrada=True, relleno=rel, trazo=trazo)  # fmt: skip

    rect(0, W, 0, Y_S, "CUBIERTA", "#ead7c8")  # cubierta sur (teja)
    rect(0, L1, Y_S, Y_N, "CUBIERTA", "#9e9e9e")  # losa nivel 1 (equipos)
    rect(L1, L2, Y_S, Y_N, "CUBIERTA", "#cfcfcf")  # losa nivel 2 (más baja)
    rect(L2, W, Y_S, Y_N, "CUBIERTA", "#f1ece3")  # cierre hasta el muro este (supuesto)
    rect(0, W, Y_N, Y_FIN, "CUBIERTA", "#ead7c8")  # cubierta norte
    rect(0, E_MURO, Y_S, Y_N, "CUBIERTA", "#f1ece3")  # muro oeste (ventana)
    rect(*COLUMNA, "CUBIERTA", "#d9824f")
    for k, col in (("baterias", "#f0c9f0"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a")):
        x0, x1, y0, y1, *_ = EQ[k]
        rect(x0, x1, y0, y1, "EQUIPO", col)
    for i, (x0, y0, x1, y1) in enumerate(modulos(filas), 1):
        rect(x0, x1, y0, y1, "MODULO", "#b4e8b0")
        if rotulos:
            c = m(((x0 + x1) / 2, (y0 + y1) / 2))
            lam.texto((c[0], c[1] + 0.6), f"1.1.1.{i}", 1.1, "TEXTO", "centro", negrita=True)
            lam.texto((c[0], c[1] - 1.4), "595 Wp", 0.9, "TEXTO", "centro")
    x0a, _x1a, ya, yb, *_ = AUTO
    rect(x0a, AUTO[1], ya, yb, "EQUIPO", "#fff2cc")
    lam.circulo(m(PC), 1.2, "ROJO", relleno="#c00000")
    if rotulos:
        for yy in (Y_S * 0.3, Y_S * 0.05 + 200):
            lam.texto(m((W - 700, yy)), "↓", 1.4, "NOTA", "centro")  # cae al sur
        lam.texto(m((W - 700, Y_FIN - 800)), "↑", 1.4, "NOTA", "centro")  # cae al norte
        lam.texto(m(((L1 + L2) / 2, (Y_S + Y_N) / 2 + 300)), "LOSA NIVEL 2 (más baja)", 1.2,
                  "NOTA", "centro", negrita=True)  # fmt: skip
        lam.texto(m((L1 / 2 + 600, Y_N - 500)), "NIVEL 1 (equipos)", 1.0, "NOTA", "centro",
                  negrita=True)  # fmt: skip
        lam.texto(m((W / 2, -700)), "FACHADA POSTERIOR (SUR)", 1.4, "NOTA", "centro")
        lam.texto(m((W / 2, Y_FIN + 500)), "FACHADA PRINCIPAL (VÍA) · NORTE", 1.4, "NOTA", "centro")
        lam.texto(m(((L1 + L2) / 2, (Y_S + Y_N) / 2 - 500)), "borde alto de las dos cubiertas",
                  0.95, "NOTA", "centro")  # fmt: skip


def planta_fijacion(lam, x, y, filas) -> None:
    """Planta de fijación en verdadera magnitud (borde alto arriba), ESC 1:100."""
    k = 1 / 100
    yy = y + sum(LARGO_MOD + SEP for _ in filas) * k
    for fi, f in enumerate(filas):
        ytop = yy - fi * (LARGO_MOD + SEP) * k
        for i in range(f["n"]):
            x0 = x + i * (ANCHO_MOD + SEP) * k
            lam.rect(x0, ytop - LARGO_MOD * k, ANCHO_MOD * k, LARGO_MOD * k, "MODULO",
                     relleno="#b4e8b0")  # fmt: skip
        for dr in (RIEL_DESDE_BORDE, LARGO_MOD - RIEL_DESDE_BORDE):
            yr = ytop - dr * k
            lam.rect(x - 0.6, yr - 0.3, (f["largo"] + 120) * k, 0.6, "ESTRUCTURA",
                     relleno="#8b5e3c")  # fmt: skip
            for xa in anclajes(f):
                lam.circulo((x + (xa - f["x0"]) * k, yr), 0.45, "ESTRUCTURA", relleno="#ffffff")
    f = filas[0]
    _cota(lam, (x, yy), (x + f["largo"] * k, yy), f"{f['largo']:.0f}", off=3, h=1.1)
    xr = x + f["largo"] * k
    _cota(lam, (xr, yy - LARGO_MOD * k), (xr, yy), f"{LARGO_MOD:.0f}", off=-3, h=1.1)
    lam.texto((xr + 6, yy + 1), "borde alto (losa)", 1.0, "NOTA")
    lam.texto((xr + 6, yy - 5), f"↓ pendiente {INCL:.0f}° (al sur)", 1.0, "NOTA")
    lam.texto((x, y - 4), "Módulos verticales; 2 rieles por hilera (marrón) a 1/4 del largo; "
              "anclajes en L (círculos).", 1.05, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- 3D
def _escena(lam, P, prof, filas, dc, ac, enlace, f=1.0) -> None:
    lam.polilinea([P(-1500, -1500, 0), P(W + 1500, -1500, 0), P(W + 1500, Y_FIN + 1500, 0),
                   P(-1500, Y_FIN + 1500, 0)], "NOTA", cerrada=True, relleno="#e2e8da")  # fmt: skip
    caras: list = []

    def cara(pts3, rel, capa="CUBIERTA"):
        c = [sum(q[i] for q in pts3) / len(pts3) for i in range(3)]
        caras.append((prof(*c), [P(*q) for q in pts3], capa, rel))

    # Cubierta sur: muro este (trapecio), muro norte sobre la losa y teja
    cara([(W, 0, 0), (W, Y_S, 0), (W, Y_S, Z_ALTO), (W, 0, z_sur(0))], "#efece5")
    cara([(0, Y_S, Z_LOSA), (L1, Y_S, Z_LOSA), (L1, Y_S, Z_LOSA2), (L2, Y_S, Z_LOSA2),
          (L2, Y_S, Z_ALTO), (0, Y_S, Z_ALTO)], "#f1ece3")  # fmt: skip
    cara([(0, 0, z_sur(0)), (W, 0, z_sur(0)), (W, Y_S, Z_ALTO), (0, Y_S, Z_ALTO)], "#c9653f")
    # Volumen bajo la losa y la losa
    cara([(W, Y_S, 0), (W, Y_N, 0), (W, Y_N, Z_LOSA2), (W, Y_S, Z_LOSA2)], "#efece5")
    cara([(0, Y_S, Z_LOSA), (L1, Y_S, Z_LOSA), (L1, Y_N, Z_LOSA), (0, Y_N, Z_LOSA)], "#3c3c3c")
    cara([(L1, Y_S, Z_LOSA2), (L1, Y_N, Z_LOSA2), (L1, Y_N, Z_LOSA), (L1, Y_S, Z_LOSA)],
         "#e9e5dc")  # escalón entre niveles  # fmt: skip
    cara([(L1, Y_S, Z_LOSA2), (L2, Y_S, Z_LOSA2), (L2, Y_N, Z_LOSA2), (L1, Y_N, Z_LOSA2)],
         "#5a5a5a")  # nivel 2  # fmt: skip
    # Muro oeste con ventana y columna naranja
    cara([(E_MURO, Y_S, Z_LOSA), (E_MURO, Y_N, Z_LOSA), (E_MURO, Y_N, Z_ALTO),
          (E_MURO, Y_S, Z_ALTO)], "#f4f4f4")  # fmt: skip
    for _p, pts, capa, rel in sorted(caras, key=lambda c: -c[0]):
        lam.polilinea(pts, capa, cerrada=True, relleno=rel)
    v0, v1, w0, w1 = VENTANA
    lam.polilinea([P(E_MURO + 2, v0, w0), P(E_MURO + 2, v1, w0), P(E_MURO + 2, v1, w1),
                   P(E_MURO + 2, v0, w1)], "NOTA", cerrada=True, relleno="#cfe0ea")  # fmt: skip
    caja3d(lam, P, (COLUMNA[0], COLUMNA[1], COLUMNA[2], COLUMNA[3], Z_LOSA, Z_ALTO + 300),
           "#d9824f", "CUBIERTA")  # fmt: skip
    # Módulos sobre la teja (coplanares) con sus rieles
    for x0, y0, x1, y1 in modulos(filas):
        za, zb = z_sur(y0) + H_MOD, z_sur(y1) + H_MOD
        lam.polilinea([P(x0, y0, za), P(x1, y0, za), P(x1, y1, zb), P(x0, y1, zb)], "MODULO",
                      cerrada=True, relleno="#2f4f7f")  # fmt: skip
        lam.linea(P((x0 + x1) / 2, y0, za + 1), P((x0 + x1) / 2, y1, zb + 1), "SOMBRA")
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO")):  # fmt: skip
        caja3d(lam, P, EQ[key], col, capa)
    tubo3d(lam, P, dc, 1.5 * f, "#e74c3c", "DC", abrazadera_mm=1500)
    i_in = next(i for i, q in enumerate(ac) if abs(q[2] - Z_CIELO) < 1)
    tubo3d(lam, P, ac[:i_in], 1.8 * f, "#2e86de", "AC", abrazadera_mm=1500)
    lam.polilinea([P(*q) for q in ac[i_in - 1 :]], "AC", trazo="discontinuo")  # dentro de la casa
    tubo3d(lam, P, enlace, 1.4 * f, "#2e86de", "AC")
    xc, yc, zc = dc[0]
    caja3d(lam, P, (xc - 60, xc + 60, yc - 60, yc + 60, zc - 60, zc + 60), "#f4f4f4", "EQUIPO")
    # Volumen norte en alambre (para ver la losa): aristas y cubierta
    for xx, yy in ((W, Y_FIN), (W, Y_N), (0, Y_FIN)):
        lam.linea(P(xx, yy, 0), P(xx, yy, z_norte(yy)), "CUBIERTA", "discontinuo")
    lam.polilinea([P(W, Y_N, 0), P(W, Y_FIN, 0), P(0, Y_FIN, 0)], "CUBIERTA", trazo="discontinuo")
    lam.polilinea([P(0, Y_N, Z_ALTO), P(W, Y_N, Z_ALTO), P(W, Y_FIN, z_norte(Y_FIN)),
                   P(0, Y_FIN, z_norte(Y_FIN))], "CUBIERTA", cerrada=True,
                  trazo="discontinuo")  # fmt: skip
    # Cierre de la losa hacia el muro este (en alambre)
    lam.polilinea([P(L2, Y_S, Z_LOSA2), P(L2, Y_S, Z_ALTO), P(W, Y_S, Z_ALTO), P(W, Y_N, Z_ALTO),
                   P(L2, Y_N, Z_ALTO), P(L2, Y_N, Z_LOSA2)], "CUBIERTA",
                  trazo="discontinuo")  # fmt: skip
    lam.linea(P(L2, Y_S, Z_ALTO), P(L2, Y_N, Z_ALTO), "CUBIERTA", "discontinuo")
    # P.C. y autotransformador (punteado: dentro de la casa)
    for bx in ((PC[0] - 250, PC[0] + 250, PC[1], PC[1] + 40, *Z_PC), AUTO):
        x0, x1, y0, y1, z0, z1 = bx
        lam.polilinea([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)], "EQUIPO",
                      cerrada=True, trazo="discontinuo")  # fmt: skip


def isometrico(lam, area, filas, dc, ac, enlace) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (-1500, W + 1500) for y in (-1500, Y_FIN + 1500)
           for z in (0, Z_ALTO + 600)]  # fmt: skip
    cp.VISTA["desde"] = "NE"
    P, prof, _k = _vista((x0 + 3, y0 + 3, w - 6, h - 6), esq, desde="NE")
    _escena(lam, P, prof, filas, dc, ac, enlace)
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    mods = modulos(filas)
    xm, ym = (mods[-1][0] + mods[-1][2]) / 2, (mods[-1][1] + mods[-1][3]) / 2
    rot = [
        (P(xm, ym, z_sur(ym) + H_MOD), "Módulos sobre la cubierta sur (teja)", -1),
        (P(*dc[0]), "Caja de paso, salida string S1.1.1", 1),
        (P(E_MURO / 2, (Y_S + Y_N) / 2, Z_ALTO + 150), 'DC: coraza 1" sobre el muro oeste', 1),
        (P(X_DC, COLUMNA[2] - 60, (Z_LOSA + Z_ALTO) / 2), "DC baja por la columna", 1),
        (P((inv[0] + inv[1]) / 2, inv[3], (inv[4] + inv[5]) / 2), "Inversor", 1),
        (P((bat[0] + bat[1]) / 2, bat[3], (bat[4] + bat[5]) / 2), "Baterías", 1),
        (P((tab[0] + tab[1]) / 2, tab[3], (tab[4] + tab[5]) / 2), "SmartGuard", 1),
        (P(L1 + 90, Y_EQ, (Z_LOSA + Z_LOSA2) / 2), "AC: IMC baja por el escalón al nivel 2", -1),
        (P(X_PASE, Y_EQ, Z_LOSA2), "Pase en la losa del nivel 2", -1),
        (P(AUTO[0], AUTO[3], AUTO[5]), "Autotransformador junto al P.C. (interior)", -1),
    ]
    for lado, xcol in ((-1, x0 + 46), (1, x0 + w - 56)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), f"Vista desde el noreste. Teja a {INCL:.0f}°; losa a 5,6 m "
              "y 3,7 m (supuesto); cubierta norte en alambre. Punteado: dentro de la casa. "
              "Sin escala.",
              1.3, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_equipos(lam, x, y, d, L) -> None:
    """Alzado del muro sur de la losa visto desde el norte (oeste a la derecha), ESC 1:40."""
    b = d["bat"]
    k = 1 / 40
    xa, xb = 0.0, 3000.0  # tramo del muro dibujado (desde el muro oeste)

    def px(xm, zm):
        return (x + (xb - xm) * k, y + (zm - Z_LOSA) * k)

    q0, q1 = px(xb, Z_LOSA), px(xa, Z_ALTO)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#f1ece3")
    c0, c1 = px(E_MURO, Z_LOSA), px(0, Z_ALTO + 300)  # muro oeste (en corte) a la derecha
    lam.rect(c0[0], c0[1], c1[0] - c0[0], c1[1] - c0[1], "CUBIERTA", relleno="#d9d4cb")
    W_ = (xb - xa) * k
    lam.rect(x - 2, y - 1.2, W_ + 4, 1.2, "CUBIERTA", relleno="#3c3c3c")
    lam.texto((x + W_ / 2, y + (Z_ALTO - Z_LOSA) * k + 2.5), "MURO SUR DE LA LOSA (BAJO LA "
              "CUBIERTA SUR)", 1.3, "NOTA", "centro")  # fmt: skip
    lam.texto((x + 1, y - 3.4), "Piso de la losa (≈ 5,6 m)", 1.1, "NOTA")
    lam.texto((x + W_ - 1, y + (Z_ALTO - Z_LOSA) * k + 0.8), "muro oeste", 1.0, "NOTA", "der")

    def r(bx, col, capa, t1, t2=""):
        x0, x1, _, _, z0, z1 = bx
        p0, p1 = px(x1, z0), px(x0, z1)
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        lam.texto((cx, cy + (0.9 if t2 else 0)), t1, 1.1, "TEXTO", "centro", negrita=True)
        if t2:
            lam.texto((cx, cy - 1.4), t2, 0.85, "TEXTO", "centro")

    r(EQ["baterias"], "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód.")
    r(EQ["inversor"], "#e9eef3", "AC", "INV.")
    r(EQ["tablero"], "#e6e6e6", "EQUIPO", "SG")
    inv, bat, tab = EQ["inversor"], EQ["baterias"], EQ["tablero"]
    x_in = inv[0] + 112.5
    xb_ = bat[0] - 50
    tubo(lam, [px(X_DC, Z_LOSA + 150), px(xb_, Z_LOSA + 150), px(xb_, Z_LOSA + 1020),
               px(x_in, Z_LOSA + 1020), px(x_in, inv[4])], 1.1, "DC", "#f6c9c4",
         abrazaderas=6)  # fmt: skip
    tubo(lam, [px(X_BAT, bat[5]), px(X_BAT, inv[4])], 0.9, "DC", "#f6c9c4")
    tubo(lam, [px(X_BAT + 80, bat[5]), px(X_BAT + 80, inv[4])], 0.7, "COMUNIC", "#c7eef2")
    tubo(lam, [px(inv[1], Z_LOSA + 1300), px(tab[0], Z_LOSA + 1300)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(X_AC, tab[4]), px(X_AC, Z_LOSA + 150)], 1.5, "AC", "#cfe0f5")
    _caja_texto(lam, (x + W_ + 3, y + 30), ['DC: coraza 1" que baja por la', "columna y va al pie "
                "del muro oeste", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05)  # fmt: skip
    _guia(lam, px(X_DC + 300, Z_LOSA + 150), (x + W_ + 3, y + 27))
    _caja_texto(lam, (x - 3, y + 26), ['AC: IMC baja del SmartGuard', "y va por el piso hasta el",
                "escalón al nivel 2 (este)"], h=1.05, alinear="der")  # fmt: skip
    _guia(lam, px(X_AC, Z_LOSA + 600), (x - 3, y + 23))
    _caja_texto(lam, (x - 3, y + 50), ["Enlace inversor ↔ SmartGuard", "(EPS / red, guía Huawei)"],
                h=1.05, alinear="der")  # fmt: skip
    _guia(lam, px((inv[1] + tab[0]) / 2, Z_LOSA + 1300), (x - 3, y + 47))
    _caja_texto(lam, (x + W_ + 3, y + 12), [f"Baterías {b['texto']} (esquemáticas)",
                'Coraza 1" batería · ¾" comunicaciones', f"Inversor {d['inversor_modelo']}"],
                h=1.05)  # fmt: skip
    _guia(lam, px(X_BAT, Z_LOSA + 1050), (x + W_ + 3, y + 9))


def detalle_punto_conexion(lam, x, y) -> None:
    """Corte a lo largo de la losa (oeste a la izquierda): nivel 1, escalón al nivel 2, pase en la
    losa, bajada interior al techo del 1° piso, autotransformador y P.C. ESC 1:75."""
    k = 1 / 75
    x0m, x1m = L1 - 1500, L1 + 2600  # tramo dibujado

    def px(xx, zz):
        return (x + (xx - x0m) * k, y + zz * k)

    def rect(xa, za, xb, zb, capa, rel):
        a, b = px(xa, za), px(xb, zb)
        lam.rect(min(a[0], b[0]), min(a[1], b[1]), abs(b[0] - a[0]), abs(b[1] - a[1]), capa,
                 relleno=rel)  # fmt: skip

    rect(x0m, Z_LOSA - 200, L1, Z_LOSA, "CUBIERTA", "#3c3c3c")  # nivel 1
    rect(L1, Z_LOSA2 - 200, x1m, Z_LOSA2, "CUBIERTA", "#5a5a5a")  # nivel 2
    rect(L1 - 150, Z_LOSA2 - 200, L1, Z_LOSA, "CUBIERTA", "#d9d4cb")  # escalón
    rect(x0m, Z_CIELO + 200, x1m, Z_CIELO + 400, "CUBIERTA", "#cfcfcf")  # losa del 1° piso
    lam.rect(px(x0m, 0)[0], y - 1.2, (x1m - x0m) * k, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto(px(x0m + 100, Z_LOSA + 150), "Losa nivel 1 (equipos)", 1.1, "NOTA")
    lam.texto(px(L1 + 1000, Z_LOSA2 + 150), "Losa nivel 2", 1.1, "NOTA")
    lam.texto(px(x0m + 100, Z_CIELO + 600), "2° piso (interior)", 1.0, "NOTA")
    lam.texto(px(x0m + 100, 300), "1° PISO (INTERIOR)", 1.1, "NOTA")
    xa = AUTO[0] + 107
    pts = [px(L1 - 900, Z_LOSA + 150), px(L1 + 90, Z_LOSA + 150), px(L1 + 90, Z_LOSA2 + 150),
           px(X_PASE, Z_LOSA2 + 150), px(X_PASE, Z_CIELO), px(xa, Z_CIELO),
           px(xa, AUTO[5])]  # fmt: skip
    tubo(lam, pts, 1.5, "AC", "#cfe0f5", abrazaderas=8)
    caja_paso(lam, px(X_PASE, Z_LOSA2 + 150), 2.2)
    rect(AUTO[0], AUTO[4], AUTO[1], AUTO[5], "EQUIPO", "#fff2cc")
    lam.texto(px(xa, (AUTO[4] + AUTO[5]) / 2), "AT", 1.1, "TEXTO", "centro", negrita=True)
    rect(PC[0] - 250, Z_PC[0], PC[0] + 250, Z_PC[1], "EQUIPO", "#ffffff")
    lam.texto(px(PC[0], (Z_PC[0] + Z_PC[1]) / 2), "P.C.", 1.1, "ROJO", "centro", negrita=True)
    tubo(lam, [px(AUTO[0], 1430), px(PC[0] + 250, 1430)], 1.0, "AC", "#cfe0f5")
    _caja_texto(lam, (px(x0m, 0)[0], y + (Z_LOSA - 700) * k), ["Baja por el escalón al",
                "nivel 2 (IMC con abrazaderas)"], h=1.05)  # fmt: skip
    _guia(lam, px(L1 + 90, (Z_LOSA + Z_LOSA2) / 2), (px(x0m, 0)[0] + 22, y + (Z_LOSA - 900) * k))
    _caja_texto(lam, (px(X_PASE + 300, 0)[0], y + (Z_LOSA2 - 500) * k), ["Caja de paso y pase",
                "sellado en la losa;", "baja por el interior", "(ducto o muro)"],
                h=1.05)  # fmt: skip
    _caja_texto(lam, (px(x0m, 0)[0], y + (Z_CIELO - 400) * k), ["Bajo el techo del 1° piso",
                "hasta el autotransformador", "Victron 120/240 V 50 A (IP21)", "junto al P.C."],
                h=1.05)  # fmt: skip
    lam.texto((px(x0m, 0)[0], y - 4), "Niveles de la losa, bajada interior y ubicación del P.C.: "
              "verificar en obra.", 1.0, "ROJO")  # fmt: skip


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    filas = hileras(d["modulos"])
    dc, ac, enlace, desc_dc, desc_ac, L = rutas(filas)
    obra = distancias(d["proyecto"], str(d["casa"]))  # DC / AC lineales de obra (usuario)
    if obra:
        L["dc_total"], L["ac_total"] = obra
    conj = json.loads((INSUMOS / "alameda.json").read_text(encoding="utf-8"))
    titulo = f"CASA {d['casa']} - ALAMEDA DE CAÑASGORDA"
    orient = f"Sur (180°), coplanar {INCL:.0f}° (teja)"
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp) y un inversor "
        f"{d['inversor_modelo']}.",
        f"Módulos verticales sobre la teja de la cubierta sur "
        f"({' + '.join(str(f['n']) for f in filas)}), mirando al sur a {INCL:.0f}°, sobre riel "
        "completo con anclajes en L.",
        "Huawei bifásico: SmartGuard-63A-S0 en la losa y autotransformador junto al P.C. "
        "(interior), según el unifilar.",
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 4
    todo = box(-1000, -1500, W + 1000, Y_FIN + 1200)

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
    lam.texto((22, 239.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f} · Cali", 1.4, "NOTA")
    mats = [r_ for r_ in materiales_obra(d, L) if "Gabinete IP" not in r_[1]]  # AT en interior
    _resumen(lam, 14, 234, d, modulos(filas), ancho=96, orientacion=orient,
             estructura="Riel completo sobre teja")  # fmt: skip
    m = Marco(todo, (112, 100, 140, 152), n_opciones=(100, 125, 150))
    _planta(lam, m, filas)
    _norte(lam, 246, 248)
    _escala(lam, 116, 100, m.n)
    _titulo_vista(lam, 116, 94, 2, "Distribución de módulos", f"ESC 1:{m.n}")
    planta_fijacion(lam, 18, 90, filas)
    _titulo_vista(lam, 14, 146, 3, "Planta de fijación con riel completo",
                  "ESC 1:100 (cotas en mm)")  # fmt: skip
    tabla_materiales_compacta(lam, 256, 250, mats)
    cerrar(lam, ["Materiales: cableado y canalización sobre la ruta 3D + 10 % de reserva."])

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = Marco(todo, (14, 66, 256, 182), n_opciones=(75, 100, 125))
    _planta(lam, m, filas)

    def en_planta(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    reservar(lam, [m(dc[0][:2]), m(PC)])
    ruta_planta(lam, m, en_planta(dc), "DC", "#f6c9c4", "DC-", pos=0.3)
    i_in = next(i for i, q in enumerate(ac) if abs(q[2] - Z_CIELO) < 1)
    ruta_planta(lam, m, en_planta(ac[:i_in]), "AC", "#cfe0f5", "AC-", pos=0.6)
    lam.polilinea([m(q[:2]) for q in ac[i_in - 1 :]], "AC", trazo="discontinuo")
    caja_paso(lam, m(dc[0][:2]), 2.4)
    lam.circulo(m((X_PASE, Y_EQ)), 1.6, "ROJO")
    lam.texto(m((X_PASE, Y_EQ)), "↓", 1.1, "ROJO", "centro", negrita=True)
    _norte(lam, 258, 248)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    sfx = " (lineal de obra)" if obra else ""
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" por la teja, la corona del muro oeste y la columna',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        "Al pie de los muros de la losa hasta el inversor",
        f"Longitud total DC: {L['dc_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 80), [
        "RUTA AC (azul)", "IMC por el piso del nivel 1, baja por el escalón al nivel 2",
        "Pase en la losa (↓), baja por el interior al techo del 1° piso y al P.C. (punteado)",
        "Alimentadores según el unifilar (Huawei bifásico, 6 AWG)",
        f"Longitud total AC: {L['ac_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, "Sobre el muro oeste y baja por la columna")
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 200, 186), filas, dc, ac, enlace)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    detalle_equipos(lam, 270, 170, d, L)
    _titulo_vista(lam, 222, 248, 2, "Equipos en la losa (muro sur)", "ESC 1:40")
    detalle_punto_conexion(lam, 262, 70)
    _titulo_vista(lam, 222, 152, 3, "Detalle hasta el punto de conexión", "ESC 1:75")
    cerrar(lam, ["Alimentadores AC en 6 AWG Cu según el unifilar (Huawei bifásico)."])

    # --- Hoja 4 ----------------------------------------------------------------------------
    lam = nueva(4, "DET", "Detalles de estructura sobre teja y rutas DC / AC")
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, "Corte por un anclaje", "ESC 1:5 (esquemático)")
    corte_teja(lam, 24, 170)

    def escena(lam_, P, prof, f):
        _escena(lam_, P, prof, filas, dc, ac, enlace, f)

    def vista(area, pts):
        return _vista(area, pts, desde="NE")

    _titulo_vista(lam, 16, 146, 2, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (14, 58, 196, 84), dc, desc_dc, "dc", vista, escena, NOTAS_RUTA["dc"][:5],
                 obra=obra and obra[0])  # fmt: skip
    _titulo_vista(lam, 214, 146, 3, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", vista, escena, [
        "C1 a C{nc}: {nc} curvas IMC de 90° (fabricadas).",
        "Uniones cada 3 m; abrazaderas cada 1,5 m",
        "y a 30 cm de cada curva y de cada caja.",
        "Pasamuro sellado al entrar al interior.",
        "Recorrido interior: verificar en obra.",
    ], obra=obra and obra[1])  # fmt: skip
    cerrar(lam, [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "No pisar la teja fuera de las cobijas; reponer las tejas rotas.",
    ])  # fmt: skip
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_alameda")
    p.add_argument("excel", type=Path)
    p.add_argument("--casa", default="21")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    casas = pvsyst.leer_casas(args.excel)
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan(casas, modulo)
    sel = [(c, f) for c, f in zip(casas, filas, strict=True)
           if "ALAMEDA" in _slug(c["proyecto"])
           and _slug(str(c["casa"])) == _slug(args.casa)]  # fmt: skip
    if not sel:
        print("Casa no encontrada en Alameda de Cañasgorda.")
        return 1
    d = datos_casa(*sel[0], bib)
    lams = laminas(d, args.fecha, _disenador())
    ruta = a_pdf(lams, SALIDA / f"PRO-ELE-ALAMEDA-C{_slug(args.casa)}-PLANOS.pdf")
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
