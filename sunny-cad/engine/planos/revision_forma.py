"""Revisión de forma de las láminas: textos sobrepuestos, textos que no caben en su celda y
objetos del dibujo fuera del marco o encima del cajetín.

Los textos se miden como los dibuja matplotlib en el PDF (lamina.a_pdf con REVISAR_FORMA activo),
así la revisión ve lo mismo que el plano. Uso:

    python -m engine.planos.revision_forma            # revisa todos los planos de las casas
"""

from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

TOL_SOBRE = 0.25  # mm de traslape tolerado entre textos (interlineado ajustado)
TOL_CELDA = 0.35  # mm que un texto puede salirse de su celda
TOL_MARCO = 0.3  # mm que un objeto puede tocar el cajetín o el marco


def _rect_alineado(p: dict[str, Any]) -> tuple[float, float, float, float] | None:
    pts = p.get("pts") or []
    if p.get("t") != "polilinea" or not p.get("cerrada") or len(pts) != 4:
        return None
    xs = sorted({round(x, 3) for x, _ in pts})
    ys = sorted({round(y, 3) for _, y in pts})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return xs[0], ys[0], xs[1], ys[1]


def _corto(s: str, n: int = 38) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _geom(p: dict[str, Any], caja=None):
    if p["t"] == "texto":
        return box(*caja) if caja else None
    if p["t"] == "polilinea":
        pts = p["pts"]
        if len(pts) < 2:
            return None
        if p.get("cerrada") and len(pts) >= 3:
            return Polygon(pts).exterior
        return LineString(pts)
    if p["t"] == "circulo":
        return Point(p["c"]).buffer(p["r"]).exterior
    if p["t"] == "imagen":
        return box(p["x"], p["y"], p["x"] + p["w"], p["y"] + p["h"])
    return None


def revisar_lamina(lam, textos: list[tuple[dict, tuple]]) -> list[str]:
    """textos: [(primitiva de texto, (x0, y0, x1, y1) medido en mm)]."""
    w, h = lam.tamano
    out: list[str] = list(getattr(lam, "avisos_forma", []))
    textos = [(p, c) for p, c in textos if str(p["s"]).strip()]

    # 1. Textos sobrepuestos ---------------------------------------------------------------------
    cajas = [box(*c) for _p, c in textos]
    arbol = STRtree(cajas)
    vistos = set()
    for i, (p, c) in enumerate(textos):
        for j in arbol.query(cajas[i]):
            j = int(j)
            if j <= i or (i, j) in vistos:
                continue
            q, d = textos[j]
            ix = min(c[2], d[2]) - max(c[0], d[0])
            iy = min(c[3], d[3]) - max(c[1], d[1])
            if ix > TOL_SOBRE and iy > TOL_SOBRE:
                if p["s"] == q["s"] and math.dist(p["p"], q["p"]) < 0.5:
                    continue  # mismo texto repetido en el mismo punto
                vistos.add((i, j))
                out.append(
                    f"textos sobrepuestos '{_corto(p['s'])}' / '{_corto(q['s'])}' "
                    f"en ({c[0]:.0f}, {c[1]:.0f}) mm"
                )

    # 2. Textos que no caben en su celda (el rectángulo más pequeño que contiene su centro) ----
    rects = [r for pr in lam.primitivas if pr.get("capa") not in ("DC", "AC", "CUBIERTA")
             and (r := _rect_alineado(pr))]  # fmt: skip
    rects = [r for r in rects if (r[2] - r[0]) * (r[3] - r[1]) < 0.25 * w * h]
    circulos = [(pr["c"], pr["r"]) for pr in lam.primitivas if pr["t"] == "circulo"]
    for p, c in textos:
        if p.get("rot"):
            continue
        sim = next(((cc, r) for cc, r in circulos if math.dist(cc, p["p"]) < 0.3), None)
        if sim:  # símbolo dentro de un círculo (bajante, globo de tramo): debe caber en él
            if c[2] - c[0] > 2 * sim[1] + 0.3:
                out.append(f"texto no cabe en su círculo '{_corto(p['s'])}' "
                           f"en ({c[0]:.0f}, {c[1]:.0f}) mm")  # fmt: skip
            continue
        cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
        dentro = [r for r in rects if r[0] <= cx <= r[2] and r[1] <= cy <= r[3]]
        if not dentro:
            continue
        r = min(dentro, key=lambda r_: (r_[2] - r_[0]) * (r_[3] - r_[1]))
        sale = max(r[0] - c[0], c[2] - r[2], r[1] - c[1], c[3] - r[3])
        if sale > TOL_CELDA:
            out.append(
                f"texto no cabe en su recuadro ({sale:.1f} mm) '{_corto(p['s'])}' "
                f"en ({c[0]:.0f}, {c[1]:.0f}) mm"
            )

    # 3. Objetos del dibujo fuera del marco o sobre el cajetín ---------------------------------
    marcos = []
    zonas = []
    for pr in lam.primitivas:
        if not pr.get("cajetin"):
            continue
        r = _rect_alineado(pr)
        if not r:
            continue
        if (r[2] - r[0]) * (r[3] - r[1]) > 0.5 * w * h:
            marcos.append(r)
        else:
            zonas.append(box(*r))
    if not marcos:
        return out
    interior = box(*min(marcos, key=lambda r_: (r_[2] - r_[0]) * (r_[3] - r_[1])))
    franja = [pr for pr in lam.primitivas if pr.get("cajetin") and pr["t"] == "polilinea"
              and pr.get("capa") == "MARCO" and len(pr["pts"]) == 2]  # fmt: skip
    for pr in franja:  # línea superior de la franja inferior del cajetín
        (xa, ya), (xb, yb) = pr["pts"]
        if abs(ya - yb) < 0.01 and ya < h / 2:
            zonas.append(box(min(xa, xb), interior.bounds[1], max(xa, xb), ya))
    zona = unary_union(zonas).buffer(-TOL_MARCO) if zonas else None
    dentro_marco = interior.buffer(TOL_MARCO)
    medida = {id(p): c for p, c in textos}
    for pr in lam.primitivas:
        if pr.get("cajetin"):
            continue
        g = _geom(pr, medida.get(id(pr)))
        if g is None or g.is_empty:
            continue
        nombre = (f"texto '{_corto(pr['s'])}'" if pr["t"] == "texto"
                  else f"{pr['t']} ({pr.get('capa', '')})")  # fmt: skip
        x0, y0, _x1, _y1 = g.bounds
        if not dentro_marco.contains(g):
            out.append(f"{nombre} se sale del marco en ({x0:.0f}, {y0:.0f}) mm")
        elif zona is not None and g.intersects(zona):
            out.append(f"{nombre} se monta sobre el cajetín en ({x0:.0f}, {y0:.0f}) mm")
    return out


# ------------------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    import argparse
    import sys
    from pathlib import Path

    from engine.planos import lamina

    p = argparse.ArgumentParser(prog="python -m engine.planos.revision_forma")
    p.add_argument(
        "--excel",
        type=Path,
        default=Path("simulaciones/pvsyst/privado/Seguimiento_entregables.xlsx"),
    )
    p.add_argument("--fecha", default="2026-12-01")
    p.add_argument("--solo", help="filtra por nombre de módulo (p. ej. primavera)")
    args = p.parse_args(argv)  # fmt: skip
    x, f = str(args.excel), ["--fecha", args.fecha]
    trabajos = [
        *[("casas_primavera", [x, "--casa", c, *f])
          for c in ("434", "54", "75", "389", "413", "d381", "81", "405", "423", "31")],
        *[("casas_pradoverde", [x, "--casa", c, *f]) for c in ("110", "174", "137")],
        *[("casas_doral", [x, "--casa", c, *f])
          for c in ("D9", "H27", "H5", "I10", "I11", "I16", "L37", "H28", "C32")],
        ("casas_pance", [x, "--casa", "16", *f]),
        *[("casas_porton", [x, "--casa", c, *f]) for c in ("28", "25")],
        *[("casas_paraiso", [x, "--casa", c, *f]) for c in ("19", "20")],
        ("casas_alameda", [x, "--casa", "21", *f]),
        ("casas_morada", [x, "--casa", "31", *f]),
        ("casas_poblado", f),  # también genera su unifilar
        *[("casas_quintas", ["--casa", c, *f]) for c in ("77", "78")],  # no están en el Excel
        ("casas_riomar", f),
        ("casas_natura", f),
        ("casas_doral_h6", f),
        ("casas_riverita", f),  # tampoco está en el Excel
        *[("unifilar_casas", [x, "--proyecto", pr, *f])
          for pr in ("Primavera", "Prado verde", "DORAL", "PANCE CAMPESTRE",
                     "Porton de la rivera", "PARAISO DE CIUDAD JARDIN 2",
                     "ROSALES DEL CASTILLO", "ALAMEDA DE CA", "PARAISO DE LA MORADA")],
    ]  # fmt: skip
    import importlib

    lamina.REVISAR_FORMA["activo"] = True
    total = 0
    for mod, a in trabajos:
        if args.solo and args.solo.lower() not in mod:
            continue
        lamina.REVISAR_FORMA["problemas"] = []
        m = importlib.import_module(f"engine.planos.{mod}")
        try:
            m.main(a)
        except SystemExit:
            pass
        for t in lamina.REVISAR_FORMA["problemas"]:
            print(t)
        total += len(lamina.REVISAR_FORMA["problemas"])
    print(f"Total de problemas de forma: {total}", file=sys.stderr)
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
