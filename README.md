# Detectame

Detectame es una herramienta hecha para escritores en español. Corre en tu propio ordenador (se abre en el navegador, como una página normal, pero sin subir tu biblioteca a ningún servidor propio) y sirve para dos cosas:

1. **Revisar tus propios textos (modo Corrector):** detectar qué frases o párrafos suenan mecánicos, comprobar con cifras reales cuánto se apartan de la literatura escrita por personas y pedir propuestas de reescritura que suenen a ti, sin cambiar nunca una palabra sin tu permiso.
2. **Evaluar textos ajenos (modo Juez):** obtener un veredicto con citas literales, cifras comparadas con una base de libros humanos y un informe listo para exportar a PDF.

---

## Instalación en Windows

No hace falta instalar Python ni escribir comandos. Descarga el instalador `Detectame-Instalador-x.y.z.exe` y sigue la guía paso a paso en [docs/manual/instalar.md](docs/manual/instalar.md).

Cuando termines, tendrás un icono de **Detectame** en el menú Inicio (y en el Escritorio si marcaste esa opción). Al abrirlo se lanzará tu navegador con la aplicación lista. Si ya la tenías abierta, pulsar el icono simplemente abre otra pestaña sin duplicar el programa.

---

## Primer paso: conseguir y pegar las claves

Detectame puede trabajar de dos maneras:

- **Análisis rápido y gratis:** usa tu propio detector entrenado y las cifras de tu base de referencia. No necesita internet ni claves y tarda unos segundos.
- **Análisis completo:** añade las explicaciones con palabras y las pistas de **Claude** (la inteligencia artificial de Anthropic) y, si quieres, una segunda opinión de **Pangram**.

La primera vez que abras Detectame verás directamente la pestaña **Configuración** para pegar tus claves. Se guardan únicamente en tu ordenador (en `%APPDATA%\Detectame\config.env`) y por seguridad nunca vuelven a mostrarse en pantalla.

### 1. Clave de Anthropic (para el análisis completo y las propuestas de reescritura)

1. Entra en [console.anthropic.com](https://console.anthropic.com) y crea una cuenta o inicia sesión.
2. En el menú de facturación (*Billing*), añade un saldo pequeño (por ejemplo, 5 € o 10 €). Lo que cuesta cada análisis depende de las tarifas vigentes de Anthropic y de la longitud del libro; antes de cada análisis completo Detectame te enseña una estimación. La clave es tuya: al crearla aceptas las condiciones de Anthropic, que es quien te factura el uso de Claude.
3. Entra en el apartado **API Keys** (claves de acceso) y pulsa **Create Key** (crear clave). Ponle un nombre que reconozcas, como «Detectame».
4. Copia la clave entera (empieza por `sk-ant-…`).
5. Abre Detectame, ve a la pestaña **Configuración**, pégala en el campo **Clave de Anthropic** y pulsa **Guardar claves**.

### 2. Clave de Pangram (opcional: segunda opinión)

Si quieres contrastar tu detector propio con Pangram:

1. Entra en tu cuenta de Pangram y genera una clave de acceso (*API key*) en su panel.
2. Pégala en el campo **Clave de Pangram (opcional)** de la pestaña **Configuración** y pulsa **Guardar claves**.

Si no pones clave de Pangram, o si se te acaba el saldo, Detectame sigue funcionando con normalidad usando tu detector propio y Claude.

---

## Cómo alimentar la base de referencia

El corazón de Detectame es su **base de referencia**: mide cómo escriben las personas de verdad (variación de la longitud de las frases, riqueza de vocabulario, repetición de inicios de frase y frecuencia de muletillas típicas de la IA) para no castigar tu estilo y para dar cifras comprobables en vez de corazonadas.

**Privacidad:** la base no guarda el texto de los libros dentro del archivo de datos, solo sus cifras por párrafo. Los archivos originales se copian en tu carpeta local `biblioteca` (dentro de `%APPDATA%\Detectame\`) únicamente para que el botón **Recalcular** pueda volver a medirlos si en el futuro se añaden nuevas métricas.

### Las cinco capas de la base

- **Clásicos:** literatura en dominio público (Galdós, Clarín, Pardo Bazán, Baroja, Valle-Inclán, Cervantes…). Admite solo obras anteriores a 2022.
  - Dónde descargar clásicos legalmente y gratis: la [Biblioteca Virtual Miguel de Cervantes](https://www.cervantesvirtual.com/) y [Project Gutenberg](https://www.gutenberg.org/) (en formato `.epub` o `.txt`).
- **Moderna:** novela contemporánea publicada **antes de 2022** (año 2021 o anterior). El corte en 2022 es estricto porque ChatGPT apareció en noviembre de 2022: es muy improbable que lo publicado antes contenga texto de IA.
- **Tus libros:** tus propias novelas o relatos. Admite **cualquier año**. Sirve además para que las propuestas de reescritura respeten tu ritmo y tu voz.
- **Traducciones:** novela traducida al español cuya traducción se publicó **antes de 2022**. Cuenta como prosa humana, pero separada del español original para que veas sus cifras aparte.
- **IA de control:** textos escritos por distintas inteligencias artificiales. Nunca se mezcla con las capas humanas; sirve de contrapeso para entrenar tu detector propio.

### Qué hace falta para que las cifras y el detector propio funcionen bien

- **Para comparaciones fiables:** al menos **200.000 palabras** en español original (sumando clásicos, moderna y tus libros; unas tres o cuatro novelas). Mientras haya menos, el programa te avisará de que la base aún es pequeña.
- **Para entrenar el detector propio:** además de esas 200.000 palabras humanas, hacen falta al menos **30.000 palabras** en la capa **IA de control** procedentes de **al menos 3 modelos de IA distintos** (por ejemplo, poniendo en «Autor» `Claude`, `ChatGPT` y `Gemini`). Usar tres o más modelos evita que el detector aprenda los tics de una sola máquina.

---

## Cómo usar cada sección

### Corrector

Pensado para tus propios capítulos o novelas completas (puedes pegar el texto o subir archivos `.txt`, `.md`, `.docx`, `.epub` o `.pdf`):

- Elige **Rápido y gratis** o **Completo**. Antes de lanzar un análisis completo verás cuántas palabras se van a enviar y un cálculo orientativo del coste en Claude.
- En libros largos verás una barra de progreso («bloque 6 de 17») y un índice lateral de capítulos con su porcentaje de IA.
- Los pasajes sospechosos aparecen subrayados según su intensidad. Al pulsar uno verás a la derecha las cifras frente a tu base, los rasgos encontrados, la explicación de Claude y una pista de por dónde reescribirlo.
- Puedes **editar el texto directamente** en la página o pulsar **«Pedir propuestas de reescritura»**: el programa sugiere hasta tres versiones que pasan filtros de cifras, de sentido y de español natural, y te enseña el antes y el después. Tú decides si aplicas una, la retocas o las descartas todas. El botón **Deshacer** revierte cualquier cambio aplicado.

### Juez

Pensado para evaluar textos ajenos **de uso literario y editorial** (manuscritos, concursos, encargos). No es una prueba concluyente ni sirve para decidir sanciones académicas, ni para exámenes, selección de personal o decisiones sobre trabajadores.


- Muestra el veredicto global, la fuente del veredicto, la segunda opinión de Pangram (si está configurada), cualquier discrepancia entre ambos y la lista numerada de pruebas con citas literales y cifras.
- Los pasajes que solo señala Claude sin respaldo del detector ni de Pangram aparecen separados en **«Indicios no confirmados por Pangram»**.
- El botón **Exportar PDF** genera un informe completo con fecha, palabras, la fiabilidad medida del detector propio (o el aviso de que aún no está medida), tabla por capítulos, pruebas, tamaño de la base usada, nota de límites y aviso de uso responsable.

### Alimentar

- Suelta archivos sueltos o una carpeta entera con sus subcarpetas.
- Detectame propone autor, título y año a partir de los datos internos del EPUB o del nombre del archivo (tipo `Autor - Título (Año).epub`). Revisa la tabla antes de confirmar: muchos EPUB llevan la fecha de la edición digital en lugar del año real de la obra.
- Cuando tengas suficientes palabras humanas y de IA de control, se activará el botón **Entrenar** para crear tu detector propio. Verás sus resultados reales (aciertos y cuántos párrafos humanos confunde con IA).

### Configuración y botón «Salir»

- En **Configuración** puedes añadir, cambiar o quitar tus claves de Anthropic y Pangram sin reiniciar el programa.
- En **Configuración → Condiciones y privacidad** están las condiciones de uso, el aviso de privacidad (qué se envía a Anthropic y a Pangram y qué se guarda en tu ordenador) y las licencias de los componentes de otros autores (también en `THIRD-PARTY-NOTICES.txt`, en la carpeta de instalación).
- Cuando termines de trabajar, pulsa el botón **Salir** (arriba a la derecha) para apagar Detectame limpiamente y luego cierra la pestaña del navegador.

---

## Límites honrados

- **Ningún detector de IA es infalible.** Un porcentaje alto o una lista de rasgos son indicios medibles, nunca una prueba concluyente de autoría ni de copia.
- **Las propuestas de reescritura son ayuda de estilo para tus propios textos.** No sirven para hacer pasar por tuyo un texto que no lo es, ni para engañar a profesores, editoriales o concursos: si te piden declarar el uso de IA, decláralo.
- **La base importa.** Con menos de 200.000 palabras en español original, los percentiles no son fiables. Si entrenas el detector propio, fíjate siempre en su tasa de falsos positivos (cuántos párrafos humanos suyos marca por error).
- **Qué sale de tu ordenador.** En el análisis rápido no sale nada a internet. En el análisis completo, el texto analizado se envía únicamente a Anthropic (y a Pangram si pusiste su clave). En las propuestas de reescritura se envían a Anthropic el fragmento, los párrafos de alrededor y unos pasajes cortos de «Tus libros». Detectame no tiene servidor propio ni guarda historial de tus análisis.

---

## Para desarrollo (uso desde código fuente)

Si trabajas directamente sobre el repositorio con Python 3.12 o superior:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m detectame
```

- Puedes poner tus claves en un archivo `.env` en la raíz del proyecto (toma `.env.ejemplo` como plantilla) o pegarlas en la pestaña **Configuración**. Prioridad de lectura: variables de entorno del sistema → `.env` del proyecto → `config.env` de la carpeta de datos.
- Para probar la interfaz sin gastar créditos de API: `DETECTAME_FALSO=1` (en PowerShell: `$env:DETECTAME_FALSO="1"; .venv\Scripts\python -m detectame`).
- Para generar relatos de prueba con Claude para la capa *IA de control*: `.venv\Scripts\python -m scripts.generar_textos_ia --cantidad 10` (recuerda completar con textos de al menos otros dos modelos distintos).
- Para ejecutar toda la batería de pruebas: `.venv\Scripts\pytest -q`.
