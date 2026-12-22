"""Dimensiona FV + BESS + planta off-grid con una simulación hora a hora.

    python off-grid/dimensionar.py <clientes.json> [--salida resultados.json]

`clientes.json` lleva consumos reales y vive en privado/:
    {"clientes": [{"id": "cliente-1", "cuarto_frio_kwh_mes": 1000}]}

La fuente FV se simula: forma diaria de medio seno (6:00-18:00) y días más o menos nublados con
una serie autocorrelacionada, escalada para que el promedio anual sea el yield indicado.
Se dimensiona con batería y paneles envejecidos (año 10).
"""

import argparse
import json
import math
import random
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DIAS_MES = 365 / 12


def componente(tipo: str, ident: str) -> dict:
    return json.loads((RAIZ / "biblioteca" / tipo / f"{ident}.json").read_text(encoding="utf-8"))


def forma_solar() -> list[float]:
    """Fracción de la energía del día en cada hora."""
    return [
        (math.cos(math.pi * (h - 6) / 12) - math.cos(math.pi * (h - 5) / 12)) / 2
        if 6 <= h < 18
        else 0.0
        for h in range(24)
    ]


def dias_solares(p: dict) -> list[float]:
    """Producción de cada día en kWh/kWp; el promedio es exactamente yield / 365."""
    fv, c = p["fv"], p["criterio"]
    azar, r = random.Random(c["semilla"]), fv["persistencia_diaria"]
    z, serie = 0.0, []
    for _ in range(365 * c["anos_simulados"]):
        z = r * z + math.sqrt(1 - r * r) * azar.gauss(0, 1)
        serie.append(min(1.5, max(0.15, 1 + fv["variacion_diaria_cv"] * z)))
    media = sum(serie) / len(serie)
    return [x / media * fv["yield_kwh_kwp_ano"] / 365 for x in serie]


def perfil(p: dict, escenario: dict, cuarto_kwh_dia: float) -> dict[str, list[float]]:
    """Demanda en kW de cada hora, separada por uso."""
    fd = escenario["cuarto_frio_fraccion_diurna"]
    cuarto = [cuarto_kwh_dia * (fd if 6 <= h < 18 else 1 - fd) / 12 for h in range(24)]
    ve = p["ve"]
    ve_dia = ve["cantidad"] * ve["potencia_kw"] * ve["horas_dia"] / ve["eficiencia_cargador"]
    ini, fin = escenario["ve_hora_inicio"], escenario["ve_hora_fin"]
    carga_ve = [ve_dia / (fin - ini) if ini <= h < fin else 0.0 for h in range(24)]
    aux = [p["bateria"]["auxiliares_kw"]] * 24
    if max(cuarto) > p["cuarto_frio"]["potencia_max_kw"]:
        raise ValueError("el perfil supera la potencia máxima del reefer")
    return {"cuarto_frio": cuarto, "ve": carga_ve, "auxiliares": aux}


def simular(
    p: dict, demanda: list[float], dias: list[float], kwp: float, kwh: float, ef: float,
    planta_kw: float, traza: list | None = None,
) -> dict:
    """Despacho: sol → batería → planta. `ef` es la eficiencia de ida o de vuelta."""
    b, g, forma = p["bateria"], p["planta"], forma_solar()
    piso, inicia, para = (kwh * b[k] for k in ("soc_min", "soc_enciende_planta", "soc_apaga_planta"))
    soc, encendida = kwh * 0.6, False
    t = dict.fromkeys(("demanda", "fv", "recorte", "planta", "horas", "sin_servir", "descarga"), 0.0)
    arranques = 0
    for dia in dias:
        for h in range(24):
            if not encendida and soc <= inicia:
                encendida, arranques = True, arranques + 1
            elif encendida and soc >= para:
                encendida = False
            sol = dia * kwp * forma[h]
            planta = planta_kw * g["carga_operacion"] if encendida else 0.0
            neto = sol + planta - demanda[h]
            recorte = falta = 0.0
            if neto >= 0:
                entra = min(neto, (kwh - soc) / ef)
                soc += entra * ef
                recorte = neto - entra
            else:
                sale = min(-neto, (soc - piso) * ef)
                soc -= sale / ef
                falta = -neto - sale
                t["descarga"] += sale / ef
            t["demanda"] += demanda[h]
            t["fv"] += sol
            t["recorte"] += recorte
            t["planta"] += planta
            t["horas"] += encendida
            t["sin_servir"] += falta
            if traza is not None:
                traza.append((sol, demanda[h], planta, soc))
    anos = len(dias) / 365
    r = {k: v / anos for k, v in t.items()}
    r["arranques"] = arranques / anos
    r["fraccion_solar"] = 1 - r["planta"] / r["demanda"]
    r["litros"] = r["planta"] * g["litros_por_kwh"]
    r["ciclos_ano"] = r["descarga"] / kwh
    return r


def arreglo(p: dict, n_min: int) -> tuple[int, int]:
    """(strings, módulos por string) iguales con al menos n_min módulos."""
    strings = math.ceil(n_min / p["fv"]["modulos_max_por_string"])
    return strings, math.ceil(n_min / strings)


def bateria_minima(
    p: dict, demanda: list[float], dias: list[float], kwp: float, ef: float, planta: float
) -> int:
    """Menor batería (kWh reales, de 5 en 5) que cumple el criterio con esos paneles."""
    bajo, alto = 1, 200
    while bajo < alto:
        medio = (bajo + alto) // 2
        r = simular(p, demanda, dias, kwp, medio * 5, ef, planta)
        if r["fraccion_solar"] >= p["criterio"]["fraccion_solar_min"]:
            alto = medio
        else:
            bajo = medio + 1
    return bajo * 5


def dimensionar(p: dict, cliente: dict) -> list[dict]:
    modulo, bess = componente("modulos", p["fv"]["modulo"]), componente("baterias", p["bateria"]["equipo"])
    wp = modulo["electrico"]["potencia_stc_w"]
    ef = math.sqrt(bess["electrico"]["eficiencia_sistema_pct"] / 100)
    dias, kwh = dias_solares(p), bess["electrico"]["energia_nominal_kwh"]
    env = [d * p["fv"]["factor_ano_10"] for d in dias]
    soh, planta = p["bateria"]["soh_ano_10"], p["planta"]["potencia_kw"]
    salida = []
    for nombre, esc in p["escenarios"].items():
        usos = perfil(p, esc, cliente["cuarto_frio_kwh_mes"] / DIAS_MES)
        demanda = [sum(x) for x in zip(*usos.values())]
        elegido = None
        # Con menos sol que demanda no se llega al criterio: se empieza cerca del balance.
        n_min = int(p["criterio"]["fraccion_solar_min"] * sum(demanda) / (sum(env) / len(env)) / wp * 1000)
        for n in range(max(8, n_min), 400):
            strings, serie = arreglo(p, n)
            if strings * serie != n:
                continue
            r = simular(p, demanda, env, n * wp / 1000, kwh * soh, ef, planta)
            if r["fraccion_solar"] >= p["criterio"]["fraccion_solar_min"]:
                elegido = (n, strings, serie, r)
                break
        if elegido is None:
            raise ValueError(f"{cliente['id']} {nombre}: un gabinete no alcanza el criterio")
        n, strings, serie, ano10 = elegido
        kwp = n * wp / 1000
        area = n * modulo["dimensiones"]["ancho_mm"] * modulo["dimensiones"]["alto_mm"] / 1e6
        minimo = bateria_minima(p, demanda, env, kwp, ef, planta)
        dia = sum(demanda)
        salida.append({
            "cliente": cliente["id"], "escenario": nombre, "usos_kw": usos,
            "demanda_kwh_dia": dia, "fraccion_6_18": sum(demanda[6:18]) / dia,
            "modulos": n, "strings": strings, "modulos_por_string": serie, "kwp": kwp,
            "area_modulos_m2": area, "gabinetes": 1,
            "autonomia_h_nueva": kwh * 0.9 * ef / dia * 24,
            "autonomia_h_ano_10": kwh * soh * 0.9 * ef / dia * 24,
            "bateria_minima_kwh_ano_10": minimo,
            "ano_1": simular(p, demanda, dias, kwp, kwh, ef, planta), "ano_10": ano10,
        })
    return salida


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("clientes", type=Path)
    a.add_argument("--parametros", type=Path, default=RAIZ / "parametros.json")
    a.add_argument("--salida", type=Path)
    o = a.parse_args()
    p = json.loads(o.parametros.read_text(encoding="utf-8"))
    casos = [r for c in json.loads(o.clientes.read_text(encoding="utf-8"))["clientes"]
             for r in dimensionar(p, c)]
    print("cliente    escenario  kWh/día  día%  módulos (strings)   kWp    m²  "
          "aut.año10  solar1  solar10  h planta/año  L/año  recorte  bat.mín")
    for r in casos:
        y1, y10 = r["ano_1"], r["ano_10"]
        print(f"{r['cliente']:10} {r['escenario']:9} {r['demanda_kwh_dia']:8.1f} {r['fraccion_6_18']:5.0%}"
              f"  {r['modulos']:4} ({r['strings']}×{r['modulos_por_string']})      {r['kwp']:6.1f} {r['area_modulos_m2']:5.0f}"
              f"  {r['autonomia_h_ano_10']:6.1f} h {y1['fraccion_solar']:7.1%} {y10['fraccion_solar']:7.1%}"
              f"  {y1['horas']:4.0f}-{y10['horas']:4.0f}   {y1['litros']:5.0f}-{y10['litros']:5.0f}"
              f"  {y10['recorte'] / y10['fv']:5.0%}  {r['bateria_minima_kwh_ano_10']}  sin servir {y10['sin_servir']:.1f}"
              f" arr {y10['arranques']:.0f} ciclos {y1['ciclos_ano']:.0f}")
    if o.salida:
        o.salida.write_text(json.dumps(casos, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
