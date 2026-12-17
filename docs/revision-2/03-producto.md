# Revisión 2 · 03 — Producto, mercado y prioridades

1 de diciembre de 2026 · versión revisada: Detectame 2.1 (commit `a8c266b`)

Qué he hecho: leer el README, el diseño, el manual de instalación, la revisión anterior (resumen y venta) y la página
principal, y buscar en la web qué venden los competidores, qué usan los escritores y qué está pasando con la IA en
la edición en español. No he tocado el código ni la carpeta `corpus/`. Los precios son los publicados en las fechas
que se indican y cambian a menudo: compruébalos el día que fijes el tuyo.

---

## Resumen en seis frases

1. **El momento es bueno.** En octubre de 2026 *El País* midió con Pangram los superventas españoles (el 29 % de los
   títulos de 2025-2026 tenía rastro de IA, 0 % en los de 2019-2020) y destapó el caso de la novela premiada
   *Donde el agua trabaja*. Desde entonces, jurados, editoriales y autores hablan de esto a diario.
2. **Ese mismo caso es el aviso más serio.** La editorial revisó la novela, **ratificó el premio** y puso en duda que
   un detector «entrenado sobre todo en inglés» pueda juzgar obras en español. Una cifra sola no basta: hace falta
   explicar por qué, con qué base y con qué margen de error. Detectame ya hace eso. Es su ventaja.
3. **Qué tiene Detectame que no tienen los demás:** explica cada indicio con cifras frente a una base de literatura
   humana en español, funciona en el ordenador sin subir manuscritos inéditos y mide su propia tasa de falsos
   positivos. Ningún competidor que haya encontrado junta las tres cosas.
4. **Lo que más falta para venderlo a jurados y editoriales es el trabajo por lotes.** Un premio recibe más de 2.000
   manuscritos (Almadía, 2.204 de 22 países). Hoy Detectame analiza un texto cada vez.
5. **Lo que más frena al escritor es arrancar.** Reunir 200.000 palabras humanas y 30.000 de tres IA distintas
   antes de que el programa dé cifras fiables es mucho pedir. Hay que entregar una base de partida.
6. **Precio:** las herramientas de escritura se venden con pago único (Scrivener, 49 $; Atticus, 147 $) y los
   detectores, por suscripción (Pangram, 20 $/mes; GPTZero, desde 12,99 $/mes con pago anual). Propongo un pago único
   para el escritor y una licencia anual o por convocatoria para editoriales y concursos.

---

## 1. El mercado

### 1.1. Detectores de IA

| Producto | Precio de entrada | Español | Qué da | ¿Local? |
|---|---|---|---|---|
| **Pangram** | Gratis con límite; Individual 20 $/mes (15 $ con pago anual), 300.000 palabras/mes; Professional 65 $/mes; API: Pangram 4 a 0,05 $ por 100 palabras, Pangram 3 a 0,05 $ por 1.000 | Sí (multilingüe) | Porcentaje global y por tramo. Pocas explicaciones. Extensión para Chrome y Google Docs | No |
| **GPTZero** | Gratis 10.000 palabras/mes; Premium 12,99 $/mes con pago anual (300.000 palabras); Professional 24,99 $/mes con pago anual, lotes de 250 archivos | Sí, en planes de pago | Resaltado por frase, «AI Vocabulary», informe descargable, complemento de Word, extensión de Chrome, *Writing Replay* (cómo se escribió un documento de Google) | No |
| **Originality.ai** | Pro 14,95 $/mes (12,95 $ con pago anual), 200.000 palabras; Enterprise 179 $/mes | Sí | IA + plagio + legibilidad. Pensado para webs y agencias | No |
| **Copyleaks** | Personal 16,99 $/mes (13,99 $ con pago anual); Pro 99,99 $/mes | Sí (30+ idiomas) | IA + plagio en muchos idiomas. En su propia prueba, 99,85 % de aciertos con texto humano en español | No |
| **Turnitin** | Solo para centros educativos | Sí (modelo actualizado el 5-5-2026) | Porcentaje para profesores. Clarity registra el proceso de escritura del alumno | No |
| **Winston AI** | Essential 18 $/mes (10 $ con pago anual) | Sí | IA, plagio, OCR, informes | No |

Fuentes: [Pangram, página multilingüe y precios](https://www.pangram.com/solutions/multilingual) y
[reseña de Siege Media con la tabla de planes](https://www.siegemedia.com/creation/pangram-review) (consultadas el
1-12-2026); [GPTZero, precios](https://gptzero.me/pricing) (1-12-2026) y
[complemento de Word](https://gptzero.me/office-word); [Originality.ai, precios](https://originality.ai/pricing)
(1-12-2026); [comparativa de precios de Eyesift, comprobada el 11-6-2026](https://www.eyesift.com/blog/ai-detector-pricing-2026/)
para Copyleaks y Winston; [novedades de Turnitin](https://guides.turnitin.com/hc/en-us/articles/29645383597965-Turnitin-product-updates)
(entradas del 5-5-2026 y del 6-10-2026); cifras de Copyleaks en español recogidas en
[la comparativa de Studera](https://www.studera.ai/es/recursos/mejor-detector-de-ia) (2026).

**Lo que dice la investigación independiente sobre el español:** un estudio con 180 textos en español (UAB, UB y
un laboratorio de lingüística forense, revista *Intelética*, 2025) encontró que Copyleaks marcaba como IA 7 de 30
cartas humanas, Originality.ai 3 y GPTZero 1, y que **ninguno era fiable con textos mezclados** de persona e IA
([resumen y enlace al estudio en Studytexter, consultado el 3-11-2026](https://www.studytexter.com/es/trabajo-academico/mejor-detector-de-ia)).
La muestra es pequeña, pero confirma lo que temen los autores: en español los falsos positivos existen y varían
mucho de una herramienta a otra.

**Conclusión:** todos venden «un número» desde un servidor en EE. UU. y casi todos apuntan a la educación. Nadie
vende un detector para literatura en español que explique con cifras frente a libros humanos y que funcione sin
subir el texto.

### 1.2. Herramientas que usan los escritores

| Producto | Precio | Modelo de cobro | Nota |
|---|---|---|---|
| Scrivener 3 | 49 $ | Pago único | El estándar para novela larga |
| Atticus | 147 $ | Pago único | Maquetación de libro y ebook |
| Ulysses | 5,99 $/mes o 49,99 $/año | Suscripción | Solo Mac e iPad |
| ProWritingAid | Premium 120 $/año o 399 $ de por vida; el análisis del manuscrito se paga aparte | Suscripción o pago único | Corrector de estilo en inglés sobre todo |
| Sudowrite | 10-44 $/mes con pago anual (19-59 $/mes mensual) | Suscripción con créditos | Escribe con IA; en inglés |
| LanguageTool | Premium entre unos 5 y 25 $/mes según plan | Suscripción | Corrector en español con complemento de Word |

Fuentes: [comparativa de Laterpress, 2026](https://www.laterpress.com/comparisons/writing-software-compared);
[ProWritingAid, precios en Chapter, septiembre de 2026](https://blog.chapter.pub/prowritingaid-pricing/);
[Sudowrite, precios comprobados el 9-11-2026](https://www.activepieces.com/blog/sudowrite-pricing-2026-which-plan-should-you-get);
[LanguageTool en Writer's Toolbelt, 27-10-2026](https://writerstoolbelt.com/tools/languagetool).

**Lo que enseña:**

- El escritor está acostumbrado a **pagar una vez** por su herramienta principal y desconfía de las suscripciones.
- Muchos novelistas usan **Mac** (Scrivener tiene versión Mac; Ulysses solo existe en Mac). Detectame solo funciona
  en Windows. Es una limitación de mercado que hay que decir en la web.
- El trabajo real de un editor se hace en **Word con comentarios y control de cambios**. Lo que no vuelva a Word se
  queda fuera del flujo.

### 1.3. Qué está pasando en la edición en español

- **El estudio de *El País* (13-10-2026).** 119 libros populares de 2025-2026, tres extractos de 1.000 palabras cada
  uno con Pangram 4: el 29 % tenía algún rastro de IA y 13 superaban el 50 %. Todos los «mayoritariamente IA» eran
  **autopublicados**. En los de editorial, ninguno pasaba del 50 %; en los premiados, ninguno pasaba del 10 %. En el
  grupo de control de 2019-2020, ninguno. Miguel Aguilar (Penguin Random House) resumió la regla de su casa: todo
  tiene que empezar y terminar en una persona.
  ([El País en inglés, 13-10-2026](https://english.elpais.com/technology/2026-10-13/how-much-ai-is-in-spains-bestselling-books.html))
- **El caso *Donde el agua trabaja* (octubre-noviembre de 2026).** Novela ganadora del I Premio Internacional de
  Novela Breve Almadía-Ventosa Arrufat (20.000 €), elegida entre 2.204 manuscritos. *El País* la pasó entera por
  Pangram 4.1 (unas 26.000 palabras) y le salió un 99 % de IA. La editorial suspendió las presentaciones; el autor lo
  negó y ofreció sus materiales de trabajo
  ([El País, 23-10-2026](https://elpais.com/cultura/2026-10-23/una-herramienta-de-deteccion-atribuye-a-la-ia-el-99-de-la-novela-premiada-donde-el-agua-trabaja-de-david-silva-rojas.html)).
  El 6-11-2026 Almadía **ratificó el premio**. Según su comunicado, el resultado de un detector no basta para saber
  cómo se escribió una obra, cuestionó dar esa autoridad a una empresa extranjera con algoritmos entrenados sobre
  todo en inglés, advirtió que el miedo a la máquina puede condicionar la escritura y pidió una disculpa al periódico
  ([Wired en español, 6-11-2026](https://es.wired.com/articulos/almadia-ratifica-el-premio-a-donde-el-agua-trabaja-y-cuestiona-la-autoridad-de-la-ia-para-evaluar-obras-literarias);
  [El Economista, 6-11-2026](https://www.eleconomista.com.mx/arteseideas/almadia-ratifica-premio-revisar-novela-senalada-ia-20261106-842560.html)).
- **El caso Boréal (Quebec, octubre de 2026).** Lo que decidió no fue un porcentaje, sino un examen de **versiones del
  manuscrito y de los metadatos** de los documentos, donde aparecieron marcas de IA
  ([Letralia, 24-10-2026](https://letralia.com/noticias/2026/10/24/almadia-suspende-presentaciones/)).
- **Los jurados ya lo ven a diario.** Espido Freire escribió que, como jurado, las novelas hechas en parte o del todo
  con IA se han vuelto habituales en los premios del último año
  ([El País, 24-10-2026](https://elpais.com/cultura/2026-10-24/el-caso-de-la-novela-galardonada-y-presuntamente-escrita-por-ia-abre-el-debate-sobre-los-filtros-ante-obras-ineditas.html)).
- **Las bases de los concursos ya prohíben la IA,** pero no dicen cómo se comprueba:
  - el Concurso del Libro Sonorense 2026 prohíbe la IA generativa en la creación total o parcial
    ([ISC Sonora](https://isc.sonora.gob.mx/anteriores/bases-para-participar-en-el-concurso-del-libro-sonorense-2026));
  - el Certamen de Creadores por la Libertad y la Paz 2026 la prohíbe en la redacción, la estructura o la concepción
    ([Fundación Alberto Jiménez-Becerril](https://fundacionalbertojimenez-becerril.org/bases-xvi-certamen-de-creadores-por-la-libertad-y-la-paz/));
  - otras bases castigan con la descalificación automática incluso el uso «auxiliar o no declarado»
    ([concurso de novela de Frikiing Days Andorra](https://frikiing.com/_assets/3d91554479a3/Bases-Legales-Concurso-Novela.pdf));
  - el anuncio del Premio Alfaguara 2026 que circula en redes habla de una declaración jurada firmada sobre el uso de
    IA (no lo he comprobado en las bases oficiales).
- **Sellos de autoría humana.** En EE. UU., la Authors Guild abrió el 2-3-2026 su certificación «Human Authored» a
  todos los autores (10 $ por título para no socios), basada en una declaración, sin detector
  ([Authors Guild](https://authorsguild.org/news/human-authored-certification-expands-to-all-authors/)). En España ha
  nacido el **Sello Veracitas**: filtro automático con detectores, revisión humana y declaración jurada del autor, con
  un código QR que lleva al análisis
  ([Navarra Capital, 1-9-2026](https://navarracapital.es/el-futurista-navarro-john-fernandez-cocreador-de-un-sello-que-detecta-el-uso-de-la-ia-en-los-libros/)).
  Es un posible socio o cliente, no un rival.

### 1.4. Qué necesita cada comprador (deducido de lo anterior)

| Comprador | Qué necesita | Qué teme |
|---|---|---|
| **Jurado o concurso** | Cribar cientos o miles de manuscritos sin pagar miles de euros, sin sacar inéditos de su ordenador y con pruebas que aguanten una polémica pública | Premiar una obra de IA… o acusar en falso a un autor y acabar en la prensa |
| **Editorial** | Un primer filtro en el envío de manuscritos y, sobre todo, algo con lo que **hablar con el autor**: pasajes, cifras y margen de error | Dañar la relación con sus autores; la confidencialidad de lo inédito |
| **Novelista** | Saber si su texto «suena a máquina» antes de mandarlo a un concurso y poder **demostrar su autoría** si le acusan | Que un detector le acuse en falso; que la herramienta le obligue a escribir de otra manera |
| **Corrector o agencia literaria** | Un informe que pueda entregar al cliente, en Word | Equivocarse ante el cliente |

---

## 2. Posicionamiento

### 2.1. Lo que Detectame hace y los demás no

1. **Explica con cifras frente a literatura humana en español.** No dice «suena a IA», sino «solo el 1 % de los
   párrafos de tu base es tan uniforme». Es justo la respuesta a la crítica de Almadía: se puede comprobar, se puede
   discutir y no depende de un modelo entrenado en inglés.
2. **Es local.** Los manuscritos inéditos no salen del ordenador en el modo rápido. Para un concurso que recibe 2.000
   obras y promete confidencialidad en sus bases, eso pesa mucho. Además, encaja con el RGPD.
3. **Mide su propio error y lo enseña.** Dice cuántos párrafos humanos confunde con IA y separa los indicios que solo
   ve Claude. Los demás dan una cifra de precisión general hecha con sus propios datos.
4. **Pensado para literatura.** Respeta el estilo (solo cuenta la rareza hacia el lado de la IA), entiende capítulos
   y lee libros enteros en EPUB.
5. **Cuesta casi nada por uso.** El modo rápido es gratis. Con un premio de 2.204 manuscritos de unas 40.000 palabras
   (las bases piden entre 30.000 y 50.000), pasarlo todo por la API de Pangram 4 costaría unos 44.000 $ y por
   Pangram 3 unos 4.400 $ (cálculo mío con los precios de la API citados arriba). Con Detectame, el cribado local es
   gratis y solo se mandan a Pangram o a Claude los finalistas.

### 2.2. Frase de venta propuesta

> **Detectame: el detector de IA para literatura en español que explica por qué.** Compara tu texto con libros
> escritos por personas, te enseña cada indicio con cifras y su margen de error, y funciona en tu ordenador: tus
> manuscritos no se suben a ningún servidor.

Para jurados:

> Criba todos los manuscritos de tu convocatoria en tu ordenador, sin pagar por palabra y sin sacar los inéditos de
> casa. Para los que destaquen, un informe con pasajes, cifras y margen de error con el que hablar con el autor antes
> de decidir.

Lo que **no** hay que decir nunca (además de lo ya dicho en la revisión 06): «pilla a los tramposos», «desenmascara»,
«99 % de precisión», «más fiable que Pangram». Detectame no compite con Pangram en el número; compite en la
explicación, la privacidad y el español.

### 2.3. Puntos débiles que hay que asumir

- **El detector propio vale lo que vale la base de cada usuario.** Con una base pobre, el veredicto será pobre. Es
  honrado decirlo, pero hay que reducir ese riesgo con una base de partida (ver 4.1).
- **Solo Windows.** Muchos novelistas trabajan en Mac.
- **Depende de Anthropic** para las explicaciones con palabras y las propuestas de reescritura, y de que el usuario se
  cree una cuenta de pago en su consola. Es una barrera para quien no es técnico.
- **El Corrector puede parecer un «humanizador».** El nombre «Propuestas de reescritura» ya ayuda. Falta el control
  inverso: que el autor pueda decir «esto es mío, no me lo marques» (ver 4.4).

---

## 3. Funciones nuevas: cuáles tienen sentido

Valor: para los compradores de arriba. Esfuerzo: **S** (días), **M** (una o dos semanas), **L** (un mes o más).

### 3.1. Juez por lotes para concursos y editoriales — valor muy alto · esfuerzo M

Lo que pide el caso Almadía: 2.204 manuscritos.

- Soltar una carpeta con todos los manuscritos y analizarlos en **modo rápido**, varios a la vez, en segundo plano.
- Una **tabla ordenada**: título o código, palabras, veredicto del detector propio, capítulos más sospechosos y
  número de indicios por 1.000 palabras. Se puede ordenar y filtrar.
- **Exportar la tabla** a CSV o Excel para el acta del jurado.
- Un segundo paso solo para los elegidos: análisis completo con Claude y, si hay clave, Pangram, con un **tope de
  gasto** antes de empezar.
- **Plicas:** muchos premios son anónimos (el manuscrito lleva un lema). La tabla debe trabajar con el nombre del
  archivo o el lema y no pedir autor.
- **Manuscritos repetidos:** la base ya calcula una huella de cada libro. Avisar si dos envíos son el mismo texto o
  casi el mismo cuesta poco y los concursos lo agradecen.

Requiere antes las mejoras de velocidad de la revisión 05 (análisis rápido 2,6 veces más deprisa).

### 3.2. Expediente de autoría del escritor: versiones e historial — valor alto · esfuerzo M

Lo que decidió el caso Boréal fueron las versiones del manuscrito. Lo que ofreció el autor de Almadía para
defenderse fueron sus materiales de trabajo. El novelista necesita poder **demostrar su proceso**.

- **Comparar dos versiones** de un manuscrito: qué capítulos cambiaron, cómo se movieron las cifras y qué pasajes
  dejaron de estar marcados. Es útil también para el propio trabajo de corrección.
- **Historial por capítulo**, solo si el autor lo activa: guarda la fecha, la huella del texto y las cifras de cada
  análisis, **sin el texto**. Hoy Detectame no guarda historial a propósito: hay que mantener ese principio por
  defecto.
- **Exportar un «expediente de autoría»** en PDF: fechas, huellas, evolución de las cifras por versión y una nota
  honrada de lo que prueba y lo que no. Detectame no puede certificar autoría, pero sí ordenar las pruebas del proceso.

### 3.3. DOCX anotado con comentarios — valor alto · esfuerzo M

Para editores, correctores y agencias. Devolver el manuscrito en Word con cada pasaje marcado como **comentario de
Word** («Inicios repetidos: 6 de 8 frases empiezan igual; en tu base, el 1 % de los párrafos»). El editor lo reenvía
al autor sin cambiar de programa. `python-docx` ya está en el proyecto; las versiones recientes permiten añadir
comentarios (hay que comprobarlo con la versión instalada). No hay que tocar el texto del autor: solo comentarios.

### 3.4. Informe para el autor — valor alto · esfuerzo S

El PDF del Juez está pensado para quien juzga. Falta una versión **para enviar al autor**: tono neutro, los pasajes,
las cifras, el margen de error, qué significa y qué no, y una línea que le invite a explicar su proceso. Es lo que
piden las normas de Anthropic (avisar a la persona) y lo que habría evitado parte de la polémica de Almadía.

### 3.5. Variedades del español — valor alto para Latinoamérica · esfuerzo S, luego M

El caso más sonado del año es de una editorial mexicana, un autor peruano y un jurado latinoamericano. Hoy el filtro
de sentido de las propuestas de reescritura pregunta si el texto es «español de España natural». Eso castiga a un
autor mexicano o argentino.

- **Ahora (S):** elegir la variedad del autor en Ajustes (España, México, Río de la Plata, Andes, Caribe, otra) y
  pasarla a Claude en las explicaciones y las propuestas. Revisar `rasgos.yaml` por si algún giro es normal en una
  variedad y raro en otra.
- **Siguiente (M):** etiquetar cada libro de la base con su variedad y dar percentiles también por variedad, como ya
  se hace por capa («en novela rioplatense, el 2 %»).

### 3.6. Metadatos del archivo como indicio — valor medio-alto para jurados · esfuerzo S

Un DOCX guarda qué programa lo creó, cuántas veces se guardó y el tiempo total de edición. En el caso Boréal, los
metadatos fueron decisivos. Mostrarlos en el Juez, como **dato aparte y no como prueba** («creado con…, 3 revisiones,
12 minutos de edición»), con la advertencia de que se pueden borrar o falsear y de que copiar y pegar entre programas
los cambia. No se envían a nadie.

### 3.7. Garantías de privacidad verificables — valor alto · esfuerzo S

Es el argumento de venta frente a todos los demás. Hay que hacerlo visible:

- un interruptor **«Sin conexión»** que impida cualquier llamada a Anthropic o Pangram, con un indicador permanente
  de qué está activado;
- en el modo completo, decir antes de enviar **a quién** va y **cuántas palabras**, cosa que ya se hace en parte;
- opción de **sustituir los nombres propios** por marcas antes de enviar a Claude (útil con manuscritos ajenos);
- una página de la web que explique en llano qué sale y qué no, con la frase «Detectame no tiene servidor».

### 3.8. Perfil de estilo del autor a lo largo del tiempo — valor medio · esfuerzo M

`voz.py` ya calcula un perfil de voz para las propuestas de reescritura. Enseñárselo al autor («tus frases miden de
media 14 palabras; nunca usas "cabe destacar"») y ver cómo cambia de un libro a otro es bonito y fideliza. Pero no
ayuda a vender a jurados ni editoriales. Más adelante.

### 3.9. Integración con Word y Scrivener — valor medio · esfuerzo L

- Un **complemento de Word** como el de GPTZero exige otra tecnología (Office.js), una conexión segura con el servidor
  local y pasar la revisión de la tienda de Microsoft. Mucho esfuerzo. Con el DOCX anotado (3.3) se cubre el 80 % de
  la necesidad.
- **Scrivener** no tiene complementos. Basta con aceptar lo que exporta (DOCX y RTF) y explicarlo en el manual.
  Leer directamente un proyecto `.scriv` (una carpeta de archivos RTF) es posible, pero puede esperar.

### 3.10. Plagio — no

No tiene sentido aquí:

- exige comparar con un índice enorme de textos de internet y de libros, es decir, un servidor y licencias;
- rompe el «todo en tu ordenador»;
- Copyleaks, Originality y Pangram ya lo venden;
- el diseño lo dejó fuera a propósito.

Lo único razonable es lo de 3.1: avisar de manuscritos repetidos dentro de un mismo lote.

### 3.11. Versión para Mac — valor alto · esfuerzo L

pywebview y PyInstaller funcionan en macOS, pero hay que compilar en una máquina Mac (GitHub Actions lo permite),
firmar y notarizar con una cuenta de desarrollador de Apple (99 $ al año) y probar en Mac. No es para ya, pero
conviene preguntar a los primeros compradores qué sistema usan.

---

## 4. Mejoras de lo que ya existe

### 4.1. Una base de partida que funcione desde el primer minuto — valor muy alto · esfuerzo M

Es el mayor obstáculo. Hoy el comprador abre el programa y, hasta reunir 200.000 palabras humanas y 30.000 de tres
IA, las cifras «aún no son fiables» y no puede entrenar el detector.

La base **solo guarda cifras, no texto**. Por eso se puede entregar una base ya hecha:

- **Clásicos en dominio público** (Galdós, Clarín, Pardo Bazán, Baroja, Cervantes… y autores latinoamericanos en
  dominio público) medidos de antemano, con su capa y su variedad.
- **Textos de IA de control de varias casas** (Claude, ChatGPT, Gemini, otras) generados con cuentas propias, para
  cumplir el mínimo de tres modelos. Hay que revisar las condiciones de cada proveedor sobre la propiedad de lo
  generado, como ya se hizo con Anthropic.
- Un **detector de partida** entrenado con eso, marcado claramente como «de partida».

Ojo con dos cosas:

- con solo clásicos, el detector puede aprender «antiguo = humano»; el diseño ya lo vigila con pesos por capa, pero
  hay que decir en pantalla que la base de partida es de época y que conviene añadir novela moderna y libros propios;
- incluir cifras de **novela moderna con derechos**, aunque no lleve el texto, es una pregunta para el abogado. Al
  principio, solo dominio público.

### 4.2. Un veredicto más claro — valor alto · esfuerzo S

- Que el veredicto se lea primero en palabras («Pocas señales de IA», «Señales mezcladas», «Muchas señales de IA») y
  después en cifra, con su **margen de error al lado**, no en otra pantalla.
- Una **zona gris** explícita: entre, por ejemplo, el 30 % y el 70 %, decir «no se puede concluir» en vez de dar un
  número que parece preciso.
- Avisar cuando el texto es **demasiado corto** para opinar: todos los detectores fallan más con pocas palabras.
- Un **mapa del libro**: una barra por capítulo con su intensidad. Ya hay índice con porcentajes; verlo de un vistazo
  ayuda al jurado.
- En el Juez, una casilla de **pasos antes de decidir**: segunda opinión, informe al autor, petición de borradores.
  Convierte el uso responsable en algo práctico y protege al vendedor si hay polémica.

### 4.3. Confianza y calibración — valor alto · esfuerzo M

- **Fijar el umbral por falsos positivos, no al 50 %.** Que el usuario elija «quiero que confunda como mucho 1 de
  cada 100 párrafos humanos» y el programa ajuste el corte con la validación cruzada que ya hace. Es como trabajan
  Turnitin y Pangram, que prefieren dejar escapar algo de IA antes que acusar en falso.
- **Una ficha de calibración** de la base: cuántas palabras por capa y por variedad, qué falta, cuántas IA y cuáles,
  y un aviso si la base está desequilibrada («todo son clásicos del siglo XIX»).
- **Una prueba con textos conocidos** que trae el programa: unos fragmentos humanos de dominio público y otros de IA
  que no estén en la base, con el resultado a la vista. El comprador comprueba en un minuto que funciona.
- Decir **qué versión del detector y de la base** se usó en cada informe. Si alguien discute el informe un año
  después, hay que poder saber con qué se hizo.

### 4.4. Proteger el estilo del autor — valor alto · esfuerzo S

Almadía alertó de que el miedo a la máquina puede acabar condicionando la escritura. Detectame debe estar del lado del
autor:

- botón **«Esto es estilo mío»** sobre un rasgo o un pasaje: deja de marcarse en sus textos y se tiene en cuenta en su
  perfil;
- en las propuestas de reescritura, una frase visible: «Si este pasaje es como tú escribes, déjalo». No toda marca hay
  que corregirla.

### 4.5. Arranque y alta de claves — valor alto · esfuerzo S

- Una **guía de primeros pasos** con tres caminos: «Solo quiero probar» (base de partida, sin claves), «Quiero
  explicaciones con palabras» (clave de Anthropic, paso a paso, con capturas) y «Soy jurado o editorial» (lotes).
- Dar un **coste orientativo** en euros por novela y por convocatoria, comprobado con el modelo por defecto y las
  tarifas del momento. La revisión 06 ya pidió quitar la promesa de «menos de 1 €» si no se cumple.

### 4.6. Velocidad — valor alto para lotes · esfuerzo M

Las mejoras de la revisión 05 (abrir en 8-12 s en vez de 30 y el análisis rápido 2,6 veces más deprisa) pasan a ser
imprescindibles si se venden lotes: 2.000 manuscritos son unos 90 millones de palabras.

---

## 5. Precio orientativo

Referencias: Scrivener 49 $ (pago único), Atticus 147 $ (pago único), ProWritingAid 399 $ de por vida o 120 $ al año,
Pangram 180 $ al año, GPTZero Premium unos 156 $ al año con pago anual. El cliente de Detectame paga además Claude
aparte.

| Licencia | Para quién | Qué incluye | Precio orientativo |
|---|---|---|---|
| **Prueba** | Todos | Modo rápido con la base de partida, sin límite de tiempo; análisis completo con su propia clave hasta, por ejemplo, 10.000 palabras | Gratis |
| **Escritor** | Novelista | Corrector, Juez de un texto cada vez, expediente de autoría, 12 meses de actualizaciones | 49-69 € pago único; renovación de actualizaciones 19-25 € |
| **Editorial** | Editorial pequeña, agencia, corrector profesional | Todo lo anterior + lotes + DOCX anotado + informe para el autor, 3 equipos | 149-249 € al año |
| **Convocatoria** | Premio o concurso | Lotes sin límite durante una convocatoria (por ejemplo, 6 meses), varios jurados | 99-299 € por convocatoria según el número de manuscritos |

Por qué así:

- el escritor espera pagar una vez;
- la editorial y el concurso compran ahorro y tranquilidad: frente a pagar miles de dólares a una API por palabra, un
  precio fijo es fácil de aprobar;
- la licencia por convocatoria encaja con cómo se presupuestan los premios.

No he encontrado ningún producto que venda exactamente esto en español, así que no hay precio de referencia directo:
conviene probar con los cinco o diez primeros clientes antes de fijarlo.

---

## 6. Riesgos

| Riesgo | Qué puede pasar | Cómo reducirlo |
|---|---|---|
| **Acusación falsa con Detectame** | El próximo «caso Almadía» lleva el nombre de Detectame en la prensa | Zona gris, margen de error siempre visible, informe para el autor, pasos antes de decidir, nada de mensajes de «pillar» |
| **Base pobre del usuario** | Veredictos malos y mala fama | Base de partida, ficha de calibración, aviso de base desequilibrada, umbral por falsos positivos |
| **Que lo vean como humanizador** | Rechazo de Paddle o Stripe, conflicto con las normas de Anthropic, contradicción con el Juez | Mantener «Propuestas de reescritura» solo para textos propios, botón «Esto es estilo mío», nunca usar Pangram como oráculo |
| **Uso en educación** | Pasa a ser sistema de IA de alto riesgo en la UE desde el 2-12-2027 | No venderlo a centros ni anunciarlo para profesores (ya decidido) |
| **Un grande añade explicaciones en español** | GPTZero ya resalta frases y tiene «AI Vocabulary» | Competir en lo que ellos no harán: local, base humana propia, literatura, Word, lotes sin pago por palabra |
| **Dependencia de Anthropic y Pangram** | Cambios de precio, de condiciones o de API | El modo rápido funciona solo; el producto debe ser útil sin claves |
| **Solo Windows** | Se pierde a parte de los novelistas | Decirlo en la web; preguntar a los primeros clientes; Mac más adelante |
| **Libros obtenidos ilegalmente en la base** | Problemas de imagen | Ya cubierto: recomendar solo fuentes legales y decirlo en el EULA |

---

## 7. Lista priorizada

### Ahora (antes o justo después de empezar a vender)

| # | Qué | Para quién | Valor | Esfuerzo |
|---|---|---|---|---|
| 1 | **Base de partida** con clásicos en dominio público medidos, IA de control de tres casas y detector de partida (4.1) | Todos | Muy alto | M |
| 2 | **Veredicto más claro**: palabras primero, margen de error al lado, zona gris, aviso de texto corto (4.2) | Todos | Alto | S |
| 3 | **Informe para el autor** (3.4) y casilla de pasos antes de decidir en el Juez (4.2) | Jurados, editoriales | Alto | S |
| 4 | **Privacidad visible**: interruptor «Sin conexión», a quién va cada envío, sustituir nombres propios (3.7) | Todos | Alto | S |
| 5 | **Variedad del español** en Ajustes, que llegue a Claude y al filtro de sentido (3.5) | Autores latinoamericanos | Alto | S |
| 6 | **«Esto es estilo mío»** y frase de «no toda marca se corrige» (4.4) | Escritores | Alto | S |
| 7 | **Guía de primeros pasos** con tres caminos y coste en euros comprobado (4.5) | Todos | Alto | S |

### Siguiente (los primeros meses)

| # | Qué | Para quién | Valor | Esfuerzo |
|---|---|---|---|---|
| 8 | **Juez por lotes** con tabla, exportación, plicas, tope de gasto y aviso de repetidos (3.1), junto con las mejoras de velocidad (4.6) | Concursos, editoriales | Muy alto | M |
| 9 | **DOCX anotado** con comentarios de Word (3.3) | Editoriales, correctores | Alto | M |
| 10 | **Umbral por falsos positivos, ficha de calibración y prueba con textos conocidos** (4.3) | Todos | Alto | M |
| 11 | **Comparar dos versiones e historial por capítulo opcional**, con expediente de autoría en PDF (3.2) | Escritores | Alto | M |
| 12 | **Metadatos del DOCX** como dato aparte en el Juez (3.6) | Jurados | Medio-alto | S |
| 13 | **Percentiles por variedad** del español en la base (3.5) | Latinoamérica | Medio-alto | M |
| 14 | Licencias **Editorial** y **Convocatoria** en la tienda (5) | Ventas | Alto | S |

### Más adelante

| # | Qué | Valor | Esfuerzo |
|---|---|---|---|
| 15 | Versión para Mac (3.11) | Alto | L |
| 16 | Perfil de estilo del autor a lo largo del tiempo (3.8) | Medio | M |
| 17 | Leer proyectos de Scrivener directamente (3.9) | Medio | M |
| 18 | Complemento de Word (3.9) | Medio | L |
| 19 | Hablar con el Sello Veracitas u otros sellos de autoría humana como posibles socios (1.3) | Medio | S (no es código) |

### Descartado

- **Detección de plagio** contra internet o libros publicados (3.10).
- **Usar Pangram dentro de las propuestas de reescritura** para comprobar que «ya no se detecta» (revisión 06).

---

## Fuentes consultadas (1 de diciembre de 2026 salvo otra fecha)

Detectores:

- Pangram, detector multilingüe y precios: https://www.pangram.com/solutions/multilingual
- Siege Media, reseña de Pangram con tabla de planes (2026): https://www.siegemedia.com/creation/pangram-review
- GPTZero, precios: https://gptzero.me/pricing
- GPTZero, complemento de Word: https://gptzero.me/office-word
- Originality.ai, precios: https://originality.ai/pricing
- Eyesift, comparativa de precios de detectores (comprobada el 11-6-2026): https://www.eyesift.com/blog/ai-detector-pricing-2026/
- Turnitin, novedades del producto (5-5-2026, 18-8-2026 y 6-10-2026): https://guides.turnitin.com/hc/en-us/articles/29645383597965-Turnitin-product-updates
- Studera, comparativa de detectores con datos de Copyleaks en español y de Epoch AI (2026): https://www.studera.ai/es/recursos/mejor-detector-de-ia
- Studytexter, resumen del estudio de Queralt y otros (*Intelética*, 2025) sobre 180 textos en español (consultado el 3-11-2026): https://www.studytexter.com/es/trabajo-academico/mejor-detector-de-ia

Herramientas de escritura:

- Laterpress, comparativa de Scrivener, Atticus, Dabble y Ulysses (2026): https://www.laterpress.com/comparisons/writing-software-compared
- Chapter, precios de ProWritingAid (septiembre de 2026): https://blog.chapter.pub/prowritingaid-pricing/
- Activepieces, precios de Sudowrite (comprobados el 9-11-2026): https://www.activepieces.com/blog/sudowrite-pricing-2026-which-plan-should-you-get
- Writer's Toolbelt, LanguageTool (27-10-2026): https://writerstoolbelt.com/tools/languagetool

Edición y concursos en español:

- El País, «How much AI is in Spain's bestselling books?» (13-10-2026): https://english.elpais.com/technology/2026-10-13/how-much-ai-is-in-spains-bestselling-books.html
- El País, «La novela premiada "Donde el agua trabaja" está escrita por IA al 99 %, según el detector Pangram» (23-10-2026): https://elpais.com/cultura/2026-10-23/una-herramienta-de-deteccion-atribuye-a-la-ia-el-99-de-la-novela-premiada-donde-el-agua-trabaja-de-david-silva-rojas.html
- El País, «El caso de la novela galardonada… abre el debate sobre los filtros ante obras inéditas» (24-10-2026): https://elpais.com/cultura/2026-10-24/el-caso-de-la-novela-galardonada-y-presuntamente-escrita-por-ia-abre-el-debate-sobre-los-filtros-ante-obras-ineditas.html
- Letralia, Almadía suspende presentaciones; caso Boréal (24-10-2026): https://letralia.com/noticias/2026/10/24/almadia-suspende-presentaciones/
- Wired en español, Almadía ratifica el premio (6-11-2026): https://es.wired.com/articulos/almadia-ratifica-el-premio-a-donde-el-agua-trabaja-y-cuestiona-la-autoridad-de-la-ia-para-evaluar-obras-literarias
- El Economista, Almadía ratifica el premio (6-11-2026): https://www.eleconomista.com.mx/arteseideas/almadia-ratifica-premio-revisar-novela-senalada-ia-20261106-842560.html
- Bases del Concurso del Libro Sonorense 2026: https://isc.sonora.gob.mx/anteriores/bases-para-participar-en-el-concurso-del-libro-sonorense-2026
- Bases del XVI Certamen de Creadores por la Libertad y la Paz 2026: https://fundacionalbertojimenez-becerril.org/bases-xvi-certamen-de-creadores-por-la-libertad-y-la-paz/
- Bases del concurso de novela de Frikiing Days Andorra: https://frikiing.com/_assets/3d91554479a3/Bases-Legales-Concurso-Novela.pdf
- Authors Guild, ampliación de «Human Authored» (2-3-2026): https://authorsguild.org/news/human-authored-certification-expands-to-all-authors/
- Navarra Capital, Sello Veracitas (1-9-2026): https://navarracapital.es/el-futurista-navarro-john-fernandez-cocreador-de-un-sello-que-detecta-el-uso-de-la-ia-en-los-libros/
