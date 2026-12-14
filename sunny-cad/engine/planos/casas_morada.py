"""Planos de la vivienda Paraíso de la Morada 31 (Cali): casa de un piso con teja española.

Hojas: 1) localización, distribución de módulos, planta de fijación y materiales; 2) rutas DC y AC
en planta; 3) esquema 3D, equipos en el muro sur de la lavandería y recorrido hasta el P.C.;
4) detalles: corte por un anclaje de la teja y rutas DC / AC ampliadas.

Geometría (usuario): medición en Google Maps de la teja (62,78 m², 40,76 m de perímetro →
rectángulo de 16,6 × 3,78 m). Teja española a ≈ 15° que cae hacia atrás (norte), borde bajo a
≈ 3 m. Al extremo este, el volumen bajo de la lavandería (techo plano). Equipos en el muro sur de
la lavandería, junto a la casa principal; la DC baja de la teja por la esquina; la AC sube al borde
del muro, sigue por la corona hasta la esquina y por la cara este hasta un pasamuro al final de las
ventanas, y entra al P.C. de la lavandería (fotos del usuario). Supuestos en `SUPUESTOS`.

Uso: python -m engine.planos.casas_morada <excel> [--casa 31] [--fecha AAAA-MM-DD]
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
# Marco de la vivienda: x al este (a lo largo de la casa), y al norte; origen en la esquina
# suroeste de la teja. Casa principal x = 0..X_C bajo la teja (cae al norte); lavandería al este.
X_C, Y_C = 16600.0, 3780.0  # teja medida en Maps (16,6 × 3,78 m)
INCL = 15.0  # usuario: ≈ 15°
TAN = math.tan(math.radians(INCL))
COS = math.cos(math.radians(INCL))
Z_BAJO = 3000.0  # borde bajo de la teja (norte), usuario: ≈ 3 m
Z_ALTO = Z_BAJO + Y_C * TAN  # borde alto (sur)
LAV = (X_C, X_C + 3000.0, 0.0, 3000.0)  # lavandería (x0, x1, y0, y1), supuesta
Z_LAV = 2600.0  # techo plano de la lavandería (supuesto)
VENT = (600.0, 2100.0, 1700.0, 2250.0)  # ventanas altas en la cara este de la lavandería (y, z)
# Módulos verticales en una hilera junto al borde alto de la teja, hacia el extremo este
MARGEN, RETIRO, SEP = 250.0, 300.0, 20.0
H_MOD = 160.0  # cara superior del módulo sobre la teja (supuesto)
RIEL_DESDE_BORDE = LARGO_MOD / 4
PASO_ANCLAJE = 1200.0
# Equipos en el muro sur de la lavandería (cara y = 0, mirando al sur). Fichas: inversor
# SUN2000-10K-LC0 425 × 376,5 × 150 mm; SmartGuard-63A-S0 485 × 150 × 355 mm (se dibuja de
# 485 × 355 de alto); baterías LUNA2000-7-E1 esquemáticas (sin ficha en la biblioteca).
Y_EQ = -90.0  # eje de las tuberías sobre el muro sur
X0 = X_C  # esquina con la casa principal
EQ = {
    "baterias": (X0 + 250, X0 + 850, -250.0, 0.0, 0.0, 900.0),
    "inversor": (X0 + 337.5, X0 + 762.5, -150.0, 0.0, 1150.0, 1526.5),
    "tablero": (X0 + 1200, X0 + 1685, -150.0, 0.0, 1100.0, 1455.0),  # SmartGuard
}
X_DC = X_C - 120  # la DC baja por la esquina de la casa principal
X_BAT = X0 + 650  # coraza baterías → inversor
Z_LOSA_DC = 1020.0  # la DC llega bajo el inversor, sobre las baterías
Z_AC = Z_LAV - 200  # la AC por la corona de los muros de la lavandería
X_E = LAV[1] + 90  # eje de las tuberías en la cara este
Y_PASE = VENT[1] + 250  # pasamuro al final de las ventanas
# P.C. dentro de la lavandería (cara interior del muro este) y autotransformador al lado
PC = (LAV[1] - 150, VENT[1] - 300)
Z_PC = (1300.0, 1900.0)
AUTO = (LAV[1] - 260, LAV[1] - 150, Y_PASE + 200, Y_PASE + 414, 1200.0, 1660.0)  # Victron (ficha)
SUPUESTOS = [
    "Teja según Maps (16,6 × 3,78 m), cae al norte a 15° con el borde bajo a 3 m (usuario); "
    "lavandería al este de 3 × 3 m con techo plano a 2,6 m y P.C. adentro: verificar en obra.",
    "Anclajes en L para teja, riel y tornillería según el fabricante; retirar y reponer la teja "
    "en cada anclaje y sellar la perforación.",
]


def z_teja(y: float) -> float:
    """Cota de la teja (borde alto al sur, y = 0; cae al norte)."""
    return Z_ALTO - y * TAN


def hilera(n: int) -> dict[str, Any]:
    """Una hilera de módulos verticales junto al borde alto, pegada al extremo este."""
    prof = LARGO_MOD * COS
    if RETIRO + prof > Y_C - MARGEN:
        raise ValueError("el módulo no cabe en la teja")
    largo = n * ANCHO_MOD + (n - 1) * SEP
    if largo > X_C - 2 * MARGEN:
        raise ValueError(f"no caben {n} módulos en una hilera")
    return {"n": n, "x0": X_C - MARGEN - largo, "ya": RETIRO, "yb": RETIRO + prof, "largo": largo}


def modulos(f) -> list[tuple[float, float, float, float]]:
    paso = ANCHO_MOD + SEP
    return [(f["x0"] + i * paso, f["ya"], f["x0"] + i * paso + ANCHO_MOD, f["yb"])
            for i in range(f["n"])]  # fmt: skip


def anclajes(f) -> list[float]:
    a, b = f["x0"] + 200, f["x0"] + f["largo"] - 200
    k = max(1, math.ceil((b - a) / PASO_ANCLAJE))
    return [a + (b - a) * i / k for i in range(k + 1)]


def rutas(f):
    """Rutas 3D (mm) y longitudes (m). DC del último módulo (este) por la teja al borde alto, baja
    por la esquina de la casa y entra por debajo al inversor; AC del SmartGuard sube a la corona
    del muro sur de la lavandería, dobla por la cara este hasta el pasamuro y llega al
    autotransformador junto al P.C."""
    xm = f["x0"] + f["largo"] - ANCHO_MOD / 2
    yc = RETIRO - 150  # caja de paso entre el borde alto y el módulo
    inv = EQ["inversor"]
    x_in = inv[0] + 112.5
    dc = _fusionar([
        (xm, yc, z_teja(yc) + 80), (X_DC, yc, z_teja(yc) + 80),  # por la teja hacia el este
        (X_DC, Y_EQ, z_teja(yc) + 80),  # pasa el borde alto hacia la fachada
        (X_DC, Y_EQ, Z_LOSA_DC),  # baja por la esquina de la casa
        (x_in, Y_EQ, Z_LOSA_DC), (x_in, Y_EQ, inv[4]),  # entra por debajo al inversor
    ])  # fmt: skip
    tab = EQ["tablero"]
    xt = tab[0] + 400
    ya = AUTO[2] + 107
    ac = _fusionar([
        (xt, Y_EQ, tab[5]), (xt, Y_EQ, Z_AC),  # sube del SmartGuard a la corona
        (X_E, Y_EQ, Z_AC),  # por la corona del muro sur hasta la esquina
        (X_E, Y_PASE, Z_AC),  # por la cara este, sobre las ventanas
        (LAV[1] - 250, Y_PASE, Z_AC),  # pasamuro a la lavandería
        (LAV[1] - 250, ya, Z_AC), (LAV[1] - 250, ya, AUTO[5]),  # al autotransformador
    ])  # fmt: skip
    enlace = [(inv[1], Y_EQ, 1300.0), (tab[0], Y_EQ, 1300.0)]
    desc_dc = [
        "Caja de paso del arreglo, por la teja hacia el este",
        "Pasa el borde alto de la teja hacia la fachada",
        "Baja por la esquina de la casa principal",
        "Bajo el inversor",
        "Entra por debajo al inversor",
    ]
    desc_ac = [
        "Sube del SmartGuard a la corona del muro",
        "Por la corona del muro sur hasta la esquina",
        "Por la cara este, sobre las ventanas",
        "Pasamuro a la lavandería",
        "Bajo el techo hacia el P.C.",
        "Baja al autotransformador (junto al P.C.)",
    ]
    if len(desc_dc) != len(dc) - 1:
        desc_dc = [f"Tramo {i}" for i in range(1, len(dc))]
    if len(desc_ac) != len(ac) - 1:
        desc_ac = [f"Tramo {i}" for i in range(1, len(ac))]
    n_anc = 2 * len(anclajes(f))
    L = {
        "dc_total": sum(_largos(dc)),
        "ac_total": sum(_largos(ac)) + sum(_largos(enlace)),
        "dc_vertical": (Z_ALTO - Z_LOSA_DC) / 1000,
        "curvas_ac": len(ac) - 2,
        "ubic_bat": "Contra el muro sur de la lavandería",
        "obs_ac": "Muros de la lavandería y pasamuro al P.C.",
        "estructura": {"fila_m": f["largo"] / 1000},
        "filas_estructura": [
            ("ESTRUCTURA RIEL", "Riel de aluminio para módulos", "m",
             math.ceil(2 * (f["largo"] + 120) / 1000), "2 rieles por hilera"),
            ("", "Anclaje en L para teja española (varilla roscada)", "und", n_anc,
             f"c/ ≤ {PASO_ANCLAJE / 1000:.1f} m por riel"),
            ("", "Mid clamp (con grounding)", "und", 2 * (f["n"] - 1), ""),
            ("", "End clamp (con grounding)", "und", 4, ""),
            ("", "Grounding lug para estructura", "und", 2, ""),
            ("", "Sellante / cinta butílica para la teja", "und", 2, "Perforaciones"),
        ],
    }  # fmt: skip
    return dc, ac, enlace, desc_dc, desc_ac, L


# ------------------------------------------------------------------------------- planta
def _planta(lam, m: Marco, f, rotulos=True) -> None:
    def rect(x0, x1, y0, y1, capa, rel, trazo="continuo"):
        lam.polilinea([m(q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], capa,
                      cerrada=True, relleno=rel, trazo=trazo)  # fmt: skip

    rect(0, X_C, 0, Y_C, "CUBIERTA", "#ead7c8")  # teja
    rect(*LAV, "CUBIERTA", "#f1ece3")  # lavandería
    for k, col in (("baterias", "#f0c9f0"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a")):
        x0, x1, y0, y1, *_ = EQ[k]
        rect(x0, x1, y0, y1, "EQUIPO", col)
    for i, (x0, y0, x1, y1) in enumerate(modulos(f), 1):
        rect(x0, x1, y0, y1, "MODULO", "#b4e8b0")
        if rotulos:
            c = m(((x0 + x1) / 2, (y0 + y1) / 2))
            lam.texto((c[0], c[1] + 0.6), f"1.1.1.{i}", 1.1, "TEXTO", "centro", negrita=True)
            lam.texto((c[0], c[1] - 1.4), "595 Wp", 0.9, "TEXTO", "centro")
    rect(AUTO[0], AUTO[1], AUTO[2], AUTO[3], "EQUIPO", "#fff2cc")
    lam.circulo(m(PC), 1.2, "ROJO", relleno="#c00000")
    if rotulos:
        for xx in (1000, 9000):
            lam.texto(m((xx, Y_C / 2)), "↑", 1.4, "NOTA", "centro")  # cae al norte
        lam.texto(m((4000, Y_C / 2)), "TEJA (cae al norte, 15°)", 1.3, "NOTA", "centro",
                  negrita=True)  # fmt: skip
        lam.texto(m(((LAV[0] + LAV[1]) / 2, LAV[3] - 500)), "LAVANDERÍA", 1.1, "NOTA", "centro",
                  negrita=True)  # fmt: skip
        lam.texto(m((X_C / 2, -900)), "FRENTE (PISCINA) · SUR", 1.4, "NOTA", "centro")


def planta_fijacion(lam, x, y, f) -> None:
    """Planta de fijación en verdadera magnitud (borde alto arriba), ESC 1:100."""
    k = 1 / 100
    yy = y + (LARGO_MOD + SEP) * k
    for i in range(f["n"]):
        x0 = x + i * (ANCHO_MOD + SEP) * k
        lam.rect(x0, yy - LARGO_MOD * k, ANCHO_MOD * k, LARGO_MOD * k, "MODULO", relleno="#b4e8b0")
    for dr in (RIEL_DESDE_BORDE, LARGO_MOD - RIEL_DESDE_BORDE):
        yr = yy - dr * k
        lam.rect(x - 0.6, yr - 0.3, (f["largo"] + 120) * k, 0.6, "ESTRUCTURA", relleno="#8b5e3c")
        for xa in anclajes(f):
            lam.circulo((x + (xa - f["x0"]) * k, yr), 0.45, "ESTRUCTURA", relleno="#ffffff")
    _cota(lam, (x, yy), (x + f["largo"] * k, yy), f"{f['largo']:.0f}", off=3, h=1.1)
    xr = x + f["largo"] * k
    _cota(lam, (xr, yy - LARGO_MOD * k), (xr, yy), f"{LARGO_MOD:.0f}", off=-3, h=1.1)
    lam.texto((xr + 6, yy + 1), "borde alto (sur)", 1.0, "NOTA")
    lam.texto((xr + 6, yy - 5), f"↓ pendiente {INCL:.0f}° (al norte)", 1.0, "NOTA")
    lam.texto((x, y - 4), "Módulos verticales; 2 rieles (marrón) a 1/4 del largo; anclajes en L "
              "(círculos).", 1.05, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- 3D
def _escena(lam, P, prof, f, dc, ac, enlace, k_=1.0) -> None:
    """Vista desde el sureste: fachada sur, lavandería y teja."""
    lam.polilinea([P(-1500, -2500, 0), P(LAV[1] + 1500, -2500, 0), P(LAV[1] + 1500, Y_C + 1500, 0),
                   P(-1500, Y_C + 1500, 0)], "NOTA", cerrada=True, relleno="#e2e8da")  # fmt: skip

    def cara(pts3, rel, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts3], capa, cerrada=True, relleno=rel)

    # Casa principal: teja (cae al norte), fachada sur (hasta el borde alto)
    cara([(0, 0, Z_ALTO), (X_C, 0, Z_ALTO), (X_C, Y_C, Z_BAJO), (0, Y_C, Z_BAJO)], "#c9653f")
    cara([(0, 0, 0), (X_C, 0, 0), (X_C, 0, Z_ALTO), (0, 0, Z_ALTO)], "#f4f1ea")
    # Lavandería: cara este (con ventanas), cara sur (equipos) y techo plano
    x0, x1, y0, y1 = LAV
    cara([(x1, y0, 0), (x1, y1, 0), (x1, y1, Z_LAV), (x1, y0, Z_LAV)], "#e9e5dc")
    cara([(x0, y0, 0), (x1, y0, 0), (x1, y0, Z_LAV), (x0, y0, Z_LAV)], "#f7f5f0")
    cara([(x0, y0, Z_LAV), (x1, y0, Z_LAV), (x1, y1, Z_LAV), (x0, y1, Z_LAV)], "#d8d8d8")
    # Casa principal: cara este sobre la lavandería (hasta la teja)
    cara([(X_C, y1, 0), (X_C, Y_C, 0), (X_C, Y_C, Z_BAJO), (X_C, y1, z_teja(y1))], "#e9e5dc")
    cara([(X_C, 0, Z_LAV), (X_C, y1, Z_LAV), (X_C, y1, z_teja(y1)), (X_C, 0, Z_ALTO)], "#e9e5dc")
    v0, v1, w0, w1 = VENT
    lam.polilinea([P(x1 + 2, v0, w0), P(x1 + 2, v1, w0), P(x1 + 2, v1, w1), P(x1 + 2, v0, w1)],
                  "NOTA", cerrada=True, relleno="#3f4a52")  # fmt: skip
    for x0m, y0m, x1m, y1m in modulos(f):
        za, zb = z_teja(y0m) + H_MOD, z_teja(y1m) + H_MOD
        lam.polilinea([P(x0m, y0m, za), P(x1m, y0m, za), P(x1m, y1m, zb), P(x0m, y1m, zb)],
                      "MODULO", cerrada=True, relleno="#2f4f7f")  # fmt: skip
        lam.linea(P((x0m + x1m) / 2, y0m, za + 1), P((x0m + x1m) / 2, y1m, zb + 1), "SOMBRA")
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO")):  # fmt: skip
        caja3d(lam, P, EQ[key], col, capa)
    tubo3d(lam, P, dc, 1.5 * k_, "#e74c3c", "DC", abrazadera_mm=1500)
    i_in = next(i for i, q in enumerate(ac) if i > 0 and q[0] < LAV[1] and q[1] > 0)
    tubo3d(lam, P, ac[:i_in], 1.8 * k_, "#2e86de", "AC", abrazadera_mm=1500)
    lam.polilinea([P(*q) for q in ac[i_in - 1 :]], "AC", trazo="discontinuo")  # dentro
    tubo3d(lam, P, enlace, 1.4 * k_, "#2e86de", "AC")
    xc, yc, zc = dc[0]
    caja3d(lam, P, (xc - 60, xc + 60, yc - 60, yc + 60, zc - 60, zc + 60), "#f4f4f4", "EQUIPO")
    for bx in ((PC[0], PC[0] + 40, PC[1] - 250, PC[1] + 250, *Z_PC), AUTO):
        xa, _xb, ya, yb, za, zb = bx
        lam.polilinea([P(xa, ya, za), P(xa, yb, za), P(xa, yb, zb), P(xa, ya, zb)], "EQUIPO",
                      cerrada=True, trazo="discontinuo")  # fmt: skip


def isometrico(lam, area, f, dc, ac, enlace) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (-1500, LAV[1] + 1500) for y in (-2500, Y_C + 1500)
           for z in (0, Z_ALTO + 400)]  # fmt: skip
    cp.VISTA["desde"] = "SE"
    P, prof, _k = _vista((x0 + 3, y0 + 3, w - 6, h - 6), esq, desde="SE")
    _escena(lam, P, prof, f, dc, ac, enlace)
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    mods = modulos(f)
    xm, ym = (mods[0][0] + mods[0][2]) / 2, (mods[0][1] + mods[0][3]) / 2
    rot = [
        (P(xm, ym, z_teja(ym) + H_MOD), "Módulos sobre la teja (caen al norte, 15°)", -1),
        (P(*dc[0]), "Caja de paso, salida string S1.1.1", 1),
        (P(X_DC, Y_EQ, (Z_ALTO + 1500) / 2), 'DC: coraza 1" baja por la esquina', -1),
        (P((inv[0] + inv[1]) / 2, inv[2], (inv[4] + inv[5]) / 2), "Inversor", -1),
        (P((bat[0] + bat[1]) / 2, bat[2], (bat[4] + bat[5]) / 2), "Baterías", -1),
        (P((tab[0] + tab[1]) / 2, tab[2], (tab[4] + tab[5]) / 2), "SmartGuard", 1),
        (P(X_E, (Y_EQ + Y_PASE) / 2, Z_AC), "AC: IMC por los muros", 1),
        (P(X_E, Y_PASE, Z_AC), "Pasamuro a la lavandería", 1),
        (P(AUTO[0], AUTO[2], AUTO[5]), "Autotrafo junto al P.C.", 1),
    ]
    for lado, xcol in ((-1, x0 + 46), (1, x0 + w - 2)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), f"Vista desde el sureste. Teja a {INCL:.0f}° (cae al norte), "
              "borde bajo a 3 m; lavandería a 2,6 m (supuesto). Punteado: dentro. Sin escala.",
              1.3, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_equipos(lam, x, y, d) -> None:
    """Alzado del muro sur de la lavandería y de la cara este desplegada (visto desde el sur),
    ESC 1:75."""
    b = d["bat"]
    k = 1 / 75
    xa, xb = X_C - 600, LAV[1]  # tramo del muro sur dibujado
    Wsur = (xb - xa) * k

    def px(xm, zm):
        return (x + (xm - xa) * k, y + zm * k)

    def pe(ym, zm):  # cara este desplegada a la derecha
        return (x + Wsur + ym * k, y + zm * k)

    q0, q1 = px(X_C, 0), px(xb, Z_LAV)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#f7f5f0")
    q0, q1 = px(xa, 0), px(X_C, Z_ALTO)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#f4f1ea")
    q0, q1 = pe(0, 0), pe(LAV[3], Z_LAV)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#e9e5dc")
    lam.linea(pe(0, 0), pe(0, Z_LAV), "NOTA", "discontinuo")
    v0, v1, w0, w1 = VENT
    q0, q1 = pe(v0, w0), pe(v1, w1)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "NOTA", relleno="#3f4a52")
    W_ = Wsur + LAV[3] * k
    lam.rect(x - 2, y - 1.2, W_ + 4, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto((x + Wsur / 2, y + Z_ALTO * k + 2), "MURO SUR · LAVANDERÍA", 1.2, "NOTA", "centro")
    lam.texto((x + Wsur + LAV[3] * k / 2, y + Z_LAV * k + 2), "CARA ESTE", 1.2, "NOTA", "centro")
    lam.texto((x + 1, y + Z_ALTO * k - 2.5), "casa", 1.0, "NOTA")

    def r(bx, col, capa, t1, t2=""):
        x0, x1, _, _, z0, z1 = bx
        p0, p1 = px(x0, z0), px(x1, z1)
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
    tubo(lam, [px(X_DC, Z_ALTO), px(X_DC, Z_LOSA_DC), px(x_in, Z_LOSA_DC), px(x_in, inv[4])], 1.1,
         "DC", "#f6c9c4", abrazaderas=6)  # fmt: skip
    tubo(lam, [px(X_BAT, bat[5]), px(X_BAT, inv[4])], 0.9, "DC", "#f6c9c4")
    tubo(lam, [px(X_BAT + 80, bat[5]), px(X_BAT + 80, inv[4])], 0.7, "COMUNIC", "#c7eef2")
    tubo(lam, [px(inv[1], 1300), px(tab[0], 1300)], 1.2, "AC", "#cfe0f5")
    xt = tab[0] + 400
    tubo(lam, [px(xt, tab[5]), px(xt, Z_AC), px(xb, Z_AC), pe(Y_PASE, Z_AC)], 1.5, "AC",
         "#cfe0f5", abrazaderas=6)  # fmt: skip
    pm = pe(Y_PASE, Z_AC)
    lam.rect(pm[0] - 1.3, pm[1] - 1.3, 2.6, 2.6, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.3, pm[1] - 1.3), (pm[0] + 1.3, pm[1] + 1.3), "ROJO")
    _caja_texto(lam, (x - 3, y + Z_ALTO * k - 4), ['DC: coraza 1" desde la teja,', "baja por la "
                "esquina de la casa", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05,
                alinear="der")  # fmt: skip
    _guia(lam, px(X_DC, Z_ALTO - 600), (x - 3, y + Z_ALTO * k - 6))
    _caja_texto(lam, (x + W_ + 3, y + Z_LAV * k + 6), [
        "AC: IMC por la corona del muro y la", "cara este hasta el pasamuro",
        "(final de las ventanas) al P.C.",
    ], h=1.05)  # fmt: skip
    _guia(lam, pm, (x + W_ + 3, y + Z_LAV * k + 3))
    _caja_texto(lam, (x - 3, y + 14), ["Enlace inversor ↔ SmartGuard", "(guía Huawei)",
                f"Baterías {b['texto']} (esquemáticas)", f"Inversor {d['inversor_modelo']}"],
                h=1.05, alinear="der")  # fmt: skip
    _guia(lam, px((inv[1] + tab[0]) / 2, 1300), (x - 3, y + 11))


def detalle_punto_conexion(lam, x, y) -> None:
    """Planta de la lavandería: pasamuro al final de las ventanas, autotransformador y P.C. en la
    cara interior del muro este (según foto), ESC 1:60."""
    k = 1 / 60
    x0, x1, y0, y1 = LAV

    def pp(xx, yy):
        return (x + (xx - x0) * k, y + (yy - y0) * k)

    a, b = pp(x0, y0), pp(x1, y1)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#f7f5f0")
    a, b = pp(x0 + 150, y0 + 150), pp(x1 - 150, y1 - 150)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "NOTA", relleno="#ffffff")
    lam.texto(pp((x0 + x1) / 2 - 300, (y0 + y1) / 2), "LAVANDERÍA", 1.3, "NOTA", "centro")
    v0, v1, *_ = VENT
    lam.linea(pp(x1, v0), pp(x1, v1), "AC")
    lam.texto(pp(x1 + 120, (v0 + v1) / 2), "ventanas", 1.0, "NOTA")
    for bx, col, t in ((EQ["baterias"], "#f6e0f6", "BAT."), (EQ["tablero"], "#e6e6e6", "SG")):
        a, b = pp(bx[0], bx[2]), pp(bx[1], bx[3])
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "EQUIPO", relleno=col)
        lam.texto(((a[0] + b[0]) / 2, a[1] - 2), t, 1.0, "TEXTO", "centro", negrita=True)
    a, b = pp(AUTO[0], AUTO[2]), pp(AUTO[1], AUTO[3])
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "EQUIPO", relleno="#fff2cc")
    lam.texto((a[0] - 1, (a[1] + b[1]) / 2), "AT", 1.0, "TEXTO", "der", negrita=True)
    a, b = pp(PC[0] - 40, PC[1] - 250), pp(PC[0], PC[1] + 250)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "EQUIPO", relleno="#ffffff")
    lam.texto((a[0] - 1, (a[1] + b[1]) / 2), "P.C.", 1.0, "ROJO", "der", negrita=True)
    tab = EQ["tablero"]
    pts = [pp(tab[0] + 400, Y_EQ), pp(X_E, Y_EQ), pp(X_E, Y_PASE), pp(x1 - 250, Y_PASE),
           pp(x1 - 250, AUTO[2] + 107)]  # fmt: skip
    tubo(lam, pts, 1.4, "AC", "#cfe0f5")
    tubo(lam, [pp(AUTO[0] + 55, AUTO[2]), pp(AUTO[0] + 55, PC[1] + 250)], 1.0, "AC", "#cfe0f5")
    q = pp(x1, Y_PASE)
    lam.rect(q[0] - 1.2, q[1] - 1.2, 2.4, 2.4, "ROJO", relleno="#ffffff")
    _caja_texto(lam, (pp(x1 + 400, 0)[0], q[1] + 4), ["Pasamuro sellado al final", "de las "
                "ventanas"], h=1.05)  # fmt: skip
    _caja_texto(lam, (pp(x0, 0)[0], y - 8), ["Autotransformador Victron 120/240 V 50 A (IP21)",
                "junto al P.C., en la cara interior del muro este"], h=1.05)  # fmt: skip
    lam.texto((pp(x0, 0)[0], y - 15), "Planta. Ubicación del P.C. según foto del usuario: "
              "verificar en obra.", 1.0, "ROJO")  # fmt: skip
    _norte(lam, pp(x1, y1)[0] + 12, pp(x1, y1)[1])


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    f = hilera(d["modulos"])
    dc, ac, enlace, desc_dc, desc_ac, L = rutas(f)
    obra = distancias(d["proyecto"], str(d["casa"]))  # DC / AC lineales de obra (usuario)
    if obra:
        L["dc_total"], L["ac_total"] = obra
    conj = json.loads((INSUMOS / "morada.json").read_text(encoding="utf-8"))
    titulo = f"CASA {d['casa']} - PARAÍSO DE LA MORADA"
    orient = f"Norte (0°), coplanar {INCL:.0f}° (teja)"
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp) y un inversor "
        f"{d['inversor_modelo']}.",
        f"Módulos verticales en una hilera sobre la teja ({f['n']}), mirando al norte a "
        f"{INCL:.0f}° (la teja cae al norte), sobre riel completo con anclajes en L.",
        "Huawei bifásico: SmartGuard-63A-S0 junto al inversor y autotransformador junto al P.C. "
        "(interior), según el unifilar.",
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 4
    todo = box(-1000, -1800, LAV[1] + 1000, Y_C + 1000)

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
    lam.texto((22, 239.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f} · Cali · 62,78 m²",
              1.4, "NOTA")  # fmt: skip
    mats = [r_ for r_ in materiales_obra(d, L) if "Gabinete IP" not in r_[1]]  # AT en interior
    _resumen(lam, 14, 234, d, modulos(f), ancho=96, orientacion=orient,
             estructura="Riel completo sobre teja")  # fmt: skip
    m = Marco(todo, (112, 120, 140, 110), n_opciones=(125, 150, 200))
    _planta(lam, m, f)
    _norte(lam, 246, 248)
    _escala(lam, 116, 120, m.n)
    _titulo_vista(lam, 116, 114, 2, "Distribución de módulos", f"ESC 1:{m.n}")
    planta_fijacion(lam, 18, 120, f)
    _titulo_vista(lam, 14, 160, 3, "Planta de fijación con riel completo",
                  "ESC 1:100 (cotas en mm)")  # fmt: skip
    tabla_materiales_compacta(lam, 256, 250, mats)
    cerrar(lam, ["Materiales: cableado y canalización sobre la ruta 3D + 10 % de reserva."])

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = Marco(todo, (14, 66, 256, 182), n_opciones=(75, 100, 125))
    _planta(lam, m, f)

    def en_planta(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    reservar(lam, [m(dc[0][:2]), m(PC)])
    ruta_planta(lam, m, en_planta(dc), "DC", "#f6c9c4", "DC-", pos=0.4)
    i_in = next(i for i, q in enumerate(ac) if i > 0 and q[0] < LAV[1] and q[1] > 0)
    ruta_planta(lam, m, en_planta(ac[:i_in]), "AC", "#cfe0f5", "AC-", pos=0.5)
    lam.polilinea([m(q[:2]) for q in ac[i_in - 1 :]], "AC", trazo="discontinuo")
    caja_paso(lam, m(dc[0][:2]), 2.4)
    _norte(lam, 258, 248)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    sfx = " (lineal de obra)" if obra else ""
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" por la teja y baja por la esquina de la casa',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        "Entra por debajo al inversor",
        f"Longitud total DC: {L['dc_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 80), [
        "RUTA AC (azul)", "IMC por la corona del muro sur y la cara este de la lavandería",
        "Pasamuro al final de las ventanas y al P.C. con el autotransformador (punteado)",
        "Alimentadores según el unifilar (Huawei bifásico, 6 AWG)",
        f"Longitud total AC: {L['ac_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, "Baja por la esquina de la casa")
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 172, 186), f, dc, ac, enlace)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    detalle_equipos(lam, 262, 176, d)
    _titulo_vista(lam, 222, 248, 2, "Equipos en el muro sur de la lavandería", "ESC 1:75")
    detalle_punto_conexion(lam, 270, 96)
    _titulo_vista(lam, 222, 152, 3, "Llegada al P.C. (planta de la lavandería)", "ESC 1:60")
    cerrar(lam, ["Alimentadores AC en 6 AWG Cu según el unifilar (Huawei bifásico)."])

    # --- Hoja 4 ----------------------------------------------------------------------------
    lam = nueva(4, "DET", "Detalles de estructura sobre teja y rutas DC / AC")
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, "Corte por un anclaje", "ESC 1:5 (esquemático)")
    corte_teja(lam, 24, 170)

    def escena(lam_, P, prof, k_):
        _escena(lam_, P, prof, f, dc, ac, enlace, k_)

    def vista(area, pts):
        return _vista(area, pts, desde="SE")

    _titulo_vista(lam, 16, 146, 2, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (14, 58, 196, 84), dc, desc_dc, "dc", vista, escena, NOTAS_RUTA["dc"][:5],
                 obra=obra and obra[0])  # fmt: skip
    _titulo_vista(lam, 214, 146, 3, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", vista, escena, [
        "C1 a C{nc}: {nc} curvas IMC de 90° (fabricadas).",
        "Uniones cada 3 m; abrazaderas cada 1,5 m",
        "y a 30 cm de cada curva y de cada caja.",
        "Pasamuro sellado al entrar a la lavandería.",
        "Recorrido interior: verificar en obra.",
    ], obra=obra and obra[1])  # fmt: skip
    cerrar(lam, [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "No pisar la teja fuera de las cobijas; reponer las tejas rotas.",
    ])  # fmt: skip
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_morada")
    p.add_argument("excel", type=Path)
    p.add_argument("--casa", default="31")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    casas = pvsyst.leer_casas(args.excel)
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan(casas, modulo)
    sel = [(c, f) for c, f in zip(casas, filas, strict=True)
           if "MORADA" in _slug(c["proyecto"])
           and _slug(str(c["casa"])) == _slug(args.casa)]  # fmt: skip
    if not sel:
        print("Casa no encontrada en Paraíso de la Morada.")
        return 1
    d = datos_casa(*sel[0], bib)
    lams = laminas(d, args.fecha, _disenador())
    ruta = a_pdf(lams, SALIDA / f"PRO-ELE-MORADA-C{_slug(args.casa)}-PLANOS.pdf")
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
