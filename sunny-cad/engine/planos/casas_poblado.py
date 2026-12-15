"""Planos de la casa 13 del conjunto Poblado Villa Campestre (Puerto Colombia, Atlántico).

La cubierta de la franja este es de teja de fibrocemento y no recibe carga: los 8 módulos van sobre
una estructura elevada tipo carport de acero galvanizado, con columnas ancladas a las coronas de
los muros a cada lado de la franja (usuario). Equipos DEYE en la fachada este (patio), como en el
plano de ejemplo del usuario (Revit): DC de 8 m que baja por la fachada y AC de 20 m hasta el
punto de conexión.

Hojas: 1) localización, distribución de módulos y materiales; 2) rutas DC y AC; 3) alzado de la
fachada con los equipos y esquema 3D; 4) estructura carport: planta, cortes y lista de elementos;
5) detalles de la estructura: anclaje, unión viga–columna, fijación del riel y 3D.

La casa no está en el Excel de seguimiento: sus datos vienen de la fila que envió el usuario
(`CASA`); las coordenadas (aproximadas) se leen de `unifilares/privado/insumos/poblado.json`.

Uso: python -m engine.planos.casas_poblado [--fecha AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from typing import Any

from shapely.geometry import box

from engine import validar
from engine.planos import cajetin
from engine.planos import casas_primavera as cp
from engine.planos import unifilar_casas as uc
from engine.planos.casas_primavera import (
    ANCHO_MOD,
    INSUMOS,
    LARGO_MOD,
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
)
from engine.simulacion import pvsyst

# Fila del usuario (no está en el Excel de seguimiento), 2026-12-15
CASA = {
    "ciudad": "PUERTO COLOMBIA",
    "proyecto": "POBLADO VILLA CAMPESTRE",
    "casa": "13",
    "inversor": "DEYE 15 kW",
    "tipo": "Trifasico",
    "modulos": 8,
    "baterias": 4,
    "bms": 1,
    "smartguard": "N/A",
    "kwp_excel": 4.76,
}

# ------------------------------------------------------------------------------- vivienda (mm)
# x al este, y al norte, origen en la esquina suroeste. De oeste a este (foto y mediciones del
# usuario en Maps, área y perímetro): teja oeste, losa del piso superior y teja este (paneles), las
# dos tejas iguales (≈ 8,05 × 3,17 m) y la losa ≈ 7,15 × 2,76 m alineada al norte; al norte, la
# losa de cubierta con los aires. Niveles del plano de ejemplo.
D_T = 8050.0  # largo de las tejas (norte–sur)
A_F = 3170.0  # ancho de cada teja
A_LS, L_LS = 2760.0, 7150.0  # losa del piso superior: ancho y largo
D_N = 2400.0  # losa de los aires al norte de las tejas (foto del dron; supuesto)
D_C = D_T + D_N  # fondo de la casa
W_C = 2 * A_F + A_LS  # ancho de la casa
E_M = 150.0  # espesor de los muros
X_F0 = W_C - A_F - E_M  # muro del volumen del piso superior hacia la teja este
Y_LS0 = D_T - L_LS  # la losa empieza ≈ 0,9 m detrás de la fachada (alineada al norte)
Z_N2, Z_CUB = 3000.0, 6000.0  # nivel 2 y nivel de cubierta (ejemplo)
Z_PR = 6300.0  # corona de los muros a los lados de la franja (supuesto)
Z_FIB = 6050.0  # teja de fibrocemento (esquemática)
# Al oeste de la franja, el volumen del piso superior con su losa ≈ 1 m sobre la teja (foto del
# usuario). Carport sin inclinación, a nivel de esa losa (usuario): las vigas se apoyan al oeste
# sobre el borde de la losa y al este en columnas sobre la corona del muro de la fachada.
Z_LS = 7000.0  # losa del piso superior (≈ 1 m sobre la teja; supuesto)
X_LS = X_F0 + E_M  # borde este de la losa del piso superior (cara hacia la teja este)
APOYO = 300.0  # apoyo de cada viga sobre la losa
# Carport: módulos verticales (largo de 2278 mm de este a oeste) en una fila a lo largo de la
# franja, horizontales (usuario)
INCL = 0.0
TAN, COS = math.tan(math.radians(INCL)), math.cos(math.radians(INCL))
N_MOD = 8
SEP = 20.0
L_FILA = (N_MOD * ANCHO_MOD + (N_MOD - 1) * SEP) * COS  # en planta
Y0 = 300.0  # la fila empieza 0,3 m detrás de la fachada y pasa ≈ 1,2 m sobre la losa de los aires
XC = (X_LS + W_C) / 2  # eje entre el borde de la losa y la fachada este
X_COL = (W_C - E_M / 2,)  # eje de columnas sobre la corona del muro de la fachada este
N_LOSA = 6  # pórticos apoyados en la losa del piso superior (P1–P6)
P_Y = [Y_LS0 + 100 + i * (L_LS - 200) / (N_LOSA - 1) for i in range(N_LOSA)]
P_Y.append(Y0 + L_FILA - 200)  # P7 sobre la losa de los aires (dos columnas)
N_P = len(P_Y)
COL, E_COL = 100.0, 3.0  # tubo cuadrado 100 × 100 × 3 mm
H_VIGA, B_VIGA = 150.0, 50.0  # perfil C 150 × 50 × 3 mm (vigas transversales)
H_AMARRE = 100.0  # perfil C 100 × 50 × 2 mm (amarres longitudinales)
H_RIEL = 40.0  # riel de aluminio (esquemático)
X_RIEL = (XC - LARGO_MOD / 4, XC + LARGO_MOD / 4)  # rieles a 1/4 del largo del módulo
PLATINA = (150.0, 300.0, 9.5)  # platina base: ancho (muro) × largo × espesor
PASO_PERNO = (90.0, 220.0)  # pernos de anclaje: entre ejes (a lo ancho, a lo largo)


def base(y: float) -> float:
    """Apoyo de las columnas: corona del muro este (tejas) o losa de los aires (al norte)."""
    return Z_CUB if y > D_T else Z_PR


def h_col(y: float) -> float:
    return z_cab(y) - base(y)


def z_cab(y: float) -> float:
    """Cara inferior de la viga (cabeza de la columna): sobre la platina P3 en la losa."""
    return Z_LS + PLATINA[2] + (y - P_Y[0]) * TAN


def z_mod(y: float) -> float:
    """Cara inferior de los módulos (sobre los rieles) en la ordenada y."""
    return z_cab(y) + H_VIGA + H_RIEL


# Fachada este (patio), vista desde el este: el sur a la izquierda. Posiciones del ejemplo.
VENT = (450.0, 3430.0, 1500.0, 2700.0)  # ventana (y0, y1, z0, z1)
PUERTAS = [(5850.0, 7900.0, 0.0, 2300.0), (8150.0, 9850.0, 0.0, 2300.0)]
# DEYE SUN-15K (ficha: 408 × 678 × 247 mm); torre GB-L de 4 módulos (540 mm de ancho, 220 mm por
# módulo, ficha) + BMS esquemático; tablero FV esquemático (400 × 600 × 200 mm)
EQ = {
    "inversor": (W_C, W_C + 247, 4250.0, 4658.0, 1500.0, 2178.0),
    "baterias": (W_C, W_C + 400, 4400.0, 4940.0, 0.0, 4 * 220 + 200.0),
    "tablero": (W_C, W_C + 200, 5050.0, 5450.0, 1500.0, 2100.0),
}
X_T = W_C + 60  # eje de las tuberías sobre la fachada
AIRES = [800.0, 2000.0, 3200.0, 5600.0, 6800.0, 8000.0]  # condensadoras (foto; esquemáticas)
Y_DC = P_Y[2] + 90  # la DC baja por la cara norte de la columna del tercer pórtico
Y_IN = EQ["inversor"][2] + 100  # entrada DC por debajo del inversor
Y_BAT = 4450.0  # coraza baterías → inversor
Y_TAB = 5250.0  # salida AC por encima del tablero
SUPUESTOS = [
    "Tejas de 8,05 × 3,17 m y losa de 7,15 × 2,76 m (Maps); losa de los aires de 2,4 m al norte; "
    "corona del muro este a 6,3 m y losa del piso superior a 7,0 m: verificar en obra.",
    "Estructura carport: predimensionamiento. Verificar perfiles, anclajes y la capacidad de la "
    "corona y del borde de la losa (viento de la costa) con un ingeniero estructural antes de "
    "fabricar.",
]


def modulos() -> list[tuple[float, float, float, float]]:
    paso = (ANCHO_MOD + SEP) * COS
    return [(XC - LARGO_MOD / 2, Y0 + i * paso, XC + LARGO_MOD / 2, Y0 + i * paso + ANCHO_MOD * COS)
            for i in range(N_MOD)]  # fmt: skip


VANOS_R = (0, N_LOSA - 2)  # vanos con riostras en X (extremos sobre la corona)


def x_viga(y: float) -> float:
    """Extremo oeste de la viga: sobre la losa (P3) o sobre la columna oeste de P7."""
    return X_LS - APOYO if y < D_T else X_LS


def estructura() -> dict[str, Any]:
    """Elementos de la estructura con sus longitudes (mm) para la lista y los planos."""
    cols = [(X_COL[-1], y, h_col(y)) for y in P_Y] + [(X_LS + COL, P_Y[-1], h_col(P_Y[-1]))]
    l_amarre = (P_Y[-1] - P_Y[0] + COL) / COS
    l_riel = (L_FILA + 120) / COS
    vano = P_Y[1] - P_Y[0]
    diag = [math.hypot(vano, (h_col(P_Y[i]) + h_col(P_Y[i + 1])) / 2) for i in VANOS_R]
    return {
        "columnas": cols,
        "l_amarre": l_amarre,
        "l_riel": l_riel,
        "vano": vano,
        "l_diag": max(diag),
        "n_diag": len(X_COL) * 2 * 2,  # ejes × 2 vanos extremos × 2 diagonales
        "l_viga": W_C - (X_LS - APOYO),
        "l_viga7": W_C - X_LS,
    }


ELEMENTOS = [
    # (marca, descripción, perfil)
    ("C1", "Columna", "Tubo cuadrado 100×100×3 mm galvanizado"),
    ("V1", "Viga transversal (pórtico)", "Perfil C 150×50×3 mm galvanizado"),
    ("A1", "Amarre longitudinal", "Perfil C 100×50×2 mm galvanizado"),
    ("R1", "Riostra en X (vanos extremos)", 'Ángulo 1½"×1½"×⅛" galvanizado'),
    ("P1", "Platina base", 'Platina 150×300×9,5 mm (3/8") galvanizada'),
    ("P2", "Platina de cabeza", "Platina 150×150×9,5 mm soldada a C1"),
    ("P3", "Platina de apoyo en la losa", "Platina 150×300×9,5 mm galvanizada"),
    ("RL", "Riel de módulos", "Riel de aluminio (fabricante)"),
]


def lista_elementos() -> list[tuple[str, str, str, int, str]]:
    e = estructura()
    hs = sorted({round(h) for _, _, h in e["columnas"]})
    return [
        ("C1", "Columna", "Tubo 100×100×3", len(e["columnas"]),
         f"h = {hs[0]}…{hs[-1]} mm (+ 9,5 de platinas)"),
        ("V1", "Viga transversal", "C 150×50×3", N_P,
         f"L = {e['l_viga']:.0f} (P1–P6), {e['l_viga7']:.0f} mm (P7)"),
        ("A1", "Amarre longitudinal", "C 100×50×2", len(X_COL), f"L = {e['l_amarre']:.0f} mm"),
        ("R1", "Riostra en X", "L 1½\"×⅛\"", e["n_diag"], f"L ≈ {e['l_diag']:.0f} mm"),
        ("P1", "Platina base", "150×300×9,5", len(e["columnas"]), "4 anclajes químicos ½\""),
        ("P2", "Platina de cabeza", "150×150×9,5", len(e["columnas"]), "4 pernos ½\" a V1"),
        ("P3", "Platina de apoyo", "150×300×9,5", N_LOSA, "Sobre la losa: 2 anclajes + 2 pernos"),
        ("RL", "Riel de aluminio", "Fabricante", 2, f"L = {e['l_riel']:.0f} mm"),
    ]  # fmt: skip


def rutas():
    """Rutas 3D (mm) y longitudes. DC de la caja de paso bajo los módulos, baja por la columna del
    tercer pórtico (este) a la corona, pasa a la fachada, baja y entra por debajo al inversor; AC
    del tablero FV sube al nivel 2 (3 m) y sigue por la fachada hacia el norte (punto de
    conexión, 20 m lineales de obra)."""
    xce = X_COL[-1]
    zc = z_cab(Y_DC) - 80
    inv, tab = EQ["inversor"], EQ["tablero"]
    dc = _fusionar([
        (xce, Y_DC, zc),  # caja de paso en el amarre, bajo los módulos
        (xce, Y_DC, Z_PR + 60),  # baja por la columna
        (X_T, Y_DC, Z_PR + 60),  # pasa la corona hacia la fachada
        (X_T, Y_DC, 1400.0),  # baja por la fachada
        (X_T, Y_IN, 1400.0), (X_T, Y_IN, inv[4]),  # entra por debajo al inversor
    ])  # fmt: skip
    ac = _fusionar([
        (X_T, Y_TAB, tab[5]), (X_T, Y_TAB, Z_N2),  # sube del tablero FV al nivel 2
        (X_T, D_C, Z_N2),  # por la fachada hacia el norte
        (X_T, D_C + 400, Z_N2),  # continúa hacia el P.C. (lineal de obra)
    ])  # fmt: skip
    enlace = [(X_T, 4550.0, inv[4]), (X_T, 4550.0, 1350.0), (X_T, 5150.0, 1350.0),
              (X_T, 5150.0, tab[4])]  # fmt: skip
    desc_dc = [
        "Caja de paso bajo los módulos; baja por la columna",
        "Pasa la corona hacia la fachada",
        "Baja por la fachada este",
        "Bajo el inversor",
        "Entra por debajo al inversor",
    ]
    desc_ac = [
        "Sube del tablero FV al nivel 2",
        "Por la fachada a 3 m hacia el norte",
        "Continúa hacia el punto de conexión",
    ]
    if len(desc_dc) != len(dc) - 1:
        desc_dc = [f"Tramo {i}" for i in range(1, len(dc))]
    if len(desc_ac) != len(ac) - 1:
        desc_ac = [f"Tramo {i}" for i in range(1, len(ac))]
    e = estructura()
    n_col = len(e["columnas"])
    L = {
        "dc_total": sum(_largos(dc)),
        "ac_total": sum(_largos(ac)) + sum(_largos(enlace)),
        "dc_vertical": (Z_PR - 1400) / 1000,
        "curvas_ac": 3,
        "ubic_bat": "En el patio, contra la fachada este",
        "obs_ac": "Fachada este a 3 m y hasta el P.C.",
        "estructura": {"fila_m": L_FILA / 1000},
        "filas_estructura": [
            ("ESTRUCTURA CARPORT", "Columna tubo cuadrado 100×100×3 mm galvanizado (C1)", "m",
             math.ceil(sum(h for *_, h in e["columnas"]) / 1000 * 1.1), f"{n_col} columnas"),
            ("", "Viga perfil C 150×50×3 mm galvanizado (V1)", "m",
             math.ceil(((N_P - 1) * e["l_viga"] + e["l_viga7"]) / 1000 * 1.05),
             f"{N_P} pórticos"),
            ("", "Amarre perfil C 100×50×2 mm galvanizado (A1)", "m",
             math.ceil(len(X_COL) * e["l_amarre"] / 1000 * 1.05), "Eje de columnas"),
            ("", "Riostra ángulo 1½\"×1½\"×⅛\" galvanizado (R1)", "m",
             math.ceil(e["n_diag"] * e["l_diag"] / 1000 * 1.1), "Vanos extremos, en X"),
            ("", "Platina base 150×300×9,5 mm galvanizada (P1)", "und", n_col, ""),
            ("", "Platina de cabeza 150×150×9,5 mm (P2)", "und", n_col, "Soldada a la columna"),
            ("", "Platina de apoyo 150×300×9,5 mm sobre la losa (P3)", "und", N_LOSA, ""),
            ("", "Anclaje químico varilla ½\" × 150 mm + epóxico", "und", 4 * n_col + 2 * N_LOSA,
             "Corona y losas de concreto"),
            ("", "Perno ½\" × 1½\" grado 5 galvanizado con tuerca y arandelas", "und",
             4 * n_col + 2 * N_LOSA + 2 * n_col + 4 * e["n_diag"], "Vigas, amarres y riostras"),
            ("", "Riel de aluminio para módulos", "m", math.ceil(2 * e["l_riel"] / 1000),
             "2 rieles"),
            ("", "Fijación riel – viga (L-foot / grapa)", "und", 2 * N_P, ""),
            ("", "Mid clamp (con grounding)", "und", 2 * (N_MOD - 1), ""),
            ("", "End clamp (con grounding)", "und", 4, ""),
            ("", "Grounding lug para estructura", "und", 2, "Tierra de la estructura"),
            ("", "Galvanizado en frío (retoque de soldaduras y cortes)", "und", 1, "Galón"),
        ],
    }  # fmt: skip
    return dc, ac, enlace, desc_dc, desc_ac, L


# ------------------------------------------------------------------------------- planta
def _planta(lam, m: Marco, rotulos=True) -> None:
    def rect(x0, x1, y0, y1, capa, rel, trazo="continuo"):
        lam.polilinea([m(q) for q in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], capa,
                      cerrada=True, relleno=rel, trazo=trazo)  # fmt: skip

    rect(0, W_C, 0, D_C, "CUBIERTA", "#eceae4")  # losa de cubierta (aires al norte)
    rect(0, A_F, 0, D_T, "CUBIERTA", "#d6d2c8")  # teja oeste
    rect(X_LS, W_C, 0, D_T, "CUBIERTA", "#d6d2c8")  # teja este (paneles)
    rect(A_F, X_LS, Y_LS0, D_T, "CUBIERTA", "#c9c4ba")  # losa del piso superior
    rect(W_C, W_C + 3000, 0, D_C, "NOTA", "#eef5e8")  # patio
    for x0 in (0, W_C - E_M):
        rect(x0, x0 + E_M, 0, D_T, "CUBIERTA", "#bdbdbd")
    for xa in AIRES:
        rect(xa, xa + 800, D_C - 900, D_C - 600, "NOTA", "#ffffff")
    for i, (x0, y0, x1, y1) in enumerate(modulos(), 1):
        rect(x0, x1, y0, y1, "MODULO", "#b4e8b0")
        if rotulos:
            c = m(((x0 + x1) / 2, (y0 + y1) / 2))
            lam.texto((c[0], c[1] + 0.6), f"1.1.1.{i}", 1.1, "TEXTO", "centro", negrita=True)
            lam.texto((c[0], c[1] - 1.4), "595 Wp", 0.9, "TEXTO", "centro")
    for x, y, _ in estructura()["columnas"]:
        rect(x - COL / 2, x + COL / 2, y - COL / 2, y + COL / 2, "ESTRUCTURA", "#8b5e3c")
    for k, col in (("baterias", "#f0c9f0"), ("inversor", "#bfe3f7"), ("tablero", "#4a4a4a")):
        x0, x1, y0, y1, *_ = EQ[k]
        rect(x0, x1, y0, y1, "EQUIPO", col)
    if rotulos:
        cx = (A_F + X_LS) / 2
        lam.texto(m((cx, D_T / 2 + 400)), "LOSA", 1.2, "NOTA", "centro", negrita=True)
        lam.texto(m((cx, D_T / 2 - 400)), "+7,00", 1.1, "NOTA", "centro")
        lam.texto(m((A_F / 2, D_T / 2)), "TEJA", 1.2, "NOTA", "centro", negrita=True)
        lam.texto(m((W_C / 2, D_C - 1500)), "LOSA DE LOS AIRES (+6,00)", 1.1, "NOTA", "centro")
        lam.texto(m((W_C + 1500, D_C / 2)), "PATIO", 1.3, "NOTA", "centro", negrita=True)
        lam.texto(m((XC + 600, -700)), "Carport horizontal (nivel de la losa)", 1.1, "NOTA",
                  "centro")  # fmt: skip
        lam.texto(m((W_C / 2, -1500)), "FACHADA PRINCIPAL (VÍA) · SUR", 1.3, "NOTA", "centro")


# ------------------------------------------------------------------------------- 3D
def _carport(lam, P, f=1.0, modulos_=True) -> None:
    """Columnas, vigas, amarres, riostras, rieles y módulos (de atrás hacia adelante, desde SE)."""
    e = estructura()
    for x in X_COL:  # riostras en X de los vanos extremos (detrás de las columnas)
        for i in VANOS_R:
            ya, yb = P_Y[i], P_Y[i + 1]
            lam.linea(P(x, ya, base(ya)), P(x, yb, z_cab(yb)), "ESTRUCTURA")
            lam.linea(P(x, yb, base(yb)), P(x, ya, z_cab(ya)), "ESTRUCTURA")
    for y in sorted(P_Y, reverse=True):  # del norte (atrás) al sur
        for x in sorted({c[0] for c in e["columnas"] if c[1] == y}):
            caja3d(lam, P, (x - COL / 2, x + COL / 2, y - COL / 2, y + COL / 2, base(y), z_cab(y)),
                   "#9aa3ab", "ESTRUCTURA")  # fmt: skip
        if y < D_T:
            caja3d(lam, P, (X_LS - APOYO, X_LS, y - PLATINA[1] / 2, y + PLATINA[1] / 2, Z_LS,
                            z_cab(y)), "#555555", "ESTRUCTURA")  # P3 sobre la losa  # fmt: skip
        caja3d(lam, P, (x_viga(y), W_C, y - B_VIGA / 2, y + B_VIGA / 2, z_cab(y),
                        z_cab(y) + H_VIGA), "#b7bec5", "ESTRUCTURA")  # fmt: skip
    for x in X_COL:  # amarres longitudinales bajo las vigas, por la cara interior de las columnas
        xi = x + (COL / 2 + 25) * (1 if x < XC else -1)
        lam.polilinea([P(xi, P_Y[0] - COL / 2, z_cab(P_Y[0]) - H_AMARRE),
                       P(xi, P_Y[-1] + COL / 2, z_cab(P_Y[-1]) - H_AMARRE),
                       P(xi, P_Y[-1] + COL / 2, z_cab(P_Y[-1])), P(xi, P_Y[0] - COL / 2,
                       z_cab(P_Y[0]))], "ESTRUCTURA", cerrada=True, relleno="#c9ced3")  # fmt: skip
    ya, yb = Y0 - 60, Y0 + L_FILA + 60
    for xr in X_RIEL:
        lam.polilinea([P(xr - 20, ya, z_mod(ya) - H_RIEL), P(xr - 20, yb, z_mod(yb) - H_RIEL),
                       P(xr - 20, yb, z_mod(yb)), P(xr - 20, ya, z_mod(ya))], "ESTRUCTURA",
                      cerrada=True, relleno="#d9d9d9")  # fmt: skip
    if not modulos_:
        _ = e
        return
    for x0, y0, x1, y1 in modulos():
        za, zb = z_mod(y0) + 35, z_mod(y1) + 35
        lam.polilinea([P(x0, y0, za), P(x1, y0, za), P(x1, y1, zb), P(x0, y1, zb)], "MODULO",
                      cerrada=True, relleno="#2f4f7f")  # fmt: skip
        lam.linea(P(XC, y0, za + 1), P(XC, y1, zb + 1), "SOMBRA")


def _escena(lam, P, prof, dc, ac, enlace, f=1.0) -> None:
    """Vista desde el sureste: losa de cubierta, franja, fachadas sur y este, equipos y carport."""
    lam.polilinea([P(-1000, -1500, 0), P(W_C + 3500, -1500, 0), P(W_C + 3500, D_C + 1500, 0),
                   P(-1000, D_C + 1500, 0)], "NOTA", cerrada=True, relleno="#e2e8da")  # fmt: skip

    def cara(pts3, rel, capa="CUBIERTA"):
        lam.polilinea([P(*q) for q in pts3], capa, cerrada=True, relleno=rel)

    cara([(0, D_T, Z_CUB), (W_C, D_T, Z_CUB), (W_C, D_C, Z_CUB), (0, D_C, Z_CUB)], "#eceae4")
    for xa in AIRES:  # condensadoras en la losa de los aires
        caja3d(lam, P, (xa, xa + 800, D_C - 900, D_C - 600, Z_CUB, Z_CUB + 600), "#f7f7f7",
               "NOTA")  # fmt: skip

    def teja(x0, x1):
        cara([(x0, 0, Z_FIB), (x1, 0, Z_FIB), (x1, D_T, Z_FIB), (x0, D_T, Z_FIB)], "#d6d2c8")
        for i in range(1, 9):  # ondas (esquemáticas)
            xx = x0 + i * (x1 - x0) / 9
            lam.linea(P(xx, 0, Z_FIB), P(xx, D_T, Z_FIB), "NOTA")

    teja(E_M, A_F)
    cara([(A_F, 0, Z_CUB), (X_LS, 0, Z_CUB), (X_LS, Y_LS0, Z_CUB), (A_F, Y_LS0, Z_CUB)],
         "#e2ded5")  # franja delante del volumen del piso superior  # fmt: skip
    cara([(A_F, Y_LS0, Z_CUB), (X_LS, Y_LS0, Z_CUB), (X_LS, Y_LS0, Z_LS), (A_F, Y_LS0, Z_LS)],
         "#f1ede6")  # cara sur del volumen del piso superior  # fmt: skip
    cara([(A_F, Y_LS0, Z_LS), (X_LS, Y_LS0, Z_LS), (X_LS, D_T, Z_LS), (A_F, D_T, Z_LS)],
         "#c9c4ba")  # losa del piso superior  # fmt: skip
    cara([(X_LS, Y_LS0, Z_FIB), (X_LS, D_T, Z_FIB), (X_LS, D_T, Z_LS), (X_LS, Y_LS0, Z_LS)],
         "#e9e5dc")  # cara este del volumen del piso superior  # fmt: skip
    teja(X_LS, W_C - E_M)
    cara([(W_C - E_M, 0, Z_FIB), (W_C - E_M, D_T, Z_FIB), (W_C - E_M, D_T, Z_PR),
          (W_C - E_M, 0, Z_PR)], "#e4e0d8")  # fmt: skip
    cara([(W_C - E_M, 0, Z_PR), (W_C, 0, Z_PR), (W_C, D_T, Z_PR), (W_C - E_M, D_T, Z_PR)],
         "#f4f1ea")  # fmt: skip
    cara([(0, 0, 0), (W_C, 0, 0), (W_C, 0, Z_PR), (0, 0, Z_PR)], "#f4f1ea")  # fachada sur
    cara([(W_C, 0, 0), (W_C, D_C, 0), (W_C, D_C, Z_PR), (W_C, 0, Z_PR)], "#efece5")  # este
    for y0, y1, z0, z1 in (VENT, *PUERTAS):
        lam.polilinea([P(W_C + 2, y0, z0), P(W_C + 2, y1, z0), P(W_C + 2, y1, z1),
                       P(W_C + 2, y0, z1)], "NOTA", cerrada=True, relleno="#9fb4c2")  # fmt: skip
    lam.linea(P(W_C + 2, 0, Z_N2), P(W_C + 2, D_C, Z_N2), "NOTA", "discontinuo")
    for key, col, capa in (("baterias", "#e9c4ea", "EQUIPO"), ("inversor", "#dbe9f6", "AC"),
                           ("tablero", "#d9d9d9", "EQUIPO")):  # fmt: skip
        caja3d(lam, P, EQ[key], col, capa)
    tubo3d(lam, P, enlace, 1.3 * f, "#2e86de", "AC")
    tubo3d(lam, P, [(X_T, Y_BAT, EQ["baterias"][5]), (X_T, Y_BAT, EQ["inversor"][4])], 1.3 * f,
           "#e74c3c", "DC")  # fmt: skip
    tubo3d(lam, P, ac, 1.8 * f, "#2e86de", "AC", abrazadera_mm=1500)
    _carport(lam, P, f)
    tubo3d(lam, P, dc, 1.5 * f, "#e74c3c", "DC", abrazadera_mm=1500)
    xc, yc, zc = dc[0]
    caja3d(lam, P, (xc - 60, xc + 60, yc - 60, yc + 60, zc - 60, zc + 60), "#f4f4f4", "EQUIPO")


def isometrico(lam, area, dc, ac, enlace) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (-1000, W_C + 3500) for y in (-1500, D_C + 1500)
           for z in (0, z_mod(P_Y[-1]) + 400)]  # fmt: skip
    cp.VISTA["desde"] = "SE"
    P, prof, _k = _vista((x0 + 3, y0 + 8, w - 6, h - 11), esq, desde="SE")
    _escena(lam, P, prof, dc, ac, enlace)
    inv, tab, bat = EQ["inversor"], EQ["tablero"], EQ["baterias"]
    ym = Y0 + L_FILA / 2
    rot = [
        (P(XC, ym, z_mod(ym) + 35), "Módulos horizontales (nivel de la losa)", -1),
        (P((A_F + X_LS) / 2, D_T - 1500, Z_LS), "Losa del piso superior (+7,00)", -1),
        (P(AIRES[1] + 400, D_C - 750, Z_CUB + 600), "Losa de los aires (+6,00)", -1),
        (P(X_COL[-1], P_Y[0], Z_PR + 200), "Columnas sobre la corona del muro", 1),
        (P(X_T, Y_DC, 4000), 'DC: coraza 1" baja por la fachada', 1),
        (P(inv[1], (inv[2] + inv[3]) / 2, (inv[4] + inv[5]) / 2), "Inversor DEYE 15 kW", 1),
        (P(bat[1], (bat[2] + bat[3]) / 2, (bat[4] + bat[5]) / 2), "Baterías DEYE (4 mód.)", 1),
        (P(tab[1], (tab[2] + tab[3]) / 2, (tab[4] + tab[5]) / 2), "Tablero FV", 1),
        (P(X_T, D_C - 300, Z_N2), "AC: IMC a 3 m hacia el P.C.", 1),
        (P(A_F / 2, D_T / 2, Z_FIB), "Teja de fibrocemento (sin carga)", -1),
    ]
    for lado, xcol in ((-1, x0 + 40), (1, x0 + w - 44)):
        items = sorted(((p, t) for p, t, s in rot if s == lado), key=lambda it: -it[0][1])
        y_prev = None
        for p, t in items:
            yq = p[1] + 3 if y_prev is None else min(p[1] + 3, y_prev - 6.5)
            y_prev = yq
            _guia(lam, p, (xcol, yq))
            _caja_texto(lam, (xcol, yq + 1.6), [t], h=1.2, alinear="der" if lado < 0 else "izq")
    lam.texto((x0 + 2, y0 + 2), "Vista desde el sureste. Carport sobre la franja de fibrocemento; "
              "equipos en la fachada este (patio). Sin escala.", 1.2, "NOTA")  # fmt: skip


def alzado_fachada(lam, x, y, d, k=1 / 50) -> None:
    """Alzado de la fachada este con equipos y rutas (como el corte del ejemplo), visto desde el
    patio: el sur a la izquierda."""
    b = d["bat"]

    def px(ym, zm):
        return (x + ym * k, y + zm * k)

    q0, q1 = px(Y_LS0, Z_PR), px(D_T, Z_LS)  # volumen del piso superior (detrás, al oeste)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#e2ded5")
    lam.texto(((q0[0] + q1[0]) / 2 - 40, (q0[1] + q1[1]) / 2 - 0.5), "Piso superior (detrás)",
              0.9, "NOTA", "centro")  # fmt: skip
    q0, q1 = px(0, 0), px(D_C, Z_PR)
    lam.rect(q0[0], q0[1], q1[0] - q0[0], q1[1] - q0[1], "CUBIERTA", relleno="#f4f1ea")
    lam.rect(q0[0] - 2, q0[1] - 1.2, q1[0] - q0[0] + 4, 1.2, "CUBIERTA", relleno="#bdbdbd")
    for y0, y1, z0, z1 in (VENT, *PUERTAS):
        a, b_ = px(y0, z0), px(y1, z1)
        lam.rect(a[0], a[1], b_[0] - a[0], b_[1] - a[1], "NOTA", relleno="#c9a27e")
    # carport (de perfil): columnas sobre la corona, vigas, riel y módulos
    for yp in P_Y:
        a, b_ = px(yp - COL / 2, Z_PR), px(yp + COL / 2, z_cab(yp))
        lam.rect(a[0], a[1], b_[0] - a[0], b_[1] - a[1], "ESTRUCTURA", relleno="#9aa3ab")
        a, b_ = px(yp - B_VIGA / 2, z_cab(yp)), px(yp + B_VIGA / 2, z_cab(yp) + H_VIGA)
        lam.rect(a[0], a[1], b_[0] - a[0], b_[1] - a[1], "ESTRUCTURA", relleno="#b7bec5")
    for y0m, _, y1m, _ in [(q[1], 0, q[3], 0) for q in modulos()]:
        lam.polilinea([px(y0m, z_mod(y0m)), px(y1m, z_mod(y1m)), px(y1m, z_mod(y1m) + 35),
                       px(y0m, z_mod(y0m) + 35)], "MODULO", cerrada=True,
                      relleno="#2f4f7f")  # fmt: skip
    # niveles
    for z, t in ((0, "±0,00 Nivel 1"), (Z_N2, "+3,00 Nivel 2"), (Z_CUB, "+6,00 Nivel cubierta"),
                 (Z_PR, "+6,30 Corona"), (Z_LS, "+7,00 Losa piso superior")):  # fmt: skip
        a, b_ = px(-600, z), px(D_C + 600, z)
        lam.linea(a, b_, "NOTA", "discontinuo")
        lam.texto((b_[0] + 1, b_[1] + 0.5), t, 1.05, "NOTA")

    def r(bx, col, capa, t1, t2=""):
        _, _, y0, y1, z0, z1 = bx
        p0, p1 = px(y0, z0), px(y1, z1)
        lam.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], capa, relleno=col)
        cx, cy = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        lam.texto((cx, cy + (0.9 if t2 else 0)), t1, 1.0, "TEXTO", "centro", negrita=True)
        if t2:
            lam.texto((cx, cy - 1.3), t2, 0.8, "TEXTO", "centro")

    r(EQ["baterias"], "#f6e0f6", "EQUIPO", "BAT.", f"{b['n']} mód.")
    r(EQ["inversor"], "#e9eef3", "AC", "INV.")
    r(EQ["tablero"], "#e6e6e6", "EQUIPO", "TFV")
    inv, bat, tab = EQ["inversor"], EQ["baterias"], EQ["tablero"]
    tubo(lam, [px(Y_DC, z_cab(Y_DC) - 80), px(Y_DC, 1400), px(Y_IN, 1400), px(Y_IN, inv[4])],
         1.0, "DC", "#f6c9c4", abrazaderas=8)  # fmt: skip
    tubo(lam, [px(Y_BAT, bat[5]), px(Y_BAT, inv[4])], 0.8, "DC", "#f6c9c4")
    tubo(lam, [px(4550, inv[4]), px(4550, 1350), px(5150, 1350), px(5150, tab[4])], 0.8, "AC",
         "#cfe0f5")  # fmt: skip
    tubo(lam, [px(Y_TAB, tab[5]), px(Y_TAB, Z_N2), px(D_C + 500, Z_N2)], 1.2, "AC", "#cfe0f5",
         abrazaderas=7)  # fmt: skip
    caja_paso(lam, px(Y_DC, z_cab(Y_DC) - 80), 1.6)
    zt = y + Z_PR * k
    _caja_texto(lam, (px(Y_DC, 0)[0] - 3, zt - 6), ['RUTA DC: coraza 1" (8 m lineales)',
                "baja por la columna y la fachada", "Cable FV 2x4 mm² + 1N° 8 AWG Cu"],
                h=1.0, alinear="der")  # fmt: skip
    _guia(lam, px(Y_DC, 4500), (px(Y_DC, 0)[0] - 3, zt - 9))
    _caja_texto(lam, (px(6500, 0)[0], y + (Z_N2 + 1500) * k), ["RUTA AC: IMC 2\" a 3 m (nivel 2)",
                "hacia el punto de conexión (20 m)"], h=1.0)  # fmt: skip
    _guia(lam, px(7500, Z_N2), (px(6500, 0)[0] + 10, y + (Z_N2 + 1500) * k - 3))
    _caja_texto(lam, (px(1000, 0)[0], y + 26), [f"Inversor {d['inversor_modelo']}",
                f"Batería {b['texto']} ({b['n']} módulos + BMS)", "Tablero FV 15 kVA 220 V IP65",
                "Coraza 1\" batería · enlace inversor ↔ tablero"], h=1.0)  # fmt: skip
    _guia(lam, px(inv[2], (inv[4] + inv[5]) / 2), (px(1000, 0)[0] + 30, y + 21))
    a = px(D_C + 600, 0)
    _cota(lam, px(-300, 0), px(-300, Z_N2), "3,00", off=2, h=1.0)
    _cota(lam, px(-300, Z_N2), px(-300, Z_PR), "3,30", off=2, h=1.0)
    _cota(lam, px(inv[3] + 200, 0), px(inv[3] + 200, inv[4]), "1,50", off=-1.5, h=0.9)
    _ = a


# ------------------------------------------------------------------------------- estructura
def planta_estructura(lam, x, y, k=1 / 60) -> None:
    """Planta de la estructura girada (norte a la derecha): columnas, vigas, amarres, rieles y
    módulos punteados, con cotas."""

    def px(xm, ym):  # norte → derecha, este → abajo
        return (x + (ym + 300) * k, y + (W_C - xm) * k)

    def rect(x0, x1, y0, y1, capa, rel=None, trazo="continuo"):
        lam.polilinea([px(x0, y0), px(x1, y0), px(x1, y1), px(x0, y1)], capa, cerrada=True,
                      relleno=rel, trazo=trazo)  # fmt: skip

    rect(X_LS - 900, W_C, D_T, D_C, "NOTA", "#f2f0ea")  # losa de los aires
    rect(X_LS - 900, X_LS, Y_LS0, D_T, "CUBIERTA", "#e2ded5")  # losa del piso superior (borde)
    rect(W_C - E_M, W_C, 0, D_T, "CUBIERTA", "#d9d4cb")
    rect(X_LS, W_C - E_M, 0, D_T, "NOTA", "#eeeeee")
    for x0, y0, x1, y1 in modulos():
        rect(x0, x1, y0, y1, "MODULO", None, "discontinuo")
    for xr in X_RIEL:
        rect(xr - 20, xr + 20, Y0 - 60, Y0 + L_FILA + 60, "ESTRUCTURA", "#d9d9d9")
    for xa in X_COL:
        xi = xa + (COL / 2 + 25) * (1 if xa < XC else -1)
        rect(xi - 25, xi + 25, P_Y[0] - COL / 2, P_Y[-1] + COL / 2, "ESTRUCTURA", "#c9ced3")
    for yp in P_Y:
        if yp < D_T:
            rect(X_LS - APOYO, X_LS, yp - PLATINA[1] / 2, yp + PLATINA[1] / 2, "ESTRUCTURA",
                 "#7a7a7a")  # P3 sobre la losa  # fmt: skip
        rect(x_viga(yp), W_C, yp - B_VIGA / 2, yp + B_VIGA / 2, "ESTRUCTURA", "#b7bec5")
    for xa, yp, _ in estructura()["columnas"]:
        rect(xa - PLATINA[0] / 2, xa + PLATINA[0] / 2, yp - PLATINA[1] / 2, yp + PLATINA[1] / 2,
             "ESTRUCTURA", None)  # fmt: skip
        rect(xa - COL / 2, xa + COL / 2, yp - COL / 2, yp + COL / 2, "ESTRUCTURA", "#8b5e3c")
    for xa in X_COL:  # riostras en X (vanos extremos)
        for i in VANOS_R:
            lam.linea(px(xa, P_Y[i]), px(xa, P_Y[i + 1]), "ESTRUCTURA", "discontinuo")
    # cotas
    for i in range(N_P - 1):
        _cota(lam, px(W_C, P_Y[i]), px(W_C, P_Y[i + 1]), f"{P_Y[i + 1] - P_Y[i]:.0f}", off=-4,
              h=1.0)  # fmt: skip
    _cota(lam, px(W_C, 0), px(W_C, P_Y[0]), f"{P_Y[0]:.0f}", off=-4, h=1.0)
    _cota(lam, px(X_LS - 900, Y0), px(X_LS - 900, Y0 + L_FILA),
          f"{L_FILA:.0f} (fila de módulos)", off=4, h=1.0)  # fmt: skip
    _cota(lam, px(X_LS, 0), px(W_C, 0), f"{W_C - X_LS:.0f}", off=-4, h=1.0)
    _cota(lam, px(X_LS - APOYO, D_C), px(X_LS, D_C), f"{APOYO:.0f}", off=4, h=1.0)
    _cota(lam, px(X_LS, D_C), px(X_COL[-1], D_C), f"{X_COL[-1] - X_LS:.0f}", off=4, h=1.0)
    for i, yp in enumerate(P_Y, 1):
        lam.texto(px(X_LS - 650, yp), f"P{i}", 1.1, "TEXTO", "centro", negrita=True)
    lam.texto(px(X_LS - 650, (P_Y[0] + P_Y[1]) / 2), "Losa piso superior (+7,00)", 0.95, "NOTA",
              "centro")  # fmt: skip
    lam.texto(px(X_LS - 350, (D_T + P_Y[-1]) / 2 - 100), "Losa aires", 0.95, "NOTA",
              "centro")  # fmt: skip
    lam.texto(px(XC, -550), "SUR", 1.0, "NOTA", "centro", rotacion=90)
    lam.texto(px(XC, D_C + 550), "NORTE", 1.0, "NOTA", "centro", rotacion=90)
    lam.texto(px(W_C + 450, D_C / 2), "Fachada este (patio)", 1.0, "NOTA", "centro")
    # cortes
    for t, (a, b) in (("A", (px(XC + 300, -200), px(XC + 300, D_C + 200))),
                      ("B", (px(X_LS - 900, P_Y[0]), px(W_C + 300, P_Y[0])))):  # fmt: skip
        lam.linea(a, b, "COTA", "discontinuo")
        lam.texto((b[0] + 1.5, b[1] - 1.5), t, 1.5, "COTA", negrita=True)


def corte_longitudinal(lam, x, y, k=1 / 60) -> None:
    """Corte A-A (a lo largo de la franja, visto desde el este): columnas, vigas, riel y módulos
    horizontales a nivel de la losa del piso superior (al fondo), con las alturas."""
    zb = Z_CUB - 300

    def px(ym, zm):
        return (x + (ym + 300) * k, y + (zm - zb) * k)

    a, b = px(Y_LS0, Z_FIB), px(D_T, Z_LS)  # cara del volumen del piso superior (al fondo)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "NOTA", relleno="#eeebe4")
    lam.linea(px(-300, Z_LS), px(D_C + 300, Z_LS), "NOTA", "discontinuo")
    lam.texto(px(D_C + 350, Z_LS + 40), "+7,00 losa", 0.9, "NOTA")
    a, b = px(D_T, Z_CUB - 250), px(D_C, Z_CUB)  # losa de los aires
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#cfcac0")
    lam.texto(((a[0] + b[0]) / 2, a[1] - 2.5), "Losa de los aires (+6,00)", 0.9, "NOTA", "centro")
    a, b = px(0, Z_PR - 300), px(D_T, Z_PR)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#d9d4cb")
    lam.texto(((a[0] + b[0]) / 2, a[1] - 2.5), "Corona del muro (viga de concreto)", 1.0, "NOTA",
              "centro")  # fmt: skip
    for i in VANOS_R:
        ya_, yb_ = P_Y[i], P_Y[i + 1]
        lam.linea(px(ya_, Z_PR), px(yb_, z_cab(yb_)), "ESTRUCTURA")
        lam.linea(px(yb_, Z_PR), px(ya_, z_cab(ya_)), "ESTRUCTURA")
    for i, yp in enumerate(P_Y, 1):
        zb_ = base(yp)
        a, b = px(yp - COL / 2, zb_ + PLATINA[2]), px(yp + COL / 2, z_cab(yp))
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#9aa3ab")
        a, b = px(yp - PLATINA[1] / 2, zb_), px(yp + PLATINA[1] / 2, zb_ + PLATINA[2])
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#555555")
        a, b = px(yp - B_VIGA / 2, z_cab(yp)), px(yp + B_VIGA / 2, z_cab(yp) + H_VIGA)
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#b7bec5")
        c = px(yp, Z_PR)
        lam.texto((c[0], c[1] - 9.5), f"P{i}", 1.0, "TEXTO", "centro", negrita=True)
        _cota(lam, px(yp + 120, zb_), px(yp + 120, z_cab(yp)), f"{h_col(yp):.0f}", off=-1.5,
              h=0.85)  # fmt: skip
    lam.polilinea([px(P_Y[0] - COL / 2, z_cab(P_Y[0]) - H_AMARRE),
                   px(P_Y[-1] + COL / 2, z_cab(P_Y[-1]) - H_AMARRE),
                   px(P_Y[-1] + COL / 2, z_cab(P_Y[-1])), px(P_Y[0] - COL / 2, z_cab(P_Y[0]))],
                  "ESTRUCTURA", cerrada=True, relleno="#c9ced3")  # fmt: skip
    ya, yb = Y0 - 60, Y0 + L_FILA + 60
    lam.polilinea([px(ya, z_mod(ya) - H_RIEL), px(yb, z_mod(yb) - H_RIEL), px(yb, z_mod(yb)),
                   px(ya, z_mod(ya))], "ESTRUCTURA", cerrada=True, relleno="#d9d9d9")  # fmt: skip
    for _, y0m, _, y1m in modulos():
        lam.polilinea([px(y0m, z_mod(y0m)), px(y1m, z_mod(y1m)), px(y1m, z_mod(y1m) + 35),
                       px(y0m, z_mod(y0m) + 35)], "MODULO", cerrada=True,
                      relleno="#2f4f7f")  # fmt: skip
    # cotas de altura y pendiente
    yN = Y0 + L_FILA
    _cota(lam, px(-150, Z_PR), px(-150, z_mod(Y0) + 35), f"{z_mod(Y0) + 35 - Z_PR:.0f}", off=2,
          h=0.9)  # fmt: skip
    _cota(lam, px(D_C + 150, Z_PR), px(D_C + 150, z_mod(yN) + 35),
          f"{z_mod(yN) + 35 - Z_PR:.0f}", off=-2, h=0.9)  # fmt: skip
    p = px(Y0 + L_FILA * 0.55, z_mod(Y0 + L_FILA * 0.55) + 300)
    lam.texto(p, "Módulos horizontales, a nivel de la losa del piso superior", 1.1, "COTA",
              "centro")  # fmt: skip
    lam.texto(px(-200, Z_PR - 250), "SUR", 1.0, "NOTA", "der")
    lam.texto(px(D_C + 200, Z_PR - 250), "NORTE", 1.0, "NOTA")


def corte_transversal(lam, x, y, d, k=1 / 30) -> None:
    """Corte B-B por el pórtico P1, visto desde el sur: borde de la losa del piso superior con el
    apoyo de la viga (P3), columna sobre la corona este, viga, amarre, rieles y módulo."""
    yp = P_Y[0]
    zb = Z_PR - 700

    def px(xm, zm):
        return (x + (xm - X_F0 + 500) * k, y + (zm - zb) * k)

    a, b = px(X_F0, zb), px(X_LS, Z_LS - 150)  # muro del piso superior y su losa (corte)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#d9d4cb")
    a, b = px(X_F0 - 500, Z_LS - 150), px(X_LS, Z_LS)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#bdb6a8")
    a, b = px(W_C - E_M, zb), px(W_C, Z_PR)  # muro de la fachada este (corte)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "CUBIERTA", relleno="#d9d4cb")
    a, b = px(X_LS - APOYO, Z_LS), px(X_LS, Z_LS + PLATINA[2])  # P3 y anclajes
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#555555")
    for xx in (X_LS - APOYO + 75, X_LS - 75):
        lam.linea(px(xx, Z_LS + PLATINA[2] + 25), px(xx, Z_LS - 150), "ROJO")
    a, b = px(X_LS, Z_FIB - 20), px(W_C - E_M, Z_FIB + 30)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "NOTA", relleno="#cfcac0")
    lam.texto(((a[0] + b[0]) / 2, a[1] - 2.2), "Teja de fibrocemento existente (no recibe carga)",
              1.0, "NOTA", "centro")  # fmt: skip
    for xa in X_COL:
        a, b = px(xa - PLATINA[0] / 2, Z_PR), px(xa + PLATINA[0] / 2, Z_PR + PLATINA[2])
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#555555")
        a, b = px(xa - COL / 2, Z_PR + PLATINA[2]), px(xa + COL / 2, z_cab(yp) - PLATINA[2])
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#9aa3ab")
        a, b = px(xa - PLATINA[0] / 2, z_cab(yp) - PLATINA[2]), px(xa + PLATINA[0] / 2, z_cab(yp))
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#555555")
        for s in (-1, 1):  # anclajes
            xx = xa + s * PASO_PERNO[0] / 2
            lam.linea(px(xx, Z_PR + PLATINA[2] + 25), px(xx, Z_PR - 150), "ROJO")
        xi = xa + (COL / 2 + 25) * (1 if xa < XC else -1)  # amarre (sección)
        a, b = px(xi - 25, z_cab(yp) - H_AMARRE), px(xi + 25, z_cab(yp))
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#c9ced3")
    a, b = px(X_LS - APOYO, z_cab(yp)), px(W_C, z_cab(yp) + H_VIGA)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#b7bec5")
    for xr in X_RIEL:
        a, b = px(xr - 20, z_cab(yp) + H_VIGA), px(xr + 20, z_mod(yp))
        lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "ESTRUCTURA", relleno="#d9d9d9")
    a, b = px(XC - LARGO_MOD / 2, z_mod(yp)), px(XC + LARGO_MOD / 2, z_mod(yp) + 35)
    lam.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], "MODULO", relleno="#2f4f7f")
    # cotas
    zt = z_mod(yp) + 35
    xa = X_COL[-1]
    _cota(lam, px(xa - 200, Z_PR), px(xa - 200, z_cab(yp)), f"{h_col(yp):.0f}", off=2, h=1.0)
    _cota(lam, px(W_C + 150, Z_PR), px(W_C + 150, zt), f"{zt - Z_PR:.0f}", off=-2, h=1.0)
    _cota(lam, px(X_F0 - 400, Z_LS), px(X_F0 - 400, zt), f"{zt - Z_LS:.0f}", off=2, h=1.0)
    _cota(lam, px(X_LS - APOYO, zt + 120), px(X_LS, zt + 120), f"{APOYO:.0f}", off=4, h=1.0)
    _cota(lam, px(X_LS, zt + 120), px(xa, zt + 120), f"{xa - X_LS:.0f}", off=4, h=1.0)
    _cota(lam, px(XC - LARGO_MOD / 2, zt), px(XC + LARGO_MOD / 2, zt), f"{LARGO_MOD:.0f}",
          off=2, h=1.0)  # fmt: skip
    _cota(lam, px(X_RIEL[0], z_cab(yp) - 220), px(X_RIEL[1], z_cab(yp) - 220),
          f"{X_RIEL[1] - X_RIEL[0]:.0f} entre rieles", off=-2.5, h=1.0)  # fmt: skip
    lam.texto(px(W_C + 250, Z_PR + 40), "+6,30 corona", 1.0, "NOTA")
    lam.texto(px(W_C + 250, Z_FIB - 40), "+6,05 teja", 1.0, "NOTA")
    lam.texto(px(X_F0 - 500, Z_LS - 450), "+7,00 losa piso superior", 1.0, "NOTA")
    lam.texto(px(W_C + 250, zb + 150), "Patio →", 1.0, "NOTA")


def tabla_elementos(lam, x, y) -> float:
    cols = [("MARCA", 13), ("ELEMENTO", 34), ("PERFIL", 30), ("CANT.", 12), ("OBSERVACIÓN", 82)]
    h = 4.2
    xx = x
    for t, w in cols:
        lam.rect(xx, y - h, w, h, "CAJETIN", relleno="#d9d9d9")
        lam.texto((xx + w / 2, y - h / 2), t, 1.4, "TEXTO", "centro", negrita=True)
        xx += w
    yy = y - h
    for fila in lista_elementos():
        xx = x
        for (_, w), v in zip(cols, fila, strict=True):
            lam.rect(xx, yy - h, w, h, "CAJETIN")
            centro = w < 14
            lam.texto((xx + (w / 2 if centro else 1.2), yy - h / 2), str(v), 1.25, "TEXTO",
                      "centro" if centro else "izq_medio", negrita=centro)  # fmt: skip
            xx += w
        yy -= h
    return yy


NOTAS_EST = [
    "ESPECIFICACIONES DE LA ESTRUCTURA (predimensionamiento: verificar por ingeniero estructural)",
    "1. Acero galvanizado en caliente; perfiles C y tubos de lámina estructural; soldaduras con "
    "electrodo E70XX y retoque con galvanizado en frío.",
    "2. Al este, columnas ancladas a la corona de concreto con platina base y 4 anclajes químicos "
    'de varilla roscada ½" (150 mm de embebido); al oeste, cada viga se apoya 300 mm sobre el '
    'borde de la losa del piso superior con la platina P3 (2 anclajes ½"). Verificar concreto en '
    "ambos.",
    '3. Vigas V1 pernadas a P2 (4 pernos ½" grado 5) y a P3 (2 pernos); amarre A1 pernado a las '
    "columnas; riostras R1 en X en los vanos extremos del eje de columnas.",
    "4. Rieles de aluminio sobre las vigas con fijación del fabricante; módulos con mid/end clamp "
    "y grounding; la estructura se conecta a la tierra del sistema.",
    "5. Ningún elemento se apoya sobre la teja de fibrocemento; no pisar la teja durante el "
    "montaje (usar tablones sobre las coronas).",
    "6. Medidas en mm. Corona del muro este +6,30 y losa del piso superior +7,00 (supuestas; la "
    "losa ≈ 1 m sobre la teja). Verificar en obra antes de fabricar.",
]


def det_anclaje(lam, x, y, k=1 / 5) -> None:
    """Detalle de la platina base y los anclajes: alzado y planta, ESC 1:5."""
    ancho, largo, e = PLATINA
    # alzado (corte por el eje del muro)
    a, b = (x, y), (x + largo * k, y + 30)
    lam.rect(x - 6, y - 40, largo * k + 12, 40, "CUBIERTA", relleno="#d9d4cb")
    lam.texto((x + largo * k / 2, y - 37), "Corona del muro (concreto)", 1.0, "NOTA", "centro")
    lam.rect(x, y, largo * k, e * k, "ESTRUCTURA", relleno="#555555")
    c0 = x + (largo - COL) / 2 * k
    lam.rect(c0, y + e * k, COL * k, 45, "ESTRUCTURA", relleno="#9aa3ab")
    lam.rect(c0 + E_COL * k, y + e * k, (COL - 2 * E_COL) * k, 45, "ESTRUCTURA", relleno="#ffffff")
    for s in (-1, 1):
        xx = x + (largo / 2 + s * PASO_PERNO[1] / 2) * k
        lam.rect(xx - 1.27, y - 150 * k, 2.54, 150 * k + e * k + 4, "ROJO", relleno="#e6b0aa")
        lam.rect(xx - 3, y + e * k, 6, 2.2, "ESTRUCTURA", relleno="#777777")
    for s in (-1, 1):  # soldadura en filete
        xx = c0 if s < 0 else c0 + COL * k
        lam.polilinea([(xx, y + e * k), (xx - s * 2, y + e * k), (xx, y + e * k + 2)], "ESTRUCTURA",
                      cerrada=True, relleno="#000000")  # fmt: skip
    _cota(lam, (x, y + e * k), (x + largo * k, y + e * k), f"{largo:.0f}", off=-12, h=1.0)
    _cota(lam, (x + (largo - PASO_PERNO[1]) / 2 * k, y - 150 * k),
          (x + (largo + PASO_PERNO[1]) / 2 * k, y - 150 * k), f"{PASO_PERNO[1]:.0f}", off=4,
          h=1.0)  # fmt: skip
    _cota(lam, (x + largo * k + 3, y - 150 * k), (x + largo * k + 3, y), "150", off=-2, h=1.0)
    _caja_texto(lam, (x + largo * k + 8, y + 40), ["C1: tubo 100×100×3", "soldado a P1 (filete",
                "6 mm, todo el perímetro)"], h=1.0)  # fmt: skip
    _guia(lam, (c0 + COL * k, y + 30), (x + largo * k + 8, y + 37))
    _caja_texto(lam, (x + largo * k + 8, y + 18), ["P1: platina 150×300×9,5", "4 anclajes químicos",
                "varilla roscada ½\" + epóxico", "embebido 150 mm, tuerca y", "arandela"],
                h=1.0)  # fmt: skip
    _guia(lam, (x + (largo / 2 + PASO_PERNO[1] / 2) * k, y + 2), (x + largo * k + 8, y + 15))
    lam.texto((x + largo * k / 2, y + 55), "ALZADO", 1.2, "TEXTO", "centro", negrita=True)
    _ = a, b
    # planta de la platina
    xp, yp = x, y - 90
    lam.rect(xp, yp, largo * k, ancho * k, "ESTRUCTURA", relleno="#e0e0e0")
    lam.rect(xp + (largo - COL) / 2 * k, yp + (ancho - COL) / 2 * k, COL * k, COL * k, "ESTRUCTURA",
             relleno="#9aa3ab")  # fmt: skip
    for sx in (-1, 1):
        for sy in (-1, 1):
            lam.circulo((xp + (largo / 2 + sx * PASO_PERNO[1] / 2) * k,
                         yp + (ancho / 2 + sy * PASO_PERNO[0] / 2) * k), 1.6, "ROJO",
                        relleno="#ffffff")  # fmt: skip
    _cota(lam, (xp, yp), (xp + largo * k, yp), f"{largo:.0f}", off=4, h=1.0)
    _cota(lam, (xp + largo * k, yp), (xp + largo * k, yp + ancho * k), f"{ancho:.0f}", off=-3,
          h=1.0)  # fmt: skip
    _cota(lam, (xp - 2, yp + (ancho - PASO_PERNO[0]) / 2 * k),
          (xp - 2, yp + (ancho + PASO_PERNO[0]) / 2 * k), f"{PASO_PERNO[0]:.0f}", off=2,
          h=1.0)  # fmt: skip
    lam.texto((xp + largo * k / 2, yp + ancho * k + 3), "PLANTA DE LA PLATINA BASE", 1.2, "TEXTO",
              "centro", negrita=True)  # fmt: skip


def det_union(lam, x, y, k=1 / 5) -> None:
    """Unión viga–columna (cabeza del pórtico) y amarre, visto desde el sur, ESC 1:5."""
    hc = 150 * k  # tramo de columna dibujado
    c = COL * k
    lam.rect(x, y, c, hc, "ESTRUCTURA", relleno="#9aa3ab")
    lam.linea((x - 2, y), (x + c + 2, y), "NOTA", "discontinuo")
    yp = y + hc
    lam.rect(x + c / 2 - 75 * k, yp, 150 * k, PLATINA[2] * k, "ESTRUCTURA", relleno="#555555")
    yv = yp + PLATINA[2] * k
    lv = 160 * k  # tramo de viga dibujado a cada lado
    lam.rect(x + c / 2 - lv, yv, 2 * lv, H_VIGA * k, "ESTRUCTURA", relleno="#b7bec5")
    lam.linea((x + c / 2 - lv, yv + 3 * k), (x + c / 2 + lv, yv + 3 * k), "ESTRUCTURA")
    lam.linea((x + c / 2 - lv, yv + H_VIGA * k - 3 * k), (x + c / 2 + lv, yv + H_VIGA * k - 3 * k),
              "ESTRUCTURA")  # fmt: skip
    for s_ in (-1, 1):  # pernos de la viga a P2
        xx = x + c / 2 + s_ * 45 * k
        lam.rect(xx - 1.27 * k * 5, yp - 1, 2.54 * k * 5, PLATINA[2] * k + 3 * k * 5, "ROJO",
                 relleno="#e6b0aa")  # fmt: skip
    # amarre (sección) junto a la columna, bajo la viga
    lam.rect(x + c, yp - H_AMARRE * k, 50 * k, H_AMARRE * k, "ESTRUCTURA", relleno="#c9ced3")
    lam.circulo((x + c + 25 * k, yp - H_AMARRE * k / 2), 1.0, "ROJO", relleno="#ffffff")
    # rieles y módulo
    yr = yv + H_VIGA * k
    for xr in (x + c / 2 - 140 * k, x + c / 2 + 100 * k):
        lam.rect(xr, yr, 40 * k, H_RIEL * k, "ESTRUCTURA", relleno="#d9d9d9")
    lam.rect(x + c / 2 - lv, yr + H_RIEL * k, 2 * lv, 35 * k, "MODULO", relleno="#2f4f7f")
    xd = x + c / 2 + lv + 4
    _caja_texto(lam, (xd, yr + 14), ["Módulo sobre riel de", "aluminio (clamps)"], h=1.0)
    _guia(lam, (x + c / 2 + 120 * k, yr + H_RIEL * k / 2), (xd, yr + 11))
    _caja_texto(lam, (xd, yv + 7), ["V1: perfil C 150×50×3", "4 pernos ½\" grado 5 a P2"],
                h=1.0)  # fmt: skip
    _guia(lam, (x + c / 2 + lv - 4, yv + H_VIGA * k / 2), (xd, yv + 4))
    _caja_texto(lam, (xd, yp - 4), ["P2: platina 150×150×9,5", "soldada a C1"], h=1.0)
    _guia(lam, (x + c / 2 + 75 * k - 1, yp + 1), (xd, yp - 7))
    _caja_texto(lam, (xd, yp - 14), ["A1: perfil C 100×50×2", "pernado a C1 (2 pernos ½\")"],
                h=1.0)  # fmt: skip
    _guia(lam, (x + c + 50 * k, yp - H_AMARRE * k / 2), (xd, yp - 17))
    _caja_texto(lam, (x - 6, y + 8), ["C1: tubo 100×100×3"], h=1.0, alinear="der")
    _guia(lam, (x + 1, y + 6), (x - 6, y + 6))


def det_riel(lam, x, y, k=1 / 4) -> None:
    """Fijación del riel a la viga y del módulo al riel, ESC 1:4 (esquemático)."""
    bv, hv = B_VIGA * k, H_VIGA * k
    lam.rect(x, y, bv, hv, "ESTRUCTURA", relleno="#b7bec5")  # viga C (sección)
    lam.rect(x + 3 * k, y + 3 * k, bv - 3 * k, hv - 6 * k, "ESTRUCTURA", relleno="#ffffff")
    yr = y + hv
    br, hr = 40 * k, H_RIEL * k
    xr = x + (bv - br) / 2
    lam.rect(xr, yr, br, hr, "ESTRUCTURA", relleno="#d9d9d9")
    lam.polilinea([(x - 6 * k * 4, yr), (xr, yr), (xr, yr + hr * 0.8), (xr - 1, yr + hr * 0.8),
                   (xr - 1, yr + 1), (x - 6 * k * 4, yr + 1)], "ESTRUCTURA", cerrada=True,
                  relleno="#888888")  # fmt: skip
    lam.circulo((x - 3, yr + 0.5), 0.7, "ROJO", relleno="#ffffff")
    ym = yr + hr
    hm = 35 * k
    lam.rect(xr - 30, ym, 30 - 1, hm, "MODULO", relleno="#2f4f7f")
    lam.rect(xr + br / 2 + 1, ym, 30, hm, "MODULO", relleno="#2f4f7f")
    lam.rect(xr + br / 2 - 2.5, ym + hm, 5, 1.2, "ESTRUCTURA", relleno="#777777")
    lam.rect(xr + br / 2 - 0.4, ym - 2, 0.8, hm + 3.2, "ROJO", relleno="#e6b0aa")
    xd = xr + 36
    _caja_texto(lam, (xd, ym + 16), ["Mid clamp con grounding", "y perno del fabricante"], h=1.0)
    _guia(lam, (xr + br / 2 + 2, ym + hm + 1), (xd, ym + 13))
    _caja_texto(lam, (xd, ym + 2), ["Riel de aluminio", "(fabricante)"], h=1.0)
    _guia(lam, (xr + br, yr + hr / 2), (xd, ym - 1))
    _caja_texto(lam, (xd, y + hv - 4), ["L-foot / grapa a la viga V1", "perno ½\" con arandela",
                "de presión"], h=1.0)  # fmt: skip
    _guia(lam, (x - 3, yr + 0.5), (xd, y + hv - 7))
    _caja_texto(lam, (xd, y + 4), ["V1: perfil C 150×50×3", "(sección)"], h=1.0)
    _guia(lam, (x + bv, y + 3), (xd, y + 1))


def det_apoyo_losa(lam, x, y, k=1 / 10) -> None:
    """Apoyo de la viga sobre el borde de la losa del piso superior (P3), visto desde el sur,
    ESC 1:10. (x, y): borde de la losa, cara superior."""
    lam.rect(x - 500 * k, y - 150 * k, 500 * k, 150 * k, "CUBIERTA", relleno="#bdb6a8")  # losa
    lam.rect(x - E_M * k, y - 400 * k, E_M * k, 250 * k, "CUBIERTA", relleno="#d9d4cb")  # muro
    lam.texto((x - 49, y - 9), "Losa piso superior (+7,00)", 0.9, "NOTA")
    a = APOYO * k
    lam.rect(x - a, y, a, PLATINA[2] * k, "ESTRUCTURA", relleno="#555555")
    for xx in (x - a + 75 * k, x - 75 * k):
        lam.rect(xx - 0.64, y - 150 * k, 1.27, 150 * k + PLATINA[2] * k + 1.2, "ROJO",
                 relleno="#e6b0aa")  # fmt: skip
    yv = y + PLATINA[2] * k
    lam.rect(x - a, yv, a + 450 * k, H_VIGA * k, "ESTRUCTURA", relleno="#b7bec5")
    for xx in (x - a + 40 * k, x - 40 * k):
        lam.circulo((xx, yv + 3), 0.7, "ROJO", relleno="#ffffff")
    lam.texto((x + 450 * k + 1, yv + H_VIGA * k / 2), "V1 → hacia la columna (este)", 0.9, "NOTA")
    _cota(lam, (x - a, yv + H_VIGA * k), (x, yv + H_VIGA * k), f"{APOYO:.0f}", off=-3, h=1.0)
    _caja_texto(lam, (x + 8, y - 4), ["P3: platina 150×300×9,5 sobre la losa;",
                "2 anclajes químicos ½\" (150 mm);", "V1 pernada a P3 con 2 pernos ½\""],
                h=1.0)  # fmt: skip
    _guia(lam, (x - 2, y + 0.5), (x + 8, y - 6))


def iso_estructura(lam, area) -> None:
    x0, y0, w, h = area
    esq = [(x, y, z) for x in (X_LS - 1000, W_C + 300) for y in (-300, D_C + 300)
           for z in (Z_PR - 600, z_mod(P_Y[-1]) + 300)]  # fmt: skip
    P, prof, _k = _vista((x0 + 2, y0 + 2, w - 4, h - 4), esq, desde="SE")
    caja3d(lam, P, (X_LS - 900, W_C, D_T, D_C, Z_CUB - 300, Z_CUB), "#eceae4", "CUBIERTA")
    caja3d(lam, P, (X_LS - 900, X_LS, Y_LS0, D_T, Z_PR - 500, Z_LS), "#e2ded5", "CUBIERTA")
    caja3d(lam, P, (W_C - E_M, W_C, 0, D_T, Z_PR - 500, Z_PR), "#d9d4cb", "CUBIERTA")
    lam.polilinea([P(X_F0 + E_M, 0, Z_FIB), P(W_C - E_M, 0, Z_FIB), P(W_C - E_M, D_T, Z_FIB),
                   P(X_F0 + E_M, D_T, Z_FIB)], "NOTA", cerrada=True,
                  relleno="#eeeeee")  # fmt: skip
    _carport(lam, P, modulos_=False)
    for x0m, y0m, x1m, y1m in modulos():
        za, zb = z_mod(y0m) + 35, z_mod(y1m) + 35
        lam.polilinea([P(x0m, y0m, za), P(x1m, y0m, za), P(x1m, y1m, zb), P(x0m, y1m, zb)],
                      "MODULO", trazo="discontinuo")  # fmt: skip
    rot = [
        (P(X_COL[-1], P_Y[2], (Z_PR + z_cab(P_Y[2])) / 2), "C1 columnas"),
        (P(XC, P_Y[3], z_cab(P_Y[3]) + H_VIGA), "V1 vigas"),
        (P(X_COL[-1] - 75, P_Y[4], z_cab(P_Y[4]) - 50), "A1 amarres"),
        (P(X_COL[-1], (P_Y[-1] + P_Y[-2]) / 2, Z_PR + 400), "R1 riostras"),
        (P(X_RIEL[1], P_Y[1], z_mod(P_Y[1])), "RL rieles"),
    ]
    for i, (p, t) in enumerate(sorted(rot, key=lambda it: -it[0][1])):
        q = (x0 + w - 24, y0 + h - 12 - i * 7)
        _guia(lam, p, q)
        _caja_texto(lam, (q[0], q[1] + 1.6), [t], h=1.1)


# ------------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    dc, ac, enlace, desc_dc, desc_ac, L = rutas()
    obra = distancias(d["proyecto"], str(d["casa"]))
    if obra:
        L["dc_total"], L["ac_total"] = obra
    titulo = f"CASA {d['casa']} - POBLADO VILLA CAMPESTRE"
    orient = "Horizontal (0°), carport"
    notas = [
        f"Sistema de {d['modulos']} módulos JA Solar de 595 Wp ({_f(d['kwp'])} kWp), inversor "
        f"{d['inversor_modelo']} y {d['bat']['n']} baterías {d['bat']['texto']}.",
        "Módulos verticales en una fila, horizontales, sobre estructura carport de acero "
        "galvanizado a nivel de la losa del piso superior (vigas sobre la losa y columnas al "
        "este).",
        "Equipos en la fachada este (patio), como el plano de ejemplo; DC 8 m y AC 20 m (obra).",
        *SUPUESTOS,
    ]
    out: list[Lamina] = []
    total = 5
    todo = box(-500, -2200, W_C + 3000, D_C + 500)

    def nueva(n, tipo, titulo_lam):
        return Lamina(n, codigo_plano(d, tipo, n), titulo_lam, disciplina="ELE", tipo=tipo,
                      escala="INDICADA", unidad="mm" if tipo == "EST" else "m")  # fmt: skip

    def cerrar(lam, extra=()):
        lam.notas = notas + list(extra)
        cajetin.dibujar(lam, plantilla, datos_cajetin(d, lam, fecha, disenador,
                        f"{lam.numero}/{total}", plantilla), validar.RAIZ)  # fmt: skip
        out.append(lam)

    mods = modulos()
    # --- Hoja 1 ----------------------------------------------------------------------------
    lam = nueva(1, "DIS", "Localización, distribución de módulos y materiales")
    lam.texto((14, 258), f"DISTRIBUCIÓN DE MÓDULOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 14, 244, 1, "Localización y resumen del sistema")
    lam.texto((22, 239.5), f"Conjunto: {d['lat']:.2f}, {d['lon']:.2f} · Puerto Colombia "
              "(Atlántico)", 1.4, "NOTA")  # fmt: skip
    _resumen(lam, 14, 234, d, mods, ancho=96, orientacion=orient,
             estructura="Carport de acero galvanizado")  # fmt: skip
    m = Marco(todo, (112, 64, 140, 176), n_opciones=(75, 100, 125, 150))
    _planta(lam, m)
    _norte(lam, 246, 248)
    _escala(lam, 116, 64, m.n)
    _titulo_vista(lam, 116, 58 + 0, 2, "Distribución de módulos (cubierta)", f"ESC 1:{m.n}")
    _caja_texto(lam, (16, 190), [
        "Tejas de fibrocemento (8,05 × 3,17 m): no reciben carga.",
        f"Carport de acero galvanizado: {N_P} vigas; P1–P{N_LOSA} apoyadas en la losa del",
        "piso superior y en columnas sobre la corona este; P7 sobre la losa de los aires.",
        "Módulos verticales en una fila, horizontales, a nivel de la losa (+7,00).",
    ], h=1.25)  # fmt: skip
    tabla_materiales_compacta(lam, 256, 250, materiales_obra(d, L))
    cerrar(lam, ["Materiales: cableado y canalización con las distancias de obra + 10 %."])

    # --- Hoja 2 ----------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    lam.texto((14, 258), f"RUTAS DE CABLEADO DC Y AC · {titulo}", 3.0, "TEXTO", negrita=True)
    m = Marco(todo, (14, 66, 256, 182), n_opciones=(75, 100, 125))
    _planta(lam, m)

    def en_planta(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    reservar(lam, [m(dc[0][:2])])
    ruta_planta(lam, m, en_planta(dc), "DC", "#f6c9c4", "DC-", pos=0.4)
    ruta_planta(lam, m, en_planta(ac), "AC", "#cfe0f5", "AC-", pos=0.5)
    caja_paso(lam, m(dc[0][:2]), 2.4)
    _norte(lam, 258, 248)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 16, 60, 1, "Rutas de cableado DC y AC", f"ESC 1:{m.n}")
    sfx = " (lineal de obra)" if obra else ""
    _caja_texto(lam, (278, 104), [
        "RUTA DC (rojo)", 'Coraza 1" por la estructura, baja por la columna y la fachada este',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        "Entra por debajo al inversor",
        f"Longitud total DC: {L['dc_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (278, 80), [
        "RUTA AC (azul)", "IMC por la fachada este a 3 m (nivel 2) hacia el punto de conexión",
        "Alimentadores según el unifilar (DEYE trifásico, 6 AWG)",
        f"Longitud total AC: {L['ac_total']:.1f} m{sfx}",
    ], h=1.25)  # fmt: skip
    _detalle_dc(lam, 278, 112, d, "Baja por la columna y la fachada este")
    cerrar(lam, ["Cable tipo PV-PVC-SR-DB-FR-90°C-Cu-TC-AD7, 1.8 kVdc para conductores DC."])

    # --- Hoja 3 ----------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Fachada con equipos y esquema 3D")
    lam.texto((14, 258), f"UBICACIÓN DE EQUIPOS · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, "Alzado de la fachada este (patio) con equipos y rutas",
                  "ESC 1:60")  # fmt: skip
    alzado_fachada(lam, 36, 84, d, k=1 / 60)
    _titulo_vista(lam, 262, 248, 2, "Esquema 3D", "SIN ESCALA")
    isometrico(lam, (258, 60, 148, 182), dc, ac, enlace)
    cerrar(lam, ["Alimentadores AC en 6 AWG Cu según el unifilar (DEYE trifásico)."])

    # --- Hoja 4 ----------------------------------------------------------------------------
    lam = nueva(4, "EST", "Estructura carport: planta, cortes y elementos")
    lam.texto((14, 258), f"ESTRUCTURA CARPORT · {titulo}", 3.0, "TEXTO", negrita=True)
    _titulo_vista(lam, 16, 248, 1, "Planta de la estructura (norte a la derecha)", "ESC 1:60")
    planta_estructura(lam, 34, 176)
    _titulo_vista(lam, 16, 164, 2, "Corte A-A (longitudinal, visto desde el este)", "ESC 1:60")
    corte_longitudinal(lam, 34, 128)
    _titulo_vista(lam, 268, 248, 3, "Corte B-B (pórtico P1, visto desde el sur)", "ESC 1:30")
    corte_transversal(lam, 248, 172, d)
    yy = tabla_elementos(lam, 16, 112)
    for i, t in enumerate(NOTAS_EST):
        lam.texto((16, yy - 3.5 - i * 3.0), t, 1.15 if i else 1.3, "TEXTO", negrita=i == 0)
    cerrar(lam, ["Estructura: predimensionamiento, a verificar por ingeniero estructural."])

    # --- Hoja 5 ----------------------------------------------------------------------------
    lam = nueva(5, "EST", "Detalles de la estructura carport")
    lam.texto((14, 258), f"DETALLES DE LA ESTRUCTURA CARPORT · {titulo}", 3.0, "TEXTO",
              negrita=True)  # fmt: skip
    _titulo_vista(lam, 16, 248, 1, "Anclaje de la columna a la corona", "ESC 1:5")
    det_anclaje(lam, 26, 186)
    _titulo_vista(lam, 150, 248, 2, "Unión viga – columna y amarre", "ESC 1:5")
    det_union(lam, 196, 168)
    _titulo_vista(lam, 290, 248, 3, "Fijación del riel y del módulo", "ESC 1:4")
    det_riel(lam, 318, 176)
    _titulo_vista(lam, 150, 140, 4, "Apoyo de la viga en la losa del piso superior", "ESC 1:10")
    det_apoyo_losa(lam, 206, 104)
    _titulo_vista(lam, 268, 140, 5, "Estructura en 3D (módulos punteados)", "SIN ESCALA")
    iso_estructura(lam, (266, 58, 138, 78))
    cerrar(lam, ["Estructura: predimensionamiento, a verificar por ingeniero estructural."])
    return out


def casa_poblado() -> dict[str, Any]:
    """Casa 13 con sus coordenadas (privado/insumos/poblado.json, 2 decimales en los planos)."""
    pos = json.loads((INSUMOS / "poblado.json").read_text(encoding="utf-8"))
    return {**CASA, "lat": float(pos["lat"]), "lon": float(pos["lon"])}


def datos() -> dict[str, Any]:
    bib = validar.cargar_biblioteca()
    c = casa_poblado()
    modulo = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan([c], modulo)
    return datos_casa(c, filas[0], bib)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_poblado")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    args = p.parse_args(argv)
    d = datos()
    lams = laminas(d, args.fecha, _disenador())
    print(a_pdf(lams, SALIDA / uc.archivo_pdf(lams[0].codigo)))
    uni = uc.laminas_casa(d, args.fecha, _disenador())
    print(a_pdf(uni, SALIDA / f"{uni[0].codigo}.pdf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
