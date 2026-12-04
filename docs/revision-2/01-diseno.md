# Revisión 2 · Diseño: por qué Detectame 2.1 aún parece «algo anticuada»

Revisión de la rama `construccion` (a8c266b) con las skills *UI UX Pro Max* (categorías por prioridad y lista previa a la entrega de `references/pro-rules.md`) y *frontend-design*. Se probó la aplicación en marcha, aislada en una carpeta temporal con datos de demostración (`DETECTAME_FALSO=1`, puerto 8787, 0 libros al empezar), con texto y cinco libros sintéticos escritos para la prueba. Se recorrieron las pantallas en los temas claro, oscuro, papel y alto contraste, a 1440×900 y con el escalado de Windows al 150 % (960×600 CSS a 1,5×), y además con el tamaño de texto «Muy grande» de la propia aplicación. Las capturas están en `capturas/`.

**Conclusión en una frase:** la base (accesibilidad, temas, ritmo de 4 px, la idea de la hoja con lápiz rojo) es sólida, pero la piel visual es la de una web de 2014, no la de una aplicación de escritorio de 2026. No es por un error concreto. Se suman una docena de decisiones pequeñas, y todas tiran hacia el mismo sitio.

---

## 1. Qué la hace parecer anticuada (lo principal)

Para comparar se usan las aplicaciones de escritorio bien valoradas hoy: Windows 11 (Fluent 2 con Mica: Bloc de notas, Configuración, Fotos), Notion, Linear, Arc, Things, Craft, iA Writer y Ulysses.

| # | Decisión actual | Dónde se ve | Por qué envejece | Qué hacen las de 2026 |
|---|---|---|---|---|
| A1 | **Títulos en serifa por todas partes.** Sitka Display 500 en cada `h2`/`h3`, en la marca, en «Resumen del libro» («51 % de IA · mixto · detector propio»), en «Fragmento», en las fichas de libros y en la zona de soltar. | `06-resultado-claro`, `21b-biblioteca-libros-completo-claro`, `17-ajustes-claro` | La serifa de pantalla en los títulos de la interfaz recuerda a un tema editorial de WordPress o a un Office 2010. Con eso la interfaz queda al mismo nivel que el manuscrito y la hoja deja de destacar. | iA Writer, Ulysses y Craft ponen la letra «de libro» solo en el documento. Su interfaz va en sans seminegrita con poco tracking (Things, Linear) o en Segoe UI Variable Display (Fluent). |
| A2 | **Botones con contorno azul de 1 px y radio de 6 px**, seis seguidos en la barra (Reanalizar, Deshacer, Texto nuevo, Ver resultados, Anterior, Siguiente). | `06-resultado-claro`, `13-juez-resultado-claro` | Es el `btn-outline-primary` de Bootstrap 3. Muchas cajas con borde en fila parecen un formulario, no una herramienta. | Fluent usa un botón de acento relleno y los demás neutros, con un relleno muy suave y un borde inferior algo más oscuro (botón *Standard*) o sin caja (*Subtle*). Linear y Arc agrupan las acciones secundarias en iconos con texto emergente. |
| A3 | **Líneas discontinuas como lenguaje:** desactivado con borde de trazos (Deshacer, Anterior, Entrenar), selección del margen con caja de trazos, zona de soltar de trazos de 2 px y subrayados «a trazos». | `07-fragmento-oscuro`, `11b-propuestas-completo-claro`, `21b-…` | El trazo discontinuo se lee como boceto o como foco de depuración de los años 90. Aquí aparece en cuatro funciones distintas. | Desactivado: el mismo botón con menos contraste. Seleccionado: fondo relleno o píldora. Zona de soltar: superficie tintada que se ilumina al arrastrar. |
| A4 | **Todo plano, sin materiales ni capas.** La barra lateral tiene el mismo color que el fondo y solo la separa una raya de 1 px. Las cajas llevan radios de 2 a 4 px, un borde gris de 1 px y ninguna elevación. | todas | Sin capas, la vista no dice qué es estructura y qué es contenido. Así se veían Windows 8 y el «flat» de 2013. | Windows 11 pone una base Mica (tintada, `#F3F3F3` en claro y `#202020` en oscuro) y encima una capa de contenido con radio de 8 px y un trazo sutil (Configuración, Bloc de notas). Craft y Things levantan la hoja con una sombra suave y amplia. |
| A5 | **Controles nativos sin estilo** mezclados con los propios: la barra de progreso gris de Windows 10, los `select`, las casillas y el asa de redimensionar del área de texto. | `05-analizando-claro`, `21b-…` («Qué clase de libros son», «Lote (moderna)»), `09-confirmar-claro` | La barra nativa vacía en una pantalla en blanco es la imagen más «programa de 2009» de toda la aplicación. | Barra fina del color de acento con avance indeterminado o por bloques. Los desplegables cortos pasan a controles segmentados. |
| A6 | **Enlaces subrayados como acciones:** «Ir al texto», «Editar» y «Quitar» en las fichas, los capítulos de «Capítulos más sospechosos» y un índice de 30 enlaces subrayados con viñetas en Rasgos de IA. | `01-bienvenida-claro`, `14-rasgos-claro`, `21b-…` | Es lenguaje de página web antigua, no de aplicación. El índice de Rasgos parece un sitemap. | Acciones como botones *Subtle*, listas como filas que se iluminan al pasar el ratón e índices como tabla de contenidos lateral (Notion, Craft). |
| A7 | **Cadenas con punto medio:** «51 % de IA · mixto · detector propio», «Capítulo I · 1 de 3», «Añadido · 1860 palabras» y «~0,03 € de Claude · Pangram si hay saldo». | `06b-…`, `09-…`, `21b-…` | Es la muletilla de plantilla genérica y, además, uno de los rasgos que el propio programa caza como «olor a IA». | Datos en etiquetas o columnas con nombre, o una frase normal. |
| A8 | **El aviso amarillo con barra izquierda** se repite cuatro o más veces: la banda de demostración, el aviso de Rasgos, el aviso del Juez y el de la base. | `13-…`, `14-…`, `21b-…` | Es el *alert* de Bootstrap o de MediaWiki. Repetido, deja de avisar y ensucia. | *InfoBar* de Fluent (redondeada, con icono, de fondo neutro o informativo, que se puede cerrar), y solo una por pantalla. |
| A9 | **El tipómetro**: una regla fina con unas 50 marcas de 1 px, los números 0/30/70/100 sin explicar y una aguja diminuta. | `06-resultado-claro`, `R1b-resultados-completo-claro` | La metáfora es buena, pero se ha dibujado como un instrumento impreso: es fina, de bajo contraste y técnica. Un autor no sabe qué significan 30 y 70, y la zona «mixta» no se distingue. | Barra gruesa (8–10 px), redondeada, con tres tramos rotulados en palabras y la aguja como punto o pastilla. Así lo hacen los medidores de Arc, de Things o de la batería de Windows. |
| A10 | **Densidad desigual:** mucho aire donde no hace falta (los capítulos de la lista quedan a 48 px uno de otro por la zona de pulsación de 44 px) y una pila de bloques antes del texto. El manuscrito empieza hacia y≈840 px a 1440×900 y a 150 % ni se ve. | `06b-…`, `06-resultado-claro150` | La aplicación parece un formulario largo que se lee de arriba abajo, cuando debería ser un espacio de trabajo. | Tres paneles fijos: navegación, documento e inspector (Ulysses, Craft, iA Writer con su panel de revisión, el panel de detalles de Notion). El documento ocupa el centro desde el primer píxel. |
| A11 | **La jerarquía tipográfica es plana.** Seis o siete rótulos en negrita de 15 px seguidos («Resumen del libro», «Capítulos más sospechosos», «Capítulos», «Tu texto», «Nivel de análisis») y mucho texto gris de 14 px. | `06b-…`, `03-…` | Si todo pesa igual, no se sabe qué leer. La sensación es de documentación. | Tres niveles claros (título de vista, rótulo de grupo y cuerpo), con los rótulos de grupo menores y en gris, y menos rótulos. |
| A12 | **Fichas de libro con raya de color a la izquierda** y la capa en minúsculas verdes («moderna»). | `21b-…`, `21-biblioteca-libros-papel` | Parecen tarjetas de Trello o de Material Lite de 2015. Además, «moderna» no dice nada a un autor. | Portadas generadas (el lomo o la cubierta con título y autor, tal como pedía la dirección visual) o filas de lista con una pastilla de tipo. |
| A13 | **La paleta.** Papel `#F7F7F4`, tinta `#2F4BA0` y rojo `#C0182D` forman una combinación conservadora, de Office 2013. El tema Papel (`#EDE4D0`) es justo el crema sepia que hoy se asocia a lo generado. En oscuro, el botón principal sale lavanda claro con texto oscuro y parece desactivado. | `07-fragmento-oscuro`, `21-…-papel` | El azul tinta sobre gris cálido, sin neutros fríos ni capas, sabe a «papelería». | Neutros puros por capas, un único acento (el de Windows o uno propio más vivo) y el rojo reservado a la sospecha. En oscuro, el acento relleno con texto blanco. |
| A14 | **Iconos y marca.** Iconos de 22 px en gris con trazo de 1,6 px y sin estado relleno al estar seleccionados. El logo es un documento con un acento circunflejo rojo y la marca va en serifa. | barra lateral | Son correctos pero tímidos. Al plegarse la barra (150 %) solo quedan cinco dibujos grises casi iguales. | Fluent: 20 px, trazo de 1,5 y la versión rellena para la sección activa. Marca en sans con un símbolo propio más reconocible. |

Lo que **no** envejece y conviene conservar: el lápiz rojo solo para la sospecha, la hoja blanca del manuscrito, el subrayado de trazo irregular, la llamada ‸ del margen, los cinco temas, el foco visible y el tamaño de texto.

## 2. Tres direcciones modernas

1. **«Fluent nativo»**: que parezca una aplicación de Windows 11 hecha por Microsoft. *Cambia:* base Mica tintada con capa de contenido de 8 px, Segoe UI Variable en toda la interfaz, botones *Standard*/*Subtle*, el acento del sistema, barra de navegación tipo *NavigationView* con indicador en píldora, InfoBar e inspector a la derecha. La serifa queda solo en el manuscrito.
2. **«Estudio de escritura»** (iA Writer, Ulysses, Craft): el documento en el centro y la interfaz casi invisible. *Cambia:* la hoja va centrada sobre una mesa gris suave, con sombra amplia. El veredicto se reduce a una pastilla fija encima de la hoja («Mixto · 51 %») que se despliega. Las marcas funcionan como comentarios en el margen, como en Google Docs o Craft. Las acciones van en una cápsula flotante sobre la hoja y la explicación en un inspector que se abre al pulsar. Libro, capítulos y fragmentos pasan a una tabla de contenidos lateral.
3. **«Herramienta de precisión»** (Linear, Arc): oscura por defecto, densa y monocroma, con un solo acento. *Cambia:* sans compacta, listas en filas, paleta de órdenes con Ctrl+K, cifras grandes en negrita y atajos visibles. Es muy actual, pero se aleja del público (autores mayores de 50 y no técnicos) y del concepto editorial.

**Recomendación: la 2 sobre los materiales de la 1.** Es decir, «Estudio de escritura» con piel Fluent: Mica, radios de 8 px, botones neutros y Segoe UI Variable en la interfaz. Conserva lo memorable (la hoja con lápiz rojo), resuelve de golpe A1, A4, A9, A10 y A11 porque el documento pasa al centro, y se siente como en casa en Windows 11 sin parecer una plantilla. En concreto:

- **Serifa** solo en la hoja y en la cifra del veredicto. Títulos de vista en Segoe UI Variable Display seminegrita, 28 px.
- **Superficies:** `--base` `#F3F3F3` / `#202020` (barra y mesa), `--capa` `#FFFFFF` / `#2B2B2B` con radio de 8 px y trazo `rgba(0,0,0,.06)`, y la hoja con sombra `0 2px 6px rgba(0,0,0,.04), 0 12px 32px rgba(0,0,0,.06)`.
- **Botones:** uno de acento por pantalla y el resto neutros rellenos (`rgba(0,0,0,.04)`, radio de 4 px). Anterior y Siguiente pasan a iconos con texto emergente. Deshacer solo aparece cuando hay algo que deshacer.
- **Tipómetro:** pista de 10 px en tres tramos rotulados «Suena humano · Mezcla · Suena a máquina», con la aguja en pastilla y la cifra al lado.
- **Fuera:** trazos discontinuos, cadenas con punto medio, enlaces subrayados como acciones y la barra de progreso nativa.

## 3. El resto de la auditoría (breve)

### Alta

| Problema | Captura | Arreglo |
|---|---|---|
| A 1440×900 el botón **Analizar** queda bajo el pliegue. El error (texto vacío o «Formato no admitido: .rtf») aparece debajo de él, sin que se vea. | `03-error-vacio-claro`, `24-error-archivo-claro`, `24b-…` | Fijar abajo una barra de acción con nivel y Analizar. El error va junto al campo y se lleva a la vista. Limitar la altura del área de texto. |
| **Veredicto ambiguo y repetido.** «51 %» sale tres veces (resumen, tipómetro y ventana de Resultados). El tipómetro es del libro, pero está entre la tira de capítulos y «Capítulo I · 1 de 3», y parece del capítulo, que en realidad tiene 54 %. En el análisis completo hay tres cifras sin conciliar (detector 51, Pangram 68, Claude «mixto»). | `06b-…`, `11b-…`, `R1b-…` | Un único encabezado de libro con una frase («Tu libro suena a mezcla: 2 de 9 párrafos parecen de máquina»). La cifra del capítulo, en la cabecera de la hoja. Las fuentes, en un desplegable «Cómo se ha calculado». |
| **El rojo pierde valor.** Se usa en 54 % y 60 % en las fichas de capítulo cuando el veredicto es «Mixto», en las explicaciones enteras de la lista de Resultados y en casi todas las frases subrayadas del análisis completo. Rompe el principio 2. | `06-…`, `11b-…`, `R1b-…` | Rojo solo para «alto». «Medio» en ámbar o grafito. Las explicaciones en texto normal. Subrayar el tramo, no la frase entera, y solo a partir de la intensidad 2. |
| **La ventana de Resultados se abre sola** y la principal pierde el panel del fragmento y el resumen. Coordinar dos ventanas confunde a un usuario no técnico. | `07-fragmento-claro` frente a `07b-…` y `R1b-…` | Inspector dentro de la ventana principal. «Ver resultados en otra ventana» queda como opción para quien tenga dos pantallas. |
| **El texto analizado empieza hacia y≈840 px**, y a 150 % del sistema o con el texto «Muy grande» la primera pantalla es solo interfaz. | `06-resultado-claro150`, `25-texto150-corrector-claro` | Ver la recomendación: documento al centro y resumen plegado. |

### Media

- **Analizando** (`05-…`): solo dice «Analizando 1 bloque…» sobre una barra nativa, sin tiempo estimado ni Cancelar. Faltan el número de bloques, una estimación y un botón Cancelar.
- **Confirmar el análisis completo** (`09-…`): hay dos botones principales a la vez («Confirmar y analizar» y «Analizar») y el coste se repite dos veces. Al confirmar, el botón Analizar debería ser el que confirma.
- **Jerga en las explicaciones:** «El 60 % del peso viene de la uniformidad de las frases y el 25 % de la pobreza de vocabulario», «Grupo de párrafos medido por el detector propio», «cifras sin hallazgo», «Base de referencia pequeña», «capa», «moderna», «IA de control», «Recalcular» y «Entrenar». Conviene decirlo como lo diría un editor («Las frases miden casi lo mismo; el vocabulario se repite»).
- **La leyenda** muestra cinco tipos de subrayado aunque el análisis rápido no tenga ninguno (`06b-…`). Debería mostrar solo los que aparecen.
- **Porcentaje en el margen de cada párrafo**, incluso con 27 %. Es ruido: basta con ocultarlo por debajo del umbral, o dejarlo en gris claro y sin ‸.
- **Biblioteca tras añadir** (`21b-…`): la tabla del lote se queda con casillas desactivadas, el aviso «Lote terminado» y el botón principal activo. Debería plegarse con «5 libros añadidos». Los campos de año salen vacíos sin explicar por qué.
- **Rasgos de IA** (`14-…`): la cabecera es un muro de 30 enlaces. Mejor tarjetas o una tabla de contenidos lateral fija.
- **El Juez es igual que el Corrector** (`13-…`): «Exportar PDF», que es lo que se viene a hacer aquí, es un botón secundario más entre otros. En el Juez, PDF debe ser la acción principal y la vista debe tener aire de informe.
- **El error de formato es seco** («Formato no admitido: .rtf»). Mejor: «Detectame no lee archivos .rtf. Guárdalo como .docx o .txt desde tu procesador de textos.»

### Baja

- «Capítulos más sospechosos»: líneas demasiado separadas (48 px); mejor filas.
- En oscuro, el botón principal lavanda con texto oscuro parece desactivado (`07-fragmento-oscuro`).
- A 150 %, la barra plegada en iconos no rotula la sección activa (`06-resultado-claro150`).
- «Texto nuevo» y «Quitar libro» usan `confirm()` del sistema. Sigue pendiente un diálogo propio con Deshacer.
- La banda amarilla de demostración se queda fija en todas las vistas. Bastaría una etiqueta en la barra lateral.
- Ajustes (`17-…`) y los textos legales (`18-…`) están bien resueltos. Solo heredan A1, A2 y A6.
- Alto contraste (`06-resultado-contraste`) y Papel funcionan y son legibles. No se han encontrado problemas de contraste nuevos.

## 4. Lista previa a la entrega (pro-rules), resumen

- **Cumple:** contraste del texto en los cuatro temas, foco visible, zonas de pulsación de 44 px, sin emojis como iconos, un solo estilo de icono, tokens semánticos por tema y reducción de movimiento.
- **No cumple o a medias:** separación visible de capas en claro (A4); estado desactivado que no confunda (A3); un solo botón principal por pantalla (confirmación del completo); errores junto al campo y a la vista (Alta 1); el color no es el único indicador en las fichas de capítulo (el rojo es lo único que distingue 54 %, sin palabra).

---

*Datos de la prueba:* solo texto y libros sintéticos escritos para esta revisión, en una carpeta temporal que se borró al terminar. No se tocaron los datos reales ni el puerto 8765.
