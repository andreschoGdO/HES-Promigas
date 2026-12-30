"""Render realista de una casa del Condominio Doral con Blender, desde la escena de los planos.

    python -m engine.planos.casas_doral_h6 --escena escena.json
    <python con bpy> engine/modelo3d/render_doral.py escena_exterior.json <salida> [ancho muestras]
    <python con bpy> engine/modelo3d/render_doral.py escena_interior.json <salida> [ancho muestras]

Exterior en metros: x al este, y al norte, z = 0 en el piso del patio. Losa, módulos, equipos y
rutas son los de los planos; acabados, ventanas de la vía, vecinos y jardín son ambientación.
"""

import math
import random

import bpy
from blender_base import (
    ALU,
    AMAR,
    BLANCO,
    GALV,
    GRIS,
    MADERA,
    NEGRO,
    PANEL,
    RAL,
    VERDE,
    E,
    barra,
    bruma,
    caja,
    con_ruido,
    esc,
    iluminar,
    malla,
    material,
    mm,
    renderizar,
    tubo,
)

MURO = con_ruido(material("muro", (0.62, 0.57, 0.47), 0.9), (0.58, 0.53, 0.44),
                 (0.66, 0.61, 0.52), 1.2, 0.35, 45)  # fmt: skip
CANAL = material("canaleta", (0.62, 0.66, 0.72), 0.4)


def interior():
    """Muro de la cocina y el comedor: x = u, el observador en -y."""
    lg, h = E["largo"] / 1000, E["alto"] / 1000
    muro = con_ruido(material("m_int", (0.72, 0.7, 0.66), 0.9), (0.7, 0.68, 0.64),
                     (0.74, 0.72, 0.68), 1.0, 0.1, 40)  # fmt: skip
    piso = con_ruido(material("p_int", (0.5, 0.47, 0.42), 0.25), (0.47, 0.44, 0.39),
                     (0.55, 0.52, 0.47), 0.8)  # fmt: skip
    mats = {"mueble": material("mueble", (0.66, 0.64, 0.6), 0.4),
            "meson": material("meson", (0.03, 0.03, 0.032), 0.18), "madera": MADERA,
            "aire": BLANCO}  # fmt: skip
    caja("piso", -1.5, lg + 1.5, -7, 0.1, -0.1, 0, piso)
    caja("muro", -0.15, lg + 0.15, 0, 0.15, 0, h, muro)
    caja("muro_o", -0.15, 0, -7, 0, 0, h, muro)
    caja("muro_e", lg, lg + 0.15, -7, 0, 0, h, muro)
    caja("techo", -0.15, lg + 0.15, -7, 0.15, h, h + 0.1, BLANCO)
    caja("guarda", 0, 4.0, -0.012, 0, 0, 0.09, BLANCO, bisel=0.003)
    caja("salpicadero", 4.4, lg, -0.01, 0, 0.92, 1.55, material("azul", (0.5, 0.55, 0.56), 0.2))
    for u0, u1, f, z0, z1, m in E["muebles"]:
        u0, u1, f, z0, z1 = mm((u0, u1, f, z0, z1))
        caja(m, u0, u1, -f, 0, z0, z1, mats[m], bisel=0.006)
        if m in ("mueble", "madera") and u1 - u0 > 1:  # puertas
            n = round((u1 - u0) / 0.55)
            for k in range(1, n):
                x = u0 + k * (u1 - u0) / n
                caja("junta", x - 0.002, x + 0.002, -f - 0.001, -f, z0 + 0.03, z1 - 0.03, GRIS)
            for k in range(n):
                x = u0 + (k + 0.5) * (u1 - u0) / n
                z = z1 - 0.12 if m == "mueble" else z0 + 0.1
                caja("tirador", x - 0.07, x + 0.07, -f - 0.02, -f - 0.008, z, z + 0.012, GALV)
        if m == "aire":
            caja("rejilla", u0 + 0.05, u1 - 0.05, -f - 0.002, -f, z0 + 0.03, z0 + 0.075, GRIS)
    c = [mm(q) for q in E["canaleta"]]
    for i, ((ua, za), (ub, zb)) in enumerate(zip(c[:-1], c[1:], strict=True)):
        p = 0.05 + 0.001 * i
        caja("canaleta", min(ua, ub) - 0.05, max(ua, ub) + 0.05, -p, 0, min(za, zb) - 0.05,
             max(za, zb) + 0.05, CANAL, bisel=0.004)  # fmt: skip
    u, z = c[-1]  # tablero existente (P.C.)
    caja("pc", u - 0.23, u + 0.23, -0.07, 0, z - 0.65, z, BLANCO, bisel=0.006)
    caja("pc_t", u - 0.2, u + 0.2, -0.078, -0.07, z - 0.62, z - 0.03, RAL, bisel=0.004)
    caja("pc_c", u + 0.15, u + 0.165, -0.088, -0.078, z - 0.36, z - 0.3, NEGRO, bisel=0.002)
    # comedor: mesa y sillas a un lado para no tapar el recorrido
    caja("mesa", 1.5, 3.1, -2.6, -1.7, 0.72, 0.76, MADERA, bisel=0.008)
    for x in (1.6, 3.0):
        for y in (-2.5, -1.8):
            caja("pata", x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0, 0.72, MADERA)
    for x in (1.95, 2.65):
        caja("asiento", x - 0.21, x + 0.21, -1.62, -1.2, 0.43, 0.47, MADERA, bisel=0.01)
        caja("espaldar", x - 0.21, x + 0.21, -1.22, -1.18, 0.47, 0.88, MADERA, bisel=0.01)
        for a in (x - 0.18, x + 0.18):
            for b in (-1.59, -1.23):
                caja("pata_s", a - 0.018, a + 0.018, b - 0.018, b + 0.018, 0, 0.43, MADERA)
    for x in (1.8, 5.0):
        la = bpy.data.lights.new("luz", "AREA")
        la.energy, la.size, la.color = 75, 2.2, (1.0, 0.95, 0.88)
        ob = bpy.data.objects.new("luz", la)
        ob.location = (x, -3.2, h - 0.05)
        esc.collection.objects.link(ob)


def modulo(q):
    x0, x1, y0, y1, z0, z1, e = (q[k] / 1000 for k in ("x0", "x1", "y0", "y1", "z0", "z1", "e"))
    a = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1)]
    t = [(x, y, z + e) for x, y, z in a]
    malla("marco", a + t, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6),
                           (3, 0, 4, 7)], [ALU], bisel=0.002)  # fmt: skip
    f, s = 0.011, (z1 - z0) / (y1 - y0)

    def cara(dz):
        return [(x, y, z0 + (y - y0) * s + dz) for x, y in (
            (x0 + f, y0 + f), (x1 - f, y0 + f), (x1 - f, y1 - f), (x0 + f, y1 - f))]  # fmt: skip

    malla("vidrio_m", cara(e + 0.0012), [(0, 1, 2, 3)], [PANEL],
          uvs=[[(0, 0), (1, 0), (1, 1), (0, 1)]])  # fmt: skip
    malla("reverso", cara(-0.0012), [(3, 2, 1, 0)], [BLANCO])


def condensadora(x0, y0, x1, y1, z):
    caja("cond", x0, x1, y0, y1, z + 0.06, z + 0.62, BLANCO, bisel=0.02)
    for a in (0.15, 0.85):
        if x1 - x0 > y1 - y0:
            xx = x0 + a * (x1 - x0)
            caja("taco", xx - 0.05, xx + 0.05, y0, y1, z, z + 0.06, NEGRO)
        else:
            yy = y0 + a * (y1 - y0)
            caja("taco", x0, x1, yy - 0.05, yy + 0.05, z, z + 0.06, NEGRO)
    largo_x = x1 - x0 > y1 - y0
    for sgn in (-1, 1):  # rejilla del ventilador en las dos caras largas
        for r, mat, dd in ((0.23, GRIS, 0.004), (0.215, NEGRO, 0.006), (0.06, GRIS, 0.012)):
            if largo_x:
                loc = (x0 + 0.42 * (x1 - x0), (y0 if sgn < 0 else y1) + sgn * dd, z + 0.34)
                rot = (math.pi / 2, 0, 0)
            else:
                loc = ((x0 if sgn < 0 else x1) + sgn * dd, y0 + 0.42 * (y1 - y0), z + 0.34)
                rot = (0, math.pi / 2, 0)
            bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=0.01, vertices=48, location=loc,
                                                rotation=rot)  # fmt: skip
            bpy.context.object.data.materials.append(mat)


def casa():
    xl, yl, xt, yr, zl = mm(E["losa"])
    hp, ep = mm(E["pretil"])
    losa = con_ruido(material("losa", (0.42, 0.42, 0.4), 0.85), (0.36, 0.36, 0.345),
                     (0.48, 0.475, 0.455), 0.9, 0.25, 30)  # fmt: skip
    vent = material("ventana", (0.05, 0.075, 0.09), 0.08)
    caja("oeste", 0, xl, 0, yl, -0.2, zl, MURO, losa)
    caja("este", xl, xt, 0, yr, -0.2, zl - 0.0005, MURO, losa)
    zt = zl + hp
    pretiles = ((0, xt, 0, ep), (0, ep, ep, yl), (ep, xl, yl - ep, yl), (xl - ep, xl, yr, yl - ep),
                (xl - ep, xt, yr - ep, yr), (xt - ep, xt, ep, yr - ep))  # fmt: skip
    for i, (a, b, c, d) in enumerate(pretiles):
        caja("pretil", a, b, c, d, zl, zt, MURO)
        v = 0.02 + 0.0007 * i  # sin caras coincidentes en las esquinas (salen manchas negras)
        caja("remate", a - v, b + v, c - v, d + v, zt, zt + 0.01 + v, BLANCO)
    c0, c1, pc = mm(E["columna"])
    caja("columna", c0, c1, yr, yr + pc, 0, zt - 0.001, BLANCO, bisel=0.005)
    for x0, x1, z0, z1 in ((0.7, 2.5, 3.6, 5.0), (3.9, 6.2, 3.6, 5.0), (3.9, 6.2, 0.9, 2.3)):
        caja("v_marco", x0 - 0.05, x1 + 0.05, -0.02, 0, z0 - 0.05, z1 + 0.05, BLANCO)
        caja("v_vidrio", x0, x1, -0.03, -0.02, z0, z1, vent)
        xm = (x0 + x1) / 2
        caja("v_junta", xm - 0.02, xm + 0.02, -0.04, -0.03, z0, z1, BLANCO)
    caja("puerta", 1.0, 2.0, -0.03, 0, 0, 2.2, MADERA, bisel=0.004)
    # claraboya, aires, caja y extractor
    x0, y0, x1, y1 = mm(E["lamina"])
    caja("clara_b", x0, x1, y0, y1, zl, zl + 0.18, MURO, bisel=0.01)
    caja("clara_v", x0 - 0.05, x1 + 0.05, y0 - 0.05, y1 + 0.05, zl + 0.2, zl + 0.215,
         material("traslucida", (0.55, 0.68, 0.72), 0.15))  # fmt: skip
    for k in range(1, 4):
        x = x0 + k * (x1 - x0) / 4
        caja("clara_p", x - 0.02, x + 0.02, y0 - 0.05, y1 + 0.05, zl + 0.18, zl + 0.23, ALU)
    for o in E["aires"]:
        condensadora(*mm(o), zl)
    x0, y0, x1, y1 = mm(E["caja"])
    caja("caja", x0, x1, y0, y1, zl, zl + 0.35, BLANCO, bisel=0.01)
    x, y, r = mm(E["extractor"])
    for rr, a, b, m in ((r * 0.6, 0, 0.3, GALV), (r, 0.3, 0.42, GALV), (r * 0.7, 0.42, 0.5, GALV)):
        bpy.ops.mesh.primitive_cylinder_add(radius=rr, depth=b - a, vertices=40,
                                            location=(x, y, zl + (a + b) / 2))  # fmt: skip
        bpy.context.object.data.materials.append(m)


def estructura():
    zl = E["losa"][4] / 1000
    zb = zl + E["z_bloque"] / 1000
    conc = con_ruido(material("concreto", (0.5, 0.5, 0.48), 0.8), (0.42, 0.41, 0.39),
                     (0.54, 0.53, 0.51), 3, 0.2)  # fmt: skip
    for q in E["modulos"]:
        modulo(q)
    for f in E["soportes"]:
        ys, zs, xs = mm(f["y"]), mm(f["z"]), mm(f["x"])
        for y, z in zip(ys, zs, strict=True):
            for a, b in f["tramos"]:
                barra("riel", (a / 1000, y, z), (b / 1000, y, z), 0.04, 0.04, ALU, 0.003)
            for x in xs:
                caja("bloque", x - 0.11, x + 0.11, y - 0.2, y + 0.2, zl, zb, conc, bisel=0.01)
                caja("pata", x - 0.02, x + 0.02, y - 0.02, y + 0.02, zb, z - 0.04, ALU)
                caja("platina", x - 0.05, x + 0.05, y - 0.05, y + 0.05, zb, zb + 0.006, GALV)
        for x in xs:
            barra("diagonal", (x + 0.025, ys[0], zb + 0.05), (x + 0.025, ys[1], zs[1] - 0.06),
                  0.006, 0.035, ALU, 0)  # fmt: skip
            barra("base", (x, ys[0], zb + 0.03), (x, ys[1], zb + 0.03), 0.03, 0.03, ALU, 0)


def equipos():
    """El frente mira a +y; la pared está en yr."""
    yr = E["losa"][3] / 1000
    x0, x1, _y0, y1, z0, z1 = mm(E["inversor"])
    xc = (x0 + x1) / 2
    caja("inv_s", x0 + 0.05, x1 - 0.05, yr, yr + 0.06, z0 + 0.05, z1 - 0.05, GALV)
    caja("inversor", x0, x1, yr + 0.05, y1, z0, z1, BLANCO, bisel=0.018)
    caja("inv_b", x0 + 0.02, x1 - 0.02, yr + 0.06, y1 - 0.02, z0 - 0.012, z0 + 0.01, GRIS)
    caja("inv_m", xc - 0.13, xc + 0.13, y1, y1 + 0.004, z0 + 0.36, z0 + 0.53, NEGRO, bisel=0.002)
    caja("inv_p", xc - 0.07, xc + 0.07, y1 + 0.004, y1 + 0.006, z0 + 0.41, z0 + 0.5,
         material("lcd", (0.05, 0.2, 0.28), 0.2))  # fmt: skip
    for k in range(4):
        a = xc - 0.075 + k * 0.045
        caja("inv_l", a, a + 0.014, y1 + 0.004, y1 + 0.007, z0 + 0.38, z0 + 0.39, VERDE)
    x0, x1, y0, y1, z0, z1 = mm(E["baterias"])
    caja("bat_base", x0 + 0.02, x1 - 0.02, y0 + 0.02, y1 - 0.02, 0, 0.1, NEGRO)
    for k in range(4):
        a = 0.1 + k * 0.22
        caja(f"bat{k}", x0, x1, y0, y1, a + 0.002, a + 0.218, BLANCO, bisel=0.012)
    caja("bms", x0, x1, y0, y1, 0.982, z1, GRIS, bisel=0.012)
    caja("bms_l", x0 + 0.08, x0 + 0.2, y1, y1 + 0.003, 1.032, 1.038, VERDE)
    x0, x1, _y0, y1, z0, z1 = mm(E["tablero"])
    caja("tablero", x0, x1, yr, y1 - 0.02, z0, z1, RAL, bisel=0.006)
    caja("tab_p", x0 + 0.004, x1 - 0.004, y1 - 0.018, y1, z0 + 0.004, z1 - 0.004, RAL, bisel=0.006)
    zc = (z0 + z1) / 2
    caja("tab_c", x0 + 0.03, x0 + 0.05, y1, y1 + 0.014, zc - 0.05, zc + 0.05, NEGRO, bisel=0.004)
    xc, zc = (x0 + x1) / 2, z1 - 0.2
    malla("riesgo", [(xc + 0.06, y1 + 0.002, zc - 0.05), (xc - 0.06, y1 + 0.002, zc - 0.05),
                     (xc, y1 + 0.002, zc + 0.054)], [(0, 1, 2)], [AMAR])  # fmt: skip
    r = {k: [mm(q) for q in v] for k, v in E["rutas"].items()}
    q = r["dc"][0]
    caja("paso", q[0] - 0.05, q[0] + 0.05, q[1] - 0.05, q[1] + 0.05, q[2] - 0.05, q[2] + 0.05,
         RAL, bisel=0.005)  # fmt: skip
    tubo("dc", r["dc"], 0.0165, NEGRO)
    tubo("puente", r["puente"], 0.0165, NEGRO)
    tubo("ac", r["ac"], 0.03, GALV)
    p = r["ac"][1]
    caja("pase", p[0] - 0.08, p[0] + 0.08, yr, yr + 0.012, p[2] - 0.08, p[2] + 0.08, GALV)
    tubo("enlace", r["enlace"], 0.0245, NEGRO, 0.07)
    tubo("bat_c", r["bat"], 0.016, NEGRO, grapas=False)


def entorno():
    xl, yl, xt, yr, _z = mm(E["losa"])
    pasto = con_ruido(material("pasto", (0.09, 0.16, 0.04), 1), (0.06, 0.12, 0.025),
                      (0.13, 0.2, 0.06), 1.6, 0.8, 60)  # fmt: skip
    asfalto = con_ruido(material("asfalto", (0.1, 0.1, 0.105), 0.95), (0.08, 0.08, 0.085),
                        (0.13, 0.13, 0.135), 2.0, 0.4, 50)  # fmt: skip
    anden = con_ruido(material("anden", (0.42, 0.41, 0.38), 0.9), (0.37, 0.36, 0.33),
                      (0.47, 0.46, 0.43), 1.5, 0.2)  # fmt: skip
    caja("suelo", -900, 900, -900, 900, -1, -0.05, bruma(pasto))
    caja("piso_patio", xl, xt, yr, yl, -0.05, 0, anden, bisel=0.01)
    caja("via", -200, 200, -11.5, -5.5, -0.05, -0.03, asfalto)
    for y in (-5.5, -13.0):
        caja("anden", -200, 200, y, y + 1.5, -0.05, 0.02, anden)
    caja("entrada", 0.6, 2.4, -4, 0, -0.05, 0.01, anden)
    muro = bruma(material("vecino", (0.6, 0.56, 0.48), 0.9))
    techo = bruma(material("v_losa", (0.4, 0.4, 0.38), 0.9))
    vent = bruma(material("v_vent", (0.05, 0.07, 0.09), 0.2))
    for fila, y in enumerate((0.0, -26.0, 27.0, 54.0, -52.0, 81.0)):
        for k in range(-9, 10):
            x = k * 13.0
            if (fila == 0 and k == 0) or random.random() < 0.08:
                continue
            h = random.choice((5.8, 5.8, 6.1))
            caja("casa", x, x + 7, y, y + 7.2, -0.1, h, muro, techo)
            for c in ((x, x + 7, y, y + 0.15), (x, x + 7, y + 7.05, y + 7.2),
                      (x, x + 0.15, y + 0.15, y + 7.05),
                      (x + 6.85, x + 7, y + 0.15, y + 7.05)):  # fmt: skip
                caja("v_pretil", *c, h, h + 0.4, muro)
            for yy in (y - 0.02, y + 7.2):
                for xx in (x + 0.8, x + 4.0):
                    caja("v_v", xx, xx + 1.8, yy, yy + 0.02, 3.6, 4.9, vent)
    hojas = bruma(con_ruido(material("copa", (0.05, 0.1, 0.03), 0.9), (0.03, 0.07, 0.015),
                            (0.1, 0.16, 0.05), 0.9))  # fmt: skip
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1)
    copa = bpy.context.object
    for v in copa.data.vertices:
        v.co *= (1 + 0.22 * math.sin(7 * v.co.x + 3) * math.sin(6 * v.co.y)
                 + random.uniform(-0.05, 0.05))  # fmt: skip
    copa.data.materials.append(hojas)
    for pol in copa.data.polygons:
        pol.use_smooth = True
    copa.location.z = -200

    def arbol(x, y, s):
        o = bpy.data.objects.new("arbol", copa.data)
        o.location, o.scale = (x, y, s * 1.7), (s, s, s * 0.9)
        o.rotation_euler[2] = random.uniform(0, 6)
        esc.collection.objects.link(o)
        caja("tronco", x - 0.09, x + 0.09, y - 0.09, y + 0.09, -0.1, s * 1.2, MADERA)

    for k in range(-9, 10):  # entre casas y al fondo de los patios
        arbol(k * 13.0 - 3.0, 1.5 + random.uniform(-1, 3), random.uniform(1.0, 1.5))
        for y in (20.5, 46, -33, 74):
            arbol(k * 13.0 + random.uniform(0, 9), y + random.uniform(-2, 2),
                  random.uniform(1.2, 2.0))  # fmt: skip
    for _ in range(1500):  # arboleda lejana
        r, a = 125 + 500 * random.random(), random.uniform(0, 2 * math.pi)
        o = bpy.data.objects.new("lejano", copa.data)
        s = random.uniform(2.5, 5)
        o.location, o.scale = (r * math.cos(a), r * math.sin(a), s * 0.9), (s, s, s)
        esc.collection.objects.link(o)


if "muebles" in E:
    interior()
    iluminar(150.0, 50.0)
else:
    casa()
    estructura()
    equipos()
    entorno()
    iluminar(52.0, 46.0)  # sol del noreste (mitad de año): ilumina el muro del patio
renderizar()
