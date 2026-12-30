"""Piezas comunes de los renders realistas en Blender (bpy): materiales, geometría, luz y cámaras.

Se importa desde `render_<proyecto>.py`, que se ejecuta como
    <bpy> engine/modelo3d/render_<proyecto>.py escena.json <salida> [ancho muestras vistas]
Lee la escena que escribe el módulo de planos (medidas en mm; aquí se trabaja en metros).
"""

import json
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

E = json.loads(Path(sys.argv[1]).read_text())
OUT = Path(sys.argv[2])
ANCHO = int(sys.argv[3]) if len(sys.argv) > 3 else 1920
MUESTRAS = int(sys.argv[4]) if len(sys.argv) > 4 else 96
SOLO = sys.argv[5].split(",") if len(sys.argv) > 5 else None
OUT.mkdir(parents=True, exist_ok=True)
random.seed(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
esc = bpy.context.scene


# ----------------------------------------------------------------------------- materiales
def material(nombre, color, rug=0.6, metal=0.0, **k):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rug
    b.inputs["Metallic"].default_value = metal
    for c, v in k.items():
        b.inputs[c.replace("_", " ")].default_value = v
    return m


def con_ruido(m, c1, c2, escala, relieve=0.0, fino=60.0):
    """Mezcla dos colores con ruido (manchas) y un relieve fino."""
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    co = nt.nodes.new("ShaderNodeNewGeometry")
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = escala
    n.inputs["Detail"].default_value = 9
    n.inputs["Roughness"].default_value = 0.62
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = 0.32, 0.68
    r.color_ramp.elements[0].color = (*c1, 1)
    r.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(co.outputs["Position"], n.inputs["Vector"])
    nt.links.new(n.outputs["Fac"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    if relieve:
        f = nt.nodes.new("ShaderNodeTexNoise")
        f.inputs["Scale"].default_value = fino
        f.inputs["Detail"].default_value = 6
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = relieve
        bp.inputs["Distance"].default_value = 0.01
        nt.links.new(co.outputs["Position"], f.inputs["Vector"])
        nt.links.new(f.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def ladrillo(c1=(0.43, 0.235, 0.165), c2=(0.33, 0.175, 0.125), junta=(0.36, 0.26, 0.21),
             ancho=0.25, hilada=0.075, desfase=0.5):  # fmt: skip
    m = material("ladrillo", c1, 0.85)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeUVMap")
    t = nt.nodes.new("ShaderNodeTexBrick")
    for k, v in (("Scale", 1.0), ("Brick Width", ancho), ("Row Height", hilada),
                 ("Mortar Size", 0.006), ("Mortar Smooth", 0.2), ("Bias", -0.1)):  # fmt: skip
        t.inputs[k].default_value = v
    t.inputs["Color1"].default_value = (*c1, 1)
    t.inputs["Color2"].default_value = (*c2, 1)
    t.inputs["Mortar"].default_value = (*junta, 1)
    t.offset = desfase
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.5
    bp.inputs["Distance"].default_value = 0.006
    bp.invert = True
    nt.links.new(uv.outputs["UV"], t.inputs["Vector"])
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(t.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def panel():
    """Textura del módulo de media celda: 6 × 24 celdas, barras finas y franja central."""
    w, h = 567, 1139
    a = np.ones((h, w, 4), np.float32)
    a[..., :3] = (0.42, 0.45, 0.48)  # líneas claras entre celdas
    mx, my, franja = 8, 9, 10
    cw, ch = (w - 2 * mx) / 6, (h - 2 * my - franja) / 24
    for f in range(24):
        y0 = my + f * ch + (franja if f >= 12 else 0)
        for c in range(6):
            x0 = mx + c * cw
            tono = 0.9 + 0.2 * random.random()
            a[int(y0 + 1) : int(y0 + ch), int(x0 + 1) : int(x0 + cw), :3] = (
                np.array((0.006, 0.011, 0.028)) * tono
            )
            for k in range(1, 10):
                a[int(y0 + 1) : int(y0 + ch), int(x0 + k * cw / 10), :3] = (0.03, 0.04, 0.065)
    img = bpy.data.images.new("panel", w, h, float_buffer=True)
    img.colorspace_settings.name = "Linear Rec.709"
    img.pixels.foreach_set(a.ravel())
    m = material("panel", (0, 0, 0), 0.12)
    nt = m.node_tree
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    nt.links.new(t.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    b = nt.nodes["Principled BSDF"]
    b.inputs["Coat Weight"].default_value = 0.6
    b.inputs["Coat Roughness"].default_value = 0.04
    return m


ACERO = material("acero_pintado", (0.055, 0.06, 0.066), 0.38, 0.0, Coat_Weight=0.3)
ALU = material("aluminio", (0.72, 0.73, 0.75), 0.3, 1.0)
GALV = material("galvanizado", (0.55, 0.57, 0.6), 0.36, 0.9)
NEGRO = material("negro", (0.02, 0.02, 0.022), 0.45)
BLANCO = material("blanco", (0.78, 0.79, 0.8), 0.32, 0.0, Coat_Weight=0.25)
GRIS = material("gris", (0.3, 0.32, 0.34), 0.4)
RAL = material("tablero", (0.6, 0.61, 0.59), 0.45)
AMAR = material("amarillo", (0.85, 0.55, 0.02), 0.5)
VERDE = material("led", (0.05, 0.6, 0.15), 0.4, 0.0)
VERDE.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (0.1, 1, 0.3, 1)
VERDE.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 2.0
MADERA = con_ruido(material("madera", (0.3, 0.17, 0.09), 0.5), (0.22, 0.115, 0.055),
                   (0.36, 0.21, 0.115), 7, 0.1)  # fmt: skip
TELA = material("tela", (0.62, 0.59, 0.53), 0.95)
PANEL = panel()


# ----------------------------------------------------------------------------- geometría (m)
def malla(nombre, verts, caras, mats, idx=None, uvs=None, bisel=0.0):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([tuple(v) for v in verts], [], caras)
    for m in mats:
        me.materials.append(m)
    capa = me.uv_layers.new(name="UVMap")
    for i, pol in enumerate(me.polygons):
        pol.material_index = idx[i] if idx else 0
        for k, li in enumerate(pol.loop_indices):
            if uvs and uvs[i]:
                capa.data[li].uv = uvs[i][k]
            else:  # muros: distancia horizontal y altura, para el ladrillo
                v = me.vertices[me.loops[li].vertex_index].co
                n = pol.normal
                if abs(n.z) > 0.7:
                    capa.data[li].uv = (v.x, v.y)
                else:
                    capa.data[li].uv = (v.x * -n.y + v.y * n.x, v.z)
    ob = bpy.data.objects.new(nombre, me)
    esc.collection.objects.link(ob)
    if bisel:
        md = ob.modifiers.new("bisel", "BEVEL")
        md.width, md.segments = bisel, 3
        md.limit_method = "ANGLE"
    return ob


def prisma(nombre, planta, z0, z1, mat, tapa=None, bisel=0.0):
    n = len(planta)
    area = sum(planta[i][0] * planta[(i + 1) % n][1] - planta[(i + 1) % n][0] * planta[i][1]
               for i in range(n))  # fmt: skip
    pl = planta if area > 0 else planta[::-1]
    v = [(x, y, z0) for x, y in pl] + [(x, y, z1) for x, y in pl]
    caras = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    caras += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    t = tapa or mat
    return malla(nombre, v, caras, [mat, t], [1, 1] + [0] * n, bisel=bisel)


def caja(nombre, x0, x1, y0, y1, z0, z1, mat, tapa=None, bisel=0.0):
    return prisma(nombre, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mat, tapa, bisel)


def barra(nombre, a, b, an, al, mat, bisel=0.004):
    """Perfil rectangular cuyo tope une a con b (puntos en metros)."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    lat = Vector((0, 0, 1)).cross(d).normalized() * an / 2
    ab = Vector((0, 0, -al))
    v = [p + s * lat + k * ab for p in (a, b) for s, k in ((1, 0), (-1, 0), (-1, 1), (1, 1))]
    caras = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    ob = malla(nombre, v, caras, [mat], bisel=bisel)
    ob.data.validate()
    bm_fix(ob)
    return ob


def bm_fix(ob):
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def tubo(nombre, pts, r, mat, codo=0.09, grapas=True, lado=(-1, 0, 0)):
    """Tubería con codos redondeados y grapas a la superficie."""
    p = [Vector(q) for q in pts]
    s = [p[0]]
    for a, q, b in zip(p[:-2], p[1:-1], p[2:], strict=True):
        c = min(codo, (q - a).length / 2, (b - q).length / 2)
        i, j = q + (a - q).normalized() * c, q + (b - q).normalized() * c
        s += [(1 - t) ** 2 * i + 2 * t * (1 - t) * q + t * t * j for t in np.linspace(0, 1, 9)]
    s.append(p[-1])
    cu = bpy.data.curves.new(nombre, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", r, 6
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(s) - 1)
    for pt, q in zip(sp.points, s, strict=True):
        pt.co = (*q, 1)
    sp.use_smooth = True
    cu.materials.append(mat)
    ob = bpy.data.objects.new(nombre, cu)
    esc.collection.objects.link(ob)
    if grapas:
        for a, b in zip(p[:-1], p[1:], strict=True):
            lg = (b - a).length
            n = int(lg / 0.8)
            for k in range(n):
                q = a + (b - a) * (k + 1) / (n + 1)
                e = [r * 1.5] * 3
                eje = max(range(3), key=lambda i: abs((b - a)[i]))
                e[eje] = 0.012
                caja(f"{nombre}_g", q.x - e[0], q.x + e[0], q.y - e[1], q.y + e[1],
                     q.z - e[2], q.z + e[2], GRIS, bisel=0.002)  # fmt: skip


def mm(c):
    return [v / 1000 for v in c]


def bruma(m, dist=1500.0):
    """Mezcla el material con el color del horizonte según la distancia a la cámara."""
    nt = m.node_tree
    sal = nt.nodes["Material Output"]
    d = nt.nodes.new("ShaderNodeCameraData")
    f = nt.nodes.new("ShaderNodeMath")
    f.operation = "DIVIDE"
    f.inputs[1].default_value = -dist
    e = nt.nodes.new("ShaderNodeMath")
    e.operation = "EXPONENT"
    r = nt.nodes.new("ShaderNodeMath")
    r.operation = "SUBTRACT"
    r.inputs[0].default_value = 1.0
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.42, 0.52, 0.62, 1)
    mz = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(d.outputs["View Distance"], f.inputs[0])
    nt.links.new(f.outputs[0], e.inputs[0])
    nt.links.new(e.outputs[0], r.inputs[1])
    nt.links.new(r.outputs[0], mz.inputs["Fac"])
    nt.links.new(nt.nodes["Principled BSDF"].outputs[0], mz.inputs[1])
    nt.links.new(em.outputs[0], mz.inputs[2])
    nt.links.new(mz.outputs[0], sal.inputs["Surface"])
    return m


def iluminar(az_sol, alt_sol):
    """Cielo y sol; azimut del sol en grados desde el norte (E["az_x"] = azimut de +x)."""
    mundo = bpy.data.worlds.new("cielo")
    esc.world = mundo
    mundo.use_nodes = True
    nt = mundo.node_tree
    cielo = nt.nodes.new("ShaderNodeTexSky")
    cielo.sky_type = "NISHITA"
    rel = math.radians(E["az_x"] - az_sol)  # ángulo desde +x, antihorario
    cielo.sun_elevation = math.radians(alt_sol)
    cielo.sun_disc = False
    cielo.sun_rotation = math.pi / 2 - rel  # Nishita: 0 = +y, horario
    cielo.air_density, cielo.dust_density, cielo.ozone_density = 1.0, 0.6, 1.2
    nt.links.new(cielo.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    nt.nodes["Background"].inputs["Strength"].default_value = 0.17
    sol = bpy.data.lights.new("sol", "SUN")
    sol.energy, sol.angle, sol.color = 3.6, 0.0093, (1.0, 0.93, 0.83)
    os_ = bpy.data.objects.new("sol", sol)
    h = math.cos(math.radians(alt_sol))
    hacia = Vector((math.cos(rel) * h, math.sin(rel) * h, math.sin(math.radians(alt_sol))))
    os_.rotation_euler = hacia.to_track_quat("Z", "Y").to_euler()
    esc.collection.objects.link(os_)


def renderizar():
    # Las cámaras vienen de los planos: así las cotas de las láminas caen en su sitio
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.clip_end = 20000
    esc.collection.objects.link(cam)
    esc.camera = cam
    esc.render.engine = "CYCLES"
    esc.cycles.samples = MUESTRAS
    esc.cycles.use_denoising = True
    esc.cycles.adaptive_threshold = 0.04
    esc.cycles.max_bounces = 7
    esc.render.resolution_x, esc.render.resolution_y = ANCHO, int(ANCHO * 0.625)
    esc.view_settings.view_transform = "AgX"
    esc.view_settings.look = "AgX - Medium High Contrast"
    esc.view_settings.exposure = 0.25
    esc.render.image_settings.file_format = "JPEG"
    esc.render.image_settings.quality = 92
    for nombre, c in E["vistas"].items():
        pos, obj, lente = mm(c["posicion"]), mm(c["objetivo"]), c["lente"]
        if SOLO and nombre not in SOLO:
            continue
        cam.location = pos
        d = Vector(obj) - Vector(pos)
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lente
        esc.render.filepath = str(OUT / f"render_{nombre}.jpg")
        bpy.ops.render.render(write_still=True)
        print("listo", nombre, flush=True)
