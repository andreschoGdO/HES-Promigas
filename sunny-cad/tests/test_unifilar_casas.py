"""Unifilares por casa (guía DEYE): datos, verificaciones de strings y lámina en PDF."""

from __future__ import annotations

from pathlib import Path

import pytest

from engine import validar
from engine.planos import unifilar_casas as uc
from engine.planos.lamina import a_pdf
from engine.simulacion import pvsyst

BIB = validar.cargar_biblioteca()
CASA = {
    "ciudad": "TURBACO",
    "proyecto": "Verde Diamante",
    "casa": "12",
    "inversor": "DEYE 15 kW",
    "tipo": "Trifasico",
    "modulos": 9,
    "baterias": 4,
    "bms": 1,
    "smartguard": "N/A",
    "kwp_excel": 5.36,
    "lat": 10.3406,
    "lon": -75.4346,
}


def _datos(**cambios):
    casa = {**CASA, **cambios}
    m = pvsyst.Modulo.desde_pan(pvsyst.DIR_PVSYST / "JAM72D40-595_LB.PAN")
    filas, _ = pvsyst.plan([casa], m)
    return uc.datos_casa(casa, filas[0], BIB)


def test_datos_de_la_casa() -> None:
    d = _datos()
    assert d["strings"] == [9] and d["kwp"] == 5.36 and d["ratio"] == pytest.approx(0.36)
    b = d["bat"]
    # GB-L: 4 módulos de 4,09 kWh y 102,4 V en una torre → 16,36 kWh, 409,6 V
    assert (b["kwh"], b["v_torres"], b["torres"]) == (16.36, [409.6], [4])
    assert not d["avisos"]


def test_torres_livoltek_segun_regla_del_usuario() -> None:
    # Hasta 4 módulos: una torre; 5 → 3 + 2; 6 → 3 + 3
    assert uc.torres_bateria("livoltek15kw", 4, 1) == ([4], [])
    # Livoltek con 2 torres: 1 BMS + 1 top cover
    assert uc.torres_bateria("livoltek15kw", 5, 1) == ([3, 2], [])
    assert uc.torres_bateria("livoltek15kw", 6, 1) == ([3, 3], [])
    _, avisos = uc.torres_bateria("livoltek15kw", 6, 2)  # el Excel dice 2 BMS
    assert avisos and "corresponde(n) 1" in avisos[0]
    # DEYE: según los BMS del Excel, hasta 4 por torre
    assert uc.torres_bateria("deye15kw", 8, 2) == ([4, 4], [])


def test_livoltek_usa_el_esquema_deye() -> None:
    d = _datos(inversor="Livoltek 15 kW", baterias=6, bms=1, modulos=16)
    assert d["strings"] == [8, 8]  # strings largos se dividen (usuario)
    assert d["fam"]["tablero"] == uc.FAMILIAS["deye15kw"]["tablero"]
    assert d["bat"]["torres"] == [3, 3] and d["bat"]["kwh"] == 30.72


def test_huawei_bifasico(tmp_path: Path) -> None:
    d = _datos(inversor="Huawei 10kW", tipo="Bifasico", modulos=13, baterias=4, bms=2)
    assert d["strings"] == [7, 6] and d["bat"]["torres"] == [2, 2]
    lam = uc.lamina_casa(d, "2026-11-24")
    textos = " ".join(p["s"] for p in lam.primitivas if p["t"] == "texto")
    assert "SmartGuard-63A-S0" in textos and "AUTOTRANSFORMADOR" in textos
    assert "Autotrafo · Modem Pulsar · Smart Dongle" in textos  # cabe en la lista del cajetín
    assert "SMART DONGLE" in textos and "ADAPTADOR 110 VAC - 5 VDC" in textos
    assert "1x8 AWG Cu. THHN/THWN-2 (T) verde" in textos  # tierra de la red al SmartGuard
    # dos medidores DTSY23S (usuario): red antes del SmartGuard y solar tras el autotransformador
    assert "MEDIDOR INELCA 1 (RED)" in textos and "MEDIDOR INELCA 2 (SOLAR)" in textos
    assert len(uc.materiales(d)) <= 7  # renglones de la lista del cajetín
    assert ("Medidor DTSY23S (red / solar)", 2) in [
        (m["descripcion"], m["cantidad"]) for m in uc.materiales(d)
    ]


def test_lamina_pdf(tmp_path: Path) -> None:
    lam = uc.lamina_casa(_datos(), "2026-11-24", "Diseñador de prueba")
    assert lam.codigo == "PRO-ELE-VERDEDIAMANTE-C12-UNI-001"
    textos = " ".join(p["s"] for p in lam.primitivas if p["t"] == "texto")
    assert "Cadena x 9 paneles en serie" in textos and "16,36 kWh" in textos
    assert "CUMPLE" in textos and "NO CUMPLE" not in textos
    assert "3N° 6 AWG (F) Cu - THHN/THWN-2 @90°C - 0.6 kV - SR" in textos  # alimentador: 6 AWG
    assert "N° 4 AWG" not in textos
    assert "Alimentación adaptador 110 VAC (F+N)" in textos  # el módem tiene alimentación
    assert a_pdf([lam], tmp_path / "u.pdf").read_bytes()[:4] == b"%PDF"


def test_bifasico_lleva_hoja_de_comunicaciones() -> None:
    from engine.planos import comunicaciones_huawei as ch

    for bms, n, enlaces in ((2, 4, True), (1, 1, False)):
        d = _datos(inversor="Huawei 10kW", tipo="Bifasico", modulos=7, baterias=n, bms=bms)
        lams = uc.laminas_casa(d, "2026-11-24")
        assert [x.codigo.split("-")[-2] for x in lams] == ["UNI", "COM"]
        textos = " ".join(p["s"] for p in lams[1].primitivas if p["t"] == "texto")
        assert "485A1" in textos and "D12+" in textos and "EN (enable)" in textos
        assert ("Torre 2 borne 10" in textos) == enlaces  # enlace entre torres solo con dos
        assert "CAN H" not in textos and "Torre 1 borne 5" not in textos
    # El unifilar bifásico ya no lleva la línea punteada del bypass del neutro
    textos = " ".join(p["s"] for p in lams[0].primitivas if p["t"] == "texto")
    assert "AUTOTRANSFORMADOR" in textos and "bypass del neutro existente (medidor" not in textos
    assert [(o, t) for o, t, _, _ in ch.INVERSOR_BATERIA] == [
        ("4", "2"), ("3", "3"), ("6", "4"), ("10", "1"),
    ]  # fmt: skip
    assert [o for o, _, _, _ in ch.BATERIA_BATERIA] == ["7", "8", "9", "10"]


def test_trifasico_una_sola_hoja() -> None:
    assert len(uc.laminas_casa(_datos(), "2026-11-24")) == 1


def test_ingenieria_tipo_doral() -> None:
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union

    from engine.planos import casas_doral as cd

    g = cd.geometria()
    # Medición en Maps 44,96 m²; la losa rectificada a ángulos rectos queda ≈ 2,5 % menor
    assert g["losa"].area / 1e6 == pytest.approx(44.96, rel=0.03)
    mods = cd.colocar(g, 8)
    assert len(mods) == 8
    zona = unary_union(mods)
    assert zona.within(g["losa"])
    assert all(not zona.intersects(o) for o in g["fijos"])
    dc, ac, existente, L = cd.rutas(g, mods)
    # La AC por la losa no pasa por encima de los módulos y termina en el tubo existente de 1¼"
    for a, b in zip(ac[:-1], ac[1:], strict=True):
        if a[2] == b[2] == cd.ZR:
            assert not LineString([a[:2], b[:2]]).intersects(zona)
    assert ac[-1][:2] == cd.TUBO_EXISTENTE and existente[-1][2] == cd.TAB_INTERNO_Z
    assert L["cal_ac"] == "6" and L["tubo_ac"] == '1¼"'  # tubo existente, 6 AWG (usuario)
    assert Point(dc[-1][:2]).distance(g["inversor"]) < 300


def test_estructura_lastrada_y_rutas_3d() -> None:
    from engine.planos import casas_doral as cd
    from engine.planos import casas_primavera as cp

    # Doral: filas rectas; los tramos de la 2ª fila se alinean con las columnas de la 1ª si caben
    g = cd.geometria()
    mods = cd.colocar(g, 8)
    filas = cp._filas(mods)
    assert len(filas) == 2
    cols1 = {round(a) for a, _b in filas[0]["mods"]}
    assert {round(a) for a, _b in filas[1]["grupos"][0]} <= cols1
    est = cp.cantidades_estructura(mods)
    juntas = sum(len(g_) + 1 for f in filas for g_ in f["grupos"])
    assert est["bloques"] == 2 * juntas  # bloque delantero y trasero en cada soporte
    _dc, ac, _ex, L = cd.rutas(g, mods)
    assert L["ac_nuevo"] == pytest.approx(sum(cp._largos(ac)))
    # Rutas sin vértices colineales: cada vértice intermedio es una curva
    for r in (_dc, ac):
        assert cp._fusionar(r) == r
    # Geometría del soporte: 412 mm al riel trasero y 10° de inclinación
    zm0 = cp._z_modulo(0)
    assert zm0 + cp.RIEL_S[1] * cp.SEN10 - cp.Z_BLOQUE == pytest.approx(cp.H_SOPORTE)
    assert cp.DESNIVEL == pytest.approx(395.6, abs=0.5)


def test_pance_campestre_minirriel() -> None:
    from shapely.geometry import Point
    from shapely.ops import unary_union

    from engine.planos import casas_pance as cp

    g = cp.geometria()
    # Medición en Maps: 142,25 m² y 49,54 m (contorno con los muros rectificados)
    assert g["techo"].area / 1e6 == pytest.approx(142.25, rel=0.03)
    assert g["techo"].length / 1000 == pytest.approx(49.54, rel=0.03)
    mods = cp.colocar(g, 8)
    assert len(mods) == 8 and len({round(m.bounds[1]) for m in mods}) == 1  # una sola hilera
    assert unary_union(mods).within(g["util"])
    dc, ac, desc_dc, desc_ac, L = cp.rutas(g, mods)
    assert len(desc_dc) == len(dc) - 1 and len(desc_ac) == len(ac) - 1
    assert dc[-1][0] == cp.X_EQ and ac[-1][:2] == cp.BUITRON  # fachada oeste y claraboya
    assert cp.CLARABOYA.contains(Point(cp.BUITRON))
    # Dos mini rieles por junta (n + 1 juntas en una hilera), 4 tornillos por mini riel
    assert L["n_minirriel"] == 2 * (8 + 1)
    filas = {f[1]: f[3] for f in L["filas_estructura"]}
    assert filas["Tornillo autoperforante con arandela EPDM"] == cp.TORNILLOS_MR * 18


def test_caja_bornas_segun_marca_y_torres() -> None:
    from engine.planos.unifilar_casas import caja_bornas

    def d(familia, torres):
        return {"familia": familia, "bat": {"torres": torres}}

    assert not caja_bornas(d("livoltek15kw", [3]))
    assert not caja_bornas(d("livoltek10kw", [3, 2]))
    assert not caja_bornas(d("deye15kw", [4]))
    assert caja_bornas(d("deye15kw", [4, 4]))


def test_meter_del_inversor_solo_livoltek() -> None:
    from engine.planos.unifilar_casas import meter_inversor

    assert meter_inversor({"familia": "livoltek15kw"})
    assert not meter_inversor({"familia": "deye15kw"})


def test_porton_rivera_teja_riel() -> None:
    from engine.planos import casas_porton as cp

    filas = cp.hileras(7)
    assert [f["n"] for f in filas] == [4, 3]  # una hilera por agua (bloque sur y medio)
    for f, g in zip(filas, (cp.G_SUR_O, cp.G_MEDIO), strict=True):
        assert f["xa"] >= g[0] + cp.ANCHO_LOSA and f["xb"] <= cp.X_LADRILLO  # solo en la teja
        assert g[2] <= f["y0"] and f["y0"] + f["largo"] <= g[3]
    dc, ac, puente, desc_dc, desc_ac, L = cp.rutas(filas)
    assert len(desc_dc) == len(dc) - 1 and len(desc_ac) == len(ac) - 1
    assert dc[-1][0] == cp.X_EQ and ac[-1][:2] == cp.TABLERO_PC and puente
    assert any(abs(q[2] - cp.Z_CIELO) < 1 for q in ac)  # entra por el cielo falso
    assert L["n_anclajes"] == sum(2 * len(cp.anclajes(f)) for f in filas)
    for f in filas:
        a = cp.anclajes(f)
        assert max(b - c for b, c in zip(a[1:], a[:-1], strict=False)) <= cp.PASO_ANCLAJE


def test_paraiso_perfiles() -> None:
    from engine.planos import casas_paraiso as cp

    f = cp.hilera(8)
    x0, x1, y0, y1 = cp.FRANJA_O
    assert x0 <= f["xa"] and f["xb"] <= x1 and y0 <= f["y0"] and f["y0"] + f["largo"] <= y1
    assert len(cp.perfiles(f)) == 8 + 1  # un perfil bajo cada junta y en los extremos
    dc, ac, desc_dc, desc_ac, L = cp.rutas(f)
    assert desc_dc[0] != "Tramo 1" and len(desc_dc) == len(dc) - 1
    for a, b in zip(dc[:-1], dc[1:], strict=False):  # tramos ortogonales (sin diagonales)
        assert sum(abs(a[i] - b[i]) > 1 for i in range(3)) == 1


def test_paraiso_casa20_equipos_muro_central() -> None:
    from engine.planos import casas_paraiso as cp

    cp.configurar("20")
    try:
        f = cp.hilera(6)
        dc, ac, desc_dc, desc_ac, _L = cp.rutas(f)
        assert len(desc_dc) == len(dc) - 1 and len(desc_ac) == len(ac) - 1
        assert desc_ac[0] != "Tramo 1"
        inv = cp.EQ["inversor"]
        assert inv[0] == cp.MURO[1] and inv[4] >= cp.Z_CUB  # cara este del muro central
        assert dc[-1][0] == cp.X_EQ20 and ac[-1][:2] == cp.TABLERO_PC[:2]
        assert any(abs(q[2] - cp.Z_ENTRA) < 1 for q in ac)  # entra por la cubierta
    finally:
        cp.configurar("19")


def test_pradoverde_smartguard_autotransformador() -> None:
    from engine.planos import casas_primavera as cp

    d = {"familia": "huawei10kw", "modulos": 6, "modulo": {"modelo": "JAM72D40-595/MB"},
         "inversor_modelo": "SUN2000-10K-LC0",
         "bat": {"texto": "HUAWEI LUNA2000-7-E1", "modulo": "LUNA2000-7-E1", "n": 2,
                 "torres": [2]}}  # fmt: skip
    L = {"dc_total": 5.0, "ac_total": 9.0}
    desc = [f[1] for f in cp.materiales_obra(d, L)]
    assert any("SmartGuard" in t for t in desc) and cp.AUTOTRANSF in desc
    assert not any("Tablero FV 15 kVA" in t for t in desc)
    assert "2 x [2N° 6 AWG (F) Cu" in cp.texto_alim_ac(d)


def test_pradoverde110_losa1() -> None:
    from engine.planos import casas_pradoverde as pv
    from engine.planos import casas_primavera as cp

    previo = dict(cp.CONJUNTO)
    cp.CONJUNTO.update(pv.CONJUNTO)
    cp.CASAS.update(pv.CASAS)
    try:
        g = cp.geometria("110")
        mods, _az = cp.colocar_alineado(g["cubierta"], [g["tanque"], *g["aa"]], 6)
        R = cp.rutas3d(g, mods)
        assert R["desc_ac"][0] != "Tramo 1" and R["desc_dc"][0] != "Tramo 1"
        eq = cp.equipos_losa1(g)
        assert eq["inversor"][4] >= cp.Z_PISO  # sobre la losa del 1° piso
        assert eq["pc"][5] < cp.Z_PISO  # tablero de la cocina en el nivel inferior
        assert R["ac"][-1][2] == eq["pc"][5]
    finally:
        cp.CONJUNTO.clear()
        cp.CONJUNTO.update(previo)


def test_calibre_6awg_en_todas() -> None:
    from engine.planos import unifilar_casas as uc

    fam = uc._en_8awg(uc.FAMILIAS["livoltek10kw"])
    assert not any("6 AWG" in t for t in fam["alim_principal"] + fam["alim_inversor"])
    assert any("6 AWG" in t for t in uc.FAMILIAS["livoltek10kw"]["alim_principal"])  # sin tocar
    assert not uc.CALIBRE_8AWG  # usuario: todos los alimentadores AC en 6 AWG (también Doral)


def test_primavera_optimo_cubierta_baja_y_alta() -> None:
    from engine.planos import casas_primavera as cp

    for casa in ("434", "413"):
        g = cp.geometria(casa)
        obst = [g["tanque"], *g["aa"]]
        mods, _az = cp.colocar_optimo(g, obst, 7)
        assert len(mods) == 7
        assert all(m.minimum_rotated_rectangle.length < 7000 for m in mods)  # verticales
        lados = sorted(m.minimum_rotated_rectangle.exterior.length for m in mods)
        assert lados[0] > 0
        techo = g["cubierta"].union(g["cubierta_alta"])
        assert all(techo.contains(m) for m in mods)
        assert all(not m.intersects(o) for m in mods for o in obst)
        assert len(cp.cantidades_estructura(mods)) == 5  # la estructura se calcula igual


def test_distancias_de_obra_cali() -> None:
    from engine.planos.distancias import distancias

    assert distancias("PARAISO DE CIUDAD JARDIN 2", "19") == (16.0, 10.0)
    assert distancias("Porton de la rivera", "28") == (5.0, 22.0)
    assert distancias("ALAMEDA DE CAÑASGORDA", "21") == (6.0, 14.0)
    assert distancias("RESERVA DE PANCE", "67") is None


def test_doral_i11_patio_descubierto() -> None:
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    from engine.planos import casas_doral as cd

    cd.MODO.update({"cubierto": True, "descubierto": True, "cal": "6"})
    try:
        g = cd.geometria()
        mods = cd.colocar(g, 5)
        dc, ac, enlace, L = cd.rutas(g, mods)
        inv = cd.eq()["inversor"]  # en el muro este (usuario)
        assert inv[0] >= cd.X_T
        assert dc[-1][2] == inv[4] and inv[2] < dc[-1][1] < inv[3]  # DC entra por debajo
        assert ac[-1] == cd.muro((cd.X_PASE_D, cd.Y_R - 250, cd.Z_PASE_D))  # pasamuro
        assert L["cal_ac"] == "6" and L["tubo_ac"] == '2"'
        x_e = cd.X_T + cd.Y_FACH - cd.Y_R

        def tramos(pts):  # tramos sobre el muro este, en alzado (y, z)
            return [
                LineString([(a[1], a[2]), (b[1], b[2])])
                for a, b in zip(pts[:-1], pts[1:], strict=True)
                if abs(a[0] - x_e) < 1 and abs(b[0] - x_e) < 1
            ]

        for a in tramos(dc):
            assert not any(a.crosses(b) for b in tramos(ac) + tramos(enlace))
        # la DC por la losa no pasa sobre los módulos
        zona = unary_union(mods)
        for a, b in zip(dc[:-1], dc[1:], strict=True):
            if a[2] == b[2] == cd.ZR:
                assert not LineString([a[:2], b[:2]]).intersects(zona)
    finally:
        cd.MODO.update({"cubierto": False, "descubierto": False})


def test_doral_h27_columna_sin_cruces() -> None:
    from shapely.geometry import LineString, box

    from engine.planos import casas_doral as cd

    cd.MODO.update({"cubierto": True, "descubierto": True, "cal": "6"})
    cd.configurar_desc("H27")
    try:
        g = cd.geometria()
        dc, ac, enlace, L = cd.rutas(g, cd.colocar(g, 5))
        inv, tab = cd.eq()["inversor"], cd.eq()["tablero"]
        c0, c1 = cd.DESC["columna"]
        assert inv[0] > c1 and tab[1] < c0  # inversor a la izquierda y tablero a la derecha
        assert c0 < cd.X_DC_D < c1  # la DC baja por la columna
        assert dc[-1][2] == inv[4]  # y entra por debajo al inversor

        def tramos(pts):  # en el muro del patio, alzado (x, z)
            return [
                LineString([(a[0], a[2]), (b[0], b[2])])
                for a, b in zip(pts[:-1], pts[1:], strict=True)
                if abs(a[1] - cd.Y_FACH) < 1 and abs(b[1] - cd.Y_FACH) < 1
            ]

        caja_t = box(tab[0], tab[4] + 1, tab[1], tab[5] - 1)
        for a in tramos(enlace):
            assert not a.crosses(caja_t) and not a.within(caja_t)
        for a in tramos(dc):
            assert not any(a.crosses(b) for b in tramos(ac) + tramos(enlace))
    finally:
        cd.MODO.update({"cubierto": False, "descubierto": False})
        cd.configurar_desc("I11")


def test_alameda_21_cubierta_sur_y_rutas() -> None:
    from shapely.geometry import box

    from engine.planos import casas_alameda as ca

    filas = ca.hileras(9)
    mods = ca.modulos(filas)
    assert len(mods) == 9 and sum(f["n"] for f in filas) == 9
    sur = box(ca.MARGEN, ca.MARGEN, ca.W - ca.MARGEN, ca.Y_S)
    assert all(box(*m).within(sur) for m in mods)  # todos en la cubierta sur
    dc, ac, enlace, _dd, _da, L = ca.rutas(filas)
    inv = ca.EQ["inversor"]
    assert dc[-1][2] == inv[4]  # la DC entra por debajo al inversor
    assert ac[-1][2] == ca.AUTO[5]  # la AC llega al autotransformador (P.C.)
    assert len(_da) == len(ac) - 1 and len(_dd) == len(dc) - 1


def test_morada_31_teja_y_rutas() -> None:
    from shapely.geometry import box

    from engine.planos import casas_morada as cm

    f = cm.hilera(5)
    mods = cm.modulos(f)
    teja = box(0, 0, cm.X_C, cm.Y_C)
    assert len(mods) == 5 and all(box(*m).within(teja) for m in mods)
    dc, ac, _en, dd, da, _L = cm.rutas(f)
    assert dc[-1][2] == cm.EQ["inversor"][4]  # la DC entra por debajo al inversor
    assert ac[-1][2] == cm.AUTO[5]  # la AC llega al autotransformador junto al P.C.
    assert len(dd) == len(dc) - 1 and len(da) == len(ac) - 1
    assert all(x >= cm.X_C for x, *_ in (cm.EQ[k] for k in cm.EQ))  # equipos en la lavandería


def test_poblado_13_carport() -> None:

    from shapely.geometry import box

    from engine.planos import casas_poblado as cp_

    franja = box(cp_.X_LS, 0, cp_.W_C, cp_.D_C)
    mods = cp_.modulos()
    assert len(mods) == 8 and all(box(*m).within(franja) for m in mods)
    assert cp_.Y0 + cp_.L_FILA > cp_.D_T  # la fila pasa sobre la losa de los aires (usuario)
    e = cp_.estructura()
    assert len(e["columnas"]) == 8  # 6 sobre la corona este + 2 en la losa de los aires (P7)
    losa = [y for y in cp_.P_Y if cp_.Y_LS0 <= y <= cp_.D_T]
    assert len(losa) == cp_.N_LOSA  # las vigas P1–P6 se apoyan en la losa del piso superior
    assert max(b - a for a, b in zip(cp_.P_Y, cp_.P_Y[1:], strict=False)) < 1800
    # carport horizontal, a nivel de la losa del piso superior (usuario)
    assert {round(cp_.z_mod(y)) for y in cp_.P_Y} == {round(cp_.z_mod(cp_.P_Y[0]))}
    assert 0 <= cp_.z_mod(cp_.P_Y[0]) - cp_.Z_LS < 250
    dc, ac, _en, dd, da, _L = cp_.rutas()
    assert dc[-1][2] == cp_.EQ["inversor"][4]  # la DC entra por debajo al inversor
    assert len(dd) == len(dc) - 1 and len(da) == len(ac) - 1


def test_pradoverde_174_fachada() -> None:
    from engine.planos import casas_pradoverde as pv
    from engine.planos import casas_primavera as cp

    for k, v in pv.CASAS.items():
        cp.CASAS[k] = v
    previo = dict(cp.CONJUNTO)
    cp.CONJUNTO.update(pv.CONJUNTO)
    cp.CONJUNTO.update(pv.CONJUNTO_CASA["174"])
    try:
        g = cp.geometria("174")
        assert cp.es_fachada() and cp.en_callejon() and not cp.en_losa1()
        a = cp._a_equipos(g)
        # cara lateral de la columna (usuario), desde la fachada: trafo, inversor sobre la
        # batería y SmartGuard (afuera); pasamuro en la fachada, junto al trafo
        assert cp.a_pase(g) < a["auto"][0] < a["auto"][1] < a["inversor"][0]
        assert a["inversor"][1] < a["tablero"][0]
        assert a["baterias"][0] <= a["inversor"][0] and a["inversor"][1] <= a["baterias"][1]
        assert a["inversor"][1] < cp.a_bajante(g) < a["tablero"][0]  # DC entre INV y SG
        fr = cp.marco_muro(g)
        assert abs(fr["u"][1]) < 1e-9 and abs(fr["n"][0]) < 1e-9  # perpendicular a la fachada
        eq = cp.equipos_callejon(g)
        # la canaleta inferior va por debajo de los equipos y de la entrada DC (no se cruzan)
        assert cp.Z_E_F < cp.Z_DC_F < eq["inversor"][4]  # DC entra por debajo al inversor
        assert cp.Z_E_F < min(eq[k][4] for k in ("tablero", "auto"))
        ruta, _d = cp.ruta_interior()
        assert ruta[-1][2] < ruta[0][2]  # la canaleta interior baja al P.C.
    finally:
        cp.CONJUNTO.clear()
        cp.CONJUNTO.update(previo)
        cp.CASA_MODO["equipos"] = None


def test_pradoverde_137_lateral() -> None:
    from engine.planos import casas_pradoverde as pv
    from engine.planos import casas_primavera as cp

    for k, v in pv.CASAS.items():
        cp.CASAS[k] = v
    previo = dict(cp.CONJUNTO)
    cp.CONJUNTO.update(pv.CONJUNTO)
    cp.CONJUNTO.update(pv.CONJUNTO_CASA["137"])
    try:
        g = cp.geometria("137")
        assert cp.es_lateral() and cp.es_fachada() and not cp.en_losa1()
        a = cp._a_equipos(g)
        fr = cp.marco_muro(g)
        # muro corto del patio junto a la cocina (usuario), desde la esquina con el muro largo:
        # bajante DC, inversor sobre la batería y SmartGuard hacia la casa
        assert cp.a_bajante(g) < a["inversor"][0] < a["inversor"][1] < a["tablero"][0]
        assert a["tablero"][1] < fr["a1"] < fr["largo"]
        assert a["baterias"][0] <= a["inversor"][0] and a["inversor"][1] <= a["baterias"][1]
        # autotransformador en la fachada antes de la puerta de la cocina, pasamuro sobre ella
        c0, c1, hc = cp.LAT["cocina"]
        assert cp.LAT["auto_t"][1] < c0 < cp.LAT["pase_t"] < c1
        assert hc < cp.LAT["z_pase"] < cp.LAT["z_ac"] < cp.LAT["techo"]
        eq = cp.equipos_callejon(g)
        assert cp.Z_E_F < cp.Z_DC_F < eq["inversor"][4] < cp.LAT["techo"]
        # la DC entra al inversor por el lado de la esquina y la canaleta por el del SmartGuard
        assert a["inversor"][0] < cp.LAT["a_dc_in"] < cp.LAT["a_can"] < a["inversor"][1]
        assert cp.vista_casa() == "NO"
    finally:
        cp.CONJUNTO.clear()
        cp.CONJUNTO.update(previo)
        cp.CASA_MODO["equipos"] = None


def test_riverita_3_contorno_y_rutas() -> None:
    from shapely.geometry import box

    from engine.planos import casas_riverita as cr

    # contorno a ángulos rectos: área y perímetro medidos por el usuario en Maps (± 3 %)
    assert abs(cr.CONTORNO.area / 1e6 - 145.89) < 0.03 * 145.89
    assert abs(cr.CONTORNO.length / 1e3 - 51.01) < 0.03 * 51.01
    assert cr.z_teja(cr.Y_CALLE) > cr.z_teja(cr.Y_FONDO)  # un agua que cae al fondo
    mods = cr.modulos(6)
    assert len(mods) == 6 and all(m[2] < cr.X_REMATE for m in mods)
    xd, yd, r = cr.DUCTO
    duc = box(xd - r, yd - r, xd + r, yd + r)
    assert not any(box(*m).intersects(duc) for m in mods)
    dc, ac, _enl, ddc, dac, L = cr.rutas(mods)
    assert len(ddc) == len(dc) - 1 and len(dac) == len(ac) - 1
    # usuario: autotransformador bajo los medidores; inversor sobre las baterías; la DC por la
    # esquina y la AC hacia la calle, sin cruzarse en el muro
    assert cr.EQ["auto"][5] < cr.EQ["medidores"][4] and cr.EQ["baterias"][5] < cr.EQ["inversor"][4]
    assert min(q[1] for q in dc) > max(q[1] for q in ac[: L["n_ext"]])
