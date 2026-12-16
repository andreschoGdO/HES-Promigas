"""Planos de obra de las casas de Prado Verde Primavera (cajetín Promigas, A3).

Hojas por casa:
1. Localización y distribución de módulos, con el detalle de la estructura lastrada.
2. Ruta de cableado DC y su detalle.
3. Ubicación de equipos, ruta AC y detalle hasta el punto de conexión.

La geometría de la vivienda sale del plano tipo del usuario (PL-EL-DM-FV-PRADO_VERDE_PRIMAVERA-
CASA60, lote pequeño; casa 18 para lote grande), calibrado con las medidas del módulo (2278 × 1134
mm) y puesto en espejo según el lado de la manzana. Los módulos van hacia el sur en estructura
lastrada a 10° (usuario). Supuestos marcados en `SUPUESTOS`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

from shapely import affinity
from shapely.geometry import Point, Polygon, box

from engine import validar
from engine.planos import cajetin
from engine.planos.lamina import CAPAS, Lamina, a_pdf, reservar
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

INSUMOS = SALIDA / "insumos"
CAPAS.update({"BRILLO": (7, "#ffffff", 0.25), "SOMBRA": (8, "#333333", 0.35)})
S = 7.4  # mm por píxel del plano tipo de la casa 60 (calibrado con el módulo)

SUPUESTOS = [
    "Geometría de la vivienda tomada del plano tipo de la casa 60 (lote pequeño), en espejo "
    "según el lado de la manzana.",
    "Norte del mapa del conjunto girado 10° (comparado con la vista satelital de los planos "
    "tipo): por confirmar.",
]

# Plano tipo casa 60 (lote pequeño), en píxeles del plano de referencia (x a la derecha, y abajo).
_C60 = {
    "lote": [(15, 65), (1760, 92), (1760, 480), (1862, 485), (1952, 975), (485, 935), (15, 935)],
    "cubierta": [(497, 338), (660, 338), (1862, 485), (1952, 975), (485, 935)],
    "cubierta_alta": [(740, 72), (1760, 92), (1760, 470), (740, 350)],
    "balcon": [(497, 70), (740, 70), (740, 338), (497, 338)],
    "patio": [(15, 65), (485, 65), (485, 935), (15, 935)],
    "tanque": ((1012, 276), 77),
    "aa": [((692, 788), (795, 832)), ((1533, 797), (1636, 841)), ((1762, 880), (1865, 925))],
    "baterias": ((500, 70), (615, 97)),
    "inversor": ((637, 70), (690, 110)),
    "tablero": ((698, 135), (737, 187)),
    "bajante_dc": (630, 338),  # llegada de la coraza DC al balcón
    "bajante_ac": (497, 338),  # esquina del balcón: bajante por fachada al 1° piso
}

# Casas de Primavera: manzana, lado (espejo si el frente da a la izquierda del mapa), tipo de lote
# y posición en la foto del mapa del conjunto (píxeles de primavera_mapa.png).
CASAS = {
    "434": {"manzana": "A", "espejo": True, "lote": "pequeno", "mapa": (78, 238)},
    "54": {"manzana": "N", "espejo": True, "lote": "pequeno", "mapa": (236, 464)},
    "75": {
        "manzana": "Ñ",
        "espejo": True,
        "lote": "pequeno",
        "mapa": (322, 349),
        "reubicar_aa": True,
    },
    "389": {"manzana": "D", "espejo": True, "lote": "pequeno", "mapa": (310, 178)},
    "413": {"manzana": "B", "espejo": False, "lote": "pequeno", "mapa": (186, 212)},
    "381": {"manzana": "D", "espejo": False, "lote": "pequeno", "mapa": (340, 189)},
    "423": {
        "manzana": "B",
        "espejo": False,
        "lote": "pequeno",
        "mapa": (168, 256),
        "equipos": "patio1",  # usuario: equipos en el patio (1° piso), entrada directa a la cocina
    },
    "31": {
        "manzana": "LL",
        "espejo": True,
        "lote": "pequeno",
        "mapa": (153, 484),
        "reubicar_aa": True,
        "equipos": "callejon",  # usuario: equipos a mitad del callejón lateral (1° piso)
    },
    "81": {
        "manzana": "O",
        "espejo": True,
        "lote": "pequeno",
        "mapa": (321, 440),
        "reubicar_aa": True,
    },
    "405": {
        "manzana": "C",
        "espejo": True,
        "lote": "pequeno",
        "mapa": (231, 202),
        "reubicar_aa": True,
    },
}
ROT_MAPA_DEG = -10.0  # el "arriba" del mapa apunta al azimut 10° (supuesto)
# Conjunto al que pertenece la casa (Prado Verde reutiliza la tipología de Primavera)
CONJUNTO = {
    "titulo": "PRADO VERDE PRIMAVERA", "mapa": "primavera_mapa.png", "mapa_px": (414, 550),
    "json": "primavera.json", "supuestos": SUPUESTOS,
    "techo": "dos_cubiertas",
}  # fmt: skip
# Cubierta según las fotos de obra (usuario): una fila de hasta 9 módulos verticales en la cubierta
# baja y otra de hasta 7 en la alta; el tanque en una esquina de la alta y los aires en los bordes.
FONDO_BAJA = 2900.0  # fondo de la cubierta baja (norte-sur), supuesto
# Autotransformador Victron 120/240 V 50 A (ficha del usuario): 460 × 214 × 110 mm, IP21
AUTOTRANSF = "Autotransformador Victron 120/240 V 50 A"


def en_losa1() -> bool:
    """Equipos sobre la losa del 1° piso, contra el muro del volumen de 2 pisos; acometida baja
    por la ventana de la esquina, autotransformador y medidor al otro lado (Prado Verde 110)."""
    return CONJUNTO.get("equipos") == "losa1"


def equipos_losa1(g) -> dict[str, tuple]:
    """Cajas en marco local: equipos sobre la losa (z desde Z_PISO) contra el muro del volumen
    alto, ventana en la esquina y, al otro lado, autotransformador y medidor; tablero de la cocina
    en el nivel inferior. Dimensiones esquemáticas salvo el autotransformador (ficha Victron)."""
    bx0, by0, bx1, by1 = _local(g["balcon"]).bounds
    alta = _local(g["cubierta_alta"]).bounds
    este = alta[0] >= bx1 - 50  # muro del volumen alto al este (si no, al oeste)
    xw = bx1 if este else bx0
    sg = -1 if este else 1  # hacia dónde sobresalen los equipos (al interior de la losa)
    zp = Z_PISO

    def caja(prof, y0, y1, z0, z1, lado=sg):
        a, b = sorted((xw, xw + lado * prof))
        return (a, b, y0, y1, z0, z1)

    # baterías en el piso y, encima, inversor y SmartGuard lado a lado: el tramo de muro libre
    # antes de la ventana de la esquina es corto (≈ 1,1 m). Huawei (fichas): SUN2000 425 × 376,5
    # × 150 mm, SmartGuard 485 × 355 mm; batería LUNA2000-7-E1 esquemática (como en la 174)
    y = by0 + 50
    out = {
        "baterias": caja(220, y, y + 670, zp, zp + 900),
        "inversor": caja(150, y + 30, y + 455, zp + 1300, zp + 1676.5),
        "tablero": caja(150, y + 535, y + 1020, zp + 1300, zp + 1655),
    }
    out["ventana"] = caja(150, by1 - 650, by1 - 150, zp + 900, zp + 2300)
    # al otro lado del muro (interior), junto a la ventana: autotransformador sobre el medidor
    yv0 = by1 - 650
    out["auto"] = caja(110, yv0 - 250, yv0 - 36, zp + 1100, zp + 1560, -sg)
    out["medidor"] = caja(110, yv0 - 250, yv0 - 36, zp + 650, zp + 950, -sg)
    out["pc"] = caja(120, yv0 - 600, yv0 - 100, 1100, 1900, -sg)  # tablero en la cocina (nivel 1)
    out["_xw"] = (xw, sg, 0, 0, 0, 0)
    return out


CASA_MODO: dict[str, Any] = {"equipos": None}  # modo de la casa en curso (lo fija geometria)
Z_DC_C, Z_AC_C = 2450.0, 2250.0  # DC y AC por el muro del callejón, bajo su cubierta (2,6 m)
ANCHO_CALLEJON = 2500.0  # ancho del callejón (supuesto)
VISTA = {"desde": "NE"}  # observador de la vista 3D en curso (caras visibles de caja3d)


def en_callejon() -> bool:
    """Equipos en un muro del 1° piso (callejón de la casa 31; patio de la 423; fachada de la casa
    hacia el patio en Prado Verde 174)."""
    return CASA_MODO.get("equipos") in ("callejon", "patio1", "fachada", "lateral")


def es_fachada() -> bool:
    """Prado Verde 174 y 137 (usuario): equipos Huawei en un muro del patio (1° piso), AC en
    canaleta hasta un pasamuro y por el interior hasta el P.C."""
    return CASA_MODO.get("equipos") in ("fachada", "lateral")


def es_lateral() -> bool:
    """Prado Verde 137 (usuario): equipos en el muro corto del patio techado junto a la cocina
    (perpendicular a la casa), inversor en la esquina con el muro largo; autotransformador en la
    fachada junto a la puerta de la cocina y pasamuro sobre ella."""
    return CASA_MODO.get("equipos") == "lateral"


# 137 (usuario): posiciones a lo largo del muro de equipos (a, desde la esquina con el muro largo
# del patio, a la derecha vista desde el patio) y en la fachada (t, desde el muro de equipos);
# puerta de la cocina y alturas supuestas
LAT = {"inversor": (300.0, 725.0), "baterias": (177.5, 847.5), "tablero": (900.0, 1385.0),
       "auto_t": (200.0, 414.0), "a_dc": 110.0, "a_dc_in": 400.0, "a_can": 640.0,
       "pase_t": 1075.0, "z_pase": 2300.0, "z_ac": 2550.0, "techo": 2700.0,
       "cocina": (650.0, 1500.0, 2100.0)}  # fmt: skip

Z_DC_F, Z_E_F, Z_PASE_F = 1200.0, 1010.0, 2450.0  # 174: DC bajo el inversor, canaleta, pasamuro
Z_DC_TOP = 2900.0  # 174: la DC cruza por la corona del muro (2,8 m), lejos del pasamuro
D_DC_F = 230.0  # 174: eje de la DC sobre el muro, por delante de la AC (90 mm) para no montarse
A_COL, L_COL, H_COL = 2000.0, 2000.0, 2800.0  # 174: muro de la bajante (supuesto): a lo largo
# de la fachada desde la esquina del frente, saliente hacia el patio y altura
E_COL = 150.0  # 174: es un muro delgado (usuario), no un volumen


def es_callejon() -> bool:
    return CASA_MODO.get("equipos") == "callejon"


def lugar() -> str:
    return "callejón" if es_callejon() else "patio"


def marco_muro(g) -> dict[str, Any]:
    """Muro del 1° piso con los equipos, en el marco local: origen o, eje u a lo largo del muro,
    normal n hacia el exterior (callejón o patio), tramo a0..a1 y extremo de la bajante DC (fin).
    Casa 31: muro sur hacia el callejón (fin al este). Casa 423: muro hacia el patio (fin al
    fondo)."""
    casa = _local(g["cubierta"]).union(_local(g["cubierta_alta"]))
    cx0, cy0, cx1, cy1 = casa.bounds
    if es_callejon():
        return {"o": (0.0, cy0), "u": (1.0, 0.0), "n": (0.0, -1.0), "a0": cx0, "a1": cx1, "fin": 1}
    if es_fachada():  # 174 (usuario): cara lateral de la columna de la bajante, perpendicular a
        # la fachada hacia el patio y mirando a la puerta; a = 0 en la fachada, crece hacia el patio
        px0, py0, px1, py1 = _local(g["patio"]).bounds
        este = (px0 + px1) / 2 > (cx0 + cx1) / 2
        xc = cx1 if este else cx0
        sx = -1.0 if este else 1.0  # del patio hacia la casa
        if es_lateral():  # 137: muro de equipos (corto, junto a la cocina) desde el muro largo
            fondo = px1 - px0
            return {"o": (xc - sx * fondo, py0), "u": (sx, 0.0), "n": (0.0, 1.0), "a0": 0.0,
                    "a1": fondo, "fin": -1, "x_casa": xc, "y_frente": py1, "sx": sx,
                    "largo": py1 - py0}  # fmt: skip
        return {"o": (xc, py1 - A_COL), "u": (-sx, 0.0), "n": (0.0, -1.0), "a0": 0.0,
                "a1": L_COL, "fin": -1, "x_casa": xc, "y_frente": py1, "sx": sx}  # fmt: skip
    # casa 423 (usuario): muro del frente del patio descubierto, el que forma la L con la casa;
    # a lo largo del muro desde la esquina de la L (a = 0) hacia el lindero
    px0, py0, px1, py1 = _local(g["patio"]).bounds
    este = (px0 + px1) / 2 > (cx0 + cx1) / 2  # patio al este de la casa
    xc = cx1 if este else cx0
    sx = -1.0 if este else 1.0  # del patio hacia la casa
    return {"o": (xc, py1), "u": (-sx, 0.0), "n": (0.0, -1.0), "a0": 0.0,
            "a1": abs(xc - (px1 if este else px0)), "fin": -1, "x_casa": xc, "y_frente": py1,
            "sx": sx}  # fmt: skip


def W(fr, a: float, d: float) -> tuple[float, float]:
    """Punto a lo largo del muro (a) y a una distancia d hacia el exterior (negativa: interior)."""
    (ox, oy), (ux, uy), (nx, ny) = fr["o"], fr["u"], fr["n"]
    return (ox + ux * a + nx * d, oy + uy * a + ny * d)


def caja_muro(fr, a0, a1, d0, d1, z0, z1) -> tuple:
    p0, p1 = W(fr, a0, d0), W(fr, a1, d1)
    return (min(p0[0], p1[0]), max(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[1], p1[1]), z0, z1)


def _a_equipos(g) -> dict[str, tuple[float, float]]:
    """Tramos (a0, a1) de cada equipo a lo largo del muro y posición del pasamuro."""
    fr = marco_muro(g)
    if es_callejon():  # a mitad del callejón: baterías + inversor, tablero y pasamuro a la derecha
        am = (fr["a0"] + fr["a1"]) / 2
        out = {"baterias": (am - 600, am + 251), "inversor": (am - 375, am + 25),
               "tablero": (am + 450, am + 850)}  # fmt: skip
        out["pase"] = (out["tablero"][1] + 350,) * 2
        return out
    if es_lateral():  # 137 (usuario): desde la esquina, inversor sobre baterías y SmartGuard
        out = {k: LAT[k] for k in ("tablero", "inversor", "baterias")}
        out["pase"] = (fr["a1"],) * 2
        return out
    if es_fachada():  # 174 (foto del usuario, desde la puerta): SmartGuard (afuera), inversor
        # sobre la batería y trafo junto a la fachada, donde está el pasamuro
        out = {"auto": (150.0, 450.0), "inversor": (600.0, 1025.0), "tablero": (1200.0, 1685.0),
               "baterias": (478.0, 1148.0)}  # fmt: skip
        out["pase"] = (0.0, 0.0)
        return out
    # patio (423, usuario): en el muro del frente del patio, desde la esquina de la L: inversor,
    # tablero FV y baterías; la AC sale por la esquina hacia el pasamuro de la cocina
    out = {"inversor": (300.0, 700.0), "tablero": (850.0, 1250.0), "baterias": (1400.0, 2251.0)}
    out["pase"] = (90.0, 90.0)
    return out


def equipos_callejon(g) -> dict[str, tuple]:
    """Cajas de los equipos en el muro del 1° piso (callejón o patio)."""
    fr = marco_muro(g)
    a = _a_equipos(g)
    if es_lateral():  # 137: autotransformador (ficha Victron) en la fachada, bajo techo
        return {
            "baterias": caja_muro(fr, *a["baterias"], 0, 220, 0, 900),
            "inversor": caja_muro(fr, *a["inversor"], 0, 150, 1300, 1676.5),
            "tablero": caja_muro(fr, *a["tablero"], 0, 150, 1300, 1655),
            "auto": caja_muro(fr, fr["a1"] - 110, fr["a1"], *LAT["auto_t"], 1200, 1660),
        }
    if es_fachada():  # Huawei (fichas): SmartGuard 485 × 355, SUN2000 425 × 376,5 × 150 mm;
        # batería LUNA2000-7-E1 y gabinete IP del autotransformador esquemáticos
        return {
            "baterias": caja_muro(fr, *a["baterias"], 0, 220, 0, 900),
            "inversor": caja_muro(fr, *a["inversor"], 0, 150, 1300, 1676.5),
            "tablero": caja_muro(fr, *a["tablero"], 0, 150, 1300, 1655),
            "auto": caja_muro(fr, *a["auto"], 0, 250, 1200, 1760),
        }
    return {
        "baterias": caja_muro(fr, *a["baterias"], 0, 220, 0, 900),
        "inversor": caja_muro(fr, *a["inversor"], 0, 240, 1150, 1750),
        "tablero": caja_muro(fr, *a["tablero"], 0, 200, 800, 1600),
    }


def a_pase(g) -> float:
    return _a_equipos(g)["pase"][0]


def a_esquina(g) -> float:
    fr = marco_muro(g)
    return fr["a1"] if fr["fin"] > 0 else fr["a0"]


def a_bajante(g) -> float:
    """Posición de la bajante DC a lo largo del muro: en la 31 por fuera de la esquina; en la 423
    sobre la cara hacia el patio, entre el final del patio y el callejón."""
    fr = marco_muro(g)
    if es_callejon():
        return a_esquina(g) + fr["fin"] * 90
    if es_lateral():  # 137: baja en la esquina con el muro largo del patio (foto)
        return LAT["a_dc"]
    if es_fachada():  # 174: entre el inversor y el SmartGuard
        return 1110.0
    return fr["a0"]  # 423: la DC llega por la esquina de la L


def pase_423(g) -> tuple[float, float]:
    """Pasamuro de la 423: en el muro de la casa hacia el patio, junto a la esquina de la L (174:
    en la fachada, a la derecha del autotransformador)."""
    fr = marco_muro(g)
    if es_lateral():  # 137: sobre la puerta de la cocina
        return W(fr, fr["a1"], LAT["pase_t"])
    if es_fachada():  # en la fachada, junto a la cara de la columna
        return W(fr, 0, 90)
    return (fr["x_casa"], fr["y_frente"] - 400)


Z_AC_IN = 2450.0  # AC por el interior del 1° piso, bajo el techo (supuesto)


def marco_balcon(g) -> dict[str, float]:
    """Referencias del balcón en el marco local: muro hacia el volumen alto (xi_), sentido hacia el
    patio (sx), muro del fondo (by0, el de la casa), fachada al patio (x_f) y la cocina en el centro
    de la casa (x_pc, y_pc). Vale con y sin espejo."""
    bx0, by0, bx1, _by1 = _local(g["balcon"]).bounds
    px0, _p0, px1, _p1 = _local(g["patio"]).bounds
    cx0, cy0, cx1, cy1 = _local(g["cubierta"]).union(_local(g["cubierta_alta"])).bounds
    este = (px0 + px1) / 2 > (bx0 + bx1) / 2
    sx = 1.0 if este else -1.0
    return {"xi": bx0 if este else bx1, "sx": sx, "by0": by0,
            "x_f": (px0 if este else px1) + sx * 74, "x_pc": (cx0 + cx1) / 2,
            "y_pc": (cy0 + cy1) / 2}  # fmt: skip


def equipos_balcon(g) -> dict[str, tuple]:
    """Equipos del balcón (usuario): inversor y baterías en el muro del fondo (el de la casa, donde
    baja la DC) y tablero FV en el muro lateral hacia el volumen alto. Cajas esquemáticas."""
    f = marco_balcon(g)
    xi, sx, by0 = f["xi"], f["sx"], f["by0"]
    zp = Z_PISO

    def xr(a, b):
        u, v = sorted((xi + sx * a, xi + sx * b))
        return u, v

    return {
        "tablero": (*xr(6, 206), by0 + 351, by0 + 751, zp + 800, zp + 1600),
        "inversor": (*xr(400, 800), by0, by0 + 240, zp + 1100, zp + 1650),
        "baterias": (*xr(900, 1751), by0, by0 + 220, zp, zp + 900),
    }


def vista_casa() -> str:
    """Observador de las vistas 3D: sureste con el callejón; patio del fondo de la 423 desde el lado
    al que miran los equipos; noreste (con espejo) o noroeste (sin espejo) para ver el balcón."""
    if es_callejon():
        return "SE"
    if es_lateral():  # 137: desde el lado al que miran los equipos y la fachada del patio
        return "NO"
    if en_callejon():  # 423: desde el lado del patio
        return "SO" if CASA_MODO.get("patio_oeste", True) else "SE"
    return "NE" if CASA_MODO.get("espejo", True) else "NO"


def en_balcon() -> bool:
    """Equipos en el balcón del 2° piso (plano tipo, sin otro modo)."""
    return not (en_patio() or en_losa1() or en_callejon())


def en_patio() -> bool:
    """Equipos en la pared del patio (nivel 1) en vez del balcón del 2° piso (Prado Verde)."""
    return CONJUNTO.get("equipos") == "patio"


def equipos_patio(g) -> dict[str, tuple]:
    """Cajas (x0, x1, y0, y1, z0, z1) de los equipos en la pared del fondo del patio (marco local),
    desde la esquina con la casa: SmartGuard, autotransformador, inversor y baterías (esquemáticos;
    autotransformador 460 × 214 × 110 mm según ficha)."""
    px0, _py0, px1, py1 = _local(g["patio"]).bounds
    yw = py1  # cara de la pared del fondo del patio
    x = px1 - 150
    out = {}
    for k, ancho, prof, z0, z1 in (("tablero", 290, 200, 800, 1600), ("auto", 214, 110, 900, 1360),
                                   ("inversor", 392, 240, 1100, 1650),
                                   ("baterias", 851, 200, 0, 900)):  # fmt: skip
        out[k] = (x - ancho, x, yw - prof, yw, z0, z1)
        x -= ancho + 150
    return out


def es_huawei(d) -> bool:
    return d.get("familia") == "huawei10kw"


def texto_alim_ac(d) -> list[str]:
    """Conductores del alimentador AC según la tipología."""
    if es_huawei(d):
        return ["2 x [2N° 6 AWG (F) Cu", "1N° 6 AWG (N) Cu", "1N° 8 AWG (T) Cu - verde",
                'Tubería 1½" ]']  # fmt: skip
    return ["2 x [3N° 6 AWG (F) Cu", "1N° 6 AWG (N) Cu", "1N° 6 AWG (T) Cu - verde",
            'Tubería 1½" ]']  # fmt: skip


# ------------------------------------------------------------------------------- geometría
def _a_mm(p, espejo: bool) -> tuple[float, float]:
    x, y = p
    largo = 1952 * S
    u = x * S
    return ((largo - u) if espejo else u, -y * S)


def geometria(casa: str) -> dict[str, Any]:
    """Polígonos de la vivienda en mm, en un marco con el norte arriba."""
    info = CASAS[casa]
    e = info["espejo"]
    CASA_MODO["equipos"] = info.get("equipos")
    CASA_MODO["espejo"] = e

    def pol(pts):
        p = Polygon([_a_mm(q, e) for q in pts])
        return affinity.rotate(p, ROT_MAPA_DEG, origin=(0, 0))

    def pt(q):
        x, y = _a_mm(q, e)
        r = math.radians(ROT_MAPA_DEG)
        return (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))

    def rect(a, b):
        return pol([a, (b[0], a[1]), b, (a[0], b[1])])

    g = {k: pol(_C60[k]) for k in ("lote", "cubierta", "cubierta_alta", "balcon", "patio")}
    c, r = _C60["tanque"]
    g["tanque"] = Point(pt(c)).buffer(r * S)
    g["aa"] = [rect(a, b) for a, b in _C60["aa"]]
    for k in ("baterias", "inversor", "tablero"):
        g[k] = rect(*_C60[k])
    g["bajante_dc"] = pt(_C60["bajante_dc"])
    g["bajante_ac"] = pt(_C60["bajante_ac"])
    if CONJUNTO.get("techo") == "dos_cubiertas":
        _techo_fotos(g)
    if en_balcon():
        f = marco_balcon(g)
        for k, (x0, x1, y0, y1, *_z) in equipos_balcon(g).items():
            g[k] = affinity.rotate(box(x0, y0, x1, y1), ROT_MAPA_DEG, origin=(0, 0))

        def mapa_b(x, y):
            q = affinity.rotate(Point(x, y), ROT_MAPA_DEG, origin=(0, 0))
            return (q.x, q.y)

        g["bajante_dc"] = mapa_b(f["xi"] + f["sx"] * 931, f["by0"] + 61)
        g["bajante_ac"] = mapa_b(f["x_f"], f["by0"] + 61)
        g["pc"] = mapa_b(f["x_pc"], f["y_pc"])
    if en_losa1():
        eq = equipos_losa1(g)
        for k in ("baterias", "inversor", "tablero", "auto", "medidor"):
            x0, x1, y0, y1, *_z = eq[k]
            g[k] = affinity.rotate(box(x0, y0, x1, y1), ROT_MAPA_DEG, origin=(0, 0))
    if en_callejon():
        for k, (x0, x1, y0, y1, *_z) in equipos_callejon(g).items():
            g[k] = affinity.rotate(box(x0, y0, x1, y1), ROT_MAPA_DEG, origin=(0, 0))
        fr = marco_muro(g)

        def mapa_(q):
            r_ = affinity.rotate(Point(*q), ROT_MAPA_DEG, origin=(0, 0))
            return (r_.x, r_.y)

        CASA_MODO["patio_oeste"] = fr.get("sx", -fr["n"][0]) > 0
        if es_callejon():
            p0, p1 = W(fr, fr["a0"], 0), W(fr, fr["a1"], ANCHO_CALLEJON)
            g["callejon"] = affinity.rotate(box(min(p0[0], p1[0]), min(p0[1], p1[1]),
                                                max(p0[0], p1[0]), max(p0[1], p1[1])),
                                            ROT_MAPA_DEG, origin=(0, 0))  # fmt: skip
            g["bajante_dc"] = mapa_(W(fr, a_esquina(g) + fr["fin"] * 90, -75))
            g["bajante_ac"] = mapa_(W(fr, a_pase(g), 0))
        elif es_lateral():  # 137: bajante por la fachada y pasamuro sobre la puerta
            g["bajante_dc"] = mapa_(W(fr, fr["a1"] - 90, D_DC_F))
            g["bajante_ac"] = mapa_(pase_423(g))
        elif es_fachada():  # 174: sin callejón; bajante por la columna y pasamuro en la fachada
            g["bajante_dc"] = mapa_(W(fr, a_bajante(g), 90))  # baja a los equipos
            q0, q1 = W(fr, 0, 0), W(fr, L_COL, -E_COL)
            g["columna"] = affinity.rotate(box(min(q0[0], q1[0]), min(q0[1], q1[1]),
                                               max(q0[0], q1[0]), max(q0[1], q1[1])),
                                           ROT_MAPA_DEG, origin=(0, 0))  # fmt: skip
            g["bajante_ac"] = mapa_(pase_423(g))
        else:  # casa 423: callejón al costado sur como en la 31; equipos en el patio
            cx0_, cy0_, cx1_, _c = _local(g["cubierta"]).union(_local(g["cubierta_alta"])).bounds
            g["callejon"] = affinity.rotate(box(cx0_, cy0_ - ANCHO_CALLEJON, cx1_, cy0_),
                                            ROT_MAPA_DEG, origin=(0, 0))  # fmt: skip
            g["bajante_dc"] = mapa_((fr["x_casa"] - fr["sx"] * 90,
                                     _local(g["balcon"]).bounds[1] - 150))  # fmt: skip
            g["bajante_ac"] = mapa_(pase_423(g))
    if en_patio():
        for k, (x0, x1, y0, y1, *_z) in equipos_patio(g).items():
            g[k] = affinity.rotate(box(x0, y0, x1, y1), ROT_MAPA_DEG, origin=(0, 0))
        px0, _py0, px1, py1 = _local(g["patio"]).bounds

        def mapa(x, y):
            q = affinity.rotate(Point(x, y), ROT_MAPA_DEG, origin=(0, 0))
            return (q.x, q.y)

        g["bajante_dc"] = mapa(px1 - 90, py1 - 90)
        g["bajante_ac"] = mapa(px1 + PC_PATIO["x_in"], PC_PATIO["y"])
    return g


def _a_mapa(geo):
    return affinity.rotate(geo, ROT_MAPA_DEG, origin=(0, 0))


def _techo_fotos(g) -> None:
    """Cubiertas según las fotos de obra: el rectángulo de las dos cubiertas (≈ 69 m², como la
    medición en Maps) partido en la baja (sur) y la alta (norte, sin el balcón); el tanque en la
    esquina de la alta opuesta al balcón y los aires en el borde norte, fuera de las filas."""
    u = _local(g["cubierta"]).union(_local(g["cubierta_alta"]))
    ux0, uy0, ux1, uy1 = u.bounds
    bal = _local(g["balcon"])
    bx0, _by0, bx1, _by1 = bal.bounds
    baja = box(ux0, uy0, ux1, uy0 + FONDO_BAJA)
    alta = box(ux0, uy0 + FONDO_BAJA, ux1, uy1).difference(bal.buffer(1))
    balcon_este = (bx0 + bx1) / 2 > (ux0 + ux1) / 2
    xt = ux0 + 750 if balcon_este else ux1 - 750
    tanque = Point(xt, uy1 - 640).buffer(570)  # en la franja norte, detrás de la fila
    xa = ux0 + 1700 if balcon_este else ux1 - 2600
    aa = [box(xa + i * 900, uy1 - 450, xa + i * 900 + 800, uy1 - 150) for i in range(3)]
    g["cubierta"], g["cubierta_alta"] = _a_mapa(baja), _a_mapa(alta)
    g["tanque"] = _a_mapa(tanque)
    g["aa"] = [_a_mapa(a) for a in aa]
    g["_libre_alta"] = (bx0 - 150, ux1 - 150) if not balcon_este else (ux0 + 150, bx0 - 150)
    g["_balcon_este"] = balcon_este


def colocar_dos_cubiertas(g, n: int):
    """Una fila de módulos verticales en la cubierta baja (hasta llenarla) y el resto en una fila
    en la cubierta alta (fotos de obra), ambas pegadas al lado del balcón, donde están los equipos
    (usuario: lo más cerca del inversor). Devuelve (módulos, azimut, faltantes)."""
    este = g.get("_balcon_este", True)
    w, d, sep = ANCHO_MOD, LARGO_MOD * COS10, 20.0
    baja, alta = _local(g["cubierta"]), _local(g["cubierta_alta"])
    tanque = _local(g["tanque"])
    x0, y0, x1, _y1 = baja.bounds
    cap_b = int((x1 - x0 - 2 * RETIRO_OPT + sep) // (w + sep))
    nb = min(n, cap_b)
    largo = nb * w + (nb - 1) * sep
    xs = x1 - RETIRO_OPT - largo if este else x0 + RETIRO_OPT
    mods = [box(xs + i * (w + sep), y0 + RETIRO_OPT, xs + i * (w + sep) + w, y0 + RETIRO_OPT + d)
            for i in range(nb)]  # fmt: skip
    if not este:
        mods.reverse()  # el string recorre la baja hacia el balcón y vuelve por la alta
    resto = n - nb
    if resto:
        ax0, ay0, ax1, _ay1 = alta.bounds
        la, lb = g.get("_libre_alta", (ax0 + RETIRO_OPT, ax1 - RETIRO_OPT))
        la, lb = max(la, ax0 + RETIRO_OPT), min(lb, ax1 - RETIRO_OPT)
        ya = ay0 + RETIRO_OPT
        paso = -(w + sep) if este else w + sep
        x, fila = (lb - w if este else la), []
        while la <= x and x + w <= lb and len(fila) < resto:
            b = box(x, ya, x + w, ya + d)
            if alta.contains(b) and not b.intersects(tanque.buffer(50)):
                fila.append(b)
            x += paso
        mods += fila  # en serpentina: desde el lado del balcón alejándose
    faltan = n - len(mods)
    return [_a_mapa(m_) for m_ in mods], (180.0 - ROT_MAPA_DEG) % 360, faltan


def colocar_modulos(cubierta: Polygon, obstaculos, n: int, retiro=400.0, sep=5.0):
    """Módulos verticales hacia el sur (filas este-oeste), estructura lastrada a 10°.

    Huella por módulo: 1134 (E-O) × 2278·cos10° (N-S). Se busca la fila (y la posición en ella)
    que aloja los n módulos lejos de los obstáculos; si no caben en una, dos filas a 3665 mm.
    """
    w, d = 1134.0, 2278.0 * math.cos(math.radians(10))
    util = cubierta.buffer(-retiro)
    for o in obstaculos:
        util = util.difference(o.buffer(300))
    minx, miny, maxx, maxy = util.bounds
    mejor = None
    for filas in (1, 2):
        por_fila = [n - n // 2, n // 2] if filas == 2 else [n]
        y = miny
        while y + d + (filas - 1) * 3665 <= maxy:
            x = minx
            while x + w * max(por_fila) <= maxx:
                mods = []
                for f, k in enumerate(por_fila):
                    for i in range(k):
                        mods.append(
                            box(
                                x + i * (w + sep),
                                y + f * 3665,
                                x + i * (w + sep) + w,
                                y + f * 3665 + d,
                            )
                        )
                if all(util.contains(m) for m in mods):
                    c = cubierta.centroid
                    costo = sum(m.centroid.distance(c) for m in mods)
                    if mejor is None or costo < mejor[0]:
                        mejor = (costo, mods)
                x += 50
            y += 50
        if mejor:
            return mejor[1]
    raise ValueError(f"no caben {n} módulos en la cubierta")


PASO_VERT = 2300.0  # filas de módulos verticales seguidas, casi pegadas (fotos de obra, usuario)
RETIRO_OPT = 150.0  # al borde de la cubierta (fotos de obra)


def _reticula(area: Polygon, obstaculos, w: float, d: float, paso: float, sep=20.0):
    """Mayor cantidad de módulos (w × d en planta) en filas rectas cada `paso` dentro del área
    útil; cada fila toma el arranque que más módulos le deja."""
    from shapely.prepared import prep

    util = area.buffer(-RETIRO_OPT, join_style=2)
    for o in obstaculos:
        util = util.difference(o.buffer(250))
    if util.is_empty:
        return []
    pu = prep(util)
    x0, y0, x1, y1 = util.bounds
    mejor: list = []
    for oy in range(0, int(paso), 50):
        mods, y = [], y0 + oy
        while y + d <= y1:
            fila: list = []
            for ox in range(0, int(w + sep), 40):
                f, x = [], x0 + ox
                while x + w <= x1:
                    b = box(x, y, x + w, y + d)
                    if pu.contains(b):
                        f.append(b)
                    x += w + sep
                if len(f) > len(fila):
                    fila = f
            mods += fila
            y += paso
        if len(mods) > len(mejor):
            mejor = mods
    return mejor


def _angulos(g) -> list[float]:
    """Direcciones de fila: norte, la de la vivienda y las de los bordes de la cubierta."""
    pts = list(g["cubierta"].exterior.coords)
    out = {0.0, ROT_MAPA_DEG}
    for a, b in zip(pts[:-1], pts[1:], strict=True):
        th = (math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) + 90) % 180 - 90
        if abs(th) <= 20:
            out.add(round(th, 1))
    return sorted(out, key=abs)


def colocar_optimo(g, obstaculos, n: int, maximo: bool = False):
    """Módulos en la cubierta baja y la alta optimizando el espacio (usuario): primero una
    hilera alineada; si no cabe, filas seguidas de módulos verticales (portrait, como en las
    fotos de obra) en cada cubierta. Devuelve (módulos, azimut)."""
    try:
        return colocar_alineado(g["cubierta"], obstaculos, n)
    except ValueError:
        pass
    tipo = (ANCHO_MOD, LARGO_MOD * COS10, PASO_VERT)
    mejor = None
    for th in _angulos(g):

        def rot(geo, th=th):
            return affinity.rotate(geo, -th, origin=(0, 0))

        obs = [rot(o) for o in obstaculos]
        baja = _reticula(rot(g["cubierta"]), obs, *tipo)
        alta = _reticula(rot(g["cubierta_alta"]), obs, *tipo)
        clave = (min(len(baja) + len(alta), n), -len(alta), -abs(th))
        if mejor is None or clave > mejor[0]:
            mejor = (clave, baja, alta, th)
    _clave, baja, alta, th = mejor
    if len(baja) + len(alta) < n:
        if not maximo:
            raise ValueError(f"no caben {n} módulos (máximo {len(baja) + len(alta)})")
        n = len(baja) + len(alta)
    baja = _recortar(baja, n)
    alta = _recortar(alta, n - len(baja))
    mods = [affinity.rotate(m_, th, origin=(0, 0)) for m_ in baja + alta]
    return mods, (180.0 - th) % 360


def _recortar(mods, k: int):
    """Deja k módulos: quita primero los de la última fila (la más al norte) y de los extremos."""
    if k <= 0:
        return []
    cx = sum(m.centroid.x for m in mods) / len(mods)
    orden = sorted(mods, key=lambda m: (round(m.bounds[1] / 100), abs(m.centroid.x - cx)))
    elegidos = orden[:k]
    return sorted(elegidos, key=lambda m: (round(m.bounds[1] / 100), m.bounds[0]))


def ajustar_modulos(d: dict[str, Any], n: int) -> dict[str, Any]:
    """Datos de la casa con n módulos instalados en un solo string (cuando no caben todos)."""
    d = dict(d)
    n0 = d["strings"][0]
    d["modulos"] = n
    d["kwp"] = round(n * 0.595, 2)
    if d.get("ratio"):
        d["ratio"] = round(d["ratio"] * n / sum(d["strings"]), 2)
    d["strings"] = [n]
    for c in ("voc_tmin", "vmp_60", "vmp_20"):
        if d.get(c):
            d[c] = [round(d[c][0] / n0 * n, 1)]  # tensión por módulo × módulos del string
    return d


def colocar_alineado(cubierta: Polygon, obstaculos, n: int):
    """Módulos en una sola hilera paralela a un borde de la cubierta (instalación más simple).

    Prueba los bordes de mayor a menor longitud y usa el primero en que cabe la hilera con el
    retiro normal. Devuelve (módulos, azimut al que miran).
    """
    pts = list(cubierta.exterior.coords)
    bordes = sorted(zip(pts[:-1], pts[1:], strict=True), key=lambda e: -math.dist(*e))
    for a, b in bordes:
        th = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        th = (th + 90) % 180 - 90  # entre -90° y 90°
        if abs(th) > 45:
            continue  # bordes norte-sur: la hilera quedaría mirando al este u oeste
        rot = [affinity.rotate(o, -th, origin=(0, 0)) for o in (cubierta, *obstaculos)]
        try:
            mods = colocar_modulos(rot[0], rot[1:], n)
        except ValueError:
            continue
        mods = [affinity.rotate(m, th, origin=(0, 0)) for m in mods]
        return mods, (180.0 - th) % 360
    return colocar_modulos(cubierta, obstaculos, n), 180.0


# ------------------------------------------------------------------------------- dibujo
class Marco:
    """mm del modelo → mm de papel (escala 1:N), centrado en un área."""

    def __init__(self, geom: Polygon, area, n_opciones=(50, 75, 100, 125, 150)):
        x0, y0, w, h = area
        minx, miny, maxx, maxy = geom.bounds
        self.n = next(
            n for n in n_opciones if (maxx - minx) / n <= w - 6 and (maxy - miny) / n <= h - 6
        )
        self.k = 1 / self.n
        self.cx, self.cy = (minx + maxx) / 2, (miny + maxy) / 2
        self.px, self.py = x0 + w / 2, y0 + h / 2

    def __call__(self, p):
        if hasattr(p, "x"):
            p = (p.x, p.y)
        return (self.px + (p[0] - self.cx) * self.k, self.py + (p[1] - self.cy) * self.k)

    def pol(self, lam, g, capa="CUBIERTA", relleno=None, trazo="continuo"):
        pts = [self(p) for p in list(g.exterior.coords)[:-1]]
        lam.polilinea(pts, capa, cerrada=True, relleno=relleno, trazo=trazo)


def _casa_base(lam, m: Marco, g, rotulos=True) -> None:
    m.pol(lam, g["lote"], "CUBIERTA", "#f4f1ea")
    m.pol(lam, g["patio"], "NOTA", "#eef5e8")
    if g.get("callejon") is not None:
        m.pol(lam, g["callejon"], "NOTA", "#e9e4da")
        c = g["callejon"].centroid
        lam.texto(m((c.x, c.y)), "CALLEJÓN (CUBIERTO, 1° PISO)", 1.4, "NOTA", "centro")
    m.pol(lam, g["cubierta_alta"], "CUBIERTA", "#e7e3dc")
    m.pol(lam, g["cubierta"], "CUBIERTA", "#ecebe6")
    m.pol(lam, g["balcon"], "CUBIERTA", "#f7efe2")
    m.pol(lam, g["tanque"], "NOTA")
    for a in g["aa"]:
        if g.get("_reubicar_aa"):
            m.pol(lam, a, "ROJO", None, "discontinuo")
        else:
            m.pol(lam, a, "NOTA", "#ffffff")
    if rotulos:
        for k, t in (
            ("patio", "PATIO"),
            ("balcon", "LOSA 1° PISO" if en_losa1() else "BALCÓN 2° PISO"),
            ("cubierta", "CUBIERTA"),
        ):
            c = g[k].centroid
            if k == "cubierta" and g.get("_modulos"):
                libre = g[k].buffer(-300)
                for md in g["_modulos"]:
                    libre = libre.difference(md.buffer(300))
                partes = getattr(libre, "geoms", [libre])
                mayor = max(partes, key=lambda q: q.area) if not libre.is_empty else None
                if (
                    mayor is None
                    or mayor.area < 2.5e6
                    or min(mayor.bounds[2] - mayor.bounds[0], mayor.bounds[3] - mayor.bounds[1])
                    < 700
                ):
                    continue  # la cubierta está llena de módulos: sin rótulo
                from shapely.ops import polylabel

                c = polylabel(mayor, 10)
            lam.texto(m((c.x, c.y)), t, 2.0 if k != "balcon" else 1.4, "NOTA", "centro")
        c = g["tanque"].centroid
        lam.texto(m((c.x, c.y)), "TANQUE AGUA", 1.1, "NOTA", "centro")
        for a in g["aa"]:
            if g.get("_reubicar_aa"):
                lam.texto(m((a.centroid.x, a.centroid.y)), "REUBICAR AA", 0.9, "ROJO", "centro",
                          negrita=True)  # fmt: skip
            else:
                lam.texto(m((a.centroid.x, a.centroid.y)), "AA", 1.0, "NOTA", "centro")


def _norte(lam, x, y) -> None:
    lam.polilinea(
        [(x, y), (x + 2.5, y - 7), (x, y - 5), (x - 2.5, y - 7)], "TEXTO", True, "#000000"
    )
    lam.texto((x, y + 2.5), "N", 3, "TEXTO", "centro", negrita=True)


def _escala(lam, x, y, n) -> None:
    paso = 1000 / n
    for i in range(4):
        lam.rect(x + i * paso, y, paso, 1.2, "TEXTO", relleno="#000000" if i % 2 == 0 else None)
    lam.texto((x, y + 2.5), "0", 1.6)
    lam.texto((x + 4 * paso, y + 2.5), "4 m", 1.6, alinear="der")
    lam.texto((x + 4 * paso + 3, y), f"ESCALA 1:{n}", 1.9)


def _titulo_vista(lam, x, y, num, texto, escala="") -> None:
    lam.circulo((x + 3, y), 3, "TEXTO")
    lam.texto((x + 3, y), str(num), 2.4, "TEXTO", "centro", negrita=True)
    lam.texto((x + 8, y + 0.6), texto, 2.2, "TEXTO", negrita=True)
    lam.linea((x + 8, y - 0.8), (x + 8 + len(texto) * 1.55, y - 0.8), "TEXTO")
    if escala:
        lam.texto((x + 8, y - 3.3), escala, 1.6, "NOTA")


def rotulos_string(strings, n: int) -> list[str]:
    """Rótulo de cada módulo: 1.<MPPT>.1.<posición> (string S1.<MPPT>.1, como en el unifilar)."""
    out = [f"1.{k + 1}.1.{j + 1}" for k, ns in enumerate(strings or [n]) for j in range(ns)]
    return (out + [f"1.1.1.{i + 1}" for i in range(len(out), n)])[:n]


def nombres_string(d) -> str:
    return " + ".join(f"S1.{k + 1}.1" for k in range(len(d.get("strings") or [1])))


def _modulos(lam, m: Marco, mods, etiquetas=True, strings=None) -> None:
    rot = rotulos_string(strings, len(mods))
    for i, md in enumerate(mods, 1):
        m.pol(lam, md, "MODULO", "#b4e8b0")
        if etiquetas:
            c = md.centroid
            h = min(1.5, 1134 * m.k / 6.2)  # el rótulo cabe en el ancho del módulo
            lam.texto(m((c.x, c.y + 250)), rot[i - 1], h, "TEXTO", "centro", negrita=True)
            lam.texto(m((c.x, c.y - 450)), "595 Wp", h * 0.75, "TEXTO", "centro")


def _equipos(lam, m: Marco, g) -> None:
    m.pol(lam, g["baterias"], "EQUIPO", "#d873d8")
    m.pol(lam, g["inversor"], "AC", "#bfe3f7")
    m.pol(lam, g["tablero"], "EQUIPO", "#4a4a4a")


ANCHO_CAR = 0.84  # ancho medio de un carácter en DejaVu Sans, en alturas de letra


def ajustar(texto: str, ancho: float, h: float, h_min: float = 0.75, negrita=False):
    """(texto, altura) para que el texto quepa en `ancho` mm: reduce la letra hasta h_min y,
    solo si aun así no cabe, lo recorta con '…'."""
    texto = str(texto)
    f = ANCHO_CAR * (1.1 if negrita else 1.0)
    if not texto or len(texto) * h * f <= ancho:
        return texto, h
    h2 = max(h_min, ancho / (len(texto) * f))
    n = int(ancho / (h2 * f))
    return (texto if n >= len(texto) else texto[: max(1, n - 1)] + "…"), h2


def rotulo_libre(lam, cands, s, h, capa="NOTA", alinear="centro", negrita=False) -> None:
    """Escribe el rótulo en el primer punto candidato donde no choca con nada (o el que menos)."""
    from engine.planos.lamina import caja_texto

    def n_(q):
        return lam.conflictos(caja_texto({"p": q, "s": s, "h": h, "alinear": alinear,
                                          "negrita": negrita}))  # fmt: skip

    q = min(cands, key=lambda q_: (n_(q_), cands.index(q_)))
    lam.texto(q, s, h, capa, alinear, negrita=negrita)


def _caja_texto(lam, p, lineas, capa="TEXTO", h=1.3, anchura=None, alinear="izq") -> None:
    ancho = anchura or max(len(t) for t in lineas) * h * ANCHO_CAR + 2.5
    alto = len(lineas) * (h + 0.7) + 1.2
    # dentro del marco de la lámina A3 (10 mm de margen + 2 de holgura)
    ancho = min(ancho, p[0] - 12) if alinear == "der" else min(ancho, 408 - p[0])
    x = p[0] - (ancho if alinear == "der" else 0)
    lam.rect(x, p[1] - alto, ancho, alto, "CAJETIN", relleno="#ffffff")
    for i, t in enumerate(lineas):
        t, h_t = ajustar(t, ancho - 2, h)
        lam.texto((x + 1, p[1] - 1.2 - (i + 0.5) * (h + 0.7)), t, h_t, capa, "izq_medio")


def _guia(lam, a, b) -> None:
    lam.linea(a, b, "NOTA")
    lam.circulo(a, 0.5, "NOTA", relleno="#555555")


# ------------------------------------------------------------------------------- tubería
def tubo(lam, pts, diam, capa="AC", relleno="#cfe0f5", abrazaderas=0.0, uniones=0.0) -> None:
    """Tubería dibujada con su diámetro (en mm de papel): contorno, relleno, eje, curvas
    redondeadas, uniones (marcas transversales) y abrazaderas (soportes a la pared)."""
    from shapely.geometry import LineString

    ls = LineString(pts)
    if ls.length <= 0:
        return
    cuerpo = ls.buffer(diam / 2, cap_style=2, join_style=1, quad_segs=6)
    lam.polilinea(list(cuerpo.exterior.coords), capa, cerrada=True, relleno=relleno)
    lam.polilinea(pts, "NOTA", trazo="discontinuo")
    for paso, ancho, largo in ((uniones, diam * 1.5, 0.5), (abrazaderas, diam * 2.2, 0.9)):
        if not paso:
            continue
        dist = paso
        while dist < ls.length - paso * 0.3:
            a, b = ls.interpolate(dist - 0.01), ls.interpolate(dist + 0.01)
            dx, dy = b.x - a.x, b.y - a.y
            n = math.hypot(dx, dy) or 1
            ux, uy, nx, ny = dx / n, dy / n, -dy / n, dx / n
            c = ls.interpolate(dist)
            h = ancho / 2
            pts_ = [
                (c.x + nx * h - ux * largo / 2, c.y + ny * h - uy * largo / 2),
                (c.x + nx * h + ux * largo / 2, c.y + ny * h + uy * largo / 2),
                (c.x - nx * h + ux * largo / 2, c.y - ny * h + uy * largo / 2),
                (c.x - nx * h - ux * largo / 2, c.y - ny * h - uy * largo / 2),
            ]
            lam.polilinea(pts_, capa, cerrada=True, relleno="#555555" if largo > 0.6 else None)
            dist += paso


def caja_paso(lam, c, lado=2.6, rotulo="") -> None:
    lam.rect(c[0] - lado / 2, c[1] - lado / 2, lado, lado, "UNIFILAR", relleno="#d9d9d9")
    lam.linea((c[0] - lado / 2, c[1] - lado / 2), (c[0] + lado / 2, c[1] + lado / 2), "NOTA")
    if rotulo:
        lam.texto((c[0] + lado / 2 + 1, c[1]), rotulo, 1.1, "TEXTO", "izq_medio")


def etiqueta_tramo(lam, a, b, texto, capa="TEXTO", pos=0.5) -> None:
    """Rótulo de un tramo (número y longitud) sobre el tramo, a la fracción `pos` de a hacia b."""
    from engine.planos.lamina import caja_texto

    ancho = caja_texto({"p": (0, 0), "s": texto, "h": 1.2, "alinear": "centro",
                        "negrita": True})[2] * 2 + 1.4  # fmt: skip
    cands = []
    for d_ in (0.0, 3.0, 6.0):  # cada vez más lejos del tramo
        for f_ in (pos, 0.5, 0.3, 0.7, 0.15, 0.85):
            c = (a[0] + (b[0] - a[0]) * f_, a[1] + (b[1] - a[1]) * f_)
            cands += [
                (c[0], c[1] + 2.9 + d_),
                (c[0], c[1] - 2.9 - d_),
                (c[0] + ancho / 2 + 1.5 + d_, c[1]),
                (c[0] - ancho / 2 - 1.5 - d_, c[1]),
            ]

    def choques(q):
        return lam.conflictos((q[0] - ancho / 2, q[1] - 1.5, q[0] + ancho / 2, q[1] + 1.5))

    cx, cy = cands[0]
    mejor = None
    for q in cands:
        n_ = choques(q)
        if n_ == 0:
            cx, cy = q
            break
        if mejor is None or n_ < mejor[0]:
            mejor = (n_, q)
    else:
        cx, cy = mejor[1]
    if math.dist((cx, cy), cands[0]) > 4.5:  # guía hasta el tramo si el rótulo quedó lejos
        c0 = (a[0] + (b[0] - a[0]) * pos, a[1] + (b[1] - a[1]) * pos)
        lam.linea(c0, (cx, cy), "NOTA")
    lam.rect(cx - ancho / 2, cy - 1.5, ancho, 3, "CAJETIN", relleno="#ffffff")
    lam.texto((cx, cy), texto, 1.2, capa, "centro", negrita=True)


def ruta_planta(lam, m, pts_mm, capa, relleno, prefijo, diam=1.4, pos=0.5) -> list[float]:
    """Ruta en planta como tubería, con cada tramo rotulado (prefijo-n: longitud en m)."""
    from engine.planos.lamina import reservar

    pts = [m(p) for p in pts_mm]
    reservar(lam, [pts[0], pts[-1]])  # extremos: cajas de paso y bajantes
    tubo(lam, pts, diam, capa, relleno)
    largos = []
    for i, (a, b) in enumerate(zip(pts_mm[:-1], pts_mm[1:], strict=True), 1):
        largo = math.dist(a, b) / 1000
        largos.append(largo)
        if largo > 0.4:
            etiqueta_tramo(lam, m(a), m(b), f"{prefijo}{i}: {largo:.1f} m", capa, pos)
    return largos


# ------------------------------------------------------------------------------- isométrico
Z_PISO, Z_CUB, Z_PATIO = 2800.0, 5600.0, 2600.0  # alturas supuestas (mm)
Z_AC_B = Z_PISO + 2350.0  # AC del balcón por los muros, por encima de los equipos


def _local(geom):
    """Del marco con el norte arriba al marco de la vivienda (deshace el giro del mapa)."""
    return affinity.rotate(geom, -ROT_MAPA_DEG, origin=(0, 0))


# --- Estructura lastrada (detalle tipo del usuario; bloques esquemáticos) -----------------------
SEN10, COS10 = math.sin(math.radians(10)), math.cos(math.radians(10))
LARGO_MOD, ANCHO_MOD = 2278.0, 1134.0
PROY_MOD = LARGO_MOD * COS10  # 2243 mm en planta
DESNIVEL = LARGO_MOD * SEN10  # 396 mm entre el borde bajo y el alto
RIEL_S = (542.0, LARGO_MOD - 542.0)  # rieles a 542 mm de cada borde (1244 entre rieles)
H_SOPORTE = 412.0  # soporte trasero, del bloque al riel (detalle tipo)
Z_BLOQUE = 150.0  # bloque de concreto: esquemático, dimensiones y peso según proveedor
BLOQUE_UV = (220.0, 400.0)  # esquemático: a lo largo de la fila × hacia atrás
PASO_FILAS = 3665.0  # distancia entre filas cuando hay más de una (detalle tipo)


def _z_modulo(z_techo):
    """Altura del borde bajo del módulo para que el soporte trasero mida H_SOPORTE."""
    return z_techo + Z_BLOQUE + H_SOPORTE - RIEL_S[1] * SEN10


def _filas(mods):
    """Agrupa los módulos en filas: u a lo largo de la fila, v hacia atrás (borde alto)."""
    datos = []
    for md in mods:
        v_ = list(md.exterior.coords)[:4]
        lados = [(v_[i], v_[(i + 1) % 4]) for i in range(4)]
        # bordes bajo y alto: los dos lados más cercanos a la dirección este-oeste
        lados.sort(key=lambda e: -abs(e[1][0] - e[0][0]) / (math.dist(*e) or 1))
        sur, norte = sorted(lados[:2], key=lambda e: e[0][1] + e[1][1])
        datos.append((sur, norte))
    (a, b), norte = datos[0]
    ln = math.dist(a, b)
    u = ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln)
    if u[0] < 0:
        u = (-u[0], -u[1])
    v = (-u[1], u[0])
    ms = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    mn = ((norte[0][0] + norte[1][0]) / 2, (norte[0][1] + norte[1][1]) / 2)
    if (mn[0] - ms[0]) * v[0] + (mn[1] - ms[1]) * v[1] < 0:
        v = (-v[0], -v[1])
    filas: dict[tuple, dict] = {}
    for sur, norte in datos:
        t = sum((sur[0][i] + sur[1][i]) / 2 * v[i] for i in (0, 1))
        tn = sum((norte[0][i] + norte[1][i]) / 2 * v[i] for i in (0, 1))
        largo = round(abs(tn - t) / COS10)  # largo del módulo en la pendiente
        s = sorted(sur[j][0] * u[0] + sur[j][1] * u[1] for j in (0, 1))
        f = filas.setdefault((round(t / 200), largo),
                             {"u": u, "v": v, "t0": t, "mods": [], "L": float(largo)})  # fmt: skip
        f["mods"].append(tuple(s))
    out = sorted(filas.values(), key=lambda f: f["t0"])
    for f in out:
        f["mods"].sort()
        _juntas(f)
    return out


def _juntas(f, hueco=100.0) -> None:
    """Grupos de módulos contiguos de una fila y las juntas (soportes) de cada grupo."""
    grupos = [[f["mods"][0]]]
    for q in f["mods"][1:]:
        if q[0] - grupos[-1][-1][1] > hueco:
            grupos.append([q])
        else:
            grupos[-1].append(q)
    f["grupos"] = grupos
    f["juntas"] = []
    for g_ in grupos:
        medias = [(p_[1] + q[0]) / 2 for p_, q in zip(g_, g_[1:], strict=False)]
        f["juntas"] += [g_[0][0], *medias, g_[-1][1]]


def cantidades_estructura(mods) -> dict[str, float]:
    """Bloques, rieles y grapas de la estructura tal como se dibuja (por tramo continuo)."""
    grupos = [g_ for f in _filas(mods) for g_ in f["grupos"]]
    return {
        "bloques": 2 * sum(len(g_) + 1 for g_ in grupos),  # delantero y trasero por soporte
        "riel_m": sum(2 * ((g_[-1][1] - g_[0][0]) + 120) / 1000 for g_ in grupos),
        "mid_clamp": sum(2 * (len(g_) - 1) for g_ in grupos),
        "end_clamp": 4 * len(grupos),
        "fila_m": sum((g_[-1][1] - g_[0][0]) / 1000 for g_ in grupos),
    }


def _estructura3d(lam, P, prof, filas, z_techo, color_mod="#2f4f7f", fantasma=()) -> None:
    """Fila(s) de módulos sobre la estructura lastrada: bloques, soportes, rieles y módulos."""
    zb = z_techo + Z_BLOQUE
    prims = []  # (profundidad, tipo, puntos, capa, relleno)

    for f in filas:
        u, v, t0 = f["u"], f["v"], f["t0"]
        largo = f.get("L", LARGO_MOD)
        riel = (largo * RIEL_S[0] / LARGO_MOD, largo * RIEL_S[1] / LARGO_MOD)
        proy, desn = largo * COS10, largo * SEN10
        zm0 = z_techo + Z_BLOQUE + H_SOPORTE - riel[1] * SEN10
        ts = [s * COS10 for s in riel]
        zr = [zm0 + s * SEN10 for s in riel]

        def X(s, t, z, u=u, v=v, t0=t0):
            return (u[0] * s + v[0] * (t0 + t), u[1] * s + v[1] * (t0 + t), z)

        def add(tipo, pts3, capa, relleno=None):
            c = [sum(q[i] for q in pts3) / len(pts3) for i in range(3)]
            prims.append((prof(*c), tipo, [P(*q) for q in pts3], capa, relleno))

        bu, bv = BLOQUE_UV
        for s in f["juntas"]:
            for t in ts:  # bloque bajo cada soporte (delantero y trasero)
                s0, s1, t_0, t_1 = s - bu / 2, s + bu / 2, t - bv / 2, t + bv / 2
                for cara in (
                    [(s0, t_0), (s1, t_0)], [(s1, t_0), (s1, t_1)],
                    [(s1, t_1), (s0, t_1)], [(s0, t_1), (s0, t_0)],
                ):  # fmt: skip
                    (sa, ta), (sb, tb) = cara
                    add("p", [X(sa, ta, z_techo), X(sb, tb, z_techo), X(sb, tb, zb),
                              X(sa, ta, zb)], "CUBIERTA", "#a9a9a9")  # fmt: skip
                add("p", [X(s0, t_0, zb), X(s1, t_0, zb), X(s1, t_1, zb), X(s0, t_1, zb)],
                    "CUBIERTA", "#cfcfcf")  # fmt: skip
            add("l", [X(s, ts[0], zb), X(s, ts[1], zb)], "ESTRUCTURA")  # base del soporte
            for t, z in zip(ts, zr, strict=True):
                add("l", [X(s, t, zb), X(s, t, z - 40)], "ESTRUCTURA")  # patas
            add("l", [X(s, ts[0], zb), X(s, ts[1], zr[1] - 40)], "ESTRUCTURA")  # diagonal
        for g_ in f["grupos"]:  # rieles a lo largo de cada tramo continuo de la fila
            s_ini, s_fin = g_[0][0] - 60, g_[-1][1] + 60
            for t, z in zip(ts, zr, strict=True):
                add("l", [X(s_ini, t, z - 20), X(s_fin, t, z - 20)], "ESTRUCTURA")
        for im, (sa, sb) in enumerate(f["mods"]):
            cara = [X(sa, 0, zm0 + 35), X(sb, 0, zm0 + 35), X(sb, proy, zm0 + desn + 35),
                    X(sa, proy, zm0 + desn + 35)]  # fmt: skip
            if (
                filas.index(f),
                im,
            ) in fantasma:  # módulo en corte: solo el contorno, deja ver la estructura
                add("f", cara, "MODULO")
                continue
            add("p", cara, "MODULO", color_mod)
            zc = zm0 + desn / 2 + 36
            add("l", [X(sa + 5, proy / 2, zc), X(sb - 5, proy / 2, zc)], "SOMBRA")
            for s in (sa, sb):
                add("l", [X(s, 0, zm0 + 36), X(s, proy, zm0 + desn + 36)], "BRILLO")

    for _p, tipo, pts, capa, rel in sorted(prims, key=lambda q: -q[0]):
        if tipo == "p":
            lam.polilinea(pts, capa, cerrada=True, relleno=rel)
        elif tipo == "f":
            lam.polilinea(pts, capa, cerrada=True, trazo="discontinuo")
        else:
            lam.polilinea(pts, capa)


# --- Vistas 3D --------------------------------------------------------------------------------
def _vista(area, pts3d, desde="NE"):
    """Proyección isométrica ajustada a un área. Devuelve P (3D → papel) y la profundidad."""
    x0, y0, w, h = area
    c30, s30 = math.cos(math.radians(30)), math.sin(math.radians(30))

    def proy(x, y, z):
        if desde == "NE":  # observador al noreste (lado del patio y el balcón)
            x, y = -x, -y
            return ((x - y) * c30, (x + y) * s30 + z)
        if desde == "SO":  # observador al suroeste
            return ((x - y) * c30, (x + y) * s30 + z)
        if desde == "NO":  # observador al noroeste (casas sin espejo: balcón y patio al oeste)
            return ((x + y) * c30, (x - y) * s30 + z)
        return ((x + y) * c30, (y - x) * s30 + z)  # observador al sureste

    def prof(x, y, z):
        base = {"NE": -(x + y), "SO": x + y, "NO": x - y}.get(desde, y - x)
        return base - 2.5 * z

    us = [proy(*q) for q in pts3d]
    ux = [p_[0] for p_ in us]
    uy = [p_[1] for p_ in us]
    k = min(w / (max(ux) - min(ux)), h / (max(uy) - min(uy)))
    ox = x0 + (w - (max(ux) - min(ux)) * k) / 2 - min(ux) * k
    oy = y0 + (h - (max(uy) - min(uy)) * k) / 2 - min(uy) * k

    def P(x, y, z):
        u_, v_ = proy(x, y, z)
        return (ox + u_ * k, oy + v_ * k)

    return P, prof, k


class _Recorte:
    """Envuelve una lámina y recorta todo lo dibujado a un rectángulo (vistas de detalle)."""

    def __init__(self, lam, area):
        x, y, w, h = area
        self.lam, self.caja = lam, box(x, y, x + w, y + h)

    def polilinea(self, pts, capa="TEXTO", cerrada=False, relleno=None, trazo="continuo"):
        from shapely.geometry import LineString

        if len(pts) < 2:
            return
        g_ = Polygon(pts) if cerrada and len(pts) >= 3 else LineString(pts)
        if not g_.is_valid:
            g_ = g_.buffer(0)
        r = g_.intersection(self.caja)
        for parte in getattr(r, "geoms", [r]):
            if parte.is_empty:
                continue
            if parte.geom_type == "Polygon":
                self.lam.polilinea(list(parte.exterior.coords)[:-1], capa, True, relleno, trazo)
            elif parte.geom_type == "LineString":
                self.lam.polilinea(list(parte.coords), capa, trazo=trazo)

    def linea(self, a, b, capa="TEXTO", trazo="continuo"):
        self.polilinea([a, b], capa, trazo=trazo)

    def rect(self, x, y, w, h, capa="TEXTO", relleno=None, trazo="continuo"):
        self.polilinea([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], capa, True, relleno, trazo)

    def circulo(self, c, r, capa="TEXTO", relleno=None):
        if self.caja.contains(Point(c)):
            self.lam.circulo(c, r, capa, relleno=relleno)

    def texto(self, p, s, *a, **kw):
        if self.caja.contains(Point(p)):
            self.lam.texto(p, s, *a, **kw)


def _fusionar(pts):
    """Quita los vértices intermedios de tramos colineales."""
    out = [pts[0]]
    for q, r in zip(pts[1:-1], pts[2:], strict=True):
        a = out[-1]
        d1 = [q[i] - a[i] for i in range(3)]
        d2 = [r[i] - q[i] for i in range(3)]
        cruz = (d1[1] * d2[2] - d1[2] * d2[1], d1[2] * d2[0] - d1[0] * d2[2],
                d1[0] * d2[1] - d1[1] * d2[0])  # fmt: skip
        if math.hypot(*cruz) > 1e-6 * (math.hypot(*d1) * math.hypot(*d2) + 1):
            out.append(q)
    out.append(pts[-1])
    return out


def rutas3d(g, mods):
    """Rutas DC y AC en 3D (mm, marco de la vivienda), adosadas a cubierta, muros y piso."""
    loc_mods = [_local(m_) for m_ in mods]
    zp = Z_PISO
    f = marco_balcon(g)
    eqb = equipos_balcon(g)
    xi, sx, by0 = f["xi"], f["sx"], f["by0"]
    yd = by0 + 61  # eje de las tuberías sobre el muro del fondo del balcón
    lleg = _local(Point(g["bajante_dc"]))
    cerca = min(loc_mods, key=lambda m_: m_.distance(lleg))
    bx0, by0m, bx1, by1 = cerca.bounds
    xm = min(max((bx0 + bx1) / 2, min(xi, xi + sx * 1700)), max(xi, xi + sx * 1700))
    norte = abs(by1 - lleg.y) < abs(by0m - lleg.y)
    ys = by1 + 150 if norte else by0m - 150
    z_sal = _z_modulo(Z_CUB) + (DESNIVEL if norte else 0)
    zr = Z_CUB + 80  # coraza apoyada sobre la cubierta
    inv, tab = eqb["inversor"], eqb["tablero"]
    xiv = (inv[0] + inv[1]) / 2
    xb = xi + sx * 40  # baja por la esquina del balcón, por fuera del recorrido de la AC
    dc = _fusionar([
        (xm, ys, z_sal), (xm, ys, zr), (xm, by0 - 150, zr),  # por la cubierta hasta el borde
        (xb, by0 - 150, zr),  # junto al borde hasta la esquina del balcón
        (xb, yd, zr),  # cruza el pretil hacia el balcón
        (xb, yd, zp + 1950),  # baja por la esquina del muro del fondo
        (xiv - sx * 100, yd, zp + 1950), (xiv - sx * 100, yd, inv[5]),  # al inversor
    ])  # fmt: skip
    xt, yt = (tab[0] + tab[1]) / 2, (tab[2] + tab[3]) / 2
    xf = f["x_f"]
    ac = _fusionar([
        (xt, yt, tab[5]), (xt, yt, Z_AC_B),  # sube por el muro lateral sobre los equipos
        (xt, yd, Z_AC_B),  # por el muro lateral hasta la esquina
        (xf, yd, Z_AC_B),  # por el muro del fondo, sobre los equipos, hasta la fachada
        (xf, yd, Z_AC_IN),  # baja por fachada, atraviesa la cubierta del patio
        (f["x_pc"], yd, Z_AC_IN),  # pasamuro y por el interior hacia el centro de la casa
        (f["x_pc"], f["y_pc"], Z_AC_IN), (f["x_pc"], f["y_pc"], 1900),  # cocina: tablero P.C.
    ])  # fmt: skip
    desc_dc = [
        "Salida del arreglo (caja de paso) a la cubierta",
        "Sobre la cubierta hasta el borde del balcón",
        "Junto al borde hasta la esquina del balcón",
        "Cruza el pretil hacia el balcón",
        "Baja por la esquina del muro del fondo",
        "Horizontal hasta la vertical del inversor",
        "Baja a la entrada DC del inversor",
    ]
    desc_ac = [
        "Sube del tablero FV por el muro lateral",
        "Por el muro lateral, sobre los equipos, a la esquina",
        "Por el muro del fondo, sobre los equipos, a la fachada",
        "Baja por fachada, pase en cubierta del patio",
        "Pasamuro y por el interior hacia el centro",
        "Hacia la cocina (centro de la casa)",
        "Baja al tablero de distribución (P.C.)",
    ]
    if en_patio():
        dc, ac, desc_dc, desc_ac = _rutas_patio(g, loc_mods)
    if en_callejon():
        dc, ac, desc_dc, desc_ac = _rutas_callejon(g, loc_mods)
    if en_losa1():
        dc, ac, desc_dc, desc_ac = _rutas_losa1(g, loc_mods)
    if len(desc_dc) != len(dc) - 1:
        desc_dc = [f"Tramo {i}" for i in range(1, len(dc))]
    if len(desc_ac) != len(ac) - 1:
        desc_ac = [f"Tramo {i}" for i in range(1, len(ac))]
    return {"dc": dc, "ac": ac, "desc_dc": desc_dc, "desc_ac": desc_ac}


PC_PATIO = {"y": -4300.0, "x_in": 900.0, "z_pase": 2500.0}  # punto de conexión (supuesto)


def _rutas_callejon(g, loc_mods):
    """DC: por la cubierta junto al borde del muro hasta la esquina, baja por esa esquina sin
    perforar la cubierta del callejón o del patio (usuario), la dobla bajo ella y va por el muro
    hasta el inversor. AC: del tablero FV por el muro hasta el pasamuro (el inversor se une)."""
    fr = marco_muro(g)
    eq = equipos_callejon(g)
    a = _a_equipos(g)
    fin, ae = fr["fin"], a_esquina(g)
    o_, u_ = fr["o"], fr["u"]

    def a_de(pt):  # posición a lo largo del muro
        return (pt[0] - o_[0]) * u_[0] + (pt[1] - o_[1]) * u_[1]

    cerca = min(loc_mods, key=lambda m_: m_.distance(Point(W(fr, ae, 0))))
    am = a_de((cerca.centroid.x, cerca.centroid.y))
    zr = Z_CUB + 80
    inv = eq["inversor"]
    ai = sum(a["inversor"]) / 2
    at = sum(a["tablero"]) / 2
    ap = a_pase(g)

    def P3(a_, d, z):
        return (*W(fr, a_, d), z)

    if es_callejon():
        dc = _fusionar([
            P3(am, -75, _z_modulo(Z_CUB)), P3(am, -75, zr),  # caja de paso junto al borde
            P3(ae + fin * 90, -75, zr),  # junto al borde y cruza el extremo
            P3(ae + fin * 90, -75, Z_DC_C),  # baja por la esquina, fuera de la cubierta
            P3(ae + fin * 90, 90, Z_DC_C),  # dobla la esquina bajo la cubierta
            P3(ai + fin * 100, 90, Z_DC_C), P3(ai + fin * 100, 90, inv[5]),  # al inversor
        ])  # fmt: skip
    else:  # 423 (patio descubierto): por el borde de la cubierta hacia el patio, baja por el
        # muro de la casa, va hasta la esquina de la L y por el muro del frente al inversor
        xc, sx = fr["x_casa"], fr["sx"]
        yb = _local(g["balcon"]).bounds[1] - 150  # antes del balcón
        cy_ = cerca.centroid.y
        xb0 = cerca.bounds[0] if sx > 0 else cerca.bounds[2]
        dc = _fusionar([
            (xb0 - sx * 150, cy_, _z_modulo(Z_CUB) + DESNIVEL / 2),  # caja de paso del arreglo
            (xb0 - sx * 150, cy_, zr), (xc + sx * 75, cy_, zr),  # al borde hacia el patio
            (xc + sx * 75, yb, zr), (xc - sx * 90, yb, zr),  # junto al borde y lo cruza
            (xc - sx * 90, yb, Z_DC_C),  # baja por el muro de la casa (patio descubierto)
            P3(90, 90, Z_DC_C),  # por el muro de la casa hasta la esquina de la L
            P3(ai + fin * 100, 90, Z_DC_C), P3(ai + fin * 100, 90, inv[5]),  # al inversor
        ])  # fmt: skip
    if es_lateral():  # 137: sobre el techo del patio por el muro de equipos; baja en la esquina
        xc, sx = fr["x_casa"], fr["sx"]
        ab, af = a_bajante(g), fr["a1"]
        z_t = LAT["techo"] + 250
        yq = W(fr, af, D_DC_F)[1]
        cerca = min(loc_mods, key=lambda m_: m_.distance(Point(xc, yq)))
        cy_ = cerca.centroid.y
        xb0 = cerca.bounds[0] if sx > 0 else cerca.bounds[2]
        a_in = LAT["a_dc_in"]
        dc = _fusionar([
            (xb0 - sx * 150, cy_, _z_modulo(Z_CUB) + DESNIVEL / 2),  # caja de paso del arreglo
            (xb0 - sx * 150, cy_, zr), (xc + sx * 75, cy_, zr),  # al borde hacia el patio
            (xc + sx * 75, yq, zr), P3(af - 90, D_DC_F, zr),  # hasta el muro y cruza el borde
            P3(af - 90, D_DC_F, z_t),  # baja por la fachada hasta sobre el techo del patio
            P3(ab, D_DC_F, z_t),  # sobre el techo del patio por el muro de equipos
            P3(ab, D_DC_F, Z_DC_F),  # atraviesa el techo en la esquina y baja
            P3(a_in, D_DC_F, Z_DC_F), P3(a_in, 90, Z_DC_F),  # bajo el inversor
            P3(a_in, 90, inv[4]),  # entra por debajo al inversor
        ])  # fmt: skip
        tab, au = eq["tablero"], eq["auto"]
        asg = sum(a["tablero"]) / 2
        t0, t1 = LAT["auto_t"][0] + 64, LAT["auto_t"][1] - 50
        za, zp, tp = LAT["z_ac"], LAT["z_pase"], LAT["pase_t"]
        ac = _fusionar([
            P3(asg, 90, tab[5]), P3(asg, 90, za),  # sube del SmartGuard
            P3(af - 90, 90, za), P3(af - 90, t0, za),  # hasta la fachada y dobla por ella
            P3(af - 90, t0, au[5]), P3(af - 90, t1, au[5]),  # baja y pasa por el autotransf.
            P3(af - 90, t1, zp), P3(af - 90, tp, zp),  # sube y va hacia la puerta de la cocina
            P3(af + 250, tp, zp),  # pasamuro sobre la puerta de la cocina
        ])  # fmt: skip
        desc_dc = [
            "Caja de paso del arreglo, baja a la cubierta",
            "Por la cubierta hasta el borde hacia el patio",
            "Junto al borde hasta el muro de equipos",
            "Cruza el borde hacia el patio",
            "Baja por la fachada hasta sobre el techo del patio",
            "Sobre el techo del patio por el muro de equipos",
            "Atraviesa el techo en la esquina y baja",
            "Bajo el inversor",
            "Hacia el muro, bajo el inversor",
            "Entra por debajo al inversor",
        ]
        desc_ac = [
            "Sube del SmartGuard bajo el techo del patio",
            "Por el muro de equipos hasta la fachada",
            "Dobla por la fachada hacia el autotransformador",
            "Baja al autotransformador",
            "Por el autotransformador",
            "Sube del autotransformador",
            "Por la fachada hacia la puerta de la cocina",
            "Pasamuro sobre la puerta de la cocina",
        ]
        return dc, ac, desc_dc, desc_ac
    if es_fachada():  # 174: baja por la fachada entre el SmartGuard y el inversor
        xc, sx = fr["x_casa"], fr["sx"]
        ab = a_bajante(g)
        yb = W(fr, 90, -E_COL - 90)[1]
        cerca = min(loc_mods, key=lambda m_: m_.distance(Point(xc, yb)))
        cy_ = cerca.centroid.y
        xb0 = cerca.bounds[0] if sx > 0 else cerca.bounds[2]
        a_in = a["inversor"][1] - 100
        dc = _fusionar([
            (xb0 - sx * 150, cy_, _z_modulo(Z_CUB) + DESNIVEL / 2),  # caja de paso del arreglo
            (xb0 - sx * 150, cy_, zr), (xc + sx * 75, cy_, zr),  # al borde hacia el patio
            (xc + sx * 75, yb, zr), P3(90, -E_COL - 90, zr),  # cruza el borde
            P3(90, -E_COL - 90, Z_DC_TOP),  # baja por la fachada, al otro lado del muro
            P3(90, -E_COL / 2, Z_DC_TOP),  # sube a la corona del muro
            P3(ab, -E_COL / 2, Z_DC_TOP),  # por la corona del muro hacia el patio
            P3(ab, D_DC_F, Z_DC_TOP),  # pasa a la cara de los equipos
            P3(ab, D_DC_F, Z_DC_F),  # baja entre el inversor y el SmartGuard
            P3(a_in, D_DC_F, Z_DC_F), P3(a_in, 90, Z_DC_F),  # bajo el inversor
            P3(a_in, 90, inv[4]),  # entra por debajo al inversor
        ])  # fmt: skip
        au = eq["auto"]
        aat = sum(a["auto"]) / 2
        ac = _fusionar([
            P3(aat, 90, au[5]), P3(aat, 90, Z_PASE_F),  # sube del autotransformador
            P3(90, 90, Z_PASE_F), P3(-250, 90, Z_PASE_F),  # a la fachada: pasamuro al comedor
        ])  # fmt: skip
        desc_dc = [
            "Caja de paso del arreglo, baja a la cubierta",
            "Por la cubierta hasta el borde hacia el patio",
            "Junto al borde hasta la bajante",
            "Cruza el borde hacia el patio",
            "Baja por la fachada, al otro lado del muro de la bajante",
            "Sobre la corona del muro",
            "Por la corona del muro hacia el patio (lejos del pasamuro)",
            "Pasa a la cara de los equipos",
            "Baja entre el inversor y el SmartGuard",
            "Bajo el inversor",
            "Hacia el muro, bajo el inversor",
            "Entra por debajo al inversor",
        ]
        desc_ac = [
            "Sube del autotransformador por el muro",
            "Por el muro a la fachada; pasamuro al comedor",
        ]
        return dc, ac, desc_dc, desc_ac
    tab = eq["tablero"]
    if es_callejon():
        ac = _fusionar([
            P3(at, 90, tab[5]), P3(at, 90, Z_AC_C), P3(ap, 90, Z_AC_C),  # sube y va por el muro
            P3(ap, -250, Z_AC_C),  # pasamuro directo a la cocina
        ])  # fmt: skip
    else:  # por el muro del frente a la esquina de la L y por el muro de la casa al pasamuro
        xp_, yp_ = pase_423(g)
        sx = fr["sx"]
        ac = _fusionar([
            P3(at, 90, tab[5]), P3(at, 90, Z_AC_C), P3(90, 90, Z_AC_C),
            (xp_ - sx * 90, yp_, Z_AC_C), (xp_ + sx * 250, yp_, Z_AC_C),  # pasamuro a la cocina
        ])  # fmt: skip
    lg = lugar()
    desc_dc = [
        "Caja de paso del arreglo, baja a la cubierta",
        "Junto al borde de la cubierta hasta la esquina y cruza el extremo",
        f"Baja por la esquina sin perforar la cubierta del {lg}",
        f"Dobla la esquina bajo la cubierta del {lg}",
        "Por el muro, bajo la cubierta, hasta el inversor",
        "Baja a la entrada DC del inversor",
    ]
    desc_ac = [
        f"Sube del tablero FV por el muro del {lg}",
        "Por el muro, bajo la cubierta, hasta el pasamuro",
        "Pasamuro directo a la cocina (sigue por el interior)",
    ]
    if not es_callejon():
        desc_dc = [
            "Caja de paso del arreglo, baja a la cubierta",
            "Por la cubierta hasta el borde hacia el patio",
            "Junto al borde hasta antes del balcón",
            "Cruza el borde hacia el patio",
            "Baja por el muro de la casa (patio descubierto)",
            "Por el muro de la casa hasta la esquina de la L",
            "Por el muro del frente del patio hasta el inversor",
            "Baja a la entrada DC del inversor",
        ]
        desc_ac = [
            "Sube del tablero FV por el muro del frente del patio",
            "Por el muro del frente hasta la esquina de la L",
            "Por el muro de la casa hasta el pasamuro",
            "Pasamuro directo a la cocina (sigue por el interior)",
        ]
    return dc, ac, desc_dc, desc_ac


def a_union_inversor(g) -> float:
    """Dónde se une el tramo del inversor al tubo AC: sobre el inversor si el tubo principal
    (del tablero al pasamuro) pasa por encima de él; si no, en el tablero."""
    fr = marco_muro(g)
    a = _a_equipos(g)
    ai = sum(a["inversor"]) / 2 - fr["fin"] * 100
    at = sum(a["tablero"]) / 2
    ap = a_pase(g)
    return ai if min(at, ap) <= ai <= max(at, ap) else at


def canaleta_equipos(g) -> list[list[tuple]]:
    """174: canaleta inferior con división que une SmartGuard, inversor (y batería) y
    autotransformador por debajo, para no cruzar la DC; tramos: principal y bajadas."""
    fr = marco_muro(g)
    a = _a_equipos(g)
    eq = equipos_callejon(g)
    ai = a["inversor"][0] + 80  # bajada del inversor (la DC entra por el otro extremo)

    def P3(a_, z):
        return (*W(fr, a_, 90), z)

    asg = sum(a["tablero"]) / 2
    if es_lateral():  # 137: SmartGuard ↔ inversor por debajo (la DC entra por el otro lado)
        ai = LAT["a_can"]
        return [
            [P3(asg, eq["tablero"][4]), P3(asg, Z_E_F), P3(ai, Z_E_F), P3(ai, eq["inversor"][4])],
        ]
    aat = sum(a["auto"]) / 2
    return [
        [P3(asg, eq["tablero"][4]), P3(asg, Z_E_F), P3(aat, Z_E_F), P3(aat, eq["auto"][4])],
        [P3(ai, eq["inversor"][4]), P3(ai, Z_E_F)],
    ]


def enlace_inversor(g) -> list[tuple]:
    """Tramo AC del inversor al tubo del tablero FV (bajo la cubierta), sin tubos en paralelo."""
    fr = marco_muro(g)
    a = _a_equipos(g)
    ai = sum(a["inversor"]) / 2 - fr["fin"] * 100
    inv = equipos_callejon(g)["inversor"]
    pts = [(*W(fr, ai, 90), inv[5]), (*W(fr, ai, 90), Z_AC_C)]
    au = a_union_inversor(g)
    return pts if abs(au - ai) < 1 else [*pts, (*W(fr, au, 90), Z_AC_C)]


def _rutas_losa1(g, loc_mods):
    """DC: de la cubierta baja por el muro del volumen alto a la losa del 1° piso y va por el muro
    de equipos al inversor. AC: del SmartGuard por el muro hasta la ventana de la esquina, la cruza,
    pasa por el autotransformador y el medidor y baja al tablero de la cocina (nivel inferior)."""
    eq = equipos_losa1(g)
    bx0, by0, bx1, by1 = _local(g["balcon"]).bounds
    xw, sg = eq["_xw"][0], eq["_xw"][1]
    xe = xw + sg * 90  # eje de tuberías sobre el muro de equipos (lado de la losa)
    xi_ = xw - sg * 240  # eje al otro lado del muro (interior)
    zp = Z_PISO
    ye = by0 + 90  # cara del volumen de la cubierta que da a la losa
    cerca = min(loc_mods, key=lambda m_: m_.distance(Point(xe, by0)))
    mx0, _my0, mx1, my1 = cerca.bounds
    xs = min(max((mx0 + mx1) / 2, bx0 + 300), bx1 - 300)
    zr = Z_CUB + 80
    inv = eq["inversor"]
    yi = (inv[2] + inv[3]) / 2
    dc = _fusionar([
        (xs, my1 + 150, _z_modulo(Z_CUB) + DESNIVEL), (xs, my1 + 150, zr),  # caja de paso
        (xs, by0 - 150, zr), (xs, by0 - 150, zr + 200), (xs, ye, zr + 200),  # remate del borde
        (xs, ye, zp + 2200),  # baja por el muro a la losa del 1° piso
        (xe, ye, zp + 2200), (xe, yi, zp + 2200),  # por la esquina y el muro de equipos
        (xe, yi, inv[5]),
    ])  # fmt: skip
    tab, au, med, pc, ven = eq["tablero"], eq["auto"], eq["medidor"], eq["pc"], eq["ventana"]
    yt = (tab[2] + tab[3]) / 2
    yv = (ven[2] + ven[3]) / 2
    ya = (au[2] + au[3]) / 2
    ac = _fusionar([
        (xe, yt, tab[5]), (xe, yt, zp + 2000), (xe, yv, zp + 2000),  # por el muro a la ventana
        (xi_, yv, zp + 2000),  # cruza por la ventana al interior
        (xi_, ya, zp + 2000), (xi_, ya, au[5]),  # al autotransformador
        (xi_, ya, med[4]),  # pasa por el medidor
        (xi_, ya, pc[5]),  # baja al tablero de la cocina
    ])  # fmt: skip
    desc_dc = [
        "Caja de paso del arreglo, baja a la cubierta",
        "Por la cubierta hasta el borde sobre la losa",
        "Sube al remate del borde",
        "Cruza el borde",
        "Baja por el muro a la losa del 1° piso",
        "Por el muro hasta la esquina de equipos",
        "Por el muro de equipos hasta el inversor",
        "Baja a la entrada DC del inversor",
    ]
    desc_ac = [
        "Sube del SmartGuard por el muro",
        "Por el muro hasta la ventana de la esquina",
        "Cruza la ventana al interior",
        "Por el muro interior hasta el autotransformador",
        "Baja: autotransformador, medidor y tablero de la cocina (P.C.)",
    ]
    return dc, ac, desc_dc, desc_ac


def _rutas_patio(g, loc_mods):
    """Rutas con equipos en el patio: DC por la cubierta hasta el borde del patio y baja por la
    fachada; AC sube por la fachada, la recorre y entra a la casa hasta el tablero (cocina)."""
    eq = equipos_patio(g)
    px0, _py0, px1, py1 = _local(g["patio"]).bounds
    xf = px1 - 90  # eje de las tuberías sobre la fachada que da al patio
    yw = py1 - 90  # eje sobre la pared del fondo del patio
    oeste = min(loc_mods, key=lambda m_: m_.bounds[0])
    bx0, by0, _bx1, by1 = oeste.bounds
    yc = (by0 + by1) / 2
    zr = Z_CUB + 80
    inv = eq["inversor"]
    xi = (inv[0] + inv[1]) / 2
    dc = _fusionar([
        (bx0 - 150, yc, _z_modulo(Z_CUB) + 60), (bx0 - 150, yc, zr),  # caja de paso del arreglo
        (px1 + 150, yc, zr),  # por la cubierta hasta el borde del patio
        (px1 + 150, yc, zr + 200), (xf, yc, zr + 200),  # remate del borde
        (xf, yc, 2000), (xf, yw, 2000),  # baja por la fachada y va a la esquina
        (xi, yw, 2000), (xi, yw, inv[5]),  # por la pared del fondo hasta el inversor
    ])  # fmt: skip
    tab = eq["tablero"]
    xt = (tab[0] + tab[1]) / 2
    ypc = PC_PATIO["y"]
    zp = PC_PATIO["z_pase"]
    ac = _fusionar([
        (xt, yw, tab[5]), (xt, yw, zp), (xf, yw, zp),  # sube y va a la esquina con la casa
        (xf, ypc, zp),  # por la fachada hacia el centro de la casa
        (px1 + PC_PATIO["x_in"], ypc, zp),  # pasamuro e interior hasta el tablero (cocina)
        (px1 + PC_PATIO["x_in"], ypc, 1900),
    ])  # fmt: skip
    desc_dc = [
        "Caja de paso del arreglo, baja a la cubierta",
        "Por la cubierta hasta el borde del patio",
        "Sube al remate del borde",
        "Cruza el borde hacia la fachada del patio",
        "Baja por la fachada hasta 2,0 m",
        "Por la fachada hasta la esquina del patio",
        "Por la pared del fondo hasta el inversor",
        "Baja a la entrada DC del inversor",
    ]
    desc_ac = [
        "Sube del SmartGuard / tablero por la pared del patio",
        "Por la pared del fondo hasta la esquina con la casa",
        "Por la fachada del patio hacia el centro de la casa",
        "Pasamuro e interior hasta el tablero (cocina)",
        "Baja al tablero existente (P.C.)",
    ]
    return dc, ac, desc_dc, desc_ac


def cajas_torres(caja, b, familia: str, desde_alto: bool = True) -> list[tuple[tuple, int]]:
    """Divide la caja de baterías (x0, x1, y0, y1, z0, z1) en una caja por torre, a lo largo del
    muro y desde su extremo (torre 1). DEYE GB-L: módulo de 540 mm de ancho y 220 mm de alto (ficha)
    más el BMS arriba (esquemático, un módulo); Livoltek: torres esquemáticas."""
    x0, x1, y0, y1, z0, z1 = caja
    t = list(b.get("torres") or [b.get("n", 1)])
    deye = familia.startswith("deye")
    if len(t) == 1 and not deye:
        return [(caja, t[0])]
    w, gap = (540.0 if deye else 425.0), 60.0
    eje_x = (x1 - x0) >= (y1 - y0)
    hi = x1 if eje_x else y1
    lo = x0 if eje_x else y0
    out = []
    for i, n in enumerate(t):
        a = hi - (i + 1) * w - i * gap if desde_alto else lo + i * (w + gap)
        zt = z0 + (n + 1) * 220 if deye else z1
        out.append(((a, a + w, y0, y1, z0, zt) if eje_x else (x0, x1, a, a + w, z0, zt), n))
    return out


def torres_papel(lam, x, y, w, h, b) -> None:
    """Baterías en alzado (papel): una caja por torre con sus módulos y el total debajo."""
    t = list(b.get("torres") or [b["n"]])
    gap = 1.2
    wt = (w - gap * (len(t) - 1)) / len(t)
    for i, n in enumerate(t):
        xi = x + i * (wt + gap)
        lam.rect(xi, y, wt, h, "EQUIPO", relleno="#f6e0f6")
        hm = h / (n + 1)
        for j in range(1, n + 1):
            lam.linea((xi, y + j * hm), (xi + wt, y + j * hm), "NOTA")
        t_, h_ = ajustar(f"T{i + 1}: {n} mód." if wt > 9 else f"T{i + 1}: {n}", wt - 0.8, 1.1, 0.6,
                         True)  # fmt: skip
        lam.texto((xi + wt / 2, y + h - hm / 2), t_, h_, "TEXTO", "centro", negrita=True)
    t_, h_ = ajustar(f"BATERÍAS: {b['n']} mód. · {_f(b['kwh'])} kWh", w + 6, 1.1, 0.7)
    lam.texto((x + w / 2, y - 1.6), t_, h_, "TEXTO", "centro")


def _largos(pts):
    return [math.dist(a, b) / 1000 for a, b in zip(pts[:-1], pts[1:], strict=True)]


def _escena3d(lam, P, prof, g, mods, R) -> None:
    """Vivienda, estructura, equipos y rutas en 3D (marco de la vivienda)."""
    loc = {k: _local(g[k]) for k in ("lote", "cubierta", "cubierta_alta", "balcon", "patio")}
    caras = []

    def prisma(pol, z0, z1, relleno, capa="CUBIERTA", lados=True):
        pts = list(pol.exterior.coords)[:-1]
        if lados:
            for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
                pr = prof((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (z0 + z1) / 2)
                caras.append((pr, [P(*a, z0), P(*b, z0), P(*b, z1), P(*a, z1)], capa, relleno))
        c = pol.centroid
        caras.append((prof(c.x, c.y, z1), [P(x, y, z1) for x, y in pts], capa, relleno))

    lam.polilinea([P(x, y, 0) for x, y in list(loc["lote"].exterior.coords)[:-1]], "NOTA",
                  cerrada=True, relleno="#dfe8d6")  # fmt: skip
    prisma(loc["cubierta"].union(loc["cubierta_alta"]), 0, Z_CUB, "#ecebe6")
    prisma(loc["balcon"], 0, Z_PISO, "#f7efe2")
    if en_patio():  # patio descubierto con su pared del fondo
        px0, py0, px1, py1 = loc["patio"].bounds
        prisma(box(px0, py1 - 150, px1, py1), 0, 2600, "#f4f4f4")
    elif not en_callejon():
        prisma(loc["patio"], Z_PATIO - 100, Z_PATIO, "#c9d8ea", "NOTA")
    for _pr, pts, capa, rel in sorted(caras, key=lambda c_: -c_[0]):
        lam.polilinea(pts, capa, cerrada=True, relleno=rel)
    _estructura3d(lam, P, prof, _filas([_local(m_) for m_ in mods]), Z_CUB)
    if en_losa1():
        eq = equipos_losa1(g)
        for k, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                             ("tablero", "#d9d9d9", "EQUIPO"), ("ventana", "#cfe3f3", "NOTA"),
                             ("auto", "#fff2cc", "EQUIPO"), ("medidor", "#ffffff", "EQUIPO"),
                             ("pc", "#ffffff", "EQUIPO")):  # fmt: skip
            caja3d(lam, P, eq[k], col, capa)
        tubo3d(lam, P, R["dc"], 1.7 * R.get("f", 1), "#e74c3c", "DC", abrazadera_mm=1500)
        tubo3d(lam, P, R["ac"][:4], 2.1 * R.get("f", 1), "#2e86de", "AC", abrazadera_mm=1500)
        lam.polilinea([P(*q) for q in R["ac"][3:]], "AC", trazo="discontinuo")  # interior
    elif en_callejon():
        eq = equipos_callejon(g)
        fr = marco_muro(g)
        if es_callejon():  # piso y cubierta (en alambre) del callejón
            cub = [W(fr, fr["a0"], 0), W(fr, fr["a1"], 0), W(fr, fr["a1"], ANCHO_CALLEJON),
                   W(fr, fr["a0"], ANCHO_CALLEJON)]  # fmt: skip
            lam.polilinea([P(x, y, 0) for x, y in cub], "NOTA", cerrada=True, relleno="#e3ddd2")
        elif es_lateral():  # 137: muro de equipos, muro largo (contorno) y techo del patio
            cub = None
            A_, D_, zt = fr["a1"], fr["largo"], LAT["techo"]
            q0, q1, q2 = W(fr, 0, 0), W(fr, A_, 0), W(fr, 0, D_)
            lam.polilinea([P(*q0, 0), P(*q1, 0), P(*q1, zt), P(*q0, zt)], "CUBIERTA",
                          cerrada=True, relleno="#ebe7e0")  # fmt: skip
            lam.polilinea([P(*q0, 0), P(*q2, 0), P(*q2, zt), P(*q0, zt)], "CUBIERTA",
                          cerrada=True)  # fmt: skip
            t_ = [q0, q1, W(fr, A_, D_), q2]
            lam.polilinea([P(*q, zt) for q in t_], "CUBIERTA", cerrada=True)
            for i_ in range(1, 8):
                q_a, q_b = W(fr, 0, D_ * i_ / 8), W(fr, A_, D_ * i_ / 8)
                lam.linea(P(*q_a, zt), P(*q_b, zt), "NOTA", "discontinuo")
        elif es_fachada():  # 174: columna de la bajante (equipos en su cara lateral)
            cub = None
            q0, q1 = W(fr, 0, 0), W(fr, L_COL, -E_COL)
            caja3d(lam, P, (min(q0[0], q1[0]), max(q0[0], q1[0]), min(q0[1], q1[1]),
                            max(q0[1], q1[1]), 0, H_COL), "#ecebe6", "CUBIERTA")  # fmt: skip
        else:  # patio descubierto (usuario) y callejón como en la 31
            cub = None
            muro = [W(fr, fr["a0"], 0), W(fr, fr["a1"], 0)]  # muro del frente del patio
            lam.polilinea([P(*muro[0], 0), P(*muro[1], 0), P(*muro[1], 2700),
                           P(*muro[0], 2700)], "CUBIERTA", cerrada=True,
                          relleno="#ebe7e0")  # fmt: skip
            kx0, ky0, kx1, ky1 = _local(g["callejon"]).bounds
            cal = [(kx0, ky0), (kx1, ky0), (kx1, ky1), (kx0, ky1)]
            lam.polilinea([P(x, y, 0) for x, y in cal], "NOTA", cerrada=True, relleno="#e3ddd2")
            lam.polilinea([P(x, y, Z_PATIO) for x, y in cal], "CUBIERTA", cerrada=True)
            for xv in [kx0 + 600 * i_ for i_ in range(1, int((kx1 - kx0) // 600) + 1)]:
                lam.linea(P(xv, ky0, Z_PATIO), P(xv, ky1, Z_PATIO), "NOTA", "discontinuo")
        bat = cajas_torres(eq["baterias"], g.get("_bat", {}), g.get("_familia", ""),
                           fr["fin"] > 0 or not es_callejon())  # fmt: skip
        for cj, _n in bat:
            caja3d(lam, P, cj, "#e9c4ea", "EQUIPO")
        for k, col, capa in (("inversor", "#dbe9f6", "AC"), ("tablero", "#d9d9d9", "EQUIPO")):
            caja3d(lam, P, eq[k], col, capa)
        if es_fachada():
            caja3d(lam, P, eq["auto"], "#fff2cc", "EQUIPO")
        f_ = R.get("f", 1)
        tubo3d(lam, P, R["dc"], 1.7 * f_, "#e74c3c", "DC", abrazadera_mm=1500)
        tubo3d(lam, P, R["ac"], 2.1 * f_, "#2e86de", "AC", abrazadera_mm=1500)
        if es_fachada():
            for tr in canaleta_equipos(g):
                tubo3d(lam, P, tr, 1.7 * f_, "#2e86de", "AC")
        else:
            enl = enlace_inversor(g)
            tubo3d(lam, P, enl, 1.7 * f_, "#2e86de", "AC")
            xu, yu, zu = enl[-1]  # caja de paso donde se une el tramo del inversor
            caja3d(lam, P, (xu - 70, xu + 70, yu - 70, yu + 70, zu - 70, zu + 70), "#f4f4f4",
                   "EQUIPO")  # fmt: skip
        pp = W(fr, a_pase(g), 0) if es_callejon() else pase_423(g)
        lam.circulo(P(*pp, Z_PASE_F if es_fachada() else Z_AC_C), 1.4 * f_, "ROJO",
                    relleno="#ffffff")  # fmt: skip
        if cub:  # cubierta del callejón en alambre
            lam.polilinea([P(x, y, Z_PATIO) for x, y in cub], "CUBIERTA", cerrada=True)
            (x0c, y0c), (x1c, y1c) = cub[0], cub[2]
            largo_x = abs(x1c - x0c) >= abs(y1c - y0c)
            lo_, hi_ = sorted((x0c, x1c)) if largo_x else sorted((y0c, y1c))
            for v in [lo_ + 600 * i_ for i_ in range(1, int((hi_ - lo_) // 600) + 1)]:
                if largo_x:
                    lam.linea(P(v, y0c, Z_PATIO), P(v, y1c, Z_PATIO), "NOTA", "discontinuo")
                else:
                    lam.linea(P(x0c, v, Z_PATIO), P(x1c, v, Z_PATIO), "NOTA", "discontinuo")
    elif en_patio():
        eq = equipos_patio(g)
        for k, col, capa in (
            ("baterias", "#e9c4ea", "EQUIPO"),
            ("inversor", "#dbe9f6", "AC"),
            ("auto", "#fff2cc", "EQUIPO"),
            ("tablero", "#d9d9d9", "EQUIPO"),
        ):
            x0, x1, y0, y1, z0, z1 = eq[k]
            caja3d(lam, P, (x0, x1, y0, y1, z0, z1), col, capa)  # fmt: skip
        tubo3d(lam, P, R["dc"], 1.7 * R.get("f", 1), "#e74c3c", "DC", abrazadera_mm=1500)
        tubo3d(lam, P, R["ac"][:-2], 2.1 * R.get("f", 1), "#2e86de", "AC", abrazadera_mm=1500)
        lam.polilinea([P(*q) for q in R["ac"][-3:]], "AC", trazo="discontinuo")  # interior
        xa, ya, _za = R["ac"][-1]
        caja3d(lam, P, (xa - 100, xa + 100, ya - 260, ya + 260, 1100, 1900), "#ffffff", "EQUIPO")
    else:
        eqb = equipos_balcon(g)
        fb = marco_balcon(g)
        caja3d(lam, P, eqb["inversor"], "#dbe9f6", "AC")
        for cj, _n in cajas_torres(eqb["baterias"], g.get("_bat", {}), g.get("_familia", ""),
                                   fb["sx"] > 0):  # fmt: skip
            caja3d(lam, P, cj, "#e9c4ea", "EQUIPO")
        caja3d(lam, P, eqb["tablero"], "#d9d9d9", "EQUIPO")
        f_ = R.get("f", 1)
        tubo3d(lam, P, R["dc"], 1.7 * f_, "#e74c3c", "DC", abrazadera_mm=1500)
        k_in = next(i_ for i_, q in enumerate(R["ac"]) if abs(q[2] - Z_AC_IN) < 1)
        tubo3d(lam, P, R["ac"][: k_in + 1], 2.1 * f_, "#2e86de", "AC", abrazadera_mm=1500)
        lam.polilinea([P(*q) for q in R["ac"][k_in:]], "AC", trazo="discontinuo")  # interior
        iv = eqb["inversor"]
        xe, ye = (iv[0] + iv[1]) / 2 + fb["sx"] * 100, fb["by0"] + 61
        tubo3d(lam, P, [(xe, ye, iv[5]), (xe, ye, Z_AC_B)], 1.8 * f_, "#2e86de", "AC")
        caja3d(lam, P, (xe - 60, xe + 60, ye - 40, ye + 40, Z_AC_B - 60, Z_AC_B + 60), "#f4f4f4",
               "EQUIPO")  # fmt: skip
        lam.circulo(P(fb["x_f"], fb["by0"] + 61, Z_PATIO), 1.5 * f_, "ROJO", relleno="#c00000")
        xa, ya, _za = R["ac"][-1]  # tablero P.C. dentro de la casa (en punteado)
        cara = [(xa, ya - 260, 1100), (xa, ya + 260, 1100), (xa, ya + 260, 1900),
                (xa, ya - 260, 1900)]  # fmt: skip
        lam.polilinea([P(*q) for q in cara], "EQUIPO", cerrada=True, trazo="discontinuo")
    x_, y_, _z = R["dc"][0]
    caja3d(lam, P, (x_ - 60, x_ + 60, y_ - 60, y_ + 60, _z - 60, _z + 60), "#f4f4f4", "EQUIPO")


def isometrico(lam, area, g, mods, d) -> None:
    """Esquema isométrico de la vivienda con las rutas DC (rojo) y AC (azul) en 3D."""
    x0, y0, w, h = area
    R = rutas3d(g, mods)
    lote = _local(g["lote"])
    minx, miny, maxx, maxy = lote.bounds
    marco = [(x, y, z) for x in (minx, maxx) for y in (miny, maxy) for z in (0, Z_CUB + 600)]
    if en_callejon() and not es_fachada():  # el callejón está al sur
        marco += [(x, miny - ANCHO_CALLEJON, 0) for x in (minx, maxx)]
    VISTA["desde"] = vista_casa()
    P, prof, _k = _vista((x0 + 5, y0 + 5, w - 10, h - 10), marco, desde=VISTA["desde"])
    _escena3d(lam, P, prof, g, mods, R)
    dc, ac = R["dc"], R["ac"]
    if en_losa1():
        eq = equipos_losa1(g)

        def c_(k, dz=0):
            x0_, x1_, y0_, y1_, z0_, z1_ = eq[k]
            return P((x0_ + x1_) / 2, (y0_ + y1_) / 2, z1_ + dz)

        rot = [
            (P(*dc[0]), f"Arreglo FV · caja de paso, salida {nombres_string(d)}", 1),
            (P(*dc[5]), 'DC: coraza 1" baja por el muro a la losa del 1° piso', 1),
            (c_("inversor"), "Inversor", -1),
            (c_("baterias"), "Baterías", -1),
            (c_("tablero"), "SmartGuard-63A-S0", -1),
            (c_("ventana"), "Ventana de la esquina: paso de la acometida", 1),
            (c_("auto"), "Autotransformador (interior)", 1),
            (c_("medidor", -150), "Medidor (interior)", 1),
            (c_("pc", -300), "Tablero de la cocina (P.C., nivel inferior)", 1),
        ]
    elif en_patio():
        eq = equipos_patio(g)

        def c_(k, dz=0):
            x0_, x1_, y0_, y1_, z0_, z1_ = eq[k]
            return P((x0_ + x1_) / 2, y0_, (z0_ + z1_) / 2 + dz)

        rot = [
            (P(*dc[0]), f"Arreglo FV · caja de paso, salida {nombres_string(d)}", 1),
            (P(*dc[1]), 'DC: coraza 1" por la cubierta hasta el patio', 1),
            (P(dc[4][0], dc[4][1], 3500), "Baja por la fachada al patio (nivel 1)", -1),
            (c_("inversor"), "Inversor", -1),
            (c_("baterias"), "Baterías", -1),
            (c_("tablero"), "SmartGuard-63A-S0", 1),
            (c_("auto"), "Autotransformador 120/240 V 50 A", 1),
            (P(*ac[3]), 'AC: IMC 2" por la fachada hacia el centro', 1),
            (P(ac[-1][0], ac[-1][1], 1500), "Tablero existente (cocina, P.C.)", 1),
        ]
    elif en_callejon():
        eq = equipos_callejon(g)
        fr = marco_muro(g)
        lg = lugar()

        def c_(k, dz=0):
            x0_, x1_, y0_, y1_, z0_, z1_ = eq[k]
            return P((x0_ + x1_) / 2, (y0_ + y1_) / 2, (z0_ + z1_) / 2 + dz)

        ae = a_esquina(g) + fr["fin"] * 90
        lado = 1 if es_callejon() else -1
        p_baja = (
            W(fr, ae, -75)
            if es_callejon()
            else (fr["x_casa"] - fr["sx"] * 90, _local(g["balcon"]).bounds[1] - 150)
        )
        p_pase = W(fr, a_pase(g), 0) if es_callejon() else pase_423(g)
        lg_ = lg
        if es_fachada():
            pb = W(fr, fr["a1"] / 2, D_DC_F) if es_lateral() else W(fr, 90, 90)
            rot = [
                (P(*dc[0]), f"Arreglo FV · caja de paso, salida {nombres_string(d)}", 1),
                (
                    P(*pb, LAT["techo"] + 250 if es_lateral() else 3800),
                    'DC: coraza 1" sobre el techo del patio, baja en la esquina'
                    if es_lateral()
                    else 'DC: coraza 1" baja por el muro de la bajante',
                    1,
                ),
                (
                    P(*p_pase, Z_PASE_F),
                    "AC: canaleta bajo el techo del patio al pasamuro (cocina)"
                    if es_lateral()
                    else "AC: al pasamuro del comedor (canaleta interior)",
                    1,
                ),
                (
                    c_("auto"),
                    "Autotransformador (fachada, junto a la cocina)"
                    if es_lateral()
                    else "Autotransformador (gabinete IP)",
                    1,
                ),
                (c_("inversor"), "Inversor (sobre la batería)", -1),
                (c_("tablero"), "SmartGuard-63A-S0", -1),
                (c_("baterias"), "Batería LUNA2000", -1),
            ]
        else:
            rot = None
        rot = rot or [
            (P(*dc[0]), f"Arreglo FV · caja de paso, salida {nombres_string(d)}", lado),
            (P(*p_baja, Z_PATIO + 600),
             f'DC: coraza 1" baja por la esquina (sin perforar la cubierta del {lg_})'
             if es_callejon() else 'DC: coraza 1" baja por el muro de la casa al patio', lado),
            (c_("tablero"), "Tablero FV", lado),
            (P(*p_pase, Z_AC_C), 'AC: IMC 2" al pasamuro de la cocina', lado),
            (c_("inversor"), "Inversor" + (" (sobre las baterías)" if es_callejon() else ""),
             -lado),
            (c_("baterias"), "Baterías", -lado),
            (P(*W(fr, (fr["a0"] + fr["a1"]) / 2, 1200), Z_PATIO if es_callejon() else 0),
             f"Cubierta del {lg} (1° piso)" if es_callejon() else "Patio descubierto (1° piso)",
             -lado),
        ]  # fmt: skip
    else:
        rot = None
    if rot is None:
        eqb = equipos_balcon(g)

        def cb(k, dz=0):
            x0_, x1_, y0_, y1_, z0_, z1_ = eqb[k]
            return P((x0_ + x1_) / 2, y1_, (z0_ + z1_) / 2 + dz)

        fb = marco_balcon(g)
        xa, ya, _za = ac[-1]
        rot = [
            (P(*dc[0]), f"Arreglo FV · caja de paso, salida {nombres_string(d)}", -1),
            (P(*dc[2]), 'DC: coraza 1" por cubierta y muro del fondo del balcón', -1),
            (cb("inversor"), "Inversor (muro del fondo del balcón)", -1),
            (cb("tablero"), "SmartGuard + autotransformador" if es_huawei(d) else "Tablero FV", -1),
            (cb("baterias"), "Baterías", 1),
            (P(fb["x_f"], fb["by0"] + 61, Z_AC_B - 400), 'AC: IMC 2" por muros, sobre equipos', 1),
            (P(fb["x_f"], fb["by0"] + 61, Z_PATIO), "Pase en cubierta del patio", 1),
            (P(xa, ya, 1500), "Tablero P.C. · cocina, centro de la casa (1° piso)", 1),
        ]
    for lado, xcol in ((-1, x0 + 52), (1, x0 + w - 62)):
        items = sorted(((p_, t) for p_, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p_, t in items:
            yq = p_[1] + 4 if y_prev is None else min(p_[1] + 4, y_prev - 6.5)
            y_prev = yq
            q = (xcol, yq)
            _guia(lam, p_, q)
            _caja_texto(lam, (q[0], q[1] + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    pie = (
        "equipos sobre la losa del 1° piso; punteado: dentro de la casa"
        if en_losa1()
        else "equipos en el patio (nivel 1); punteado: dentro de la casa"
        if en_patio()
        else "techo del patio (guadua) 2,7 m sobre todo el patio"
        if es_lateral()
        else "cubierta del patio 2,6 m"
    )
    lam.texto((x0 + 2, y0 + 2), f"Alturas supuestas: piso 2,8 m; cubierta 5,6 m; {pie}. Esquema "
              "sin escala. Detalles de estructura y rutas en la hoja 4.", 1.3, "NOTA")  # fmt: skip


# --- Detalles (hoja 4) ------------------------------------------------------------------------
def _cota(lam, a, b, texto, off=4.0, h=1.4, capa="COTA") -> None:
    """Cota alineada entre dos puntos del papel, desplazada `off` mm a la izquierda de a→b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln, dx / ln
    a2 = (a[0] + nx * off, a[1] + ny * off)
    b2 = (b[0] + nx * off, b[1] + ny * off)
    s = 1 if off >= 0 else -1
    lam.linea((a[0] + nx * s * 0.8, a[1] + ny * s * 0.8), (a2[0] + nx * s, a2[1] + ny * s), capa)
    lam.linea((b[0] + nx * s * 0.8, b[1] + ny * s * 0.8), (b2[0] + nx * s, b2[1] + ny * s), capa)
    lam.linea(a2, b2, capa)
    for p_ in (a2, b2):  # marcas oblicuas
        lam.linea((p_[0] - 0.7 * (dx / ln - nx), p_[1] - 0.7 * (dy / ln - ny)),
                  (p_[0] + 0.7 * (dx / ln - nx), p_[1] + 0.7 * (dy / ln - ny)), capa)  # fmt: skip
    ang = math.degrees(math.atan2(dy, dx))
    if ang > 90 or ang <= -90:
        ang -= 180 if ang > 0 else -180
    m_ = ((a2[0] + b2[0]) / 2 + nx * s * 1.4, (a2[1] + b2[1]) / 2 + ny * s * 1.4)
    lam.texto(m_, texto, h, capa, "centro", rotacion=ang)


def _arco(lam, c, r, a0, a1, capa="COTA") -> None:
    pts = [(c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a)))
           for a in [a0 + (a1 - a0) * i / 12 for i in range(13)]]  # fmt: skip
    lam.polilinea(pts, capa)


def detalle_lastrada_3d(lam, area, n_mod: int = 0, mods=None, sep: float = 5.0) -> None:
    """Estructura lastrada en 3D con cotas (vista desde el sureste).

    Con `mods` (polígonos en planta) dibuja la distribución real, con todas sus filas; si no,
    una fila de `n_mod` módulos.
    """
    x0, y0, w, h = area
    if mods:
        filas = _filas(mods)
        s0 = min(f["mods"][0][0] for f in filas)
        t_min = filas[0]["t0"]
        for f in filas:
            f.update(u=(1.0, 0.0), v=(0.0, 1.0), t0=f["t0"] - t_min)
            f["mods"] = [(a - s0, b - s0) for a, b in f["mods"]]
            _juntas(f)
    else:
        f = {"t0": 0.0, "u": (1.0, 0.0), "v": (0.0, 1.0)}
        f["mods"] = [(i * (ANCHO_MOD + sep), i * (ANCHO_MOD + sep) + ANCHO_MOD)
                     for i in range(n_mod)]  # fmt: skip
        _juntas(f)
        filas = [f]
    f0 = filas[0]
    mods0, juntas = f0["mods"], f0["juntas"]
    largo = max(f["mods"][-1][1] for f in filas)
    fondo = filas[-1]["t0"] + PROY_MOD
    zm0 = _z_modulo(0)
    marco = [(x, y, z) for x in (-700, largo + 1400) for y in (-900, fondo + 500)
             for z in (0, zm0 + DESNIVEL + 200)]  # fmt: skip
    P, prof, _k = _vista((x0 + 4, y0 + 10, w - 60, h - 14), marco, desde="SE")
    yt = fondo + 400
    techo = [(-500, -700), (largo + 700, -700), (largo + 700, yt), (-500, yt)]
    lam.polilinea([P(x, y, 0) for x, y in techo], "CUBIERTA", cerrada=True, relleno="#ecebe6")
    n0 = len(mods0)
    fant = {(0, i) for i in range(max(1, n0 - 2), n0)}  # últimos módulos de la 1ª fila en corte
    _estructura3d(lam, P, prof, filas, 0.0, color_mod="#3d6aa8", fantasma=fant)
    largo0 = mods0[-1][1] - mods0[0][0]
    _cota(lam, P(mods0[0][0], -450, 0), P(mods0[-1][1], -450, 0), f"{largo0:.0f}", off=-2.5)
    _cota(lam, P(mods0[0][0], -150, zm0), P(mods0[0][1], -150, zm0), f"{ANCHO_MOD:.0f}",
          off=-2.0, h=1.2)  # fmt: skip
    xe = largo + 350
    _cota(lam, P(xe, 0, 0), P(xe, PROY_MOD, 0), f"{PROY_MOD:.0f} (planta)", off=-2.5, h=1.2)
    for fa, fb in zip(filas, filas[1:], strict=False):
        _cota(lam, P(xe + 2400, fa["t0"], 0), P(xe + 2400, fb["t0"], 0),
              f"{fb['t0'] - fa['t0']:.0f} entre filas", off=-2.5, h=1.2)  # fmt: skip
    # Rótulos
    xr = x0 + w - 54
    rot = [
        (
            P(mods0[min(1, n0 - 1)][0] + 500, PROY_MOD * 0.6, zm0 + DESNIVEL * 0.6 + 40),
            "Módulo JAM72D40 595 Wp (1134 × 2278), 10° (ver corte 2)",
        ),
        (
            P(juntas[-2], RIEL_S[1] * COS10, zm0 + RIEL_S[1] * SEN10 - 20),
            "Riel de aluminio (2 por fila, a 542 mm de cada borde)",
        ),
        (P(juntas[-2], RIEL_S[1] * COS10, Z_BLOQUE + 200), f"Soporte trasero {H_SOPORTE:.0f} mm"),
        (P(juntas[-2], RIEL_S[0] * COS10, Z_BLOQUE * 0.6), "Bloque de concreto (lastre)"),
        (P(juntas[1], 0, zm0 + 40), "Mid clamp en cada unión · end clamp en extremos"),
    ]
    rot.sort(key=lambda it: -it[0][1])
    y_prev = None
    for p_, t in rot:
        yq = p_[1] + 3 if y_prev is None else min(p_[1] + 3, y_prev - 6)
        y_prev = yq
        _guia(lam, p_, (xr, yq))
        _caja_texto(lam, (xr, yq + 1.5), [t], h=1.15)
    lam.texto((x0 + 2, y0 + 3), f"Separación entre módulos {sep:.0f} mm. Bloques esquemáticos: "
              "dimensiones, peso y cantidad según proveedor y cálculo de viento.", 1.15,
              "NOTA")  # fmt: skip


def corte_lastrada(lam, x, y, paso: float | None = None) -> None:
    """Corte lateral a escala 1:20 de la estructura lastrada con alturas e inclinación."""
    k = 1 / 20
    zb = Z_BLOQUE
    zm0 = _z_modulo(0)
    ts = [s * COS10 for s in RIEL_S]
    zr = [zm0 + s * SEN10 for s in RIEL_S]

    def p(t, z):
        return (x + 14 + t * k, y + 12 + z * k)

    lam.linea(p(-500, 0), p(PROY_MOD + 600, 0), "CUBIERTA")
    lam.polilinea([p(-500, 0), p(PROY_MOD + 600, 0), p(PROY_MOD + 600, -60), p(-500, -60)],
                  "CUBIERTA", cerrada=True, relleno="#d9d4cb")  # fmt: skip
    for t, z in zip(ts, zr, strict=True):
        a, b = p(t - BLOQUE_UV[1] / 2, 0), p(t + BLOQUE_UV[1] / 2, zb)
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#cfcfcf")
        lam.linea(p(t, zb), p(t, z - 40), "ESTRUCTURA")
        lam.rect(p(t, z)[0] - 1, p(t, z - 40)[1], 2, 40 * k, "ESTRUCTURA", relleno="#8b5e3c")
    lam.linea(p(ts[0], zb), p(ts[1], zb), "ESTRUCTURA")
    lam.linea(p(ts[0], zb), p(ts[1], zr[1] - 40), "ESTRUCTURA")
    m0, m1 = p(0, zm0), p(PROY_MOD, zm0 + DESNIVEL)
    grosor = 35 * k
    lam.polilinea([m0, m1, (m1[0], m1[1] + grosor), (m0[0], m0[1] + grosor)], "MODULO",
                  cerrada=True, relleno="#3d6aa8")  # fmt: skip
    # Cotas: largo e inclinación del módulo, rieles, alturas y proyección
    _cota(lam, (m0[0], m0[1] + grosor), (m1[0], m1[1] + grosor), f"{LARGO_MOD:.0f}", off=6)
    r0 = (
        m0[0] + (m1[0] - m0[0]) * RIEL_S[0] / LARGO_MOD,
        m0[1] + (m1[1] - m0[1]) * RIEL_S[0] / LARGO_MOD,
    )
    r1 = (
        m0[0] + (m1[0] - m0[0]) * RIEL_S[1] / LARGO_MOD,
        m0[1] + (m1[1] - m0[1]) * RIEL_S[1] / LARGO_MOD,
    )
    _cota(lam, (m0[0], m0[1] + grosor), (r0[0], r0[1] + grosor), "542", off=2.5, h=1.2)
    _cota(lam, (r0[0], r0[1] + grosor), (r1[0], r1[1] + grosor), "1244", off=2.5, h=1.2)
    _cota(lam, (r1[0], r1[1] + grosor), (m1[0], m1[1] + grosor), "542", off=2.5, h=1.2)
    _cota(lam, p(0, -60), p(PROY_MOD, -60), f"{PROY_MOD:.0f} (proyección en planta)", off=-4)
    _cota(lam, p(ts[0], -60), p(ts[1], -60), f"{ts[1] - ts[0]:.0f} entre bloques", off=-9,
          h=1.2)  # fmt: skip
    _cota(lam, p(ts[1] + 120, zb), p(ts[1] + 120, zr[1]), f"{H_SOPORTE:.0f}", off=-3, h=1.3)
    _cota(lam, p(ts[0] - 120, zb), p(ts[0] - 120, zr[0]), f"{zr[0] - zb:.0f}*", off=3, h=1.2)
    _cota(lam, p(PROY_MOD + 250, zm0), p(PROY_MOD + 250, zm0 + DESNIVEL),
          f"{DESNIVEL:.0f}", off=-3, h=1.3)  # fmt: skip
    lam.linea(p(-150, zm0), p(PROY_MOD + 330, zm0), "COTA", trazo="discontinuo")
    lam.linea(m1, p(PROY_MOD + 330, zm0 + DESNIVEL), "COTA", trazo="discontinuo")
    # Ángulo
    lam.linea(m0, (m0[0] + 20, m0[1]), "COTA")
    _arco(lam, m0, 16, 0, 10)
    lam.texto((m0[0] + 17, m0[1] - 2.6), "10°", 1.8, "COTA", negrita=True)
    # Rótulos
    lam.texto((m1[0] - 30, m1[1] + 9.5), "MÓDULO FV", 1.2, "NOTA")
    lam.texto((p(ts[1], 0)[0] + 13, p(0, 0)[1] + 2.0), "BLOQUE DE CONCRETO (esquemático)", 1.1,
              "NOTA")  # fmt: skip
    lam.texto((p(-500, 0)[0], p(0, -60)[1] - 2.4), "CUBIERTA", 1.1, "NOTA")
    lam.texto((x + 2, y - 8), "Cotas en mm. * Altura del soporte delantero calculada con 10° y los "
              "rieles a 542 mm: confirmar con el proveedor.", 1.1, "NOTA")  # fmt: skip
    nota = (
        f"Filas seguidas cada {paso:.0f} mm (eje a eje); bloques bajo cada riel."
        if paso
        else f"Con más de una fila, distancia entre filas {PASO_FILAS:.0f} mm "
        "(sin sombras); en una sola hilera el bloque trasero va bajo el borde alto."
    )
    lam.texto((x + 2, y - 10.6), nota, 1.1, "NOTA")


def detalle_ruta3d(lam, area, g, mods, cual: str) -> None:
    """Ruta DC o AC de Primavera ampliada en 3D (tramos y curvas)."""
    R = rutas3d(g, mods)

    def escena(lam_, P, prof, f):
        _escena3d(lam_, P, prof, g, mods, {**R, "f": f})

    VISTA["desde"] = vista_casa()

    def vista(area_, pts):
        return _vista(area_, pts, desde=VISTA["desde"])

    notas = NOTAS_RUTA["ac_canaleta"] if cual == "ac" and es_fachada() else NOTAS_RUTA[cual]
    detalle_ruta(lam, area, R[cual], R["desc_" + cual], cual, vista, escena, notas)
    VISTA["desde"] = "NE"


NOTAS_RUTA = {
    "dc": [
        "C1 a C{nc}: {nc} curvas de 90° hechas con la coraza",
        'americana de 1" (radio amplio, sin aplastarla).',
        "Caja de paso 10x10 cm IP66 a la salida del arreglo.",
        "Soportes / abrazaderas cada 1,5 m y a 30 cm de",
        "cada curva. Coraza siempre adosada (no en el aire).",
        "Cruce del pretil con pasamuro sellado.",
    ],
    "ac": [
        'C1 a C{nc}: {nc} curvas IMC 2" de 90° (fabricadas).',
        'Uniones IMC 2" cada 3 m; abrazaderas cada 1,5 m',
        "y a 30 cm de cada curva y de cada caja.",
        "Pase en cubierta del patio con sello impermeable.",
        "Tubo siempre adosado a muros y fachada (no en el aire).",
    ],
    "ac_canaleta": [  # Prado Verde 174 (usuario): canaleta bien presentada
        "C1 a C{nc}: {nc} ángulos de 90° de canaleta (accesorios).",
        "Canaleta metálica con división, tapa y uniones del",
        "fabricante; fijación cada 1 m, nivelada y a escuadra.",
        "Pasamuro sellado a 2,45 m; sigue por el interior.",
        "Canaleta siempre adosada al muro (no en el aire).",
    ],
}


def detalle_ruta(lam, area, pts, desc, cual, vista_fn, escena_fn, notas, extra=(),
                 obra=None) -> None:  # fmt: skip
    """Ruta ampliada en 3D: tramos numerados con su longitud, curvas marcadas y tabla.

    vista_fn(area, puntos) → (P, prof, k); escena_fn(lam, P, prof, f) dibuja la vivienda.
    `extra`: filas adicionales de la tabla (rótulo, recorrido, m), p. ej. tubería existente.
    """
    x0, y0, w, h = area
    largos = _largos(pts)
    ancho_tabla = 74
    vista = (x0 + 1, y0 + 1, w - ancho_tabla - 3, h - 2)
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    zs = [q[2] for q in pts]
    mg = 700
    marco = [(x, y, z) for x in (min(xs) - mg, max(xs) + mg) for y in (min(ys) - mg, max(ys) + mg)
             for z in (min(zs) - 300, max(zs) + 300)]  # fmt: skip
    P, prof, k = vista_fn(vista, marco)
    escena_fn(_Recorte(lam, vista), P, prof, min(2.6, max(1.2, k * 60)))  # tubo más grueso
    lam.rect(*vista, "CAJETIN")
    color = "DC" if cual == "dc" else "AC"
    # Tramos: etiqueta T# junto a la mitad de cada tramo
    pp = [P(*q) for q in pts]
    ocupados = list(pp)  # vértices, para las etiquetas de curvas
    cajas: list[tuple[float, float, float, float]] = []  # globos ya puestos
    for i, (a, b) in enumerate(zip(pp[:-1], pp[1:], strict=True), 1):
        if math.dist(a, b) < 2:
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        nx, ny = -dy / ln, dx / ln

        def libre(q, vx0=vista[0], vy0=vista[1], vw=vista[2], vh=vista[3]):
            caja = (q[0] - 2.8, q[1] - 2.8, q[0] + 2.8, q[1] + 2.8)  # globo
            if caja[0] < vx0 + 1 or caja[2] > vx0 + vw - 1 or caja[1] < vy0 + 1:
                return False
            if caja[3] > vy0 + vh - 1:
                return False
            if any(c[0] < caja[2] and caja[0] < c[2] and c[1] < caja[3] and caja[1] < c[3]
                   for c in cajas):  # fmt: skip
                return False
            from shapely.geometry import LineString
            from shapely.geometry import Point as _Pt

            return LineString(pp).distance(_Pt(q)) > 3.6

        q = None
        for off in (6.0, 9.0, 12.0, 16.0, 20.0, 25.0, 30.0):
            for t in (0.5, 0.3, 0.7, 0.15, 0.85):
                for sg in (1, -1):
                    c = (a[0] + dx * t + sg * nx * off, a[1] + dy * t + sg * ny * off)
                    if libre(c):
                        q, mx, my = c, a[0] + dx * t, a[1] + dy * t
                        break
                if q:
                    break
            if q:
                break
        if q is None:
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            q = (mx + nx * 6, my + ny * 6)
        cajas.append((q[0] - 2.8, q[1] - 2.8, q[0] + 2.8, q[1] + 2.8))
        lam.linea((mx, my), q, color)
        lam.circulo(q, 2.1, color, relleno="#ffffff")
        lam.texto(q, f"T{i}", 1.3, color, "centro", negrita=True)
    # Curvas: C# en cada cambio de dirección
    puestas = []
    for j, c in enumerate(pp[1:-1], 1):
        lam.circulo(c, 0.9, color, relleno="#ffd54f")
        cand = [(c[0] - 1.6, c[1] - 2.6), (c[0] + 1.8, c[1] - 2.6), (c[0] - 1.8, c[1] + 1.6),
                (c[0] + 1.8, c[1] + 1.6)]  # fmt: skip
        centros = [((c_[0] + c_[2]) / 2, (c_[1] + c_[3]) / 2) for c_ in cajas]
        pos = max(cand, key=lambda q: min([math.dist(q, o) for o in ocupados + puestas + centros]
                                          or [99]))  # fmt: skip
        puestas.append(pos)
        lam.texto(pos, f"C{j}", 1.15, "TEXTO", "centro", negrita=True)
    # Tabla de tramos
    tx, ty = x0 + w - ancho_tabla, y0 + h
    cols = [("TRAMO", 10), ("RECORRIDO", 52), ("m", 12)]
    fila = 3.8
    xx = tx
    for t, cw in cols:
        lam.rect(xx, ty - fila, cw, fila, "CAJETIN", relleno="#d9d9d9")
        lam.texto((xx + cw / 2, ty - fila / 2), t, 1.2, "TEXTO", "centro", negrita=True)
        xx += cw
    yy = ty - fila
    for i, (dsc, lg) in enumerate(zip(desc, largos, strict=True), 1):
        xx = tx
        for (_t, cw), val in zip(cols, (f"T{i}", dsc, f"{lg:.2f}".replace(".", ",")), strict=True):
            lam.rect(xx, yy - fila, cw, fila, "CAJETIN")
            centro = cw < 20
            lam.texto((xx + (cw / 2 if centro else 0.8), yy - fila / 2), val, 1.05, "TEXTO",
                      "centro" if centro else "izq_medio")  # fmt: skip
            xx += cw
        yy -= fila
    for rot_, dsc, lg in extra:
        xx = tx
        for (_t, cw), val in zip(cols, (rot_, dsc, f"{lg:.2f}".replace(".", ",")), strict=True):
            lam.rect(xx, yy - fila, cw, fila, "CAJETIN", trazo="discontinuo")
            centro = cw < 20
            lam.texto((xx + (cw / 2 if centro else 0.8), yy - fila / 2), val, 1.05, "TEXTO",
                      "centro" if centro else "izq_medio")  # fmt: skip
            xx += cw
        yy -= fila
    total = sum(largos) + sum(e[2] for e in extra)
    lam.rect(tx, yy - fila, sum(c[1] for c in cols), fila, "CAJETIN", relleno="#f4f4f4")
    lam.texto((tx + 0.8, yy - fila / 2), (f"TOTAL TRAZADO {total:.2f} m" if obra else
              f"TOTAL {total:.2f} m").replace(".", ","), 1.2, "TEXTO", "izq_medio",
              negrita=True)  # fmt: skip
    if obra:  # longitud lineal medida en obra (usuario): la que va a materiales
        yy -= fila
        lam.rect(tx, yy - fila, sum(c[1] for c in cols), fila, "CAJETIN", relleno="#fff2cc")
        lam.texto((tx + 0.8, yy - fila / 2), f"LINEAL DE OBRA {obra:g} m (materiales)".replace(
                  ".", ","), 1.2, "TEXTO", "izq_medio", negrita=True)  # fmt: skip
    yy -= fila + 1.5
    nc = len(pts) - 2
    lineas = [t.format(nc=nc) for t in notas]
    for ln_ in lineas:
        lam.texto((tx, yy), ln_, 1.1, "TEXTO", "izq_medio")
        yy -= 2.7


def _suavizar(pts, radio=220.0, muestras=7):
    """Polilínea 3D con las esquinas reemplazadas por curvas (Bézier cuadrática ≈ arco)."""
    import numpy as np

    pts = [np.array(q, float) for q in pts]
    pts = [q for i, q in enumerate(pts) if i == 0 or np.linalg.norm(q - pts[i - 1]) > 1]
    out = [pts[0]]
    for a, b, c in zip(pts[:-2], pts[1:-1], pts[2:], strict=True):
        d1, d2 = b - a, c - b
        l1, l2 = np.linalg.norm(d1), np.linalg.norm(d2)
        if l1 < 1 or l2 < 1:
            continue
        r = min(radio, 0.45 * l1, 0.45 * l2)
        p0, p2 = b - d1 / l1 * r, b + d2 / l2 * r
        for t in np.linspace(0, 1, muestras):
            out.append((1 - t) ** 2 * p0 + 2 * (1 - t) * t * b + t**2 * p2)
    out.append(pts[-1])
    return [tuple(q) for q in out]


def tubo3d(lam, P, pts3d, diam, color, capa, abrazadera_mm=1000.0) -> None:
    """Tubería en el isométrico: curvas suaves, cuerpo con contorno, brillo y abrazaderas."""
    import numpy as np
    from shapely.geometry import LineString

    suave = _suavizar(pts3d)
    pts = [P(*q) for q in suave]
    ls = LineString(pts)
    cuerpo = ls.buffer(diam / 2, cap_style=2, join_style=1, quad_segs=8)
    lam.polilinea(list(cuerpo.exterior.coords), capa, cerrada=True, relleno=color)
    lam.polilinea([(x, y + diam * 0.18) for x, y in pts], "BRILLO")
    # Abrazaderas sobre los tramos rectos (cada ~1 m en 3D)
    for a, b in zip(pts3d[:-1], pts3d[1:], strict=True):
        a_, b_ = np.array(a, float), np.array(b, float)
        largo = np.linalg.norm(b_ - a_)
        for t in np.arange(abrazadera_mm, largo - 300, abrazadera_mm):
            q = a_ + (b_ - a_) * t / largo
            c, e = P(*q), P(*(q + (b_ - a_) / largo * 10))
            dx, dy = e[0] - c[0], e[1] - c[1]
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n * diam * 0.75, dx / n * diam * 0.75
            lam.linea((c[0] - nx, c[1] - ny), (c[0] + nx, c[1] + ny), "SOMBRA")


def caja3d(lam, P, caja, color, capa) -> None:
    """Caja (x0, x1, y0, y1, z0, z1) con sus tres caras visibles sombreadas."""
    x0, x1, y0, y1, z0, z1 = caja

    def tono(hexa, f):
        r, g_, b = (int(hexa[i : i + 2], 16) for i in (1, 3, 5))
        return "#{:02x}{:02x}{:02x}".format(*(min(255, int(v * f)) for v in (r, g_, b)))

    yc = y0 if VISTA["desde"] in ("SE", "SO") else y1  # cara hacia el observador (sur o norte)
    xc = x0 if VISTA["desde"] in ("NO", "SO") else x1  # (oeste o este)
    caras = [
        ([(xc, y0, z0), (xc, y1, z0), (xc, y1, z1), (xc, y0, z1)], 0.85),  # cara ±x
        ([(x0, yc, z0), (x1, yc, z0), (x1, yc, z1), (x0, yc, z1)], 0.95),  # cara ±y
        ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], 1.08),  # tapa
    ]
    for pts, f in caras:
        lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=tono(color, f))


# ------------------------------------------------------------------------------- detalles
def detalle_estructura(lam, x, y, n_mod: int) -> None:
    """Estructura lastrada (detalle del usuario): cortes lateral, trasero y frontal."""
    k = 1 / 40
    # Corte lateral (10°, bloques de concreto, 3665)
    t = math.radians(10)
    x0, y0 = x + 4, y + 8
    a = (x0 + 18, y0 + 6)
    b = (a[0] + 2278 * math.cos(t) * k, a[1] + 2278 * math.sin(t) * k)
    lam.linea(a, b, "MODULO")
    lam.linea((a[0], a[1] - 0.6), (b[0], b[1] - 0.6), "MODULO")
    for bx in (x0 + 15, x0 + 15 + 3665 * k - 6):
        lam.rect(bx, y0, 7, 4, "CUBIERTA", relleno="#cfcfcf")
    lam.linea(a, (a[0], y0 + 4), "ESTRUCTURA")
    lam.linea(b, (b[0], y0 + 4), "ESTRUCTURA")
    lam.linea((x0 + 10, y0), (x0 + 15 + 3665 * k + 6, y0), "CUBIERTA")
    lam.linea((x0 + 15, y0 - 4), (x0 + 15 + 3665 * k + 1, y0 - 4), "COTA")
    lam.texto((x0 + 15 + 3665 * k / 2, y0 - 3.3), "3665 (entre filas)", 1.3, "COTA", "centro")
    lam.texto(
        ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 2.5), "2278", 1.5, "COTA", "centro", rotacion=10
    )
    lam.texto((a[0] + 8, a[1] + 0.2), "10°", 1.5, "COTA")
    lam.texto((x0 + 12, y0 - 8), "Corte lateral", 1.9, "TEXTO", negrita=True)
    lam.texto((x0 + 47, y0 + 2), "BLOQUE DE CONCRETO", 1.1, "NOTA")
    lam.texto((b[0] - 6, b[1] + 3), "MÓDULO FV", 1.1, "NOTA")
    # Corte trasero (2278 de ancho, rieles a 1244, 542 a cada lado, 412 de alto)
    x1 = x + 80
    lam.rect(x1, y0 + 412 * k, 2278 * k, 1.0, "MODULO", relleno="#b4e8b0")
    for xr in (542, 542 + 1244):
        lam.linea((x1 + xr * k, y0), (x1 + xr * k, y0 + 412 * k), "ESTRUCTURA")
        lam.rect(x1 + xr * k - 1.5, y0 - 1, 3, 1, "CUBIERTA", relleno="#cfcfcf")
    lam.linea((x1, y0 + 412 * k + 4), (x1 + 2278 * k, y0 + 412 * k + 4), "COTA")
    lam.texto((x1 + 2278 * k / 2, y0 + 412 * k + 5), "2278", 1.5, "COTA", "centro")
    for xa, xb, t_ in ((0, 542, "542"), (542, 1786, "1244"), (1786, 2278, "542")):
        lam.texto((x1 + (xa + xb) / 2 * k, y0 - 3.5), t_, 1.3, "COTA", "centro")
    lam.texto((x1 + 2278 * k + 2, y0 + 4), "412", 1.3, "COTA")
    lam.texto((x1 + 10, y0 - 8), "Corte trasero", 1.9, "TEXTO", negrita=True)
    # Corte frontal: n módulos de 1134 con 5 mm de separación
    x2 = x + 150
    largo = n_mod * 1134 + (n_mod - 1) * 5
    kk = min(1 / 70, 95 / largo)
    for i in range(n_mod):
        lam.rect(x2 + i * 1139 * kk, y0, 1134 * kk, 2278 * kk, "MODULO", relleno="#b4e8b0")
    lam.rect(x2 - 2, y0 - 1.2, largo * kk + 4, 1.2, "CUBIERTA", relleno="#cfcfcf")
    lam.linea((x2, y0 + 2278 * kk + 3), (x2 + largo * kk, y0 + 2278 * kk + 3), "COTA")
    lam.texto((x2 + largo * kk / 2, y0 + 2278 * kk + 4), f"{largo:.0f}", 1.5, "COTA", "centro")
    lam.texto((x2 - 3, y0 + 2278 * kk / 2), "2278", 1.5, "COTA", "centro", rotacion=90)
    lam.texto((x2 + 10, y0 - 8), "Corte frontal", 1.9, "TEXTO", negrita=True)


def detalle_equipos_balcon(lam, x, y, d, g, n_esc=40) -> None:
    """Alzado del balcón (ESC 1:n) con las mismas posiciones del 3D: muro del fondo (inversor y
    baterías) y muro lateral desplegado (tablero FV); DC por la esquina y AC sobre los equipos."""
    k = 1 / n_esc
    f = marco_balcon(g)
    eq = equipos_balcon(g)
    xi, sx, by0 = f["xi"], f["sx"], f["by0"]
    zp = Z_PISO
    A = abs(f["x_f"] - xi)  # esquina -> borde de la fachada
    B = eq["tablero"][3] - by0 + 250  # muro lateral dibujado
    H = Z_CUB - zp
    Wt = (A + B) * k

    def a_(xx):  # distancia desde la esquina a lo largo del muro del fondo
        return sx * (xx - xi)

    def pf(a, z):  # punto en el muro del fondo
        u = A - a
        return (x + (u if sx > 0 else A + B - u) * k, y + z * k)

    def pl(b, z):  # punto en el muro lateral (desplegado)
        u = A + b
        return (x + (u if sx > 0 else A + B - u) * k, y + z * k)

    # Muros, piso y esquina (pliegue)
    q0, q1 = pf(A, 0), pf(0, H)
    lam.rect(min(q0[0], q1[0]), y, A * k, H * k, "CUBIERTA", relleno="#fbf6ee")
    q0, q1 = pl(0, 0), pl(B, H)
    lam.rect(min(q0[0], q1[0]), y, B * k, H * k, "CUBIERTA", relleno="#f3ede2")
    lam.rect(x - 1.5, y - 1.5, Wt + 3, 1.5, "CUBIERTA", relleno="#bdbdbd")  # piso del balcón
    c0 = pf(0, 0)
    lam.linea(c0, (c0[0], y + H * k), "NOTA", "discontinuo")
    lam.texto(pf(A / 2, H - 150), "MURO DEL FONDO", 1.2, "NOTA", "centro")
    lam.texto(pl(B / 2, H - 150), "MURO LATERAL", 1.2, "NOTA", "centro")
    lam.texto(pf(A / 2, -330), "Piso del balcón (2° piso)", 1.0, "NOTA", "centro")
    xfac = pf(A, 0)[0]
    lam.texto((xfac, y + H * k + 1.2), "fachada (patio)", 1.0, "NOTA", "centro")

    def caja(r0, r1, z0, z1, en_fondo=True):
        p = pf if en_fondo else pl
        u0, u1 = p(r0, z0), p(r1, z1)
        xa, xb = sorted((u0[0], u1[0]))
        return xa, u0[1], xb - xa, u1[1] - u0[1]

    b = d["bat"]
    tw = cajas_torres(eq["baterias"], b, d.get("familia", ""), sx > 0)
    av = [a_(v) for cj, _n in tw for v in cj[:2]]
    bz1 = max(cj[5] for cj, _n in tw) - zp
    xa, ya, wa, ha = caja(min(av), max(av), 0, bz1)
    torres_papel(lam, xa, ya + 2.2, wa, ha - 2.2, b)
    iv = eq["inversor"]
    xa, ya, wa, ha = caja(a_(iv[0]), a_(iv[1]), iv[4] - zp, iv[5] - zp)
    lam.rect(xa, ya, wa, ha, "AC", relleno="#e9eef3")
    lam.texto((xa + wa / 2, ya + ha * 0.62), "INV.", 1.3, "TEXTO", "centro", negrita=True)
    t_, h_ = ajustar(d["inversor_modelo"], wa - 0.8, 0.9, 0.55)
    lam.texto((xa + wa / 2, ya + ha * 0.3), t_, h_, "TEXTO", "centro")
    tb = eq["tablero"]
    xa, ya, wa, ha = caja(tb[2] - by0, tb[3] - by0, tb[4] - zp, tb[5] - zp, False)
    lam.rect(xa, ya, wa, ha, "EQUIPO", relleno="#e6e6e6")
    lam.texto((xa + wa / 2, ya + ha * 0.6), "SG" if es_huawei(d) else "T.FV", 1.3, "TEXTO",
              "centro", negrita=True)  # fmt: skip
    # Tuberías: las mismas cotas de la ruta 3D
    zb = Z_AC_B - zp
    ai = a_((iv[0] + iv[1]) / 2)
    tubo(lam, [pf(40, H), pf(40, 1950), pf(ai - 100, 1950), pf(ai - 100, iv[5] - zp)], 1.1,
         "DC", "#f6c9c4", abrazaderas=7)  # fmt: skip
    bt = (tb[2] + tb[3]) / 2 - by0
    at_ = a_((tb[0] + tb[1]) / 2)
    tubo(lam, [pl(bt, tb[5] - zp), pl(bt, zb), pl(0, zb)], 1.5, "AC", "#cfe0f5", abrazaderas=6)
    tubo(lam, [pf(min(at_, 0), zb), pf(A, zb), pf(A, -250)], 1.5, "AC", "#cfe0f5",
         abrazaderas=7, uniones=16)  # fmt: skip
    tubo(lam, [pf(ai + 100, iv[5] - zp), pf(ai + 100, zb)], 1.2, "AC", "#cfe0f5")
    caja_paso(lam, pf(ai + 100, zb), 2.0)
    if bz1 + 80 < iv[4] - zp:  # baterías e inversor: coraza de potencia y de comunicaciones
        bc = min(av) + 120 if min(av) > ai else ai  # borde de la torre más cercana
        for da, dz, w_, capa, col in ((-60, 160, 0.9, "DC", "#f6c9c4"),
                                      (60, 260, 0.7, "COMUNIC", "#c7eef2")):  # fmt: skip
            zz = bz1 + dz
            pts = [pf(ai + da, iv[4] - zp), pf(ai + da, zz), pf(bc + da + 60, zz),
                   pf(bc + da + 60, bz1)] if bc != ai else [pf(ai + da, iv[4] - zp),
                                                            pf(ai + da, bz1)]  # fmt: skip
            tubo(lam, pts, w_, capa, col)
    # Rótulos a los lados (la fachada a un lado, el muro lateral al otro)
    izq = sx > 0  # fachada a la izquierda del dibujo
    xf_ = x - 3 if izq else x + Wt + 3
    xl_ = x + Wt + 3 if izq else x - 3
    al_f, al_l = ("der", "izq") if izq else ("izq", "der")
    _caja_texto(lam, (xl_, y + H * k), ['DC: coraza 1" desde la cubierta,', "baja por la esquina",
                "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05, alinear=al_l)  # fmt: skip
    _guia(lam, pf(40, H - 300), (xl_, y + H * k - 2))
    _caja_texto(lam, (xl_, y + zb * k - 6), ['AC: IMC 2" sobre los equipos', *texto_alim_ac(d)[:3]],
                h=1.05, alinear=al_l)  # fmt: skip
    _guia(lam, pl(B * 0.7, zb), (xl_, y + zb * k - 8))
    _caja_texto(lam, (xf_, y + zb * k + 4), ["Baja por la fachada, pase en la",
                "cubierta del patio y pasamuro", "hasta el P.C. (detalle 3)"], h=1.05,
                alinear=al_f)  # fmt: skip
    _guia(lam, pf(A, zb - 500), (xf_, y + zb * k + 2))
    _caja_texto(lam, (xf_, y + 30), ["Caja de paso 10x10 cm IP66", "(salida AC del inversor)"],
                h=1.05, alinear=al_f)  # fmt: skip
    _guia(lam, pf(ai + 100, zb), (xf_, y + 28))
    _caja_texto(lam, (xf_, y + 14), ['Coraza 1" cable de baterías', 'Coraza ¾" comunicaciones'],
                h=1.05, alinear=al_f)  # fmt: skip
    bc_ = min(av) + 120 if min(av) > ai else ai
    _guia(lam, pf((ai - 60 + bc_) / 2, bz1 + 160) if bc_ != ai else pf(ai - 60, bz1 + 100),
          (xf_, y + 12))  # fmt: skip


def detalle_equipos_patio(lam, x, y, d, g) -> None:
    """Alzado de la pared del fondo del patio (nivel 1) con los equipos, ESC 1:50."""
    k = 1 / 50
    eq = equipos_patio(g)
    xs = [v[0] for v in eq.values()] + [v[1] for v in eq.values()]
    xa, xb = min(xs) - 400, max(xs) + 400
    zt = 2600.0

    def px(xm, zm):
        return (x + (xb - xm) * k, y + zm * k)  # vista desde el patio: la casa a la izquierda

    w = (xb - xa) * k
    lam.rect(x, y, w, zt * k, "CUBIERTA", relleno="#f7f7f7")
    lam.rect(x - 2, y - 1.2, w + 4, 1.2, "CUBIERTA", relleno="#e8dcc6")
    lam.rect(x - 4, y - 1.2, 4, zt * k + 12, "CUBIERTA", relleno="#efece5")  # fachada de la casa
    lam.texto((x + 1, y - 3.4), "Piso del patio (nivel 1)", 1.1, "NOTA")
    lam.texto((x + w / 2, y + zt * k + 3), "PARED DEL FONDO DEL PATIO (NIVEL 1)", 1.4, "NOTA",
              "centro")  # fmt: skip
    lam.texto((x - 5, y + zt * k + 8), "casa", 1.0, "NOTA", "der")
    nombres = {
        "tablero": ("SG", "SmartGuard"),
        "auto": ("AT", "120/240 V"),
        "inversor": ("INV.", d["inversor_modelo"]),
        "baterias": ("BAT.", f"{d['bat']['n']} mód."),
    }
    colores = {"tablero": "#e6e6e6", "auto": "#fff2cc", "inversor": "#e9eef3",
               "baterias": "#f6e0f6"}  # fmt: skip
    for kk, (x0, x1, _y0, _y1, z0, z1) in eq.items():
        q0, q1 = px(x1, z0), px(x0, z1)
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "EQUIPO", relleno=colores[kk])
        t1, t2 = nombres[kk]
        lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2 + 0.8), t1, 1.1, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
        lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2 - 1.4), t2, 0.8, "TEXTO", "centro")
    inv, tab, au, bat = eq["inversor"], eq["tablero"], eq["auto"], eq["baterias"]
    xi, xt = (inv[0] + inv[1]) / 2, (tab[0] + tab[1]) / 2
    x_c = max(xs) + 240  # esquina con la casa
    tubo(lam, [px(x_c, zt), px(x_c, 2000), px(xi, 2000), px(xi, inv[5])], 1.1, "DC", "#f6c9c4",
         abrazaderas=7)  # fmt: skip
    tubo(lam, [px(xt, tab[5]), px(xt, 2500), px(x_c + 150, 2500)], 1.5, "AC", "#cfe0f5",
         abrazaderas=7)  # fmt: skip
    tubo(lam, [px(inv[1], 1300), px(au[0], 1300)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(au[1], 1200), px(tab[0], 1200)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(bat[1] - 150, bat[5]), px(bat[1] - 150, 1000), px(inv[0], 1000)], 1.0, "DC",
         "#f6c9c4")  # fmt: skip
    _caja_texto(lam, (x + w + 3, y + zt * k), ['DC: coraza 1" baja por la fachada',
                "desde la cubierta"], h=1.1)  # fmt: skip
    _caja_texto(lam, (x + w + 3, y + zt * k - 8), ['AC: IMC 2" hacia la fachada y el',
                "tablero de la cocina", *texto_alim_ac(d)[:3]], h=1.05)  # fmt: skip
    _caja_texto(lam, (x + w + 3, y + 10), ["Autotransformador IP21: bajo alero",
                "o en gabinete IP (intemperie)"], capa="ROJO", h=1.05)  # fmt: skip


def detalle_corte_ventana_losa1(lam, x, y, d, g) -> None:
    """Corte por el muro de la ventana (Prado Verde 110): SmartGuard sobre la losa del 1° piso, la
    AC cruza la ventana al interior, autotransformador y medidor en la cara interior y baja por la
    losa al tablero de la cocina (P.C.). Equipos interiores en proyección (discontinuo)."""
    k = 1 / 50
    eq = equipos_losa1(g)
    zp = Z_PISO
    z0, z1 = 1000.0, zp + 2400
    e_m = 150.0
    dmin, dmax = -1250.0, 1250.0  # d > 0: losa (exterior); d < 0: interior

    def px(dd, zz):
        return (x + (dd - dmin) * k, y + (zz - z0) * k)

    def rect(d0, d1, za, zb, capa, col, trazo="continuo"):
        q0, q1 = px(min(d0, d1), za), px(max(d0, d1), zb)
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], capa, relleno=col, trazo=trazo)
        return q0, q1

    ven = eq["ventana"]
    rect(0, -e_m, z0, zp - 150, "CUBIERTA", "#d9d4cb")  # muro del 1° piso
    rect(0, -e_m, zp, ven[4], "CUBIERTA", "#d9d4cb")  # muro del volumen alto (antepecho)
    rect(0, -e_m, ven[5], z1, "CUBIERTA", "#d9d4cb")  # dintel
    rect(-30, -120, ven[4], ven[5], "NOTA", "#cfe3f3")  # ventana
    rect(dmax, dmin, zp - 150, zp, "CUBIERTA", "#bdbdbd")  # losa del 1° piso / entrepiso
    lam.texto(px(150, zp + 120), "LOSA 1° PISO (EQUIPOS)", 1.0, "NOTA")
    lam.texto(px(dmin + 60, zp + 2200), "INTERIOR (2° PISO)", 1.0, "NOTA")
    lam.texto(px(dmin + 60, z0 + 120), "COCINA (1° PISO)", 1.0, "NOTA")
    lam.texto(px(60, ven[5] - 150), "ventana", 0.8, "NOTA")
    tab, au, med, pc = eq["tablero"], eq["auto"], eq["medidor"], eq["pc"]
    q0, q1 = rect(0, 150, tab[4], tab[5], "EQUIPO", "#e6e6e6")
    lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2), "SG", 0.9, "TEXTO", "centro",
              negrita=True)  # fmt: skip
    for kk, caja, t1 in (("auto", au, "AT"), ("medidor", med, "M"), ("pc", pc, "P.C.")):
        q0, q1 = rect(-e_m, -e_m - 110, caja[4], caja[5], "EQUIPO",
                      "#fff2cc" if kk == "auto" else "#ffffff", "discontinuo")  # fmt: skip
        lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2), t1, 0.8, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
    za = zp + 2000
    xi = -e_m - 90
    tubo(lam, [px(90, tab[5]), px(90, za), px(xi, za), px(xi, au[5])], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(xi, au[4]), px(xi, med[5])], 1.0, "AC", "#cfe0f5")
    tubo(lam, [px(xi, med[4]), px(xi, pc[5])], 1.2, "AC", "#cfe0f5")
    pm = px(-75, za)
    lam.rect(pm[0] - 1.0, pm[1] - 1.0, 2.0, 2.0, "ROJO", relleno="#ffffff")
    xr, xl = x + (dmax - dmin) * k + 3, x - 3
    _caja_texto(lam, (xr, y + (za - z0) * k + 3), ['AC: IMC 2" sube del SmartGuard y',
                "cruza por la ventana (pase sellado)"], h=0.95)  # fmt: skip
    _guia(lam, pm, (xr, y + (za - z0) * k))
    _caja_texto(lam, (xr, y + (tab[4] - z0) * k), ["SmartGuard-63A-S0 sobre la losa,",
                "junto a la ventana"], h=0.95)  # fmt: skip
    _caja_texto(lam, (xl, y + (au[5] - z0) * k + 2), ["Autotransformador Victron 120/240 V",
                "50 A y medidor DTSY23S en la cara", "interior (en proyección)"], h=0.95,
                alinear="der")  # fmt: skip
    _guia(lam, px(-e_m - 55, au[4] + 100), (xl, y + (au[5] - z0) * k - 1))
    _caja_texto(lam, (xl, y + (pc[4] - z0) * k + 4), ["Baja por el entrepiso al tablero",
                "de la cocina (P.C.)", *texto_alim_ac(d)[:1]], h=0.95, alinear="der")  # fmt: skip
    _guia(lam, px(xi, zp - 75), (xl, y + (pc[4] - z0) * k + 1))


def detalle_equipos_losa1(lam, x, y, d, g) -> None:
    """Alzado del muro de equipos sobre la losa del 1° piso, ventana de la esquina,
    autotransformador y medidor al otro lado y tablero de la cocina debajo (ESC 1:75)."""
    k = 1 / 75
    eq = equipos_losa1(g)
    _bx0, by0, _bx1, by1 = _local(g["balcon"]).bounds
    zp = Z_PISO
    ya, yb = by0 - 200, by1 + 200

    def px(ym, zm):
        return (x + (ym - ya) * k, y + zm * k)

    w = (yb - ya) * k
    lam.rect(*px(ya, zp), w, 2600 * k, "CUBIERTA", relleno="#f7f7f7")
    lam.rect(*px(ya, zp - 150), w, 150 * k, "CUBIERTA", relleno="#bdbdbd")  # losa del 1° piso
    lam.rect(*px(ya, 0), w, (zp - 150) * k, "CUBIERTA", relleno="#fbf6ee")
    lam.rect(x - 2, y - 1.2, w + 4, 1.2, "CUBIERTA", relleno="#bdbdbd")
    t_, h_ = ajustar("MURO DE EQUIPOS · LOSA DEL 1° PISO", w - 1.5, 1.2, 0.8)
    lam.texto(px(ya + 80, zp + 2450), t_, h_, "NOTA")
    lam.texto(px(ya + 80, zp - 450), "NIVEL INFERIOR · COCINA", 1.2, "NOTA")
    nombres = {"baterias": ("BAT.", f"{d['bat']['n']} mód."), "inversor": ("INV.", ""),
               "tablero": ("SG", "SmartGuard"), "ventana": ("", "ventana"),
               "auto": ("AT", "interior"), "medidor": ("M", "interior"),
               "pc": ("T. COCINA", "P.C.")}  # fmt: skip
    colores = {
        "baterias": "#f6e0f6",
        "inversor": "#e9eef3",
        "tablero": "#e6e6e6",
        "ventana": "#cfe3f3",
        "auto": "#fff2cc",
        "medidor": "#ffffff",
        "pc": "#ffffff",
    }
    for kk, (t1, t2) in nombres.items():
        _x0, _x1, y0_, y1_, z0, z1 = eq[kk]
        q0, q1 = px(y0_, z0), px(y1_, z1)
        capa = "NOTA" if kk == "ventana" else "EQUIPO"
        trazo = "discontinuo" if kk in ("auto", "medidor") else "continuo"
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], capa, relleno=colores[kk],
                 trazo=trazo)  # fmt: skip
        cx, cy = (q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2
        wq = abs(q1[0] - q0[0]) - 0.6
        if t1:
            t_, h_ = ajustar(t1, wq, 1.0, 0.5, True)
            lam.texto((cx, cy + 0.8), t_, h_, "TEXTO", "centro", negrita=True)
        if t2:
            t_, h_ = ajustar(t2, wq, 0.8, 0.5)
            lam.texto((cx, cy - 1.3), t_, h_, "TEXTO", "centro")
    R = rutas3d(g, g["_modulos"])
    xw, sg = eq["_xw"][0], eq["_xw"][1]
    dc = [px(q[1], q[2]) for q in R["dc"] if abs(q[0] - (xw + sg * 90)) < 1]
    if len(dc) > 1:
        tubo(lam, dc, 1.1, "DC", "#f6c9c4", abrazaderas=7)
    ac = [px(q[1], q[2]) for q in R["ac"]]
    tubo(lam, ac[:4], 1.5, "AC", "#cfe0f5", abrazaderas=7)
    lam.polilinea(ac[3:], "AC", trazo="discontinuo")
    _caja_texto(lam, (x + w + 3, y + (zp + 2400) * k), ['DC: coraza 1" baja desde la cubierta',
                "por el muro al inversor"], h=1.05)  # fmt: skip
    _caja_texto(lam, (x + w + 3, y + (zp + 1600) * k), ['AC: IMC 2" por el muro, cruza la',
                "ventana; AT y medidor al otro lado", "(discontinuo: interior)",
                *texto_alim_ac(d)[:3]], h=1.0)  # fmt: skip
    _caja_texto(lam, (x + w + 3, y + 1400 * k), ["Baja al tablero de la cocina (P.C.)"], h=1.05)


def detalle_punto_conexion(lam, x, y) -> None:
    """Corte: bajante por fachada desde el balcón, pase en la cubierta del patio y tablero P.C."""
    ac = "#cfe0f5"
    lam.rect(x + 40, y, 4, 78, "CUBIERTA", relleno="#d9d4cb")  # fachada / columna
    lam.rect(x - 6, y + 44, 46, 2.0, "CUBIERTA", relleno="#9fb8d6")  # cubierta del patio
    lam.texto((x - 5, y + 47.5), "Cubierta existente del patio", 1.3, "NOTA")
    lam.rect(x + 44, y + 52, 30, 2, "CUBIERTA", relleno="#bdbdbd")  # losa del balcón
    lam.texto((x + 46, y + 56), "Balcón 2° piso", 1.3, "NOTA")
    tubo(
        lam, [(x + 60, y + 78), (x + 60, y + 66), (x + 38, y + 66), (x + 38, y + 50),
              (x + 30, y + 50), (x + 30, y + 38)],
        2.6, "AC", ac, abrazaderas=7, uniones=15,
    )  # fmt: skip
    caja_paso(lam, (x + 60, y + 66), 3.2)
    lam.circulo((x + 30, y + 45), 1.2, "ROJO", relleno="#c00000")
    lam.rect(x - 16, y + 34.5, 2.2, 5, "CUBIERTA", relleno="#d9d4cb")  # muro interior (pasamuro)
    lam.polilinea([(x + 30, y + 38), (x - 22, y + 38), (x - 22, y + 22)], "AC", trazo="discontinuo")
    lam.rect(x - 27, y + 8, 10, 14, "EQUIPO", relleno="#ffffff")
    for k in range(4):
        lam.linea((x - 25, y + 11 + k * 2.4), (x - 19, y + 11 + k * 2.4), "NOTA")
    lam.texto((x - 22, y + 4.5), "TABLERO P.C. · COCINA", 1.4, "TEXTO", "centro", negrita=True)
    _caja_texto(lam, (x - 10, y + 32), ["Pasamuro y por el interior,", "bajo el techo, hasta la",
                "cocina (centro de la casa)"], h=1.2)  # fmt: skip
    _caja_texto(lam, (x + 64, y + 80), ["Viene del tablero FV (balcón)", 'Tubería IMC 2"'], h=1.2)
    _caja_texto(lam, (x + 64, y + 70), ["Caja de paso 10x10 cm IP66"], h=1.2)
    _guia(lam, (x + 61.6, y + 66), (x + 64, y + 68))
    _caja_texto(lam, (x + 48, y + 44), ["Bajante por fachada,", "adosada con abrazaderas"], h=1.2)
    _guia(lam, (x + 38, y + 58), (x + 48, y + 41))
    _caja_texto(lam, (x + 48, y + 34), ["Pase en cubierta", "existente del patio"], h=1.2)
    _guia(lam, (x + 31, y + 45), (x + 48, y + 31))
    _caja_texto(
        lam, (x - 8, y + 62),
        ["Por la misma tubería va el", "alimentador hacia el tablero", "agrupador y el que regresa",
         "al tablero de distribución"],
        capa="ROJO", h=1.2, alinear="der",
    )  # fmt: skip


# ------------------------------------------------------------------------------- callejón (casa 31)
# Recorrido interior en la cocina (marco de la vista interior: u a lo largo del muro de la cocina,
# y hacia el observador, z altura): entra por un pasamuro sobre los muebles altos, va bajo el techo
# hasta el muro de la columna, lo atraviesa por un segundo pasamuro y baja al tablero (P.C.).
# Según la foto del usuario; medidas supuestas.
COCINA_RUTA = [(3500.0, 25.0, 2450.0), (60.0, 25.0, 2450.0), (60.0, 225.0, 2450.0),
               (-430.0, 225.0, 2450.0), (-430.0, 225.0, 1950.0)]  # fmt: skip
DESC_COCINA = [
    "Desde el pasamuro de entrada, bajo el techo de la cocina",
    "Por el muro de la columna hasta el segundo pasamuro",
    "Pasamuro a través del muro",
    "Baja al tablero de distribución (P.C.)",
]


# Casa 423 (usuario): la misma cocina, pero la tubería va por el cielo falso hasta la columna y
# baja al tablero (P.C.). Pasamuro en el extremo derecho del muro, junto a la esquina (usuario).
# Cielo falso a 2,45 m (supuesto); tubería sobre él, oculta.
Z_CIELO_F = 2450.0
COCINA_CIELO = [(5250.0, 25.0, 2550.0), (60.0, 25.0, 2550.0), (60.0, 225.0, 2550.0),
                (-430.0, 225.0, 2550.0), (-430.0, 225.0, 1950.0)]  # fmt: skip
DESC_CIELO = [
    "Desde el pasamuro de entrada, por el cielo falso de la cocina",
    "Por el cielo falso hasta el muro de la columna",
    "Pasamuro a través del muro (sobre el cielo falso)",
    "Baja al tablero de distribución (P.C.)",
]


# Prado Verde 174 (foto del usuario): canaleta desde el pasamuro de la fachada, adosada al techo del
# comedor, pasa frente a la columna, sigue junto al muro de la escalera y baja al P.C. (x a la
# derecha, y hacia el fondo, z arriba; vista desde el comedor)
COMEDOR_RUTA = [(0.0, 3200.0, 2480.0), (4235.0, 3200.0, 2480.0), (4235.0, 4475.0, 2480.0),
                (4235.0, 4475.0, 2100.0)]  # fmt: skip
DESC_COMEDOR = [
    "Canaleta desde el pasamuro, adosada al techo, frente a la columna",
    "Por el techo junto al muro de la escalera",
    "Baja por el muro de la escalera al P.C. (mira a la cocina)",
]


def ruta_interior() -> tuple[list, list[str]]:
    if es_fachada():
        return COMEDOR_RUTA, DESC_COMEDOR
    return (COCINA_RUTA, DESC_COCINA) if es_callejon() else (COCINA_CIELO, DESC_CIELO)


def largo_cocina() -> float:
    ruta, _d = ruta_interior()
    return sum(math.dist(a, b) for a, b in zip(ruta[:-1], ruta[1:], strict=True)) / 1000


def escala_alzado_muro(g) -> int:
    a = _a_equipos(g)
    vals = [v for t in a.values() for v in t] + [a_esquina(g)]
    largo = max(vals) - min(vals) + 1200
    return next(n for n in (50, 70, 100, 125) if largo / n <= 112)


def detalle_equipos_callejon(lam, x, y, d, g) -> None:
    """Alzado del muro de los equipos visto desde el callejón o el patio, hasta la esquina por
    donde baja la DC."""
    n_esc = escala_alzado_muro(g)
    k = 1 / n_esc
    fr = marco_muro(g)
    eq = equipos_callejon(g)
    a = _a_equipos(g)
    lg = lugar()
    ae = a_esquina(g)
    fin = fr["fin"]
    vals = [v for t in a.values() for v in t]
    if fin > 0:
        a_lo, a_hi = min(vals) - 600, ae
    else:
        a_lo, a_hi = ae, max(vals) + 600
    (ux, uy), (nx, ny) = fr["u"], fr["n"]
    sg = (-ny) * ux + nx * uy  # sentido de "a" hacia la derecha del observador
    z_top = Z_PATIO + 1300
    Wd = (a_hi - a_lo) * k

    def px(a_, zz):
        u_ = (a_ - a_lo) if sg > 0 else (a_hi - a_)
        return (x + u_ * k, y + zz * k)

    if es_callejon():
        lam.rect(x, y, Wd, Z_PATIO * k, "CUBIERTA", relleno="#f3f1ec")  # muro (1° piso)
        lam.rect(x, y + Z_PATIO * k, Wd, 100 * k, "CUBIERTA", relleno="#6b5a48")  # cubierta
        lam.rect(x, y + (Z_PATIO + 100) * k, Wd, (z_top - Z_PATIO - 100) * k, "CUBIERTA",
                 relleno="#ecebe6")  # fmt: skip
        lam.linea((x, y + z_top * k), (x + Wd, y + z_top * k), "NOTA", "discontinuo")
    else:  # muro del frente del patio descubierto
        lam.rect(x, y, Wd, 2700 * k, "CUBIERTA", relleno="#f3f1ec")
    lam.rect(x - 3, y - 1.2, Wd + 6, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto((x + Wd / 2, y + z_top * k + 2), f"MURO DE LA CASA · {lg.upper()} (1° PISO)"
              if es_callejon() else "MURO DEL FRENTE DEL PATIO (1° PISO)", 1.3, "NOTA",
              "centro")  # fmt: skip
    lam.texto((x + 1, y - 3.2), f"Piso del {lg}", 1.1, "NOTA")
    b = d["bat"]
    tw = cajas_torres(eq["baterias"], b, d.get("familia", ""), True)
    ox_, oy_ = fr["o"]
    av = [(xx - ox_) * ux + (yy - oy_) * uy for cj, _n in tw for xx in cj[:2] for yy in cj[2:4]]
    lo_b, hi_b = min(av), max(av)
    bz1 = max(cj[5] for cj, _n in tw)
    q0, q1 = px(lo_b, 0), px(hi_b, bz1)
    xa_, xb_ = sorted((q0[0], q1[0]))
    torres_papel(lam, xa_, q0[1] + 2.2, xb_ - xa_, q1[1] - q0[1] - 2.2, b)
    for kk, col, capa, t1 in (("inversor", "#e9eef3", "AC", "INV."),
                              ("tablero", "#e6e6e6", "EQUIPO", "T.FV")):  # fmt: skip
        z0, z1 = eq[kk][4], eq[kk][5]
        q0, q1 = px(a[kk][0], z0), px(a[kk][1], z1)
        xa_, xb_ = sorted((q0[0], q1[0]))
        lam.rect(xa_, q0[1], xb_ - xa_, q1[1] - q0[1], capa, relleno=col)
        t_, h_ = ajustar(t1, xb_ - xa_ - 0.8, 1.1, 0.6, True)
        lam.texto(((xa_ + xb_) / 2, (q0[1] + q1[1]) / 2), t_, h_, "TEXTO", "centro", negrita=True)
    inv, tab = eq["inversor"], eq["tablero"]
    ai, at, ap = sum(a["inversor"]) / 2, sum(a["tablero"]) / 2, a_pase(g)
    ab_ = a_bajante(g)  # bajante DC
    dc_ini = [px(ab_, z_top)] if es_callejon() else []  # 423: llega por la esquina de la L
    tubo(lam, [*dc_ini, px(ab_, Z_DC_C), px(ai + fin * 100, Z_DC_C),
               px(ai + fin * 100, inv[5])], 1.1, "DC", "#f6c9c4", abrazaderas=7)  # fmt: skip
    tubo(lam, [px(at, tab[5]), px(at, Z_AC_C), px(ap, Z_AC_C)], 1.5, "AC", "#cfe0f5",
         abrazaderas=7, uniones=16)  # fmt: skip
    au = a_union_inversor(g)
    enl = [px(ai - fin * 100, inv[5]), px(ai - fin * 100, Z_AC_C)]
    if abs(au - (ai - fin * 100)) > 1:
        enl.append(px(au, Z_AC_C))
    tubo(lam, enl, 1.2, "AC", "#cfe0f5")
    caja_paso(lam, px(au, Z_AC_C), 2.0)
    pt, pm = px(ab_, Z_PATIO + 50), px(ap, Z_AC_C)
    lam.rect(pm[0] - 1.3, pm[1] - 1.3, 2.6, 2.6, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.3, pm[1] - 1.3), (pm[0] + 1.3, pm[1] + 1.3), "ROJO")
    H = z_top * k
    der = px(ab_, 0)[0] > x + Wd / 2  # la esquina queda a la derecha del dibujo
    xc = x + Wd + 6 if der else x - 6
    al = "izq" if der else "der"
    if es_callejon():
        _caja_texto(lam, (xc, y + H), ['DC: coraza 1" desde la cubierta, baja',
                    "por la esquina de la casa", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"], h=1.05,
                    alinear=al)  # fmt: skip
        _guia(lam, px(ab_, z_top - 400), (xc, y + H - 2))
        _caja_texto(lam, (xc, y + Z_PATIO * k + 4), ["Pasa junto al borde de la cubierta del "
                    f"{lg},", "sin perforarla"], h=1.05, alinear=al)  # fmt: skip
        _guia(lam, pt, (xc, y + Z_PATIO * k + 2))
    else:
        _caja_texto(lam, (xc, y + H), ['DC: coraza 1" que baja por el muro de la casa',
                    "y llega por la esquina de la L", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"],
                    h=1.05, alinear=al)  # fmt: skip
        _guia(lam, px(ab_ + 150, Z_DC_C), (xc, y + H - 2))
    xo = x - 3 if der else x + Wd + 4
    alo = "der" if der else "izq"
    _caja_texto(lam, (xo, y + Z_AC_C * k + 6), [f'AC: IMC 2" bajo la cubierta del {lg}'
                if es_callejon() else 'AC: IMC 2" adosada al muro',
                *texto_alim_ac(d)[:3]], h=1.05, alinear=alo)  # fmt: skip
    _guia(lam, px(at, Z_AC_C), (xo, y + Z_AC_C * k + 4))
    _caja_texto(lam, (xc, y + Z_AC_C * k - 8), ["Pasamuro a la cocina:" if es_callejon() else
                "Por la esquina de la L al pasamuro de la cocina;",
                "sigue por el interior hasta el P.C. (hoja 5)"], h=1.05, alinear=al)  # fmt: skip
    _guia(lam, pm, (xc, y + Z_AC_C * k - 10))
    _caja_texto(lam, (xo, y + 22), ['Coraza 1" cable de baterías', 'Coraza ¾" comunicaciones',
                f"Inversor {d['inversor_modelo']}"], h=1.05, alinear=alo)  # fmt: skip


def detalle_pase_callejon(lam, x, y) -> None:
    """Corte por el pasamuro: del callejón a la cocina (ESC 1:20)."""
    k = 1 / 20
    z0, z1 = 1700.0, 2950.0
    e_m = 150.0  # espesor del muro (supuesto)
    a0, a1 = 1100.0, 1000.0  # callejón (izquierda) y cocina (derecha) dibujados

    def px(dx, zz):  # dx: distancia desde la cara del muro hacia el callejón (+) o la cocina (−)
        return (x + (a0 - dx) * k, y + (zz - z0) * k)

    a, b = px(0, z0), px(-e_m, z1)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#d9d4cb")
    if es_callejon():
        a, b = px(a0, Z_PATIO), px(0, Z_PATIO + 100)
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#6b5a48")
    a, b = px(-e_m, 2600), px(-e_m - a1, 2800)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#cfcfcf")
    if es_callejon():
        lam.texto(px(a0 - 100, Z_PATIO + 250), f"Cubierta del {lugar()}", 1.1, "NOTA")
    sala = "comedor" if es_fachada() and not es_lateral() else "cocina"
    zp = Z_PASE_F - 150 if es_fachada() else Z_AC_C
    lam.texto(px(-e_m - 100, 2600 - 250), "Techo del comedor" if sala == "comedor" else
              "Techo de la cocina", 1.1, "NOTA")  # fmt: skip
    lam.texto(px(a0 - 100, z0 + 120), lugar().upper(), 1.2, "NOTA")
    lam.texto(px(-e_m - 100, z0 + 120), sala.upper(), 1.2, "NOTA")
    c = px(90, zp)
    tubo(lam, [px(90, zp), px(-e_m - 60, zp)], 1.6, "AC", "#cfe0f5")
    caja_paso(lam, c, 3.0)
    tubo(lam, [px(-e_m - 60, zp), px(-e_m - 60, 2450), px(-e_m - 500, 2450)], 1.6, "AC",
         "#cfe0f5")  # fmt: skip
    _caja_texto(lam, (x - 2, c[1] - 9), ["Canaleta con división adosada;" if es_fachada()
                                         else 'IMC 2" adosado al muro;',
                "caja de paso 10x10 cm IP66"], h=1.05)  # fmt: skip
    _guia(lam, c, (x + 10, c[1] - 9))
    q = px(-e_m - 300, 2450)
    _caja_texto(lam, (q[0] + 4, q[1] - 8), ["Pasamuro sellado; sigue en canaleta" if es_fachada()
                                            else "Pasamuro sellado; sigue en IMC",
                                            "bajo el techo del comedor" if sala == "comedor"
                                            else "bajo el techo de la cocina"],
                h=1.05)  # fmt: skip
    _guia(lam, q, (q[0] + 4, q[1] - 10))


def render_cocina(lam, area, cielo: bool = False) -> None:
    """Vista interior de la cocina con la tubería AC hasta el tablero (P.C.). Esquema según la
    foto del usuario; muebles y medidas supuestos, sin escala."""
    x0, y0, w, h = area
    a_ = 0.55
    c30, s30 = math.cos(math.radians(32)), math.sin(math.radians(32))
    U0, U1, Y1, ZT = -1900.0, 5400.0, 2400.0, 2600.0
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

    plano([(U0, 0, 0), (U1, 0, 0), (U1, Y1, 0), (U0, Y1, 0)], "#ece7de")
    plano([(U1, 0, 0), (U1, Y1, 0), (U1, Y1, ZT), (U1, 0, ZT)], "#eeeae3")
    plano([(U0, 0, 0), (-400, 0, 0), (-400, 0, ZT), (U0, 0, ZT)], "#e9e6e0")  # pasillo
    plano([(-400, 0, 0), (U1, 0, 0), (U1, 0, ZT), (-400, 0, ZT)], "#f4f3ef")  # muro de la cocina
    plano([(1150, 0, 920), (U1, 0, 920), (U1, 0, 1650), (1150, 0, 1650)], "#d9d9d6", "NOTA")
    lam.linea(P(U0, 0, ZT), P(U1, 0, ZT), "CUBIERTA")
    muebles = [
        ((-400, 0, 0, 450, 0, ZT), "#f1efea"),  # columna / muro con el segundo pasamuro
        ((150, 1050, 0, 750, 0, 1800), "#b9bcc0"),  # nevera
        ((1150, 3300, 0, 350, 1650, 2350), "#f6f5f1"),  # muebles altos
        ((4500, U1, 0, 350, 1650, 2350), "#f6f5f1"),
        ((3950, 4150, 0, 250, 1750, ZT), "#c3c6ca"),  # chimenea de la campana
        ((3700, 4400, 0, 500, 1600, 1750), "#c3c6ca"),  # campana
        ((1150, U1, 0, 600, 0, 880), "#f2f0ea"),  # muebles bajos
        ((1150, U1, 0, 620, 880, 920), "#d7d3cb"),  # mesón
    ]
    for bx, col in sorted(muebles, key=lambda m_: (-m_[0][0], m_[0][3])):
        caja(bx, col)
    pc = (-540, -400, 50, 400, 1250, 1950)  # tablero de distribución (P.C.) en la columna
    caja(pc, "#ffffff", "EQUIPO")
    q = P(-540, 225, 1600)
    lam.texto((q[0] + 1.2, q[1] + 2.5), "P.C.", 1.3, "ROJO", "centro", negrita=True)
    ruta = COCINA_CIELO if cielo else COCINA_RUTA
    if cielo:  # cielo falso: la tubería va oculta sobre él (punteado) y baja visible al P.C.
        for q0_, q1_ in (((U0, 0), (U1, 0)), ((U1, 0), (U1, Y1))):  # borde del cielo falso
            lam.linea(P(*q0_, Z_CIELO_F), P(*q1_, Z_CIELO_F), "CUBIERTA")
        lam.texto(P(U1 - 900, 0, Z_CIELO_F + 40), "cielo falso", 1.0, "NOTA")
        lam.polilinea([P(*c_) for c_ in ruta[:-1]], "AC", trazo="discontinuo")
        tubo(lam, [P(*c_) for c_ in ruta[-2:]], 1.4, "AC", "#cfe0f5", abrazaderas=3)
    else:
        tubo(lam, [P(*c_) for c_ in ruta], 1.4, "AC", "#cfe0f5", abrazaderas=8)
    for c_, r_ in ((ruta[0], (0, -25, 0)), (ruta[2], (0, 0, 0))):
        pm = P(c_[0] + r_[0], c_[1] + r_[1], c_[2])
        lam.circulo(pm, 1.5, "ROJO", relleno="#e53935")
    for i, (a, b) in enumerate(zip(ruta[:-1], ruta[1:], strict=True), 1):
        cm = P(*((a[j] + b[j]) / 2 for j in range(3)))
        lam.circulo((cm[0], cm[1] - 3.2), 1.7, "AC", relleno="#ffffff")
        lam.texto((cm[0], cm[1] - 3.2), f"I{i}", 1.1, "AC", "centro", negrita=True)
    rot = [  # (punto, texto, desplazamiento de la caja en mm de papel)
        (P(*ruta[0]), f"Pasamuro desde el {lugar()} (equipos)", (8, 14)),
        (
            P(1800, 25, ruta[0][2]),
            "Por el cielo falso (tubería oculta, punteado)"
            if cielo
            else 'Tubería IMC 2" adosada bajo el techo',
            (-10, 22),
        ),
        (P(*ruta[2]), "Pasamuro a través del muro de la columna", (-50, 18)),
        (P(-430, 225, 2150), "Baja al tablero", (-30, -6)),
        (q, "Tablero de distribución (P.C.) · punto de conexión", (16, -34)),
    ]
    for p_, t, (dx, dy) in rot:
        tx, ty = p_[0] + dx, p_[1] + dy
        _guia(lam, p_, (tx, ty - 1.9))
        _caja_texto(lam, (tx, ty), [t], h=1.15)
    lam.texto((x0 + 2, y0 - 3), "Vista interior de la cocina. Muebles y medidas supuestos; esquema "
              "sin escala.", 1.1, "NOTA")  # fmt: skip


def detalle_equipos_fachada(lam, x, y, d, g) -> None:
    """Prado Verde 174: alzado de la cara lateral de la columna de la bajante vista desde la puerta
    del comedor (la fachada a la derecha), con la DC, los equipos, la canaleta inferior y la AC al
    pasamuro de la fachada (1:40)."""
    k = 1 / 40
    fr = marco_muro(g)
    eq = equipos_callejon(g)
    a = _a_equipos(g)
    ox_, oy_ = fr["o"]
    (ux, uy) = fr["u"]

    def px(a_, zz):  # a = 0 en la fachada (derecha del dibujo)
        return (x + (L_COL - a_) * k, y + zz * k)

    Wd = L_COL * k
    lam.rect(x, y, Wd, H_COL * k, "CUBIERTA", relleno="#f3f1ec")  # cara de la columna
    lam.rect(x + Wd, y, 6, (H_COL + 400) * k, "CUBIERTA", relleno="#dcd8d0")  # fachada (de canto)
    lam.rect(x - 2, y - 1.2, Wd + 10, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto((x + Wd / 2 - 6, y + (H_COL + 450) * k), "MURO DE LA BAJANTE (CARA LATERAL, DELGADO)",
              1.2, "NOTA", "centro")  # fmt: skip
    lam.texto((x + Wd + 3, y + (H_COL + 400) * k + 1.5), "fachada", 0.95, "NOTA", "centro")
    lam.texto((x + 1, y - 3.4), "Piso del patio (bajo la polisombra) · vista desde la puerta",
              0.95, "NOTA")  # fmt: skip
    b = d["bat"]
    tw = cajas_torres(eq["baterias"], b, d.get("familia", ""), True)
    av = [(xx - ox_) * ux + (yy - oy_) * uy for cj, _n in tw for xx in cj[:2] for yy in cj[2:4]]
    bz1 = max(cj[5] for cj, _n in tw)
    q0, q1 = px(min(av), 0), px(max(av), bz1)
    xa_, xb_ = sorted((q0[0], q1[0]))
    torres_papel(lam, xa_, q0[1] + 2.2, xb_ - xa_, q1[1] - q0[1] - 2.2, b)
    for kk, col, capa, t1 in (("inversor", "#e9eef3", "AC", "INV."),
                              ("tablero", "#e6e6e6", "EQUIPO", "SG"),
                              ("auto", "#fff2cc", "EQUIPO", "AT")):  # fmt: skip
        z0, z1 = eq[kk][4], eq[kk][5]
        q0, q1 = px(a[kk][0], z0), px(a[kk][1], z1)
        xa_, xb_ = sorted((q0[0], q1[0]))
        lam.rect(xa_, q0[1], xb_ - xa_, q1[1] - q0[1], capa, relleno=col)
        lam.texto(((xa_ + xb_) / 2, (q0[1] + q1[1]) / 2), t1, 1.1, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
    inv, au = eq["inversor"], eq["auto"]
    ab = a_bajante(g)
    a_in = a["inversor"][1] - 100
    lam.polilinea([px(90, H_COL + 600), px(90, Z_DC_TOP)], "DC", trazo="discontinuo")  # detrás
    tubo(lam, [px(90, Z_DC_TOP), px(ab, Z_DC_TOP), px(ab, Z_DC_F), px(a_in, Z_DC_F),
               px(a_in, inv[4])], 1.1, "DC", "#f6c9c4", abrazaderas=6)  # fmt: skip
    for tr in canaleta_equipos(g):
        pts = [px((q[0] - ox_) * ux + (q[1] - oy_) * uy, q[2]) for q in tr]
        tubo(lam, pts, 1.3, "AC", "#cfe0f5")
    aat = sum(a["auto"]) / 2
    tubo(lam, [px(aat, au[5]), px(aat, Z_PASE_F), px(0, Z_PASE_F)], 1.5, "AC", "#cfe0f5",
         abrazaderas=2)  # fmt: skip
    pm = px(0, Z_PASE_F)
    lam.rect(pm[0] - 0.2, pm[1] - 1.3, 2.6, 2.6, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 0.2, pm[1] - 1.3), (pm[0] + 2.4, pm[1] + 1.3), "ROJO")
    _cota(lam, px(L_COL + 150, 0), px(L_COL + 150, Z_PASE_F), f"{Z_PASE_F / 1000:.2f}", off=2,
          h=0.9)  # fmt: skip
    _cota(lam, px(L_COL, -250), px(0, -250), f"{L_COL / 1000:.2f}", off=-2, h=0.9)
    xl, xr = x - 6, x + Wd + 9
    _caja_texto(lam, (xl, y + (H_COL + 400) * k), ['DC: coraza 1" baja por la fachada al',
                "otro lado del muro (punteado), cruza", "por su corona y baja entre el",
                "SmartGuard y el inversor"], h=1.0, alinear="der")  # fmt: skip
    _guia(lam, px(ab, 2300), (xl, y + (H_COL + 400) * k - 3))
    _caja_texto(lam, (xl, y + 30), ["Canaleta inferior con división:", "SmartGuard, inversor,",
                "batería y trafo"], h=1.0, alinear="der")  # fmt: skip
    _guia(lam, px(sum(a["tablero"]) / 2, Z_E_F), (xl, y + 27))
    _caja_texto(lam, (xr, y + Z_PASE_F * k + 8), ["AC: del trafo sube a 2,45 m y entra",
                "por el pasamuro de la fachada al", "comedor; sigue en canaleta al P.C.",
                *texto_alim_ac(d)[:2]], h=1.0)  # fmt: skip
    _guia(lam, (pm[0] + 1.2, pm[1]), (xr, y + Z_PASE_F * k + 5))
    _caja_texto(lam, (xr, y + 30), ["Autotransformador Victron 120/240 V", "50 A (IP21) en "
                "gabinete IP", f"Inversor {d['inversor_modelo']}",
                f"Batería {b['texto']} ({b['n']} mód.)"], h=1.0)  # fmt: skip
    _guia(lam, px(aat, au[4] + 60), (xr, y + 27))


def detalle_equipos_lateral(lam, x, y, d, g) -> None:
    """Prado Verde 137: alzado del muro de equipos del patio techado, visto desde el patio (1:50):
    esquina con el muro largo a la derecha (bajante DC), inversor sobre la batería y SmartGuard; a
    la izquierda, desplegada, la fachada con el autotransformador, la puerta de la cocina y el
    pasamuro."""
    k = 1 / 50
    fr = marco_muro(g)
    eq = equipos_callejon(g)
    a = _a_equipos(g)
    ox_, oy_ = fr["o"]
    (ux, uy) = fr["u"]
    A_M, zt = fr["a1"], LAT["techo"]
    T_M = 1900.0  # fachada desplegada (dibujada)
    Z_M = zt + 450

    def pw(a_, zz):  # la esquina del muro largo (a = 0) a la derecha
        return (x + (T_M + A_M - a_) * k, y + zz * k)

    def pf(t_, zz):  # fachada desplegada a la izquierda (t desde el muro de equipos)
        return (x + (T_M - t_) * k, y + zz * k)

    lam.rect(x, y, T_M * k, zt * k, "CUBIERTA", relleno="#ece9e2")
    lam.rect(x + T_M * k, y, A_M * k, zt * k, "CUBIERTA", relleno="#f3f1ec")
    lam.linea(pf(0, 0), pf(0, zt), "NOTA", "discontinuo")
    lam.rect(x - 2, y - 1.2, (T_M + A_M) * k + 4, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.rect(x, y + zt * k, (T_M + A_M) * k, 120 * k, "CUBIERTA", relleno="#8b6a45")
    lam.linea(pw(0, 0), pw(0, Z_M), "CUBIERTA")
    lam.texto(pf(T_M - 100, zt + 200), "techo del patio (guadua, +2,70)", 0.85, "NOTA")
    lam.texto(pw(A_M / 2, Z_M + 150), "MURO DE EQUIPOS", 1.1, "NOTA", "centro")
    lam.texto(pf(T_M / 2, Z_M + 150), "FACHADA (DESPL.)", 1.1, "NOTA", "centro")
    lam.texto(pw(-80, 250), "muro largo", 0.8, "NOTA")
    lam.texto((x + 1, y - 3.4), "Piso del patio techado · vista desde el patio", 0.95, "NOTA")
    c0, c1, hc = LAT["cocina"]
    q0, q1 = pf(c1, 0), pf(c0, hc)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "NOTA", relleno="#f7f7f7")
    lam.texto(((q0[0] + q1[0]) / 2, q0[1] + 2.0), "puerta cocina", 0.8, "NOTA", "centro")
    b = d["bat"]
    tw = cajas_torres(eq["baterias"], b, d.get("familia", ""), True)
    av = [(xx - ox_) * ux + (yy - oy_) * uy for cj, _n in tw for xx in cj[:2] for yy in cj[2:4]]
    bz1 = max(cj[5] for cj, _n in tw)
    q0, q1 = pw(max(av), 0), pw(min(av), bz1)
    torres_papel(lam, q0[0], q0[1] + 2.2, q1[0] - q0[0], q1[1] - q0[1] - 2.2, b)
    inv, tab, au = eq["inversor"], eq["tablero"], eq["auto"]
    for kk, col, capa, t1 in (("inversor", "#e9eef3", "AC", "INV."),
                              ("tablero", "#e6e6e6", "EQUIPO", "SG")):  # fmt: skip
        z0, z1 = eq[kk][4], eq[kk][5]
        q0, q1 = pw(a[kk][1], z0), pw(a[kk][0], z1)
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], capa, relleno=col)
        lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2), t1, 0.9, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
    q0, q1 = pf(LAT["auto_t"][1], au[4]), pf(LAT["auto_t"][0], au[5])
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "EQUIPO", relleno="#fff2cc")
    lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2), "AT", 0.9, "TEXTO", "centro",
              negrita=True)  # fmt: skip
    ab, a_in = a_bajante(g), LAT["a_dc_in"]
    z_t = zt + 250
    tubo(lam, [pf(0, Z_M), pf(0, z_t), pw(ab, z_t), pw(ab, Z_DC_F), pw(a_in, Z_DC_F),
               pw(a_in, inv[4])], 1.0, "DC", "#f6c9c4", abrazaderas=4)  # fmt: skip
    for tr in canaleta_equipos(g):
        pts = [pw((q[0] - ox_) * ux + (q[1] - oy_) * uy, q[2]) for q in tr]
        tubo(lam, pts, 1.0, "AC", "#cfe0f5")
    asg = sum(a["tablero"]) / 2
    t0, t1 = LAT["auto_t"][0] + 64, LAT["auto_t"][1] - 50
    za, zp, tp = LAT["z_ac"], LAT["z_pase"], LAT["pase_t"]
    tubo(lam, [pw(asg, tab[5]), pw(asg, za), pf(t0, za), pf(t0, au[5])], 1.2, "AC",
         "#cfe0f5", abrazaderas=3)  # fmt: skip
    tubo(lam, [pf(t1, au[5]), pf(t1, zp), pf(tp, zp)], 1.2, "AC", "#cfe0f5")
    pm = pf(tp, zp)
    lam.rect(pm[0] - 1.0, pm[1] - 1.0, 2.0, 2.0, "ROJO", relleno="#ffffff")
    lam.linea((pm[0] - 1.0, pm[1] - 1.0), (pm[0] + 1.0, pm[1] + 1.0), "ROJO")
    xl, xr = x - 3, x + (T_M + A_M) * k + 3
    _caja_texto(lam, (xl, y + Z_M * k + 2), ["AC: canaleta con división bajo el",
                "techo del patio; autotransformador", "y pasamuro sobre la puerta de la",
                f"cocina (+{zp / 1000:.2f} m)".replace(".", ",")], h=0.95,
                alinear="der")  # fmt: skip
    _guia(lam, pm, (xl, y + Z_M * k - 4))
    _caja_texto(lam, (xl, y + 22), ["Autotransformador Victron", "120/240 V 50 A (IP21),",
                "en la fachada, bajo techo"], h=0.95, alinear="der")  # fmt: skip
    _guia(lam, pf(sum(LAT["auto_t"]) / 2, au[4] + 60), (xl, y + 19))
    _caja_texto(lam, (xr, y + Z_M * k + 2), ['DC: coraza 1" baja por', "la fachada, va sobre el",
                "techo del patio y baja", "en la esquina al inversor"], h=0.95)  # fmt: skip
    _guia(lam, pw(ab, zt - 300), (xr, y + Z_M * k - 4))
    _caja_texto(lam, (xr, y + 22), ["Canaleta inferior con", "división: SmartGuard",
                "e inversor", f"Batería {b['texto']}", f"({b['n']} mód.)"], h=0.95)  # fmt: skip
    _guia(lam, pw(LAT["a_can"], Z_E_F), (xr, y + 19))


def render_comedor(lam, area) -> None:
    """Prado Verde 174: vista interior en perspectiva desde el comedor (foto del usuario): puerta
    corrediza al patio a la izquierda, cocina al fondo, columna, escalera a la derecha y la
    canaleta desde el pasamuro hasta el P.C. Muebles y medidas supuestos, sin escala."""
    x0, y0, w, h = area
    cam = (1700.0, -2700.0, 1250.0)
    XR, YF, ZT = 6500.0, 5000.0, 2600.0

    def proy(x, y_, z):
        d_ = max(y_ - cam[1], 300.0)
        return ((x - cam[0]) / d_, (z - cam[2]) / d_)

    esq = [(x, y_, z) for x in (0, XR) for y_ in (300, YF) for z in (0, ZT)]
    us, vs = zip(*(proy(*q) for q in esq), strict=True)
    k = min(w / (max(us) - min(us)), h / (max(vs) - min(vs)))
    ox = x0 + (w - (max(us) - min(us)) * k) / 2 - min(us) * k
    oy = y0 + (h - (max(vs) - min(vs)) * k) / 2 - min(vs) * k

    def P(x, y_, z):
        u_, v_ = proy(x, y_, z)
        return (ox + u_ * k, oy + v_ * k)

    def plano(pts, col, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts], capa, cerrada=True, relleno=col)

    def tono(hexa, f):
        r, g_, b = (int(hexa[i : i + 2], 16) for i in (1, 3, 5))
        return "#{:02x}{:02x}{:02x}".format(*(min(255, int(v * f)) for v in (r, g_, b)))

    def caja(bx, col, capa="CUBIERTA"):
        x_0, x_1, y_0, y_1, z_0, z_1 = bx
        caras = [([(x_0, y_0, z_0), (x_1, y_0, z_0), (x_1, y_0, z_1), (x_0, y_0, z_1)], 1.0)]
        if z_1 < cam[2]:  # tapa visible desde arriba
            caras.append(([(x_0, y_0, z_1), (x_1, y_0, z_1), (x_1, y_1, z_1), (x_0, y_1, z_1)],
                          1.08))  # fmt: skip
        if x_0 > cam[0]:  # cara izquierda visible
            caras.append(([(x_0, y_0, z_0), (x_0, y_1, z_0), (x_0, y_1, z_1), (x_0, y_0, z_1)],
                          0.85))  # fmt: skip
        if x_1 < cam[0]:  # cara derecha visible
            caras.append(([(x_1, y_0, z_0), (x_1, y_1, z_0), (x_1, y_1, z_1), (x_1, y_0, z_1)],
                          0.85))  # fmt: skip
        for pts, f in caras:
            plano(pts, tono(col, f), capa)

    plano([(0, 300, 0), (XR, 300, 0), (XR, YF, 0), (0, YF, 0)], "#e8e5df")  # piso
    plano([(0, 300, ZT), (XR, 300, ZT), (XR, YF, ZT), (0, YF, ZT)], "#f3f3f1")  # techo
    plano([(0, YF, 0), (XR, YF, 0), (XR, YF, ZT), (0, YF, ZT)], "#f4f3ef")  # fondo
    plano([(4300, YF, 0), (XR, YF, 0), (XR, YF, ZT), (4300, YF, ZT)], "#e6dccb")  # escalera
    plano([(XR, 300, 0), (XR, YF, 0), (XR, YF, ZT), (XR, 300, ZT)], "#eeeae3")  # muro derecho
    plano([(0, 300, 0), (0, YF, 0), (0, YF, ZT), (0, 300, ZT)], "#f1efea")  # fachada (izq.)
    plano([(0, 500, 0), (0, 3000, 0), (0, 3000, 2350), (0, 500, 2350)], "#cfe3f3", "NOTA")
    lam.linea(P(0, 1750, 0), P(0, 1750, 2350), "NOTA")
    lam.texto(P(0, 1750, 1150), "puerta corrediza al patio", 1.0, "NOTA", "centro")
    plano([(0, 3600, 0), (0, 4500, 0), (0, 4500, 2100), (0, 3600, 2100)], "#8a8f94", "NOTA")
    # cocina al fondo
    plano([(1200, YF, 1500), (3500, YF, 1500), (3500, YF, 2300), (1200, YF, 2300)], "#5c4f46")
    caja((1200, 3500, 4400, YF, 0, 880), "#5c4f46")
    caja((1200, 3500, 4380, YF, 880, 920), "#cfcac0")
    # cuadros y reloj en el muro derecho
    for yy0, yy1, z_0, z_1 in ((2000, 2700, 1500, 2000), (3300, 3900, 1650, 2050)):
        plano([(XR, yy0, z_0), (XR, yy1, z_0), (XR, yy1, z_1), (XR, yy0, z_1)], "#c9b9a0", "NOTA")
    caja((3500, 3850, 3300, 3650, 0, ZT), "#f6f5f1")  # columna
    # escalera: 9 pasos de 170 × 280 mm que suben hacia el fondo, apoyada en su muro izquierdo
    xs0, xs1, n_p, hp, tp = 4300.0, 5700.0, 9, 170.0, 280.0
    ys0 = YF - n_p * tp
    for i in range(n_p - 1, -1, -1):  # de atrás hacia adelante
        ya, za = ys0 + i * tp, i * hp
        plano([(xs0, ya, za), (xs1, ya, za), (xs1, ya, za + hp), (xs0, ya, za + hp)], "#cbc3b6")
        if za + hp < cam[2]:
            plano([(xs0, ya, za + hp), (xs1, ya, za + hp), (xs1, ya + tp, za + hp),
                   (xs0, ya + tp, za + hp)], "#e2dbcf")  # fmt: skip
        lam.linea(P(xs0, ya, za + hp), P(xs1, ya, za + hp), "NOTA")
    y_muro = 3700.0  # muro de la escalera (mira a la cocina) desde la columna hasta el fondo
    perfil = [(xs0, ys0, 0.0)]
    for i in range(n_p):
        ya = ys0 + i * tp
        if ya >= y_muro:
            break
        perfil += [(xs0, ya, (i + 1) * hp), (xs0, min(ya + tp, y_muro), (i + 1) * hp)]
    perfil.append((xs0, y_muro, 0.0))
    plano(perfil, "#d8d0c3")  # costado de la escalera delante del muro
    plano([(xs0, y_muro, 0), (xs0, YF, 0), (xs0, YF, ZT), (xs0, y_muro, ZT)], "#ece4d6")
    caja((4170, 4300, 4300, 4650, 1500, 2100), "#ffffff", "EQUIPO")  # P.C. mira a la cocina
    qpc = P(4170, 4475, 1800)
    lam.texto(qpc, "P.C.", 1.2, "ROJO", "centro", negrita=True)
    ruta = COMEDOR_RUTA
    tubo(lam, [P(*c_) for c_ in ruta], 1.8, "AC", "#e8ebee", abrazaderas=8)
    pm = P(*ruta[0])
    lam.circulo(pm, 1.5, "ROJO", relleno="#e53935")
    for i, (a, b) in enumerate(zip(ruta[:-1], ruta[1:], strict=True), 1):
        cm = P(*((a[j] + b[j]) / 2 for j in range(3)))
        lam.circulo((cm[0], cm[1] - 3.4), 1.7, "AC", relleno="#ffffff")
        lam.texto((cm[0], cm[1] - 3.4), f"I{i}", 1.1, "AC", "centro", negrita=True)
    rot = [
        (pm, "Pasamuro desde el patio (equipos al otro lado del muro)", (4, 14)),
        (P(2200, 3200, 2480), "Canaleta metálica con división, adosada al techo", (-20, 22)),
        (P(3500, 3200, 2480), "Pasa frente a la columna", (6, 30)),
        (P(4235, 3900, 2480), "Por el techo junto al muro de la escalera", (12, 18)),
        (
            P(4170, 4650, 1500),
            "Tablero (P.C.) en el muro de la escalera, mirando a la cocina",
            (-60, -26),
        ),
    ]
    for p_, t, (dx, dy) in rot:
        tx, ty = p_[0] + dx, p_[1] + dy
        _guia(lam, p_, (tx, ty - 1.9))
        _caja_texto(lam, (tx, ty), [t], h=1.15)
    lam.texto((x0 + 2, y0 - 3), "Vista interior desde el comedor (foto del usuario): patio a la "
              "izquierda, cocina al fondo, escalera a la derecha. Medidas supuestas; sin escala.",
              1.05, "NOTA")  # fmt: skip


def tabla_tramos(lam, x, y, tramos, total_txt) -> None:
    """Tabla (tramo, recorrido, m) con fila de total."""
    cols = [("TRAMO", 12), ("RECORRIDO", 78), ("m", 14)]
    hf = 4.0
    xx = x
    for t, cw in cols:
        lam.rect(xx, y - hf, cw, hf, "CAJETIN", relleno="#d9d9d9")
        lam.texto((xx + cw / 2, y - hf / 2), t, 1.3, "TEXTO", "centro", negrita=True)
        xx += cw
    yy = y - hf
    total = sum(m_ for _r, _t, m_ in tramos)
    for f_ in [*tramos, ("", total_txt, total)]:
        xx = x
        for (_t, cw), v in zip(cols, (f_[0], f_[1], f"{f_[2]:.2f}"), strict=True):
            lam.rect(xx, yy - hf, cw, hf, "CAJETIN")
            t_, h_ = ajustar(v, cw - 1.6, 1.2)
            lam.texto((xx + (cw / 2 if cw < 20 else 0.8), yy - hf / 2), t_, h_, "TEXTO",
                      "centro" if cw < 20 else "izq_medio", negrita=not f_[0])  # fmt: skip
            xx += cw
        yy -= hf


# ------------------------------------------------------------------------------- láminas
def _nueva(d, numero, tipo, titulo, fecha, disenador, total, plantilla) -> Lamina:
    lam = Lamina(numero, codigo_plano(d, tipo, numero), titulo, disciplina="ELE", tipo=tipo,
                 escala="INDICADA", unidad="m")  # fmt: skip
    return lam


def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    g = geometria(str(d["casa"]))
    g["_bat"], g["_familia"] = d["bat"], d.get("familia", "")
    info0 = CASAS[str(d["casa"])]
    reubicar = info0.get("reubicar_aa", False)
    g["_reubicar_aa"] = reubicar
    obst = [g["tanque"], *([] if reubicar else g["aa"])]
    n_previsto = d["modulos"]
    if CONJUNTO.get("techo") == "dos_cubiertas":
        g["_reubicar_aa"] = reubicar = False
        mods, az, _faltan = colocar_dos_cubiertas(g, n_previsto)
    else:
        mods, az = colocar_optimo(g, obst, n_previsto, maximo=True)
    if len(mods) < n_previsto:
        d = ajustar_modulos(d, len(mods))
    horiz = any(md.bounds[2] - md.bounds[0] > 1800 for md in mods)
    en_alta = sum(1 for md in mods if g["cubierta_alta"].contains(md.centroid))
    n_fila = max(len(mods) - en_alta, en_alta)  # la fila más larga (detalle de estructura)
    orient = f"{az:.0f}° (paralelos a la cubierta), 10°"
    reparto = (f"{len(mods) - en_alta} en la cubierta baja y {en_alta} en la alta" if en_alta
               else "en la cubierta baja")  # fmt: skip
    g["_modulos"] = mods
    info = CASAS[str(d["casa"])]
    ruta_conj = INSUMOS / CONJUNTO["json"]
    conj = (
        json.loads(ruta_conj.read_text(encoding="utf-8"))
        if ruta_conj.is_file()
        else {"lat": d["lat"], "lon": d["lon"]}
    )  # sin el insumo: coordenadas de la casa
    b = d["bat"]
    fam_txt = f"Inversor {d['inversor_modelo']} · baterías {b['texto']} ({_f(b['kwh'])} kWh)"
    patron = horiz or en_alta or len({round(md.bounds[1] / 200) for md in mods}) > 1
    if patron:
        nota_estr = (f"Estructura lastrada con bloques de concreto, módulos "
                     f"{'horizontales' if horiz else 'verticales'} en filas seguidas ({reparto}), "
                     f"mirando a {az:.0f}° a 10°; espacio optimizado (usuario).")  # fmt: skip
    else:
        nota_estr = ("Estructura lastrada con bloques de concreto, módulos en una hilera paralela "
                     f"a la cubierta, mirando a {az:.0f}° a 10°.")  # fmt: skip
    notas_base = [
        f"Sistema de {d['modulos']} módulos JA Solar JAM72D40 de 595 Wp ({_f(d['kwp'])} kWp) y un "
        f"inversor {d['inversor_modelo']}.",
    ]
    if len(mods) < n_previsto:
        cond = " reubicando los aires" if reubicar else ""
        notas_base.append(f"Previstos {n_previsto} módulos; en la cubierta de la casa tipo caben "
                          f"{len(mods)} verticales{cond}: ajustar el sistema.")  # fmt: skip
    if reubicar:
        notas_base.append("Reubicar las condensadoras de aire acondicionado de la cubierta "
                          "(ubicación en obra).")  # fmt: skip
    notas_base += [
        nota_estr,
        "Medidas en metros salvo indicación. Geometría según plano tipo: verificar en obra.",
        *CONJUNTO["supuestos"],
    ]
    if es_huawei(d):
        notas_base.append(f"Conexión en el SmartGuard-63A-S0; a su salida, {AUTOTRANSF} (IP21: "
                          "bajo techo o en gabinete) que crea el neutro de 120 V.")  # fmt: skip
    if en_callejon():
        notas_base.append(
            "Equipos en el callejón (1° piso), en el muro de la casa, bajo su "
            "cubierta; AC por pasamuros hasta el P.C. en la cocina."
            if es_callejon()
            else "Equipos en el muro del patio techado junto a la cocina; AC en canaleta bajo el "
            "techo hasta el pasamuro sobre la puerta de la cocina y al P.C."
            if es_lateral()
            else "Equipos en el patio (1° piso), en la fachada de la casa junto a la puerta; AC "
            "por pasamuro y canaleta interior hasta el P.C. (muro de la escalera)."
            if es_fachada()
            else "Equipos en el patio descubierto (1° piso), contra el muro de la casa en el "
            "extremo norte; AC por pasamuro directo a la cocina (P.C.)."
        )
    out: list[Lamina] = []
    total = 5 if en_callejon() else 4

    def cerrar(lam, notas):
        lam.notas = notas
        cajetin.dibujar(
            lam, plantilla,
            datos_cajetin(d, lam, fecha, disenador, f"{lam.numero}/{total}", plantilla),
            validar.RAIZ,
        )  # fmt: skip
        out.append(lam)

    mz = f" (MANZANA {info['manzana']})" if info.get("manzana") else ""
    titulo_casa = f"CASA {d['casa']} - {CONJUNTO['titulo']}{mz}"
    L, ruta_dc, ruta_ac = rutas(g, mods)
    todo = g["lote"].union(g["callejon"]) if g.get("callejon") is not None else g["lote"]

    # --- Hoja 1: localización, distribución de módulos, estructura y materiales -------------
    lam = _nueva(d, 1, "DIS", "Localización, distribución de módulos y materiales", fecha,
                 disenador, total, plantilla)  # fmt: skip
    lam.texto((14, 258), f"DISTRIBUCIÓN DE MÓDULOS · {titulo_casa}", 3.0, "TEXTO", negrita=True)
    mapa = INSUMOS / CONJUNTO["mapa"]
    iw, ih = CONJUNTO["mapa_px"]
    mx, my, mw = 14, 136, 84
    mh = min(112.0, mw * ih / iw)
    if mapa.is_file():
        lam.imagen(mapa, mx, my, mw, mh)
    else:  # insumo privado no disponible: recuadro con aviso
        lam.texto((mx + mw / 2, my + 3), "Plano del conjunto (insumo pendiente)", 1.4,
                  "NOTA", "centro")  # fmt: skip
    lam.rect(mx, my, mw, mh, "CAJETIN")
    if info.get("mapa"):
        px, py = info["mapa"]
        cx, cy = mx + px / iw * mw, my + mh - py / ih * mh
        lam.circulo((cx, cy), 3.2, "ROJO")
        lam.circulo((cx, cy), 0.8, "ROJO", relleno="#c00000")
        rot_c = f"CASA {d['casa']}"
        if cx + 4 + len(rot_c) * 1.6 * 0.92 < mx + mw - 1:
            lam.texto((cx + 4, cy + 2), rot_c, 1.6, "ROJO", negrita=True)
        else:  # junto al borde derecho del mapa: el rótulo a la izquierda del punto
            lam.texto((cx - 4, cy + 2), rot_c, 1.6, "ROJO", "der", negrita=True)
    _titulo_vista(lam, mx, my - 5, 1, "Localización en el conjunto")
    lam.texto((mx + 8, my - 9.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f}", 1.4, "NOTA")
    _resumen(lam, 14, 118, d, mods, ancho=84, orientacion=orient)
    m = Marco(todo, (100, 128, 150, 122), n_opciones=(75, 100, 125, 150))
    _casa_base(lam, m, g)
    _modulos(lam, m, mods, strings=d["strings"])
    _equipos(lam, m, g)
    _norte(lam, 244, 248)
    _escala(lam, 104, 124, m.n)
    _titulo_vista(lam, 104, 118, 2, "Distribución de módulos", f"ESC 1:{m.n}")
    detalle_estructura(lam, 96, 62, n_fila)
    _titulo_vista(lam, 104, 100, 3, "Detalle estructura lastrada", "ESC 1:40 (cotas en mm)")
    tabla_materiales_compacta(lam, 256, 250, materiales_obra(d, L))
    cerrar(lam, notas_base + [
        "Materiales: cableado y canalización sobre la ruta del plano + 10 % de reserva.",
    ])  # fmt: skip

    # --- Hoja 2: rutas DC y AC en planta y detalle DC ---------------------------------------
    lam = _nueva(d, 2, "RUT", "Rutas de cableado DC y AC", fecha, disenador, total, plantilla)
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo_casa}", 3.0, "TEXTO", negrita=True)
    m = Marco(todo, (14, 70, 256, 176))
    _casa_base(lam, m, g)
    _modulos(lam, m, mods, strings=d["strings"])
    _equipos(lam, m, g)
    cs = [md.centroid for md in mods]
    rot_s = [r.split(".")[1] for r in rotulos_string(d["strings"], len(mods))]
    for i_, (a_, b_) in enumerate(zip(cs[:-1], cs[1:], strict=True)):
        if rot_s[i_] == rot_s[i_ + 1]:  # salto de rana solo dentro de cada string
            lam.linea(m((a_.x + 300, a_.y - 500)), m((b_.x - 300, b_.y - 500)), "CONTROL")
    lam.polilinea([m(ruta_dc[0]), m((ruta_dc[0][0], cs[0].y))], "CONTROL", trazo="discontinuo")
    # bajantes primero, para que los rótulos de los tramos los esquiven
    pc = g["bajante_ac"]
    lam.circulo(m(g["bajante_dc"]), 1.6, "DC")
    lam.texto(m(g["bajante_dc"]), "↓", 1.3, "DC", "centro", negrita=True)
    lam.circulo(m(pc), 1.6, "ROJO")
    lam.texto(m(pc), "↓", 1.3, "ROJO", "centro", negrita=True)
    reservar(lam, [m(ruta_dc[0]), m(ruta_ac[0]), m(ruta_ac[-1])])
    ruta_planta(lam, m, ruta_dc, "DC", "#f6c9c4", "DC-")
    caja_paso(lam, m(ruta_dc[0]), 2.4)
    ruta_planta(lam, m, ruta_ac, "AC", "#cfe0f5", "AC-")
    _norte(lam, 258, 248)
    _escala(lam, 16, 70, m.n)
    _titulo_vista(lam, 16, 64, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)",
        'Coraza 1" adosada a la cubierta, soportes c/ 1,5 m',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        (f"Baja {L['dc_vertical']:.1f} m por la fachada y la esquina del patio (↓)" if es_lateral()
         else f"Baja {L['dc_vertical']:.1f} m por la fachada al patio (↓)" if es_fachada()
         else f"Baja {L['dc_vertical']:.1f} m por la esquina de la casa (↓)" if es_callejon()
         else f"Baja {L['dc_vertical']:.1f} m por el muro de la casa al patio (↓)" if en_callejon()
         else f"Baja {L['dc_vertical']:.1f} m por el muro a la losa del 1° piso (↓)" if en_losa1()
         else f"Baja {L['dc_vertical']:.1f} m por la fachada al patio, nivel 1 (↓)" if en_patio()
         else f"Baja {L['dc_vertical']:.1f} m por el muro del balcón (↓)"),
        f"Longitud total DC: {L['dc_total']:.1f} m",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 82), [
        "RUTA AC (azul)",
        ("Canaleta metálica con división, adosada" if es_fachada()
         else 'Tubería IMC 2", abrazaderas c/ 1,5 m'),
        ("2 x [2N° 6 AWG (F) + 1N° 6 (N) + 1N° 8 (T)] Cu" if es_huawei(d)
         else "2 x [3N° 6 AWG (F) + 1N° 6 (N) + 1N° 6 (T)] Cu"),
        ("Pasamuro sobre la puerta de la cocina y canaleta hasta el P.C. (hoja 5)" if es_lateral()
         else "Pasamuro al comedor y canaleta interior hasta el P.C. (hoja 5)" if es_fachada()
         else "Pasamuro a la cocina y por el interior hasta el P.C. (hoja 5)" if en_callejon()
         else "Cruza la ventana: autotransformador, medidor y tablero de la cocina" if en_losa1()
         else "Por la fachada del patio y entra al tablero de la cocina" if en_patio()
         else "Baja por fachada, pasamuro e interior a la cocina (P.C.)"),
        f"Longitud total AC: {L['ac_total']:.1f} m",
    ], h=1.25)  # fmt: skip
    bajada = (
        (
            f"Baja por la esquina de la casa al {lugar()}"
            if es_callejon()
            else "Baja por el muro de la casa al patio"
        )
        if en_callejon()
        else "Baja por el muro a la losa del 1° piso"
        if en_losa1()
        else "Baja por la fachada al patio (nivel 1)"
        if en_patio()
        else None
    )
    _detalle_dc(lam, 278, 112, d, *([bajada] if bajada else []))
    cerrar(lam, notas_base + [
        "Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC.",
    ])  # fmt: skip

    # --- Hoja 3: esquema 3D, ubicación de equipos y punto de conexión -----------------------
    lam = _nueva(d, 3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión", fecha,
                 disenador, total, plantilla)  # fmt: skip
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo_casa}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 196, 186), g, mods, d)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    if es_lateral():
        detalle_equipos_lateral(lam, 254, 170, d, g)
        _titulo_vista(lam, 214, 248, 2, "Equipos en el muro del patio techado (junto a la cocina)",
                      "ESC 1:50")  # fmt: skip
        detalle_pase_callejon(lam, 250, 72)
        _titulo_vista(lam, 214, 150, 3, "Pasamuro sobre la puerta de la cocina (corte)",
                      "ESC 1:20")  # fmt: skip
        extra = ["Alturas supuestas: piso 2,8 m, cubierta 5,6 m; techo del patio 2,7 m."]
    elif es_fachada():
        detalle_equipos_fachada(lam, 272, 162, d, g)
        _titulo_vista(lam, 214, 248, 2, "Equipos en la fachada hacia el patio (1° piso)",
                      "ESC 1:40")  # fmt: skip
        detalle_pase_callejon(lam, 250, 72)
        _titulo_vista(lam, 214, 150, 3, "Pasamuro del patio al comedor (corte)", "ESC 1:20")
        extra = ["Alturas supuestas: piso 2,8 m, cubierta 5,6 m; equipos bajo la polisombra."]
    elif en_callejon():
        detalle_equipos_callejon(lam, 236, 164, d, g)
        _titulo_vista(lam, 214, 248, 2, f"Equipos en el {lugar()} (1° piso)",
                      f"ESC 1:{escala_alzado_muro(g)}")  # fmt: skip
        detalle_pase_callejon(lam, 250, 72)
        _titulo_vista(lam, 214, 150, 3, f"Pasamuro del {lugar()} a la cocina (corte)", "ESC 1:20")
        extra = [
            "Alturas supuestas: piso 2,8 m, cubierta 5,6 m, cubierta del callejón 2,6 m."
            if es_callejon()
            else "Alturas supuestas: piso 2,8 m, cubierta 5,6 m; patio descubierto."
        ]
    elif en_losa1():
        detalle_equipos_losa1(lam, 232, 166, d, g)
        _titulo_vista(lam, 214, 248, 2, "Equipos en la losa del 1° piso y paso a la cocina",
                      "ESC 1:75")  # fmt: skip
    elif en_patio():
        detalle_equipos_patio(lam, 232, 180, d, g)
        _titulo_vista(lam, 214, 248, 2, "Equipos en la pared del patio (nivel 1)", "ESC 1:50")
    if en_callejon():
        pass
    elif en_losa1():
        detalle_corte_ventana_losa1(lam, 290, 62, d, g)
        _titulo_vista(lam, 214, 154, 3, "Paso de la AC por la ventana hasta el P.C. (corte)",
                      "ESC 1:50")  # fmt: skip
        extra = [
            "Alturas supuestas: piso 2,8 m, cubierta 5,6 m; equipos sobre la losa del 1° piso."
        ]
    elif en_patio():
        fotos = CONJUNTO.get("fotos", [])
        xx = 214
        for f_, rot_txt, (fw, fh) in fotos:
            hh = 62 * fh / fw if fw >= fh else 70
            ww = 62 if fw >= fh else 70 * fw / fh
            lam.imagen(INSUMOS / f_, xx, 70, ww, hh)
            lam.rect(xx, 70, ww, hh, "CAJETIN")
            lam.texto((xx, 66), rot_txt, 1.1, "NOTA")
            xx += ww + 8
        _titulo_vista(lam, 214, 154, 3, "Fotos de referencia", "")
        ubic = "sobre la losa del 1° piso" if en_losa1() else "en el patio, nivel 1"
        extra = [f"Alturas supuestas: piso 2,8 m, cubierta 5,6 m; equipos {ubic}."]
    else:
        detalle_equipos_balcon(lam, 272, 170, d, g)
        lam.texto((308, 160), fam_txt, 1.2, "NOTA", "centro")
        _titulo_vista(lam, 214, 248, 2, "Detalle ubicación de equipos (balcón 2° piso)",
                      "ESC 1:40")  # fmt: skip
        detalle_punto_conexion(lam, 304, 62)
        _titulo_vista(lam, 214, 154, 3, "Detalle hasta el punto de conexión", "SIN ESCALA")
        extra = ["Alturas supuestas: piso 2,8 m, cubierta 5,6 m, cubierta del patio 2,6 m."]
    cerrar(lam, notas_base + [
        "El cable AC se dimensiona con base al alimentador existente en calibre 6 AWG.", *extra,
    ])  # fmt: skip

    # --- Hoja 4: detalles constructivos (estructura lastrada y rutas en 3D) ----------------
    lam = _nueva(d, 4, "DET", "Detalles de estructura lastrada y rutas DC / AC", fecha, disenador,
                 total, plantilla)  # fmt: skip
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo_casa}", 3.0, "TEXTO", negrita=True)
    titulo_fila = (f"Estructura lastrada: fila de {n_fila} módulos" if not en_alta else
                   f"Estructura lastrada: fila tipo de {n_fila} módulos ({reparto})")  # fmt: skip
    _titulo_vista(lam, 16, 248, 1, titulo_fila, "SIN ESCALA (cotas en mm)")
    detalle_lastrada_3d(lam, (14, 150, 214, 92), n_fila)
    _titulo_vista(lam, 234, 248, 2, "Corte lateral de la estructura", "ESC 1:20 (cotas en mm)")
    corte_lastrada(lam, 236, 186)
    _titulo_vista(lam, 16, 146, 3, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta3d(lam, (14, 58, 196, 84), g, mods, "dc")
    _titulo_vista(lam, 214, 146, 4, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta3d(lam, (212, 58, 196, 84), g, mods, "ac")
    cerrar(lam, notas_base + [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "Bloques de concreto esquemáticos: dimensiones, peso y cantidad según proveedor.",
    ])  # fmt: skip

    # --- Hoja 5 (callejón): recorrido interior hasta el tablero (P.C.) ---------------------
    if en_callejon():
        lam = _nueva(d, 5, "INT", "Recorrido interior hasta el tablero (P.C.)", fecha, disenador,
                     total, plantilla)  # fmt: skip
        lam.texto((14, 258), f"LLEGADA AL TABLERO (P.C.) · {titulo_casa}", 3.0, "TEXTO",
                  negrita=True)  # fmt: skip
        if es_fachada():
            render_comedor(lam, (14, 66, 268, 172))
        else:
            render_cocina(lam, (14, 66, 268, 172), cielo=not es_callejon())
        _titulo_vista(lam, 16, 248, 1, "Vista interior: comedor y cocina" if es_fachada()
                      else "Vista interior: cocina", "SIN ESCALA")  # fmt: skip
        _titulo_vista(lam, 292, 248, 2, "Tramos interiores", "")
        ruta_i, desc_i = ruta_interior()
        tramos = [(f"I{i}", t, math.dist(a, b) / 1000) for i, (t, a, b) in enumerate(
            zip(desc_i, ruta_i[:-1], ruta_i[1:], strict=True), 1)]  # fmt: skip
        tabla_tramos(lam, 294, 240, tramos, "TOTAL INTERIOR (estimado)")
        _caja_texto(lam, (294, 212), [
            "AC (azul)", ("Canaleta metálica con división, adosada bajo el techo" if es_fachada()
                          else 'Tubería IMC 2" adosada, abrazaderas c/ 1,5 m'),
            *texto_alim_ac(d)[:3],
            *(["Entra por el pasamuro sobre la puerta de la cocina, sigue",
               "en canaleta adosada al techo hasta el muro de la escalera",
               "y baja al P.C. (mira a la cocina), como en la casa 174."] if es_lateral() else
              ["Entra por el pasamuro de la fachada, sigue en canaleta",
               "adosada al techo frente a la columna, sigue junto al",
               "muro de la escalera y baja al P.C. (mira a la cocina)."] if es_fachada() else
              ["Entra por un pasamuro sobre los muebles altos, va bajo",
               "el techo hasta la columna, la atraviesa por un segundo",
               "pasamuro y baja al tablero de distribución (P.C.)."] if es_callejon() else
              ["Entra por un pasamuro a la cocina, va por el cielo falso",
               "hasta la columna, la atraviesa y baja al tablero de",
               "distribución (P.C.)."]),
        ], h=1.2, anchura=112)  # fmt: skip
        cerrar(lam, notas_base + [
            ("Canaleta interior según la foto del usuario; medidas supuestas (confirmar)."
             if es_fachada() else
             "Recorrido interior según la foto del usuario; longitudes estimadas (confirmar)."
             if es_callejon() else
             "Recorrido interior por cielo falso (usuario); medidas supuestas (confirmar)."),
        ])  # fmt: skip
    return out


def rutas(g, mods):
    """Rutas DC y AC en planta (mm) y longitudes en m (con los tramos verticales supuestos)."""
    cs = [md.centroid for md in mods]
    lleg = g["bajante_dc"]
    cerca = min(mods, key=lambda md: md.distance(Point(lleg)))
    x0 = cerca.centroid.x
    y_borde = cerca.bounds[3] + 250  # borde norte del arreglo
    ruta_dc = [(x0, y_borde), (x0, lleg[1] - 300), (lleg[0], lleg[1] - 300), lleg]
    tab = g["tablero"].centroid
    pc = g["bajante_ac"]
    ruta_ac = [(tab.x, tab.y), (tab.x, pc[1]), pc]

    def largo(r):
        return sum(math.dist(a, b) for a, b in zip(r[:-1], r[1:], strict=True)) / 1000

    # Longitudes de la ruta 3D (la misma que se dibuja y se tabula en la hoja 4)
    R = rutas3d(g, mods)
    if en_callejon():  # en planta, la misma ruta 3D (hasta la bajante y hasta el pasamuro)

        def plano_(pts):
            out_ = []
            for q in pts:
                r_ = affinity.rotate(Point(q[0], q[1]), ROT_MAPA_DEG, origin=(0, 0))
                if not out_ or math.dist(out_[-1], (r_.x, r_.y)) > 1:
                    out_.append((r_.x, r_.y))
            return out_

        i_baja = next(i for i, q in enumerate(R["dc"]) if q[2] <= Z_DC_C + 1)
        ruta_dc = plano_(R["dc"][: i_baja + 1])
        ruta_ac = plano_(R["ac"])

    def vertical(pts, desde=0):
        tramos = zip(pts[desde:-1], pts[desde + 1 :], strict=True)
        return sum(abs(q[2] - p_[2]) / 1000 for p_, q in tramos if abs(q[2] - p_[2]) > 1)

    L = {
        "dc_cubierta": largo(ruta_dc),
        "dc_vertical": vertical(R["dc"], 1),  # del borde de la cubierta al balcón e inversor
        "ac_balcon": largo(ruta_ac),
        "ac_bajante": vertical(R["ac"], 2),  # por fachada hasta el tablero P.C.
        "n_mod": len(cs),
        "dc_total": sum(_largos(R["dc"])),
        "ac_total": sum(_largos(R["ac"])) + (largo_cocina() if en_callejon() else 0.0),
        "curvas_ac": len(R["ac"]) - 2,
        "estructura": cantidades_estructura([_local(m_) for m_ in mods]),
    }
    if en_callejon():
        L.update({
            "ubic_bat": f"En el {lugar()} (1° piso), sobre el piso",
            "ac_interior": largo_cocina(),
            "obs_ac": f"{L['ac_total']:.1f} m: {lugar()}, pasamuro y cocina",
            "curvas_ac": len(R["ac"]) - 2 + len(ruta_interior()[0]) - 2,
        })  # fmt: skip
        if es_fachada():  # canaleta interior + canaleta inferior entre los equipos
            inf = sum(sum(_largos(t_)) for t_ in canaleta_equipos(g))
            L.update(
                {
                    "canaleta_m": largo_cocina() + inf + sum(_largos(R["ac"])),
                    "solo_canaleta": True,
                    "canaleta_acc": 8,
                    "curvas_ac": len(R["ac"]) - 2,
                    "obs_ac": f"{L['ac_total']:.1f} m: fachada, pasamuro y canaleta",
                }
            )
    return L, ruta_dc, ruta_ac


def materiales_obra(d, L) -> list[tuple]:
    """Listado de materiales por grupos: (grupo, descripción, unidad, cantidad, observación)."""
    n = d["modulos"]
    b = d["bat"]
    r = 1.10  # reserva de cableado y canalización

    def m_(x):
        return math.ceil(x * r)

    ldc, lac = L["dc_total"], L["ac_total"]
    ns = len(d.get("strings") or [1])  # un par de cables FV por string
    nc = 6 if es_huawei(d) else 8  # conductores de fase y neutro de los dos alimentadores
    cal, tub = L.get("cal_ac", "6"), L.get("tubo_ac", '2"')
    lnu = L.get("ac_nuevo", lac)  # tubería nueva (sin la existente)
    est = L.get("estructura") or {
        "bloques": 2 * (n + 1), "riel_m": 2 * n * 1.139, "mid_clamp": 2 * (n - 1),
        "end_clamp": 4, "fila_m": n * 1.139,
    }  # fmt: skip
    fila_m = est["fila_m"]
    return [
        ("GENERACIÓN FV", f"Módulo FV {d['modulo']['modelo']} 595 Wp", "und", n, "Ficha JA Solar"),
        ("", f"Inversor híbrido {d['inversor_modelo']}", "und", 1, "Incluye seccionador DC"),
        ("ALMACENAMIENTO", f"Batería {b['texto']} módulo {b['modulo']}", "und", b["n"], ""),
        ("", "Módulo de potencia LUNA2000-10KW-C1" if es_huawei(d) else (
            "BMS (torre 1) / top cover (torre 2)" if len(b["torres"]) > 1 else "BMS de la torre"),
         "und", len(b["torres"]) if es_huawei(d) else 1, ""),
        ("", "Estructura soporte para baterías", "und", 1,
         L.get("ubic_bat", "En el balcón, sobre el piso")),
        *(L.get("filas_estructura") or [
            ("ESTRUCTURA LASTRADA", "Kit de estructura lastrada 10° (por módulo)", "und", n,
             "Según detalle de la hoja 1"),
            ("", "Riel de aluminio para módulos", "m", math.ceil(est["riel_m"]),
             "2 rieles por tramo de fila"),
            ("", "Bloque de concreto (contrapeso)", "und", est["bloques"],
             "Estimado: verificar con cálculo de viento"),
            ("", "Mid clamp (con grounding)", "und", est["mid_clamp"], ""),
            ("", "End clamp (con grounding)", "und", est["end_clamp"], ""),
            ("", "Grounding lug para estructura", "und", 2, ""),
        ]),
        ("CABLEADO DC", "Cable FV PV 4 mm² 1,8 kVdc (rojo +)", "m", m_(ns * ldc),
         nombres_string(d)),
        ("", "Cable FV PV 4 mm² 1,8 kVdc (negro -)", "m", m_(ns * ldc), ""),
        ("", "Cable Cu 8 AWG verde (tierra DC)", "m", m_(ldc + fila_m), "Equipotencialización"),
        ("", "Conector MC4 (par macho/hembra)", "par", 2 * ns, ""),
        ("", 'Coraza americana 1" (DC)', "m", m_(ldc), "Adosada a cubierta y fachada"),
        ("", "Caja de paso 10x10 cm IP66 (DC)", "und", 1, "Salida del arreglo"),
        ("CABLEADO AC", f"Cable Cu {cal} AWG THHN/THWN-2 (fases y neutro)", "m",
         m_(nc * lac + nc * 1.5), "2 alimentadores x (2F + N)" if es_huawei(d)
         else "2 alimentadores x (3F + N)"),
        ("", f"Cable Cu {cal} AWG THHN/THWN-2 verde (tierra)", "m", m_(2 * lac + 2 * 1.5), ""),
        *([] if L.get("solo_canaleta") else [
            ("", f'Tubería IMC {tub} (tramos de 3 m)', "und", math.ceil(lnu * r / 3),
             L.get("obs_ac", f"{lac:.1f} m: balcón, bajante y 1° piso")),
            ("", f'Curva IMC {tub} 90°', "und", L.get("curvas_ac", 4), ""),
            ("", f'Unión IMC {tub}', "und", math.ceil(lnu * r / 3), ""),
            ("", f'Abrazadera IMC {tub} (c/ 1,5 m)', "und", math.ceil(lnu / 1.5) + 2, ""),
        ]),
        ("", "Caja de paso 10x10 cm IP66 (AC)", "und", 2, ""),
        *([("", "Canaleta con división (como el ejemplo de obra)", "m",
            m_(L["canaleta_m"]), "Interior hasta el P.C.; tamaño por llenado"),
           ("", "Accesorios de canaleta (ángulos, uniones, tapa final)", "und",
            L.get("canaleta_acc", 6), ""),
           ("", "Pasamuro sellado (patio → interior)", "und", 1, "")]
          if L.get("canaleta_m") else []),
        ("", 'Tubería 1½" inversor - tablero FV', "m", 2, ""),
        *([("", "Huawei SmartGuard-63A-S0 (tablero común)", "und", 1, "Según unifilar"),
            ("", AUTOTRANSF, "und", 1, "460×214×110 mm, IP21"),
            *([] if en_losa1() or es_lateral() else
              [("", "Gabinete IP para el autotransformador", "und", 1, "Si va a la intemperie")])]
          if es_huawei(d) else
          [("", "Tablero FV 15 kVA 220 V IP65 con componentes", "und", 1,
            "Según diagrama unifilar")]),
        ("COMUNICACIONES", 'Coraza ¾" comunicaciones', "m", 3, ""),
        ("", 'Coraza 1" cable de baterías', "m", 2, ""),
        ("", "Cable UTP Cat 6", "m", 3, "Inversor - medidor"),
        ("", "Cable RS485 apantallado", "m", 3, "BMS / modem - medidor"),
        ("SEÑALIZACIÓN", "Kit de rótulos (A, B, H, I, J, K, L, N1, O, P, Q, S)", "und", 1,
         "Según unifilar"),
    ]  # fmt: skip


def tabla_materiales(lam, x, y, filas) -> None:
    cols = [("GRUPO", 46), ("ITEM", 10), ("DESCRIPCIÓN", 150), ("UND", 14), ("CANT.", 16),
            ("OBSERVACIÓN", 110)]  # fmt: skip
    h = 4.6
    xx = x
    for t, w in cols:
        lam.rect(xx, y - h, w, h, "CAJETIN", relleno="#d9d9d9")
        lam.texto((xx + w / 2, y - h / 2), t, 1.6, "TEXTO", "centro", negrita=True)
        xx += w
    yy = y - h
    for i, (grupo, desc, und, cant, obs) in enumerate(filas, 1):
        xx = x
        for (_, w), v in zip(cols, (grupo, i, desc, und, cant, obs), strict=True):
            lam.rect(xx, yy - h, w, h, "CAJETIN", relleno="#f4f4f4" if grupo else None)
            centro = w < 20
            neg = bool(grupo) and v == grupo
            t_, h_ = ajustar(v, w - 2, 1.45, negrita=neg)
            lam.texto(
                (xx + (w / 2 if centro else 1.2), yy - h / 2), t_, h_, "TEXTO",
                "centro" if centro else "izq_medio", negrita=neg,
            )  # fmt: skip
            xx += w
        yy -= h


def tabla_materiales_compacta(lam, x, y, filas) -> None:
    """Listado de materiales con los grupos como filas de título (para la hoja 1)."""
    cols = [("ITEM", 7), ("DESCRIPCIÓN", 96), ("UND", 9), ("CANT.", 10), ("OBS.", 28)]
    h = 3.3
    lam.texto((x, y + 2), "LISTADO DE MATERIALES", 2.0, "TEXTO", negrita=True)
    xx = x
    for t, w in cols:
        lam.rect(xx, y - h, w, h, "CAJETIN", relleno="#d9d9d9")
        lam.texto((xx + w / 2, y - h / 2), t, 1.3, "TEXTO", "centro", negrita=True)
        xx += w
    ancho = sum(w for _, w in cols)
    yy = y - h
    for i, (grupo, desc, und, cant, obs) in enumerate(filas, 1):
        if grupo:
            lam.rect(x, yy - h, ancho, h, "CAJETIN", relleno="#eeeeee")
            lam.texto((x + 1.2, yy - h / 2), grupo, 1.3, "TEXTO", "izq_medio", negrita=True)
            yy -= h
        xx = x
        for (_, w), v in zip(cols, (i, desc, und, cant, obs), strict=True):
            lam.rect(xx, yy - h, w, h, "CAJETIN")
            centro = w < 12
            tam = 1.2 if w > 30 else (0.95 if w == 28 else 1.2)
            t_, h_ = ajustar(v, w - 1.4, tam, 0.7)
            lam.texto(
                (xx + (w / 2 if centro else 0.8), yy - h / 2), t_, h_, "TEXTO",
                "centro" if centro else "izq_medio",
            )  # fmt: skip
            xx += w
        yy -= h


def _resumen(
    lam, x, y, d, mods, ancho=74, orientacion="Sur (180°), 10°", estructura="Lastrada, bloques"
) -> None:
    filas = [
        ("Módulos", f"{len(mods)} × JAM72D40-595/MB"),
        ("Potencia DC", f"{_f(d['kwp'])} kWp"),
        ("Inversor", d["inversor_modelo"]),
        ("Strings", " + ".join(f"1 × {n} mód." for n in d["strings"])),
        ("Baterías", f"{d['bat']['n']} × {d['bat']['modulo']}"),
        ("Orientación", orientacion),
        ("Estructura", estructura),
    ]
    lam.rect(x, y - 4 - len(filas) * 3.6, ancho, 4 + len(filas) * 3.6, "CAJETIN")
    lam.texto((x + ancho / 2, y - 2), "RESUMEN DEL SISTEMA", 1.7, "TEXTO", "centro", negrita=True)
    for i, (k, v) in enumerate(filas):
        yy = y - 6 - i * 3.6
        lam.texto((x + 2, yy), k, 1.4, "NOTA")
        lam.texto((x + 26, yy), v, 1.4, "TEXTO")


def _detalle_dc(lam, x, y, d, bajante="Bajante hacia balcón 2° piso") -> None:
    """Detalle DC: cadena de módulos en serie, coraza, bajante y llegada al inversor."""
    n = d["modulos"]
    lam.texto((x, y + 130), "DETALLE CABLEADO DC", 2.2, "TEXTO", negrita=True)
    strings = d.get("strings") or [n]
    ks = len(strings)
    gap = 6.0  # separación entre strings
    w = min(16.0, (110 - gap * (ks - 1)) / n - 2)
    rot = rotulos_string(strings, n)
    xg = x
    for k, ns in enumerate(strings):
        gx0 = xg
        for j_ in range(ns):
            xi = xg + j_ * (w + 2)
            idx = sum(strings[:k]) + j_
            lam.rect(xi, y + 105, w, 16, "MODULO", relleno="#b4e8b0")
            lam.texto((xi + w / 2, y + 113), rot[idx], min(1.1, (w - 0.6) / (0.84 * len(rot[idx]))),
                      "TEXTO", "centro")  # fmt: skip
            if j_:
                lam.linea((xi - 2, y + 107), (xi, y + 107), "CONTROL")
        gx1 = xg + ns * (w + 2) - 2
        lam.linea((gx0, y + 123), (gx1, y + 123), "TEXTO")
        lam.texto(((gx0 + gx1) / 2, y + 124.2), f"S1.{k + 1}.1 · {ns} mód. en serie → MPPT {k + 1}",
                  1.1, "TEXTO", "centro", negrita=True)  # fmt: skip
        # (+) desde el primer módulo y (−) desde el último, cada par a su MPPT
        xin = x - 6 + k * 10
        zp, zn = y + 101 - k * 6, y + 98 - k * 6
        lam.polilinea([(gx0, y + 107), (gx0 - 2, y + 107), (gx0 - 2, zp), (xin, zp), (xin, y + 70)],
                      "DC")  # fmt: skip
        lam.polilinea([(gx1, y + 107), (gx1 + 2, y + 107), (gx1 + 2, zn), (xin + 3, zn),
                       (xin + 3, y + 70)], "DC")  # fmt: skip
        lam.texto((xin - 0.5, y + 71), "+", 1.2, "ROJO", "der")
        lam.texto((xin + 3.5, y + 71), "−", 1.2, "ROJO")
        xg = gx1 + 2 + gap
    lam.texto((x, y + 103), "Salto de rana dentro de cada string", 1.1, "NOTA")
    lam.rect(x - 8, y + 50, 22, 20, "AC", relleno="#e9eef3")
    lam.texto((x + 3, y + 62), "INVERSOR", 1.5, "TEXTO", "centro", negrita=True)
    lam.texto((x + 3, y + 58), d["inversor_modelo"], 1.0, "TEXTO", "centro")
    for k in range(ks):
        lam.texto((x - 4.5 + k * 10, y + 67.5), f"MPPT {k + 1}", 0.9, "TEXTO", "centro")
    _caja_texto(
        lam,
        (x + 20, y + 90),
        [
            'Coraza 1" adosada a cubierta y fachada',
            "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
            bajante,
        ],
        h=1.2,
    )
    _caja_texto(
        lam,
        (x + 20, y + 70),
        [
            "Toda la estructura se equipotencializa",
            "con el cable de tierra indicado",
            "Marcación " + " / ".join(f"S1.{k + 1}.1+/-" for k in range(len(d["strings"]))),
        ],
        h=1.2,
    )
    voc = max(d["voc_tmin"])
    filas = [
        ("Strings", nombres_string(d)),
        ("Módulos por string", " + ".join(map(str, d["strings"]))),
        ("Voc a T mín.", f"{_f(voc, 1)} V"),
        ("Isc", f"{_f(d['isc'])} A"),
        ("Imp", f"{_f(d['imp'])} A"),
    ]
    lam.rect(x - 8, y + 2, 110, 4 + len(filas) * 3.6, "CAJETIN")
    lam.texto(
        (x + 47, y + 4 + len(filas) * 3.6), "CONFIGURACIÓN DC", 1.6, "TEXTO", "centro", negrita=True
    )
    for i, (k_, v) in enumerate(filas):
        yy = y + 3 + (len(filas) - i - 0.5) * 3.6
        lam.texto((x - 6, yy), k_, 1.3, "NOTA", "izq_medio")
        lam.texto((x + 40, yy), v, 1.3, "TEXTO", "izq_medio")


def _alias(c) -> str:
    from engine.planos.unifilar_casas import ALIAS_CASA

    proy, casa = _slug(c["proyecto"]), str(c["casa"])
    return next((v for (p_, k), v in ALIAS_CASA.items() if p_ in proy and casa == k), casa)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_primavera")
    p.add_argument("excel", type=Path)
    p.add_argument("--casa", required=True)
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    casas = pvsyst.leer_casas(args.excel)
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan(casas, modulo)
    sel = [
        (c, f) for c, f in zip(casas, filas, strict=True)
        if "PRIMAVERA" in _slug(c["proyecto"])
        and _slug(args.casa) in (_slug(str(c["casa"])), _slug(_alias(c)))
    ]  # fmt: skip
    if not sel:
        print("Casa no encontrada en Primavera.")
        return 1
    d = datos_casa(*sel[0], bib)
    lams = laminas(d, args.fecha, _disenador())
    ruta = a_pdf(lams, SALIDA / f"PRO-ELE-PRIMAVERA-C{_slug(str(d['casa']))}-PLANOS.pdf")
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
