"""Valida la biblioteca off-grid: python off-grid/validar.py (sin dependencias).

Detecta errores de transcripción con datos de la propia ficha. Los módulos usan el esquema 1.1.0
de sunny-cad, así que pueden copiarse a su biblioteca sin cambios.
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def errores_modulo(c: dict) -> list[str]:
    e, d, err = c["electrico"], c["dimensiones"], []
    if not (e["vmp_v"] < e["voc_v"] and e["imp_a"] < e["isc_a"]):
        err.append("Vmp/Imp deben ser menores que Voc/Isc")
    if abs(e["vmp_v"] * e["imp_a"] - e["potencia_stc_w"]) > 0.01 * e["potencia_stc_w"]:
        err.append("Vmp × Imp no coincide con Pmax")
    eficiencia = e["potencia_stc_w"] / (d["ancho_mm"] * d["alto_mm"] / 1e6) / 10
    if abs(eficiencia - e["eficiencia_pct"]) > 0.15:
        err.append(f"eficiencia calculada {eficiencia:.2f} % distinta de {e['eficiencia_pct']} %")
    return err


def errores_bess(c: dict) -> list[str]:
    e, err = c["electrico"], []
    for campo in ("rango_tension_dc", "rango_tension_ac"):
        r = e.get(campo)
        if r and r["min_v"] >= r["max_v"]:
            err.append(f"{campo}: mínimo mayor que máximo")
    r = e.get("rango_tension_ac")
    if r and not all(r["min_v"] <= v <= r["max_v"] for v in e["tensiones_nominales_ac_v"]):
        err.append("tensión nominal AC fuera de rango")
    if e["off_grid"]["soportado"] is None and not c["informacion_faltante"]:
        err.append("off_grid sin confirmar y sin informacion_faltante")
    return err


def errores_inversor(c: dict) -> list[str]:
    e, err = c["electrico"], []
    if not e["rango_mppt"]["min_v"] < e["rango_mppt"]["max_v"] <= e["tension_max_dc_v"]:
        err.append("rango MPPT incoherente con la tensión máxima DC")
    if e["corriente_max_por_mppt_a"] > e["corriente_cc_max_por_mppt_a"]:
        err.append("corriente por MPPT mayor que la de cortocircuito")
    return err


REVISORES = {"modulo": errores_modulo, "inversor": errores_inversor}


def main() -> int:
    total, fallas = 0, 0
    for ruta in sorted((RAIZ / "biblioteca").glob("*/*.json")):
        c = json.loads(ruta.read_text(encoding="utf-8"))
        err = REVISORES.get(c["tipo"], errores_bess)(c)
        if c["id"] != ruta.stem:
            err.append("el id no coincide con el nombre del archivo")
        archivo = c["fuente"].get("archivo")
        if archivo and not (RAIZ / archivo).is_file():
            err.append(f"no existe {archivo}")
        total, fallas = total + 1, fallas + bool(err)
        print(("ERROR " if err else "ok    ") + c["id"], *err, sep="\n      " if err else "")
    print(f"{total} componentes, {fallas} con errores")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
