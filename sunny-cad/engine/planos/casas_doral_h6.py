"""Condominio Doral, casa H6: láminas con vistas 3D en render y unifilar (usuario 2026-12-30).

Igual a la H27 y en la misma posición: losa, patio, muro de equipos y recorrido interior salen de
`casas_doral` (configuración "H6"). DEYE 15 kW, 9 módulos en un string y una torre GB-L de 4.
Exterior en mm: x al este, y al norte, z = 0 en el piso del patio. Interior: u a lo largo del muro
de la cocina y el comedor (hacia la cocina), -y hacia el observador.

    python -m engine.planos.casas_doral_h6 [--fecha AAAA-MM-DD] [--escena salida.json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any

from engine import validar
from engine.planos import cajetin
from engine.planos import casas_doral as cd
from engine.planos.casas_primavera import (
    COS10,
    H_SOPORTE,
    LARGO_MOD,
    NOTAS_RUTA,
    RIEL_S,
    SEN10,
    Z_BLOQUE,
    Marco,
    _caja_texto,
    _cota,
    _detalle_dc,
    _escala,
    _filas,
    _guia,
    _largos,
    _norte,
    _resumen,
    _titulo_vista,
    _z_modulo,
    caja_paso,
    corte_lastrada,
    materiales_obra,
    ruta_planta,
    tabla_materiales_compacta,
    tabla_tramos,
    tubo,
)
from engine.planos.casas_riomar import _camara, _rect, _rot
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
from engine.planos.vista_render import cota, poner
from engine.simulacion import pvsyst

CASA = {
    "ciudad": "CARTAGENA", "proyecto": "CONDOMINIO DORAL", "casa": "H6",
    "inversor": "DEYE 15 kW", "tipo": "Trifasico", "modulos": 9, "baterias": 4, "bms": 1,
    "smartguard": "N/A", "kwp_excel": 5.36, "lat": 10.56, "lon": -75.46,
}  # fmt: skip
RENDERS = validar.RAIZ / "projects" / "doral-h6" / "salidas"
Y_R, X_T, X_L, Y_L, Z_LOSA = cd.Y_R, cd.X_T, cd.X_L, cd.Y_L, cd.Z_LOSA
Y_PUENTE = 2620.0  # coraza entre las dos partes de la segunda fila, delante de los aires
VISTAS = {
    "equipos": _camara((7300, 9700, 1700), (5500, Y_R, 1420), 27),
    "bajante": _camara((9800, 13200, 8800), (5000, 4700, 3500), 30),
    "estructura": _camara((10900, -4200, 9000), (3700, 3100, 5700), 30),
    "aerea_norte": _camara((14500, 18500, 14500), (3500, 3600, 2900), 34),
    "aerea_sur": _camara((15500, -10500, 15500), (3500, 3500, 4300), 36),
    "superior": _camara((3500, 3700, 19000), (3500, 3700, 5800), 36),
}
VISTAS_INT = {"interior": _camara((3700, -5600, 1650), (3350, 0, 1330), 25)}
ALIM = "2 x [3N° 6 AWG (F) + 1N° 6 (N) + 1N° 8 (T)] Cu"
ALTO_INT, LARGO_INT = 2600.0, 6800.0
# muebles según las fotos de la H27 (u0, u1, fondo, z0, z1, material)
MUEBLES = [
    (4400, 6800, 600, 0, 880, "mueble"), (4400, 6800, 620, 880, 920, "meson"),
    (4550, 6800, 350, 1550, 2300, "madera"), (4000, 4300, 300, 0, 2300, "madera"),
    (1300, 2300, 250, 2000, 2300, "aire"),
]  # fmt: skip
SUPUESTOS = [
    "Casa igual a la H27 y en la misma posición (usuario). Losa en L medida en Google Maps "
    "(44,96 m²); obstáculos de la cubierta ubicados como en el plano base.",
    "Supuesto, verificar en obra: patio a losa 5,8 m, pretil 0,4 m, columna, pasamuro a 2,45 m "
    "y recorrido interior hasta el P.C.",
]


# ------------------------------------------------------------------------- geometría y datos
def configurar() -> None:
    """Deja `casas_doral` con la configuración de la H6."""
    cd.MODO.update(cubierto=True, descubierto=True, cal="6", tubo='2"')
    cd.configurar_desc("H6")
    cd.PASO_FILAS = cd.DESC["paso"]


def modulos(g) -> list:
    """Los 9 módulos en el orden del string: empieza junto a la caja de paso (este), recorre la
    primera fila hacia el oeste y termina en la parte oeste de la segunda."""
    mods = cd.colocar(g, CASA["modulos"])
    f = [sorted((m for m in mods if abs(m.bounds[1] - y) < 1), key=lambda m: m.bounds[0])
         for y in sorted({m.bounds[1] for m in mods})]  # fmt: skip
    if [len(q) for q in f] != [5, 3, 1]:
        raise ValueError(f"distribución inesperada: {[len(q) for q in f]}")
    return [f[1][2], *f[0][::-1], f[1][0], f[2][0], f[1][1]]


def puente(mods) -> tuple[tuple, tuple]:
    """Coraza por la losa entre el último módulo y el del este (retorno del string)."""
    return (mods[8].bounds[2] - 200, Y_PUENTE), (mods[0].bounds[0] + 200, Y_PUENTE)


def datos() -> dict[str, Any]:
    configurar()
    bib = validar.cargar_biblioteca()
    mod = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    d = datos_casa(CASA, pvsyst.plan([CASA], mod)[0][0], bib)
    if d["strings"] != [9]:
        raise ValueError(f"se esperaba un string de 9 y el plan da {d['strings']}")
    g = cd.geometria()
    mods = modulos(g)
    dc, ac, enlace, L = cd.rutas(g, mods)
    a, b = puente(mods)
    u = mods[8].centroid
    L["puente"] = math.dist(a, b) / 1000
    # polo negativo: del último módulo a la coraza, al este y hasta la caja de paso
    L["retorno"] = (abs(u.y - Y_PUENTE) + abs(dc[0][0] - u.x) + abs(dc[0][1] - Y_PUENTE)) / 1000
    L["enlace"] = sum(_largos(enlace))
    inv, bat = cd.EQ_DESC["inversor"], cd.EQ_DESC["baterias"]
    L["bat"] = (inv[4] - bat[5]) / 1000
    # AC del tablero FV al P.C.; el enlace inversor-tablero (coraza 1½") va aparte
    L["ac_nuevo"] = sum(_largos(ac))
    L["ac_total"] = L["ac_nuevo"] + L["ac_interior"]
    L["curvas_ac"] = 1
    L["obs_ac"] = "Del tablero FV al pasamuro"
    cable = 2 * L["dc_total"] + L["retorno"]
    L["dv_dc"] = 100 * cable * d["imp"] * 0.02097 / 4 / d["vmp_60"][0]  # Cu a 75 °C
    i_ac = d["inv"]["corriente_max_salida_ac_a"]
    L["dv_ac"] = 100 * math.sqrt(3) * i_ac * 0.02097 * L["ac_total"] / 13.3 / 220
    d.update(L=L, g=g, mods=mods, dc=dc, ac=ac, enlace=enlace)
    d["dist"] = (round(L["dc_total"], 1), round(L["ac_total"], 1))
    d["texto_pc"] = (f'IMC 2" L= {_f(L["ac_nuevo"], 1)} m + canaleta L= '
                     f"{_f(L['ac_interior'], 1)} m hasta el P.C.")  # fmt: skip
    al = d["fam"]["alim_inversor"]
    d["fam"] = {**d["fam"],
                "alim_inversor": [*al[:3], f'Coraza 1½"   L={_f(L["enlace"], 1)} metros'],
                "cable_bateria": [*d["fam"]["cable_bateria"][:-1],
                                  f"L={_f(L['bat'], 1)} metros"]}  # fmt: skip
    return d


def materiales(d) -> list[tuple]:
    """Lista de Doral con el retorno del string (polo negativo) y su coraza."""
    L = d["L"]
    n_pol = math.ceil((L["dc_total"] + L["retorno"]) * 1.1)
    n_cor = math.ceil((L["dc_total"] + L["puente"]) * 1.1)
    ac = (L["ac_total"] + L["enlace"]) * 1.1
    out = []
    for g, t, u, n, obs in materiales_obra(d, L):
        if "(negro -)" in t:
            n, obs = n_pol, "Incluye el retorno del string"
        elif t.startswith('Coraza americana 1" (DC)'):
            n, obs = n_cor, "Losa, fachada y puente de la fila 2"
        elif "(fases y neutro)" in t:
            n = math.ceil(8 * ac)
        elif "verde (tierra)" in t:
            t, n = "Cable Cu 8 AWG THHN/THWN-2 verde (tierra)", math.ceil(2 * ac)
        elif t.startswith('Tubería 1½" inversor'):
            t, n = 'Coraza 1½" inversor - tablero FV', math.ceil(L["enlace"] * 1.1)
        elif "Kit de estructura" in t:
            obs = "Según la hoja 4"
        elif t == "Cable UTP Cat 6":  # DEYE no lleva METER
            continue
        out.append((g, t, u, n, obs))
    return out


# ------------------------------------------------------------------------- dibujos a escala
def alzado(lam, x, y, k, d) -> None:
    """Muro del patio visto de frente desde el patio (a la izquierda, el este)."""
    e, z_top = cd.EQ_DESC, 3400.0
    inv, tab, bat = e["inversor"], e["tablero"], e["baterias"]
    c0, c1 = cd.DESC["columna"]

    def p(xm, z):
        return (x + (X_T - xm) * k, y + z * k)

    def r(xa, xb, z0, z1, capa, rel, trazo="continuo"):
        lam.rect(*p(xb, z0), (xb - xa) * k, (z1 - z0) * k, capa, rel, trazo)

    r(X_L, X_T, -100, 0, "CUBIERTA", "#cfd6c4")
    r(X_L, X_T, 0, z_top, "CUBIERTA", "#f4efe4")
    r(c0, c1, 0, z_top, "CUBIERTA", "#e2d8c3")
    lam.texto(p((c0 + c1) / 2, 350), "COLUMNA", 1.1, "TEXTO", "centro", rotacion=90)
    lam.linea(p(X_T, 2800), p(X_L, 2800), "NOTA", "discontinuo")
    lam.texto(p(X_L + 80, 2870), "2° piso", 1.1, "NOTA", "der")

    def plano(ruta):
        return [p(q[0], q[2]) for q in ruta]

    xd, zd, xi = cd.X_DC_D, cd.Z_DC_D, cd.DESC["x_dc_in"]
    tubo(lam, [p(xd, z_top), p(xd, zd), p(xi, zd), p(xi, inv[4])], 1.2, "DC", "#f6c9c4",
         abrazaderas=8)  # fmt: skip
    tubo(lam, plano(d["enlace"]), 1.4, "AC", "#cfe0f5", abrazaderas=8)
    tubo(lam, plano(d["ac"][:2]), 1.7, "AC", "#cfe0f5", abrazaderas=8)
    tubo(lam, [p(cd.X_BAT_D, bat[5]), p(cd.X_BAT_D, inv[4])], 1.0, "DC", "#f6c9c4")
    q = p(cd.X_PASE_D, cd.Z_PASE_D)
    lam.rect(q[0] - 1.5, q[1] - 1.5, 3, 3, "ROJO", "#ffffff")
    lam.linea((q[0] - 1.5, q[1] - 1.5), (q[0] + 1.5, q[1] + 1.5), "ROJO")
    for c, col, t in ((tab, "#fdf3dd", ["TABLERO", "FV + K1", "40×80×20"]),
                      (inv, "#fdeceb", ["INVERSOR", "DEYE 15K", "408×678"]),
                      (bat, "#eaf6eb", ["GB-L ×4", "16,36 kWh", "540×1090"])):  # fmt: skip
        r(c[0], c[1], c[4], c[5], "EQUIPO", col)
        cx, cz = p((c[0] + c[1]) / 2, (c[4] + c[5]) / 2)
        for i, s in enumerate(t):
            lam.texto((cx, cz + 2.4 - i * 2.4), s, 1.15, "TEXTO", "centro", negrita=i == 0)
    xs = [X_T, bat[1], bat[0], c1, c0, tab[1], tab[0], X_L]
    for i, (a, b) in enumerate(zip(xs[:-1], xs[1:], strict=True)):
        _cota(lam, p(a, -100), p(b, -100), _f((a - b) / 1000), -(3.5 if i % 2 == 0 else 7.2), 1.15)
    _cota(lam, p(X_T, -100), p(X_L, -100), _f((X_T - X_L) / 1000), -11.5, 1.4)
    _cota(lam, p(X_T, 0), p(X_T, inv[4]), _f(inv[4] / 1000), 4, 1.2)
    _cota(lam, p(X_T, inv[4]), p(X_T, inv[5]), _f((inv[5] - inv[4]) / 1000), 4, 1.2)
    _cota(lam, p(bat[1] + 60, 0), p(bat[1] + 60, bat[5]), _f(bat[5] / 1000), 1.2, 1.15)
    _cota(lam, p(tab[0] - 100, 0), p(tab[0] - 100, tab[4]), _f(tab[4] / 1000), -1.2, 1.15)
    _cota(lam, p(X_L, 0), p(X_L, cd.Z_PASE_D), _f(cd.Z_PASE_D / 1000), -4, 1.2)
    lam.linea(p(cd.X_PASE_D - 80, cd.Z_PASE_D), p(X_L, cd.Z_PASE_D), "COTA", "discontinuo")
    for pt, dst, t, capa in (
        (p(xd, 3150), p(6750, 3130), "DC desde la losa", "DC"),
        (p(cd.X_PASE_D, 2450), p(4350, 2640), "Pasamuro a la cocina", "ROJO"),
        (p(cd.X_PASE_D, 1950), p(4350, 2060), 'AC: IMC 2"', "AC"),
        (p(5150, cd.DESC["z_enl"]), p(4000, 420), "Enlace inversor ↔ tablero", "AC"),
    ):
        _guia(lam, pt, dst)
        dy = 0.9 if dst[1] >= pt[1] else -2.2  # el rótulo, del lado contrario a la guía
        lam.texto((dst[0], dst[1] + dy), t, 1.25, capa, "centro", negrita=True)


def planta_estructura(lam, m: Marco, mods) -> None:
    """Módulos, rieles, soportes y bloques de las tres filas, con cotas."""
    _rect(lam, m, (0, X_L, 0, Y_L), "CUBIERTA", "#f3f2ee")
    _rect(lam, m, (X_L, X_T, 0, Y_R), "CUBIERTA", "#f3f2ee")
    x0, y0, x1, y1 = cd.LAMINA.bounds
    _rect(lam, m, (x0, x1, y0, y1), "NOTA", "#d5e6f3")
    lam.texto(m(((x0 + x1) / 2, (y0 + y1) / 2)), "CLARABOYA", 1.2, "NOTA", "centro")
    for q in mods:
        a, b, c, e = q.bounds
        _rect(lam, m, (a, c, b, e), "MODULO", "#e3ebf8")
    for f in soportes(mods):
        for y in f["y"]:
            for a, b in f["tramos"]:
                _rect(lam, m, (a, b, y - 20, y + 20), "MODULO", "#5d83c4")
            for x in f["x"]:
                _rect(lam, m, (x - 110, x + 110, y - 200, y + 200), "ESTRUCTURA", None,
                      "discontinuo")  # fmt: skip
                _rect(lam, m, (x - 30, x + 30, y - 30, y + 30), "ESTRUCTURA", "#333333")
    for o, t in zip(cd.reubicados().values(), ("AA", "AA", "", ""), strict=True):
        m.pol(lam, o[1], "NOTA", "#ffffff", "continuo")
        if t:
            lam.texto(m(o[1].centroid), t, 1.0, "NOTA", "centro")
    f1 = [q.bounds for q in mods if abs(q.bounds[1] - 250) < 1]
    xa, xb = min(b[0] for b in f1), max(b[2] for b in f1)
    _cota(lam, m((0, 0)), m((xa, 0)), _f(xa / 1000), -4, 1.2)
    _cota(lam, m((xa, 0)), m((xb, 0)), _f((xb - xa) / 1000), -4, 1.3)
    _cota(lam, m((xb, 0)), m((X_T, 0)), _f((X_T - xb) / 1000), -4, 1.2)
    ys = [0, *sorted({q.bounds[1] for q in mods}), max(q.bounds[3] for q in mods), Y_L]
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        _cota(lam, m((0, a)), m((0, b)), _f((b - a) / 1000), 4, 1.2)
    _cota(lam, m((0, 0)), m((0, Y_L)), _f(Y_L / 1000), 8.5, 1.3)


def soportes(mods) -> list[dict[str, Any]]:
    """Por fila: y y z (tope) de los dos rieles, x de los soportes y tramos de riel."""
    zm = _z_modulo(Z_LOSA)
    return [{"y": [f["t0"] + s * COS10 for s in RIEL_S], "z": [zm + s * SEN10 for s in RIEL_S],
             "x": f["juntas"], "tramos": [(q[0][0] - 60, q[-1][1] + 60) for q in f["grupos"]]}
            for f in _filas(mods)]  # fmt: skip


def alzado_interior(lam, x, y, k) -> None:
    """Muro de la cocina y el comedor con la canaleta hasta el P.C."""

    def p(u, z):
        return (x + u * k, y + z * k)

    lam.rect(*p(0, -80), LARGO_INT * k, 80 * k, "CUBIERTA", "#d9d4cb")
    lam.rect(*p(0, 0), LARGO_INT * k, ALTO_INT * k, "CUBIERTA", "#f7f5f0")
    col = {"mueble": "#ece8e0", "meson": "#6b6b6b", "madera": "#dcc3a0", "aire": "#ffffff"}
    for u0, u1, _fondo, z0, z1, mat in MUEBLES:
        lam.rect(*p(u0, z0), (u1 - u0) * k, (z1 - z0) * k, "NOTA", col[mat])
    c = cd.canaleta()
    tubo(lam, [p(*q) for q in c], 1.8, "AC", "#cfe0f5")
    q = p(*c[0])
    lam.rect(q[0] - 1.5, q[1] - 1.5, 3, 3, "ROJO", "#ffffff")
    lam.linea((q[0] - 1.5, q[1] - 1.5), (q[0] + 1.5, q[1] + 1.5), "ROJO")
    u, z = c[-1]
    lam.rect(*p(u - 230, z - 650), 460 * k, 650 * k, "EQUIPO", "#ffffff")
    lam.texto(p(u, z - 325), "P.C.", 1.5, "ROJO", "centro", negrita=True)
    lam.texto(p(5600, 450), "COCINA", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(p(2300, 1000), "COMEDOR", 1.4, "TEXTO", "centro", negrita=True)
    lam.texto(p(1800, 2150), "aire", 1.1, "NOTA", "centro")
    _cota(lam, p(c[1][0], ALTO_INT), p(c[0][0], ALTO_INT), _f((c[0][0] - u) / 1000), 4, 1.4)
    _cota(lam, p(LARGO_INT, 0), p(LARGO_INT, c[0][1]), _f(c[0][1] / 1000), -4, 1.3)
    _cota(lam, p(0, 0), p(0, z), _f(z / 1000), 4, 1.3)
    lam.texto((p(c[0][0], 0)[0] - 9, p(0, ALTO_INT)[1] + 1.2), "Pasamuro", 1.2, "ROJO", "centro",
              negrita=True)  # fmt: skip


# ------------------------------------------------------------------------- vistas (renders)
def _medio(a, b) -> tuple:
    return tuple((p + q) / 2 for p, q in zip(a, b, strict=True))


def vista_equipos(lam, a, d) -> None:
    P = poner(lam, RENDERS / "render_equipos.jpg", VISTAS["equipos"], a)
    e = cd.EQ_DESC
    inv, tab, bat = e["inversor"], e["tablero"], e["baterias"]
    _rot(lam, a, P, (6180, inv[3], 1850), (0.17, 0.90), ["INVERSOR", "DEYE SUN-15K"])
    _rot(lam, a, P, (6500, bat[3], 650), (0.13, 0.14), ["BATERÍA GB-L", "4 módulos + BMS"])
    _rot(lam, a, P, (5100, tab[3], 1250), (0.84, 0.36), ["TABLERO FV + K1", "40×80×20 cm"])
    _rot(lam, a, P, (cd.X_DC_D, 5410, 2500), (0.45, 0.93), 'DC: coraza 1"', "DC")
    _rot(lam, a, P, (cd.X_PASE_D, 5410, 2300), (0.84, 0.83), ["PASAMURO", "a la cocina"], "AC")
    _rot(lam, a, P, (5450, 5410, 650), (0.70, 0.11), "Enlace inversor - tablero", "AC")
    cota(lam, P(6900, Y_R + 20, 0), P(6900, Y_R + 20, inv[4]), _f(inv[4] / 1000), pos=0.72)


def vista_bajante(lam, a, d) -> None:
    P = poner(lam, RENDERS / "render_bajante.jpg", VISTAS["bajante"], a)
    dc = d["dc"]
    _rot(lam, a, P, dc[0], (0.14, 0.62), ["CAJA DE PASO", "salida S1.1.1"])
    _rot(lam, a, P, _medio(dc[5], dc[6]), (0.12, 0.40), ["DC-6: baja", "por la columna"], "DC")
    _rot(lam, a, P, dc[5], (0.36, 0.93), ["DC-5: cruza", "el pretil"], "DC")
    _rot(lam, a, P, (cd.X_PASE_D, 5400, 2100), (0.84, 0.30), "AC al pasamuro", "AC")
    _rot(lam, a, P, (6200, 5630, 1700), (0.14, 0.12), "EQUIPOS")
    cota(lam, P(6950, Y_R, 0), P(6950, Y_R, Z_LOSA), "5,80", pos=0.45)


def vista_estructura(lam, a, d) -> None:
    P = poner(lam, RENDERS / "render_estructura.jpg", VISTAS["estructura"], a)
    f = soportes(d["mods"])
    z = _z_modulo(Z_LOSA) + 35
    b = d["mods"]
    cota(lam, P(b[5].bounds[0], 250, z), P(b[1].bounds[2], 250, z), "5,75")
    _rot(lam, a, P, (f[0]["x"][-1], f[0]["y"][1], 5900), (0.86, 0.46), ["BLOQUE Y", "SOPORTE"])
    _rot(lam, a, P, (4600, 2900, 6400), (0.40, 0.94), "AIRES reubicados")
    _rot(lam, a, P, (1200, 6600, z + 300), (0.13, 0.90), "Fila 3: 1 módulo")
    _rot(lam, a, P, (6100, 3700, z + 200), (0.84, 0.90), "Fila 2: 2 + 1 módulos")
    _rot(lam, a, P, (2300, 1400, z + 200), (0.12, 0.66), "Fila 1: 5 módulos")


def vista_interior(lam, a) -> None:
    P = poner(lam, RENDERS / "render_interior.jpg", VISTAS_INT["interior"], a)
    c = cd.canaleta()
    _rot(lam, a, P, (c[0][0], -30, c[0][1]), (0.86, 0.95), "PASAMURO al patio", "AC")
    _rot(lam, a, P, (3100, -50, c[0][1]), (0.52, 0.95), "Canaleta con división", "AC")
    _rot(lam, a, P, (c[-1][0], -90, 1600), (0.13, 0.30), ["TABLERO EXISTENTE", "(P.C.)"])
    cota(lam, P(c[1][0], -30, 2250), P(c[0][0], -30, 2250), _f((c[0][0] - c[1][0]) / 1000))


def vistas_obra(lam, d) -> None:
    dc = d["dc"]
    _titulo_vista(lam, 14, 248, 1, "Aérea desde el noreste (patio)")
    a = (14, 120, 192, 120)
    P = poner(lam, RENDERS / "render_aerea_norte.jpg", VISTAS["aerea_norte"], a)
    _rot(lam, a, P, (6125, 3700, 6300), (0.12, 0.80), ["9 MÓDULOS JA 595", "10° al sur"])
    _rot(lam, a, P, (6200, 5630, 1500), (0.14, 0.14), ["EQUIPOS", "muro del patio"])
    _rot(lam, a, P, _medio(dc[5], dc[6]), (0.10, 0.38), "BAJANTE DC", "DC")
    _rot(lam, a, P, (cd.X_PASE_D, 5400, 2200), (0.62, 0.10), "PASAMURO AC", "AC")
    _rot(lam, a, P, (4300, 4300, 6060), (0.36, 0.94), "CLARABOYA")
    _titulo_vista(lam, 212, 248, 2, "Aérea desde el sureste (vía)")
    a = (212, 120, 192, 120)
    P = poner(lam, RENDERS / "render_aerea_sur.jpg", VISTAS["aerea_sur"], a)
    _rot(lam, a, P, (2300, 1500, 6300), (0.12, 0.30), ["FILA 1", "5 módulos"])
    _rot(lam, a, P, (6100, 3700, 6300), (0.88, 0.62), ["FILA 2", "2 + 1 módulos"])
    _rot(lam, a, P, (1200, 6000, 6300), (0.16, 0.90), ["FILA 3", "1 módulo"])
    _rot(lam, a, P, (4600, 2900, 6400), (0.60, 0.94), ["AIRES", "reubicados"])
    _rot(lam, a, P, (4300, 4900, 6020), (0.86, 0.86), "CLARABOYA")
    L, e = d["L"], cd.EQ_DESC
    lam.texto((14, 113), "MEDIDAS PARA OBRA", 1.8, "TEXTO", negrita=True)
    filas = [
        ("Fila 1 (5 módulos)", "5,75 m"), ("Paso entre filas", f"{_f(cd.PASO_FILAS / 1000)} m"),
        ("Inclinación", "10° al sur"), ("Losa sobre el patio", f"{_f(Z_LOSA / 1000)} m"),
        ("Base del inversor", f"{_f(e['inversor'][4] / 1000)} m"),
        ("Base del tablero FV", f"{_f(e['tablero'][4] / 1000)} m"),
        ("Alto de la batería", f"{_f(e['baterias'][5] / 1000)} m"),
        ("Pasamuro a la cocina", f"{_f(cd.Z_PASE_D / 1000)} m"),
        ("Coraza DC hasta el inversor", f"{_f(L['dc_total'], 1)} m"),
        ("Coraza del puente (fila 2)", f"{_f(L['puente'], 1)} m"),
        ('IMC 2" en el patio', f"{_f(L['ac_nuevo'], 1)} m"),
        ("Canaleta interior", f"{_f(L['ac_interior'], 1)} m"),
    ]  # fmt: skip
    for i, (t, v) in enumerate(filas):
        x, y = 14 + 98 * (i // 6), 109 - 6.2 * (i % 6)
        lam.rect(x, y - 6.2, 62, 6.2, "CAJETIN")
        lam.rect(x + 62, y - 6.2, 32, 6.2, "CAJETIN")
        lam.texto((x + 1.5, y - 3.1), t, 1.4, "TEXTO", "izq_medio")
        lam.texto((x + 78, y - 3.1), v, 1.4, "TEXTO", "centro", negrita=True)
    _caja_texto(lam, (214, 110), [
        "Renders del modelo con las medidas de los planos. Las cotas mandan sobre la imagen.",
        "Acabados, ventanas de la vía, vecinos y jardín son ambientación.",
    ], h=1.3)  # fmt: skip


def vista_superior(lam, a, mods) -> None:
    P = poner(lam, RENDERS / "render_superior.jpg", VISTAS["superior"], a)
    z = _z_modulo(Z_LOSA) + 35
    b = mods[5].bounds
    cota(lam, P(b[0], 250, z), P(mods[1].bounds[2], 250, z), "5,75")
    cota(lam, P(mods[7].bounds[0], 250, z), P(mods[7].bounds[0], mods[7].bounds[3], z), "6,84")


def letras(lam, m: Marco) -> None:
    """Marca lo que se reubica: posición actual (rojo, punteado) y nueva, con la misma letra."""
    for t, (de, a) in zip("ABCE", cd.reubicados().values(), strict=True):
        m.pol(lam, de, "ROJO", None, "discontinuo")
        lam.texto(m(de.centroid), t, 1.5, "ROJO", "centro", negrita=True)
        lam.texto(m(a.centroid), t, 1.5, "TEXTO", "centro", negrita=True)


# ------------------------------------------------------------------------- láminas
def laminas(d: dict[str, Any], fecha: str, disenador: str = "") -> list[Lamina]:
    configurar()
    plantilla = validar.cargar_json(validar.RAIZ / "templates" / "cajetin.json")
    g, mods, dc, ac, L = d["g"], d["mods"], d["dc"], d["ac"], d["L"]
    out: list[Lamina] = []
    total = 6

    def nueva(n, tipo, t):
        return Lamina(n, codigo_plano(d, tipo, n), t, disciplina="ELE", tipo=tipo,
                      escala="INDICADA", unidad="m", en_orden=True)  # fmt: skip

    def cerrar(lam, notas=()):
        lam.notas = [*notas, *SUPUESTOS]
        cajetin.dibujar(lam, plantilla, datos_cajetin(d, lam, fecha, disenador,
                        f"{lam.numero}/{total}", plantilla), validar.RAIZ)  # fmt: skip
        out.append(lam)

    def titulo(lam, t):
        lam.texto((14, 258), f"{t} · CASA H6 - CONDOMINIO DORAL", 3.0, "TEXTO", negrita=True)

    def puente_planta(lam, m):
        a, b = puente(mods)
        tubo(lam, [m(a), m(b)], 1.3, "DC", "#f6c9c4")

    # --- 1 -------------------------------------------------------------------------------
    lam = nueva(1, "DIS", "Distribución de módulos y materiales")
    titulo(lam, "DISTRIBUCIÓN DE MÓDULOS")
    _titulo_vista(lam, 14, 248, 1, "Resumen y ubicación")
    lam.texto((22, 243.5), f"Conjunto: {CASA['lat']}, {CASA['lon']} (aprox.) · Cartagena", 1.4,
              "NOTA")  # fmt: skip
    _resumen(lam, 14, 238, d, mods, ancho=104, orientacion="Sur (180°), 10°")
    _caja_texto(lam, (14, 200), [
        "CUBIERTA", "Se reubican (rojo: posición actual; negro: nueva):",
        "A y B, aires; C, caja; E, extractor.",
        "La claraboya queda libre.",
        "Numeración 1.1.1.n en el orden del string.",
    ], h=1.35)  # fmt: skip
    m = Marco(cd.zona_planta(g), (124, 104, 126, 146), n_opciones=(75,))
    cd._planta(lam, m, g, mods)
    _norte(lam, 246, 248)
    _escala(lam, 124, 104, m.n)
    _titulo_vista(lam, 124, 98, 2, "Distribución de módulos", f"ESC 1:{m.n}")
    letras(lam, m)
    _titulo_vista(lam, 14, 178, 3, "Vista superior")
    vista_superior(lam, (14, 100, 108.8, 68), mods)
    tabla_materiales_compacta(lam, 256, 250, materiales(d))
    cerrar(lam, ["Cable, tubería y canaleta con 10 % de reserva."])

    # --- 2 -------------------------------------------------------------------------------
    lam = nueva(2, "RUT", "Rutas de cableado DC y AC")
    titulo(lam, "RUTAS DE CABLEADO DC Y AC")
    m = Marco(cd.zona_planta(g), (14, 66, 210, 178), n_opciones=(50,))
    cd._planta(lam, m, g, mods)

    def plano(r):
        pts = [q[:2] for q in r]
        return [q for i, q in enumerate(pts) if i == 0 or math.dist(q, pts[i - 1]) > 1]

    i_f = next(i for i, q in enumerate(dc) if abs(q[1] - cd.Y_FACH) < 1)
    dc_p, ac_p = plano(dc[: i_f + 1]), plano(ac)
    reservar(lam, [m(q) for q in (dc_p[0], dc_p[-1], ac_p[0], ac_p[-1])])
    letras(lam, m)
    puente_planta(lam, m)
    q = m((4250, Y_PUENTE))
    _guia(lam, q, (q[0] - 6, q[1] + 24))
    _caja_texto(lam, (q[0] - 22, q[1] + 27), [f"Puente de la fila 2: {_f(L['puente'], 1)} m"],
                capa="DC", h=1.25)  # fmt: skip
    ruta_planta(lam, m, dc_p, "DC", "#f6c9c4", "DC-")
    ruta_planta(lam, m, ac_p, "AC", "#cfe0f5", "AC-")
    caja_paso(lam, m(dc_p[0]), 2.4)
    for p, t, capa in ((dc_p[-1], "↓", "DC"), (ac_p[0], "↑", "AC"), (ac_p[-1], "→", "ROJO")):
        lam.circulo(m(p), 1.6, capa, relleno="#ffffff")
        lam.texto(m(p), t, 1.3, capa, "centro", negrita=True)
    _norte(lam, 232, 246)
    _escala(lam, 16, 66, m.n)
    _titulo_vista(lam, 14, 248, 1, "Planta de rutas", f"ESC 1:{m.n}")
    _detalle_dc(lam, 278, 118, d, "Baja por la columna al inversor (1° piso)")
    _caja_texto(lam, (270, 108), [
        "RUTA DC (rojo)", 'Coraza 1" adosada a la losa, el pretil y la fachada',
        "Cable FV 2x4 mm² (+/-) + 1N° 8 AWG Cu verde",
        f"Coraza {_f(L['dc_total'], 1)} m hasta el inversor + {_f(L['puente'], 1)} m del puente",
        f"Baja {_f(L['dc_vertical'], 1)} m por la columna (↓) · ΔV {_f(L['dv_dc'])} %",
    ], h=1.3)  # fmt: skip
    _caja_texto(lam, (270, 84), [
        "RUTA AC (azul)", 'IMC 2" del tablero FV al pasamuro (→) y canaleta hasta el P.C.',
        ALIM,
        f"IMC {_f(L['ac_nuevo'], 1)} m + canaleta {_f(L['ac_interior'], 1)} m · "
        f"ΔV {_f(L['dv_ac'])} %",
    ], h=1.3)  # fmt: skip
    cerrar(lam, ["Tubería adosada a losa, pretil y muros; el puente va sobre la losa, delante de "
                 "los aires."])  # fmt: skip

    # --- 3 -------------------------------------------------------------------------------
    lam = nueva(3, "EQP", "Ubicación de equipos: alzado y vistas")
    titulo(lam, "UBICACIÓN DE EQUIPOS")
    _titulo_vista(lam, 14, 248, 1, "Alzado del muro del patio (mirando al sur)", "ESC 1:30")
    alzado(lam, 30, 125, 1 / 30, d)
    _titulo_vista(lam, 196, 248, 2, "Equipos instalados")
    vista_equipos(lam, (196, 127, 180.8, 113), d)
    lam.texto((14, 104), "TRAMOS DC (caja de paso → inversor)", 1.5, "TEXTO", negrita=True)
    tabla_tramos(lam, 14, 102, [(f"DC-{i + 1}", t, v) for i, (t, v) in enumerate(
        zip(L["desc_dc"], _largos(dc), strict=True))], "TOTAL CORAZA DC")  # fmt: skip
    lam.texto((130, 104), "TRAMOS AC (tablero FV → P.C.)", 1.5, "TEXTO", negrita=True)
    tabla_tramos(lam, 130, 102, [
        *[(f"AC-{i + 1}", t, v) for i, (t, v) in enumerate(
            zip(L["desc_ac"], _largos(ac), strict=True))],
        ("I", "Canaleta interior hasta el P.C. (hoja 5)", L["ac_interior"]),
    ], "TOTAL AC")  # fmt: skip
    _caja_texto(lam, (250, 102), [
        "EQUIPOS (izquierda a derecha, desde el patio)",
        "Inversor sobre la batería, columna y tablero FV, como en la H27",
        "Rojo: DC (string y batería). Azul: AC. Cotas en m; equipos en mm",
        "Tablero FV: 40×80×20 cm supuesto, confirmar con el fabricante",
    ], h=1.35)  # fmt: skip
    cerrar(lam, ["Dejar libre el frente de los equipos."])

    # --- 4 -------------------------------------------------------------------------------
    lam = nueva(4, "EST", "Estructura lastrada y bajante DC")
    titulo(lam, "ESTRUCTURA LASTRADA Y BAJANTE DC")
    _titulo_vista(lam, 14, 248, 1, "Planta: rieles, soportes y bloques", "ESC 1:75")
    m = Marco(cd.LOSA, (24, 133, 100, 107), n_opciones=(75,))
    planta_estructura(lam, m, mods)
    _titulo_vista(lam, 14, 124, 2, "Corte lateral de una fila", "ESC 1:20 (cotas en mm)")
    corte_lastrada(lam, 28, 70, paso=cd.PASO_FILAS)
    _titulo_vista(lam, 134, 248, 3, "Estructura (desde el sureste)")
    vista_estructura(lam, (134, 154, 137.6, 86), d)
    _titulo_vista(lam, 276, 248, 4, "Bajante DC (desde el patio)")
    vista_bajante(lam, (276, 157, 132.8, 83), d)
    est = L["estructura"]
    _caja_texto(lam, (190, 142), [
        "ESTRUCTURA", f"{est['bloques']} bloques y soportes; rieles: {_f(est['riel_m'], 1)} m",
        f"{est['mid_clamp']} mid clamp y {est['end_clamp']} end clamp con grounding",
        "Fila 1: 5 módulos · Fila 2: 2 + 1 · Fila 3: 1",
        f"Soporte trasero {H_SOPORTE:.0f} mm; módulo {LARGO_MOD:.0f} mm a 10°",
        f"Bloque de {Z_BLOQUE:.0f} mm de alto (esquemático)",
    ], h=1.4)  # fmt: skip
    _caja_texto(lam, (190, 112), ["CORAZA DC", *NOTAS_RUTA["dc"][1:]], h=1.3)
    cerrar(lam, ["Peso de los bloques, anclajes y capacidad de la losa según cálculo de viento del "
                 "ingeniero estructural."])  # fmt: skip

    # --- 5 -------------------------------------------------------------------------------
    lam = nueva(5, "INT", "Recorrido interior en canaleta hasta el tablero (P.C.)")
    titulo(lam, "LLEGADA AL TABLERO EXISTENTE (P.C.)")
    _titulo_vista(lam, 14, 248, 1, "Vista interior: cocina y comedor")
    vista_interior(lam, (14, 126, 182.4, 114))
    _titulo_vista(lam, 212, 248, 2, "Alzado del muro de la cocina y el comedor", "ESC 1:40")
    alzado_interior(lam, 224, 166, 1 / 40)
    _titulo_vista(lam, 212, 154, 3, "Pasamuro a la cocina (corte)", "ESC 1:20")
    cd.detalle_pase(lam, 226, 76, L)
    lam.texto((14, 116), "TRAMOS DE CANALETA", 1.5, "TEXTO", negrita=True)
    cd.tabla_canaleta(lam, 14, 114, L)
    _caja_texto(lam, (14, 92), [
        "CANALETA (AC)", "Con división y tapa, adosada al muro bajo el techo",
        f"Lleva {ALIM}", "Tamaño según llenado (por confirmar)",
        "Pasamuro sellado desde el patio",
    ], h=1.35)  # fmt: skip
    cerrar(lam, ["Muebles y recorrido interior tomados de la H27: medir en la H6 antes de cortar "
                 "canaleta."])  # fmt: skip

    # --- 6 -------------------------------------------------------------------------------
    lam = nueva(6, "OBR", "Vistas 3D de obra con medidas")
    titulo(lam, "VISTAS DE OBRA")
    vistas_obra(lam, d)
    cerrar(lam)
    return out


# ------------------------------------------------------------------------- escena y CLI
def escena(d) -> dict[str, Any]:
    """Geometría para Blender (mm). El interior es una escena aparte."""
    reub = [v[1] for v in cd.reubicados().values()]
    aa = [cd.AA_ESQUINA, *reub[:2]]
    zm = _z_modulo(Z_LOSA)
    a, b = puente(d["mods"])
    ext = {
        "vistas": VISTAS, "az_x": 90.0, "losa": [X_L, Y_L, X_T, Y_R, Z_LOSA],
        "pretil": [cd.PRETIL, cd.ESP_PRETIL], "lamina": cd.LAMINA.bounds,
        "aires": [o.bounds for o in aa], "caja": reub[2].bounds,
        "extractor": [reub[3].centroid.x, reub[3].centroid.y, 250.0],
        "columna": [*cd.DESC["columna"], cd.DESC["prof_columna"]],
        "modulos": [{"x0": q.bounds[0], "x1": q.bounds[2], "y0": q.bounds[1], "y1": q.bounds[3],
                     "z0": zm, "z1": zm + LARGO_MOD * SEN10, "e": 35.0} for q in d["mods"]],
        "soportes": soportes(d["mods"]), "z_bloque": Z_BLOQUE,
        **{k: cd.EQ_DESC[k] for k in ("inversor", "tablero", "baterias")},
        "rutas": {"dc": d["dc"], "ac": d["ac"], "enlace": d["enlace"],
                  "bat": [(cd.X_BAT_D, cd.Y_FACH, cd.EQ_DESC["baterias"][5]),
                          (cd.X_BAT_D, cd.Y_FACH, cd.EQ_DESC["inversor"][4])],
                  "puente": [(*a, cd.ZR), (*b, cd.ZR)]},
    }  # fmt: skip
    inte = {"vistas": VISTAS_INT, "az_x": 90.0, "alto": ALTO_INT, "largo": LARGO_INT,
            "muebles": MUEBLES, "canaleta": cd.canaleta()}  # fmt: skip
    return {"exterior": ext, "interior": inte}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m engine.planos.casas_doral_h6")
    p.add_argument("--fecha", default=dt.date.today().isoformat())
    p.add_argument("--escena", type=Path, help="escribe las escenas (exterior e interior)")
    args = p.parse_args(argv)
    d, dis = datos(), _disenador()
    if args.escena:
        for k, v in escena(d).items():
            f = args.escena.with_name(f"{args.escena.stem}_{k}.json")
            f.write_text(json.dumps(v), encoding="utf-8")
            print(f)
        return 0
    print(a_pdf(laminas(d, args.fecha, dis), SALIDA / "PRO-ELE-DORAL-CH6-PLANOS.pdf"))
    u = laminas_casa(d, args.fecha, dis)
    print(a_pdf(u, SALIDA / f"{u[0].codigo}.pdf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
