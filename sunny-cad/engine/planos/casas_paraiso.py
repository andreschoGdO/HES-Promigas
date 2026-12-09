"""Planos de la vivienda Paraíso de Ciudad Jardín 2, casa 19 (Cali): teja española con perfiles.

Sobre la teja (inclinación casi nula) se instalan perfiles metálicos de muro a muro y, encima,
los rieles y los módulos (fotos del usuario). Equipos en el patio del 1° piso; la DC sigue el borde
de la cubierta y baja por la esquina de la fachada (línea verde del usuario).

Hojas: 1) localización, distribución, planta de perfiles y materiales; 2) rutas en planta;
3) esquema 3D, equipos y punto de conexión; 4) detalles: perfiles en 3D, corte y rutas ampliadas.

Geometría: captura de Google Maps con "Medir distancia" (57,61 m², 56,15 m); dos franjas de
cubierta separadas por un muro. Supuestos en `SUPUESTOS`.

Uso: python -m engine.planos.casas_paraiso <excel> [--casa 19] [--fecha AAAA-MM-DD]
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
from engine.planos.casas_porton import _caja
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
# x ≈ este, y ≈ norte; origen en la esquina suroeste de la franja oeste (Maps, giro ≈ 3°: ignorado)
FRANJA_O = (0.0, 3400.0, 0.0, 10100.0)  # franja oeste de teja: aquí van los módulos
MURO = (3400.0, 3700.0)  # muro entre las dos franjas (usuario)
FRANJA_E = (3700.0, 6900.0, 0.0, 9300.0)
ENTRANTE = (5200.0, 6900.0, 3700.0, 6700.0)  # entrante de la franja este (excluido en Maps)
Z_CUB = 3200.0  # cubierta de un piso donde van los módulos (usuario); 2 pisos solo en el patio
LOSA_SUR = 800.0  # franja de losa al borde sur (fachada); detrás, la teja española (usuario)
H_MURO = 1300.0  # muro divisorio sobre la losa/teja, donde se anclan los perfiles (usuario)
Z_PERFIL = Z_CUB + H_MURO - 250  # perfiles altos, casi a la corona de los muros (foto del usuario)
Z_LOSA_B = Z_CUB - 500  # la losa del borde está a un nivel más bajo que la teja (usuario; supuesto)
Z_MOD = Z_PERFIL + 100  # cara superior del módulo (riel + marco)
SEP = 20.0
PERFIL = 100.0  # ancho del perfil metálico (esquemático)
Z_PISO1 = 0.0
# Equipos en el patio del 1° piso, contra la fachada sur (foto del usuario)
Y_FACH = -90.0  # eje de tuberías sobre la fachada sur
EQ = {
    "baterias": (4200, 5070, -210, 0, 0, 1167),  # BHF-S15 870 × 1167 × 209
    "inversor": (5300, 5895, -235, 0, 1100, 1585),  # HP3-15KL2 595 × 485 × 235
    "tablero": (6100, 6500, -200, 0, 800, 1600),
}
EQ_19 = dict(EQ)
# Casa 20: equipos en la losa del borde, en la esquina este, contra un muro (foto del usuario)
TABLERO_PC = (3500.0, 5000.0, 1100.0, 1900.0)  # centro de la casa, llegando a la cocina (usuario)
Z_ENTRA = 2500.0  # la AC entra a la casa por encima de las puertas / cielo falso (supuesto)
X_ENTRA = 3000.0  # punto de entrada en la fachada del patio (supuesto)
ZL = Z_LOSA_B
# Casa 20: equipos en la cara este del muro central, sobre la teja de la franja este (usuario)
X_EQ20 = MURO[1] + 90.0  # eje de tuberías sobre la cara este del muro central
Y_TECHO20 = 4400.0  # la AC atraviesa la cubierta hacia el interior (supuesto)
X_TECHO20 = 4600.0
EQ_20 = {
    "baterias": (MURO[1], MURO[1] + 209, 950, 1820, Z_CUB, Z_CUB + 878.5),  # BHF 2 mód.
    "inversor": (MURO[1], MURO[1] + 235, 2000, 2595, Z_CUB + 550, Z_CUB + 1035),  # 595 × 485
    "tablero": (MURO[1], MURO[1] + 200, 2750, 3150, Z_CUB + 300, Z_CUB + 1100),
}
CASA = {"id": "19"}


def configurar(casa: str) -> None:
    """Selecciona la ubicación de equipos de la casa (19: patio; 20: losa del borde)."""
    CASA["id"] = str(casa)
    EQ.clear()
    EQ.update(EQ_20 if en_losa() else EQ_19)


def en_losa() -> bool:
    return CASA["id"] == "20"


SUPUESTOS = [
    "Cubierta según Maps (57,61 m²) a un piso (≈ 3,2 m): losa de ≈ 0,8 m al borde y después "
    "teja casi horizontal; muro divisorio de 1,3 m (usuario); perfiles a ≈ 1,05 m "
    "sobre la teja (casi a la corona del muro); losa del borde ≈ 0,5 m más baja; tablero "
    "existente en el centro de la casa (cocina), recorrido interior supuesto.",
    "Perfiles metálicos, anclajes al muro, riel y tornillería según el fabricante y la "
    "estructura existente: verificar en obra.",
]


def hilera(n: int) -> dict[str, Any]:
    """Una hilera de módulos verticales atravesados en la franja oeste (de muro a muro)."""
    x0g, x1g, y0g, y1g = FRANJA_O
    largo = n * ANCHO_MOD + (n - 1) * SEP
    y_teja = y0g + LOSA_SUR  # los módulos van solo sobre la teja
    if largo > y1g - y_teja - 60 or LARGO_MOD > x1g - x0g - 200:
        raise ValueError(f"no caben {n} módulos en la franja oeste")
    xa = x0g + (x1g - x0g - LARGO_MOD) / 2
    return {"n": n, "xa": xa, "xb": xa + LARGO_MOD, "y0": y_teja + (y1g - y_teja - largo) / 2,
            "largo": largo}  # fmt: skip


def modulos(f) -> list[tuple[float, float, float, float]]:
    p = ANCHO_MOD + SEP
    return [(f["xa"], f["y0"] + i * p, f["xb"], f["y0"] + i * p + ANCHO_MOD) for i in range(f["n"])]


def perfiles(f) -> list[float]:
    """y de los perfiles: bajo cada junta y en los extremos (uno por apoyo del módulo)."""
    p = ANCHO_MOD + SEP
    return [f["y0"] + 60] + [f["y0"] + i * p - SEP / 2 for i in range(1, f["n"])] + [
        f["y0"] + f["largo"] - 60]  # fmt: skip


def _i_interior(ac) -> int:
    """Índice del primer punto de la AC dentro de la casa (después de pasar por la fachada)."""
    if en_losa():  # entra atravesando la cubierta
        return next(i for i, q in enumerate(ac) if q[2] < Z_CUB - 1)
    i_f = next(i for i, q in enumerate(ac) if q[1] < 0)
    return next(i for i, q in enumerate(ac) if i > i_f and q[1] > 0)


def rutas(f):
    """Rutas 3D y longitudes."""
    xc = FRANJA_O[1] - 150  # junto al muro, al sur de la hilera
    zb = Z_CUB + 80
    zl = Z_LOSA_B + 80  # sobre la losa del borde (nivel inferior)
    inv, tab = EQ["inversor"], EQ["tablero"]
    xi = (inv[0] + inv[1]) / 2
    x_esq = FRANJA_E[1] - 120
    zw = Z_CUB + H_MURO + 60  # sobre la corona del muro central
    xm = (MURO[0] + MURO[1]) / 2
    xe = MURO[1] + 90  # cara este del muro
    del zb
    dc = _fusionar([
        (xc, f["y0"] - 150, Z_PERFIL), (xc, f["y0"] - 150, zw),  # caja de paso, sube a la corona
        (xm, f["y0"] - 150, zw),  # sobre la corona del muro
        (xm, 150, zw),  # por la corona del muro hacia el borde sur
        (xe, 150, zw), (xe, 150, zl),  # baja por la cara este del muro a la losa
        (x_esq, 150, zl),  # por el borde de la losa (línea verde)
        (x_esq, Y_FACH, zl), (x_esq, Y_FACH, 1900),  # baja por la esquina de la fachada
        (xi, Y_FACH, 1900), (xi, Y_FACH, inv[5]),
    ])  # fmt: skip
    if en_losa():
        xe20 = X_EQ20
        yi = (inv[2] + inv[3]) / 2
        dc = _fusionar([
            (xc, f["y0"] - 150, Z_PERFIL), (xc, f["y0"] - 150, zw),  # sube a la corona
            (xe20, f["y0"] - 150, zw),  # cruza la corona hacia la cara este
            (xe20, yi, zw), (xe20, yi, inv[5]),  # baja por la cara este al inversor
        ])  # fmt: skip
    xt = (tab[0] + tab[1]) / 2
    if en_losa():
        yt = (tab[2] + tab[3]) / 2
        ac = _fusionar([
            (X_EQ20, yt, tab[4]), (X_EQ20, yt, Z_CUB + 80),  # baja del tablero FV a la teja
            (X_TECHO20, yt, Z_CUB + 80),  # por encima de la teja de la franja este
            (X_TECHO20, Y_TECHO20, Z_CUB + 80),
            (X_TECHO20, Y_TECHO20, Z_ENTRA),  # atraviesa la cubierta (pasamuro sellado)
            (X_TECHO20, TABLERO_PC[1], Z_ENTRA), (TABLERO_PC[0], TABLERO_PC[1], Z_ENTRA),
            (TABLERO_PC[0], TABLERO_PC[1], TABLERO_PC[3]),
        ])  # fmt: skip
    else:
        ac = None
    ac = ac or _fusionar([
        (xt, Y_FACH, tab[5]), (xt, Y_FACH, Z_ENTRA), (X_ENTRA, Y_FACH, Z_ENTRA),  # por fachada
        (X_ENTRA, 300, Z_ENTRA),  # atraviesa el muro hacia el interior
        (X_ENTRA, TABLERO_PC[1], Z_ENTRA), (TABLERO_PC[0], TABLERO_PC[1], Z_ENTRA),  # interior
        (TABLERO_PC[0], TABLERO_PC[1], TABLERO_PC[3]),
    ])  # fmt: skip
    desc_dc = [
        "Sube de la caja de paso a la corona del muro central",
        "Pasa a la corona del muro",
        "Por la corona del muro hacia el borde sur",
        "Sale a la cara este del muro",
        "Baja por la cara este del muro a la losa",
        "Por el borde de la losa (fachada)",
        "Sale al borde de la fachada",
        "Baja por la esquina de la fachada al patio",
        "Horizontal por la fachada hasta el inversor",
        "Baja a la entrada DC del inversor",
    ]
    desc_ac = [
        "Sube del tablero FV por la fachada del patio",
        "Horizontal por la fachada hasta el pase",
        "Pasamuro e interior (cielo falso) hacia el centro de la casa",
        "Interior, hasta la vertical del tablero",
        "Baja al tablero existente (cocina)",
    ]
    if en_losa():
        desc_dc = [
            "Sube de la caja de paso a la corona del muro central",
            "Cruza la corona hacia la cara este",
            "Por la corona hasta la vertical del inversor",
            "Baja por la cara este del muro al inversor",
        ]
        desc_ac = [
            "Baja del tablero FV a la teja",
            "Por encima de la teja de la franja este",
            "Por la teja hacia el centro de la casa",
            "Atraviesa la cubierta (pasamuro sellado)",
            "Interior (cielo falso) hacia el tablero",
            "Interior, hasta la vertical del tablero",
            "Baja al tablero existente (cocina)",
        ]
    if len(desc_dc) != len(dc) - 1:
        desc_dc = [f"Tramo {i}" for i in range(1, len(dc))]
    if len(desc_ac) != len(ac) - 1:
        desc_ac = [f"Tramo {i}" for i in range(1, len(ac))]
    n_perf = len(perfiles(f))
    largo_perf = (FRANJA_O[1] - FRANJA_O[0]) / 1000
    riel = 2 * (f["largo"] + 120) / 1000
    L = {
        "dc_total": sum(_largos(dc)),
        "ac_total": sum(_largos(ac)),
        "dc_vertical": ((zw - inv[5]) if en_losa() else (Z_LOSA_B - 1900)) / 1000,
        "curvas_ac": len(ac) - 2,
        "ubic_bat": "Sobre la teja, contra el muro central" if en_losa()
        else "En el patio del 1° piso",
        "obs_ac": "Fachada del patio e interior hasta el centro de la casa",
        "estructura": {"fila_m": f["largo"] / 1000},
        "filas_estructura": [
            ("ESTRUCTURA PERFILES", "Perfil metálico de muro a muro (anclado al muro)", "und",
             n_perf, f"≈ {largo_perf:.1f} m c/u, bajo cada junta"),
            ("", "Kit de anclaje del perfil al muro", "und", 2 * n_perf, "2 por perfil"),
            ("", "Riel de aluminio sobre los perfiles", "m", math.ceil(riel), "2 rieles"),
            ("", "Mid clamp (con grounding)", "und", 2 * (f["n"] - 1), ""),
            ("", "End clamp (con grounding)", "und", 4, ""),
            ("", "Grounding lug para estructura", "und", 2, ""),
            ("", "Pintura anticorrosiva / galvanizado en frío", "gal", 1, "Perfiles"),
        ],
    }  # fmt: skip
    return dc, ac, desc_dc, desc_ac, L


# ------------------------------------------------------------------------------- planta
def _pol(lam, m, x0, x1, y0, y1, capa, rel=None, trazo="continuo"):
    lam.polilinea([m(q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], capa, cerrada=True,
                  relleno=rel, trazo=trazo)  # fmt: skip


def _planta(lam, m: Marco, f, rotulos=True) -> None:
    _pol(lam, m, *FRANJA_O, "CUBIERTA", "#ead7c8")
    _pol(lam, m, *FRANJA_E, "CUBIERTA", "#ead7c8")
    _pol(lam, m, FRANJA_O[0], FRANJA_E[1], 0, LOSA_SUR, "CUBIERTA", "#d0d0d0")
    if rotulos:
        lam.texto(m((5300, LOSA_SUR / 2)), "losa (borde)", 0.95, "NOTA", "centro")
    _pol(lam, m, *ENTRANTE, "NOTA", "#ffffff")
    _pol(lam, m, MURO[0], MURO[1], 0, FRANJA_O[3], "CUBIERTA", "#f4f4f4")
    _pol(lam, m, FRANJA_O[0], FRANJA_E[1], -1800, 0, "NOTA", "#eef5e8")  # patio
    for yp in perfiles(f):
        _pol(lam, m, FRANJA_O[0], FRANJA_O[1], yp - PERFIL / 2, yp + PERFIL / 2, "ESTRUCTURA",
             "#5a4636")  # fmt: skip
    for i, (x0, y0, x1, y1) in enumerate(modulos(f), 1):
        _pol(lam, m, x0, x1, y0, y1, "MODULO", "#b4e8b0")
        if rotulos:
            c = m(((x0 + x1) / 2, (y0 + y1) / 2))
            lam.texto((c[0], c[1] + 0.5), f"1.1.1.{i}", 1.1, "TEXTO", "centro", negrita=True)
            lam.texto((c[0], c[1] - 1.4), "595 Wp", 0.9, "TEXTO", "centro")
    for k, col in (("baterias", "#f0c9f0"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a")):
        x0, x1, y0, y1, *_ = EQ[k]
        _pol(lam, m, x0, x1, y0, y1, "EQUIPO", col)
    tx, ty = TABLERO_PC[:2]
    _pol(lam, m, tx - 150, tx + 150, ty - 250, ty + 250, "EQUIPO", "#ffffff")
    if rotulos:
        lam.texto(m((tx + 250, ty)), "T. existente (cocina)", 1.0, "ROJO")
    if rotulos:
        lam.texto(m((1700, 10400)), "FRANJA OESTE (módulos)", 1.2, "NOTA", "centro")
        lam.texto(m((5300, 9600)), "FRANJA ESTE", 1.2, "NOTA", "centro")
        lam.texto(m((3550, 9700)), "muro", 1.0, "NOTA", "centro", rotacion=90)
        lam.texto(m((3450, -1300)), "PATIO 1° PISO" + ("" if en_losa() else " (equipos)"),
                  1.3, "NOTA", "centro")  # fmt: skip

        lam.texto(m((6050, 5200)), "entrante", 0.95, "NOTA", "centro")


def planta_perfiles(lam, x, y, f) -> None:
    """Planta de la hilera sobre los perfiles (cotas en mm), ESC 1:100."""
    k = 1 / 100
    w = (FRANJA_O[1] - FRANJA_O[0]) * k
    for yp in perfiles(f):
        lam.rect(x + (yp - f["y0"]) * k - 0.5, y - 3, 1.0, w + 6, "ESTRUCTURA", relleno="#5a4636")
    for i in range(f["n"]):
        x0 = x + i * (ANCHO_MOD + SEP) * k
        lam.rect(x0, y + (f["xa"] - FRANJA_O[0]) * k, ANCHO_MOD * k, LARGO_MOD * k, "MODULO",
                 relleno="#b4e8b0")  # fmt: skip
    for dr in (LARGO_MOD / 4, 3 * LARGO_MOD / 4):
        yr = y + (f["xa"] - FRANJA_O[0] + dr) * k
        lam.rect(x - 0.6, yr - 0.3, (f["largo"] + 120) * k, 0.6, "ESTRUCTURA", relleno="#8b5e3c")
    lam.rect(x - 1.5, y - 4, (f["largo"]) * k + 3, 1.0, "CUBIERTA", relleno="#f4f4f4")
    lam.rect(x - 1.5, y + w + 3, (f["largo"]) * k + 3, 1.0, "CUBIERTA", relleno="#f4f4f4")
    _cota(lam, (x, y + w + 5), (x + f["largo"] * k, y + w + 5), f"{f['largo']:.0f}", off=2, h=1.1)
    p = perfiles(f)
    _cota(lam, (x + (p[1] - f["y0"]) * k, y - 5), (x + (p[2] - f["y0"]) * k, y - 5),
          f"{p[2] - p[1]:.0f}", off=-2, h=1.1)  # fmt: skip
    _cota(lam, (x - 3, y), (x - 3, y + w), f"{FRANJA_O[1] - FRANJA_O[0]:.0f}", off=2, h=1.1)
    lam.texto((x, y - 12.5), "Perfiles (oscuro) de muro a muro bajo cada junta; 2 rieles (marrón) "
              "sobre los perfiles; muros a los lados (gris claro).", 1.05, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- 3D
def _escena(lam, P, prof, f, dc, ac, fz=1.0) -> None:
    caras = []

    def cara(pts3, rel, capa="CUBIERTA"):
        c = [sum(q[i] for q in pts3) / len(pts3) for i in range(3)]
        caras.append((prof(*c), [P(*q) for q in pts3], capa, rel))

    def bloque(x0, x1, y0, y1, z0, z1, rel_lado, rel_top):
        for pts in (
            [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
            [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
            [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)],
        ):
            cara(pts, rel_lado)
        cara([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], rel_top)

    lam.polilinea([P(-1500, -3000, 0), P(8400, -3000, 0), P(8400, 11500, 0), P(-1500, 11500, 0)],
                  "NOTA", cerrada=True, relleno="#e2e8da")  # fmt: skip
    bloque(FRANJA_O[0], FRANJA_E[1], 0, LOSA_SUR, 0, Z_LOSA_B, "#f1ece3", "#d0d0d0")  # losa
    bloque(FRANJA_O[0], FRANJA_O[1], LOSA_SUR, FRANJA_O[3], 0, Z_CUB, "#f1ece3", "#cf7a55")
    bloque(FRANJA_E[0], FRANJA_E[1], LOSA_SUR, ENTRANTE[2], 0, Z_CUB, "#f1ece3", "#cf7a55")
    bloque(FRANJA_E[0], FRANJA_E[1], ENTRANTE[3], FRANJA_E[3], 0, Z_CUB, "#f1ece3", "#cf7a55")
    bloque(FRANJA_E[0], ENTRANTE[0], ENTRANTE[2], ENTRANTE[3], 0, Z_CUB, "#f1ece3", "#cf7a55")
    bloque(MURO[0], MURO[1], 0, FRANJA_O[3], Z_LOSA_B, Z_CUB + H_MURO, "#f4f4f4", "#e6e6e6")
    bloque(-150, 0, 0, FRANJA_O[3], Z_LOSA_B, Z_CUB + H_MURO, "#f4f4f4", "#e6e6e6")

    cara(
        [
            (FRANJA_O[0], 0, Z_LOSA_B + 5),
            (FRANJA_E[1], 0, Z_LOSA_B + 5),
            (FRANJA_E[1], LOSA_SUR, Z_LOSA_B + 5),
            (FRANJA_O[0], LOSA_SUR, Z_LOSA_B + 5),
        ],
        "#d0d0d0",
    )
    for _p, pts, capa, rel in sorted(caras, key=lambda c: -c[0]):
        lam.polilinea(pts, capa, cerrada=True, relleno=rel)
    # Perfiles, rieles y módulos
    prims = []

    def add(tipo, pts3, capa, rel=None):
        c = [sum(q[i] for q in pts3) / len(pts3) for i in range(3)]
        prims.append((prof(*c), tipo, [P(*q) for q in pts3], capa, rel))

    for yp in perfiles(f):
        y0, y1 = yp - PERFIL / 2, yp + PERFIL / 2
        add("p", [(0, y0, Z_PERFIL), (MURO[0], y0, Z_PERFIL), (MURO[0], y1, Z_PERFIL),
                  (0, y1, Z_PERFIL)], "ESTRUCTURA", "#4a3b2e")  # fmt: skip
        add("p", [(0, y0, Z_PERFIL - 100), (MURO[0], y0, Z_PERFIL - 100), (MURO[0], y0, Z_PERFIL),
                  (0, y0, Z_PERFIL)], "ESTRUCTURA", "#3a2e24")  # fmt: skip
    for xr in (f["xa"] + LARGO_MOD / 4, f["xa"] + 3 * LARGO_MOD / 4):
        add("l", [(xr, f["y0"] - 60, Z_PERFIL + 40), (xr, f["y0"] + f["largo"] + 60,
                  Z_PERFIL + 40)], "ESTRUCTURA")  # fmt: skip
    for x0, y0, x1, y1 in modulos(f):
        add("p", [(x0, y0, Z_MOD), (x1, y0, Z_MOD), (x1, y1, Z_MOD), (x0, y1, Z_MOD)], "MODULO",
            "#2f4f7f")  # fmt: skip
        add("l", [(x0, (y0 + y1) / 2, Z_MOD + 1), (x1, (y0 + y1) / 2, Z_MOD + 1)], "SOMBRA")
    for _p, tipo, pts, capa, rel in sorted(prims, key=lambda q: -q[0]):
        if tipo == "p":
            lam.polilinea(pts, capa, cerrada=True, relleno=rel)
        else:
            lam.polilinea(pts, capa)
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO")):  # fmt: skip
        _caja(lam, P, EQ[key], col, capa)
    tx, ty, z0, z1 = TABLERO_PC
    _caja(lam, P, (tx - 150, tx + 150, ty - 250, ty + 250, z0, z1), "#ffffff", "EQUIPO")
    tubo3d(lam, P, dc, 1.6 * fz, "#e74c3c", "DC", abrazadera_mm=1500)
    i_in = _i_interior(ac)  # primer punto dentro de la casa
    tubo3d(lam, P, ac[:i_in], 2.0 * fz, "#2e86de", "AC", abrazadera_mm=1500)
    lam.polilinea([P(*q) for q in ac[i_in - 1 :]], "AC", trazo="discontinuo")  # interior
    xc, yc, zc = dc[0]
    _caja(lam, P, (xc - 60, xc + 60, yc - 60, yc + 60, zc - 60, zc + 60), "#f4f4f4", "EQUIPO")


def isometrico(lam, area, f, dc, ac) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (-1500, 8400) for y in (-3000, 11500) for z in (0, Z_CUB + 1200)]
    P, prof, _k = _vista((x0 + 3, y0 + 3, w - 6, h - 6), esq, desde="SE")
    _escena(lam, P, prof, f, dc, ac)
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    rot = [
        (P(f["xb"] - 300, f["y0"] + f["largo"] / 2, Z_MOD), "Módulos sobre perfiles metálicos", -1),
        (P(*dc[0]), "Caja de paso, salida string S1.1.1", -1),
        (P(*dc[2]), 'DC: coraza 1" por la corona del muro central', 1),
        *(
            [(P(dc[-1][0], dc[-1][1], Z_CUB + 1200), "Baja por la cara este del muro central", 1)]
            if en_losa()
            else [
                (P(*dc[5]), "DC: por el borde de la losa", 1),
                (P(dc[6][0], dc[6][1], 2500), "Baja por la esquina de la fachada al patio", 1),
            ]
        ),
        (P(inv[1], inv[2], inv[4] + 250), "Inversor", 1),
        (P(bat[1], bat[2], bat[4] + 500), "Baterías", -1),
        (P(tab[1], tab[2], tab[4] + 400), "Tablero FV", 1),
        (P(TABLERO_PC[0], TABLERO_PC[1], 1500), "Tablero existente (centro, cocina)", -1),
    ]
    for lado, xcol in ((-1, x0 + 46), (1, x0 + w - 56)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.3, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), "Vista desde el sureste. Un piso a 3,2 m; muro 1,3 m; módulos "
              "elevados ≈ 1,15 m sobre la teja (supuestos). Sin escala.", 1.3, "NOTA")  # fmt: skip


# ------------------------------------------------------------------------------- detalles
def detalle_perfiles_3d(lam, area, f) -> None:
    """Tramo de la hilera sobre los perfiles anclados a los muros (3 módulos, uno en corte)."""
    x0, y0, w, h = area
    g = dict(f, n=3, y0=300.0, largo=3 * ANCHO_MOD + 2 * SEP)
    yl = g["y0"] + g["largo"] + 300
    marco = [(x, y, z) for x in (-400, MURO[0] + 400) for y in (-200, yl + 200)
             for z in (Z_CUB - 100, Z_CUB + H_MURO + 100)]  # fmt: skip
    P, prof, _k = _vista((x0 + 2, y0 + 8, w - 58, h - 12), marco, desde="SO")
    lam.polilinea([P(0, 0, Z_CUB), P(MURO[0], 0, Z_CUB), P(MURO[0], yl, Z_CUB), P(0, yl, Z_CUB)],
                  "CUBIERTA", cerrada=True, relleno="#d77a50")  # fmt: skip
    yt = 120.0
    while yt < yl:
        lam.polilinea([P(0, yt, Z_CUB + 20), P(MURO[0], yt, Z_CUB + 20)], "NOTA")
        yt += 240
    prims = []

    def add(tipo, pts3, capa, rel=None):
        c = [sum(q[i] for q in pts3) / len(pts3) for i in range(3)]
        prims.append((prof(*c), tipo, [P(*q) for q in pts3], capa, rel))

    for xm in (-150, MURO[0]):  # muros laterales
        add("p", [(xm, 0, Z_CUB), (xm, yl, Z_CUB), (xm, yl, Z_CUB + H_MURO),
                  (xm, 0, Z_CUB + H_MURO)], "CUBIERTA", "#efefef")  # fmt: skip
    for yp in perfiles(g):
        y0p, y1p = yp - PERFIL / 2, yp + PERFIL / 2
        add("p", [(0, y0p, Z_PERFIL), (MURO[0], y0p, Z_PERFIL), (MURO[0], y1p, Z_PERFIL),
                  (0, y1p, Z_PERFIL)], "ESTRUCTURA", "#4a3b2e")  # fmt: skip
        zq = Z_PERFIL - 100
        add("p", [(0, y0p, zq), (MURO[0], y0p, zq), (MURO[0], y0p, Z_PERFIL), (0, y0p, Z_PERFIL)],
            "ESTRUCTURA", "#3a2e24")  # fmt: skip
        for xm in (0, MURO[0]):  # ángulo de anclaje al muro
            add("p", [(xm, y0p - 40, Z_PERFIL - 300), (xm, y1p + 40, Z_PERFIL - 300),
                      (xm, y1p + 40, Z_PERFIL + 50), (xm, y0p - 40, Z_PERFIL + 50)],
                "ESTRUCTURA", "#9aa3ad")  # fmt: skip
    for xr in (g["xa"] + LARGO_MOD / 4, g["xa"] + 3 * LARGO_MOD / 4):
        add("l", [(xr, g["y0"] - 60, Z_PERFIL + 40), (xr, g["y0"] + g["largo"] + 60,
                  Z_PERFIL + 40)], "ESTRUCTURA")  # fmt: skip
    for i, (xa, ya, xb, yb) in enumerate(modulos(g)):
        cara = [(xa, ya, Z_MOD), (xb, ya, Z_MOD), (xb, yb, Z_MOD), (xa, yb, Z_MOD)]
        add("f" if i == 2 else "p", cara, "MODULO", "#3d6aa8")
    for _p, tipo, pts, capa, rel in sorted(prims, key=lambda q: -q[0]):
        if tipo == "p":
            lam.polilinea(pts, capa, cerrada=True, relleno=rel)
        elif tipo == "f":
            lam.polilinea(pts, capa, cerrada=True, trazo="discontinuo")
        else:
            lam.polilinea(pts, capa)
    _cota(lam, P(0, -100, Z_PERFIL), P(MURO[0], -100, Z_PERFIL), f"{MURO[0]:.0f} (muro a muro)",
          off=-2.5, h=1.1)  # fmt: skip
    xr = x0 + w - 54
    p = perfiles(g)
    rot = [
        (P(g["xa"] + 400, g["y0"] + 300, Z_MOD), "Módulo vertical (inclinación ≈ 0°)"),
        (P(MURO[0] / 2, p[1], Z_PERFIL), "Perfil metálico de muro a muro, bajo cada junta"),
        (P(0, p[0], Z_PERFIL - 150), "Ángulo de anclaje al muro (chazos)"),
        (P(g["xa"] + LARGO_MOD / 4, p[2] + 300, Z_PERFIL + 40), "Riel de aluminio (2)"),
        (P(MURO[0], yl - 300, Z_CUB + H_MURO), "Muro existente"),
        (P(1500, yl - 150, Z_CUB), "Teja española (sin perforar)"),
    ]
    rot.sort(key=lambda it: -it[0][1])
    y_prev = None
    for p_, t in rot:
        yq = p_[1] + 3 if y_prev is None else min(p_[1] + 3, y_prev - 6)
        y_prev = yq
        _guia(lam, p_, (xr, yq))
        _caja_texto(lam, (xr, yq + 1.5), [t], h=1.1)
    lam.texto((x0 + 2, y0 + 2), f"Tramo de 3 módulos; la hilera de {f['n']} se arma igual. Uno en "
              "corte para ver perfiles y rieles.", 1.1, "NOTA")  # fmt: skip


def corte_perfil(lam, x, y) -> None:
    """Corte transversal: muro – perfil – muro con la teja debajo, ESC 1:35."""
    k = 1 / 35
    w = MURO[0] * k
    lam.rect(x - 150 * k, y, 150 * k, (H_MURO + 300) * k, "CUBIERTA", relleno="#efefef")
    lam.rect(x + w, y, 300 * k, (H_MURO + 300) * k, "CUBIERTA", relleno="#efefef")
    lam.rect(x, y, w, 300 * k, "CUBIERTA", relleno="#e8dccb")  # estructura de la cubierta
    for i in range(int(w // 4.8)):  # teja
        xc = x + 2.4 + i * 4.8
        r = [math.radians(a) for a in range(0, 181, 30)]
        arco = [(xc + 2.4 * math.cos(t), y + 300 * k + 1.2 * math.sin(t)) for t in r]
        lam.polilinea(arco, "EQUIPO")
    zp = y + (300 + Z_PERFIL - Z_CUB) * k
    lam.rect(x, zp - 100 * k, w, 100 * k, "ESTRUCTURA", relleno="#4a3b2e")
    for xm in (x, x + w):
        lam.rect(xm - 0.3, zp - 300 * k, 0.6, 350 * k, "ESTRUCTURA", relleno="#9aa3ad")
    xa = x + (MURO[0] - LARGO_MOD) / 2 * k
    for dr in (LARGO_MOD / 4, 3 * LARGO_MOD / 4):
        lam.rect(xa + dr * k - 0.8, zp, 1.6, 40 * k, "ESTRUCTURA", relleno="#8b5e3c")
    lam.rect(xa, zp + 40 * k, LARGO_MOD * k, 35 * k, "MODULO", relleno="#3d6aa8")
    _cota(lam, (x, y - 2), (x + w, y - 2), f"{MURO[0]:.0f}", off=-2, h=1.1)
    _cota(lam, (xa, zp + 6), (xa + LARGO_MOD * k, zp + 6), f"{LARGO_MOD:.0f}", off=2, h=1.1)
    _cota(lam, (x + w + 14, y + 300 * k), (x + w + 14, zp), f"{Z_PERFIL - Z_CUB:.0f}*", off=-2,
          h=1.1)  # fmt: skip
    _caja_texto(lam, (x + w + 16, zp + 6), ["Módulo + riel sobre el perfil"], h=1.05)
    _caja_texto(lam, (x + w + 16, zp - 2), ["Perfil metálico anclado", "a los muros"], h=1.05)
    _caja_texto(lam, (x - 8, y + 6), ["Teja (sin perforar)"], h=1.05, alinear="der")
    lam.texto((x, y - 9), "* Esquemático: perfil, anclajes y alturas según el fabricante y la "
              "estructura existente.", 1.05, "NOTA")  # fmt: skip


def detalle_equipos_losa(lam, x, y, d) -> None:
    """Casa 20: alzado de la cara este del muro central con los equipos (sur a la izquierda)."""
    k = 1 / 40
    b = d["bat"]
    ya_, yb_ = 400.0, 3600.0
    z0, z1 = Z_LOSA_B, Z_CUB + H_MURO

    def px(ym, zm):
        return (x + (ym - ya_) * k, y + (zm - z0) * k)

    lam.rect(*px(ya_, z0), (yb_ - ya_) * k, (z1 - z0) * k, "CUBIERTA", relleno="#f7f7f7")
    lam.polilinea([px(ya_, Z_LOSA_B), px(LOSA_SUR, Z_LOSA_B), px(LOSA_SUR, Z_CUB),
                   px(yb_, Z_CUB)], "CUBIERTA")  # fmt: skip
    lam.rect(*px(LOSA_SUR, Z_CUB - 120), (yb_ - LOSA_SUR) * k, 120 * k, "CUBIERTA",
             relleno="#cf7a55")  # fmt: skip
    lam.texto((x + 1, y - 3.2), "Losa del borde", 1.1, "NOTA")
    lam.texto(px(2200, Z_CUB - 450), "Teja de la franja este", 1.0, "NOTA")
    lam.texto(
        (x + (yb_ - ya_) * k / 2, y + (z1 - z0) * k + 5),
        "CARA ESTE DEL MURO CENTRAL (muro 1,3 m sobre la teja)",
        1.3,
        "NOTA",
        "centro",
    )
    lam.texto((x, y + (z1 - z0) * k + 1), "← SUR", 1.0, "NOTA")

    def r(bx, col, capa, t1, t2=""):
        _x0, _x1, y0b, y1b, za, zb = bx
        q0, q1 = px(y0b, za), px(y1b, zb)
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], capa, relleno=col)
        lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2), t1, 1.1, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
        if t2:
            lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2 - 2), t2, 0.9, "TEXTO", "centro")

    r(EQ["baterias"], "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód.")
    r(EQ["inversor"], "#e9eef3", "AC", "INV.")
    r(EQ["tablero"], "#e6e6e6", "EQUIPO", "T.FV")
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    yi, yt = (inv[2] + inv[3]) / 2, (tab[2] + tab[3]) / 2
    tubo(lam, [px(yi, z1), px(yi, inv[5])], 1.1, "DC", "#f6c9c4", abrazaderas=7)
    tubo(lam, [px(yt, tab[4]), px(yt, Z_CUB + 80)], 1.5, "AC", "#cfe0f5")
    tubo(lam, [px(inv[3], Z_CUB + 800), px(tab[2], Z_CUB + 800)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(bat[3] - 150, bat[5]), px(bat[3] - 150, Z_CUB + 700), px(inv[2], Z_CUB + 700)],
         1.0, "DC", "#f6c9c4")  # fmt: skip
    W = (yb_ - ya_) * k
    _caja_texto(lam, (x + W + 3, y + (z1 - z0) * k), ['DC: coraza 1" baja desde la',
                "corona del muro al inversor"], h=1.1)  # fmt: skip
    _guia(lam, px(yi, z1 - 150), (x + W + 3, y + (z1 - z0) * k - 3))
    _caja_texto(lam, (x + W + 3, y + 14), ['AC: IMC 2" por la teja y entra',
                "por la cubierta al tablero (cocina)", "2 x [3N° 6 + 1N° 6 (N) + 1N° 8 (T)] Cu"],
                h=1.1)  # fmt: skip
    _guia(lam, px(yt, Z_CUB + 100), (x + W + 3, y + 10))
    _caja_texto(lam, (x - 2, y + 14), ["Batería Livoltek BHF sobre la teja",
                f"Inversor {d['inversor_modelo']}", "Al exterior: verificar protección IP"],
                h=1.1, alinear="der")  # fmt: skip


def detalle_equipos(lam, x, y, d) -> None:
    """Alzado de la fachada sur hacia el patio con equipos y tablero existente, ESC 1:50."""
    k = 1 / 50
    b = d["bat"]
    xa_, xb_ = 3000.0, FRANJA_E[1]

    def px(xm, zm):
        return (x + (xm - xa_) * k, y + zm * k)

    lam.rect(*px(xa_, 0), (xb_ - xa_) * k, 3200 * k, "CUBIERTA", relleno="#f7f7f7")
    lam.rect(x - 2, y - 1.2, (xb_ - xa_) * k + 4, 1.2, "CUBIERTA", relleno="#bdbdbd")
    lam.texto((x + 1, y - 3.2), "Piso del patio (1° piso)", 1.1, "NOTA")
    lam.texto((x + (xb_ - xa_) * k / 2, y + 3200 * k + 2), "FACHADA DEL PATIO · 1° PISO", 1.4,
              "NOTA", "centro")  # fmt: skip

    def r(bx, col, capa, t1, t2=""):
        x0, x1, _y0, _y1, z0, z1 = bx
        q0, q1 = px(x0, z0), px(x1, z1)
        lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], capa, relleno=col)
        lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2), t1, 1.1, "TEXTO", "centro",
                  negrita=True)  # fmt: skip
        if t2:
            lam.texto(((q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2 - 2), t2, 0.9, "TEXTO", "centro")

    r(EQ["baterias"], "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód.")
    r(EQ["inversor"], "#e9eef3", "AC", "INV.")
    r(EQ["tablero"], "#e6e6e6", "EQUIPO", "T.FV")
    tx = X_ENTRA
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    xi, xt = (inv[0] + inv[1]) / 2, (tab[0] + tab[1]) / 2
    x_esq = FRANJA_E[1] - 120
    tubo(lam, [px(x_esq, 3200), px(x_esq, 1900), px(xi, 1900), px(xi, inv[5])], 1.1, "DC",
         "#f6c9c4", abrazaderas=7)  # fmt: skip
    tubo(lam, [px(xt, tab[5]), px(xt, Z_ENTRA), px(tx, Z_ENTRA)], 1.5, "AC", "#cfe0f5",
         abrazaderas=7)  # fmt: skip
    q = px(tx, Z_ENTRA)
    lam.circulo(q, 1.0, "AC", relleno="#ffffff")
    lam.texto((q[0] - 1.5, q[1] - 3), "pasamuro → tablero existente", 1.0, "AC", "der")
    lam.texto((q[0] - 1.5, q[1] - 5), "(centro de la casa, cocina)", 1.0, "AC", "der")
    tubo(lam, [px(inv[1], 1300), px(tab[0], 1300)], 1.2, "AC", "#cfe0f5")
    tubo(lam, [px(bat[1] - 150, bat[5]), px(bat[1] - 150, 1250), px(inv[0], 1250)], 1.0, "DC",
         "#f6c9c4")  # fmt: skip
    W = (xb_ - xa_) * k
    _caja_texto(lam, (x + W + 3, y + 3200 * k), ['DC: coraza 1" baja por la', "esquina desde la "
                "cubierta"], h=1.1)  # fmt: skip
    _guia(lam, px(x_esq, 2800), (x + W + 3, y + 3200 * k - 3))
    _caja_texto(lam, (x - 2, y + 20), ['AC: IMC 2" al tablero existente',
                "2 x [3N° 6 + 1N° 6 (N) + 1N° 8 (T)] Cu"], h=1.1, alinear="der")  # fmt: skip
    _guia(lam, px(tx + 300, Z_ENTRA), (x - 2, y + 17))
    _caja_texto(lam, (x + W + 3, y + 12), ["Batería Livoltek BHF en el piso",
                f"Inversor {d['inversor_modelo']}", "Bajo la cubierta del patio"],
                h=1.1)  # fmt: skip


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    configurar(d["casa"])
    f = hilera(d["modulos"])
    dc, ac, desc_dc, desc_ac, L = rutas(f)
    obra = distancias(d["proyecto"], str(d["casa"]))  # DC / AC lineales de obra (usuario)
    if obra:
        L["dc_total"], L["ac_total"] = obra
    conj = json.loads((INSUMOS / "paraiso.json").read_text(encoding="utf-8"))
    titulo = f"CASA {d['casa']} - PARAÍSO DE CIUDAD JARDÍN 2"
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp) y un inversor "
        f"{d['inversor_modelo']}.",
        f"Una hilera de {f['n']} módulos verticales sobre perfiles metálicos de muro a muro en la "
        "franja oeste, inclinación ≈ 0°; la teja no se perfora.",
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 4
    todo = box(-1500, -2500, 8000, 11000)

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
    iw = 52
    lam.imagen(INSUMOS / "paraiso_maps.png", 14, 196, iw, iw * 542 / 520)
    lam.rect(14, 196, iw, iw * 542 / 520, "CAJETIN")
    lam.imagen(INSUMOS / "paraiso_perfiles.jpg", 70, 196, 40, 30)
    lam.rect(70, 196, 40, 30, "CAJETIN")
    _titulo_vista(lam, 14, 190, 1, "Medición en Maps y perfiles (referencia)")
    lam.texto((22, 185.5), f"Conjunto: {conj['lat']:.5f}, {conj['lon']:.5f} · Cali · 57,61 m²",
              1.4, "NOTA")  # fmt: skip
    _resumen(lam, 14, 180, d, modulos(f), ancho=96, orientacion="Horizontal (≈ 0°)",
             estructura="Perfiles metálicos + riel")  # fmt: skip
    m = Marco(todo, (118, 100, 132, 152), n_opciones=(75, 100))
    _planta(lam, m, f)
    _norte(lam, 246, 248)
    _escala(lam, 120, 100, m.n)
    _titulo_vista(lam, 120, 94, 2, "Distribución de módulos", f"ESC 1:{m.n}")
    planta_perfiles(lam, 20, 92, f)
    _titulo_vista(lam, 14, 146, 3, "Planta de perfiles y rieles", "ESC 1:100 (cotas en mm)")
    tabla_materiales_compacta(lam, 256, 250, materiales_obra(d, L))
    cerrar(lam, ["Materiales: cableado y canalización sobre la ruta 3D + 10 % de reserva."])

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = Marco(todo, (14, 66, 256, 182), n_opciones=(50, 75, 100))
    _planta(lam, m, f)

    def en_planta(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    pb = (X_EQ20, (EQ["inversor"][2] + EQ["inversor"][3]) / 2) if en_losa() else (
        FRANJA_E[1] - 120, Y_FACH)  # fmt: skip
    reservar(lam, [m(dc[0][:2]), m(pb)])
    ruta_planta(lam, m, en_planta(dc), "DC", "#f6c9c4", "DC-", pos=0.3)
    i_in = _i_interior(ac)
    ruta_planta(lam, m, [(q[0], q[1] - 250) for q in en_planta(ac[:i_in])], "AC", "#cfe0f5",
                "AC-", pos=0.7)  # fmt: skip
    interior = [m(q[:2]) for q in ac[i_in - 1 :]]
    lam.polilinea(interior, "AC", trazo="discontinuo")
    lam.texto((interior[-1][0] + 2, interior[-1][1] - 2.5), "AC por el interior (punteado)", 1.0,
              "AC")  # fmt: skip
    caja_paso(lam, m(dc[0][:2]), 2.4)
    pb = (X_EQ20, (EQ["inversor"][2] + EQ["inversor"][3]) / 2) if en_losa() else (
        FRANJA_E[1] - 120, Y_FACH)  # fmt: skip
    lam.circulo(m(pb), 1.6, "DC")
    lam.texto(m(pb), "↓", 1.6, "DC", "centro", negrita=True)
    _norte(lam, 258, 248)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" adosada a la cubierta y al muro, soportes c/ 1,5 m',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        ("Por la corona del muro central y baja por su cara este (↓)" if en_losa()
         else "Cruza el muro central, sigue el borde y baja por la esquina (↓)"),
        f"Longitud total DC: {L['dc_total']:.1f} m{' (lineal de obra)' if obra else ''}",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 80), [
        "RUTA AC (azul)", ('IMC 2" por la teja y entra por la cubierta' if en_losa()
                           else 'IMC 2" por la fachada del patio'),
        "2 x [3N° 6 AWG (F) + 1N° 6 (N) + 1N° 8 (T)] Cu",
        "Entra a la casa y llega al tablero (centro, cocina)",
        f"Longitud total AC: {L['ac_total']:.1f} m{' (lineal de obra)' if obra else ''}",
    ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, "Baja por la cara este del muro central" if en_losa()
                else "Por el borde y baja por la esquina al patio")  # fmt: skip
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Esquema 3D, ubicación de equipos y punto de conexión")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS Y PUNTO DE CONEXIÓN · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    isometrico(lam, (14, 58, 200, 186), f, dc, ac)
    _titulo_vista(lam, 16, 248, 1, "Esquema 3D de rutas DC (rojo) y AC (azul)", "SIN ESCALA")
    if en_losa():
        detalle_equipos_losa(lam, 262, 176, d)
        _titulo_vista(lam, 222, 248, 2, "Equipos en la cara este del muro central", "ESC 1:40")
        lam.imagen(INSUMOS / "paraiso20_equipos.png", 222, 92, 34, 34 * 261 / 195)
        lam.rect(222, 92, 34, 34 * 261 / 195, "CAJETIN")
        lam.texto((222, 88), "Referencia de equipos en muro (foto)", 1.1, "NOTA")
    else:
        detalle_equipos(lam, 262, 176, d)
        _titulo_vista(lam, 222, 248, 2, "Equipos en el patio del 1° piso", "ESC 1:50")
        lam.imagen(INSUMOS / "paraiso19_ruta.png", 222, 92, 70, 70 * 438 / 576)
        lam.rect(222, 92, 70, 70 * 438 / 576, "CAJETIN")
        lam.texto((222, 88), "Ruta DC (verde) por el borde y la esquina (foto del usuario)", 1.1,
                  "NOTA")  # fmt: skip
        lam.imagen(INSUMOS / "paraiso19_equipos.png", 300, 92, 34, 34 * 262 / 198)
        lam.rect(300, 92, 34, 34 * 262 / 198, "CAJETIN")
        lam.texto((300, 88), "Referencia de equipos en el patio", 1.1, "NOTA")
    _titulo_vista(lam, 222, 152, 3, "Fotos de referencia", "")
    cerrar(lam, ["Alimentador AC en 6 AWG Cu hasta el punto final del tablero de conexión."])

    # --- Hoja 4 ----------------------------------------------------------------------------
    lam = nueva(4, "DET", "Detalles de estructura con perfiles y rutas DC / AC")
    lam.texto((14, 258), f"DETALLES CONSTRUCTIVOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, "Perfiles metálicos de muro a muro", "SIN ESCALA (cotas en mm)")
    detalle_perfiles_3d(lam, (14, 150, 214, 92), f)
    _titulo_vista(lam, 234, 248, 2, "Corte muro – perfil – muro", "ESC 1:35 (esquemático)")
    corte_perfil(lam, 245, 190)

    def escena(lam_, P, prof, fz):
        _escena(lam_, P, prof, f, dc, ac, fz)

    def vista(area, pts):
        return _vista(area, pts, desde="SE")

    _titulo_vista(lam, 16, 146, 3, "Ruta DC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(
        lam,
        (14, 58, 196, 84),
        dc,
        desc_dc,
        "dc",
        vista,
        escena,
        NOTAS_RUTA["dc"],
        obra=obra and obra[0],
    )
    _titulo_vista(lam, 214, 146, 4, "Ruta AC ampliada (tramos y curvas)", "SIN ESCALA")
    detalle_ruta(lam, (212, 58, 196, 84), ac, desc_ac, "ac", vista, escena, [
        'C1 a C{nc}: {nc} curvas IMC 2" de 90° (fabricadas).',
        "Abrazaderas cada 1,5 m y a 30 cm de cada curva.",
        "Tubo adosado a la fachada (no en el aire).",
        "Recorrido interior y tablero: verificar en obra.",
    ], obra=obra and obra[1])  # fmt: skip
    cerrar(lam, [
        "Longitudes de tramo medidas sobre el eje de la tubería en el modelo 3D (sin reserva).",
        "Los perfiles se anclan a los muros; no se perfora la teja.",
    ])  # fmt: skip
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_paraiso")
    p.add_argument("excel", type=Path)
    p.add_argument("--casa", default="19")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    bib = validar.cargar_biblioteca()
    casas = pvsyst.leer_casas(args.excel)
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan(casas, modulo)
    sel = [(c, fl) for c, fl in zip(casas, filas, strict=True)
           if _slug(c["proyecto"]) == _slug("PARAISO DE CIUDAD JARDIN 2")
           and _slug(str(c["casa"])) == _slug(args.casa)]  # fmt: skip
    if not sel:
        print("Casa no encontrada en Paraíso de Ciudad Jardín 2.")
        return 1
    d = datos_casa(*sel[0], bib)
    lams = laminas(d, args.fecha, _disenador())
    ruta = a_pdf(lams, SALIDA / f"PRO-ELE-PARAISO-C{_slug(args.casa)}-PLANOS.pdf")
    print(ruta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
