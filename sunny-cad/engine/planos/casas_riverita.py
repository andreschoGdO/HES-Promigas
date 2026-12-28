"""Planos de la casa 3 del condominio La Riverita (Cali): teja a un agua sobre muros de ladrillo.

Hojas: 1) localización, distribución de módulos, planta de fijación y materiales; 2) rutas DC y AC
en planta; 3) esquema 3D, equipos en el muro lateral y recorrido hasta el P.C.; 4) corte por un
anclaje de la teja y rutas DC / AC ampliadas.

Geometría (usuario, 2026-12-23): contorno medido en Maps (145,89 m², 51,01 m de perímetro), llevado
a ángulos rectos. Un agua que cae hacia el fondo (azimut 331°); el muro lateral oeste es alto en la
calle y baja con la teja. Contra ese muro se apoya el volumen bajo vecino; los equipos van en el
tramo libre entre ese volumen y la calle, en el patio al que bajan unas gradas (foto 4): inversor
sobre las baterías y SmartGuard; autotransformador en gabinete IP bajo los medidores (usuario). La
condensadora existente se reubica (usuario). DC: baja del borde de la teja al parapeto del volumen
bajo y por la esquina (trazo verde, foto 2). AC: pasamuro, canaleta bajo el techo y P.C. en la
cocina (usuario). Supuestos en `SUPUESTOS`.

Marco de la vivienda: x a lo largo de la calle (azimut 61°), y hacia el fondo (azimut 331°); origen
en la esquina del muro lateral con la calle; z = 0 en la calle.

Uso: python -m engine.planos.casas_riverita [--casa 3] [--fecha AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from typing import Any

from shapely.geometry import Polygon, box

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
    _guia,
    _largos,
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
    codigo_plano,
    datos_cajetin,
    datos_casa,
    laminas_casa,
)
from engine.simulacion import pvsyst

# ------------------------------------------------------------------------------- vivienda (mm)
AZ_Y = 331.0  # azimut de +y: hacia dónde cae la teja (Maps)
X_TEJA, Y_FONDO = 9600.0, 11800.0  # ancho del agua y fondo
X_G, Y_CALLE = 2650.0, -1950.0  # la fachada avanza hacia la calle desde x = X_G
ALA = (X_TEJA, 12400.0, 5200.0, Y_FONDO)  # volumen lateral del fondo (foto 1), más bajo
CONTORNO = Polygon([(0, 0), (X_G, 0), (X_G, Y_CALLE), (X_TEJA, Y_CALLE), (X_TEJA, ALA[2]),
                    (ALA[1], ALA[2]), (ALA[1], Y_FONDO), (0, Y_FONDO)])  # fmt: skip
TEJA = [(0, 0), (X_G, 0), (X_G, Y_CALLE), (X_TEJA, Y_CALLE), (X_TEJA, Y_FONDO), (0, Y_FONDO)]
INCL = 15.0  # supuesto
TAN, COS = math.tan(math.radians(INCL)), math.cos(math.radians(INCL))
Z_ALTO = 7900.0  # teja en la esquina de la calle, y = 0 (estimado en la foto 2)
Z_ALA = 5000.0
X_REMATE = 5900.0  # remate a lo largo de la pendiente (Maps)
VOL = (0.0, 1150.0, 4700.0, 7400.0)  # volumen de ladrillo sobre la teja (fotos 2 y 5)
DUCTO = (3650.0, 5450.0, 250.0)  # objeto claro sobre la teja (Maps)
# Volumen bajo contra el muro lateral (foto 2): su fachada define la esquina de la bajante
Y_ESQ, Z_BAJO, X_BAJO = 4270.0, 4000.0, -4200.0
Z_PAT = -900.0  # patio de los equipos, unas 5 gradas bajo la calle (foto 4)
Y_GRADA = 1900.0  # las gradas van de la calle (y = 0) hasta aquí
Z_TECHO = 2400.0  # techo del 1° piso

# Módulos verticales en dos filas de 3, junto al muro lateral y sin tocar el remate ni el ducto
X_MOD, Y_MOD, SEP = 1300.0, 350.0, 20.0
H_MOD = 160.0  # cara superior del módulo sobre la teja (supuesto)
RIEL_DESDE_BORDE = LARGO_MOD / 4
PASO_ANCLAJE = 1200.0

# Equipos sobre la cara exterior del muro (x < 0); a = distancia desde la esquina hacia la calle.
# Fichas: SUN2000-10K-LC0 425 × 376,5 × 150; SmartGuard 485 × 355 × 150; Victron 460 × 214 × 110
# dentro de un gabinete IP; baterías LUNA2000-7-E1 y gabinete esquemáticos.
A_EQ = {"ventana": (400.0, 800.0), "baterias": (950.0, 1620.0), "inversor": (1072.5, 1497.5),
        "tablero": (1720.0, 2205.0), "auto": (3100.0, 3400.0),
        "medidores": (2950.0, 3750.0)}  # fmt: skip
Z_EQ = {"ventana": (1700.0, 2600.0), "baterias": (0.0, 900.0), "inversor": (1300.0, 1676.5),
        "tablero": (1300.0, 1655.0), "auto": (1400.0, 1960.0),
        "medidores": (2200.0, 2800.0)}  # sobre el patio  # fmt: skip
FONDO_EQ = {"ventana": 0.0, "baterias": 220.0, "inversor": 150.0, "tablero": 150.0, "auto": 250.0,
            "medidores": 200.0}  # fmt: skip
EQ = {k: (-FONDO_EQ[k], 0.0, Y_ESQ - A_EQ[k][1], Y_ESQ - A_EQ[k][0], Z_PAT + Z_EQ[k][0],
          Z_PAT + Z_EQ[k][1]) for k in A_EQ}  # fmt: skip
X_E = -90.0  # eje de las tuberías sobre el muro
Y_DC = Y_ESQ + 180  # la DC pasa el borde de la teja detrás de la fachada del volumen bajo
A_BAJ = 110.0  # bajante DC junto a la esquina
Z_DC = Z_PAT + 1180  # la DC llega bajo el inversor, sobre las baterías
A_IN = A_EQ["inversor"][0] + 110  # entrada DC
Z_ENL = Z_PAT + 1040  # enlace inversor ↔ SmartGuard
Z_SG = Z_PAT + 1480  # del SmartGuard al autotransformador
A_AT = 3250.0
Z_AT = Z_PAT + 2080  # sale del gabinete, bajo los medidores
A_PASE = 2700.0
Z_PASE = 2300.0  # pasamuro bajo el techo del 1° piso
X_PC, Y_PC = 3600.0, 3000.0  # P.C. en la cocina (supuesto)
Z_PC = (1300.0, 1900.0)
SUPUESTOS = [
    "Contorno medido en Maps (145,89 m²) llevado a ángulos rectos. Supuestos según fotos: "
    "pendiente 15°, alturas, patio 0,9 m bajo la calle, techo del 1° piso y posición del P.C.",
    "Reubicar la condensadora de aire del patio (usuario). Anclajes en L y tornillería según el "
    "fabricante; reponer la teja y sellar cada perforación.",
]


def z_teja(y: float) -> float:
    """Cota de la teja: alta en la calle, cae hacia el fondo (+y)."""
    return Z_ALTO - y * TAN


def en_muro(a: float, z: float, x: float = X_E) -> tuple[float, float, float]:
    return (x, Y_ESQ - a, z)


def modulos(n: int) -> list[tuple[float, float, float, float]]:
    """Módulos (x0, y0, x1, y1) en dos filas, de la fila baja (cerca de la bajante) a la alta."""
    por_fila = math.ceil(n / 2)
    prof, paso = LARGO_MOD * COS, ANCHO_MOD + SEP
    out = []
    for i in range(n):
        fila, col = divmod(i, por_fila)
        if fila % 2:  # serpentina
            col = por_fila - 1 - col
        x0 = X_MOD + col * paso
        y0 = Y_MOD + (1 - fila) * (prof + SEP)
        out.append((x0, y0, x0 + ANCHO_MOD, y0 + prof))
    libre = box(MARGEN, Y_MOD, X_REMATE - MARGEN, Y_FONDO).difference(box(*VOL[::2], *VOL[1::2]))
    if not all(libre.buffer(1).contains(box(*m_)) for m_ in out):
        raise ValueError(f"no caben {n} módulos junto al muro lateral")
    return out


MARGEN = 300.0


def filas_mod(mods) -> list[tuple[float, float, float, float]]:
    """(x0, x1, y0, y1) de cada fila."""
    ys = sorted({m_[1] for m_ in mods}, reverse=True)
    grupos = [[m_ for m_ in mods if m_[1] == y] for y in ys]
    return [(min(m_[0] for m_ in g), max(m_[2] for m_ in g), g[0][1], g[0][3]) for g in grupos]


def anclajes(x0: float, x1: float) -> list[float]:
    a, b = x0 + 200, x1 - 200
    k = max(1, math.ceil((b - a) / PASO_ANCLAJE))
    return [a + (b - a) * i / k for i in range(k + 1)]


def rutas(mods):
    """Rutas 3D (mm). La AC se parte en el pasamuro: L["n_ext"] puntos van por fuera."""
    xc = X_MOD - 200
    zc = z_teja(Y_DC) + 80
    inv, tab = EQ["inversor"], EQ["tablero"]
    dc = [
        (xc, Y_DC, zc),
        (X_E, Y_DC, zc),
        (X_E, Y_DC, Z_BAJO + 150),
        en_muro(A_BAJ, Z_BAJO + 150),
        en_muro(A_BAJ, Z_DC),
        en_muro(A_IN, Z_DC),
        en_muro(A_IN, inv[4]),
    ]
    desc_dc = [
        "Caja de paso del arreglo, por la teja al muro lateral",
        "Pasa el borde y baja al volumen bajo",
        "Sobre el parapeto hasta la esquina",
        "Baja por la esquina al patio",
        "Por el muro, bajo la ventana, al inversor",
        "Entra por debajo al inversor",
    ]
    ac = [
        en_muro(A_EQ["tablero"][1], Z_SG),
        en_muro(A_AT, Z_SG),
        en_muro(A_AT, Z_AT),
        en_muro(A_PASE, Z_AT),
        en_muro(A_PASE, Z_PASE),
        en_muro(A_PASE, Z_PASE, 250.0),
    ]
    n_ext = len(ac)
    ac += [(X_PC, Y_ESQ - A_PASE, Z_PASE), (X_PC, Y_PC, Z_PASE), (X_PC, Y_PC, Z_PC[1])]
    desc_ac = [
        "Del SmartGuard al autotransformador",
        "Por el autotransformador; sale por arriba",
        "Bajo los medidores, hacia el pasamuro",
        "Sube junto a los medidores",
        "Pasamuro al interior",
        "Canaleta bajo el techo del 1° piso",
        "Canaleta bajo el techo hasta la cocina",
        "Baja al P.C.",
    ]
    a_enl = (A_EQ["inversor"][1] - 80, A_EQ["tablero"][0] + 100)
    enlace = [en_muro(a_enl[0], inv[4]), en_muro(a_enl[0], Z_ENL), en_muro(a_enl[1], Z_ENL),
              en_muro(a_enl[1], tab[4])]  # fmt: skip
    fs = filas_mod(mods)
    n_anc = sum(2 * len(anclajes(f[0], f[1])) for f in fs)
    l_ext, l_int = sum(_largos(ac[:n_ext])), sum(_largos(ac[n_ext - 1 :]))
    enl = sum(_largos(enlace))
    L = {
        "n_ext": n_ext,
        "dc_total": sum(_largos(dc)),
        "ac_total": l_ext + l_int + enl,
        "ac_nuevo": l_ext + enl,
        "ac_ext": l_ext,
        "canaleta_m": l_int,
        "canaleta_acc": 4,
        "dc_vertical": (zc - Z_DC) / 1000,
        "curvas_ac": n_ext - 2 + 2,
        "ubic_bat": "En el patio, contra el muro lateral",
        "obs_ac": "Muro lateral hasta el pasamuro",
        "estructura": {"fila_m": sum(f[1] - f[0] for f in fs) / 1000},
        "filas_estructura": [
            ("ESTRUCTURA RIEL", "Riel de aluminio para módulos", "m",
             math.ceil(sum(2 * (f[1] - f[0] + 120) for f in fs) / 1000), "2 rieles por fila"),
            ("", "Anclaje en L para teja (varilla roscada)", "und", n_anc,
             f"c/ ≤ {PASO_ANCLAJE / 1000:.1f} m por riel"),
            ("", "Mid clamp (con grounding)", "und", 2 * (len(mods) - len(fs)), ""),
            ("", "End clamp (con grounding)", "und", 4 * len(fs), ""),
            ("", "Grounding lug para estructura", "und", 2 * len(fs), ""),
            ("", "Sellante / cinta butílica para la teja", "und", 2, "Perforaciones"),
        ],
    }  # fmt: skip
    if len(desc_dc) != len(dc) - 1 or len(desc_ac) != len(ac) - 1:
        raise ValueError("las descripciones no coinciden con los tramos")
    return dc, ac, enlace, desc_dc, desc_ac, L


# ------------------------------------------------------------------------------- planta
def _norte(lam, x, y) -> None:
    """Flecha del norte en el marco de la vivienda (+y apunta al azimut AZ_Y)."""
    t = math.radians(AZ_Y)
    ux, uy = -math.sin(t), math.cos(t)

    def q(a, b):
        return (x + a * ux + b * uy, y + a * uy - b * ux)

    lam.polilinea([q(4, 0), q(-3, 2.5), q(-1, 0), q(-3, -2.5)], "TEXTO", True, "#000000")
    lam.texto(q(7, 0), "N", 2.2, "TEXTO", "centro", negrita=True)


def _planta(lam, m: Marco, mods, equipos=True) -> None:
    def rect(x0, x1, y0, y1, capa, rel, trazo="continuo"):
        lam.polilinea([m(q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], capa,
                      cerrada=True, relleno=rel, trazo=trazo)  # fmt: skip

    rect(X_BAJO, 0, Y_ESQ, Y_FONDO, "NOTA", "#efe9e1")  # volumen bajo
    rect(-1300, 0, Y_GRADA, Y_ESQ, "NOTA", "#e6e6e2")  # patio de equipos
    for i in range(5):
        rect(-1300, 0, Y_GRADA * i / 5, Y_GRADA * (i + 1) / 5, "NOTA", "#f1f1ee")
    lam.polilinea([m(q) for q in TEJA], "CUBIERTA", cerrada=True, relleno="#ead7c8")
    rect(*ALA, "CUBIERTA", "#e3ddd4")
    lam.linea(m((X_REMATE, Y_CALLE)), m((X_REMATE, Y_FONDO)), "CUBIERTA")
    rect(*VOL, "CUBIERTA", "#cf8d6f")
    lam.circulo(m(DUCTO[:2]), DUCTO[2] / m.n, "CUBIERTA", relleno="#ffffff")
    for i, (x0, y0, x1, y1) in enumerate(mods, 1):
        rect(x0, x1, y0, y1, "MODULO", "#b4e8b0")
        c = m(((x0 + x1) / 2, y0 + 0.24 * (y1 - y0)))  # lejos de la ruta interior (punteada)
        lam.texto((c[0], c[1] + 0.8), f"1.1.1.{i}", 1.0, "TEXTO", "centro", negrita=True)
        lam.texto((c[0], c[1] - 1.2), "595 Wp", 0.8, "TEXTO", "centro")
    for k, col in (("baterias", "#f0c9f0"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a"),
                   ("auto", "#fff2cc")):  # fmt: skip
        rect(*EQ[k][:4], "EQUIPO", col)
    lam.circulo(m((X_PC, Y_PC)), 1.0, "ROJO", relleno="#c00000")
    lam.texto(m((7750, 8600)), "TEJA A UN AGUA", 1.2, "NOTA", "centro", negrita=True)
    lam.texto(m((7750, 7800)), f"↑ cae al fondo ({INCL:.0f}°)", 1.1, "NOTA", "centro")
    cx = (ALA[0] + ALA[1]) / 2
    lam.texto(m((cx, 8900)), "volumen", 1.0, "NOTA", "centro")
    lam.texto(m((cx, 8300)), "lateral", 1.0, "NOTA", "centro")
    lam.texto(m((X_BAJO / 2, 9000)), "VOLUMEN BAJO", 1.0, "NOTA", "centro")
    lam.texto(m((-1450, 3000)), "patio de equipos", 0.9, "NOTA", "der")
    lam.texto(m((-1450, 900)), "gradas", 0.9, "NOTA", "der")
    lam.texto(m((6100, Y_CALLE - 700)), "CALLE (GARAJES)", 1.2, "NOTA", "centro")
    lam.texto(m((4800, Y_FONDO + 400)), "FONDO (JARDÍN)", 1.2, "NOTA", "centro")


def planta_fijacion(lam, x, y, mods) -> None:
    """Planta de fijación en verdadera magnitud (borde alto arriba), ESC 1:100."""
    k = 1 / 100
    fs = filas_mod(mods)[::-1]  # la fila alta (calle) arriba
    alto = len(fs) * LARGO_MOD + (len(fs) - 1) * SEP
    for j, (fx0, fx1, y0, _y1) in enumerate(fs):
        yb = y + (alto - (j + 1) * LARGO_MOD - j * SEP) * k
        for m_ in (m_ for m_ in mods if m_[1] == y0):
            lam.rect(x + (m_[0] - fx0) * k, yb, ANCHO_MOD * k, LARGO_MOD * k, "MODULO",
                     relleno="#b4e8b0")  # fmt: skip
        for dr in (RIEL_DESDE_BORDE, LARGO_MOD - RIEL_DESDE_BORDE):
            lam.rect(x - 0.6, yb + dr * k - 0.3, (fx1 - fx0 + 120) * k, 0.6, "ESTRUCTURA",
                     relleno="#8b5e3c")  # fmt: skip
            for xa in anclajes(fx0, fx1):
                lam.circulo((x + (xa - fx0) * k, yb + dr * k), 0.45, "ESTRUCTURA",
                            relleno="#ffffff")  # fmt: skip
    ancho = fs[0][1] - fs[0][0]
    _cota(lam, (x, y + alto * k), (x + ancho * k, y + alto * k), f"{ancho:.0f}", off=3, h=1.1)
    xr = x + ancho * k
    _cota(lam, (xr, y), (xr, y + alto * k), f"{alto:.0f}", off=-3, h=1.1)
    lam.texto((xr + 8, y + alto * k - 3), "borde alto (calle)", 1.0, "NOTA")
    lam.texto((xr + 8, y + 2), f"↓ cae al fondo ({INCL:.0f}°)", 1.0, "NOTA")
    lam.texto((x, y - 4), "2 rieles por fila (marrón) a 1/4 del largo;", 1.05, "NOTA")
    lam.texto((x, y - 6.5), "anclajes en L (círculos).", 1.05, "NOTA")


# ------------------------------------------------------------------------------- 3D
def _escena(lam, P, prof, mods, dc, ac, enlace, n_ext, k_=1.0) -> None:
    """Vista desde la calle, del lado del muro lateral (−x, −y), como la foto 2."""

    def cara(pts3, rel, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts3], capa, cerrada=True, relleno=rel)

    lad, lad2 = "#d08a6a", "#c67c5b"  # ladrillo: fachadas a la calle y muros laterales
    x0, x1, y0, y1 = X_BAJO - 600, ALA[1] + 600, Y_CALLE - 2600, Y_FONDO + 600
    cara([(x0, 0, Z_PAT), (x1, 0, Z_PAT), (x1, y1, Z_PAT), (x0, y1, Z_PAT)], "#dfe8d6", "NOTA")
    cara([(x0, y0, 0), (x1, y0, 0), (x1, 0, 0), (x0, 0, 0)], "#e8d5cb", "NOTA")  # calle
    # volumen lateral del fondo (lo tapa el agua casi por completo)
    a0, a1, b0, b1 = ALA
    cara([(a0, b0, 0), (a1, b0, 0), (a1, b0, Z_ALA), (a0, b0, Z_ALA)], lad)
    cara([(a0, b0, Z_ALA), (a1, b0, Z_ALA), (a1, b1, Z_ALA), (a0, b1, Z_ALA)], "#e3ddd4")
    # muro lateral (cae con la teja), fachadas a la calle y teja
    cara([(0, 0, 0), (0, 0, Z_PAT), (0, Y_FONDO, Z_PAT), (0, Y_FONDO, z_teja(Y_FONDO)),
          (0, 0, z_teja(0))], lad2)  # fmt: skip
    cara([(0, 0, 0), (X_G, 0, 0), (X_G, 0, z_teja(0)), (0, 0, z_teja(0))], lad)
    zc = z_teja(Y_CALLE)
    cara([(X_G, Y_CALLE, 0), (X_G, 0, 0), (X_G, 0, z_teja(0)), (X_G, Y_CALLE, zc)], lad2)
    cara([(X_G, Y_CALLE, 0), (X_TEJA, Y_CALLE, 0), (X_TEJA, Y_CALLE, zc), (X_G, Y_CALLE, zc)], lad)
    for xa, xb, yy in ((250, 2400, 0), (3100, 5700, Y_CALLE)):  # garajes y ventanas (foto 2)
        yy -= 5
        cara([(xa, yy, 0), (xb, yy, 0), (xb, yy, 2300), (xa, yy, 2300)], "#4a4a4a", "NOTA")
        xm = (xa + xb) / 2
        cara([(xm - 700, yy, 3300), (xm + 700, yy, 3300), (xm + 700, yy, 5000),
              (xm - 700, yy, 5000)], "#cfdbe3", "NOTA")  # fmt: skip
    cara([(x, y, z_teja(y)) for x, y in TEJA], "#b9694a")
    lam.linea(P(X_REMATE, Y_CALLE, zc), P(X_REMATE, Y_FONDO, z_teja(Y_FONDO)), "CUBIERTA")
    caja3d(lam, P, (*VOL, z_teja(VOL[3]), z_teja(VOL[2]) + 250), "#cf8d6f", "CUBIERTA")
    # volumen bajo contra el muro
    cara([(X_BAJO, Y_ESQ, Z_PAT), (X_BAJO, Y_FONDO, Z_PAT), (X_BAJO, Y_FONDO, Z_BAJO),
          (X_BAJO, Y_ESQ, Z_BAJO)], lad2)  # fmt: skip
    cara([(X_BAJO, Y_ESQ, Z_PAT), (0, Y_ESQ, Z_PAT), (0, Y_ESQ, Z_BAJO), (X_BAJO, Y_ESQ, Z_BAJO)],
         lad)  # fmt: skip
    cara([(X_BAJO, Y_ESQ, Z_BAJO), (0, Y_ESQ, Z_BAJO), (0, Y_FONDO, Z_BAJO),
          (X_BAJO, Y_FONDO, Z_BAJO)], "#e3ddd4")  # fmt: skip
    for i in range(4, -1, -1):  # gradas de la calle al patio
        caja3d(lam, P, (-1300, 0, Y_GRADA * i / 5, Y_GRADA * (i + 1) / 5, Z_PAT, -150 * (i + 1)),
               "#d5d5d0", "NOTA")  # fmt: skip
    for mx0, my0, mx1, my1 in sorted(mods, key=lambda q: -(q[0] + q[1])):
        za, zb = z_teja(my0) + H_MOD, z_teja(my1) + H_MOD
        cara([(mx0, my0, za), (mx1, my0, za), (mx1, my1, zb), (mx0, my1, zb)], "#2f4f7f", "MODULO")
        xm = (mx0 + mx1) / 2
        lam.linea(P(xm, my0, za), P(xm, my1, zb), "SOMBRA")
    v = EQ["ventana"]
    cara([(-3, v[2], v[4]), (-3, v[3], v[4]), (-3, v[3], v[5]), (-3, v[2], v[5])], "#3f4a52",
         "NOTA")  # fmt: skip
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO"), ("medidores", "#f4f4f4", "NOTA"),
                           ("auto", "#fff2cc", "EQUIPO")):  # fmt: skip
        caja3d(lam, P, EQ[key], col, capa)
    tubo3d(lam, P, dc, 1.3 * k_, "#e74c3c", "DC", abrazadera_mm=1500)
    tubo3d(lam, P, enlace, 1.0 * k_, "#2e86de", "AC")
    tubo3d(lam, P, ac[1 : n_ext - 1], 1.3 * k_, "#2e86de", "AC", abrazadera_mm=1500)
    tubo3d(lam, P, ac[:2], 1.3 * k_, "#2e86de", "AC")
    caja3d(lam, P, EQ["auto"], "#fff2cc", "EQUIPO")  # la tubería entra al gabinete
    lam.polilinea([P(*q) for q in ac[n_ext - 2 :]], "AC", trazo="discontinuo")  # dentro
    x_, y_, z_ = dc[0]
    caja3d(lam, P, (x_ - 60, x_ + 60, y_ - 60, y_ + 60, z_ - 60, z_ + 60), "#f4f4f4", "EQUIPO")
    lam.polilinea([P(X_PC, Y_PC - 200, Z_PC[0]), P(X_PC, Y_PC + 200, Z_PC[0]),
                   P(X_PC, Y_PC + 200, Z_PC[1]), P(X_PC, Y_PC - 200, Z_PC[1])], "EQUIPO",
                  cerrada=True, trazo="discontinuo")  # fmt: skip


def isometrico(lam, area, mods, dc, ac, enlace, n_ext) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (X_BAJO - 600, ALA[1] + 600) for y in (Y_CALLE - 2600, Y_FONDO + 600)
           for z in (Z_PAT, z_teja(Y_FONDO))]  # fmt: skip
    cp.VISTA["desde"] = "SO"
    P, prof, _k = _vista((x0 + 3, y0 + 8, w - 6, h - 11), esq, desde="SO")
    _escena(lam, P, prof, mods, dc, ac, enlace, n_ext)

    def c_(k):
        b = EQ[k]
        return P(b[0], (b[2] + b[3]) / 2, (b[4] + b[5]) / 2)

    md = mods[-1]
    rot = [
        (P((md[0] + md[2]) / 2, (md[1] + md[3]) / 2, z_teja((md[1] + md[3]) / 2) + H_MOD),
         "Módulos coplanares sobre la teja", 1),
        (P(*dc[0]), "Caja de paso, salida string S1.1.1", -1),
        (P(X_E, Y_ESQ - A_BAJ, 2600), 'DC: coraza 1" baja por la esquina', -1),
        (c_("inversor"), "Inversor (sobre las baterías)", -1),
        (c_("baterias"), "Baterías", -1),
        (c_("tablero"), "SmartGuard-63A-S0", -1),
        (c_("medidores"), "Medidores existentes", 1),
        (c_("auto"), "Autotransformador (gabinete IP)", 1),
        (P(X_E, Y_ESQ - A_PASE, Z_PASE), "AC: pasamuro", 1),
        (P(X_PC, Y_PC, Z_PC[0]), "P.C. en la cocina (dentro)", 1),
    ]  # fmt: skip
    for lado, xcol in ((-1, x0 + 46), (1, x0 + w - 42)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        # a la derecha, los rótulos van sobre la calle, lejos de la casa
        tope = y0 + 40 if lado > 0 else None
        y_prev = None
        for i, (p, t) in enumerate(items):
            if lado > 0 and i > 0:
                yq = min(tope, p[1]) if y_prev is None or y_prev > tope else y_prev - 6.5
            else:
                yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), f"Vista desde la calle, lado del muro lateral. Pendiente "
              f"{INCL:.0f}° y alturas supuestas. Punteado: dentro de la casa. Sin escala.", 1.3,
              "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_equipos(lam, x, y, d) -> None:
    """Alzado del muro lateral visto desde afuera: la esquina con el volumen bajo a la izquierda y
    la calle a la derecha (foto 4), ESC 1:50."""
    b = d["bat"]
    k = 1 / 50
    z1 = 2650.0

    def px(a, z):
        return (x + a * k, y + (z - Z_PAT) * k)

    def rect(a0, a1, za, zb, capa, col, trazo="continuo"):
        p, q = px(a0, za), px(a1, zb)
        lam.rect(p[0], p[1], q[0] - p[0], q[1] - p[1], capa, relleno=col, trazo=trazo)
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    rect(0, Y_ESQ, Z_PAT, z1, "CUBIERTA", "#f0d9cd")
    rect(-300, 0, Z_PAT, z1, "CUBIERTA", "#e3ddd4")  # volumen bajo, en corte
    lam.rect(x - 6, y - 1.2, (Y_ESQ - Y_GRADA + 300) * k, 1.2, "CUBIERTA", relleno="#bdbdbd")
    a_g = Y_ESQ - Y_GRADA
    for i in range(5):  # gradas hacia la calle
        rect(a_g + Y_GRADA * i / 5, a_g + Y_GRADA * (i + 1) / 5, Z_PAT, Z_PAT + 180 * (i + 1),
             "NOTA", "#d5d5d0")  # fmt: skip
    rect(a_g + 100, Y_ESQ, Z_PAT, Z_PAT + 1200, "NOTA", None, "discontinuo")  # murete (foto 4)
    lam.texto(px(a_g + 150, Z_PAT + 1070), "murete", 0.85, "NOTA")
    lam.texto((x + Y_ESQ * k / 2, y + (z1 - Z_PAT) * k + 2), "MURO LATERAL (LADRILLO)", 1.1,
              "NOTA", "centro")  # fmt: skip
    lam.texto((x + 1, y - 3.6), "Patio de equipos (−0,90 m)", 0.95, "NOTA")
    lam.texto(px(Y_ESQ, Z_PAT - 180), "calle →", 0.95, "NOTA", "der")
    for key, col, capa, t1, t2 in (
        ("ventana", "#3f4a52", "NOTA", "", ""),
        ("baterias", "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód."),
        ("inversor", "#e9eef3", "AC", "INV.", ""),
        ("tablero", "#e6e6e6", "EQUIPO", "SG", ""),
        ("medidores", "#ffffff", "NOTA", "medidores", "existentes"),
    ):
        c = rect(*A_EQ[key], EQ[key][4], EQ[key][5], capa, col)
        if t1:
            lam.texto((c[0], c[1] + (0.9 if t2 else 0)), t1, 1.0, "TEXTO", "centro", negrita=True)
        if t2:
            lam.texto((c[0], c[1] - 1.3), t2, 0.85, "TEXTO", "centro")
    inv, tab = EQ["inversor"], EQ["tablero"]
    tubo(lam, [px(A_BAJ, z1), px(A_BAJ, Z_DC), px(A_IN, Z_DC), px(A_IN, inv[4])], 1.0, "DC",
         "#f6c9c4", abrazaderas=8)  # fmt: skip
    a1, a2 = A_EQ["inversor"][1] - 80, A_EQ["tablero"][0] + 100
    tubo(lam, [px(a1, inv[4]), px(a1, Z_ENL), px(a2, Z_ENL), px(a2, tab[4])], 1.0, "AC", "#cfe0f5")
    a_b = (A_IN + a1) / 2
    tubo(lam, [px(a_b, EQ["baterias"][5]), px(a_b, inv[4])], 0.8, "DC", "#f6c9c4")
    tubo(lam, [px(A_EQ["tablero"][1], Z_SG), px(A_EQ["auto"][0], Z_SG)], 1.2, "AC", "#cfe0f5",
         abrazaderas=8)  # fmt: skip
    tubo(lam, [px(A_AT, EQ["auto"][5]), px(A_AT, Z_AT), px(A_PASE, Z_AT), px(A_PASE, Z_PASE)], 1.2,
         "AC", "#cfe0f5")  # fmt: skip
    c = rect(*A_EQ["auto"], EQ["auto"][4], EQ["auto"][5], "EQUIPO", "#fff2cc")
    lam.texto(c, "AT", 1.0, "TEXTO", "centro", negrita=True)
    pm = px(A_PASE, Z_PASE)
    lam.rect(pm[0] - 1.1, pm[1] - 1.1, 2.2, 2.2, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.1, pm[1] - 1.1), (pm[0] + 1.1, pm[1] + 1.1), "ROJO")
    xl, xr = x - 9, x + Y_ESQ * k + 3
    _caja_texto(lam, (xl, y + 66), ['DC: coraza 1" desde', "la teja, por la esquina",
                "con el volumen bajo"], h=1.0, alinear="der")  # fmt: skip
    _guia(lam, px(A_BAJ, 2100), (xl, y + 63))
    _caja_texto(lam, (xl, y + 30), [f"Inversor {d['inversor_modelo']}", f"{b['texto']}",
                "(reubicar la condensadora)"], h=1.0, alinear="der")  # fmt: skip
    _guia(lam, px(A_EQ["baterias"][0] + 60, Z_PAT + 500), (xl, y + 27))
    _caja_texto(lam, (xr, y + 70), ["AC: pasamuro bajo el", "techo del 1° piso (+2,30 m)",
                "a la cocina"], h=1.0)  # fmt: skip
    _guia(lam, pm, (xr, y + 67))
    _caja_texto(lam, (xr, y + 40), ["Autotransformador Victron", "120/240 V 50 A (IP21) en",
                "gabinete IP, bajo los medidores"], h=1.0)  # fmt: skip
    _guia(lam, px(A_EQ["auto"][1] - 40, EQ["auto"][4] + 80), (xr, y + 37))
    _caja_texto(lam, (xr, y + 26), ["SmartGuard al autotrafo:", "IMC sobre el murete"], h=1.0)
    _guia(lam, px(2500, Z_SG), (xr, y + 23.5))


def detalle_punto_conexion(lam, x, y) -> None:
    """Recorrido interior desplegado: pasamuro, canaleta bajo el techo y P.C. junto a la torre de
    hornos de la cocina (foto 3), ESC 1:60."""
    k = 1 / 60
    l1 = X_PC
    l2 = Y_PC - (Y_ESQ - A_PASE)
    ancho = l1 + l2 + 1900

    def px(s, z):
        return (x + s * k, y + z * k)

    def rect(s0, s1, za, zb, capa, col):
        p, q = px(s0, za), px(s1, zb)
        lam.rect(p[0], p[1], q[0] - p[0], q[1] - p[1], capa, relleno=col)
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    rect(0, ancho, 0, Z_TECHO, "CUBIERTA", "#fbfaf7")
    rect(-150, 0, 0, Z_TECHO + 200, "CUBIERTA", "#d9a78e")  # muro de ladrillo
    rect(0, ancho, Z_TECHO, Z_TECHO + 200, "CUBIERTA", "#bdbdbd")
    rect(-150, ancho, -120, 0, "CUBIERTA", "#bdbdbd")
    lam.linea(px(l1, 0), px(l1, Z_TECHO), "NOTA", "discontinuo")
    lam.texto(px(l1 / 2, 300), "INTERIOR 1° PISO", 1.0, "NOTA", "centro")
    s_pc = l1 + l2
    c = rect(s_pc - 180, s_pc + 180, *Z_PC, "EQUIPO", "#ffffff")
    lam.texto(c, "P.C.", 1.0, "ROJO", "centro", negrita=True)
    c = rect(s_pc + 350, s_pc + 950, 0, 2200, "NOTA", "#4a4a4a")
    rect(s_pc + 400, s_pc + 900, 900, 1300, "NOTA", "#9aa3a8")
    lam.texto(px(s_pc + 650, -330), "torre de hornos", 0.9, "NOTA", "centro")
    lam.texto(px(s_pc + 1400, 1200), "COCINA", 1.0, "NOTA", "centro")
    tubo(lam, [px(-150 - 300, Z_PASE), px(0, Z_PASE)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(0, Z_PASE), px(s_pc, Z_PASE), px(s_pc, Z_PC[1])], 1.5, "AC", "#cfe0f5")
    q = px(-75, Z_PASE)
    lam.rect(q[0] - 1, q[1] - 1, 2, 2, "ROJO", relleno="#ffffff")
    yb = y + (Z_TECHO + 200) * k + 9
    _caja_texto(lam, (x - 6, yb), ["Pasamuro sellado", "en el muro lateral"], h=1.0)
    _guia(lam, q, (x + 2, yb - 4))
    _caja_texto(lam, (x + 40, yb), ["Canaleta metálica con división,", "adosada bajo el techo"],
                h=1.0)  # fmt: skip
    _guia(lam, px(l1 * 0.8, Z_PASE), (x + 48, yb - 4))
    lam.texto((x, y - 9), "Desplegado. Distancias y posición del P.C. supuestas según la foto: "
              "verificar en obra.", 1.0, "ROJO")  # fmt: skip


def corte_cubierta(lam, x, y, mods) -> None:
    """Corte por la pendiente, junto al muro lateral: calle a la izquierda y fondo a la derecha,
    ESC 1:125."""
    k = 1 / 125

    def px(ym, z):
        return (x + (ym - Y_CALLE) * k, y + z * k)

    pts = [(Y_CALLE, 0), (Y_FONDO, 0), (Y_FONDO, z_teja(Y_FONDO)), (Y_CALLE, z_teja(Y_CALLE))]
    lam.polilinea([px(*q) for q in pts], "CUBIERTA", cerrada=True, relleno="#fbf6f1")
    esp = 180.0  # espesor de la cubierta (esquemático)
    lam.polilinea([px(Y_CALLE, z_teja(Y_CALLE)), px(Y_FONDO, z_teja(Y_FONDO)),
                   px(Y_FONDO, z_teja(Y_FONDO) - esp), px(Y_CALLE, z_teja(Y_CALLE) - esp)],
                  "CUBIERTA", cerrada=True, relleno="#b9694a")  # fmt: skip
    a, b = px(Y_CALLE - 1200, -120), px(Y_FONDO + 1200, 0)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#bdbdbd")
    for _x0, _x1, y0, y1 in filas_mod(mods):
        lam.polilinea([px(y0, z_teja(y0) + H_MOD), px(y1, z_teja(y1) + H_MOD),
                       px(y1, z_teja(y1) + H_MOD - 60), px(y0, z_teja(y0) + H_MOD - 60)],
                      "MODULO", cerrada=True, relleno="#2f4f7f")  # fmt: skip
        for f in (0.25, 0.75):
            yr = y0 + f * (y1 - y0)
            lam.linea(px(yr, z_teja(yr)), px(yr, z_teja(yr) + H_MOD - 60), "ESTRUCTURA")
    _cota(lam, px(Y_CALLE, 0), px(Y_CALLE, z_teja(Y_CALLE)), f"{z_teja(Y_CALLE):.0f}", off=4, h=1.1)
    _cota(lam, px(Y_FONDO, z_teja(Y_FONDO)), px(Y_FONDO, 0), f"{z_teja(Y_FONDO):.0f}", off=4, h=1.1)
    _cota(lam, px(Y_FONDO, 0), px(Y_CALLE, 0), f"{Y_FONDO - Y_CALLE:.0f}", off=4, h=1.1)
    lam.texto(px(Y_CALLE - 900, 250), "calle", 1.0, "NOTA", "centro")
    lam.texto(px(Y_FONDO + 1000, 250), "fondo", 1.0, "NOTA", "centro")
    lam.texto(px(5000, 3000), "CASA 3 (2 pisos)", 1.2, "NOTA", "centro")
    q = px(8600, z_teja(8600))
    _caja_texto(lam, (q[0] + 8, q[1] + 20), [f"Teja a {INCL:.0f}° (supuesta),", "cae al fondo"],
                h=1.05)  # fmt: skip
    _guia(lam, q, (q[0] + 8, q[1] + 18))
    _x0, _x1, y0, y1 = filas_mod(mods)[0]
    q = px((y0 + y1) / 2, z_teja((y0 + y1) / 2) + H_MOD)
    _caja_texto(lam, (q[0] + 12, q[1] + 16), ["Módulos coplanares, 2 rieles", "por fila"], h=1.05)
    _guia(lam, q, (q[0] + 12, q[1] + 14))
    lam.texto((x - 6, y - 9), "Alturas estimadas en las fotos: verificar en obra.", 1.0, "ROJO")


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    mods = modulos(d["modulos"])
    dc, ac, enlace, desc_dc, desc_ac, L = rutas(mods)
    n_ext = L["n_ext"]
    obra = distancias(d["proyecto"], str(d["casa"]))  # DC / AC lineales de obra (usuario)
    if obra:
        L["dc_total"], L["ac_total"] = obra
    sfx = " (lineal de obra)" if obra else ""
    ruta_conj = INSUMOS / "riverita.json"
    conj = (
        json.loads(ruta_conj.read_text(encoding="utf-8"))
        if ruta_conj.is_file()
        else {"lat": d["lat"], "lon": d["lon"]}
    )  # sin el insumo privado: coordenadas con 2 decimales
    titulo = f"CASA {d['casa']} - CONDOMINIO LA RIVERITA"
    fs = filas_mod(mods)
    reparto = " + ".join(str(sum(m_[1] == f[2] for m_ in mods)) for f in fs)
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp) y un inversor "
        f"{d['inversor_modelo']}.",
        f"Módulos verticales en filas ({reparto}) coplanares con la teja ({INCL:.0f}°, cae a "
        f"{AZ_Y:.0f}°), sobre riel completo con anclajes en L.",
        "Huawei bifásico: SmartGuard-63A-S0 junto al inversor; a su salida, autotransformador en "
        "gabinete IP bajo los medidores, según el unifilar.",
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 4
    todo = box(X_BAJO - 300, Y_CALLE - 1000, ALA[1] + 300, Y_FONDO + 900)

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
    lam.texto((22, 239.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f} · Cali · cubierta "
              "145,89 m²", 1.4, "NOTA")  # fmt: skip
    _resumen(lam, 14, 234, d, mods, ancho=90, orientacion=f"{AZ_Y:.0f}°, coplanar {INCL:.0f}°",
             estructura="Riel completo sobre teja")  # fmt: skip
    planta_fijacion(lam, 18, 128, mods)
    _titulo_vista(lam, 14, 186, 3, "Planta de fijación con riel completo",
                  "ESC 1:100 (cotas en mm)")  # fmt: skip
    m = Marco(todo, (106, 78, 146, 170), n_opciones=(100, 125, 150))
    _planta(lam, m, mods)
    _norte(lam, 244, 244)
    _escala(lam, 110, 76, m.n)
    _titulo_vista(lam, 110, 69, 2, "Distribución de módulos (marco de la vivienda)", f"ESC 1:{m.n}")
    tabla_materiales_compacta(lam, 256, 250, materiales_obra(d, L))
    cerrar(lam, ["Materiales: cableado y canalización sobre la ruta 3D + 10 % de reserva."])

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = Marco(todo, (14, 72, 256, 176), n_opciones=(75, 100, 125))
    _planta(lam, m, mods)

    def en_planta(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    reservar(lam, [m(dc[0][:2]), m((X_PC, Y_PC))])
    ruta_planta(lam, m, en_planta(dc), "DC", "#f6c9c4", "DC-", pos=0.75)
    lam.polilinea([m(q[:2]) for q in ac[:n_ext]], "AC")
    lam.polilinea([m(q[:2]) for q in ac[n_ext - 1 :]], "AC", trazo="discontinuo")
    caja_paso(lam, m(dc[0][:2]), 2.4)
    _norte(lam, 258, 240)
    _escala(lam, 16, 68, m.n)
    _titulo_vista(lam, 16, 62, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" por la teja, el muro lateral y la esquina',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        f"Baja {L['dc_vertical']:.1f} m hasta el patio; entra por debajo al inversor",
        f"Longitud total DC: {L['dc_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 80), [
        "RUTA AC (azul)", "IMC en el muro: SmartGuard, autotransformador y pasamuro",
        "Adentro (punteado): canaleta con división hasta el P.C. (punto rojo)",
        "Alimentadores según el unifilar (Huawei bifásico, 6 AWG)",
        f"Longitud total AC: {L['ac_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, "Baja por la esquina con el volumen bajo")
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 200, 186), mods, dc, ac, enlace, n_ext)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    detalle_equipos(lam, 268, 166, d)
    _titulo_vista(lam, 222, 248, 2, "Equipos en el muro lateral (vista desde el jardín)",
                  "ESC 1:50")  # fmt: skip
    detalle_punto_conexion(lam, 246, 78)
    _titulo_vista(lam, 222, 150, 3, "Llegada al P.C. en la cocina (desplegado)", "ESC 1:60")
    cerrar(lam, ["Alimentadores AC en 6 AWG Cu; la red llega de los medidores al SmartGuard según "
                 "el unifilar (Huawei bifásico)."])  # fmt: skip

    # --- Hoja 4 ----------------------------------------------------------------------------
    lam = nueva(4, "DET", "Detalles de estructura sobre teja y rutas DC / AC")
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, "Corte por un anclaje", "ESC 1:5 (esquemático)")
    corte_teja(lam, 24, 170)
    _titulo_vista(lam, 214, 248, 2, "Corte de la cubierta por la pendiente", "ESC 1:125 (mm)")
    corte_cubierta(lam, 246, 164, mods)

    def escena(lam_, P, prof, k_):
        _escena(lam_, P, prof, mods, dc, ac, enlace, n_ext, k_)

    def vista(area, pts):
        return _vista(area, pts, desde="SO")

    _titulo_vista(lam, 16, 146, 3, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (14, 58, 196, 84), dc, desc_dc, "dc", vista, escena, NOTAS_RUTA["dc"][:5],
                 obra=obra and obra[0])  # fmt: skip
    _titulo_vista(lam, 214, 146, 4, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", vista, escena, [
        "Afuera: tubería IMC con curvas de 90° (fabricadas),",
        "abrazaderas cada 1,5 m y a 30 cm de cada curva.",
        "Adentro: canaleta metálica con división.",
        "Pasamuro sellado en el muro lateral.",
        "Recorrido interior: verificar en obra.",
    ], obra=obra and obra[1])  # fmt: skip
    cerrar(lam, [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "No pisar la teja fuera de las cobijas; reponer las tejas rotas.",
    ])  # fmt: skip
    return out


# Fila enviada por el usuario (2026-12-23); las coordenadas exactas van en privado/insumos
CASAS = {
    "3": {"ciudad": "CALI", "proyecto": "La Riverita", "casa": "3", "inversor": "Huawei 10kW",
          "tipo": "Bifasico", "modulos": 6, "baterias": 2, "bms": 1, "smartguard": 1,
          "kwp_excel": 3.57, "lat": 3.36, "lon": -76.56},
}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_riverita")
    p.add_argument("--casa", default="3", choices=sorted(CASAS))
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    c = CASAS[args.casa]
    filas, _ = pvsyst.plan([c], modulo)
    d = datos_casa(c, filas[0], bib)
    dis = _disenador()
    ruta = SALIDA / f"PRO-ELE-RIVERITA-C{c['casa']}-PLANOS.pdf"
    print(a_pdf(laminas(d, args.fecha, dis), ruta))
    u = laminas_casa(d, args.fecha, dis)
    print(a_pdf(u, SALIDA / f"{u[0].codigo}.pdf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
