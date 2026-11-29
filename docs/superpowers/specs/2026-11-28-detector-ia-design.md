# Detector de IA para textos literarios: diseño

Fecha: 2026-11-28
Estado: borrador pendiente de aprobación

## 1. Intención

El autor es escritor (novela y textos con mucha ironía y humor surrealista) y quiere una herramienta propia para revisar textos en español con dos fines:

- **Sus propios textos.** Comprobar que un capítulo no lo marque como IA un editor, un concurso o un detector como Pangram, y localizar las frases que suenan a máquina para reescribirlas él.
- **Textos ajenos.** Juzgar si un texto de otra persona parece escrito con IA, con un informe de pruebas que pueda enseñar a un tercero.

La exigencia central es doble. El veredicto tiene que ser **tan fiable como Pangram**, y la herramienta tiene que **explicar por qué** cree que un texto es IA: qué fragmentos concretos y qué rasgos los delatan. Pangram apenas da explicaciones, y eso es lo que esta herramienta añade.

## 2. Objetivos

1. Veredicto global (porcentaje de IA) con la fiabilidad de Pangram, que se obtiene usando la propia API de Pangram.
2. Explicación por fragmentos: cada pasaje sospechoso aparece subrayado en el texto, con los rasgos concretos que lo delatan y la puntuación de Pangram de la ventana que lo contiene.
3. Dos modos de uso sobre el mismo motor:
   - **Modo corrector**: texto subrayado, explicación por frase y una sugerencia de por dónde reescribir. Nunca reescribe el texto entero por el autor.
   - **Modo juez**: veredicto global, porcentaje, informe de pruebas con citas literales y razones, exportable a PDF.
4. Respaldo sin Pangram: si no hay clave de Pangram, si falla o si se acaba el saldo, el análisis sigue con Claude y métricas propias, con un aviso visible de que la fiabilidad es menor.
5. Funciona en español de España como idioma principal.
6. **Explicación exacta y comprobable** (requisito central del autor): cada motivo se expresa con cifras comparadas con una base de literatura humana real («solo el 2 % de los párrafos de tu base es tan uniforme»), no con impresiones («suena a IA»).
7. **Alimentador**: el autor puede añadir libros escritos por personas, sin límite y en cualquier momento, para ampliar esa base.

## 3. No objetivos

- Entrenar un clasificador propio.
- Cuentas de usuario, multiusuario o compartir informes por enlace.
- Despliegue en internet. Es local (ver §5).
- Detección de plagio, aunque Pangram la ofrezca.
- Reescritura automática del texto completo. El humanizador (§7.8) solo propone alternativas por fragmento y el autor elige: nunca aplica cambios por su cuenta (decisión del autor).

## 4. Antiobjetivos (cosas que la harían un fracaso aunque funcione)

- **Explicaciones inventadas.** Si Claude señala un rasgo, la cita tiene que existir literalmente en el texto y el rasgo tiene que ser comprobable. Una explicación que suene convincente sin base es peor que ninguna, sobre todo en el modo juez, donde se acusa a alguien.
- **Contradicción silenciosa.** Si Pangram dice «humano» y Claude dice «IA» (o al revés), la herramienta no puede elegir uno en silencio: muestra ambos y explica la discrepancia. Manda Pangram.
- **Castigar el estilo del autor.** La ironía, las enumeraciones absurdas y las frases cortas deliberadas no son rasgos de IA. Los rasgos usados deben ser los documentados (ver §7), no «escribe raro».
- **Ocultar la bajada de fiabilidad.** En modo respaldo, el aviso tiene que estar en el veredicto mismo, no en letra pequeña.
- **Fugas de texto inédito.** Los textos no se guardan en ningún servidor propio ni se envían a ningún sitio salvo Pangram y Anthropic.

## 5. Restricciones (decididas)

- **Se ejecuta en local** en el portátil del autor (ThinkPad con Windows). Se abre en su propia ventana, como cualquier programa (decisión del autor del 29-11-2026: pywebview sobre WebView2, el motor de Edge que trae Windows); por dentro sigue siendo un servidor local en `127.0.0.1`. Si la ventana no puede abrirse, recurre al navegador. Se instala con un instalador de Windows (§7.9), porque el autor no es programador.
- **Repositorio aparte**, no dentro de `el-otro-reel-factory`. El autor creará el repositorio en GitHub y se conectará a la sesión.
- **Claves en un archivo local** (`.env`) que nunca se sube a GitHub: `PANGRAM_API_KEY` y `ANTHROPIC_API_KEY`. La aplicación funciona solo con la de Anthropic (modo respaldo) y se niega a arrancar sin ninguna de las dos, con un mensaje claro.
- **Interfaz en español.**
- **Coste**: Pangram es de pago por uso (tiene plan gratuito limitado, unas 2.000 palabras al día según reseñas de terceros); Claude cuesta céntimos por texto. La aplicación muestra antes de analizar cuántas palabras va a enviar.

## 6. Enfoques considerados

| | Enfoque | Ventajas | Inconvenientes |
|---|---|---|---|
| **1** | **API de Pangram para el veredicto + capa propia de explicaciones** | Máxima fiabilidad: es Pangram | De pago; dependencia de un tercero; idioma español no confirmado en su documentación |
| **2** | Claude como lector + métricas medibles | Explica muy bien; barato; propio | Como juez, claramente menos fiable |
| 3 | Detector abierto (Binoculars, clasificadores de Hugging Face) + Claude | Gratis, sin dependencias | Entrenados sobre todo en inglés; fallan en español; requieren máquina potente |

**Elegido por el autor: 1, con 2 como respaldo.** Pangram dicta el veredicto. Claude más las métricas explican, sugieren correcciones y sustituyen a Pangram cuando no está disponible. El 3 se descarta por su rendimiento en español y por el hardware que pide.

## 7. Cómo funciona

### 7.1 Flujo de un análisis

1. El autor pega texto o sube un archivo (`.txt`, `.docx`, `.md`) y elige el modo (corrector o juez).
2. **Pangram**: se usa el SDK oficial `pangram-sdk` (`PangramText(api_key).predict(texto, model="default")`; errores como `PangramRequestError`, asíncrono por debajo contra `https://text.external-api.pangram.com`). Devuelve `fraction_ai`, `fraction_ai_assisted`, `fraction_human`, `prediction_short` («AI», «Human», «Mixed») y `windows`. Pangram puede normalizar el texto: las posiciones de las ventanas se refieren al `text` devuelto y hay que recolocarlas sobre el original.
3. **Métricas locales** (sin red, deterministas), calculadas por párrafo y por frase:
   - variación de la longitud de frase («burstiness»): la IA tiende a frases de longitud uniforme;
   - riqueza léxica (tipo/ocurrencia normalizada por longitud);
   - densidad de muletillas y giros típicos de IA en español, de una lista editable (`rasgos.yaml`): «no solo… sino también», «en definitiva», «cabe destacar», «en un mundo donde», «un tapiz de», tríos de adjetivos, cierres con moraleja, etc.;
   - repetición de estructuras sintácticas al inicio de frase.
4. **Claude**: recibe el texto, las puntuaciones de Pangram por tramo, las métricas y la lista de rasgos (basada en el artículo de Wikipedia *Wikipedia:Signs of AI writing*, adaptado al español). Devuelve JSON estructurado: fragmentos sospechosos con cita literal, rasgos detectados de la lista, explicación breve y, en modo corrector, una sugerencia de reescritura orientativa.
5. **Verificación**: cada cita de Claude se busca literalmente en el texto. Las que no aparecen se descartan. Los rasgos que no están en la lista se descartan o se marcan como «opinión del modelo».
6. **Presentación**: texto subrayado por intensidad, panel lateral con la explicación del fragmento seleccionado y veredicto arriba. Desde el 29-11-2026 (petición del autor), el veredicto, el resumen del libro, la explicación del fragmento, la lista numerada de fragmentos y, en el modo juez, las pruebas, la tabla de capítulos y «Exportar PDF» salen en una ventana aparte, «Detectame · Resultados», que se abre sola al terminar el análisis. Mientras está abierta, la ventana principal deja solo el índice y el texto; si no hay segunda ventana, todo sigue en la principal.

### 7.2 Reglas del veredicto

- Con Pangram: el porcentaje mostrado es el de Pangram. Claude no lo modifica.
- Sin Pangram: el veredicto lo estima Claude a partir de métricas y rasgos, se muestra como rango aproximado («probablemente IA», «mixto», «probablemente humano») en lugar de porcentaje exacto, con el aviso de fiabilidad reducida.
- Claude da siempre su propia lectura global en tres categorías («probablemente IA», «mixto», «probablemente humano»), también cuando hay Pangram. *(Decisión del constructor.)*
- «Discrepancia» se activa solo cuando las lecturas están en extremos opuestos: Pangram ≥ 70 % IA y Claude «probablemente humano», o Pangram ≤ 30 % y Claude «probablemente IA». Se muestra un bloque con ambas lecturas. *(Decisión del constructor.)*
- En modo corrector, un pasaje que Pangram puntúa como humano pero que Claude señala se subraya igualmente, con la marca «solo Claude» y la intensidad más baja. En modo juez esos pasajes van en un apartado aparte, «Indicios no confirmados por Pangram». *(Decisión del constructor.)*

### 7.3 Modo corrector

- Subrayado por frase o fragmento, con tres intensidades.
- Al pulsar un fragmento: rasgos detectados, por qué, y una sugerencia de por dónde atacarlo («rompe el trío de adjetivos», «quita el cierre moralizante»). La sugerencia es una pista, no un párrafo reescrito.
- Posibilidad de reanalizar tras editar el texto en la propia página.

### 7.4 Modo juez

- Veredicto global y porcentaje, fuente del veredicto (Pangram o respaldo), fecha, número de palabras.
- Lista de pruebas: cita literal, rasgo, explicación y puntuación del tramo.
- Nota de límites: ningún detector es infalible y el informe es un indicio, no una prueba concluyente.
- Exportación a PDF. Desde el 29-11-2026 (petición del autor) el PDF termina con «Anexo: rasgos de IA que aparecen en este texto»: solo los rasgos y las medidas que salen como prueba en ese informe, cada uno con por qué suena a IA, un ejemplo y cómo lo escribiría una persona; si no hay ninguno, una línea lo dice.

**Pestaña «Rasgos de IA»** (petición del autor del 29-11-2026), entre Juez y Alimentar: explica todos los rasgos de `rasgos.yaml` y las cuatro medidas de las frases y del vocabulario, con ejemplos inventados en los que se resalta exactamente lo que detecta el programa, una versión escrita por una persona y cómo lo mide el programa. Los textos están en `detectame/datos/anexo_rasgos.yaml`.

### 7.5 El alimentador y la base de referencia

**Para qué sirve.** Medir cómo escriben las personas de verdad, para que cada explicación diga cuánto se aparta un texto de lo normal y para no tratar como indicio un giro que la literatura humana usa con naturalidad.

**Tres capas** (decididas por el autor):
1. *Clásicos* en dominio público (Galdós, Clarín, Pardo Bazán, Baroja, Valle-Inclán, Cervantes…), descargados legalmente de la Biblioteca Virtual Miguel de Cervantes o de Project Gutenberg.
2. *Moderna*: novela publicada antes de 2022 (año 2021 o anterior), libre de IA con garantía por fecha; ChatGPT apareció en noviembre de 2022.
3. *Propia*: los libros del autor.
4. *Traducida*: novela traducida al español, con la traducción publicada antes de 2022 (decisión del autor: entran marcadas aparte). Cuenta como humana, porque es prosa del traductor, y en las cifras se muestra por separado como «traducciones».

**Garantía de origen.** La aplicación pide el año de publicación de cada libro y rechaza los de 2022 en adelante en las capas «clásicos» y «moderna» (decisión del autor). La ficha puede ir incompleta (decisión del autor del 29-11-2026): sin autor se guarda «Autor desconocido», sin título el nombre del archivo, y sin año el libro se admite en cualquier capa; en ese caso el corte de 2022 no se ha comprobado y la lista lo muestra con «—». Un libro de 2022 en adelante solo se admite en la capa «propia».

**Qué se guarda.** Una base SQLite en el ordenador del autor (`datos/referencia.sqlite`, fuera de git) con, por libro, autor, título, año, capa y ruta de su copia en la carpeta local `biblioteca/` (también fuera de git; el navegador no da la ruta original, así que la aplicación guarda allí el archivo tal cual); por párrafo, las mismas métricas que se calculan al analizar (§7.1.3); y, por rasgo de `rasgos.yaml`, cuántas veces aparece y en cuántas palabras. **No se guarda el texto de los libros**: así nada protegido queda copiado en la aplicación. Si en el futuro se añade una métrica, el botón «Recalcular» vuelve a leer los archivos de `biblioteca/`. Cada libro recuerda con qué definición de las métricas se midió, así que «Recalcular» solo rehace los que se midieron con una anterior; si no hay ninguno lo dice («Todo está al día: no hacía falta recalcular.») y ofrece «Recalcular todo de todas formas». Los libros se leen y miden varios a la vez, en procesos aparte (todos los núcleos menos uno), y se guardan uno a uno en la base; la barra cuenta los libros terminados.

**Pantalla «Alimentar».** Se suelta uno o varios archivos (`.txt`, `.epub`, `.pdf`, `.docx`) **o una carpeta entera, con sus subcarpetas** (petición del autor). Los libros guardados en Google Drive se cargan igual, desde la unidad que monta Google Drive para ordenadores (`G:\Mi unidad`): decisión del autor del 29-11-2026, que descarta una conexión propia con la API de Drive porque exigiría crear un cliente OAuth en Google Cloud. Los Documentos de Google se descargan antes como `.docx`, porque en esa unidad son accesos directos. Para cada archivo la aplicación propone autor, título y año, sacados de los metadatos del EPUB o de un nombre de archivo tipo `Autor - Título (Año).epub`, y los presenta en una tabla que el autor revisa y corrige antes de alimentar; la capa se elige una vez para toda la carpeta. Ojo: en los EPUB la fecha suele ser la de la edición digital, no la de la obra, así que un clásico puede aparecer con año 2015 y quedar rechazado: la tabla lo marca para que el autor ponga el año de la obra. Los archivos de formato no admitido se saltan y se listan. Se indica autor, título, año y capa, y se ve la lista de libros de la base con su número de palabras y un botón para quitarlos. Un libro repetido (mismo contenido, detectado por huella) no se cuenta dos veces.

**Textos de IA en Alimentar** (petición del autor del 29-11-2026). Para la capa de IA de control no hace falta preparar archivos. El botón «Añadir textos de IA de ejemplo» mete los relatos que trae el programa, escritos por tres modelos de Claude, con el modelo como autor. La caja «Pegar texto de IA» admite un texto pegado de al menos 150 palabras, con la IA elegida en una lista (ChatGPT, Gemini, Claude, Copilot, DeepSeek, Grok, Llama / Meta AI, Mistral u otra escrita a mano) y un título opcional, y lo guarda como `.txt` en la biblioteca. Una línea dice cuántas IA y cuántas palabras hay en la capa y lo que pide el entrenamiento (3 IA y 30.000 palabras). Como los ejemplos son todos de Claude, la página recomienda añadir textos de otras IA.

**Cómo se usa al analizar.** Para cada párrafo y cada rasgo, la explicación incluye:
- el **percentil** de la métrica frente a la base entera y frente a cada capa («solo el 2 % de los párrafos humanos es tan uniforme; clásicos 1 %, moderna 3 %, tus libros 0 %»);
- la **frecuencia** del rasgo en el texto frente a la base («aquí, 2 veces en 300 palabras; en la base, 1 vez cada 90.000»).

Un rasgo cuya frecuencia en el texto no supera claramente la de la base (menos del triple) no se presenta como indicio.

**Solo cuenta la rareza hacia el lado de la IA** (decisión del autor tras la prueba con su biblioteca: comparando los dos extremos al 5 %, su novela daba 2,5 indicios por 1.000 palabras y un texto de IA solo 5,1). Una métrica es indicio si su percentil humano es ≤ 1 en la dirección de la IA. Sin capa de control, las direcciones son fijas: variación de frases baja, riqueza léxica baja, inicios repetidos altos y longitud media de frase en cualquier extremo, porque la IA puede pecar por los dos lados. Con capa de control (al menos 30.000 palabras de 3 fuentes), la dirección de cada métrica es el lado en el que cae la mediana de `ia_control` respecto a la humana. Los extremos del otro lado no se muestran nunca como indicio. Así se protege el estilo del autor: si la novela española usa el «no solo… sino también», no cuenta contra él.

**Base mínima.** Hasta que la base no reúna 200.000 palabras, las explicaciones usan solo los rasgos de manual y avisan: «Base de referencia pequeña: las comparaciones aún no son fiables.»

**Contrapeso de IA.** Para saber no solo cómo es lo humano sino cómo es la máquina, la base incluye una cuarta capa interna, *IA de control*, con textos generados por Claude sobre temas y registros parecidos. Se marca aparte, nunca se mezcla con las tres capas humanas y sirve para decir «este párrafo se parece más a la capa de control que a la humana».

### 7.6 Detector propio (sin API)

Decidido por el autor: además de Pangram, la aplicación entrena **su propio clasificador** con la base de referencia, para funcionar sin API y sin coste. Pangram pasa a ser **segunda opinión opcional**.

**Qué es.** Una regresión logística (scikit-learn) por grupo de párrafos. Usa como rasgos las métricas de §7.1.3 y la frecuencia por 1.000 palabras de cada rasgo de `rasgos.yaml`, estandarizadas. Etiqueta 0 para las capas humanas y 1 para `ia_control`. Se elige este modelo porque es explicable al milímetro: la contribución de cada rasgo al resultado es su coeficiente por su valor estandarizado.

**Datos que necesita.** La base guarda, por grupo de párrafos, las métricas y además cuántas veces aparece cada rasgo, solo los que aparecen. Sigue sin guardar texto. Para entrenar hacen falta como mínimo 200.000 palabras humanas y 30.000 de `ia_control`, de al menos **tres fuentes de IA distintas** (el campo autor de la capa de control es el modelo: «ChatGPT», «Gemini», «Claude», «Llama»…). Así se evita que aprenda a reconocer a una sola máquina.

**Trampas que corrige.**
- *Época.* Pesos por capa para que «moderna» pese al menos tanto como «clásicos»: que no aprenda «antiguo = humano».
- *Desequilibrio.* Pesos de clase equilibrados.
- *Fugas.* La validación separa por libro: ningún libro aparece a la vez en entrenamiento y en prueba.

**Medición honrada.** Al entrenar se hace validación cruzada por libros (5 particiones) y se guardan: aciertos globales, tasa de falsos positivos sobre párrafos humanos, la misma tasa solo sobre los libros del autor (capa «propia») y aciertos sobre IA. Estas cifras se muestran siempre junto al veredicto («este detector confunde el 3 % de tus párrafos con IA»).

**Entrenamiento.** Botón «Entrenar» en la pestaña Alimentar. Se habilita cuando hay datos suficientes y recomienda reentrenar cuando la base ha crecido más de un 10 % desde el último entrenamiento. El modelo y su informe se guardan en `datos/modelo.joblib` y `datos/modelo.json`.

**Explicación.** Por cada grupo de párrafos, la probabilidad de IA y los tres rasgos que más empujan hacia IA, con su peso en porcentaje, en frases generadas por código: «87 % IA. El 40 % del peso viene de la uniformidad de las frases, el 25 % de la falta de inicios variados y el 15 % de "cabe destacar"». Se combina con las cifras del comparador (§7.5).

**Reglas del veredicto revisadas** (sustituyen a §7.2 donde choquen):
- Veredicto principal: el del detector propio si está entrenado, como media de las probabilidades de los grupos ponderada por palabras.
- Pangram, si hay créditos y clave: segunda opinión mostrada al lado. Si discrepan en extremos opuestos (uno ≥ 70 % y el otro ≤ 30 %), bloque «Discrepancia».
- Sin detector entrenado: manda Pangram si está; si no, la lectura de Claude en modo respaldo con su aviso.
- Claude sigue explicando y sugiriendo, pero nunca fija el porcentaje.
- Si Pangram solo analizó parte del libro (se acabó el saldo o falló a medias), su cifra se muestra igualmente como segunda opinión, calculada sobre los bloques que sí analizó y con la nota «Pangram analizó N de M bloques» (decisión del autor).

### 7.8 Humanizador con control de calidad (petición del autor)

**Qué es y qué no es.** No es un humanizador de los que cambian palabras por sinónimos raros o meten faltas para despistar al detector. Propone, para un fragmento marcado, reescrituras que **suenen al autor**, que conserven el sentido y que mejoren las cifras de verdad. **El autor elige siempre**: propone alternativas y no aplica nada por su cuenta. Solo existe en el modo corrector; el modo juez no lo ofrece.

**Flujo.**
1. En un fragmento marcado, el botón «Proponer alternativas».
2. Claude recibe el fragmento con su contexto (el párrafo anterior y el siguiente), las evidencias y la predicción que lo marcaron, el **perfil de voz del autor** y **2 o 3 párrafos reales suyos** como muestra, tomados de sus libros en `biblioteca/`, capa «propia», y elegidos por parecido de tema y tono (los de mayor solapamiento de vocabulario con el fragmento). Pide 4 alternativas.
   - *Perfil de voz*: estadísticas de la capa «propia»: distribución de longitud de frase, inicios de párrafo, frecuencia de cada rasgo (incluidos los que el autor no usa nunca) y uso del diálogo.
3. **Filtro de cifras (código).** Cada alternativa se vuelve a medir. Se descarta si no baja la probabilidad del detector propio en al menos 15 puntos, si introduce algún rasgo de `rasgos.yaml` o si cambia la longitud en más de un 40 %.
4. **Filtro de sentido (segunda llamada a Claude, independiente).** Para cada superviviente, un juez con instrucciones propias responde en JSON a cuatro preguntas: ¿conserva el significado y los hechos?, ¿es español de España natural?, ¿hay palabras rebuscadas o metidas con calzador?, ¿mantiene el registro y el humor del original? Se descarta si falla cualquiera.
5. **Filtro de trampas (código).** Se rechazan las alternativas con palabras que no estén en un diccionario español (lista de palabras de LibreOffice/Hunspell `es_ES` incluida en el proyecto), salvo nombres propios y palabras presentes en el original; las que tengan caracteres invisibles u homoglifos; y las que tengan signos de apertura sin cerrar.
6. Se muestran **como mucho 3**, cada una con su antes y su después: «del 84 % al 22 % de IA; frases de entre 17 y 21 palabras → entre 4 y 31». El autor puede aplicar una, editarla antes de aplicarla o descartarlas todas. Si no sobrevive ninguna: «No he encontrado una alternativa que mejore sin traicionar el texto.»
7. Al aplicar, el fragmento se reanaliza solo y el cambio se puede deshacer.

**Sin detector propio entrenado**, el filtro de cifras usa las métricas y los rasgos frente a la base, sin probabilidad, y lo avisa.

### 7.7 Libros completos (petición del autor)

El autor sube **el libro entero de una vez** para revisarlo, no por partes. La aplicación lo trocea por dentro (bloques de 3.000 palabras como máximo, cortando en final de párrafo) solo porque así lo exigen las APIs, y recompone el resultado sobre el texto original: el autor ve un único análisis del libro.

- **Trabajo en segundo plano.** Un libro de 50.000 palabras son unos 17 bloques. El análisis se lanza como tarea con barra de progreso («bloque 6 de 17») y procesa hasta 4 bloques a la vez. Si se cierra la pestaña, el análisis sigue en curso y se recupera al volver.
- **Dos niveles de análisis**, que se eligen antes de empezar:
  - *Rápido y gratis*: detector propio y cifras de la base. Sin Claude ni Pangram, tarda segundos.
  - *Completo*: añade la explicación y las pistas de Claude (y Pangram si hay créditos), con el coste estimado a la vista antes de confirmar. Orientativo: un libro de 50.000 palabras cuesta en Claude menos de 1 € con el modelo por defecto.
- **Navegar un libro.** Se detectan los capítulos (líneas tipo «Capítulo 3», «III», «3.» o títulos aislados). Hay un índice lateral con el porcentaje de IA de cada capítulo y botones «siguiente fragmento sospechoso» y «anterior». Arriba, el resumen del libro: veredicto global, capítulos más sospechosos y rasgos más frecuentes frente a la base.
- **Informe del juez** de un libro: veredicto global, tabla por capítulos y las pruebas agrupadas por capítulo.

## 7.9 Instalador para Windows (petición del autor)

- **Sin instalar Python.** La aplicación se empaqueta con PyInstaller (modo carpeta, con Python, scikit-learn y el resto dentro) y se envuelve en un instalador `Detectame-Instalador-x.y.z.exe` hecho con Inno Setup: siguiente, siguiente, terminar. Crea un acceso directo en el escritorio y en el menú Inicio y un desinstalador.
- **Dónde se construye.** PyInstaller no compila para Windows desde Linux, así que el instalador lo fabrica GitHub Actions en una máquina Windows (`windows-latest`) cada vez que se etiqueta una versión (`v1.0.0`). El `.exe` queda adjunto a la *release* de GitHub, listo para descargar.
- **Dónde viven los datos.** Nada en la carpeta del programa: la base, la biblioteca, el modelo entrenado y las claves van en `%APPDATA%\Detectame\`. Desinstalar o actualizar no borra la biblioteca ni la base.
- **Claves sin tocar archivos.** La primera vez que se abre, la aplicación muestra una pantalla «Configuración» donde se pegan las claves de Anthropic y, si se quiere, de Pangram. Se guardan en `%APPDATA%\Detectame\config.env`. Se pueden cambiar después desde el mismo menú. El `.env` del modo desarrollador sigue funcionando.
- **Arranque y cierre.** El acceso directo abre la aplicación en su propia ventana, sin consola, con un aviso «Abriendo Detectame…» mientras arranca. Cerrar la ventana o pulsar «Salir» apaga el programa. Si ya está abierta, el acceso directo abre otra ventana sobre el mismo programa.
- **Aviso honrado.** El instalador no está firmado digitalmente (el certificado cuesta unos cientos de euros al año), así que Windows mostrará «Windows protegió su PC». Se pulsa «Más información» → «Ejecutar de todas formas». El manual lo explica con capturas.

## 8. Decisiones tomadas por el autor

- Las dos funciones: corrector y juez.
- Enfoque 1 (Pangram) con 2 (Claude + métricas) de respaldo.
- Aplicación local en su ThinkPad, sin servidor en internet.
- Proyecto en un repositorio aparte.
- ~~Nota global vs. por párrafo~~: resuelto al consultar el SDK oficial (`pangram-sdk` 1.2.0). Una sola llamada a Pangram devuelve el porcentaje global **y** una lista de ventanas (`windows`) con su texto, `ai_assistance_score`, `label`, `confidence` y posiciones `start_index`/`end_index`. La nota por tramo sale gratis; no hace falta trocear para obtenerla.
- El autor tiene cuenta en Pangram: la integración real se hace desde el principio, no con simulaciones.
- Corpus humano para la prueba de español: la novela del autor *No quiero ir a trabajar* (PDF, 174 páginas).
- Alimentador con tres capas: clásicos, moderna anterior a 2022 y propia. El objetivo es poder alimentarla siempre con más literatura real.
- La clave de la aplicación es que el motivo sea claro y exacto.
- Detector propio entrenado con la base (§7.6); Pangram como segunda opinión opcional.

## 9. Decisiones del constructor (propuestas, corregibles)

- Lenguaje y pila: Python con un servidor web ligero (FastAPI) y una página HTML sencilla, sin framework de frontend pesado. El autor ya tiene Python instalado por la fábrica de reels.
- Modelo de Claude: el más capaz disponible para el análisis; configurable en `.env`.
- Arranque en Windows con un `iniciar.bat` que instala dependencias la primera vez y abre el navegador.
- No se guarda historial de análisis en disco salvo que el autor exporte el PDF.
- Lista de rasgos en un archivo editable para que el autor añada los que descubra.
- La base de referencia guarda métricas y recuentos, no el texto de los libros; «Recalcular» relee desde `biblioteca/`.
- Corte de fecha: anterior a 2022 (decidido por el autor). Base mínima para comparar: 200.000 palabras. Un rasgo cuenta como indicio si su frecuencia supera el triple de la de la base.
- Se admite `.epub` (formato habitual de los clásicos descargables).
- Tests: métricas con textos de ejemplo; verificación de citas; llamadas a Pangram y Claude simuladas en los tests.

## 10. Riesgos y puntos abiertos

- **Soporte de español en Pangram**: su documentación no lo confirma. Es lo primero que se construye, como prueba de sí o no antes del resto: un script que envía a Pangram un corpus etiquetado y mide aciertos. Corpus propuesto: capítulos del autor (humanos, incluido su estilo irónico y surrealista, que es donde más preocupan los falsos positivos) y textos generados con IA sobre temas parecidos (los genera el constructor). Umbral propuesto: ningún capítulo del autor por encima del 30 % de IA y al menos el 80 % de los textos de IA por encima del 70 %. Si no se cumple, se para y se replantea con el autor. El mismo corpus sirve después como datos de prueba y para calibrar las métricas. *(Umbral: decisión del constructor, corregible.)*
- **Coste por novela entera**: pendiente de los precios reales del plan que contrate el autor.
