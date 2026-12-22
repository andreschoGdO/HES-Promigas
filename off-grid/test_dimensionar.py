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
        assert sum(map(sum, d.perfil(P, esc, 100).values())) == pytest.approx(169.913, abs=0.001)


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
