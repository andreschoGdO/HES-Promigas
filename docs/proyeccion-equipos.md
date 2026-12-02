# Proyección de equipos en la visita técnica

Cómo se genera la imagen de "ubicación proyectada de los equipos" del acta de visita técnica, y lo que se aprendió al construirla con la Casa 55 2A (diciembre de 2026).

## Qué entrega

Para una foto del sitio (por defecto la categoría "Proyección ubicación de equipos") se generan tres imágenes:

| Imagen | Para qué | Se guarda como |
|---|---|---|
| Plano de ubicación | Claude ubica los equipos a escala sobre la foto real, con rutas, cotas y obstáculos. Sirve de guía | Solo se guarda si no hay foto realista |
| Foto realista | La misma foto con los equipos pintados como si ya estuvieran instalados | `Render de instalación — …` |
| Foto realista con nombres y medidas | La foto realista con etiquetas en los costados | `Render con cotas — … (nombres y medidas)` |

El PDF del acta reconoce los dos prefijos y los muestra como ubicación proyectada, con la nota de imagen hecha con IA.

## Flujo

1. **Plano (Claude Opus 5.5).** Recibe la foto del sitio y los datos del acta: distancias cubierta–inversor y tablero–inversor, tipo de cubierta, y los equipos que elige el técnico. Devuelve un JSON con salida estructurada (esquema `Plano` en `src/lib/proyeccion/plano.ts`). El servidor lo dibuja con `sharp`. Tarda unos 50-70 s.
2. **Foto realista (Higgsfield, Grok Imagine 2.0).** Recibe la foto del sitio y el plano dibujado como guía de ubicación, más la instrucción de `promptRealista()`. Tarda unos 60-70 s.
3. **Anotación (Claude Opus 5.5, modo `anotar`).** Localiza en la foto realista los equipos y tuberías que pintó Higgsfield y devuelve nombres y cotas. El servidor los dibuja con `svgLimpio()`. Tarda unos 25 s.
4. **Guardar.** Solo cuando el técnico aprueba. Se descarga la foto realista del CDN de Higgsfield (solo ese origen está permitido), se compone y se guarda. No se vuelve a llamar a los modelos.

Ruta: `POST /api/visits/[id]/render` (contrato en el comentario de `route.ts`). Pantalla: `src/components/ProyeccionEquipos.tsx`.

**Costo y tiempo medidos:** unos US$0,30 y 2,5 a 3 minutos por generación (Claude ~0,22 + Higgsfield ~0,08). Guardar no cuesta.

Sin `HF_CREDENTIALS` la ruta entrega solo el plano. Si Higgsfield falla, también entrega el plano e informa el motivo.

## Reglas de Sunny (las dio Andrés al revisar)

- **Disposición:** inversor en la pared; torre de baterías en el piso, justo debajo; **tablero FV siempre**, a la derecha del inversor y a su altura (caja gris con visor de breakers y señal de riesgo eléctrico).
- **Tubería:** la **DC solo llega al inversor** (bajante desde la cubierta). La **AC pasa por el tablero FV**: del inversor al tablero FV, y del tablero FV sale hacia el tablero del cliente. Las baterías se conectan solo al inversor.
- **Tubos bien conectados:** cada tramo entra a los dos equipos que une; ningún tubo queda flotando ni termina en el aire.
- **Zona organizada:** en la foto realista se retiran bancas, materas y desorden frente a los equipos.
- **Las dos cosas:** plano con medidas y foto realista. Las medidas del acta se marcan tal cual; las estimadas con la escala de la foto llevan "≈".
- **Etiquetas limpias:** nada encima de los equipos. Las etiquetas van a los costados, con una línea fina hasta un punto.

## Lo que se aprendió

- **Claude no genera imágenes.** Sirve para razonar la ubicación, la escala (por ejemplo, contando hiladas de ladrillo) y las notas para el técnico. La imagen realista la hace un modelo de edición de otro proveedor.
- **Higgsfield:** la cuenta gratuita de la página no permite editar imágenes. La API (pago por uso, clave `key-id:key-secret`) sí, y es un producto aparte. En su API no están GPT Image ni Nano Banana; para editar sirven Grok Imagine 2.0 (usado) y Qwen Image 3. El SDK `@higgsfield/client/v2` deja de esperar a los 5 minutos por defecto: hay que subir `maxPollTime`. Si se corta, el trabajo se cobra igual y no se puede recuperar.
- **Para que el modelo de imagen obedezca:**
  - Pasar el plano dibujado como segunda imagen ("solo como guía, no copies cajas ni textos").
  - Pedir cantidades exactas ("exactly 4 battery modules").
  - Prohibir logos y textos, y prohibir cualquier tubo, caja o equipo adicional.
  - Describir cada tubo de punta a punta.
  - Sin eso, inventa marcas, módulos de más, medidores y tubos sin conectar.
- **La disposición más fácil de obtener bien** es un tubo corto horizontal del costado del inversor al costado del tablero FV, y la salida AC por el costado derecho del tablero. Con tubos por debajo, el modelo deja tramos colgando.
- **Corregir un detalle editando la foto ya generada** suele romper otras partes (al quitar un tubo flotante se borraron los tubos AC). Es mejor generar de nuevo desde la foto original con la instrucción corregida.
- **Los resultados varían** de una generación a otra. El técnico revisa la vista previa y genera de nuevo o pide un ajuste antes de guardar.
- **Las medidas de la foto realista son aproximadas:** el modelo interpreta, no mide. El plano y las cotas del acta son la referencia.

## Pruebas manuales

- `scripts/higgsfield/index.ts`: ejemplo mínimo de la API (video de Seedance 2.5).
- `scripts/higgsfield/casa55-realista.ts`: edición realista por línea de comandos con una instrucción propia.

Los dos leen `HF_CREDENTIALS` de `.env.local`.
