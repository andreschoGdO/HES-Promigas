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
# Marco de la vivienda: x al este (muros medianeros a los lados), y al norte (vía), origen al
# suroeste. De sur a norte: agua 2 (cae al sur) y = 0..Y_S, división (losa que separa las aguas)
# Y_S..Y_N y, al norte, el agua 1 (cae a la vía) Y_N..Y_FIN entre x = A_L y W. La losa de equipos es
# una franja lateral al oeste del agua 1 (x = 0..A_L), con dos niveles: el nivel 1 (equipos),
# junto a la división, y el nivel 2, casi 2 m más abajo, que se extiende hacia la vía sin llegar
# al fondo.
# Medidas de la captura (≈ 0,115 m/px) y de la segunda captura del usuario, rectificadas.
A_L = 1900.0  # ancho de la losa de equipos (lateral)
W = A_L + 10000.0
Y_S, Y_N, Y_FIN = 6900.0, 9400.0, 15000.0
INCL = 15.0  # teja (supuesto, como Portón)
TAN = math.tan(math.radians(INCL))
COS = math.cos(math.radians(INCL))
Z_ALTO = 8000.0  # borde alto de las aguas en la división (supuesto)
Z_LOSA = Z_ALTO - 2400  # nivel 1 de la losa de equipos (foto: muros ≈ 2,4 m; supuesto)
Z_LOSA2 = Z_LOSA - 1900.0  # nivel 2: casi 2 m más abajo (usuario)
Y_ESC = Y_N + 2300.0  # escalón entre el nivel 1 y el nivel 2 (supuesto)
Y_N2 = Y_N + 4300.0  # fin del nivel 2 (no llega al fondo; supuesto)
Z_CIELO = 2400.0  # techo del 1° piso donde va la AC (supuesto)
E_MURO = 150.0
COLUMNA = (0.0, 400.0, Y_N, Y_N + 300)  # columna naranja junto al muro de la ventana (foto)
VENTANA = (500.0, 1400.0, Z_LOSA + 1000, Z_LOSA + 2000)  # en el muro de la división (x0, x1, z)
# Módulos verticales sobre el agua 2, en hileras desde el borde alto (junto a la división)
MARGEN = 250.0
RETIRO = 300.0  # del borde alto a la primera hilera
SEP = 20.0
H_MOD = 160.0  # cara superior del módulo sobre la teja (supuesto)
RIEL_DESDE_BORDE = LARGO_MOD / 4
PASO_ANCLAJE = 1200.0
# Equipos en el nivel 1, contra el muro este de la losa (cara x = A_L, mirando al oeste). Fichas:
# inversor SUN2000-10K-LC0 425 × 376,5 × 150 mm; SmartGuard-63A-S0 485 × 150 × 355 mm (se dibuja
# de 485 × 355 de alto); baterías LUNA2000-7-E1 esquemáticas (sin ficha en la biblioteca).
X_EQ = A_L - 90  # eje de las tuberías sobre el muro de los equipos
EQ = {
    "baterias": (A_L - 250, A_L, Y_N + 400, Y_N + 1000, Z_LOSA, Z_LOSA + 900),
    "inversor": (A_L - 150, A_L, Y_N + 487.5, Y_N + 912.5, Z_LOSA + 1150, Z_LOSA + 1526.5),
    "tablero": (A_L - 150, A_L, Y_N + 1300, Y_N + 1785, Z_LOSA + 1100, Z_LOSA + 1455),
}
X_DC = 460.0  # la DC baja por la cara este de la columna
Y_BAT = Y_N + 800.0  # coraza baterías → inversor
Y_AC = Y_N + 1700.0  # la AC baja del SmartGuard al piso
Y_PASE = Y_ESC + 300  # pase en la losa del nivel 2, junto al escalón
# P.C. en el 1° piso (interior), con el autotransformador al lado (supuesto)
AUTO = (A_L - 110, A_L, Y_ESC + 700, Y_ESC + 914, 1200.0, 1660.0)  # Victron 460×214×110 (ficha)
PC = (A_L, Y_ESC + 1350)
Z_PC = (1300.0, 1900.0)
SUPUESTOS = [
    "Cubierta según Maps (≈ 0,115 m/px por la medición de 73,81 m): agua 2 de 6,9 m, división de "
    "2,5 m, agua 1 de 5,6 m y losa de equipos lateral de ≈ 1,9 m; teja a 15° con el borde alto en "
    "la división; nivel 1 de la losa a 5,6 m y nivel 2 ≈ 1,9 m más abajo: verificar en obra.",
    "Anclajes en L para teja, riel y tornillería según el fabricante; retirar y reponer la teja "
    "en cada anclaje y sellar la perforación.",
]


def z_sur(y: float) -> float:
    """Cota de la teja del agua 2 (borde alto en y = Y_S, cae al sur)."""
    return Z_ALTO - (Y_S - y) * TAN


def z_norte(y: float) -> float:
    """Cota de la teja del agua 1 (borde alto en y = Y_N, cae a la vía)."""
    return Z_ALTO - (y - Y_N) * TAN


def hileras(n: int) -> list[dict[str, Any]]:
    """Hileras de módulos verticales desde el borde alto del agua 2, pegadas al oeste (lado de los
    equipos), con columnas alineadas."""
    prof = LARGO_MOD * COS
    cabe = math.floor((W - 2 * MARGEN + SEP) / (ANCHO_MOD + SEP))
    out, resto, yb = [], n, Y_S - RETIRO
    n_h = math.ceil(n / cabe)
    por = math.ceil(n / n_h)
    while resto > 0:
        k = min(por, resto)
        ya = yb - prof
        if ya < MARGEN:
            raise ValueError(f"no caben {n} módulos en el agua 2")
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
    """Rutas 3D (mm) y longitudes (m). DC del primer módulo del agua 2 por la teja, sube a la
    división, la cruza, va por la corona del muro de la ventana hasta la columna, baja por ella y
    al pie de los muros hasta el inversor; AC del SmartGuard al piso del nivel 1, junto al muro
    hasta el escalón, baja al nivel 2, pase en la losa y por el interior hasta el
    autotransformador."""
    f = filas[0]
    xm = f["x0"] + ANCHO_MOD / 2
    yc = Y_S - 150  # caja de paso entre el borde alto del módulo y la división
    inv = EQ["inversor"]
    y_in = inv[2] + 112.5
    x_c = A_L - 200  # cruza la división sobre el muro este de la losa
    dc = _fusionar([
        (xm, yc, z_sur(yc) + 80), (x_c, yc, z_sur(yc) + 80),  # por la teja hacia el este
        (x_c, yc, Z_ALTO + 150), (x_c, Y_N - E_MURO / 2, Z_ALTO + 150),  # cruza la división
        (X_DC, Y_N - E_MURO / 2, Z_ALTO + 150),  # por la corona del muro de la ventana
        (X_DC, COLUMNA[3] - 150, Z_ALTO + 150), (X_DC, COLUMNA[3] - 150, Z_LOSA + 150),  # columna
        (X_EQ, COLUMNA[3] - 150, Z_LOSA + 150),  # al pie del muro de la ventana
        (X_EQ, EQ["baterias"][2] - 50, Z_LOSA + 150),  # al pie del muro de los equipos
        (X_EQ, EQ["baterias"][2] - 50, Z_LOSA + 1020), (X_EQ, y_in, Z_LOSA + 1020),
        (X_EQ, y_in, inv[4]),  # entra por debajo al inversor
    ])  # fmt: skip
    tab = EQ["tablero"]
    ya = AUTO[2] + 107
    ac = _fusionar([
        (X_EQ, Y_AC, tab[4]), (X_EQ, Y_AC, Z_LOSA + 150),  # baja del SmartGuard al piso
        (X_EQ, Y_ESC + 90, Z_LOSA + 150),  # junto al muro hasta el escalón
        (X_EQ, Y_ESC + 90, Z_LOSA2 + 150),  # baja por el escalón al nivel 2
        (X_EQ, Y_PASE, Z_LOSA2 + 150),  # sobre el piso del nivel 2
        (X_EQ, Y_PASE, Z_CIELO),  # pase en la losa y baja por el interior al 1° piso
        (X_EQ, ya, Z_CIELO), (X_EQ, ya, AUTO[5]),  # bajo el techo hasta el autotransformador
    ])  # fmt: skip
    enlace = [(X_EQ, inv[3], Z_LOSA + 1300), (X_EQ, tab[2], Z_LOSA + 1300)]
    desc_dc = [
        "Caja de paso del arreglo, por la teja hacia el este",
        "Sube a la división",
        "Cruza la división hacia la losa de equipos",
        "Por la corona del muro de la ventana hasta la columna",
        "Hacia la cara de la columna",
        "Baja por la columna a la losa",
        "Al pie del muro de la ventana",
        "Al pie del muro de los equipos",
        "Sube junto a las baterías",
        "Bajo el inversor",
        "Entra por debajo al inversor",
    ]
    desc_ac = [
        "Baja del SmartGuard al piso del nivel 1",
        "Junto al muro hasta el escalón",
        "Baja por el escalón al nivel 2 (≈ 1,9 m)",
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
        "ubic_bat": "En la losa lateral (nivel 1), contra el muro",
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

    rect(0, W, 0, Y_S, "CUBIERTA", "#ead7c8")  # agua 2
    rect(0, W, Y_S, Y_N, "CUBIERTA", "#f4f4f4")  # división
    rect(A_L, W, Y_N, Y_FIN, "CUBIERTA", "#ead7c8")  # agua 1
    rect(0, A_L, Y_N, Y_ESC, "CUBIERTA", "#9e9e9e")  # losa nivel 1 (equipos)
    rect(0, A_L, Y_ESC, Y_N2, "CUBIERTA", "#cfcfcf")  # losa nivel 2
    rect(0, A_L, Y_N2, Y_FIN, "CUBIERTA", "#f1ece3")  # fondo (no llega la losa)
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
    rect(AUTO[0], AUTO[1], AUTO[2], AUTO[3], "EQUIPO", "#fff2cc")
    lam.circulo(m(PC), 1.2, "ROJO", relleno="#c00000")
    if rotulos:
        for yy in (Y_S * 0.3, Y_S * 0.05 + 200):
            lam.texto(m((W - 700, yy)), "↓", 1.4, "NOTA", "centro")  # agua 2 cae al sur
        lam.texto(m((W - 700, Y_FIN - 800)), "↑", 1.4, "NOTA", "centro")  # agua 1 cae a la vía
        lam.texto(m((W / 2 + 1500, Y_S * 0.15)), "AGUA 2", 1.3, "NOTA", "centro", negrita=True)
        lam.texto(m(((A_L + W) / 2, (Y_N + Y_FIN) / 2)), "AGUA 1", 1.3, "NOTA", "centro",
                  negrita=True)  # fmt: skip
        lam.texto(m(((A_L + W) / 2, (Y_S + Y_N) / 2)), "DIVISIÓN (losa entre las aguas)", 1.2,
                  "NOTA", "centro", negrita=True)  # fmt: skip
        lam.texto(m((A_L / 2, (Y_ESC + Y_N2) / 2)), "nivel 2", 1.0, "NOTA", "centro")
        lam.texto(m((W / 2, -700)), "FACHADA POSTERIOR (SUR)", 1.4, "NOTA", "centro")
        lam.texto(m((W / 2, Y_FIN + 500)), "FACHADA PRINCIPAL (VÍA) · NORTE", 1.4, "NOTA", "centro")
        lam.texto(m((-300, (Y_N + Y_N2) / 2)), "LOSA DE EQUIPOS", 1.1, "NOTA", "centro",
                  rotacion=90)  # fmt: skip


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
    lam.texto((x, yy + 6), "borde alto (división)", 1.0, "NOTA")
    lam.texto((x + 30, yy + 6), f"↓ pendiente {INCL:.0f}° (al sur)", 1.0, "NOTA")
    lam.texto((x, y - 4), "Módulos verticales; 2 rieles por hilera (marrón) a 1/4 del largo; "
              "anclajes en L (círculos).", 1.05, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- 3D
def _escena(lam, P, prof, filas, dc, ac, enlace, f=1.0) -> None:
    """Vista desde el noroeste: agua 2, división, agua 1 y la losa lateral de equipos."""
    lam.polilinea([P(-1500, -1500, 0), P(W + 1500, -1500, 0), P(W + 1500, Y_FIN + 1500, 0),
                   P(-1500, Y_FIN + 1500, 0)], "NOTA", cerrada=True, relleno="#e2e8da")  # fmt: skip

    def cara(pts3, rel, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts3], capa, cerrada=True, relleno=rel)

    def tope(y):  # corona del muro de la losa (bajo el borde del agua 1)
        return z_norte(y) + 200

    # Orden fijo de atrás hacia adelante (vista desde el noroeste)
    # 1) Agua 2 y división, con el muro de la ventana (cara norte de la división sobre la losa)
    cara([(0, 0, 0), (0, Y_S, 0), (0, Y_S, Z_ALTO), (0, 0, z_sur(0))], "#efece5")
    cara([(0, 0, z_sur(0)), (W, 0, z_sur(0)), (W, Y_S, Z_ALTO), (0, Y_S, Z_ALTO)], "#c9653f")
    cara([(0, Y_S, 0), (0, Y_N, 0), (0, Y_N, Z_ALTO), (0, Y_S, Z_ALTO)], "#f1ece3")
    cara([(0, Y_S, Z_ALTO), (W, Y_S, Z_ALTO), (W, Y_N, Z_ALTO), (0, Y_N, Z_ALTO)], "#f7f7f7")
    cara([(0, Y_N, Z_LOSA), (A_L, Y_N, Z_LOSA), (A_L, Y_N, Z_ALTO), (0, Y_N, Z_ALTO)], "#f4f4f4")
    # 2) Agua 1 (teja y fachada a la vía)
    cara([(A_L, Y_N, Z_ALTO), (W, Y_N, Z_ALTO), (W, Y_FIN, z_norte(Y_FIN)),
          (A_L, Y_FIN, z_norte(Y_FIN))], "#c9653f")  # fmt: skip
    cara([(A_L, Y_FIN, 0), (W, Y_FIN, 0), (W, Y_FIN, z_norte(Y_FIN)),
          (A_L, Y_FIN, z_norte(Y_FIN))], "#efece5")  # fmt: skip
    # 3) Muro de los equipos (cara oeste del volumen del agua 1, hacia la losa)
    cara([(A_L, Y_N, Z_LOSA), (A_L, Y_ESC, Z_LOSA), (A_L, Y_ESC, tope(Y_ESC)),
          (A_L, Y_N, tope(Y_N))], "#f1ece3")  # fmt: skip
    cara([(A_L, Y_ESC, Z_LOSA2), (A_L, Y_N2, Z_LOSA2), (A_L, Y_N2, tope(Y_N2)),
          (A_L, Y_ESC, tope(Y_ESC))], "#ebe5d9")  # fmt: skip
    # 4) Pisos de la losa (nivel 1 y nivel 2) y escalón
    cara([(0, Y_ESC, Z_LOSA2), (A_L, Y_ESC, Z_LOSA2), (A_L, Y_N2, Z_LOSA2), (0, Y_N2, Z_LOSA2)],
         "#5a5a5a")  # fmt: skip
    cara([(0, Y_ESC, Z_LOSA2), (A_L, Y_ESC, Z_LOSA2), (A_L, Y_ESC, Z_LOSA), (0, Y_ESC, Z_LOSA)],
         "#e9e5dc")  # fmt: skip
    cara([(0, Y_N, Z_LOSA), (A_L, Y_N, Z_LOSA), (A_L, Y_ESC, Z_LOSA), (0, Y_ESC, Z_LOSA)],
         "#3c3c3c")  # fmt: skip
    # 5) Fachada oeste bajo la losa
    cara([(0, Y_N, 0), (0, Y_ESC, 0), (0, Y_ESC, Z_LOSA), (0, Y_N, Z_LOSA)], "#efece5")
    cara([(0, Y_ESC, 0), (0, Y_N2, 0), (0, Y_N2, Z_LOSA2), (0, Y_ESC, Z_LOSA2)], "#efece5")
    # 6) Fondo: hasta donde no llega la losa sigue el agua 1 (volumen cerrado)
    cara([(0, Y_N2, 0), (0, Y_FIN, 0), (0, Y_FIN, z_norte(Y_FIN)), (0, Y_N2, z_norte(Y_N2))],
         "#efece5")  # fmt: skip
    cara([(0, Y_FIN, 0), (A_L, Y_FIN, 0), (A_L, Y_FIN, z_norte(Y_FIN)), (0, Y_FIN, z_norte(Y_FIN))],
         "#efece5")  # fmt: skip
    cara([(0, Y_N2, z_norte(Y_N2)), (A_L, Y_N2, z_norte(Y_N2)), (A_L, Y_FIN, z_norte(Y_FIN)),
          (0, Y_FIN, z_norte(Y_FIN))], "#c9653f")  # fmt: skip
    v0, v1, w0, w1 = VENTANA
    lam.polilinea([P(v0, Y_N + 2, w0), P(v1, Y_N + 2, w0), P(v1, Y_N + 2, w1), P(v0, Y_N + 2, w1)],
                  "NOTA", cerrada=True, relleno="#cfe0ea")  # fmt: skip
    caja3d(lam, P, (COLUMNA[0], COLUMNA[1], COLUMNA[2], COLUMNA[3], Z_LOSA, Z_ALTO + 300),
           "#d9824f", "CUBIERTA")  # fmt: skip
    # Módulos sobre la teja (coplanares)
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
    # P.C. y autotransformador (punteado: dentro de la casa)
    for bx in ((PC[0] - 40, PC[0], PC[1] - 250, PC[1] + 250, *Z_PC), AUTO):
        x0, x1, y0, y1, z0, z1 = bx
        lam.polilinea([P(x0, y0, z0), P(x0, y1, z0), P(x0, y1, z1), P(x0, y0, z1)], "EQUIPO",
                      cerrada=True, trazo="discontinuo")  # fmt: skip


def isometrico(lam, area, filas, dc, ac, enlace) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (-1500, W + 1500) for y in (-1500, Y_FIN + 1500)
           for z in (0, Z_ALTO + 600)]  # fmt: skip
    cp.VISTA["desde"] = "NO"
    P, prof, _k = _vista((x0 + 3, y0 + 3, w - 6, h - 6), esq, desde="NO")
    _escena(lam, P, prof, filas, dc, ac, enlace)
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    mods = modulos(filas)
    xm, ym = (mods[-1][0] + mods[-1][2]) / 2, (mods[-1][1] + mods[-1][3]) / 2
    rot = [
        (P(xm, ym, z_sur(ym) + H_MOD), "Módulos sobre el agua 2 (teja)", 1),
        (P(*dc[0]), "Caja de paso, salida string S1.1.1", -1),
        (P(A_L - 200, (Y_S + Y_N) / 2, Z_ALTO + 150), 'DC: coraza 1" cruza la división', 1),
        (P(X_DC, COLUMNA[3] - 150, (Z_LOSA + Z_ALTO) / 2), "DC baja por la columna", -1),
        (P(inv[0], (inv[2] + inv[3]) / 2, (inv[4] + inv[5]) / 2), "Inversor", -1),
        (P(bat[0], (bat[2] + bat[3]) / 2, (bat[4] + bat[5]) / 2), "Baterías", -1),
        (P(tab[0], (tab[2] + tab[3]) / 2, (tab[4] + tab[5]) / 2), "SmartGuard", -1),
        (P(X_EQ, Y_ESC + 90, (Z_LOSA + Z_LOSA2) / 2), "AC: IMC baja por el escalón al nivel 2", 1),
        (P(X_EQ, Y_PASE, Z_LOSA2), "Pase en la losa del nivel 2", 1),
        (P(AUTO[0], AUTO[2], AUTO[5]), "Autotransformador junto al P.C. (interior)", 1),
        (P(A_L + 3000, Y_FIN - 1500, z_norte(Y_FIN - 1500)), "Agua 1", 1),
        (P(W - 2000, (Y_S + Y_N) / 2, Z_ALTO), "División entre las aguas", 1),
    ]
    for lado, xcol in ((-1, x0 + 46), (1, x0 + w - 56)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), f"Vista desde el noroeste. Teja a {INCL:.0f}°; losa de equipos a "
              "5,6 m (nivel 1) y 3,7 m (nivel 2), supuestas. Punteado: dentro de la casa. Sin "
              "escala.", 1.3, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_equipos(lam, x, y, d, L) -> None:
    """Alzado del muro de los equipos (cara x = A_L) visto desde el oeste: la vía a la izquierda,
    el muro de la ventana a la derecha. ESC 1:60."""
    b = d["bat"]
    k = 1 / 60
    ya, yb = Y_N, Y_ESC + 700  # tramo dibujado (nivel 1 y el escalón)

    def px(ym, zm):
        return (x + (yb - ym) * k, y + (zm - Z_LOSA2) * k)

    W_ = (yb - ya) * k
    q0, q1 = px(yb, Z_LOSA2), px(ya, Z_ALTO)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#f1ece3")
    a, b_ = px(Y_ESC, Z_LOSA - 200), px(ya, Z_LOSA)  # piso del nivel 1
    lam.rect(a[0], a[1], b_[0] - a[0], b_[1] - a[1], "CUBIERTA", relleno="#3c3c3c")
    a, b_ = px(yb, Z_LOSA2 - 200), px(Y_ESC, Z_LOSA2)  # piso del nivel 2
    lam.rect(a[0], a[1], b_[0] - a[0], b_[1] - a[1], "CUBIERTA", relleno="#5a5a5a")
    a, b_ = px(Y_ESC, Z_LOSA2), px(Y_ESC - 150, Z_LOSA)  # escalón
    lam.rect(min(a[0], b_[0]), a[1], abs(b_[0] - a[0]), b_[1] - a[1], "CUBIERTA",
             relleno="#d9d4cb")  # fmt: skip
    c0, c1 = px(Y_N, Z_LOSA), px(Y_N - E_MURO, Z_ALTO + 300)  # muro de la ventana (corte)
    lam.rect(c0[0], c0[1], c1[0] - c0[0], c1[1] - c0[1], "CUBIERTA", relleno="#d9d4cb")
    lam.texto((x + W_ / 2, y + (Z_ALTO - Z_LOSA2) * k + 4.5), "MURO DE LOS EQUIPOS (LOSA "
              "LATERAL, NIVEL 1)", 1.3, "NOTA", "centro")  # fmt: skip
    lam.texto((x + 1, y - 6.5), "Nivel 2 (≈ 1,9 m más abajo)", 1.1, "NOTA")
    lam.texto((x + W_ - 1, y + (Z_ALTO - Z_LOSA2) * k + 0.8), "muro ventana", 1.0, "NOTA", "der")
    lam.texto((x + 1, y + (Z_ALTO - Z_LOSA2) * k + 0.8), "← vía", 1.0, "NOTA")

    def r(bx, col, capa, t1, t2=""):
        _, _, y0, y1, z0, z1 = bx
        p0, p1 = px(y1, z0), px(y0, z1)
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        lam.texto((cx, cy + (0.9 if t2 else 0)), t1, 1.1, "TEXTO", "centro", negrita=True)
        if t2:
            lam.texto((cx, cy - 1.4), t2, 0.85, "TEXTO", "centro")

    r(EQ["baterias"], "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód.")
    r(EQ["inversor"], "#e9eef3", "AC", "INV.")
    r(EQ["tablero"], "#e6e6e6", "EQUIPO", "SG")
    inv, bat, tab = EQ["inversor"], EQ["baterias"], EQ["tablero"]
    y_in = inv[2] + 112.5
    yb_ = bat[2] - 50
    tubo(lam, [px(Y_N + 100, Z_LOSA + 150), px(yb_, Z_LOSA + 150), px(yb_, Z_LOSA + 1020),
               px(y_in, Z_LOSA + 1020), px(y_in, inv[4])], 1.1, "DC", "#f6c9c4",
         abrazaderas=6)  # fmt: skip
    tubo(lam, [px(Y_BAT, bat[5]), px(Y_BAT, inv[4])], 0.9, "DC", "#f6c9c4")
    tubo(lam, [px(Y_BAT + 80, bat[5]), px(Y_BAT + 80, inv[4])], 0.7, "COMUNIC", "#c7eef2")
    tubo(lam, [px(inv[3], Z_LOSA + 1300), px(tab[2], Z_LOSA + 1300)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(Y_AC, tab[4]), px(Y_AC, Z_LOSA + 150), px(Y_ESC + 90, Z_LOSA + 150),
               px(Y_ESC + 90, Z_LOSA2 + 150), px(Y_PASE, Z_LOSA2 + 150)], 1.5, "AC", "#cfe0f5",
         abrazaderas=6)  # fmt: skip
    caja_paso(lam, px(Y_PASE, Z_LOSA2 + 150), 1.8)
    _caja_texto(lam, (x + W_ + 3, y + 52), ['DC: coraza 1" que baja por la', "columna y va al pie "
                "de los muros", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05)  # fmt: skip
    _guia(lam, px(Y_N + 250, Z_LOSA + 150), (x + W_ + 3, y + 49))
    _caja_texto(lam, (x - 3, y + 26), ["AC: IMC baja del SmartGuard, va",
                "junto al muro al escalón, baja al", "nivel 2 y entra por el pase (↓)"], h=1.05,
                alinear="der")  # fmt: skip
    _guia(lam, px(Y_ESC + 90, Z_LOSA - 900), (x - 3, y + 23))
    _caja_texto(lam, (x - 3, y + 60), ["Enlace inversor ↔ SmartGuard", "(EPS / red, guía Huawei)"],
                h=1.05, alinear="der")  # fmt: skip
    _guia(lam, px((inv[3] + tab[2]) / 2, Z_LOSA + 1300), (x - 3, y + 57))
    _caja_texto(lam, (x + W_ + 3, y + 34), [f"Baterías {b['texto']} (esquemáticas)",
                'Coraza 1" batería · ¾" comunicaciones', f"Inversor {d['inversor_modelo']}"],
                h=1.05)  # fmt: skip
    _guia(lam, px(Y_BAT, Z_LOSA + 1050), (x + W_ + 3, y + 31))


def detalle_punto_conexion(lam, x, y) -> None:
    """Corte a lo largo de la losa lateral (la vía a la derecha): nivel 1, escalón al nivel 2, pase
    en la losa, bajada interior al techo del 1° piso, autotransformador y P.C. ESC 1:75."""
    k = 1 / 75
    y0m, y1m = Y_ESC - 1500, Y_ESC + 2600  # tramo dibujado

    def px(yy, zz):
        return (x + (yy - y0m) * k, y + zz * k)

    def rect(ya, za, yb, zb, capa, rel):
        a, b = px(ya, za), px(yb, zb)
        lam.rect(min(a[0], b[0]), min(a[1], b[1]), abs(b[0] - a[0]), abs(b[1] - a[1]), capa,
                 relleno=rel)  # fmt: skip

    rect(y0m, Z_LOSA - 200, Y_ESC, Z_LOSA, "CUBIERTA", "#3c3c3c")  # nivel 1
    rect(Y_ESC, Z_LOSA2 - 200, y1m, Z_LOSA2, "CUBIERTA", "#5a5a5a")  # nivel 2
    rect(Y_ESC - 150, Z_LOSA2 - 200, Y_ESC, Z_LOSA, "CUBIERTA", "#d9d4cb")  # escalón
    rect(y0m, Z_CIELO + 200, y1m, Z_CIELO + 400, "CUBIERTA", "#cfcfcf")  # losa del 1° piso
    lam.rect(px(y0m, 0)[0], y - 1.2, (y1m - y0m) * k, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto(px(y0m + 100, Z_LOSA + 150), "Nivel 1 (equipos)", 1.1, "NOTA")
    lam.texto(px(Y_ESC + 1000, Z_LOSA2 + 150), "Nivel 2", 1.1, "NOTA")
    lam.texto(px(y0m + 100, Z_CIELO + 600), "2° piso (interior)", 1.0, "NOTA")
    lam.texto(px(y0m + 100, 300), "1° PISO (INTERIOR)", 1.1, "NOTA")
    ya = AUTO[2] + 107
    pts = [px(Y_ESC - 900, Z_LOSA + 150), px(Y_ESC + 90, Z_LOSA + 150),
           px(Y_ESC + 90, Z_LOSA2 + 150), px(Y_PASE, Z_LOSA2 + 150), px(Y_PASE, Z_CIELO),
           px(ya, Z_CIELO), px(ya, AUTO[5])]  # fmt: skip
    tubo(lam, pts, 1.5, "AC", "#cfe0f5", abrazaderas=8)
    caja_paso(lam, px(Y_PASE, Z_LOSA2 + 150), 2.2)
    rect(AUTO[2], AUTO[4], AUTO[3], AUTO[5], "EQUIPO", "#fff2cc")
    lam.texto(px(ya, (AUTO[4] + AUTO[5]) / 2), "AT", 1.1, "TEXTO", "centro", negrita=True)
    rect(PC[1] - 250, Z_PC[0], PC[1] + 250, Z_PC[1], "EQUIPO", "#ffffff")
    lam.texto(px(PC[1], (Z_PC[0] + Z_PC[1]) / 2), "P.C.", 1.1, "ROJO", "centro", negrita=True)
    tubo(lam, [px(AUTO[3], 1430), px(PC[1] - 250, 1430)], 1.0, "AC", "#cfe0f5")
    _caja_texto(lam, (px(y0m, 0)[0], y + (Z_LOSA - 700) * k), ["Baja por el escalón al",
                "nivel 2 (≈ 1,9 m)"], h=1.05)  # fmt: skip
    _guia(lam, px(Y_ESC + 90, (Z_LOSA + Z_LOSA2) / 2), (px(y0m, 0)[0] + 22, y + (Z_LOSA - 900) * k))
    _caja_texto(lam, (px(Y_PASE + 300, 0)[0], y + (Z_LOSA2 - 500) * k), ["Caja de paso y pase",
                "sellado en la losa;", "baja por el interior", "(ducto o muro)"],
                h=1.05)  # fmt: skip
    _caja_texto(lam, (px(y0m, 0)[0], y + (Z_CIELO - 400) * k), ["Bajo el techo del 1° piso",
                "hasta el autotransformador", "Victron 120/240 V 50 A (IP21)", "junto al P.C."],
                h=1.05)  # fmt: skip
    lam.texto((px(y0m, 0)[0], y - 4), "Niveles de la losa, bajada interior y ubicación del P.C.: "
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
        f"Módulos verticales sobre la teja del agua 2 "
        f"({' + '.join(str(f['n']) for f in filas)}), mirando al sur a {INCL:.0f}°, sobre riel "
        "completo con anclajes en L.",
        "Huawei bifásico: SmartGuard-63A-S0 en la losa lateral y autotransformador junto al P.C. "
        "(interior), según el unifilar.",
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 4
    todo = box(-1500, -1500, W + 1000, Y_FIN + 1200)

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
    lam.circulo(m((X_EQ, Y_PASE)), 1.6, "ROJO")
    lam.texto(m((X_EQ, Y_PASE)), "↓", 1.1, "ROJO", "centro", negrita=True)
    _norte(lam, 258, 248)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    sfx = " (lineal de obra)" if obra else ""
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" por la teja, la división, el muro de la ventana y la columna',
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
    _detalle_dc(lam, 278, 112, d, "Cruza la división y baja por la columna")
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 200, 186), filas, dc, ac, enlace)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    detalle_equipos(lam, 275, 166, d, L)
    _titulo_vista(lam, 222, 248, 2, "Equipos en la losa lateral (nivel 1)", "ESC 1:60")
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
        return _vista(area, pts, desde="NO")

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
