"""Conjunto Natura (Barranquilla): planos, unifilar en serie con respaldo total y escena del render.

DEYE 15 kW trifásico, torre GB-L de 4 módulos y 12 módulos JA 595 a 5° en un solo plano: 2 filas
de 5 y 2 más al norte (ampliación marcada por el usuario 2026-12-30: 2 + 2 módulos y 4 baterías).
Marco local en mm: x = 0 en la cara este del
cuarto de ladrillo y +x hacia la terraza; y = 0 en la esquina izquierda (sur) de esa pared y +y
hacia la puerta; z = 0 en el piso de la terraza. +y apunta a 9,6° (azimut) y +x a 99,6°.

Los equipos van en los 3,42 m medidos por el usuario entre la esquina y la hoja de la puerta.

    python -m engine.planos.casas_natura [--fecha AAAA-MM-DD] [--escena salida.json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import Polygon, box

from engine import validar
from engine.planos import cajetin
from engine.planos.casas_primavera import (
    Marco,
    _arco,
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
    rotulos_string,
    ruta_planta,
    tabla_materiales_compacta,
    tabla_tramos,
    tubo,
)
from engine.planos.casas_riomar import _camara, _norte_girado, _rect, _rot
from engine.planos.lamina import Lamina, a_pdf
from engine.planos.unifilar_casas import (
    SALIDA,
    _disenador,
    _f,
    codigo_plano,
    datos_cajetin,
    datos_casa,
    laminas_casa,
)
from engine.planos.vista_render import cota, poner
from engine.simulacion import pvsyst

CASA = {
    "ciudad": "BARRANQUILLA", "proyecto": "NATURA", "casa": "TERRAZA",
    "inversor": "DEYE 15 kW", "tipo": "Trifasico", "modulos": 12, "baterias": 4, "bms": 1,
    "smartguard": "N/A", "kwp_excel": 7.14, "lat": 11.02, "lon": -74.86,
    "tmin_c": 15.0,  # confirmada por el usuario (proyecto.json)
}  # fmt: skip
AZ_Y, AZ_X = 9.6, 99.6

# ------------------------------------------------------------------------- terraza existente
L_CUARTO, F_CUARTO, H_CUARTO = 8980.0, 4280.0, 3200.0  # planta de Maps; alto estimado de la foto
Y_LIBRE = 3420.0  # espacio disponible para equipos (medido por el usuario)
PUERTA = (4320.0, 5270.0, 2150.0)  # vano: y0, y1, alto (foto, escala de los 3,42 m)
HOJA = 900.0  # hoja abierta contra la pared, de 3,42 a 4,32 m
CLARABOYA = (700.0, 2700.0, 5880.0, 8280.0, 500.0)  # a 0,70 m de la pared (usuario); 2,0 × 2,4 m
H_PRETIL, E_PRETIL = 1100.0, 150.0
X_ESTE, Y_SUR, Y_NORTE = 10990.0, -2990.0, 11960.0
QUIEBRE = (7450.0, 5900.0)  # quiebre del pretil junto a la claraboya (foto)
TERRAZA = [(-7270, Y_SUR), (X_ESTE, Y_SUR), (X_ESTE, QUIEBRE[1]), QUIEBRE, (QUIEBRE[0], Y_NORTE),
           (-7270, Y_NORTE)]  # fmt: skip
H_PISO = 3000.0  # altura entre pisos (usuario)
Z_TECHO2 = -3350.0  # bajo la losa del techo del piso −2
Y_PC = CLARABOYA[3] + 3000.0  # 3 m a la izquierda, mirando la claraboya desde la puerta (usuario)

# ------------------------------------------------------------------------- módulos y estructura
INCL = 5.0
C5, S5, T5 = (f(math.radians(INCL)) for f in (math.cos, math.sin, math.tan))
L_M, A_M, E_M, SEP = 2278.0, 1134.0, 30.0, 30.0
X_M0, Y_M0, Z_M0 = 1406.0, 790.0, 300.0  # borde bajo a 30 cm de la losa (usuario)
ANCHO_C = 5 * A_M + 4 * SEP
LARGO_C = (2 * L_M + SEP) * C5
# ampliación norte: 2 módulos en las columnas 3 y 4, entre la claraboya y el pretil
COL_N = 2
X_N0 = X_M0 + COL_N * (A_M + SEP)
X_N1 = X_N0 + 2 * A_M + SEP
LARGO_T = (3 * L_M + 2 * SEP) * C5
STRINGS = [6, 6]
RIEL = 542.0  # riel al borde del módulo (detalle tipo)
H_RIEL = 40.0
BLOQUE = (400.0, 250.0, 100.0)


def z_mod(y: float) -> float:
    """Cara inferior de los módulos: un solo plano a 5° que sube hacia +y (cae al sur)."""
    return Z_M0 + (y - Y_M0) * T5


def modulos() -> list[dict[str, float]]:
    """En orden de los strings (fila, columna), cada uno en U para acortar el regreso.

    S1.1.1: las 3 columnas del lado del cuarto (sombra de la tarde); S1.2.1: las otras 6.
    """
    s1 = [(0, 0), (0, 1), (0, 2), (1, 2), (1, 1), (1, 0)]
    s2 = [(0, 3), (0, 4), (1, 4), (1, 3), (2, 3), (2, 2)]
    out = []
    for f, c in s1 + s2:
        x0, y0 = X_M0 + c * (A_M + SEP), Y_M0 + f * (L_M + SEP) * C5
        out.append({"x0": x0, "x1": x0 + A_M, "y0": y0, "y1": y0 + L_M * C5,
                    "z0": z_mod(y0), "z1": z_mod(y0 + L_M * C5)})  # fmt: skip
    return out


def rieles() -> list[float]:
    """y de los 6 rieles (2 por fila, a 542 mm de los bordes)."""
    return [Y_M0 + (f * (L_M + SEP) + s) * C5 for f in range(3) for s in (RIEL, L_M - RIEL)]


def tramo(i: int) -> tuple[float, float]:
    """x inicial y final del riel i."""
    return (X_M0, X_M0 + ANCHO_C) if i < 4 else (X_N0, X_N1)


def patas(i: int) -> list[float]:
    """x de las patas del riel i: 5 en los largos y 3 en los de la ampliación norte."""
    a, b = tramo(i)
    n = 5 if i < 4 else 3
    return [a + 150 + k * (b - a - 300) / (n - 1) for k in range(n)]


# ------------------------------------------------------------------------- equipos y rutas
# (x0, x1, y0, y1, z0, z1), dimensiones de ficha; de la esquina hacia la puerta
BATERIA = (10.0, 395.0, 300.0, 840.0, 0.0, 1090.0)
INVERSOR = (10.0, 257.0, 1200.0, 1608.0, 1300.0, 1978.0)
TABLERO = (10.0, 210.0, 2050.0, 2450.0, 1000.0, 1800.0)  # medidas supuestas

DESC_DC = ["Baja junto a la pata al piso", "Por el piso, en canaleta metálica",
           "Sube por la pared y entra por debajo al inversor"]  # fmt: skip
DESC_AC = ["Sube del tablero FV", "Sobre la puerta (z = 2,65 m)", "Baja después de la puerta",
           "Por el piso a la claraboya", "Sube por el brocal", "Pasamuro del brocal",
           "Vacío de la claraboya (2 pisos)", "Techo del piso −2, a la izquierda",
           "Baja al tablero existente"]  # fmt: skip


def rutas() -> dict[str, list[tuple[float, float, float]]]:
    xp, xd, y_d = 60.0, X_M0 + 150, 1330.0
    dc = [(xd, y_d, z_mod(y_d) - H_RIEL), (xd, y_d, 45), (xp, y_d, 45), (xp, y_d, INVERSOR[4])]
    xa, ya = 70.0, 2250.0
    y_b = 5620.0
    xc = CLARABOYA[0] + 90
    ac = [(xa, ya, TABLERO[5]), (xa, ya, 2650), (xa, y_b, 2650), (xa, y_b, 45), (xc, y_b, 45),
          (xc, y_b, 380), (xc, 6060, 380), (xc, 6060, Z_TECHO2), (xc, Y_PC, Z_TECHO2),
          (xc, Y_PC, -4100)]  # fmt: skip
    bat = [(xp, 570, BATERIA[5]), (xp, 570, 1195), (xp, 1262, 1195), (xp, 1262, INVERSOR[4])]
    enlace = [(xp, 1500, INVERSOR[4]), (xp, 1500, 850), (xp, 2250, 850), (xp, 2250, TABLERO[4])]
    return {"dc": dc, "ac": ac, "enlace": enlace, "bat": bat}


def longitudes() -> dict[str, Any]:
    r = rutas()
    dc = sum(_largos(_fusionar(r["dc"])))
    q, m = r["dc"][0], modulos()

    def lejos(e):
        return abs((e["x0"] + e["x1"]) / 2 - q[0]) + abs((e["y0"] + e["y1"]) / 2 - q[1])

    fv = [round(dc + max(lejos(a), lejos(b)) / 1000, 1) for a, b in ((m[0], m[5]), (m[6], m[11]))]
    return {"dc": round(dc, 1), "cable_fv": fv,
            "ac": round(sum(_largos(_fusionar(r["ac"]))), 1),
            "enlace": round(sum(_largos(r["enlace"])), 1),
            "bat": round(sum(_largos(r["bat"])), 1)}  # fmt: skip


SUPUESTOS = [
    "Medido por el usuario: 3,42 m de pared para equipos, claraboya a 0,70 m de la pared, pisos "
    "de 3,0 m. Los módulos pueden cruzar la línea amarilla del piso.",
    "Estimado de las fotos y de Maps (verificar en obra): puerta 0,95 × 2,15 m, alto del cuarto "
    "3,20 m, claraboya 2,4 × 2,0 m con brocal de 0,50 m, pretil de 1,10 m y contorno.",
    "Supuesto: medidas del tablero FV (40×80×20 cm) y posición del tablero existente.",
]


# ------------------------------------------------------------------------- datos
def datos() -> dict[str, Any]:
    bib = validar.cargar_biblioteca()
    mod = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan([CASA], mod)
    d = datos_casa(CASA, filas[0], bib)
    if d["strings"] != STRINGS:
        raise ValueError(f"se esperaban strings 6 + 6 y el plan da {d['strings']}")
    L = longitudes()
    rho = 0.02097  # Ω·mm²/m, Cu a 75 °C (templates/criterios_electricos.json)
    i_ac = d["inv"]["corriente_max_salida_ac_a"]
    L["dv_ac"] = 100 * math.sqrt(3) * i_ac * rho * L["ac"] / 13.3 / 220
    L["dv_dc"] = [
        100 * 2 * v * d["imp"] * rho / 4 / u
        for v, u in zip(L["cable_fv"], d["vmp_60"], strict=True)
    ]
    d["L"] = L
    d["dist"] = (L["dc"], L["ac"])
    al = d["fam"]["alim_inversor"]
    d["fam"] = {**d["fam"],
                "alim_inversor": [*al[:3], f'Coraza 1½"   L={_f(L["enlace"], 1)} metros'],
                "cable_bateria": [*d["fam"]["cable_bateria"][:-1],
                                  f"L={_f(L['bat'], 1)} metros"]}  # fmt: skip
    d["localizacion"] = "Barranquilla (11.02, -74.86)"
    d["titulo_unifilar"] = "DIAGRAMA UNIFILAR - CONJUNTO NATURA (SERIE, RESPALDO TOTAL)"
    d["titulo_proyecto"] = f"Solar FV + BESS Conjunto Natura – {_f(d['kwp'])} kWp"
    return d


def materiales(d, L) -> list[tuple]:
    def m_(v):
        return math.ceil(v * 1.10)

    n_p = sum(len(patas(i)) for i in range(6))
    fv = sum(L["cable_fv"])
    return [
        ("GENERACIÓN FV", "Módulo FV JAM72D40-595/MB 595 Wp", "und", 12, "S1.1.1 y S1.2.1"),
        ("", "Inversor híbrido DEYE SUN-15K-SG01HP3-US-AM2", "und", 1, "En serie"),
        ("ALMACENAMIENTO", "Módulo de batería DEYE GB-L (GB-LM4.0)", "und", 4, "409,6 V"),
        ("", "BMS GB-LBS y base GB-LBase", "und", 1, "Una torre"),
        ("ESTRUCTURA 5°", "Riel de aluminio de 5,81 m (con empalme)", "und", 4, "2 por fila de 5"),
        ("", "Riel de aluminio de 2,32 m", "und", 2, "Ampliación norte"),
        ("", "Pata de aluminio con platina (6 alturas)", "und", n_p, "Hoja 4"),
        ("", "Bloque lastrado con caucho bajo la base", "und", n_p, "Peso: cálculo de viento"),
        ("", "Riostra diagonal", "und", 6, "Líneas extremas"),
        ("", "Mid clamp con grounding", "und", 18, "4 y 1 por riel"),
        ("", "End clamp con grounding", "und", 12, "2 por riel"),
        ("CABLEADO DC", "Cable FV 4 mm² 1,8 kVdc (rojo +)", "m", m_(fv), "S1.1.1 y S1.2.1"),
        ("", "Cable FV 4 mm² 1,8 kVdc (negro -)", "m", m_(fv), ""),
        ("", "Cable Cu 8 AWG verde (tierra)", "m", m_(L["dc"] + 18), "Equipotencialización"),
        ("", "Conector MC4 (par)", "par", 4, ""),
        ("", 'Coraza americana 1" (DC)', "m", m_(L["dc"]), ""),
        ("", "Canaleta metálica de piso", "m", m_(1.5), "Cruce del paso"),
        ("", "Caja de paso 10×10 cm IP66", "und", 1, "Bajo los módulos"),
        ("ACOMETIDA AC", "Cable Cu 6 AWG THHN/THWN-2 (3F + N)", "m", m_(4 * L["ac"]), "Al P.C."),
        ("", "Cable Cu 8 AWG THHN/THWN-2 verde (T)", "m", m_(L["ac"]), ""),
        ("", 'Tubería IMC 2" (tramos de 3 m)', "und", math.ceil(L["ac"] * 1.1 / 3), ""),
        ("", 'Curva IMC 2" 90°', "und", len(DESC_AC) - 1, ""),
        ("TABLERO FV", "Tablero FV con transferencia K1, IP66", "und", 1, "Según unifilar"),
        ("", "Medidor DTSY23S y módem IN1043", "und", 2, "Según unifilar"),
        ("SEÑALIZACIÓN", "Kit de rótulos (doble fuente, peligro)", "und", 1, "Según unifilar"),
    ]  # fmt: skip


# ------------------------------------------------------------------------- plantas
def _planta(lam, m: Marco, corte, con_modulos=True, equipos=True) -> None:
    zona = box(*corte)

    def pol(g, capa, rel=None, trazo="continuo"):
        g = g.intersection(zona)
        for q in getattr(g, "geoms", [g]):
            if not q.is_empty and q.geom_type == "Polygon":
                m.pol(lam, q, capa, rel, trazo)

    t = Polygon(TERRAZA)
    pol(t.buffer(E_PRETIL, join_style=2), "CUBIERTA", "#c9c9c6")
    pol(t, "CUBIERTA", "#e3f1ef")
    pol(box(-F_CUARTO, 0, 0, L_CUARTO), "CUBIERTA", "#cdc5bc")
    pol(box(-150, PUERTA[0], 0, PUERTA[1]), "CUBIERTA", "#ffffff")
    a, b = m((15, PUERTA[0])), m((100, Y_LIBRE))
    lam.linea(a, b, "EQUIPO")
    c = m((0, PUERTA[0]))
    _arco(lam, c, HOJA * m.k, -86, 90, "NOTA")
    x0, x1, y0, y1, _ = CLARABOYA
    pol(box(x0, y0, x1, y1), "CUBIERTA", "#9fcfca")
    pol(box(x0 + 150, y0 + 150, x1 - 150, y1 - 150), "CUBIERTA", "#d5e8f5")
    for p, q in (((x0 + 1000, y0 + 150), (x0 + 1000, y1 - 150)),
                 ((x0 + 150, y0 + 1200), (x1 - 150, y0 + 1200))):  # fmt: skip
        lam.linea(m(p), m(q), "NOTA")
    if con_modulos:
        for q, t_ in zip(modulos(), rotulos_string(STRINGS, 12), strict=True):
            pol(
                box(q["x0"], q["y0"], q["x1"], q["y1"]),
                "MODULO",
                "#a9c4ea" if t_.startswith("1.1") else "#b4e3c4",
            )
            lam.texto(m(((q["x0"] + q["x1"]) / 2, (q["y0"] + q["y1"]) / 2)), t_, 1.4, "TEXTO",
                      "centro")  # fmt: skip
    if equipos:
        for c, col in ((TABLERO, "#f7d9a8"), (INVERSOR, "#f4b6b0"), (BATERIA, "#c8e6c9")):
            pol(box(c[0], c[2], c[1], c[3]), "EQUIPO", col)


# ------------------------------------------------------------------------- alzado de la pared
def alzado(lam, x, y, k) -> None:
    """Pared del cuarto vista de frente desde la terraza (izquierda: esquina sur)."""

    def p(yy, z):
        return (x + yy * k, y + z * k)

    def r(y0, y1, z0, z1, capa, rel, trazo="continuo"):
        lam.rect(*p(y0, z0), (y1 - y0) * k, (z1 - z0) * k, capa, rel, trazo)

    r(-500, L_CUARTO, -120, 0, "CUBIERTA", "#9fcfca")
    r(0, L_CUARTO, 0, H_CUARTO, "CUBIERTA", "#efe9e2")
    r(0, L_CUARTO, H_CUARTO - 220, H_CUARTO, "CUBIERTA", "#d8cfc5")
    r(PUERTA[0], PUERTA[1], 0, PUERTA[2], "CUBIERTA", "#8d9499")
    r(Y_LIBRE, PUERTA[0], 40, PUERTA[2] + 30, "CUBIERTA", "#dfe4e8")
    for z in (150, 1000, 1080, PUERTA[2] - 60):
        lam.linea(p(Y_LIBRE + 60, z), p(PUERTA[0] - 60, z), "NOTA")
    r(0, Y_LIBRE, 0, PUERTA[2] + 250, "ROJO", None, "discontinuo")
    rt = {q: [(b, c) for _a, b, c in _fusionar(v)] for q, v in rutas().items()}
    tubo(lam, [p(*q) for q in rt["dc"][-2:]], 1.3, "DC", "#f6c9c4")
    tubo(lam, [p(*q) for q in rt["bat"]], 1.1, "DC", "#f6c9c4")
    tubo(lam, [p(*q) for q in rt["enlace"]], 1.5, "AC", "#cfe0f5")
    tubo(lam, [p(*q) for q in rt["ac"][:4]], 1.7, "AC", "#cfe0f5")
    r(CLARABOYA[2], CLARABOYA[3], 0, CLARABOYA[4], "CUBIERTA", "#9fcfca")
    lam.texto(p(7080, 220), "CLARABOYA (en primer plano)", 1.3, "TEXTO", "centro", negrita=True)
    for c, col, t in ((TABLERO, "#fdf3dd", ["TABLERO", "FV + K1", "40×80×20"]),
                      (INVERSOR, "#fdeceb", ["INVERSOR", "DEYE 15K", "408×678"]),
                      (BATERIA, "#eaf6eb", ["GB-L ×4", "14,72 kWh", "540×1090"])):  # fmt: skip
        r(c[2], c[3], c[4], c[5], "EQUIPO", col)
        cx, cz = p((c[2] + c[3]) / 2, (c[4] + c[5]) / 2)
        for i, s in enumerate(t):
            lam.texto((cx, cz + 2.4 - i * 2.4), s, 1.15, "TEXTO", "centro", negrita=i == 0)
    lam.texto(p((PUERTA[0] + PUERTA[1]) / 2, 1250), "PUERTA", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(p((Y_LIBRE + PUERTA[0]) / 2, 1500), "HOJA", 1.3, "TEXTO", "centro", negrita=True)
    lam.texto(p((Y_LIBRE + PUERTA[0]) / 2, 1360), "ABIERTA", 1.1, "TEXTO", "centro")
    ys = [0, BATERIA[2], BATERIA[3], INVERSOR[2], INVERSOR[3], TABLERO[2], TABLERO[3], Y_LIBRE,
          PUERTA[0], PUERTA[1], rutas()["ac"][3][1], CLARABOYA[2], CLARABOYA[3]]  # fmt: skip
    for i, (a, b) in enumerate(zip(ys[:-1], ys[1:], strict=True)):
        _cota(lam, p(a, -120), p(b, -120), _f((b - a) / 1000), -(3.5 if i % 2 == 0 else 7.2), 1.15)
    _cota(lam, p(0, -120), p(Y_LIBRE, -120), "3,42 disponibles para equipos (medido)", -11.5, 1.4)
    _cota(lam, p(Y_LIBRE, -120), p(L_CUARTO, -120), f"{_f((L_CUARTO - Y_LIBRE) / 1000)}", -11.5)
    _cota(lam, p(-60, 0), p(-60, H_CUARTO), "3,20", 5, 1.3)
    _cota(lam, p(1080, 0), p(1080, INVERSOR[4]), "1,30", -0.6, 1.15)
    _cota(lam, p(TABLERO[3] + 60, 0), p(TABLERO[3] + 60, TABLERO[4]), "1,00", -1.5, 1.15)
    _cota(lam, p(TABLERO[3] + 560, 0), p(TABLERO[3] + 560, 2650), "2,65 (AC)", -1.5, 1.15)
    _cota(lam, p(PUERTA[1] + 60, 0), p(PUERTA[1] + 60, PUERTA[2]), "2,15", -1.2, 1.15)
    _cota(lam, p(BATERIA[2] - 60, 0), p(BATERIA[2] - 60, BATERIA[5]), "1,09", 1.2, 1.15)


# ------------------------------------------------------------------------- estructura
def planta_estructura(lam, m: Marco) -> None:
    for q in modulos():
        _rect(lam, m, (q["x0"], q["x1"], q["y0"], q["y1"]), "MODULO", "#eef3fb")
    for i, y in enumerate(rieles()):
        a, b = tramo(i)
        _rect(lam, m, (a - 10, b + 10, y - 20, y + 20), "MODULO", "#5d83c4")
        for x in patas(i):
            _rect(lam, m, (x - BLOQUE[0] / 2, x + BLOQUE[0] / 2, y - BLOQUE[1] / 2,
                           y + BLOQUE[1] / 2), "ESTRUCTURA", None, "discontinuo")  # fmt: skip
            _rect(lam, m, (x - 25, x + 25, y - 25, y + 25), "ESTRUCTURA", "#333333")
    x1, y1, y2 = X_M0 + ANCHO_C, Y_M0 + LARGO_C, Y_M0 + LARGO_T
    p = patas(0)
    for a, b in zip(p[:-1], p[1:], strict=True):
        _cota(lam, m((a, Y_M0)), m((b, Y_M0)), _f((b - a) / 1000), -3, 1.25)
    _cota(lam, m((X_M0, Y_M0)), m((x1, Y_M0)), _f(ANCHO_C / 1000), -6.5, 1.4)
    p = patas(4)
    for a, b in zip(p[:-1], p[1:], strict=True):
        _cota(lam, m((a, y2)), m((b, y2)), _f((b - a) / 1000), 3.5, 1.25)
    _cota(lam, m((X_N0, y2)), m((X_N1, y2)), _f((X_N1 - X_N0) / 1000), 8, 1.4)
    _cota(lam, m((X_M0, y1)), m((X_N0, y1)), _f((X_N0 - X_M0) / 1000), 4, 1.25)
    ys = [Y_M0, *rieles(), y2]
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        _cota(lam, m((x1, b)), m((x1, a)), _f((b - a) / 1000), 4, 1.25)
    _cota(lam, m((x1, y2)), m((x1, Y_M0)), _f(LARGO_T / 1000), 9, 1.4)


def corte_estructura(lam, x, y, k) -> None:
    """Corte por una línea de patas, mirando al oeste: el borde bajo (sur) a la izquierda."""

    def p(yy, z):
        return (x + (yy - Y_M0) * k, y + z * k)

    lam.rect(*p(Y_M0 - 300, -120), (LARGO_T + 600) * k, 120 * k, "CUBIERTA", "#9fcfca")
    r = rieles()
    for yr in r:
        z = z_mod(yr) - H_RIEL
        lam.rect(*p(yr - BLOQUE[1] / 2, 0), BLOQUE[1] * k, BLOQUE[2] * k, "ESTRUCTURA", "#cfcfcf")
        lam.rect(*p(yr - 20, BLOQUE[2]), 40 * k, (z - BLOQUE[2]) * k, "ESTRUCTURA", "#c9ced3")
    for a, b in ((r[0], r[1]), (r[2], r[3]), (r[4], r[5])):
        lam.linea(p(a, BLOQUE[2] + 40), p(b, z_mod(b) - H_RIEL - 40), "ESTRUCTURA")
    for q in (modulos()[k] for k in (6, 9, 10)):
        a, b = p(q["y0"], q["z0"]), p(q["y1"], q["z1"])
        lam.polilinea([a, b, (b[0], b[1] + E_M * k), (a[0], a[1] + E_M * k)], "MODULO", True,
                      "#27406e")  # fmt: skip
    for yr in r:
        lam.rect(*p(yr - 20, z_mod(yr) - H_RIEL), 40 * k, H_RIEL * k, "MODULO", "#5d83c4")
        _cota(lam, p(yr + 230, 0), p(yr + 230, z_mod(yr) - H_RIEL),
              _f((z_mod(yr) - H_RIEL) / 1000), -2.2, 1.25)  # fmt: skip
    y1 = Y_M0 + LARGO_T
    _cota(lam, p(Y_M0 - 60, 0), p(Y_M0 - 60, Z_M0), "0,30", 3, 1.3)
    _cota(lam, p(y1 + 60, 0), p(y1 + 60, z_mod(y1)), _f(z_mod(y1) / 1000), -3, 1.3)
    ys = [Y_M0, *r, y1]
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        _cota(lam, p(a, -120), p(b, -120), _f((b - a) / 1000), -4, 1.25)
    _cota(lam, p(Y_M0, -120), p(y1, -120), f"{_f(LARGO_T / 1000)} en planta", -8.5, 1.3)
    lam.texto((p(Y_M0 + 1700, 0)[0], p(0, z_mod(y1))[1] + 3), "5° · cae al sur (189,9°)", 1.6,
              "TEXTO", "centro", negrita=True)  # fmt: skip


def detalle_pata(lam, x, y, k=1 / 5) -> None:
    """Pata, riel y grapa intermedia, ESC 1:5 (vista a lo largo del riel cortada)."""
    lam.rect(x - 45, y - 6, 100, 6, "CUBIERTA", "#9fcfca")
    lam.rect(x - 40, y, 80, 1.2, "ESTRUCTURA", "#333333")
    lam.rect(x - 40, y + 1.2, 80, 100 * k, "ESTRUCTURA", "#d6d6d6")
    yb = y + 1.2 + 100 * k
    lam.rect(x - 10, yb, 20, 1.2, "ESTRUCTURA", "#9aa1a8")
    for s in (-7.5, 6.5):
        lam.rect(x + s, yb - 8, 1, 10.4, "ROJO", "#e6b0aa")
    lam.rect(x - 4, yb + 1.2, 8, 14, "ESTRUCTURA", "#dfe3e6")
    lam.polilinea([(x - 6, yb + 9), (x + 6, yb + 11)], "NOTA")
    lam.polilinea([(x - 6, yb + 10), (x + 6, yb + 12)], "NOTA")
    yr = yb + 15.2
    lam.rect(x - 45, yr, 90, H_RIEL * k, "MODULO", "#d9dfe6")
    ym = yr + H_RIEL * k
    lam.rect(x - 45, ym, 42, E_M * k, "MODULO", "#27406e")
    lam.rect(x + 3, ym, 42, E_M * k, "MODULO", "#27406e")
    lam.rect(x - 5, ym + E_M * k, 10, 1, "ESTRUCTURA", "#777777")
    lam.rect(x - 0.5, ym - 4, 1, E_M * k + 5, "ROJO", "#e6b0aa")
    for a, dy, t in (
        ((x + 4, ym + E_M * k + 0.5), 5, "Mid clamp con grounding (30 mm)"),
        ((x + 42, ym + 3), 0.5, "Módulo JAM72D40-595/MB"),
        ((x + 42, yr + 4), -3.5, "Riel de aluminio 40 mm"),
        ((x + 3.5, yb + 7), 0, "Pata de aluminio 40×40 (6 alturas)"),
        ((x + 9, yb + 0.6), 0, "Platina y anclajes al bloque"),
        ((x + 38, y + 12), 0, "Bloque lastrado 400×250×100"),
        ((x + 38, y + 0.6), -1.5, "Caucho: no perforar el manto"),
    ):
        b = (x + 52, a[1] + dy)
        _guia(lam, a, b)
        lam.texto((b[0] + 0.8, b[1]), t, 1.3, "TEXTO", "izq_medio")


# ------------------------------------------------------------------------- corte de la bajante
def corte_bajante(lam, x, y, k) -> None:
    """Corte vertical paralelo a la pared, por el vacío de la claraboya, mirando al cuarto."""

    def p(yy, z):
        return (x + yy * k, y + z * k)

    def r(y0, y1, z0, z1, capa, rel, trazo="continuo"):
        lam.rect(*p(y0, z0), (y1 - y0) * k, (z1 - z0) * k, capa, rel, trazo)

    y0, y1 = -400.0, 11900.0
    c0, c1 = CLARABOYA[2], CLARABOYA[3]
    r(0, L_CUARTO, 0, H_CUARTO, "CUBIERTA", "#efe9e2")
    r(PUERTA[0], PUERTA[1], 0, PUERTA[2], "CUBIERTA", "#8d9499")
    r(c0 + 150, c1 - 150, -2 * H_PISO, CLARABOYA[4], "CUBIERTA", "#eef6fb")
    for z in (0, -H_PISO):
        r(y0, c0, z - 200, z, "CUBIERTA", "#c4c4c0")
        r(c1, y1, z - 200, z, "CUBIERTA", "#c4c4c0")
    r(y0, y1, -2 * H_PISO - 200, -2 * H_PISO, "CUBIERTA", "#c4c4c0")
    for a in (c0, c1 - 150):
        r(a, a + 150, 0, CLARABOYA[4], "CUBIERTA", "#9fcfca")
    r(c0 - 60, c1 + 60, CLARABOYA[4], CLARABOYA[4] + 40, "CUBIERTA", "#bfe0f2")
    for c, col in ((TABLERO, "#f7d9a8"), (INVERSOR, "#f4b6b0"), (BATERIA, "#c8e6c9")):
        r(c[2], c[3], c[4], c[5], "EQUIPO", col)
    ac = [(b, c) for _a, b, c in _fusionar(rutas()["ac"])]
    ac = [q for i, q in enumerate(ac) if i == 0 or math.dist(q, ac[i - 1]) > 1]
    tubo(lam, [p(*q) for q in ac], 1.6, "AC", "#cfe0f5")
    ya = ac[-1][0]
    r(ya - 200, ya + 200, -4900, -4100, "EQUIPO", "#f7d9a8")
    lam.texto(p(ya, -5150), "TABLERO EXISTENTE", 1.2, "TEXTO", "centro", negrita=True)
    lam.texto(p(ya, -5320), "(P.C.)", 1.2, "TEXTO", "centro", negrita=True)
    for z, t in ((100, "TERRAZA ±0,00"), (-2800, "PISO −1  (−3,00)"), (-5800, "PISO −2  (−6,00)")):
        lam.texto(p(700, z - 680 if z > 0 else z), t, 1.5, "TEXTO", negrita=True)
    lam.texto(p(7080, 900), "CLARABOYA", 1.5, "TEXTO", "centro", negrita=True)
    lam.texto(p(7300, -1500), "VACÍO", 1.5, "TEXTO", "centro", negrita=True)
    lam.texto(p(3870, 1500), "HOJA", 1.1, "NOTA", "centro")
    lam.texto(p(4795, 1200), "PUERTA", 1.1, "TEXTO", "centro")
    _cota(lam, p(y1, 0), p(y1, -H_PISO), "3,00", 4, 1.3)
    _cota(lam, p(y1, -H_PISO), p(y1, -2 * H_PISO), "3,00", 4, 1.3)
    _cota(lam, p(c1, Z_TECHO2 - 300), p(ya, Z_TECHO2 - 300), f"{_f((ya - c1) / 1000)}", -3, 1.3)
    _cota(lam, p(L_CUARTO, 0), p(L_CUARTO, H_CUARTO), "3,20", -3, 1.3)
    _cota(lam, p(ya - 400, -4900), p(ya - 400, -2 * H_PISO), "1,10", -3, 1.2)


# ------------------------------------------------------------------------- vistas (renders)
RENDERS = Path(__file__).resolve().parents[2] / "projects/natura-barranquilla/salidas"
VISTAS = {
    "equipos": _camara((4700, -350, 1750), (0, 1700, 1180), 25),
    "ruta": _camara((6300, 9400, 2700), (300, 4300, 950), 24),
    "estructura": _camara((9000, -1700, 1500), (4500, 2900, 250), 26),
    "aerea_sur": _camara((12600, -6800, 8200), (2900, 3500, 300), 32),
    "aerea_norte": _camara((11500, 14800, 8400), (2600, 3900, 300), 34),
}


def vista_equipos(lam, area) -> None:
    P = poner(lam, RENDERS / "render_equipos.jpg", VISTAS["equipos"], area)
    t, i, b, rt = TABLERO, INVERSOR, BATERIA, rutas()
    _rot(lam, area, P, (b[1], 570, 700), (0.10, 0.16), ["BATERÍA GB-L", "4 módulos + BMS"])
    _rot(lam, area, P, (i[1], 1400, 1700), (0.30, 0.80), ["INVERSOR", "DEYE SUN-15K"])
    _rot(lam, area, P, (t[1], 2250, 1650), (0.62, 0.80), ["TABLERO FV + K1", "40×80×20 cm"])
    _rot(lam, area, P, (rt["ac"][0][0], 2250, 2300), (0.62, 0.93), 'AC: IMC 2"', "AC")
    _rot(lam, area, P, (700, rt["dc"][1][1], 60), (0.52, 0.08), "DC: canaleta de piso", "DC")
    cota(lam, P(20, 0, 2050), P(20, Y_LIBRE, 2050), "3,42", pos=0.2)
    cota(lam, P(20, 1750, 0), P(20, 1750, i[4]), "1,30", pos=0.4)


def vista_ruta(lam, area) -> None:
    P = poner(lam, RENDERS / "render_ruta.jpg", VISTAS["ruta"], area)
    ac = rutas()["ac"]
    _rot(lam, area, P, (ac[1][0], 3600, 2650), (0.42, 0.93), ["ACOMETIDA AC", "IMC 2 in, 6 AWG"],
         "AC")  # fmt: skip
    _rot(lam, area, P, (ac[2][0], ac[2][1], 1500), (0.84, 0.80), "Baja después de la puerta", "AC")
    _rot(lam, area, P, (1800, 6900, 540), (0.70, 0.08), ["CLARABOYA", "baja 2 pisos"])
    _rot(lam, area, P, (INVERSOR[1], 1400, 1500), (0.12, 0.90), "EQUIPOS")
    z = CLARABOYA[4]
    cota(lam, P(0, CLARABOYA[3], z), P(CLARABOYA[0], CLARABOYA[3], z), "0,70")


def vista_estructura(lam, area) -> None:
    P = poner(lam, RENDERS / "render_estructura.jpg", VISTAS["estructura"], area)
    x1, y1 = X_M0 + ANCHO_C, Y_M0 + LARGO_C
    cota(lam, P(X_M0, Y_M0, z_mod(Y_M0)), P(x1, Y_M0, z_mod(Y_M0)), "5,79")
    cota(lam, P(x1, Y_M0, z_mod(Y_M0)), P(x1, y1, z_mod(y1)), "4,57")
    x, r = patas(0)[-1], rieles()
    _rot(lam, area, P, (x, r[0], 60), (0.30, 0.10), ["BLOQUE LASTRADO", "sobre caucho"])
    _rot(lam, area, P, (x, r[3], 450), (0.86, 0.20), "Pata de 0,61 m")
    _rot(lam, area, P, (INVERSOR[1], 1400, 1700), (0.10, 0.90), "EQUIPOS")


MEDIDAS_NOTA = ["Renders del modelo con las medidas de los planos.",
                "Las cotas mandan sobre la imagen. Contorno de la",
                "terraza, condensadoras y entorno son ambientación."]  # fmt: skip


def vistas_obra(lam) -> None:
    ars = [(14, 118, 192, 120), (212, 118, 192, 120)]
    P = {}
    for i, (k, t) in enumerate((("aerea_sur", "Aérea desde el sureste"),
                                ("aerea_norte", "Aérea desde el noreste"))):  # fmt: skip
        _titulo_vista(lam, ars[i][0], 248, i + 1, t)
        P[k] = poner(lam, RENDERS / f"render_{k}.jpg", VISTAS[k], ars[i])
    x1, y1 = X_M0 + ANCHO_C, Y_M0 + LARGO_C
    q, a = P["aerea_sur"], ars[0]
    cota(lam, q(X_M0, Y_M0, 300), q(x1, Y_M0, 300), "5,79")
    cota(lam, q(x1, Y_M0, 300), q(x1, y1, z_mod(y1)), "4,57")
    y2 = Y_M0 + LARGO_T
    y3 = y2 - L_M * C5
    cota(lam, q(X_N1, y3, z_mod(y3)), q(X_N1, y2, z_mod(y2)), "2,27")
    _rot(lam, a, q, (4000, 3000, 540), (0.42, 0.93), ["12 MÓDULOS JA 595", "5° al sur"])
    _rot(lam, a, q, (INVERSOR[1], 1400, 1500), (0.10, 0.62), ["EQUIPOS", "pared del cuarto"])
    _rot(lam, a, q, (1800, 6900, 540), (0.86, 0.90), ["CLARABOYA", "baja 2 pisos"])
    q, a = P["aerea_norte"], ars[1]
    _rot(lam, a, q, (1700, 7000, 540), (0.80, 0.10), ["CLARABOYA", "baja 2 pisos"])
    _rot(lam, a, q, (70, 4800, 2650), (0.86, 0.90), ["ACOMETIDA AC", "sobre la puerta"], "AC")
    _rot(lam, a, q, (4600, 3000, 540), (0.12, 0.20), ["12 MÓDULOS", "2 filas de 5 + 2"])
    cota(lam, q(0, 3075, z_mod(3075)), q(X_M0, 3075, z_mod(3075)), f"{_f(X_M0 / 1000)} de paso")
    L = longitudes()
    filas = [
        ("Pared para equipos (medido)", "3,42 m"), ("Campo de módulos", "5,79 × 4,57 m"),
        ("Ampliación norte", "2,30 × 2,27 m"),
        ("Paso entre pared y módulos", f"{_f(X_M0 / 1000)} m"),
        ("Borde bajo / alto de los módulos", f"0,30 / {_f(z_mod(y2) / 1000)} m"),
        ("Esquina a la batería", "0,30 m"), ("Base del inversor", "1,30 m"),
        ("Base del tablero FV", "1,00 m"), ("Tubo AC sobre la puerta", "2,65 m"),
        ("Coraza DC 1 in", f"{_f(L['dc'], 1)} m"),
        ("Cable FV por polo, S1.1.1 / S1.2.1",
         " / ".join(_f(v, 1) for v in L["cable_fv"]) + " m"),
        ("Acometida AC, IMC 2 in", f"{_f(L['ac'], 1)} m"),
    ]  # fmt: skip
    lam.texto((14, 110), "MEDIDAS PARA OBRA", 1.8, "TEXTO", negrita=True)
    for i, (t, v) in enumerate(filas):
        x, y = 14 + (i // 6) * 98, 101 - (i % 6) * 6.2
        lam.rect(x, y, 62, 6.2, "CAJETIN")
        lam.rect(x + 62, y, 32, 6.2, "CAJETIN")
        lam.texto((x + 1.5, y + 2.3), t, 1.45, "TEXTO")
        lam.texto((x + 78, y + 3.1), v, 1.45, "TEXTO", "centro", negrita=True)
    _caja_texto(lam, (214, 107), MEDIDAS_NOTA, h=1.35)


# ------------------------------------------------------------------------- láminas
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
        lam.notas = [*notas, *SUPUESTOS]
        cajetin.dibujar(lam, plantilla, datos_cajetin(d, lam, fecha, disenador,
                        f"{lam.numero}/{total}", plantilla), validar.RAIZ)  # fmt: skip
        out.append(lam)

    def titulo(lam, t):
        lam.texto((14, 258), f"{t} · CONJUNTO NATURA", 3.0, "TEXTO", negrita=True)

    # --- 1 -------------------------------------------------------------------------------
    lam = nueva(1, "DIS", "Distribución de módulos y materiales")
    titulo(lam, "DISTRIBUCIÓN DE MÓDULOS")
    _titulo_vista(lam, 14, 248, 1, "Planta de la terraza", "ESC 1:75")
    corte = (-2200, -1300, 11140, 9300)
    m = Marco(box(*corte), (10, 74, 190, 162), n_opciones=(75, 100))
    _planta(lam, m, corte)
    for c, t in ((TABLERO, "TAB"), (INVERSOR, "INV"), (BATERIA, "BAT")):
        lam.texto(m((c[1] + 90, (c[2] + c[3]) / 2)), t, 1.3, "TEXTO", "izq_medio", negrita=True)
    lam.texto(m((-1100, 2000)), "CUARTO DE", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(m((-1100, 1750)), "LADRILLO", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(m((1700, 8550)), "CLARABOYA", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(m((9100, 7600)), "FUERA DE LA TERRAZA", 1.2, "NOTA", "centro")
    x1, y1 = X_M0 + ANCHO_C, Y_M0 + LARGO_C
    _cota(lam, m((X_M0, Y_M0)), m((x1, Y_M0)), "5,79", -5, 1.5)
    _cota(lam, m((x1, y1)), m((x1, Y_M0)), "4,57", 5, 1.5)
    y2 = Y_M0 + LARGO_T
    _cota(lam, m((X_N1, y2)), m((X_N1, y2 - L_M * C5)), "2,27", 4, 1.4)
    _cota(lam, m((X_N0, y2)), m((X_N1, y2)), _f((X_N1 - X_N0) / 1000), 4, 1.4)
    _cota(lam, m((CLARABOYA[1], 6700)), m((X_N0, 6700)), _f((X_N0 - CLARABOYA[1]) / 1000), 2, 1.3)
    _cota(lam, m((0, Y_M0 - 250)), m((X_M0, Y_M0 - 250)), _f(X_M0 / 1000), -3, 1.4)
    _cota(lam, m((0, 0)), m((0, Y_LIBRE)), "3,42", 3, 1.4)
    _cota(lam, m((0, 7000)), m((CLARABOYA[0], 7000)), "0,70", 2, 1.3)
    _norte_girado(lam, 222, 236, AZ_Y)
    _escala(lam, 16, 68, m.n)
    for a, b, t in (
        (
            m((x1 - 300, 4800)),
            (208, 150),
            ["12 módulos", "a 5° al sur:", "S1.1.1 azul,", "S1.2.1 verde"],
        ),
        (m((X_ESTE + 80, 3000)), (208, 128), ["Pretil", "existente"]),
    ):
        _guia(lam, a, b)
        _caja_texto(lam, (b[0], b[1] + 2), t, h=1.2)
    _resumen(lam, 256, 256, d, modulos(), ancho=150, orientacion="Sur (189,9°), 5°",
             estructura="Aluminio sobre losa, lastrada, borde bajo a 0,30 m")  # fmt: skip
    tabla_materiales_compacta(lam, 256, 217, materiales(d, L))
    cerrar(lam, ["Cantidades de cable y canalización con 10 % de reserva."])

    # --- 2 -------------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    titulo(lam, "RUTAS DE CABLEADO DC Y AC")
    _titulo_vista(lam, 14, 248, 1, "Planta de rutas", "ESC 1:50")
    corte = (-1500, -150, 7700, 8500)
    m = Marco(box(*corte), (12, 62, 210, 182), n_opciones=(50, 75))
    _planta(lam, m, corte)

    def plano(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    ruta_planta(lam, m, plano(rt["dc"]), "DC", "#f6c9c4", "DC-", diam=1.6)
    pa = [q for q in plano(rt["ac"]) if q[1] < 8000]
    tubo(lam, [m(q) for q in pa], 2.0, "AC", "#cfe0f5")
    caja_paso(lam, m(rt["dc"][0][:2]), 3)
    caja_paso(lam, m(pa[-1]), 3)
    lam.texto(m((-120, 3050)), "AC-2 sobre la puerta: 3,37 m", 1.3, "AC", "centro", rotacion=90)
    a = m(pa[-1])
    _guia(lam, a, (a[0] + 6, a[1] + 12))
    lam.texto((a[0] + 7, a[1] + 12), "AC baja 2 pisos", 1.4, "AC", "izq_medio", negrita=True)
    for q, t in (((TABLERO[1], 2250), "Tablero FV"), ((INVERSOR[1], 1580), "Inversor"),
                 ((BATERIA[1], 570), "Batería GB-L")):  # fmt: skip
        a = m(q)
        dy = 3.5 if t == "Inversor" else 0
        _guia(lam, (a[0] - 1, a[1]), (a[0] + 8, a[1] + dy))
        lam.texto((a[0] + 8.8, a[1] + dy), t, 1.4, "TEXTO", "izq_medio", negrita=True)
    lam.texto(m((-750, 1700)), "CUARTO", 1.5, "TEXTO", "centro", negrita=True)
    _norte_girado(lam, 226, 238, AZ_Y)
    _escala(lam, 16, 60, m.n)
    _detalle_dc(lam, 262, 122, d, "Bajo los módulos y por el piso al inversor")
    _caja_texto(lam, (250, 112), [
        "RUTA DC (rojo)", 'Coraza 1" desde la caja de paso; canaleta metálica en el cruce del piso',
        f"Coraza {_f(L['dc'], 1)} m; cable por polo: S1.1.1 {_f(L['cable_fv'][0], 1)} m "
        f"(ΔV {_f(L['dv_dc'][0])} %) · "
        f"S1.2.1 {_f(L['cable_fv'][1], 1)} m (ΔV {_f(L['dv_dc'][1])} %)",
        "S1.1.1: columnas del lado del cuarto (sombra de la tarde); S1.2.1: las demás",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (250, 98), [
        "RUTA AC (azul)", 'IMC 2" por la pared, sobre la puerta, y por el brocal de la claraboya',
        f"3F + N 6 AWG + T 8 AWG Cu · {_f(L['ac'], 1)} m hasta el P.C. · ΔV {_f(L['dv_ac'])} %",
    ], h=1.25)  # fmt: skip
    _caja_texto(lam, (250, 86), [
        "La DC entra al inversor por debajo y la AC sale del tablero hacia arriba: no se cruzan.",
        "Sellar los pasos por el brocal de la claraboya.",
    ], h=1.25)  # fmt: skip
    cerrar(lam, ["Tuberías siempre adosadas a la pared, al piso o al brocal."])

    # --- 3 -------------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Ubicación de equipos: alzado y vistas")
    titulo(lam, "UBICACIÓN DE EQUIPOS")
    _titulo_vista(lam, 14, 248, 1, "Alzado de la pared del cuarto (mirando al oeste)", "ESC 1:40")
    alzado(lam, 28, 158, 1 / 40)
    _titulo_vista(lam, 262, 248, 2, "Equipos instalados")
    vista_equipos(lam, (262, 157, 132.8, 83))
    _titulo_vista(lam, 262, 149, 3, "Ruta de la AC a la claraboya")
    vista_ruta(lam, (262, 58, 132.8, 83))
    lam.texto((14, 128), "TRAMOS DE LA ACOMETIDA AC (tablero FV → tablero existente)", 1.5, "TEXTO",
              negrita=True)  # fmt: skip
    la = _largos(rt["ac"])
    tabla_tramos(lam, 14, 126, [(f"AC-{i + 1}", t, v) for i, (t, v) in enumerate(
        zip(DESC_AC, la, strict=True))], "TOTAL ACOMETIDA AC")  # fmt: skip
    lam.texto((130, 128), "TRAMOS DC (caja de paso → inversor)", 1.5, "TEXTO", negrita=True)
    tabla_tramos(lam, 130, 126, [(f"DC-{i + 1}", t, v) for i, (t, v) in enumerate(
        zip(DESC_DC, _largos(rt["dc"]), strict=True))], "TOTAL CORAZA DC")  # fmt: skip
    _caja_texto(lam, (130, 98), [
        "Recuadro rojo: zona de equipos marcada por el usuario. La hoja de la puerta",
        "abre completa contra la pared y no toca el tablero FV (0,97 m libres).",
        "Rojo: DC (string y batería). Azul: AC. Cotas en m; equipos en mm.",
    ], h=1.3)  # fmt: skip
    cerrar(
        lam,
        ["Dejar libre el frente de los equipos (1,41 m hasta los módulos)."],
    )

    # --- 4 -------------------------------------------------------------------------------
    lam = nueva(4, "EST", "Estructura de los módulos a 5°")
    titulo(lam, "ESTRUCTURA DE LOS MÓDULOS")
    _titulo_vista(lam, 14, 248, 1, "Planta: rieles, patas y bloques", "ESC 1:75")
    m = Marco(box(X_M0, Y_M0, x1, y2), (14, 137, 112, 104), n_opciones=(75,))
    planta_estructura(lam, m)
    _titulo_vista(lam, 146, 248, 2, "Corte por la ampliación (3 filas)", "ESC 1:40")
    corte_estructura(lam, 166, 200, 1 / 40)
    _titulo_vista(lam, 14, 124, 3, "Apoyo, riel y grapa", "ESC 1:5")
    detalle_pata(lam, 62, 63)
    _titulo_vista(lam, 176, 172, 4, "Vista de la estructura (desde el sureste)")
    vista_estructura(lam, (176, 58, 169.6, 106))
    _caja_texto(lam, (350, 164), [
        "PATAS (alto sobre la losa)",
        *[f"Riel {i + 1}: {_f((z_mod(y) - H_RIEL) / 1000)} m × {len(patas(i))} und"
          for i, y in enumerate(rieles())],
        "4 rieles de 5,81 m",
        "2 rieles de 2,32 m",
        "Riostra en las líneas",
        "extremas de patas",
    ], h=1.4)  # fmt: skip
    cerrar(lam, ["Secciones y bloques esquemáticos: peso del lastre, secciones y capacidad de la "
                 "losa según cálculo de viento del ingeniero estructural."])  # fmt: skip

    # --- 5 -------------------------------------------------------------------------------
    lam = nueva(5, "BAJ", "Bajante AC por la claraboya")
    titulo(lam, "BAJANTE AC HASTA EL TABLERO EXISTENTE")
    _titulo_vista(lam, 14, 248, 1, "Corte vertical, mirando al cuarto (oeste)", "ESC 1:60")
    corte_bajante(lam, 32, 176, 1 / 60)
    lam.texto((256, 240), "TRAMOS DE LA ACOMETIDA AC", 1.8, "TEXTO", negrita=True)
    tabla_tramos(lam, 256, 238, [(f"AC-{i + 1}", t, v) for i, (t, v) in enumerate(
        zip(DESC_AC, la, strict=True))], "TOTAL ACOMETIDA AC")  # fmt: skip
    _caja_texto(lam, (256, 188), [
        "BAJANTE",
        'IMC 2" con 3F + N 6 AWG + T 8 AWG Cu, grapada a la cara interior del vacío',
        "Entra por el brocal, del lado de la puerta, y baja dos pisos",
        "En el piso −2 sale a la izquierda (mirando la claraboya desde la puerta),",
        "corre 3 m bajo el techo desde el borde de la claraboya y baja al tablero existente",
    ], h=1.35)  # fmt: skip
    _caja_texto(lam, (256, 168), [
        "SELLOS: pasamuro del brocal con sello elastomérico; pases de losa con sello",
        "cortafuego según el uso del vacío.",
    ], h=1.35)  # fmt: skip
    cerrar(lam, ["Los pisos −1 y −2 son esquemáticos: solo muestran el recorrido."])

    # --- 6 -------------------------------------------------------------------------------
    lam = nueva(6, "OBR", "Vistas 3D de obra con medidas")
    titulo(lam, "VISTAS DE OBRA")
    vistas_obra(lam)
    cerrar(lam, [])
    return out


def escena() -> dict[str, Any]:
    """Geometría para Blender (mm, marco local): la misma de los planos."""
    return {
        "vistas": VISTAS, "az_x": AZ_X, "terraza": TERRAZA, "quiebre": QUIEBRE,
        "pretil": [H_PRETIL, E_PRETIL], "cuarto": [L_CUARTO, F_CUARTO, H_CUARTO],
        "puerta": PUERTA, "hoja": HOJA, "claraboya": CLARABOYA,
        "modulos": [{**q, "e": E_M} for q in modulos()],
        "rieles": [[tramo(i)[0] - 10, tramo(i)[1] + 10, y, z_mod(y) - H_RIEL, H_RIEL, patas(i)]
                   for i, y in enumerate(rieles())],
        "bloque": BLOQUE,
        "bateria": BATERIA, "inversor": INVERSOR, "tablero": TABLERO, "rutas": rutas(),
    }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_natura")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    p.add_argument("--escena", type=Path, help="solo escribe la escena para el render")
    args = p.parse_args(argv)
    if args.escena:
        args.escena.write_text(json.dumps(escena()), encoding="utf-8")
        print(args.escena)
        return 0
    d, dis = datos(), _disenador()
    print(a_pdf(laminas(d, args.fecha, dis), SALIDA / "PRO-ELE-NATURA-CTERRAZA-PLANOS.pdf"))
    u = laminas_casa(d, args.fecha, dis)
    print(a_pdf(u, SALIDA / f"{u[0].codigo}.pdf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
