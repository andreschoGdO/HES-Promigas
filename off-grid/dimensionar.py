"""Dimensiona FV + BESS + planta off-grid con una simulación hora a hora.

    python off-grid/dimensionar.py <clientes.json> [--salida resultados.json]

`clientes.json` lleva consumos reales y vive en privado/:
    {"clientes": [{"id": "cliente-1", "cuarto_frio_kwh_mes": 1000}]}

La fuente FV se simula: forma diaria de medio seno (6:00-18:00) y días más o menos nublados con
una serie autocorrelacionada, escalada para que el promedio anual sea el yield indicado.
Se dimensiona con batería y paneles envejecidos (año 10). Después, paneles y planta
crecen según el `sobredimensionamiento`.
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


def perfil(
    p: dict, escenario: dict, cuarto_kwh_dia: float, gabinetes: int = 1
) -> dict[str, list[float]]:
    """Demanda en kW de cada hora, separada por uso."""
    fd = escenario["cuarto_frio_fraccion_diurna"]
    cuarto = [cuarto_kwh_dia * (fd if 6 <= h < 18 else 1 - fd) / 12 for h in range(24)]
    ve = p["ve"]
    ve_dia = ve["cantidad"] * ve["potencia_kw"] * ve["horas_dia"] / ve["eficiencia_cargador"]
    ini, fin = escenario["ve_hora_inicio"], escenario["ve_hora_fin"]
    horas = (fin - ini) % 24 or 24  # la ventana puede cruzar la medianoche
    conectado = [(h - ini) % 24 < horas for h in range(24)]
    carga_ve = [ve_dia / horas if c else 0.0 for c in conectado]
    traccion_dia = ve["cantidad"] * ve["traccion_kwh_dia"] / ve["eficiencia_cargador"]
    traccion = [traccion_dia / horas if c else 0.0 for c in conectado]
    aux = [p["bateria"]["auxiliares_kw"] * gabinetes] * 24
    if max(cuarto) > p["cuarto_frio"]["potencia_max_kw"]:
        raise ValueError("el perfil supera la potencia máxima del reefer")
    return {"cuarto_frio": cuarto, "ve": carga_ve, "traccion": traccion, "auxiliares": aux}


def simular(
    p: dict, demanda: list[float], dias: list[float], kwp: float, kwh: float, ef: float,
    planta_kw: float, traza: list | None = None, bess_kw: float = math.inf,
    pausable: list[float] | None = None,
) -> dict:
    """Despacho: sol → batería → planta. `ef` es la eficiencia de ida o de vuelta.

    `pausable` es la parte de la demanda (kW por hora) que se aplaza con la planta encendida.
    """
    b, g, forma = p["bateria"], p["planta"], forma_solar()
    piso, inicia, para = (kwh * b[k] for k in ("soc_min", "soc_enciende_planta", "soc_apaga_planta"))
    soc, encendida = kwh * 0.6, False
    t = dict.fromkeys(("demanda", "fv", "recorte", "planta", "horas", "sin_servir", "descarga",
                       "aplazado"), 0.0)
    arranques = 0
    for dia in dias:
        for h in range(24):
            if not encendida and soc <= inicia:
                encendida, arranques = True, arranques + 1
            elif encendida and soc >= para:
                encendida = False
            sol = dia * kwp * forma[h]
            planta = planta_kw * g["carga_operacion"] if encendida else 0.0
            pausa = pausable[h] if pausable and encendida else 0.0
            carga = demanda[h] - pausa
            neto = sol + planta - carga
            recorte = falta = 0.0
            if neto >= 0:
                entra = min(neto, bess_kw, (kwh - soc) / ef)
                soc += entra * ef
                recorte = neto - entra
            else:
                sale = min(-neto, bess_kw, (soc - piso) * ef)
                soc -= sale / ef
                falta = -neto - sale
                t["descarga"] += sale / ef
            t["demanda"] += carga
            t["aplazado"] += pausa
            t["fv"] += sol
            t["recorte"] += recorte
            t["planta"] += planta
            t["horas"] += encendida
            t["sin_servir"] += falta
            if traza is not None:
                traza.append((sol, carga, planta, soc))
    anos = len(dias) / 365
    r = {k: v / anos for k, v in t.items()}
    r["arranques"] = arranques / anos
    r["fraccion_solar"] = 1 - (r["planta"] + r["aplazado"]) / (r["demanda"] + r["aplazado"])
    r["litros"] = r["planta"] * g["litros_por_kwh"]
    r["ciclos_ano"] = r["descarga"] / kwh
    return r


def arreglo(p: dict, n_min: int) -> tuple[int, int]:
    """(strings, módulos por string) iguales con al menos n_min módulos."""
    strings = math.ceil(n_min / p["fv"]["modulos_max_por_string"])
    return strings, math.ceil(n_min / strings)


def limites_inversor(p: dict, modulo: dict, inversor: dict) -> tuple[int, int]:
    """(máximo de módulos por string, máximo de strings por inversor) según tensión y corriente."""
    m, i = modulo["electrico"], inversor["electrico"]
    voc_frio = m["voc_v"] * (1 + m["coef_temp_voc_pct_c"] / 100 * (p["fv"]["temperatura_min_c"] - 25))
    serie = int(min(i["tension_max_dc_v"], i["rango_mppt"]["max_v"]) / voc_frio)
    por_mppt = min(
        i["entradas_por_mppt"],
        int(i["corriente_max_por_mppt_a"] / m["imp_a"]),
        int(i["corriente_cc_max_por_mppt_a"] / m["isc_a"]),
    )
    if por_mppt < 1 or m["imp_a"] > i["corriente_max_por_entrada_a"]:
        raise ValueError("la corriente del módulo supera la entrada del inversor")
    return serie, por_mppt * i["numero_mppt"]


def plantas_kw(p: dict, usos: dict[str, list[float]], margen: float = 1.0) -> list[float]:
    """Plantas comerciales, de menor a mayor, que cubren el pico sin cargar vehículos y la media."""
    ve, g = p["ve"], p["planta"]
    pico = (p["cuarto_frio"]["potencia_max_kw"] + usos["auxiliares"][0]
            + ve["cantidad"] * ve["potencia_kw"] / ve["eficiencia_cargador"])
    media = sum(sum(v) for k, v in usos.items() if k != "traccion" or not ve["pausar_con_planta"])
    media /= 24 * g["carga_operacion"]
    return [x for x in g["potencias_kw"] if x >= margen * max(pico, media)]


def dimensionar(p: dict, cliente: dict) -> list[dict]:
    modulo, bess = componente("modulos", p["fv"]["modulo"]), componente("baterias", p["bateria"]["equipo"])
    wp = modulo["electrico"]["potencia_stc_w"]
    ef = math.sqrt(bess["electrico"]["eficiencia_sistema_pct"] / 100)
    dias, kwh = dias_solares(p), bess["electrico"]["energia_nominal_kwh"]
    env = [d * p["fv"]["factor_ano_10"] for d in dias]
    soh, wmax = p["bateria"]["soh_ano_10"], bess["electrico"]["potencia_nominal_ac_w"] / 1000
    meta, exceso_max = p["criterio"]["fraccion_solar_min"], p["criterio"]["produccion_demanda_max"]
    margen = p["criterio"]["sobredimensionamiento"]
    inversor = componente("inversores", p["fv"]["inversor"])
    serie_max, strings_inv = limites_inversor(p, modulo, inversor)
    if p["fv"]["modulos_max_por_string"] > serie_max:
        raise ValueError(f"el inversor admite máximo {serie_max} módulos por string")
    inv_kw = inversor["electrico"]["potencia_nominal_ac_w"] / 1000
    relacion = bess["electrico"]["off_grid"].get("relacion_max_fv_bess", math.inf)
    dod = min(bess["electrico"]["profundidad_descarga_pct"] / 100, 1 - p["bateria"]["soc_min"])
    salida = []
    for nombre, esc in p["escenarios"].items():
        elegido = None
        for gab in range(1, 21):
            usos = perfil(p, esc, cliente["cuarto_frio_kwh_mes"] / DIAS_MES, gab)
            demanda = [sum(x) for x in zip(*usos.values())]
            pausable = usos["traccion"] if p["ve"]["pausar_con_planta"] else None
            dia, plantas = sum(demanda), plantas_kw(p, usos, margen)
            sol_dia = p["fv"]["yield_kwh_kwp_ano"] / 365 * wp / 1000
            n_min = int(meta * dia / (sum(env) / len(env)) / wp * 1000)
            for n in range(max(8, n_min), int(exceso_max * dia / sol_dia) + 1):
                strings, serie = arreglo(p, n)
                if strings * serie != n:
                    continue
                final = arreglo(p, math.ceil(round(n * margen, 6)))
                if math.ceil(final[0] / strings_inv) * inv_kw > relacion * wmax * gab:
                    continue
                # Si el sol alcanza pero queda demanda sin servir, falta planta, no batería.
                # Se revisa el arreglo mínimo (criterio solar) y el final, ya sobredimensionado.
                def operar(m: int, planta: float) -> dict:
                    return simular(p, demanda, env, m * wp / 1000, kwh * soh * gab, ef, planta,
                                   bess_kw=wmax * gab, pausable=pausable)

                for planta in plantas:
                    minimo = operar(n, planta)
                    cumple = minimo["fraccion_solar"] >= meta
                    servida = cumple and minimo["sin_servir"] < 1e-6 and (
                        operar(final[0] * final[1], planta)["sin_servir"] < 1e-6
                    )
                    if servida or not cumple:
                        break
                if servida:
                    elegido = final
                    break
            if elegido:
                break
        if elegido is None:
            raise ValueError(f"{cliente['id']} {nombre}: no se alcanza el criterio")
        strings, serie = elegido
        n = strings * serie
        kwp = n * wp / 1000
        area = n * modulo["dimensiones"]["ancho_mm"] * modulo["dimensiones"]["alto_mm"] / 1e6
        salida.append({
            "cliente": cliente["id"], "escenario": nombre, "usos_kw": usos,
            "demanda_kwh_dia": dia, "fraccion_6_18": sum(demanda[6:18]) / dia,
            "modulos": n, "strings": strings, "modulos_por_string": serie, "kwp": kwp,
            "area_modulos_m2": area, "inversores": math.ceil(strings / strings_inv), "gabinetes": gab, "planta_kw": planta,
            "autonomia_h_ano_10": kwh * gab * soh * dod * ef / dia * 24,
            "ano_1": simular(p, demanda, dias, kwp, kwh * gab, ef, planta, bess_kw=wmax * gab,
                             pausable=pausable),
            "ano_10": simular(p, demanda, env, kwp, kwh * soh * gab, ef, planta, bess_kw=wmax * gab,
                             pausable=pausable),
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
    print("cliente    escenario  kWh/día  módulos    kWp  gab.  planta  aut.  solar10  h/año  L/año")
    for r in casos:
        y = r["ano_10"]
        print(f"{r['cliente']:10} {r['escenario']:9} {r['demanda_kwh_dia']:7.1f} {r['modulos']:7} "
              f"{r['kwp']:7.1f} {r['gabinetes']:4} {r['planta_kw']:5} kW {r['autonomia_h_ano_10']:4.1f} h "
              f"{y['fraccion_solar']:7.1%} {y['horas']:6.0f} {y['litros']:6.0f}")
    if o.salida:
        o.salida.write_text(json.dumps(casos, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
