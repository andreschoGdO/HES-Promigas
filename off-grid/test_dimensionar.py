"""python -m pytest off-grid/test_dimensionar.py"""

import copy
import json

import pytest

import dimensionar as d

P = json.loads((d.RAIZ / "parametros.json").read_text(encoding="utf-8"))
P["criterio"]["anos_simulados"] = 1


def test_sol_suma_uno_y_promedia_el_yield():
    assert sum(d.forma_solar()) == pytest.approx(1)
    assert sum(d.dias_solares(P)) == pytest.approx(1450)


def test_los_dos_escenarios_consumen_lo_mismo():
    # 100 (cuarto) + 2 × 3,33 × 8 / 0,92 (VE) + 12 (auxiliares) = 169,91 kWh
    for esc in P["escenarios"].values():
        q = copy.deepcopy(P)
        q["ve"]["traccion_kwh_dia"] = 0
        assert sum(map(sum, d.perfil(q, esc, 100).values())) == pytest.approx(169.913, abs=0.001)


def test_balance_de_energia_sin_perdidas():
    traza = []
    r = d.simular(P, [8.0] * 24, d.dias_solares(P), 60, 200, 1.0, 20, traza)
    delta = traza[-1][3] - 200 * 0.6
    assert r["fv"] + r["planta"] - r["recorte"] - r["demanda"] + r["sin_servir"] == pytest.approx(delta)
    assert all(20 - 1e-6 <= t[3] <= 200 + 1e-6 for t in traza)


def test_sin_paneles_todo_lo_da_la_planta():
    r = d.simular(P, [8.0] * 24, d.dias_solares(P), 0, 200, 1.0, 20)
    assert r["planta"] == pytest.approx(8 * 8760, rel=0.01)
    assert r["sin_servir"] == 0


def test_perfil_no_supera_el_reefer():
    with pytest.raises(ValueError):
        d.perfil(P, P["escenarios"]["2-diurno"], 250)


def test_mas_nubes_exigen_mas_planta():
    q = copy.deepcopy(P)
    q["fv"]["variacion_diaria_cv"] = 0.4
    args = [9.0] * 24, 70, 209, 0.95, 20
    a = d.simular(P, args[0], d.dias_solares(P), *args[1:])
    b = d.simular(q, args[0], d.dias_solares(q), *args[1:])
    assert b["planta"] > a["planta"]


def test_traccion_suma_a_la_demanda_y_respeta_la_ventana():
    q = copy.deepcopy(P)
    q["ve"]["traccion_kwh_dia"] = 92
    usos = d.perfil(q, q["escenarios"]["2-diurno"], 100)
    assert sum(usos["traccion"]) == pytest.approx(200)  # 2 × 92 / 0,92
    assert usos["traccion"][7] == usos["traccion"][16] == 0


def test_limite_de_potencia_de_la_bateria():
    r = d.simular(P, [50.0] * 24, d.dias_solares(P), 0, 1000, 1.0, 0, bess_kw=30)
    assert r["sin_servir"] > 0


def test_un_string_de_745_w_por_mppt():
    m = d.componente("modulos", "trina-tsm-745neg21c-20q")
    i = d.componente("inversores", "huawei-sun2000-100ktl-m2")
    # 2 × 17,62 A supera 30 A; 1000 V / (50,3 × 1,036) = 19,2 módulos
    assert d.limites_inversor(P, m, i) == (19, 10)


def test_sobredimensionamiento_agranda_el_sistema():
    q = copy.deepcopy(P)
    q["criterio"]["sobredimensionamiento"] = 1.0
    c = {"id": "x", "cuarto_frio_kwh_mes": 3000}
    for con, sin in zip(d.dimensionar(P, c), d.dimensionar(q, c)):
        assert con["modulos"] >= 1.2 * sin["modulos"] - 1e-6
        assert con["gabinetes"] == sin["gabinetes"]
        assert con["ano_10"]["litros"] < sin["ano_10"]["litros"]
        assert con["ano_10"]["sin_servir"] == pytest.approx(0, abs=1e-6)


def test_ventana_nocturna_cruza_la_medianoche():
    esc = {"cuarto_frio_fraccion_diurna": 0.5, "ve_hora_inicio": 18, "ve_hora_fin": 6}
    t = d.perfil(P, esc, 100)["traccion"]
    assert sum(t) == pytest.approx(2 * 200 / 0.92)
    assert t[23] == t[0] > 0 and t[6] == t[17] == 0


def test_la_planta_no_carga_vehiculos():
    r = d.simular(P, [30.0] * 24, d.dias_solares(P), 0, 200, 1.0, 20, pausable=[22.0] * 24)
    assert r["aplazado"] > 0
    assert r["demanda"] + r["aplazado"] == pytest.approx(30 * 8760)
