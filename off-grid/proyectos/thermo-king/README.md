# Thermo King: refrigeración off-grid

**Estado:** prefactibilidad. Datos en [`proyecto.json`](proyecto.json).

## Hay dos casos distintos

| | A. Cold storage (MAGNUM PLUS) | B. Vehículo eléctrico (EV-200 a EV-600) |
|---|---|---|
| Alimentación | 460 V AC, trifásica, 60 Hz | DC, entre 210 y 750 V según el modelo |
| Consumo | 3,7–11,55 kW | 1,48–3,33 kW (unidad por confirmar) |
| Baterías de la biblioteca | Sí aplican | **No aplican**: pesan más de 2 t y entregan AC |
| Camino | Paneles + BESS + respaldo en sitio | Batería propia del vehículo o una batería DC a bordo |

## Caso A: primera estimación para un equipo

Funcionamiento **continuo a plena carga**, o sea el techo de consumo. El consumo real suele ser menor porque el compresor cicla.

| | Refrigeración (retorno 1,7 °C) | Congelación (retorno −17,8 °C) |
|---|---|---|
| Potencia | 11,03 kW | 7,57 kW |
| Energía | 265 kWh/día | 182 kWh/día |
| Autonomía con 1 gabinete Livoltek (223 kWh útiles) | 20 h | 29 h |
| Autonomía con 1 gabinete Sungrow (219 kWh útiles) | 20 h | 29 h |
| Paneles necesarios | 78 kWp (106 de 745 W) | 54 kWp (73 de 745 W) |

Supuestos **por confirmar**: 4,5 horas sol pico, rendimiento 0,75, descarga al 90 % y eficiencia de descarga √0,90, batería nueva y sin contar el consumo propio del gabinete.

**Lecturas:**

1. **Manda la energía, no la potencia.** Un gabinete entrega 100–125 kW y el equipo pide unos 11. Conviene agrupar varios reefers por gabinete o buscar una batería más pequeña en potencia.
2. **Los paneles no caben sobre la carga.** 106 módulos ocupan unos 330 m². Hace falta cubierta, carport o terreno.
3. **La tensión favorece a Livoltek "U".** Su salida de 277/480 V queda dentro del nivel de la carga de 460 V. Sungrow y Huawei entregan 400 V y necesitan transformador. Confirmar con Thermo King la tolerancia a 480 V.
4. **Falta un equipo:** el inversor FV, porque estos gabinetes no reciben paneles directamente.
5. **Sin red ni planta de respaldo**, varios días nublados dejan la carga sin frío.

## Escenarios de diseño

Tres clientes, cada uno con 1 cuarto frío, 2 unidades EV-600 y 2 vehículos, sin red y con planta de respaldo.

| | 1. Plano | 2. Diurno |
|---|---|---|
| Cuarto frío | Constante 24 h | 70 % entre 6:00 y 18:00 |
| Dos EV-600 y dos vehículos | De 18:00 a 6:00 | De 18:00 a 6:00 |
| Energía diaria | La misma en ambos | La misma en ambos |

- **Yield:** 1450 kWh/kWp al año, sin ubicación precisa. Reemplaza las 4,5 horas sol pico de la primera estimación.
- **Criterio:** el sol cubre al menos el 95 % de la demanda en el año 10, con batería al 80 %.
- **Equipos (usuario, 2026-12-22):** baterías Huawei LUNA2000-241-2S1 e inversores SUN2000-100KTL-M2. Por cliente: 4 gabinetes (5 al final de la vida en un caso), 2 o 3 inversores y una planta de 30 kW / 38 kVA.
- **Sobredimensionamiento:** 20 % en paneles y planta. La batería se verifica con la demanda real.
- **Tensión:** los equipos Huawei trabajan a 400 V; el cuarto frío (460 V) necesita transformador.
- **Carga de los vehículos:** 200 kWh al día para cada uno de los dos (usuario, 2026-12-22), de noche. Los EV-600 van montados en ellos y siguen el mismo horario.
- **Pausa con la planta encendida:** mientras la planta funciona no se cargan los vehículos. Por eso bastan 30 kW; sin la pausa se necesitan 60 kW.
- **Alternativa:** cargar de día baja la batería a 3 gabinetes.
- **Nubosidad:** simulada, no medida. Todos los supuestos están en [`parametros.json`](../../parametros.json).

```bash
python off-grid/dimensionar.py off-grid/proyectos/thermo-king/privado/clientes.json
```

Los consumos y resultados por cliente están en `privado/`, fuera de git.

## Riesgo si el sistema se traslada

Son gabinetes estacionarios, anclados a una base. El manual de Livoltek pide evitar sitios con vibración fuerte. Antes de montarlos en un remolque o moverlos entre sitios se necesita **aprobación escrita del fabricante** que mantenga la garantía.

## Preguntas para avanzar

Están en `informacion_faltante`. Las dos primeras son las que más pueden cambiar el tamaño.
