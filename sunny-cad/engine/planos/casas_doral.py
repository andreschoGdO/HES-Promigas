"""Ingeniería tipo de las casas del Condominio Doral (Cartagena), cajetín Promigas, 3 hojas A3.

1. Localización, distribución de módulos (lastrada 10° al sur), estructura y materiales.
2. Rutas DC y AC en planta y detalle DC.
3. Esquema 3D de rutas, detalle de equipos (patio del 2° piso) y detalle hasta el tablero.

Casa I10 (insumos del usuario):
- Losa en L medida en Google Maps (44,96 m², perímetro 28,91 m): 7,0 m de frente; parte oeste de
  3,15 m × 7,44 m y parte este de 3,85 m × 5,30 m. Norte arriba; fachada principal al sur.
- Patio en el 2° piso, al norte de la parte este; los equipos van en esa fachada (flecha roja).
- DC baja de la losa al patio. La AC sube del patio a la losa, va junto a los pretiles (ruta
  amarilla) hasta la tubería existente de 1¼" (reserva, vacía; círculo rojo) y por ella baja al
  tablero de distribución. Por ese tubo van la acometida hacia los equipos y el retorno de cargas
  críticas: 2 × (3F + N + T) en 6 AWG Cu (usuario: todos los alimentadores AC en 6 AWG).
- Filas lastradas seguidas (paso 2,5 m, usuario). Para los 8 módulos se reubican dos
  condensadoras, la caja blanca y un extractor (usuario).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

from engine import validar
from engine.planos import cajetin
from engine.planos.casas_primavera import (
    DESNIVEL,
    INSUMOS,
    NOTAS_RUTA,
    Marco,
    _caja_texto,
    _detalle_dc,
    _escala,
    _estructura3d,
    _filas,
    _fusionar,
    _guia,
    _largos,
    _modulos,
    _norte,
    _resumen,
    _suavizar,
    _titulo_vista,
    _z_modulo,
    ajustar,
    caja_paso,
    cantidades_estructura,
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
    _slug,
    codigo_plano,
    datos_cajetin,
    datos_casa,
)
from engine.simulacion import pvsyst

# ------------------------------------------------------------------------------- casa I10 (mm)
# x al este, y al norte, origen en la esquina suroeste de la losa
X_L, Y_L, X_T, Y_R = 3150.0, 7440.0, 7000.0, 5300.0
LOSA = Polygon([(0, 0), (X_T, 0), (X_T, Y_R), (X_L, Y_R), (X_L, Y_L), (0, Y_L)])
PATIO = box(X_L, Y_R, X_T, Y_L)  # patio del 2° piso, al norte de la parte este
Z_PISO, Z_LOSA, PRETIL, ESP_PRETIL = 2800.0, 5800.0, 400.0, 150.0
PASO_FILAS = 2500.0  # filas lastradas seguidas (usuario)
SUPUESTOS = [
    "Losa en L según medición en Google Maps (44,96 m²); obstáculos ubicados desde la foto aérea.",
    "Alturas supuestas: patio del 2° piso a 2,8 m, losa de cubierta a 5,8 m, pretil 0,4 m.",
]
# Obstáculos que se quedan
LAMINA = box(3250, 3300, 5300, 5150)  # lámina traslúcida
AA_ESQUINA = box(2550, 6500, 2950, 7300)
TUBO_EXISTENTE = (250.0, 2400.0)  # tubería de 1¼" existente (reserva) hacia el tablero
# Obstáculos a reubicar (posición actual → propuesta), acordado con el usuario
REUBICAR = {
    "Condensadora AA": (box(3800, 2600, 4600, 2900), box(700, 6400, 1500, 6700)),
    "Condensadora AA ": (box(6550, 1600, 6850, 2400), box(1600, 6400, 2400, 6700)),
    "Caja": (box(700, 2050, 900, 2550), box(700, 6900, 900, 7250)),
    "Extractor": (Point(1250, 3650).buffer(250), Point(1700, 7050).buffer(250)),
}
# Equipos en la fachada norte de la parte este (cara y = Y_R), en el patio del 2° piso
EQ = {
    "tablero": (3350, 3750, Y_R, Y_R + 200, Z_PISO + 800, Z_PISO + 1600),
    "inversor": (4000, 4400, Y_R, Y_R + 240, Z_PISO + 1100, Z_PISO + 1700),
    "baterias": (4700, 5550, Y_R, Y_R + 220, Z_PISO, Z_PISO + 900),
}
# --- Casas con patio cubierto en el 1° piso (usuario: H28) --------------------------------------
# En lugar del patio del 2° piso hay un techo liviano y, debajo, un patio cubierto a nivel del 1°
# piso. Equipos en el muro del patio (cara norte); vistos desde el patio: inversor y baterías a la
# izquierda (este), puerta corrediza al centro y tablero FV a la derecha (oeste) (foto del usuario).
CASAS_CUBIERTO = {
    "H28",
    "I11",
    "H27",
    "C32",
    "H6",
}  # equipos en el patio del 1° piso (I11: descubierto)
MODO: dict[str, Any] = {"cubierto": False, "cal": "6"}
Z_TECHO_P = Z_PISO  # techo liviano del patio cubierto (supuesto, ≈ 2,8 m)
Z_AC_P = 2430.0  # AC bajo el techo del patio y pasamuro a la cocina
Z_DC_P = 1000.0  # DC horizontal bajo el inversor (entradas DC por abajo), sobre las baterías
EQ_CUB = {
    "tablero": (3450, 3850, Y_R, Y_R + 200, 800, 1600),
    "inversor": (6175, 6575, Y_R, Y_R + 240, 1150, 1750),
    "baterias": (5950, 6800, Y_R, Y_R + 220, 0, 900),
}
PUERTA = (4300.0, 5800.0, 0.0, 2200.0)  # puerta corrediza de vidrio (x0, x1, z0, z1), supuesta
X_DC_P = X_T - 250  # bajante DC por la esquina este, pasa por el techo del patio
X_PASE = 6700.0  # pasamuro del patio a la cocina, sobre el inversor
# Canaleta interior (marco del muro de cocina y comedor: u a lo largo del muro, z altura), según
# las fotos del usuario: bajo el techo de la cocina, baja junto al primer mueble, va a nivel de
# piso por el comedor y sube por el costado derecho del segundo mueble hasta el tablero (P.C.).
# Medidas supuestas.
CANALETA = [(250.0, 2430.0), (3250.0, 2430.0), (3250.0, 60.0), (7720.0, 60.0), (7720.0, 1750.0),
            (7300.0, 1750.0)]  # fmt: skip
DESC_CANALETA = [
    "Desde el pasamuro, bajo el techo de la cocina",
    "Baja junto al primer mueble",
    "A nivel de piso por el comedor",
    "Sube por el costado derecho del segundo mueble",
    "Entra al tablero de distribución (P.C.)",
]


# --- Casas con los equipos en un patio descubierto del 1° piso (usuario: I11, H27) ------------
# Como la H28 sin techo liviano. Medidas en el marco del alzado: x a lo largo del muro (la izquierda
# del observador en X_T), y = Y_R en la cara del muro, z altura. muro() lleva el alzado a la planta:
# igual en el muro norte del patio; en el muro este (I11): x' = X_T + (y - Y_R),
# y' = Y0_E + (X_T - x)
# (vista desde afuera mirando al oeste: la izquierda es el sur). Medidas supuestas (fotos).
DESC_CASAS: dict[str, dict[str, Any]] = {
    # I11: muro este; inversor sobre las baterías, ventana de la cocina y tablero FV. DC baja a la
    # izquierda del inversor; AC del tablero bajo la ventana, sube entre la ventana y los equipos y
    # pasa sobre el inversor al pasamuro. Canaleta bajo el techo hasta el P.C. (fotos del usuario).
    "I11": {
        "muro": "este",
        "ventana": (4150.0, 5650.0, 1200.0, 2250.0),
        "columna": None,
        "eq": {
            "tablero": (3450, 3850, Y_R, Y_R + 200, 800, 1600),
            "inversor": (6175, 6575, Y_R, Y_R + 240, 1450, 2050),
            "baterias": (5950, 6800, Y_R, Y_R + 220, 0, 900),
        },
        "x_dc": 6700.0,
        "x_dc_in": 6475.0,
        "x_enl": 6275.0,
        "x_bat": 6400.0,
        "z_enl": 1000.0,
        "x_sube": 5800.0,
        "x_pase": 6520.0,
        "z_ac_bajo": 1090.0,
        "canaleta": [(330.0, 2450.0), (4650.0, 2450.0), (4650.0, 1800.0)],
        "desc_canaleta": [
            "Desde el pasamuro, bajo el techo por el muro de la cocina y del comedor",
            "Baja al tablero de distribución (P.C.)",
        ],
    },
    # H27: muro del patio (cara norte) con una columna; inversor sobre las baterías a la izquierda
    # de la columna y tablero FV a la derecha. DC baja por la columna y entra por debajo al
    # inversor; enlace inversor ↔ tablero por debajo; AC del tablero sube al pasamuro, junto a la
    # columna; canaleta bajo el techo hasta el P.C. en el muro del comedor (fotos del usuario).
    "H27": {
        "muro": "norte",
        "ventana": None,
        "columna": (5600.0, 5900.0),
        "eq": {
            "tablero": (4900, 5300, Y_R, Y_R + 200, 800, 1600),
            "inversor": (5975, 6375, Y_R, Y_R + 240, 1450, 2050),
            "baterias": (6230, 6980, Y_R, Y_R + 220, 0, 900),
        },
        "x_dc": 5750.0,
        "x_dc_in": 6000.0,
        "x_enl": 6150.0,
        "x_bat": 6300.0,
        "z_enl": 650.0,
        "x_sube": None,
        "x_pase": 5200.0,
        "z_ac_bajo": None,
        "canaleta": [(6300.0, 2450.0), (500.0, 2450.0), (500.0, 1950.0)],
        "desc_canaleta": [
            "Desde el pasamuro, bajo el techo por la cocina y el comedor",
            "Baja al tablero de distribución (P.C.)",
        ],
    },
    # C32: muro norte de la parte oeste (la pared de la derecha girando la esquina del patio, al
    # jardín, ≈ 3,15 m; usuario); inversor sobre las baterías (DEYE, 2 torres) a la izquierda,
    # ventana del 1° piso al centro y tablero FV a la derecha. DC baja a la derecha del inversor y
    # entra por debajo; enlace bajo la ventana; AC del tablero sube al pasamuro. Cubierta (usuario):
    # 12 módulos en 3 filas cada 2,3 m, la 2ª sobre la claraboya; parte noroeste libre (sin aires,
    # caja ni extractor que reubicar).
    "C32": {
        "muro": "norte_oeste",  # usuario: la pared de la derecha girando la esquina del patio
        "ventana": (5150.0, 6050.0, 1100.0, 2200.0),
        "columna": None,
        "render": "h27",
        "paso": 2300.0,
        "cubierta_libre": True,
        "eq": {
            "tablero": (4600, 5000, Y_R, Y_R + 200, 1100, 1900),
            "inversor": (6250, 6650, Y_R, Y_R + 240, 1450, 2050),
            "baterias": (5760, 6900, Y_R, Y_R + 220, 0, 880),
        },
        "x_dc": 6200.0,
        "x_dc_in": 6300.0,
        "x_enl": 6560.0,
        "x_bat": 6430.0,
        "z_enl": 1000.0,
        "x_sube": None,
        "x_pase": 4950.0,
        "z_ac_bajo": None,
        "canaleta": [(6300.0, 2450.0), (500.0, 2450.0), (500.0, 1950.0)],
        "desc_canaleta": [
            "Desde el pasamuro, bajo el techo por la cocina y el comedor",
            "Baja al tablero de distribución (P.C.)",
        ],
    },
}
# H6: igual a la H27 y en la misma posición (usuario 2026-12-30), con DEYE 15 kW, una torre GB-L de
# 4 y 9 módulos. Para que quepan sin tapar la claraboya: filas cada 2,3 m (como la C32) y aires,
# caja y extractor reubicados (usuario); los aires, detrás de la primera fila, ante la claraboya.
# Láminas y unifilar: `casas_doral_h6` (vistas 3D en render).
DESC_CASAS["H6"] = {
    **DESC_CASAS["H27"],
    "paso": 2300.0,
    "lim_pretil": 300.0,
    "prof_columna": 60.0,
    "eq": {
        "tablero": (4900, 5300, Y_R, Y_R + 200, 800, 1600),
        "inversor": (5975, 6383, Y_R, Y_R + 240, 1450, 2128),
        "baterias": (6230, 6770, Y_R + 10, Y_R + 395, 0, 1090),
    },
    "reubicar": {
        "Condensadora AA": (box(3800, 2600, 4600, 2900), box(3300, 2750, 4100, 3050)),
        "Condensadora AA ": (box(6550, 1600, 6850, 2400), box(4250, 2750, 5050, 3050)),
        "Caja": (box(700, 2050, 900, 2550), box(2050, 5060, 2250, 5560)),
        "Extractor": (Point(1250, 3650).buffer(250), Point(2620, 5350).buffer(250)),
    },
}
CASAS_DESCUBIERTO = set(DESC_CASAS)
DESC: dict[str, Any] = dict(DESC_CASAS["I11"])
Z_ENLACE = 1000.0  # AC inversor ↔ tablero FV, sobre las baterías
Z_DC_D = 1300.0  # DC horizontal bajo el inversor
Z_PASE_D = 2450.0  # pasamuro a la cocina, bajo el techo (supuesto)
Y0_E = 1400.0  # muro este (I11): posición del alzado a lo largo del muro


def configurar_desc(casa: str) -> None:
    """Fija la configuración del patio descubierto de la casa (DESC y sus atajos)."""
    global VENTANA, EQ_DESC, X_DC_D, X_PASE_D, X_BAT_D, X_SUBE_D, Z_AC_BAJO, CANALETA_D
    global DESC_CANALETA_D
    DESC.clear()
    DESC.update(DESC_CASAS.get(str(casa).upper(), DESC_CASAS["I11"]))
    VENTANA, EQ_DESC = DESC["ventana"], DESC["eq"]
    X_DC_D, X_PASE_D, X_BAT_D = DESC["x_dc"], DESC["x_pase"], DESC["x_bat"]
    X_SUBE_D, Z_AC_BAJO = DESC["x_sube"], DESC["z_ac_bajo"]
    CANALETA_D, DESC_CANALETA_D = DESC["canaleta"], DESC["desc_canaleta"]


VENTANA: tuple | None = None
EQ_DESC: dict[str, tuple] = {}
X_DC_D = X_PASE_D = X_BAT_D = 0.0
X_SUBE_D: float | None = None
Z_AC_BAJO: float | None = None
CANALETA_D: list[tuple[float, float]] = []
DESC_CANALETA_D: list[str] = []
configurar_desc("I11")


def donde_dc() -> str:
    """Por dónde baja la DC por la fachada (texto)."""
    if muro_este():
        return "a la izquierda del inversor"
    return "por la columna" if DESC["columna"] else "a la derecha del inversor"


def tipo_muro() -> str:
    """Muro de los equipos: 'norte' (cara norte del patio), 'este' (muro este de la casa, I11),
    'lateral' (muro oeste del patio) o 'norte_oeste' (cara norte de la parte oeste, C32)."""
    return DESC["muro"] if cubierto() and not techo() else "norte"


def muro_este() -> bool:
    return tipo_muro() == "este"


def muro_lateral() -> bool:
    return tipo_muro() == "lateral"


def muro(p: tuple[float, float, float]) -> tuple[float, float, float]:
    """Punto del marco del alzado → planta: igual en la cara norte del patio; en el muro este (I11)
    x' = X_T + n, y' = Y0_E + a; en el muro oeste del patio (C32) x' = X_L + n, y' = Y_R + a, con
    a = X_T - x (desde la izquierda del alzado) y n = y - Y_R (hacia afuera del muro)."""
    x, y, z = p
    t = tipo_muro()
    if t == "este":
        return (X_T + (y - Y_R), Y0_E + (X_T - x), z)
    if t == "lateral":
        return (X_L + (y - Y_R), Y_R + (X_T - x), z)
    if t == "norte_oeste":  # misma orientación, corrida a la esquina noreste de la parte oeste
        return (x - (X_T - X_L), y + (Y_L - Y_R), z)
    return (x, y, z)


def zona_planta(g) -> Any:
    """Lote más la franja de la fachada sur y, si aplica, el exterior donde van los equipos."""
    z = g["lote"].union(box(0, -900, X_T, 0))
    if muro_este():
        z = z.union(box(X_T, 0, X_T + 600, Y_R))
    elif tipo_muro() == "norte_oeste":
        z = z.union(box(0, Y_L, X_L, Y_L + 600))
    return z


def en_eje_muro(q: tuple[float, float, float]) -> bool:
    """¿El punto está en el eje de las tuberías sobre el muro de los equipos?"""
    e = muro((X_T, Y_FACH, 0.0))
    if tipo_muro() in ("norte", "norte_oeste"):
        return abs(q[1] - e[1]) < 1
    return abs(q[0] - e[0]) < 1


def alz(x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
    """Punto del marco del alzado en planta."""
    return muro((x, y, z))


def muro_caja(b: tuple) -> tuple:
    x0, x1, y0, y1, z0, z1 = b
    if tipo_muro() == "norte":
        return b
    (ax, ay, _), (bx, by, _) = muro((x0, y0, 0.0)), muro((x1, y1, 0.0))
    return (min(ax, bx), max(ax, bx), min(ay, by), max(ay, by), z0, z1)


def cubierto() -> bool:
    """Equipos en el patio del 1° piso (H28 con techo liviano, I11 descubierto)."""
    return bool(MODO["cubierto"])


def techo() -> bool:
    """Patio del 1° piso con techo liviano (H28)."""
    return cubierto() and not MODO.get("descubierto")


def eq() -> dict[str, tuple]:
    if not cubierto():
        return EQ
    return EQ_CUB if techo() else {k: muro_caja(v) for k, v in EQ_DESC.items()}


def x_dc() -> float:
    """x de la bajante DC por la fachada del patio."""
    return X_DC_P if techo() else X_DC_D


def canaleta() -> list[tuple[float, float]]:
    return CANALETA if techo() else CANALETA_D


def desc_canaleta() -> list[str]:
    return DESC_CANALETA if techo() else DESC_CANALETA_D


Y_FACH = Y_R + 90  # eje de las tuberías sobre la fachada del patio
ZR = Z_LOSA + 80  # tuberías sobre la losa
ZP = Z_LOSA + PRETIL + 120  # paso sobre el pretil
X_OESTE = 250.0  # carril AC junto al pretil oeste (eje del tubo existente)
Y_AC = Y_FACH  # carril AC sobre la losa oeste, en línea con la fachada del patio
TAB_INTERNO_Z = 1500.0


def reubicados() -> dict[str, tuple]:
    """Obstáculos a reubicar de la casa en curso: (posición actual, propuesta)."""
    propio = cubierto() and not techo() and DESC.get("reubicar")
    return propio or REUBICAR


def geometria() -> dict[str, Any]:
    reub = reubicados()
    g = {
        "losa": LOSA,
        "util": LOSA.buffer(-250, join_style=2),
        "patio": PATIO,
        "lote": LOSA.union(PATIO),
        "lamina": LAMINA,
        "aa": [AA_ESQUINA] + [v[1] for k, v in reub.items() if k.startswith("Cond")],
        "reubicar_de": [v[0] for v in reub.values()],
        "reubicar_a": [v[1] for v in reub.values()],
        "fijos": [LAMINA, AA_ESQUINA, Point(*TUBO_EXISTENTE).buffer(120)]
        + [v[1] for v in reub.values()],
    }
    if cubierto() and not techo() and DESC.get("cubierta_libre"):  # C32: sin aires ni reubicar;
        g.update({"aa": [], "reubicar_de": [], "reubicar_a": [],  # módulos sobre la claraboya
                  "fijos": [Point(*TUBO_EXISTENTE).buffer(120)]})  # fmt: skip
    for k, (x0, x1, y0, y1, _z0, _z1) in eq().items():
        g[k] = box(x0, y0, x1, y1)
    return g


def colocar(g, n: int, w=1134.0, sep=20.0):
    """Filas lastradas al sur (paso PASO_FILAS); hasta 3 filas; la combinación con menos filas."""
    from shapely.geometry import LineString

    dd = 2278 * math.cos(math.radians(10))
    carril = LineString([(3000, Y_AC), (X_OESTE, Y_AC), (X_OESTE, TUBO_EXISTENTE[1])])
    ocupado = [o.buffer(250) for o in g["fijos"]] + ([] if cubierto() else [carril.buffer(250)])
    libre = prep(g["util"].difference(unary_union(ocupado)))

    def fila(y, ox):
        """Módulos de una fila. Con ox: retícula común (columnas alineadas entre filas);
        sin ox: cada tramo continuo arranca donde quepa (tramos rectos, columnas libres)."""
        out, x = [], (ox or 0.0)
        while x + w <= X_T:
            b = box(x, y, x + w, y + dd)
            if libre.contains(b):
                out.append(b)
                x += w + sep
            else:
                x += w + sep if ox is not None else 50
        return out

    mejor = None  # (filas, sobrantes, huecos, módulos)
    for ox in [*range(0, int(w + sep), 50), None]:
        if ox is None and mejor is not None:
            break  # ya se logró con columnas alineadas
        filas = {y: fila(y, ox) for y in range(0, int(Y_L), 50)}
        ys = sorted(y for y, f in filas.items() if f)
        for r in (1, 2, 3):
            if mejor and mejor[0] < r:
                break
            for a in ys:
                if r == 1:
                    cands = [(a,)]
                else:
                    bs = [b for b in ys if b - a >= PASO_FILAS]
                    cands = [(a, b) for b in bs] if r == 2 else [
                        (a, b, c) for b in bs for c in ys if c - b >= PASO_FILAS]  # fmt: skip
                for comb in cands:
                    mods = [m for y in comb for m in filas[y]]
                    if len(mods) < n:
                        continue
                    mods = mods[:n]
                    xs = sorted({round(m.bounds[0]) for m in mods})
                    huecos = len(xs) - max(len([m for m in mods if abs(m.bounds[1] - y) < 1])
                                           for y in comb)  # fmt: skip
                    clave = (r, len(mods) - n, huecos)
                    if mejor is None or clave < mejor[:3]:
                        mejor = (*clave, mods)
    if mejor:
        return _alinear(mejor[3], libre, w + sep)
    raise ValueError(f"no caben {n} módulos en la losa")


def _alinear(mods, libre, paso):
    """Corre cada tramo continuo de las demás filas a las columnas de la primera, si cabe."""
    y0 = min(m.bounds[1] for m in mods)
    cols = sorted(m.bounds[0] for m in mods if abs(m.bounds[1] - y0) < 1)
    cols = [cols[0] + k * paso for k in range(-6, 7)]
    out = [m for m in mods if abs(m.bounds[1] - y0) < 1]
    resto = sorted(
        (m for m in mods if abs(m.bounds[1] - y0) >= 1), key=lambda m: m.bounds[:2][::-1]
    )
    grupos: list[list] = []
    for m in resto:
        g_ = grupos[-1] if grupos else None
        if g_ and abs(g_[-1].bounds[1] - m.bounds[1]) < 1 and m.bounds[0] - g_[-1].bounds[2] < 100:
            g_.append(m)
        else:
            grupos.append([m])
    for g_ in grupos:
        x_ini = g_[0].bounds[0]
        for c in sorted(cols, key=lambda c: abs(c - x_ini)):
            mov = [affinity.translate(m, c - x_ini) for m in g_]
            if abs(c - x_ini) < paso and all(libre.contains(m) for m in mov):
                g_ = mov
                break
        out += g_
    return out


def _con_desc(pts, desc):
    """Quita vértices colineales conservando la descripción del primer tramo de cada fusión."""
    out, d_out = [pts[0]], []
    for i in range(1, len(pts)):
        if i < len(pts) - 1:
            a, q, r = out[-1], pts[i], pts[i + 1]
            d1 = [q[j] - a[j] for j in range(3)]
            d2 = [r[j] - q[j] for j in range(3)]
            cruz = (d1[1] * d2[2] - d1[2] * d2[1], d1[2] * d2[0] - d1[0] * d2[2],
                    d1[0] * d2[1] - d1[1] * d2[0])  # fmt: skip
            if math.hypot(*cruz) <= 1e-6 * (math.hypot(*d1) * math.hypot(*d2) + 1):
                if len(d_out) < len(out):
                    d_out.append(desc[i - 1])
                continue
        if len(d_out) < len(out):
            d_out.append(desc[i - 1])
        out.append(pts[i])
    return out, d_out


def largo_canaleta() -> float:
    c = canaleta()
    return sum(math.dist(a, b) for a, b in zip(c[:-1], c[1:], strict=True)) / 1000


def _rutas_cubierto(g, mods):
    """Patio cubierto: DC por la losa hasta la esquina este, baja por la fachada, pasa el techo del
    patio y llega por debajo al inversor; AC del tablero FV por el muro bajo el techo hasta el
    pasamuro a la cocina (el inversor se une a ese tramo) y canaleta interior hasta el P.C."""
    if not techo():
        return _rutas_descubierto(g, mods)
    m = max(mods, key=lambda o: (o.bounds[3], o.bounds[2]))
    xm = (m.bounds[0] + m.bounds[2]) / 2
    e = eq()
    inv, tab = e["inversor"], e["tablero"]
    xi, xt = (inv[0] + inv[1]) / 2, (tab[0] + tab[1]) / 2
    y_sal = m.bounds[3] + 150
    z_sal = _z_modulo(Z_LOSA) + DESNIVEL
    if y_sal > Y_R - 400:
        pts = [(xm, y_sal, z_sal), (xm, y_sal, ZP), (x_dc(), y_sal, ZP)]
        desc = ["Baja de la caja de paso a la altura del pretil",
                "Junto al pretil norte hasta la esquina este"]  # fmt: skip
    else:
        pts = [(xm, y_sal, z_sal), (xm, y_sal, ZR), (xm, Y_R - 250, ZR), (x_dc(), Y_R - 250, ZR),
               (x_dc(), Y_R - 250, ZP)]  # fmt: skip
        desc = ["Salida del arreglo (caja de paso) a la losa",
                "Sobre la losa hasta el pretil norte",
                "Junto al pretil hasta la esquina este", "Sube para cruzar el pretil"]  # fmt: skip
    pts += [(X_DC_P, Y_FACH, ZP), (X_DC_P, Y_FACH, Z_DC_P), (xi, Y_FACH, Z_DC_P),
            (xi, Y_FACH, inv[4])]  # fmt: skip
    desc += ["Cruza el pretil hacia el patio",
             "Baja por la fachada y pasa el techo del patio (esquina este)",
             "Bajo el inversor, sobre las baterías",
             "Sube a la entrada DC del inversor"]  # fmt: skip
    dc, desc_dc = _con_desc(pts, desc)
    ac, desc_ac = _con_desc(
        [(xt, Y_FACH, tab[5]), (xt, Y_FACH, Z_AC_P), (X_PASE, Y_FACH, Z_AC_P),
         (X_PASE, Y_R - 250, Z_AC_P)],
        ["Sube del tablero FV por el muro del patio",
         "Por el muro, bajo el techo del patio, hasta el pasamuro",
         "Pasamuro a la cocina (sigue en canaleta)"],
    )  # fmt: skip
    enlace = [(xi, Y_FACH, inv[5]), (xi, Y_FACH, Z_AC_P)]  # inversor ↔ tablero (mismo tramo)
    return dc, ac, enlace, _longitudes_patio(dc, ac, enlace, mods, desc_dc, desc_ac)


def _longitudes_patio(dc, ac, enlace, mods, desc_dc, desc_ac) -> dict[str, Any]:
    nuevo = sum(_largos(ac)) + sum(_largos(enlace))
    l_int = largo_canaleta()
    cal = MODO["cal"]
    tubo_ac = '1¼"' if cal == "8" else '2"'
    L = {
        "dc_total": sum(_largos(dc)), "ac_nuevo": nuevo, "ac_interior": l_int,
        "ac_total": nuevo + l_int, "dc_vertical": (ZP - (Z_DC_P if techo() else Z_DC_D)) / 1000,
        "cal_ac": cal, "tubo_ac": tubo_ac,
        "curvas_ac": len(ac) - 2 + (1 if techo() else len(enlace) - 2),
        "ubic_bat": "En el patio cubierto (1° piso)" if techo() else (
            "Junto al muro este (1° piso)" if muro_este() else "En el patio (1° piso)"),
        "estructura": cantidades_estructura(mods),
        "obs_ac": f"Patio {nuevo:.1f} m; canaleta interior {l_int:.1f} m",
        "canaleta_m": l_int, "canaleta_acc": len(canaleta()) + 1,
        "desc_dc": desc_dc, "desc_ac": desc_ac,
    }  # fmt: skip
    return L


def _rutas_descubierto(g, mods):
    """Patio descubierto (I11, H27): DC por la losa hasta la bajante y por la fachada hasta la
    entrada del inversor (por debajo); AC del tablero FV al pasamuro (I11: por debajo de la
    ventana y sobre el inversor; H27: sube junto a la columna); enlace inversor ↔ tablero."""
    inv, tab = EQ_DESC["inversor"], EQ_DESC["tablero"]  # marco del alzado
    xt = (tab[0] + tab[1]) / 2
    z_sal = _z_modulo(Z_LOSA) + DESNIVEL
    if tipo_muro() == "norte_oeste":  # junto al pretil norte de la parte oeste hasta la bajante
        oeste = [o for o in mods if o.bounds[2] <= X_L] or mods
        x_b = muro((X_DC_D, Y_FACH, 0))[0]
        m = max(oeste, key=lambda o: (o.bounds[3], -abs((o.bounds[0] + o.bounds[2]) / 2 - x_b)))
        xm = (m.bounds[0] + m.bounds[2]) / 2
        y_sal = m.bounds[3] + 150
        if y_sal > Y_L - 400:
            pts = [(xm, y_sal, z_sal), (xm, y_sal, ZP), (x_b, y_sal, ZP)]
            desc = [
                "Baja de la caja de paso a la altura del pretil",
                "Junto al pretil norte hasta la bajante",
                "Cruza el pretil hacia el jardín",
            ]
        else:
            pts = [(xm, y_sal, z_sal), (xm, y_sal, ZR), (xm, Y_L - 250, ZR),
                   (x_b, Y_L - 250, ZR), (x_b, Y_L - 250, ZP)]  # fmt: skip
            desc = ["Salida del arreglo (caja de paso) a la losa",
                    "Sobre la losa hasta el pretil norte", "Junto al pretil hasta la bajante",
                    "Sube para cruzar el pretil", "Cruza el pretil hacia el jardín"]  # fmt: skip
    elif muro_lateral():  # por la corona del pretil este de la parte oeste hasta la bajante
        oeste = [o for o in mods if o.bounds[2] <= X_L] or mods
        m = max(oeste, key=lambda o: (o.bounds[3], o.bounds[2]))
        xm = (m.bounds[0] + m.bounds[2]) / 2
        y_sal = m.bounds[3] + 150
        x_c = X_L - ESP_PRETIL / 2
        y_b = muro((X_DC_D, Y_FACH, 0))[1]
        pts = [(xm, y_sal, z_sal), (xm, y_sal, ZP), (x_c, y_sal, ZP), (x_c, y_b, ZP)]
        desc = ["Baja de la caja de paso a la altura del pretil",
                "Junto al pretil norte hasta el pretil del patio",
                "Por la corona del pretil hasta la bajante",
                "Cruza el pretil hacia el patio"]  # fmt: skip
    elif muro_este():
        m = max(mods, key=lambda o: (o.bounds[2], o.bounds[3]))
        xm = (m.bounds[0] + m.bounds[2]) / 2
        y_sal = m.bounds[3] + 150
        x_c = X_T - 250  # junto al pretil este
        y_b = muro((X_DC_D, Y_FACH, 0))[1]
        pts = [(xm, y_sal, z_sal), (xm, y_sal, ZR), (x_c, y_sal, ZR), (x_c, y_b, ZR),
               (x_c, y_b, ZP)]  # fmt: skip
        desc = ["Salida del arreglo (caja de paso) a la losa", "Sobre la losa hasta el pretil este",
                "Junto al pretil este hasta la bajante", "Sube para cruzar el pretil",
                "Cruza el pretil hacia el muro este"]  # fmt: skip
    else:
        este = [o for o in mods if (o.bounds[0] + o.bounds[2]) / 2 > X_L] or mods
        m = max(este, key=lambda o: (o.bounds[3], -abs((o.bounds[0] + o.bounds[2]) / 2 - X_DC_D)))
        xm = (m.bounds[0] + m.bounds[2]) / 2
        y_sal = m.bounds[3] + 150
        # módulo junto al pretil: baja a la altura del pretil y lo sigue
        if y_sal > Y_R - DESC.get("lim_pretil", 400.0):
            pts = [(xm, y_sal, z_sal), (xm, y_sal, ZP), (X_DC_D, y_sal, ZP)]
            desc = [
                "Baja de la caja de paso a la altura del pretil",
                "Junto al pretil norte hasta la bajante",
                "Cruza el pretil hacia el patio",
            ]
        else:
            pts = [(xm, y_sal, z_sal), (xm, y_sal, ZR), (xm, Y_R - 250, ZR),
                   (X_DC_D, Y_R - 250, ZR), (X_DC_D, Y_R - 250, ZP)]  # fmt: skip
            desc = ["Salida del arreglo (caja de paso) a la losa",
                    "Sobre la losa hasta el pretil norte", "Junto al pretil hasta la bajante",
                    "Sube para cruzar el pretil", "Cruza el pretil hacia el patio"]  # fmt: skip
    pts += [muro(q) for q in ((X_DC_D, Y_FACH, ZP), (X_DC_D, Y_FACH, Z_DC_D),
                              (DESC["x_dc_in"], Y_FACH, Z_DC_D),
                              (DESC["x_dc_in"], Y_FACH, inv[4]))]  # fmt: skip
    desc += [f"Baja por la fachada {donde_dc()}",
             "Bajo el inversor", "Sube a la entrada DC del inversor"]  # fmt: skip
    dc, desc_dc = _con_desc(pts, desc)
    if X_SUBE_D is not None:  # I11: por debajo de la ventana y sobre el inversor
        p_ac = [(xt - 100, Y_FACH, tab[4]), (xt - 100, Y_FACH, Z_AC_BAJO),
                (X_SUBE_D, Y_FACH, Z_AC_BAJO), (X_SUBE_D, Y_FACH, Z_PASE_D),
                (X_PASE_D, Y_FACH, Z_PASE_D), (X_PASE_D, Y_R - 250, Z_PASE_D)]  # fmt: skip
        d_ac = ["Baja del tablero FV por el muro", "Por debajo de la ventana",
                "Sube entre la ventana y los equipos", "Sobre el inversor hasta el pasamuro",
                "Pasamuro a la cocina (sigue en canaleta)"]  # fmt: skip
    else:  # H27: sube del tablero al pasamuro, junto a la columna
        p_ac = [(X_PASE_D, Y_FACH, tab[5]), (X_PASE_D, Y_FACH, Z_PASE_D),
                (X_PASE_D, Y_R - 250, Z_PASE_D)]  # fmt: skip
        d_ac = ["Sube del tablero FV al pasamuro" + (" (junto a la columna)" if DESC["columna"]
                                                     else ""),
                "Pasamuro a la cocina (sigue en canaleta)"]  # fmt: skip
    ac, desc_ac = _con_desc([muro(q) for q in p_ac], d_ac)
    xe = DESC["x_enl"]
    xte = xt + 100 if X_SUBE_D is not None else xt
    ze = DESC["z_enl"]
    enlace = [muro(q) for q in ((xe, Y_FACH, inv[4]), (xe, Y_FACH, ze), (xte, Y_FACH, ze),
                                (xte, Y_FACH, tab[4]))]  # fmt: skip
    return dc, ac, enlace, _longitudes_patio(dc, ac, enlace, mods, desc_dc, desc_ac)


def rutas(g, mods):
    """Rutas 3D (mm) y longitudes (m)."""
    if cubierto():
        return _rutas_cubierto(g, mods)
    # DC: del módulo más al noreste, al norte hasta el pretil, baja al patio y va al inversor
    m = max(mods, key=lambda o: (o.bounds[3], o.bounds[2]))
    xm = (m.bounds[0] + m.bounds[2]) / 2
    inv = eq()["inversor"]
    xi = (inv[0] + inv[1]) / 2
    y_sal = m.bounds[3] + 150  # caja de paso tras el borde alto del módulo
    z_sal = _z_modulo(Z_LOSA) + DESNIVEL
    if y_sal > Y_R - 400:  # módulo junto al pretil: de la caja baja al pretil y lo cruza
        tramo_losa = [(xm, y_sal, z_sal), (xm, y_sal, ZP)]
    else:  # baja a la losa, va hasta el pretil y lo cruza
        tramo_losa = [(xm, y_sal, z_sal), (xm, y_sal, ZR), (xm, Y_R - 250, ZR),
                      (xm, Y_R - 250, ZP)]  # fmt: skip
    dc = _fusionar([
        *tramo_losa, (xm, Y_FACH, ZP), (xm, Y_FACH, Z_PISO + 1950),
        (xi, Y_FACH, Z_PISO + 1950), (xi, Y_FACH, inv[5]),
    ])  # fmt: skip
    # AC: del tablero FV sube por la fachada del patio, cruza el pretil a la losa oeste y va
    # junto al pretil oeste hasta el tubo existente de 1¼"
    tab = eq()["tablero"]
    xt = (tab[0] + tab[1]) / 2
    xc = X_L - 250  # junto al muro este de la parte oeste
    tx, ty = TUBO_EXISTENTE
    ac = _fusionar([
        (xt, Y_FACH, tab[5]), (xt, Y_FACH, ZP), (xc, Y_FACH, ZP), (xc, Y_FACH, ZR),
        (tx, Y_AC, ZR), (tx, ty, ZR),
    ])  # fmt: skip
    existente = [(tx, ty, ZR), (tx, ty, Z_LOSA - 300), (tx, ty, TAB_INTERNO_Z)]
    nuevo = sum(_largos(ac))
    exist = sum(_largos(existente)) + 2.0  # + recorrido interno hasta el tablero (supuesto)
    L = {
        "dc_total": sum(_largos(dc)), "ac_nuevo": nuevo, "ac_existente": exist,
        "ac_total": nuevo + exist, "dc_vertical": (ZP - Z_PISO - 1950) / 1000,
        "cal_ac": MODO["cal"], "tubo_ac": '1¼"',
        "curvas_ac": len(ac) - 1,  # + entrada al tubo existente
        "ubic_bat": "En el patio del 2° piso",
        "estructura": cantidades_estructura(mods),
        "obs_ac": f"Nueva {nuevo:.1f} m (patio y losa); existente 1¼\" {exist:.1f} m",
    }  # fmt: skip
    return dc, ac, existente, L


# ------------------------------------------------------------------------------- planta
def _planta(lam, m: Marco, g, mods, rotulos=True) -> None:
    def pol(o, capa, rel=None, trazo="continuo"):
        m.pol(lam, o, capa, rel, trazo)

    pol(g["patio"], "NOTA", "#e6ebf1" if techo() else "#eef5e8")
    if techo():  # techo liviano del patio: líneas de la estructura
        px0, py0, px1, py1 = g["patio"].bounds
        for xv in np.arange(px0 + 600, px1, 600):
            lam.linea(m((xv, py0)), m((xv, py1)), "NOTA", "discontinuo")
    pol(g["losa"], "CUBIERTA", "#ecebe6")
    pol(g["util"], "NOTA", None, "discontinuo")
    pol(g["lamina"], "NOTA", "#e4eef7")
    for o in g["aa"]:
        pol(o, "NOTA", "#ffffff")
    for de, a in zip(g["reubicar_de"], g["reubicar_a"], strict=True):
        pol(de, "ROJO", None, "discontinuo")
        pol(a, "NOTA", "#ffffff")
    for k, col in (("baterias", "#d873d8"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a")):
        pol(g[k], "EQUIPO", col)
    _modulos(lam, m, mods)
    if cubierto() and not techo() and DESC.get("cubierta_libre"):  # claraboya bajo los módulos
        pol(g["lamina"], "ROJO", None, "discontinuo")
        lx0, ly0, lx1, _ly1 = g["lamina"].bounds
        en = [o for o in mods if o.intersects(g["lamina"])]
        if en:  # rótulo dentro del módulo más centrado sobre la claraboya
            o = min(en, key=lambda o_: abs(o_.centroid.x - (lx0 + lx1) / 2))
            t_, h_ = ajustar("claraboya", (o.bounds[2] - o.bounds[0]) * m.k - 1.5, 0.9, 0.5)
            lam.texto(m((o.centroid.x, max(ly0, o.bounds[1]) + 250)), t_, h_, "ROJO", "centro")
    if cubierto():
        hueco = PUERTA if techo() else VENTANA
        if hueco:
            lam.linea(m(alz(hueco[0], Y_R)[:2]), m(alz(hueco[1], Y_R)[:2]), "AC")  # puerta/ventana
        if DESC["columna"] and not techo():
            c0, c1 = DESC["columna"]
            m.pol(
                lam,
                box(c0, Y_R, c1, Y_R + DESC.get("prof_columna", 120.0)),
                "CUBIERTA",
                "#cfc6b4",
                "continuo",
            )
        q = m(alz(X_PASE if techo() else X_PASE_D, Y_R)[:2])
        lam.rect(q[0] - 0.9, q[1] - 0.9, 1.8, 1.8, "ROJO", relleno="#ffffff")
    else:
        lam.circulo(m(TUBO_EXISTENTE), 1.3, "ROJO", relleno="#c00000")
    letras = cubierto() and not techo() and DESC.get("reubicar")  # la lámina los marca con letras
    if rotulos and cubierto():
        c = g["patio"].centroid
        lam.texto(m((c.x, c.y + 500)), "PATIO CUBIERTO (1° PISO)" if techo() else
                  "PATIO (1° PISO)", 1.6, "NOTA", "centro")  # fmt: skip
        lam.texto(m((c.x, c.y - 200)), "techo liviano ≈ 2,8 m" if techo() else "descubierto", 1.1,
                  "NOTA", "centro")  # fmt: skip
        lam.texto(m((X_T / 2, -700)), "FACHADA PRINCIPAL (VÍA) · SUR", 1.6, "NOTA", "centro")
        hueco = PUERTA if techo() else VENTANA
        if hueco:
            lam.texto(m(alz((hueco[0] + hueco[1]) / 2, Y_R + 350)[:2]), "puerta" if techo() else
                      "ventana", 0.9, "NOTA", "centro",
                      rotacion=0 if tipo_muro() == "norte" else 90)  # fmt: skip
        if muro_este():
            q = m((X_T + 200, Y0_E - 450))  # al sur de los equipos, junto al muro este
            lam.texto(q, "EQUIPOS EN EL MURO ESTE", 1.1, "NOTA", "centro")
        for de in [] if letras else g["reubicar_de"]:
            t_, h_ = ajustar("REUBICAR", (de.bounds[2] - de.bounds[0]) * m.k - 0.6, 0.9, 0.5, True)
            lam.texto(m(de.centroid), t_, h_, "ROJO", "centro", negrita=True)
        for a in [] if letras else g["reubicar_a"]:
            t_, h_ = ajustar("nuevo", (a.bounds[2] - a.bounds[0]) * m.k - 0.6, 0.8, 0.5)
            lam.texto(m(a.centroid), t_, h_, "NOTA", "centro")
    elif rotulos:
        lam.texto(m(g["patio"].centroid), "PATIO 2° PISO", 1.8, "NOTA", "centro")
        lam.texto(m(g["lamina"].centroid), "LÁMINA TRASLÚCIDA", 1.2, "NOTA", "centro")
        lam.texto(m((X_T / 2, -700)), "FACHADA PRINCIPAL (VÍA) · SUR", 1.6, "NOTA", "centro")
        for de in g["reubicar_de"]:
            t_, h_ = ajustar("REUBICAR", (de.bounds[2] - de.bounds[0]) * m.k - 0.6, 0.9, 0.5, True)
            lam.texto(m(de.centroid), t_, h_, "ROJO", "centro", negrita=True)
        for a in g["reubicar_a"]:
            t_, h_ = ajustar("nuevo", (a.bounds[2] - a.bounds[0]) * m.k - 0.6, 0.8, 0.5)
            lam.texto(m(a.centroid), t_, h_, "NOTA", "centro")
        p = m(TUBO_EXISTENTE)
        _caja_texto(lam, (p[0] - 3, p[1] - 3), ['Tubería existente 1¼"', "(reserva) al tablero"],
                    capa="ROJO", h=1.1, alinear="der")  # fmt: skip


DESC_DC = {
    5: [
        "Baja de la caja de paso a la altura del pretil",
        "Cruza el pretil norte hacia el patio",
        "Baja por la fachada del patio",
        "Horizontal por la fachada hasta el inversor",
        "Baja a la entrada DC del inversor",
    ],
    7: [
        "Salida del arreglo (caja de paso) a la losa",
        "Sobre la losa hasta el pretil norte",
        "Sube para cruzar el pretil",
        "Cruza el pretil hacia el patio",
        "Baja por la fachada del patio",
        "Horizontal por la fachada hasta el inversor",
        "Baja a la entrada DC del inversor",
    ],
}
DESC_AC = [
    "Sube por la fachada del patio desde el tablero FV",
    "Cruza el pretil hacia la losa oeste",
    "Baja a la losa",
    "Por la losa hacia el pretil oeste",
    'Junto al pretil oeste hasta el tubo existente 1¼"',
]
NOTAS_AC = [
    'C1 a C{nc}: {nc} curvas IMC 1¼" de 90° + 1 curva de',
    "entrada a la tubería existente (bajante al tablero).",
    "Uniones cada 3 m; abrazaderas cada 1,5 m y a 30 cm",
    "de cada curva. Cruce del pretil con pasamuro sellado.",
    "Tubo adosado a fachada, pretil y losa (no en el aire).",
    "Tubería existente: verificar continuidad y guía.",
]


# ------------------------------------------------------------------------------- 3D
V = np.array([0.95, 1.25, 1.15])
V /= np.linalg.norm(V)


def _vista(area, pts3d):
    """Proyección desde el noreste ajustada a un área. Devuelve P, profundidad y escala."""
    x0, y0, w, h = area
    der = np.cross([0, 0, 1], V)
    der /= np.linalg.norm(der)
    arr = np.cross(V, der)

    def proy(x, y, z):
        q = np.array([x, y, z])
        return (float(q @ der), float(q @ arr))

    us, vs = zip(*(proy(*q) for q in pts3d), strict=True)
    k = min(w / (max(us) - min(us)), h / (max(vs) - min(vs)))
    ox = x0 + (w - (max(us) - min(us)) * k) / 2 - min(us) * k
    oy = y0 + (h - (max(vs) - min(vs)) * k) / 2 - min(vs) * k

    def P(x, y, z):
        u, v = proy(x, y, z)
        return (ox + u * k, oy + v * k)

    def prof(x, y, z):
        return -float(np.dot([x, y, z], V))

    return P, prof, k


def _escena(lam, P, prof, g, mods, dc, ac, existente, f=1.0) -> None:
    """Vivienda, obstáculos, estructura lastrada, equipos y rutas en 3D."""
    cajas = []  # (profundidad, caja, color, capa)

    def caja(bx, color, capa="CUBIERTA"):
        xa, xb, ya, yb, za, zb = bx
        cajas.append((float(np.dot([(xa + xb) / 2, (ya + yb) / 2, (za + zb) / 2], V)), bx, color,
                      capa))  # fmt: skip

    def pintar(bx, color, capa):
        xa, xb, ya, yb, za, zb = bx
        caras = [
            ((0, 0, 1), [(xa, ya, zb), (xb, ya, zb), (xb, yb, zb), (xa, yb, zb)], 1.0),
            ((0, 1, 0), [(xa, yb, za), (xb, yb, za), (xb, yb, zb), (xa, yb, zb)], 0.92),
            ((1, 0, 0), [(xb, ya, za), (xb, yb, za), (xb, yb, zb), (xb, ya, zb)], 0.8),
        ]
        r, g_, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
        for nrm, pts, fac in caras:
            if np.dot(nrm, V) > 1e-6:
                rel = "#{:02x}{:02x}{:02x}".format(*(min(255, int(c * fac)) for c in (r, g_, b)))
                lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=rel)

    lam.polilinea([P(x, y, 0) for x, y in ((-1500, -1500), (X_T + 1500, -1500),
                   (X_T + 1500, Y_L + 1500), (-1500, Y_L + 1500))], "NOTA", cerrada=True,
                  relleno="#e2e8da")  # fmt: skip
    # Volúmenes: parte oeste y este hasta la losa; bajo el patio, el 1° piso
    caja((0, X_L, 0, Y_L, 0, Z_LOSA), "#efece5")
    caja((X_L, X_T, 0, Y_R, 0, Z_LOSA), "#efece5")
    if not cubierto():
        caja((X_L, X_T, Y_R, Y_L, 0, Z_PISO), "#e6e1d7")
    for _p, bx, col, capa in sorted(cajas, key=lambda c: c[0]):
        pintar(bx, col, capa)
    cajas.clear()
    if cubierto():  # piso del patio y puerta corrediza (H28) o ventana (I11) en el muro del patio
        lam.polilinea([P(x, y, 5) for x, y in ((X_L, Y_R), (X_T, Y_R), (X_T, Y_L), (X_L, Y_L))],
                      "NOTA", cerrada=True,
                      relleno="#d9d3c7" if techo() else "#dfe8d6")  # fmt: skip
        hueco = PUERTA if techo() else VENTANA
        if hueco:
            x0p, x1p, z0p, z1p = hueco
            lam.polilinea([P(*alz(x0p, Y_R + 2, z0p)), P(*alz(x1p, Y_R + 2, z0p)),
                           P(*alz(x1p, Y_R + 2, z1p)), P(*alz(x0p, Y_R + 2, z1p))], "NOTA",
                          cerrada=True, relleno="#cfe0ea")  # fmt: skip
            xm_ = (x0p + x1p) / 2
            lam.linea(P(*alz(xm_, Y_R + 2, z0p)), P(*alz(xm_, Y_R + 2, z1p)), "NOTA")
        if DESC["columna"] and not techo():  # columna adosada al muro del patio
            c0, c1 = DESC["columna"]
            pintar(muro_caja((c0, c1, Y_R, Y_R + 60, 0, Z_LOSA)), "#e2d8c3", "CUBIERTA")
    # Pretiles
    e, zt = ESP_PRETIL, Z_LOSA + PRETIL
    for bx in ((0, X_T, 0, e, Z_LOSA, zt), (0, e, 0, Y_L, Z_LOSA, zt),
               (0, X_L, Y_L - e, Y_L, Z_LOSA, zt), (X_L - e, X_L, Y_R, Y_L, Z_LOSA, zt),
               (X_L, X_T, Y_R - e, Y_R, Z_LOSA, zt),
               (X_T - e, X_T, 0, Y_R, Z_LOSA, zt)):  # fmt: skip
        caja(bx, "#e3dfd7")
    lx0, ly0, lx1, ly1 = LAMINA.bounds
    caja((lx0, lx1, ly0, ly1, Z_LOSA, Z_LOSA + 250), "#dfeaf3", "NOTA")
    for o in g["aa"]:
        a, b_, c_, d_ = o.bounds
        caja((a, c_, b_, d_, Z_LOSA, Z_LOSA + 650), "#f7f7f7", "NOTA")
    for o in g["reubicar_a"][2:]:
        a, b_, c_, d_ = o.bounds
        caja((a, c_, b_, d_, Z_LOSA, Z_LOSA + 350), "#f2f2f2", "NOTA")
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO")):  # fmt: skip
        caja(eq()[key], col, capa)
    for _p, bx, col, capa in sorted(cajas, key=lambda c: c[0]):
        pintar(bx, col, capa)
    # Filas lastradas: bloques, soportes, rieles y módulos (borde bajo al sur)
    _estructura3d(lam, P, prof, _filas(mods), Z_LOSA)
    tubo3d(lam, P, dc, 1.5 * f, "#e74c3c", "DC", abrazadera_mm=1500)
    tubo3d(lam, P, ac, 1.8 * f, "#2e86de", "AC", abrazadera_mm=1500)
    x_, y_, z_ = dc[0]
    pintar((x_ - 60, x_ + 60, y_ - 60, y_ + 60, z_ - 60, z_ + 60), "#f4f4f4", "EQUIPO")
    if cubierto() and not techo():  # I11: enlace inversor ↔ tablero y pasamuro
        tubo3d(lam, P, existente, 1.5 * f, "#2e86de", "AC", abrazadera_mm=1500)
        lam.circulo(P(*muro((X_PASE_D, Y_R, Z_PASE_D))), 1.2 * f, "ROJO", relleno="#ffffff")
    elif cubierto():
        tubo3d(lam, P, existente, 1.5 * f, "#2e86de", "AC", abrazadera_mm=1500)  # inversor
        xe_, ye_, ze_ = existente[-1]
        pintar((xe_ - 70, xe_ + 70, ye_, ye_ + 120, ze_ - 70, ze_ + 70), "#f4f4f4", "EQUIPO")
        lam.circulo(P(X_DC_P, Y_FACH, Z_TECHO_P), 1.2 * f, "ROJO", relleno="#ffffff")  # pase
        lam.circulo(P(X_PASE, Y_R, Z_AC_P), 1.2 * f, "ROJO", relleno="#ffffff")  # pasamuro
        # techo liviano del patio (en alambre, para ver los equipos debajo) y su columna
        pintar((X_T - 150, X_T, Y_L - 150, Y_L, 0, Z_TECHO_P), "#b9bec4", "NOTA")
        zt_ = Z_TECHO_P
        lam.polilinea([P(x, y, zt_) for x, y in ((X_L, Y_R), (X_T, Y_R), (X_T, Y_L), (X_L, Y_L))],
                      "CUBIERTA", cerrada=True)  # fmt: skip
        for xv in np.arange(X_L + 600, X_T, 600):
            lam.linea(P(xv, Y_R, zt_), P(xv, Y_L, zt_), "NOTA", "discontinuo")
    else:
        lam.polilinea([P(*q) for q in _suavizar(existente)], "AC", trazo="discontinuo")
        lam.circulo(P(*existente[0]), 1.3 * f, "ROJO", relleno="#c00000")


def isometrico(lam, area, g, mods, dc, ac, existente) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (-1500, X_T + 1500) for y in (-1500, Y_L + 1500)
           for z in (0, Z_LOSA + PRETIL + 600)]  # fmt: skip
    P, prof, _k = _vista((x0 + 3, y0 + 3, w - 6, h - 6), esq)
    _escena(lam, P, prof, g, mods, dc, ac, existente)
    e = eq()

    def c_(k, dz=0):
        xa, xb, _ya, yb, za, zb = e[k]
        return P((xa + xb) / 2, yb, (za + zb) / 2 + dz)

    rot = (
        [
            (P(*dc[0]), "Arreglo FV · caja de paso, salida string S1.1.1", 1),
            (P(X_DC_P, Y_FACH, Z_TECHO_P), 'DC: coraza 1" pasa por el techo del patio', 1),
            (c_("inversor"), "Inversor (sobre las baterías)", 1),
            (c_("baterias"), "Baterías", 1),
            (c_("tablero"), "Tablero FV", -1),
            (P(X_PASE, Y_FACH, Z_AC_P), "AC: pasamuro a la cocina → canaleta al P.C.", 1),
            (
                P(*ac[1]),
                f"AC: IMC {MODO.get('tubo', '2')} por el muro, bajo el techo del patio",
                -1,
            ),
            (P((X_L + X_T) / 2, Y_L, Z_TECHO_P), "Techo liviano del patio cubierto (1° piso)", -1),
        ]
        if techo()
        else [
            (P(*dc[0]), "Arreglo FV · caja de paso, salida string S1.1.1", 1),
            (
                P(*muro((X_DC_D, Y_FACH, Z_PISO + 600))),
                'DC: coraza 1" baja ' + ("por el muro este" if muro_este() else donde_dc()),
                1,
            ),
            (c_("inversor"), "Inversor (sobre las baterías)", 1),
            (c_("baterias"), "Baterías", 1),
            (c_("tablero"), "Tablero FV", 1),
            (P(*muro((X_PASE_D, Y_FACH, Z_PASE_D))), "AC: pasamuro → canaleta al P.C.", -1),
            (
                P(*ac[1]),
                f"AC: IMC {MODO.get('tubo', '2')} "
                + ("bajo la ventana" if X_SUBE_D is not None else "del tablero al pasamuro"),
                1,
            ),
        ]
        if cubierto()
        else [
            (P(*dc[0]), "Arreglo FV · caja de paso, salida string S1.1.1", 1),
            (P(*dc[-3]), 'DC: coraza 1" baja al patio del 2° piso', 1),
            (P(4200, Y_R + 240, Z_PISO + 1400), "Inversor", 1),
            (P(5100, Y_R + 220, Z_PISO + 450), "Baterías", 1),
            (P(3550, Y_R + 200, Z_PISO + 1200), "Tablero FV", -1),
            (P(*ac[1]), 'AC: IMC 1¼" sube por la fachada del patio', -1),
            (P(X_OESTE, 4000, ZR), "AC por la losa junto al pretil oeste", -1),
            (P(*existente[0]), 'Tubería existente 1¼" (reserva) baja al tablero', -1),
        ]
    )
    if tipo_muro() == "norte_oeste":  # equipos a la derecha del dibujo: rótulos a la izquierda
        rot = [(p_, t_, -1 if i_ else s_) for i_, (p_, t_, s_) in enumerate(rot)]
    for lado, xcol in ((-1, x0 + 46), (1, x0 + w - 56)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), ("Vista desde el noreste. Alturas supuestas: techo del patio "
              "cubierto 2,8 m; losa 5,8 m; pretil 0,4 m. Esquema sin escala." if techo() else
              "Vista desde el noreste. Alturas supuestas: losa 5,8 m; pretil 0,4 m"
              + (f"; ventana {_f(VENTANA[2] / 1000, 1)}-{_f(VENTANA[3] / 1000, 2)} m" if VENTANA
                 else "") + ". Esquema sin escala."
              if cubierto() else
              "Vista desde el noreste. Alturas supuestas: patio 2,8 m; losa 5,8 m; pretil 0,4 m. "
              "Esquema sin escala."), 1.3, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_equipos(lam, x, y, d) -> None:
    """Alzado de la fachada norte (vista desde el patio; el este a la izquierda)."""
    b = d["bat"]
    k = 1 / 50
    W = (X_T - X_L) * k
    H = (Z_LOSA + PRETIL - Z_PISO) * k

    def px(xm, zm):
        return (x + (X_T - xm) * k, y + (zm - Z_PISO) * k)

    lam.rect(x, y, W, H, "CUBIERTA", relleno="#fbf6ee")
    lam.rect(x - 3, y - 1.2, W + 6, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.rect(x + W, y, 3, H + 12, "CUBIERTA", relleno="#e3dfd7")  # muro de la parte oeste
    lam.texto((x + W / 2, y + H + 2), "FACHADA NORTE · PATIO DEL 2° PISO", 1.4, "NOTA", "centro")
    lam.texto((x + 1, y - 3.2), "Piso del patio (2° piso)", 1.1, "NOTA")

    def r(bx, col, capa, t1, t2=""):
        xa, xb, _, _, za, zb = bx
        p0, p1 = px(xb, za), px(xa, zb)
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        lam.texto(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2), t1, 1.1, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
        if t2:
            lam.texto(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 - 2), t2, 0.9, "TEXTO", "centro")

    r(eq()["baterias"], "#f6e0f6", "EQUIPO", "BATERÍAS", f"{b['n']} mód. · {_f(b['kwh'])} kWh")
    r(eq()["inversor"], "#e9eef3", "AC", "INV.")
    r(eq()["tablero"], "#e6e6e6", "EQUIPO", "T.FV")
    inv, tab = eq()["inversor"], eq()["tablero"]
    xi, xt = (inv[0] + inv[1]) / 2, (tab[0] + tab[1]) / 2
    x_dc = X_T - 900
    tubo(lam, [px(x_dc, ZP + 300), px(x_dc, Z_PISO + 1950), px(xi, Z_PISO + 1950),
               px(xi, inv[5])], 1.1, "DC", "#f6c9c4", abrazaderas=7)  # fmt: skip
    tubo(lam, [px(xt, tab[5]), px(xt, ZP + 300)], 1.5, "AC", "#cfe0f5", abrazaderas=7,
         uniones=16)  # fmt: skip
    tubo(lam, [px(inv[0], Z_PISO + 1400), px(tab[1], Z_PISO + 1400)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(5100, Z_PISO + 900), px(5100, Z_PISO + 1250), px(inv[1], Z_PISO + 1250)], 1.0,
         "DC", "#f6c9c4")  # fmt: skip
    caja_paso(lam, px(xt, Z_PISO + 2300), 2.2)
    _caja_texto(lam, (x - 2, y + H - 4), ['DC: coraza 1" desde la losa',
                "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.1, alinear="der")  # fmt: skip
    _guia(lam, px(x_dc, Z_LOSA), (x - 2, y + H - 7))
    _caja_texto(lam, (x + W + 5, y + H + 6), ['AC: IMC 1¼" sube a la losa',
                "2 x [3N° 8 + 1N° 8 (N) + 1N° 8 (T)] Cu"], h=1.1)  # fmt: skip
    _guia(lam, px(xt, Z_LOSA - 300), (x + W + 5, y + H + 3))
    _caja_texto(lam, (x + W + 5, y + H - 6), ["Caja de paso 10x10 cm IP66"], h=1.1)
    _guia(lam, px(xt, Z_PISO + 2300), (x + W + 5, y + H - 8))
    _caja_texto(lam, (x + W + 5, y + 14), ['Coraza 1" cable de baterías',
                'Coraza ¾" comunicaciones', f"Inversor {d['inversor_modelo']}"], h=1.1)  # fmt: skip


def detalle_punto_conexion(lam, x, y) -> None:
    """Corte: la AC llega por la losa a la tubería existente de 1¼" y baja al tablero."""
    k = 1 / 90
    H = (Z_LOSA + PRETIL) * k
    lam.rect(x, y, 3, H, "CUBIERTA", relleno="#d9d4cb")  # muro / pretil oeste
    lam.rect(x + 3, y + Z_LOSA * k - 2, 40, 2, "CUBIERTA", relleno="#bdbdbd")  # losa
    lam.rect(x + 3, y + Z_PISO * k - 1.5, 40, 1.5, "CUBIERTA", relleno="#cfcfcf")  # entrepiso
    lam.texto((x + 30, y + Z_LOSA * k - 4.5), "Losa de cubierta", 1.2, "NOTA")
    lam.texto((x + 30, y + Z_PISO * k + 0.6), "Entrepiso", 1.2, "NOTA")
    xt = x + 6
    tubo(lam, [(x + 40, y + ZR * k), (xt, y + ZR * k), (xt, y + Z_LOSA * k + 1.0)], 1.6, "AC",
         "#cfe0f5", abrazaderas=8)  # fmt: skip
    caja_paso(lam, (xt, y + ZR * k + 2.4), 2.6)
    lam.polilinea(
        [(xt, y + Z_LOSA * k), (xt, y + TAB_INTERNO_Z * k + 4)], "AC", trazo="discontinuo"
    )
    lam.polilinea([(xt + 1.2, y + Z_LOSA * k), (xt + 1.2, y + TAB_INTERNO_Z * k + 4)], "AC",
                  trazo="discontinuo")  # fmt: skip
    lam.rect(xt - 3, y + (TAB_INTERNO_Z - 400) * k, 7, 900 * k, "EQUIPO", relleno="#ffffff")
    for i in range(4):
        lam.linea((xt - 2, y + (TAB_INTERNO_Z - 300) * k + i * 1.7),
                  (xt + 3, y + (TAB_INTERNO_Z - 300) * k + i * 1.7), "NOTA")  # fmt: skip
    lam.texto((xt + 6, y + (TAB_INTERNO_Z - 400) * k - 2.5), "TABLERO DE DISTRIBUCIÓN (P.C.)", 1.2,
              "TEXTO", negrita=True)  # fmt: skip
    _caja_texto(lam, (x + 44, y + ZR * k + 7), ["Viene del patio por la losa,",
                'junto al pretil (IMC 1¼")'], h=1.15)  # fmt: skip
    _caja_texto(lam, (x + 2, y + ZR * k + 14), ["Caja de paso 10x10 IP66 y empalme",
                'a la tubería existente de 1¼"'], h=1.15)  # fmt: skip
    _caja_texto(lam, (x + 12, y + H * 0.55 + 5), ['Tubería existente 1¼" (reserva, vacía)',
                "baja embebida al tablero", "Acometida → equipos y retorno",
                f"de cargas críticas: 2 x (3F+N+T) {MODO['cal']} AWG"], h=1.15)  # fmt: skip
    _guia(lam, (xt + 0.6, y + H * 0.5), (x + 12, y + H * 0.55 - 2))


# ------------------------------------------------------------------------------- patio cubierto
def _alim(cal: str) -> str:
    return f"2 x [3N° {cal} AWG (F) + 1N° {cal} (N) + 1N° {cal} (T)] Cu"


def detalle_equipos_cubierto(lam, x, y, d, L) -> None:
    """Alzado del muro del patio cubierto (vista desde el patio; el este a la izquierda)."""
    b = d["bat"]
    k = 1 / 55
    e = eq()
    z_top = Z_TECHO_P + 1300
    W, H = (X_T - X_L) * k, z_top * k

    def px(xm, zm):
        return (x + (X_T - xm) * k, y + zm * k)

    lam.rect(x, y, W, Z_TECHO_P * k, "CUBIERTA", relleno="#f4e6bf")  # muro del patio
    lam.rect(x, y + Z_TECHO_P * k, W, 120 * k, "CUBIERTA", relleno="#4d545c")  # techo liviano
    lam.rect(x, y + (Z_TECHO_P + 120) * k, W, (z_top - Z_TECHO_P - 120) * k, "CUBIERTA",
             relleno="#efece5")  # fachada del 2° piso, sobre el techo  # fmt: skip
    lam.linea((x, y + H), (x + W, y + H), "NOTA", "discontinuo")
    lam.rect(x - 3, y - 1.2, W + 6, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto((x + W / 2, y + H + 2), "MURO DEL PATIO CUBIERTO (1° PISO) · CARA NORTE", 1.3,
              "NOTA", "centro")  # fmt: skip
    lam.texto((x + 1, y - 3.2), "Piso del patio (1° piso)", 1.1, "NOTA")
    lam.texto((x + W - 1, y + (Z_TECHO_P + 300) * k), "techo del patio", 1.0, "NOTA", "der")
    # puerta corrediza
    q0, q1 = px(PUERTA[1], PUERTA[2]), px(PUERTA[0], PUERTA[3])
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "NOTA", relleno="#d6e6ef")
    lam.linea(((q0[0] + q1[0]) / 2, q0[1]), ((q0[0] + q1[0]) / 2, q1[1]), "NOTA")
    lam.texto(((q0[0] + q1[0]) / 2, q0[1] + 3), "puerta", 1.0, "NOTA", "centro")

    def r(bx, col, capa, t1, t2=""):
        xa, xb, _, _, za, zb = bx
        p0, p1 = px(xb, za), px(xa, zb)
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        t_, h_ = ajustar(t1, p1[0] - p0[0] - 0.8, 1.1, 0.6, True)
        lam.texto((cx, cy + (0.8 if t2 else 0)), t_, h_, "TEXTO", "centro", negrita=True)
        if t2:
            t_, h_ = ajustar(t2, p1[0] - p0[0] - 0.8, 0.9, 0.5)
            lam.texto((cx, cy - 1.4), t_, h_, "TEXTO", "centro")

    r(e["baterias"], "#f6e0f6", "EQUIPO", "BATERÍAS", f"{b['n']} mód. · {_f(b['kwh'])} kWh")
    r(e["inversor"], "#e9eef3", "AC", "INV.")
    r(e["tablero"], "#e6e6e6", "EQUIPO", "T.FV")
    inv, tab = e["inversor"], e["tablero"]
    xi, xt = (inv[0] + inv[1]) / 2, (tab[0] + tab[1]) / 2
    tubo(lam, [px(X_DC_P, z_top), px(X_DC_P, Z_DC_P), px(xi, Z_DC_P), px(xi, inv[4])], 1.1, "DC",
         "#f6c9c4", abrazaderas=7)  # fmt: skip
    tubo(lam, [px(xt, tab[5]), px(xt, Z_AC_P), px(X_PASE, Z_AC_P)], 1.5, "AC", "#cfe0f5",
         abrazaderas=7, uniones=16)  # fmt: skip
    tubo(lam, [px(xi, inv[5]), px(xi, Z_AC_P)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(inv[0] + 60, 900), px(inv[0] + 60, inv[4])], 0.9, "DC", "#f6c9c4")
    caja_paso(lam, px(xi, Z_AC_P), 2.0)
    pt, pm = px(X_DC_P, Z_TECHO_P + 60), px(X_PASE, Z_AC_P)
    lam.circulo(pt, 1.4, "ROJO", relleno="#ffffff")
    lam.rect(pm[0] - 1.3, pm[1] - 1.3, 2.6, 2.6, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.3, pm[1] - 1.3), (pm[0] + 1.3, pm[1] + 1.3), "ROJO")
    _caja_texto(lam, (x - 3, y + H - 2), ['DC: coraza 1" desde la losa por la',
                "fachada; pasa el techo del patio", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05,
                alinear="der")  # fmt: skip
    _guia(lam, px(X_DC_P, z_top - 400), (x - 3, y + H - 4))
    _caja_texto(lam, (x - 3, y + Z_TECHO_P * k - 2), ["Pase por el techo del patio",
                "(sellado)"], h=1.05, alinear="der")  # fmt: skip
    _guia(lam, pt, (x - 3, y + Z_TECHO_P * k - 4))
    _caja_texto(lam, (x - 3, y + Z_AC_P * k - 9), ["Pasamuro a la cocina:", "sigue en canaleta",
                "hasta el P.C. (hoja 5)"], h=1.05, alinear="der")  # fmt: skip
    _guia(lam, pm, (x - 3, y + Z_AC_P * k - 11))
    _caja_texto(
        lam,
        (x + W + 4, y + Z_AC_P * k + 6),
        [f"AC: IMC {L['tubo_ac']} bajo el techo del patio", _alim(L["cal_ac"])],
        h=1.05,
    )
    _guia(lam, px(xt + 600, Z_AC_P), (x + W + 4, y + Z_AC_P * k + 3))
    _caja_texto(
        lam,
        (x + W + 4, y + 22),
        [
            'Coraza 1" cable de baterías',
            'Coraza ¾" comunicaciones',
            f"Inversor {d['inversor_modelo']}",
        ],
        h=1.05,
    )


def detalle_equipos_descubierto(lam, x, y, d, L) -> None:
    """Alzado del muro de los equipos (patio descubierto), visto desde afuera: I11 muro este (el sur
    a la izquierda), H27 muro del patio (el este a la izquierda)."""
    b = d["bat"]
    k = 1 / 55
    e = EQ_DESC  # marco del alzado
    z_top = Z_PISO + 700  # se corta sobre la ventana del 2° piso
    largo = (Y_L - Y_R) if muro_lateral() else (X_T - X_L)  # largo del muro dibujado
    if tipo_muro() == "norte_oeste":
        largo = X_L
    W, H = largo * k, z_top * k

    def px(xm, zm):
        return (x + (X_T - xm) * k, y + zm * k)

    lam.rect(x, y, W, H, "CUBIERTA", relleno="#efe6d2")  # muro (fachada de dos pisos)
    lam.linea((x, y + Z_PISO * k), (x + W, y + Z_PISO * k), "NOTA", "discontinuo")  # entrepiso
    lam.linea((x, y + H), (x + W, y + H), "NOTA", "discontinuo")
    lam.rect(x - 3, y - 1.2, W + 6, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto((x + W / 2, y + H + 2), "MURO ESTE DE LA CASA (1° PISO)" if muro_este() else
              "MURO OESTE DEL PATIO (1° PISO)" if muro_lateral() else
              "MURO NORTE · PARTE OESTE (1° PISO)" if tipo_muro() == "norte_oeste" else
              "MURO DEL PATIO (1° PISO) · CARA NORTE", 1.3, "NOTA", "centro")  # fmt: skip
    exterior = tipo_muro() in ("este", "norte_oeste")
    lam.texto((x + 1, y - 3.2), "Piso exterior (1° piso)" if exterior else
              "Piso del patio (descubierto)", 1.1, "NOTA")  # fmt: skip
    lam.texto((x + W - 1, y + Z_PISO * k + 1), "2° piso", 1.0, "NOTA", "der")
    if VENTANA:
        q0, q1 = px(VENTANA[1], VENTANA[2]), px(VENTANA[0], VENTANA[3])  # ventana de la cocina
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "NOTA", relleno="#d6e6ef")
        lam.linea(((q0[0] + q1[0]) / 2, q0[1]), ((q0[0] + q1[0]) / 2, q1[1]), "NOTA")
        lam.texto(((q0[0] + q1[0]) / 2, q1[1] - 3), "ventana", 1.0, "NOTA", "centro")
    if DESC["columna"]:  # columna adosada al muro, hasta la losa
        c0, c1 = px(DESC["columna"][1], 0), px(DESC["columna"][0], z_top)
        lam.rect(c0[0], c0[1], c1[0] - c0[0], c1[1] - c0[1], "CUBIERTA", relleno="#e2d8c3")
        lam.texto(((c0[0] + c1[0]) / 2, y + 950 * k), "columna", 0.9, "NOTA", "centro",
                  rotacion=90)  # fmt: skip

    def r(bx, col, capa, t1, t2=""):
        xa, xb, _, _, za, zb = bx
        p0, p1 = px(xb, za), px(xa, zb)
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        t_, h_ = ajustar(t1, p1[0] - p0[0] - 0.8, 1.1, 0.6, True)
        lam.texto((cx, cy + (0.8 if t2 else 0)), t_, h_, "TEXTO", "centro", negrita=True)
        if t2:
            t_, h_ = ajustar(t2, p1[0] - p0[0] - 0.8, 0.9, 0.5)
            lam.texto((cx, cy - 1.4), t_, h_, "TEXTO", "centro")

    r(e["baterias"], "#f6e0f6", "EQUIPO", "BATERÍAS", f"{b['n']} mód. · {_f(b['kwh'])} kWh")
    r(e["inversor"], "#e9eef3", "AC", "INV.")
    r(e["tablero"], "#e6e6e6", "EQUIPO", "T.FV")
    inv, tab = e["inversor"], e["tablero"]
    xt = (tab[0] + tab[1]) / 2
    xdi, xe, ze = DESC["x_dc_in"], DESC["x_enl"], DESC["z_enl"]
    tubo(lam, [px(X_DC_D, z_top), px(X_DC_D, Z_DC_D), px(xdi, Z_DC_D), px(xdi, inv[4])], 1.1,
         "DC", "#f6c9c4", abrazaderas=7)  # fmt: skip
    if X_SUBE_D is not None:
        p_ac = [px(xt - 100, tab[4]), px(xt - 100, Z_AC_BAJO), px(X_SUBE_D, Z_AC_BAJO),
                px(X_SUBE_D, Z_PASE_D), px(X_PASE_D, Z_PASE_D)]  # fmt: skip
        xte = xt + 100
    else:
        p_ac = [px(X_PASE_D, tab[5]), px(X_PASE_D, Z_PASE_D)]
        xte = xt
    tubo(lam, p_ac, 1.5, "AC", "#cfe0f5", abrazaderas=7, uniones=16)
    tubo(lam, [px(xe, inv[4]), px(xe, ze), px(xte, ze), px(xte, tab[4])], 1.2, "AC", "#cfe0f5",
         abrazaderas=5)  # fmt: skip
    zb = e["baterias"][5]
    tubo(lam, [px(X_BAT_D, zb), px(X_BAT_D, inv[4])], 0.9, "DC", "#f6c9c4")  # baterías
    tubo(lam, [px(X_BAT_D - 70, zb), px(X_BAT_D - 70, inv[4])], 0.7, "COMUNIC", "#c7eef2")
    pm = px(X_PASE_D, Z_PASE_D)
    lam.rect(pm[0] - 1.3, pm[1] - 1.3, 2.6, 2.6, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.3, pm[1] - 1.3), (pm[0] + 1.3, pm[1] + 1.3), "ROJO")
    _caja_texto(lam, (x - 3, y + H - 2), ['DC: coraza 1" desde la losa, baja',
                f"por la fachada {donde_dc()}", "y entra por debajo al inversor",
                "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05, alinear="der")  # fmt: skip
    _guia(lam, px(X_DC_D, z_top - 400), (x - 3, y + H - 4))
    _caja_texto(lam, (x - 3, y + Z_PASE_D * k - 4), ["Pasamuro a la cocina:", "sigue en canaleta",
                "hasta el P.C. (hoja 5)"], h=1.05, alinear="der")  # fmt: skip
    _guia(lam, pm, (x - 3, y + Z_PASE_D * k - 6))
    if X_SUBE_D is not None:
        _caja_texto(lam, (x + W + 4, y + 30), [f"AC: IMC {L['tubo_ac']} por debajo de la "
                    "ventana", "(tablero → pasamuro)", _alim(L["cal_ac"])], h=1.05)  # fmt: skip
        _guia(lam, px(4900, Z_AC_BAJO), (x + W + 4, y + 27))
    else:
        _caja_texto(lam, (x + W + 4, y + 36), [f"AC: IMC {L['tubo_ac']} del tablero FV al",
                    "pasamuro" + (" (junto a la columna)" if DESC["columna"] else ""),
                    _alim(L["cal_ac"])], h=1.05)  # fmt: skip
        _guia(lam, px(X_PASE_D, (tab[5] + Z_PASE_D) / 2), (x + W + 4, y + 33))
    _caja_texto(lam, (x + W + 4, y + 16), [f"Enlace inversor ↔ tablero FV: IMC {L['tubo_ac']}"],
                h=1.05)  # fmt: skip
    _guia(lam, px((xe + xte) / 2 - 300, ze), (x + W + 4, y + 14))
    _caja_texto(lam, (x - 3, y + 12), ['Coraza 1" cable de baterías', 'Coraza ¾" comunicaciones',
                f"Inversor {d['inversor_modelo']}"], h=1.05, alinear="der")  # fmt: skip
    _guia(lam, px(X_BAT_D, 1200), (x - 3, y + 10))


def detalle_pase(lam, x, y, L) -> None:
    """Corte por el pasamuro: del patio cubierto a la cocina (ESC 1:20)."""
    k = 1 / 20
    z0, z1 = 1700.0, 3050.0
    ya, yb = Y_R + 1100, Y_R - 1000  # patio a la izquierda, cocina a la derecha

    def px(yy, zz):
        return (x + (ya - yy) * k, y + (zz - z0) * k)

    e_m = 150  # espesor del muro (supuesto)
    a, b = px(Y_R, z0), px(Y_R - e_m, z1)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#d9d4cb")
    z_ac = Z_AC_P if techo() else Z_PASE_D
    if techo():
        a, b = px(ya, Z_TECHO_P), px(Y_R, Z_TECHO_P + 120)
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#4d545c")
        lam.texto(px(ya - 100, Z_TECHO_P + 250), "Techo liviano del patio", 1.1, "NOTA")
    a, b = px(Y_R - e_m, Z_TECHO_P - 200), px(yb, Z_TECHO_P)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#cfcfcf")
    lam.texto(px(Y_R - e_m - 100, Z_TECHO_P - 115), "Techo de la cocina", 1.1, "NOTA")
    lam.texto(px(ya - 100, z0 + 120), "PATIO CUBIERTO" if techo() else "EXTERIOR", 1.2, "NOTA")
    lam.texto(px(Y_R - e_m - 100, z0 + 120), "COCINA", 1.2, "NOTA")
    # tubo IMC a lo largo del muro (en corte) y pasamuro
    c = px(Y_FACH, z_ac)
    tubo(lam, [px(Y_FACH, z_ac), px(Y_R - e_m - 40, z_ac)], 1.6, "AC", "#cfe0f5")
    caja_paso(lam, c, 3.0)
    a, b = px(Y_R - e_m, z_ac - 50), px(Y_R - e_m - 50, z_ac + 50)  # canaleta (corte)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "EQUIPO", relleno="#ffffff")
    lam.linea(((a[0] + b[0]) / 2, a[1]), ((a[0] + b[0]) / 2, b[1]), "EQUIPO")
    _caja_texto(lam, (x - 2, c[1] - 10), [
        f"IMC {L['tubo_ac']} adosado al muro" + (", bajo el techo;" if techo() else ";"),
        "caja de paso 10x10 cm IP66"], h=1.05)  # fmt: skip
    _guia(lam, c, (x + 10, c[1] - 10))
    q = px(Y_R - e_m - 25, z_ac)
    _caja_texto(lam, (q[0] + 8, q[1] - 6), ["Pasamuro sellado y canaleta con", "división (tapa)",
                "Dimensión según llenado (por confirmar)"], h=1.05)  # fmt: skip
    _guia(lam, q, (q[0] + 8, q[1] - 8))


def render_interior(lam, area, d, L) -> None:
    """Vista interior (cocina y comedor) con la canaleta hasta el tablero P.C. Esquema según las
    fotos del usuario; muebles y medidas supuestos, sin escala."""
    x0, y0, w, h = area
    a_ = 0.55
    c30, s30 = math.cos(math.radians(32)), math.sin(math.radians(32))
    U0, U1, Y1, ZT = -300.0, 7950.0, 2400.0, 2600.0
    esq = [(u, yy, z) for u in (U0, U1) for yy in (0, Y1) for z in (0, ZT)]

    def proy(u, yy, z):
        return (u + a_ * yy * c30, z - a_ * yy * s30)

    us, vs = zip(*(proy(*q) for q in esq), strict=True)
    k = min(w / (max(us) - min(us)), h / (max(vs) - min(vs)))
    ox = x0 + (w - (max(us) - min(us)) * k) / 2 - min(us) * k
    oy = y0 + (h - (max(vs) - min(vs)) * k) / 2 - min(vs) * k

    def P(u, yy, z):
        p_ = proy(u, yy, z)
        return (ox + p_[0] * k, oy + p_[1] * k)

    def tono(hexa, f):
        r, g_, b = (int(hexa[i : i + 2], 16) for i in (1, 3, 5))
        return "#{:02x}{:02x}{:02x}".format(*(min(255, int(v * f)) for v in (r, g_, b)))

    def caja(bx, col, capa="CUBIERTA"):
        u0, u1, ya, yb, za, zb = bx
        for pts, f in (
            ([(u0, yb, za), (u1, yb, za), (u1, yb, zb), (u0, yb, zb)], 1.0),
            ([(u0, ya, za), (u0, yb, za), (u0, yb, zb), (u0, ya, zb)], 0.84),
            ([(u0, ya, zb), (u1, ya, zb), (u1, yb, zb), (u0, yb, zb)], 1.07),
        ):
            lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=tono(col, f))

    def plano(pts, col, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=col)

    # recinto: piso, muro izquierdo (ventana de la cocina) y muro de cocina y comedor
    plano([(U0, 0, 0), (U1, 0, 0), (U1, Y1, 0), (U0, Y1, 0)], "#ece7de")
    plano([(U1, 0, 0), (U1, Y1, 0), (U1, Y1, ZT), (U1, 0, ZT)], "#eeeae3")
    plano([(U0, 0, 0), (2800, 0, 0), (2800, 0, ZT), (U0, 0, ZT)], "#f3f1ec")
    plano([(2800, 0, 0), (U1, 0, 0), (U1, 0, ZT), (2800, 0, ZT)], "#e6b8a2")
    plano([(0, 0, 920), (2800, 0, 920), (2800, 0, 1480), (0, 0, 1480)], "#a8a6a3", "NOTA")
    lam.linea(P(U0, 0, ZT), P(U1, 0, ZT), "CUBIERTA")
    # canaleta (primero: queda detrás de los muebles; luego se repasa en punteado)
    t_ = 100.0  # ancho dibujado de la canaleta
    for (ua, za), (ub, zb) in zip(CANALETA[:-1], CANALETA[1:], strict=True):
        caja((min(ua, ub) - t_ / 2, max(ua, ub) + t_ / 2, 0, 50, min(za, zb) - t_ / 2,
              max(za, zb) + t_ / 2), "#fbfbfb", "NOTA")  # fmt: skip
    # muebles (esquemáticos, según las fotos)
    muebles = [
        ((300, 2300, 0, 350, 1550, 2250), "#efe7da"),  # alacenas
        ((3300, 4100, 0, 400, 0, 2450), "#c9a06a"),  # mueble 1
        ((4100, 4450, 0, 40, 0, 2450), "#b4864f"),  # listones
        ((6150, 6450, 0, 40, 0, 2450), "#b4864f"),
        ((4600, 6050, 0, 420, 750, 1000), "#ffffff"),  # mueble flotante
        ((4750, 5900, 0, 250, 2050, 2350), "#fafafa"),  # aire acondicionado
        ((6650, 7450, 0, 400, 0, 2450), "#c9a06a"),  # mueble 2
        ((0, 2800, 0, 600, 0, 880), "#e2d3bb"),  # mueble bajo de la cocina
        ((0, 2800, 0, 620, 880, 920), "#8f8d8a"),  # mesón
    ]
    for bx, col in sorted(muebles, key=lambda m_: (-m_[0][0], m_[0][3])):
        caja(bx, col)
    for u0, u1 in ((3300, 4100), (6650, 7450)):  # entrepaños
        for z in (450, 900, 1400, 1900, 2400):
            lam.linea(P(u0, 400, z), P(u1, 400, z), "NOTA")
    pc = (6800, 7300, 400, 440, 1400, 2050)  # tablero de distribución (P.C.)
    caja(pc, "#ffffff", "EQUIPO")
    q = P((pc[0] + pc[1]) / 2, pc[3], (pc[4] + pc[5]) / 2)
    lam.texto((q[0], q[1] + 2.5), "P.C.", 1.4, "ROJO", "centro", negrita=True)
    # canaleta repasada (visible a través de los muebles) y pasamuro
    ruta = [P(u, 25, z) for u, z in CANALETA]
    lam.polilinea(ruta, "AC", trazo="discontinuo")
    pm = P(CANALETA[0][0] - 100, 0, CANALETA[0][1])
    lam.rect(pm[0] - 1.6, pm[1] - 1.6, 3.2, 3.2, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.6, pm[1] - 1.6), (pm[0] + 1.6, pm[1] + 1.6), "ROJO")
    # tramos numerados con su longitud
    for i, ((ua, za), (ub, zb)) in enumerate(zip(CANALETA[:-1], CANALETA[1:], strict=True), 1):
        cm = P((ua + ub) / 2, 60, (za + zb) / 2)
        lam.circulo(cm, 1.7, "AC", relleno="#ffffff")
        lam.texto(cm, f"I{i}", 1.1, "AC", "centro", negrita=True)
    # rótulos
    rot = [  # (punto, texto, desplazamiento de la caja en mm de papel)
        (pm, "Pasamuro desde el patio (equipos)", (-6, 14)),
        (P(1700, 50, 2480), "Canaleta con división bajo el techo de la cocina", (8, 18)),
        (P(3250, 50, 1300), "Baja junto al primer mueble", (-58, -6)),
        (P(5000, 50, 60), "A nivel de piso (guardaescoba), detrás de los muebles", (-30, -18)),
        (P(7720, 50, 1000), "Sube por el costado derecho del segundo mueble", (-60, -30)),
        (q, "Tablero de distribución (P.C.)", (14, 14)),
    ]
    for p_, t, (dx, dy) in rot:
        tx, ty = p_[0] + dx, p_[1] + dy
        _guia(lam, p_, (tx, ty - 1.9))
        _caja_texto(lam, (tx, ty), [t], h=1.15)
    lam.texto((x0 + 2, y0 - 3), "Vista interior desde el comedor. Muebles y medidas supuestos; "
              "esquema sin escala. Canaleta en blanco; punteado: tramo detrás de los muebles.", 1.1,
              "NOTA")  # fmt: skip


def render_interior_descubierto(lam, area, d, L) -> None:
    """Vista interior desde el comedor con la canaleta bajo el techo desde el pasamuro hasta el P.C.
    I11: muro con la ventana de la cocina a la izquierda y pasamuro en él; H27: cocina a la derecha,
    pasamuro en el muro del fondo junto a la cocina y P.C. a la izquierda. Según las fotos del
    usuario; muebles y medidas supuestos, sin escala."""
    x0, y0, w, h = area
    a_ = 0.55
    c30, s30 = math.cos(math.radians(32)), math.sin(math.radians(32))
    i11 = DESC.get("render", "i11" if VENTANA else "h27") == "i11"
    U1, Y1, ZT = (5300.0 if i11 else 6800.0), 2800.0, 2600.0
    esq = [(u, yy, z) for u in (0.0, U1) for yy in (0, Y1) for z in (0, ZT)]

    def proy(u, yy, z):
        return (u - a_ * yy * c30, z - a_ * yy * s30)  # el muro norte se abre a la izquierda

    us, vs = zip(*(proy(*q) for q in esq), strict=True)
    k = min(w / (max(us) - min(us)), h / (max(vs) - min(vs)))
    ox = x0 + (w - (max(us) - min(us)) * k) / 2 - min(us) * k
    oy = y0 + (h - (max(vs) - min(vs)) * k) / 2 - min(vs) * k

    def P(u, yy, z):
        p_ = proy(u, yy, z)
        return (ox + p_[0] * k, oy + p_[1] * k)

    def tono(hexa, f):
        r, g_, b = (int(hexa[i : i + 2], 16) for i in (1, 3, 5))
        return "#{:02x}{:02x}{:02x}".format(*(min(255, int(v * f)) for v in (r, g_, b)))

    def caja(bx, col, capa="CUBIERTA"):
        u0, u1, ya, yb, za, zb = bx
        for pts, f in (
            ([(u0, yb, za), (u1, yb, za), (u1, yb, zb), (u0, yb, zb)], 1.0),
            ([(u0, ya, za), (u0, yb, za), (u0, yb, zb), (u0, ya, zb)], 0.84),
            ([(u0, ya, zb), (u1, ya, zb), (u1, yb, zb), (u0, yb, zb)], 1.07),
        ):
            lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=tono(col, f))

    def plano(pts, col, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=col)

    # recinto: piso, muro norte con la ventana (izquierda) y muro de cocina y comedor (fondo)
    plano([(0, 0, 0), (U1, 0, 0), (U1, Y1, 0), (0, Y1, 0)], "#ece7de")
    plano([(0, 0, 0), (0, Y1, 0), (0, Y1, ZT), (0, 0, ZT)], "#f1eee8")
    if i11:
        yv0, yv1 = X_T - 150 - VENTANA[1], X_T - 150 - VENTANA[0]  # ventana en el muro norte
        plano([(0, yv0, VENTANA[2]), (0, yv1, VENTANA[2]), (0, yv1, VENTANA[3]),
               (0, yv0, VENTANA[3])], "#cfe3ea", "NOTA")  # fmt: skip
        plano([(0, 0, 0), (1900, 0, 0), (1900, 0, ZT), (0, 0, ZT)], "#f3f1ec")  # cocina
        plano([(1900, 0, 0), (U1, 0, 0), (U1, 0, ZT), (1900, 0, ZT)], "#7f8f4e")  # muro verde
        plano([(0, 0, 900), (1900, 0, 900), (1900, 0, 1500), (0, 0, 1500)], "#c9c7c3", "NOTA")
    else:  # H27: comedor (izquierda) y cocina (derecha) en el muro del fondo
        plano([(0, 0, 0), (U1, 0, 0), (U1, 0, ZT), (0, 0, ZT)], "#f4f2ee")
        plano([(4400, 0, 900), (U1, 0, 900), (U1, 0, 1500), (4400, 0, 1500)], "#d9d6d0", "NOTA")
    lam.linea(P(0, 0, ZT), P(U1, 0, ZT), "CUBIERTA")
    lam.linea(P(0, 0, ZT), P(0, Y1, ZT), "CUBIERTA")
    c = canaleta()
    t_ = 100.0  # ancho dibujado de la canaleta
    muebles = [
        ((0, 1900, 0, 600, 0, 880), "#e8e2d6"),  # mueble bajo de la cocina
        ((0, 1900, 0, 620, 880, 920), "#8f8d8a"),  # mesón
        ((250, 1900, 0, 350, 1550, 2250), "#f2ede4"),  # alacenas
        ((2700, 3600, 0, 250, 2000, 2300), "#fafafa"),  # aire acondicionado
        ((2050, 2700, 0, 40, 1050, 1900), "#d9e2e6"),  # espejo
        ((3700, 4950, 0, 420, 0, 1250), "#3a3a3a"),  # mueble del televisor
    ] if i11 else [
        ((4400, U1, 0, 600, 0, 880), "#e9e6e0"),  # muebles bajos de la cocina
        ((4400, U1, 0, 620, 880, 920), "#2f2f2f"),  # mesón oscuro
        ((4550, U1, 0, 350, 1550, 2300), "#c8a274"),  # alacenas de madera
        ((4000, 4300, 0, 300, 0, 2300), "#d8c3a0"),  # repisa
        ((1300, 2300, 0, 250, 2000, 2300), "#fafafa"),  # aire acondicionado
    ]  # fmt: skip
    for bx, col in sorted(muebles, key=lambda m_: m_[0][0]):
        caja(bx, col)
    for (ua, za), (ub, zb) in zip(c[:-1], c[1:], strict=True):
        caja((min(ua, ub) - t_ / 2, max(ua, ub) + t_ / 2, 0, 50, min(za, zb) - t_ / 2,
              max(za, zb) + t_ / 2), "#fbfbfb", "NOTA")  # fmt: skip
    u_pc = c[-1][0]
    pc = (u_pc - 230, u_pc + 230, 0, 40, c[-1][1] - 650, c[-1][1])  # tablero (P.C.)
    caja(pc, "#ffffff", "EQUIPO")
    q = P(u_pc, 40, (pc[4] + pc[5]) / 2)
    lam.texto((q[0], q[1] + 1.2), "P.C.", 1.4, "ROJO", "centro", negrita=True)
    lam.polilinea([P(u, 25, z) for u, z in c], "AC", trazo="discontinuo")
    pm = P(0, c[0][0], c[0][1]) if i11 else P(c[0][0], 0, c[0][1])  # pasamuro
    lam.rect(pm[0] - 1.6, pm[1] - 1.6, 3.2, 3.2, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.6, pm[1] - 1.6), (pm[0] + 1.6, pm[1] + 1.6), "ROJO")
    for i, ((ua, za), (ub, zb)) in enumerate(zip(c[:-1], c[1:], strict=True), 1):
        cm = P((ua + ub) / 2, 60, (za + zb) / 2)
        lam.circulo(cm, 1.7, "AC", relleno="#ffffff")
        lam.texto(cm, f"I{i}", 1.1, "AC", "centro", negrita=True)
    rot = [  # (punto, texto, desplazamiento de la caja en mm de papel)
        (pm, "Pasamuro desde el patio (equipos)", (-10, 16) if i11 else (-30, 14)),
        (P(3000, 50, c[0][1]), "Canaleta con división bajo el techo (cocina y comedor)", (6, 16)),
        (P(u_pc, 50, (c[1][1] + c[2][1]) / 2), "Baja al tablero", (16, 6)),
        (q, "Tablero de distribución (P.C.)", (16, -6)),
    ]
    if i11:
        rot.append((P(0, (yv0 + yv1) / 2, VENTANA[3] - 200), "Ventana de la cocina (muro este)",
                    (8, 34)))  # fmt: skip
    for p_, t, (dx, dy) in rot:
        tx, ty = p_[0] + dx, p_[1] + dy
        _guia(lam, p_, (tx, ty - 1.9))
        _caja_texto(lam, (tx, ty), [t], h=1.15)
    lam.texto((x0 + 2, y0 - 3), "Vista interior desde el comedor. Muebles y medidas supuestos; "
              "esquema sin escala.", 1.1, "NOTA")  # fmt: skip


def tabla_canaleta(lam, x, y, L) -> None:
    filas = [(f"I{i}", t, math.dist(a, b) / 1000) for i, (t, a, b) in enumerate(
        zip(desc_canaleta(), canaleta()[:-1], canaleta()[1:], strict=True), 1)]  # fmt: skip
    cols = [("TRAMO", 12), ("RECORRIDO", 78), ("m", 14)]
    hf = 4.0
    xx = x
    for t, cw in cols:
        lam.rect(xx, y - hf, cw, hf, "CAJETIN", relleno="#d9d9d9")
        lam.texto((xx + cw / 2, y - hf / 2), t, 1.3, "TEXTO", "centro", negrita=True)
        xx += cw
    yy = y - hf
    for f_ in [*filas, ("", "TOTAL CANALETA (estimado)", L["ac_interior"])]:
        xx = x
        for (_t, cw), v in zip(cols, (f_[0], f_[1], f"{f_[2]:.2f}"), strict=True):
            lam.rect(xx, yy - hf, cw, hf, "CAJETIN")
            t_, h_ = ajustar(v, cw - 1.6, 1.2)
            lam.texto((xx + (cw / 2 if cw < 20 else 0.8), yy - hf / 2), t_, h_, "TEXTO",
                      "centro" if cw < 20 else "izq_medio", negrita=not f_[0])  # fmt: skip
            xx += cw
        yy -= hf


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    MODO["cubierto"] = str(d["casa"]).upper() in CASAS_CUBIERTO
    MODO["descubierto"] = str(d["casa"]).upper() in CASAS_DESCUBIERTO
    global PASO_FILAS
    PASO_FILAS = 2500.0
    if MODO["descubierto"]:
        configurar_desc(str(d["casa"]))
        PASO_FILAS = DESC.get("paso", 2500.0)
    MODO["cal"] = "6"  # usuario: todos los alimentadores AC en 6 AWG (antes 8 AWG en 10 kW)
    MODO["tubo"] = '1¼"' if MODO["cal"] == "8" else '2"'
    g = geometria()
    mods = colocar(g, d["modulos"])
    dc, ac, existente, L = rutas(g, mods)
    conj = json.loads((INSUMOS / "doral.json").read_text(encoding="utf-8"))
    titulo = f"CASA {d['casa']} - CONDOMINIO DORAL (INGENIERÍA TIPO)"
    llenado = 10 * 0.327  # 10 conductores 6 AWG THHN (cm², NEC cap. 9 tabla 5)
    pct = llenado / (2.373 / 0.24)  # misma área útil del tubo de 1¼" del cálculo anterior
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp) y un inversor "
        f"{d['inversor_modelo']}.",
        "Estructura lastrada al sur (180°) a 10°, filas seguidas cada "
        f"{_f(PASO_FILAS / 1000, 1)} m, columnas alineadas.",
        "Reubicar 2 condensadoras, la caja y un extractor según la hoja 1."
        if not (MODO["descubierto"] and DESC.get("cubierta_libre"))
        else "La 2ª fila pasa sobre la claraboya (usuario): apoyos fuera de la lámina traslúcida; "
        "verificar en obra. Cubierta noroeste libre (supuesto).",
        f'Tubería de 1¼" existente: 10 conductores 6 AWG ≈ {_f(llenado, 1)} cm² '
        f"(≈ {pct * 100:.0f} %); verificar llenado y factor de agrupamiento (NTC 2050).",
        *SUPUESTOS,
    ]
    if cubierto():
        notas[3:] = [
            f"Casa {d['casa']}: sin patio en el 2° piso; techo liviano (≈ 2,8 m, supuesto) y patio "
            "cubierto en el 1° piso con los equipos en su muro."
            if techo()
            else f"Casa {d['casa']}: equipos en el muro este de la casa (1° piso): inversor sobre "
            "las baterías, ventana de la cocina y tablero FV, según la foto del usuario."
            if muro_este()
            else f"Casa {d['casa']}: equipos en el muro "
            + (
                "oeste del patio"
                if muro_lateral()
                else "norte de la parte oeste, girando la esquina del patio,"
                if tipo_muro() == "norte_oeste"
                else "del patio"
            )
            + " (1° piso): inversor "
            "sobre las baterías y tablero FV "
            + ("a los lados de la columna" if DESC["columna"] else "a los lados de la ventana")
            + ", según la foto del usuario.",
            "AC al P.C. por pasamuro y canaleta interior con división (como el ejemplo de obra); "
            f"tamaño según el llenado de 10 conductores {MODO['cal']} AWG (por confirmar).",
            "Recorrido interior según fotos del usuario; longitudes estimadas, confirmar en obra.",
            SUPUESTOS[0],
        ]
    out: list[Lamina] = []
    total = 5 if cubierto() else 4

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
    if cubierto():  # sin fotos (usuario): localización y resumen
        _titulo_vista(lam, 14, 244, 1, "Localización y resumen del sistema")
        lam.texto((22, 239.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f} · Cartagena", 1.4,
                  "NOTA")  # fmt: skip
        _resumen(lam, 14, 234, d, mods, ancho=104, orientacion="Sur (180°), 10°")
    else:
        foto = INSUMOS / "doral_i10_ruta.png"
        fw = 104
        lam.imagen(foto, 14, 194, fw, fw * 460 / 863)
        lam.rect(14, 194, fw, fw * 460 / 863, "CAJETIN")
        _titulo_vista(lam, 14, 188, 1, "Vista aérea: contorno, equipos y ruta AC")
        lam.texto((22, 183.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f} · Cartagena", 1.4,
                  "NOTA")  # fmt: skip
        _resumen(lam, 14, 178, d, mods, ancho=104, orientacion="Sur (180°), 10°")
    m = Marco(zona_planta(g), (120, 104, 132, 150),
              n_opciones=(75, 100, 125))  # fmt: skip
    _planta(lam, m, g, mods)
    _norte(lam, 246, 248)
    _escala(lam, 124, 104, m.n)
    _titulo_vista(lam, 124, 98, 2, "Distribución de módulos", f"ESC 1:{m.n}")
    por_fila = max(sum(1 for o in mods if abs(o.bounds[1] - q.bounds[1]) < 1) for q in mods)
    detalle_estructura(lam, 96, 62, por_fila)
    _titulo_vista(
        lam, 14, 92, 3, "Detalle estructura lastrada (por fila)", "ESC 1:40 (cotas en mm)"
    )
    tabla_materiales_compacta(lam, 256, 250, materiales_obra(d, L))
    cerrar(
        lam,
        [
            "Materiales: tubería y canaleta sobre la ruta + 10 %; el cable incluye la "
            "canaleta interior."
            if cubierto()
            else "Materiales: tubería nueva sobre la ruta + 10 %; cable incluye el tramo existente."
        ],
    )

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = Marco(
        zona_planta(g),
        (14, 66, 256, 182),
        n_opciones=(50, 75, 100),
    )
    _planta(lam, m, g, mods)
    en_muro = en_eje_muro if cubierto() and not techo() else (
        lambda q: abs(q[1] - Y_FACH) < 1)  # fmt: skip
    i_fach = next(i for i, q in enumerate(dc) if en_muro(q))
    dc_p = [q[:2] for q in dc[: i_fach + 1]]
    ac_p = [q[:2] for q in (ac if cubierto() else ac[1:])]
    ac_p = [q for i, q in enumerate(ac_p) if i == 0 or math.dist(q, ac_p[i - 1]) > 1]
    dc_p = [q for i, q in enumerate(dc_p) if i == 0 or math.dist(q, dc_p[i - 1]) > 1]
    reservar(lam, [m(q) for q in (dc_p[0], dc_p[-1], ac_p[0], ac_p[-1])])
    ruta_planta(lam, m, dc_p, "DC", "#f6c9c4", "DC-")
    ruta_planta(lam, m, ac_p, "AC", "#cfe0f5", "AC-")
    caja_paso(lam, m(dc_p[0]), 2.4)
    marcas = ((dc_p[-1], "↓", "DC"), (ac_p[0], "↑", "AC"),
              (ac_p[-1], "→" if cubierto() else "↓", "ROJO"))  # fmt: skip
    for p, t, capa in marcas:
        lam.circulo(m(p), 1.6, capa)
        lam.texto(m(p), t, 1.3, capa, "centro", negrita=True)
    _norte(lam, 258, 248)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    if cubierto():
        _caja_texto(lam, (278, 104), [
            "RUTA DC (rojo)", 'Coraza 1" adosada a la losa, soportes c/ 1,5 m',
            "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
            f"Baja {L['dc_vertical']:.1f} m por la fachada" + (" y el techo del patio (↓)"
                                                              if techo() else " al inversor (↓)"),
            f"Longitud total DC: {L['dc_total']:.1f} m",
        ], h=1.25)  # fmt: skip
        _caja_texto(lam, (278, 80), [
            "RUTA AC (azul)", f"IMC {L['tubo_ac']} " + (
                "por el muro del patio, bajo el techo" if techo()
                else "por el muro este, bajo la ventana" if muro_este()
                else "del tablero FV al pasamuro"),
            _alim(L["cal_ac"]), "Pasamuro a la cocina (→) y canaleta hasta el P.C. (hoja 5)",
            f"{'Patio' if techo() else 'Exterior'} {L['ac_nuevo']:.1f} m + canaleta "
            f"{L['ac_interior']:.1f} m",
        ], h=1.25)  # fmt: skip
    else:
        _caja_texto(lam, (278, 104), [
            "RUTA DC (rojo)", 'Coraza 1" adosada a la losa, soportes c/ 1,5 m',
            "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
            f"Baja {L['dc_vertical']:.1f} m por la fachada al patio del 2° piso (↓)",
            f"Longitud total DC: {L['dc_total']:.1f} m",
        ], h=1.25)  # fmt: skip
        _caja_texto(lam, (278, 80), [
            "RUTA AC (azul)", 'Nueva: IMC 1¼" del patio a la losa y por los pretiles',
            _alim(MODO["cal"]),
            'Existente: tubería 1¼" de reserva hasta el tablero (↓)',
            f"Nueva {L['ac_nuevo']:.1f} m + existente {L['ac_existente']:.1f} m",
        ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, ("Baja por la fachada y pasa el techo del patio" if techo()
                else "Baja por la fachada al inversor (1° piso)") if cubierto()
                else "Bajante por fachada al patio del 2° piso")  # fmt: skip
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 200, 186), g, mods, dc, ac, existente)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    if cubierto():
        if techo():
            detalle_equipos_cubierto(lam, 270, 162, d, L)
            _titulo_vista(lam, 222, 248, 2, "Equipos en el muro del patio cubierto", "ESC 1:55")
        else:
            detalle_equipos_descubierto(lam, 270, 168, d, L)
            _titulo_vista(lam, 222, 248, 2, "Equipos en el muro este (1° piso)" if muro_este()
                          else "Equipos en el muro oeste del patio" if muro_lateral()
                          else "Equipos en el muro norte (parte oeste)"
                          if tipo_muro() == "norte_oeste"
                          else "Equipos en el muro del patio (1° piso)", "ESC 1:55")  # fmt: skip
        detalle_pase(lam, 250, 74, L)
        _titulo_vista(
            lam,
            222,
            150,
            3,
            (
                "Pasamuro del patio a la cocina (corte)"
                if techo()
                else "Pasamuro a la cocina (corte)"
            ),
            "ESC 1:20",
        )
        cerrar(lam, ["Por el IMC y la canaleta van la acometida hacia los equipos y el retorno de "
                     f"cargas críticas (2 alimentadores en {L['cal_ac']} AWG)."])  # fmt: skip
    else:
        detalle_equipos(lam, 272, 164, d)
        _titulo_vista(lam, 222, 248, 2, "Detalle de equipos (patio del 2° piso)", "ESC 1:50")
        detalle_punto_conexion(lam, 248, 64)
        _titulo_vista(lam, 222, 150, 3, "Detalle hasta el tablero (tubería existente)", "ESC 1:90")
        cerrar(lam, ["Por el tubo de 1¼\" van la acometida hacia los equipos y el retorno de "
                     f"cargas críticas (2 alimentadores en {MODO['cal']} AWG)."])  # fmt: skip

    # --- Hoja 4: detalles constructivos ----------------------------------------------------
    lam = nueva(4, "DET", "Detalles de estructura lastrada y rutas DC / AC")
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo}", 3.0, "TEXTO", negrita=True)
    n_filas = len(_filas(mods))
    _titulo_vista(lam, 16, 248, 1, f"Estructura lastrada: {d['modulos']} módulos en {n_filas} "
                  "filas alineadas", "SIN ESCALA (cotas en mm)")  # fmt: skip
    detalle_lastrada_3d(lam, (14, 150, 214, 92), mods=mods, sep=20.0)
    _titulo_vista(lam, 234, 248, 2, "Corte lateral de la estructura", "ESC 1:20 (cotas en mm)")
    corte_lastrada(lam, 236, 186, paso=PASO_FILAS)

    def escena(lam_, P, prof, f):
        _escena(lam_, P, prof, g, mods, dc, ac, existente, f)

    desc_dc = L.get("desc_dc") or DESC_DC.get(
        len(dc) - 1, [f"Tramo {i}" for i in range(1, len(dc))]
    )
    desc_ac = L.get("desc_ac") or (
        DESC_AC if len(DESC_AC) == len(ac) - 1 else [f"Tramo {i}" for i in range(1, len(ac))]
    )
    _titulo_vista(lam, 16, 146, 3, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (14, 58, 196, 84), dc, desc_dc, "dc", _vista, escena, NOTAS_RUTA["dc"])
    _titulo_vista(lam, 214, 146, 4, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    if cubierto():
        notas_ac = [f'C1 a C{len(ac) - 2}: curvas IMC {L["tubo_ac"]} de 90°; caja de paso donde',
                    "llega el inversor. Uniones cada 3 m; abrazaderas cada",
                    "1,5 m y a 30 cm de cada curva. Pasamuro sellado.",
                    "Tubo adosado al muro del patio (no en el aire)."]  # fmt: skip
        detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", _vista, escena, notas_ac,
                     extra=[("I", "Canaleta interior hasta el P.C. (hoja 5)",
                             L["ac_interior"])])  # fmt: skip
    else:
        detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", _vista, escena, NOTAS_AC,
                     extra=[("E", 'Tubo existente 1¼" al tablero (+2 m interno, sup.)',
                             L["ac_existente"])])  # fmt: skip
    cerrar(lam, [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "Bloques de concreto esquemáticos: dimensiones, peso y cantidad según proveedor.",
    ])  # fmt: skip

    # --- Hoja 5 (patio cubierto): recorrido interior en canaleta hasta el P.C. --------------
    if cubierto():
        lam = nueva(5, "INT", "Recorrido interior en canaleta hasta el tablero (P.C.)")
        lam.texto((14, 258), f"LLEGADA AL TABLERO (P.C.) POR CANALETA · {titulo}", 3.0, "TEXTO",
                  negrita=True)  # fmt: skip
        (render_interior if techo() else render_interior_descubierto)(lam, (14, 66, 268, 172), d,
                                                                       L)  # fmt: skip
        _titulo_vista(lam, 16, 248, 1, "Vista interior: cocina y comedor", "SIN ESCALA")
        _titulo_vista(lam, 292, 248, 2, "Tramos de canaleta", "")
        tabla_canaleta(lam, 294, 240, L)
        _caja_texto(lam, (294, 200), [
            "CANALETA (AC)", "Canaleta con división y tapa, como el ejemplo de obra",
            f"Lleva {_alim(L['cal_ac'])}",
            "Tamaño según el llenado (por confirmar)",
            *(["Adosada al muro: bajo el techo en la cocina y como",
               "guardaescoba en el comedor; ángulos y uniones de la",
               "misma línea; tapa final en el tablero (P.C.).",
               "Pasamuro sellado desde el patio cubierto."] if techo() else
              ["Adosada al muro bajo el techo por la cocina y el",
               "comedor y baja al tablero; ángulos y uniones de la",
               "misma línea; tapa final en el tablero (P.C.).",
               "Pasamuro sellado desde el patio."]),
        ], h=1.2, anchura=112)  # fmt: skip
        cerrar(lam, ["Muebles de cocina y comedor esquemáticos; ubicar la canaleta detrás o "
                     "junto a ellos sin desmontarlos."])  # fmt: skip
    return out


# Nombres de casa corregidos por el usuario (el Excel trae "11" para la casa I11)
ALIAS = {"11": "I11"}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_doral")
    p.add_argument("excel", type=Path)
    p.add_argument("--casa", default="I10")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    casas = pvsyst.leer_casas(args.excel)
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan(casas, modulo)
    sel = [(c, f) for c, f in zip(casas, filas, strict=True)
           if "DORAL" in _slug(c["proyecto"])
           and _slug(ALIAS.get(str(c["casa"]), str(c["casa"]))) == _slug(args.casa)]  # fmt: skip
    if not sel:
        print("Casa no encontrada en Doral.")
        return 1
    d = datos_casa(*sel[0], bib)
    d["casa"] = ALIAS.get(str(d["casa"]), d["casa"])
    lams = laminas(d, args.fecha, _disenador())
    ruta = a_pdf(lams, SALIDA / f"PRO-ELE-DORAL-C{_slug(args.casa)}-PLANOS.pdf")
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
