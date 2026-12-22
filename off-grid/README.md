# Sistemas off-grid con almacenamiento para movilidad

Proyectos de paneles + baterías que operan sin red. Aplica lo aprendido en **Sunny CAD** (`sunny-cad/`, hoy en la rama `claude/confident-hawking-fnlh0w`).

## Estructura

| Carpeta | Contenido |
|---|---|
| `biblioteca/` | Baterías (Huawei, Sungrow, Livoltek), inversor Huawei y módulos (Jinko, LONGi, Trina): JSON, fichas y archivos PVsyst |
| `proyectos/<id>/` | Un proyecto por carpeta: `proyecto.json` (fuente de verdad) y `README.md` |
| `proyectos/<id>/privado/` | Ofertas, precios y datos de clientes. **Fuera de git** |
| `parametros.json`, `dimensionar.py` | Supuestos y simulación hora a hora de paneles, batería y planta |
| `validar.py` | Revisa la biblioteca: `python off-grid/validar.py` |

> **El repositorio es público.** Precios, ofertas, garantías y consumos de clientes van solo en `privado/`.

## Qué se toma de Sunny CAD

- `proyecto.json` es la fuente de verdad; los planos y cálculos salen de él.
- Ningún dato de equipo sin ficha citada. Lo que falta queda en `informacion_faltante`, nunca se supone.
- Los módulos usan su mismo esquema (1.1.0), así que sirven allá sin cambios.
- Los diseños son borradores: los revisa y firma el ingeniero responsable (RETIE, NTC 2050).

## Qué cambia en off-grid

| Tema | Sunny CAD (vivienda con red) | Off-grid |
|---|---|---|
| Respaldo final | La red | No hay: definir días de autonomía y planta de respaldo |
| Tensión y frecuencia | Las fija la red | Las forma la batería (*grid-forming*) |
| Potencia | Limitada por el inversor | Debe cubrir el arranque de compresores |
| Batería | Módulos de 4–5 kWh con inversor híbrido | Gabinetes de ~250 kWh con PCS, sin entrada FV |
| Tensión de carga | 120–240 V | 460 V trifásica o DC de alta tensión |

El motor eléctrico y los planos de Sunny CAD aún no cubren estos casos; se adaptarán cuando se confirme la arquitectura.

## Proyectos

| Proyecto | Estado |
|---|---|
| [Thermo King](proyectos/thermo-king/README.md) | Prefactibilidad, dos escenarios |
