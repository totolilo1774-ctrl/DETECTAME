# Revisión 06 — Qué hace falta para vender Detectame

Fecha de la revisión: 30 de noviembre de 2026. Rama `construccion`, commit `4e8b9d1`.

> **Esto no es asesoramiento legal ni fiscal.** Es una revisión técnica y práctica hecha leyendo el repositorio y las condiciones públicas de los proveedores en la fecha indicada. Antes de cobrar el primer euro, enseña este documento a un abogado especializado en software o propiedad intelectual y a tu gestor. Las condiciones de Anthropic, Pangram y las plataformas de pago cambian a menudo: vuelve a comprobarlas el día que lances.

---

## Resumen en cinco frases

1. Se puede vender, pero ahora mismo **el repositorio es público, no tiene archivo LICENSE y GitHub publica el instalador gratis** en cada versión. Eso hay que decidirlo antes que nada.
2. Las licencias de lo que va dentro del instalador **permiten venderlo**. No hay nada que obligue a regalar tu código, pero faltan los avisos de terceros (THIRD-PARTY-NOTICES) y hay que tratar con cuidado fpdf2 (LGPL) y el diccionario (GPL/LGPL/MPL).
3. Que cada usuario use **su propia clave de Anthropic** es buena idea legalmente: el contrato con Anthropic lo firma él. Pero las normas de uso de Anthropic (12-11-2026) **prohíben el plagio y piden supervisión humana cuando se decide si alguien ha cometido fraude académico**. Eso condiciona cómo anuncias el modo Juez y el humanizador.
4. El «humanizador» no debe anunciarse **nunca** como herramienta para engañar a detectores. Llamarlo y venderlo como «propuestas de reescritura para tu propio texto» protege la marca, el contrato con Anthropic y a ti.
5. Para cobrar desde España sin líos de IVA, usa una **plataforma que actúe como vendedor (merchant of record)**. **Lemon Squeezy ya no admite tiendas nuevas** (cerró las altas el 16-11-2026 y cierra del todo el 31-03-2027); las opciones son Paddle o Stripe Managed Payments.

---

## 1. Licencias

### 1.1. La licencia de tu propio programa

**Lo que hay:** no existe archivo `LICENSE`. El repositorio `totolilo1774-ctrl/detectame` es público y el flujo `.github/workflows/windows.yml` adjunta el instalador a cada *release* de GitHub (`softprops/action-gh-release`). El manual `docs/manual/instalar.md` manda descargarlo de ahí.

**Qué significa:**

- Sin licencia, legalmente el código es «todos los derechos reservados»: nadie puede usarlo ni copiarlo sin tu permiso. Pero cualquiera puede **leerlo, clonarlo y compilarlo** sin pagar, y ya lo han podido hacer. Lo publicado no se puede «despublicar»: puede haber copias y *forks*.
- Si el instalador sigue en *Releases* públicas, **cualquiera lo descarga gratis**. No tiene sentido cobrar por lo mismo que regalas al lado.
- Las notas internas (`docs/superpowers/`, `.claude/skills/detectame-contexto/`) cuentan cómo se construyó el programa y las decisiones internas. No son peligrosas, pero no son material de cara al público.

**Tres caminos (elige uno):**

| Camino | Qué haces | Ventajas | Inconvenientes |
|---|---|---|---|
| **A. Cerrado (recomendado para vender)** | Haces el repositorio **privado**, añades un `LICENSE` propietario («Copyright © 2026 [tu nombre]. Todos los derechos reservados») y publicas los instaladores solo en tu web o en la plataforma de pago. | Lo más sencillo de entender y de vender. | Las versiones ya publicadas siguen circulando. |
| **B. Código visible, binario de pago** | Dejas el código público con una licencia de «solo uso no comercial» (por ejemplo PolyForm Noncommercial) y vendes la comodidad: instalador firmado, actualizaciones y soporte. | Transparencia, buena imagen entre escritores. | Más gente lo compilará gratis. Hace falta explicar bien la licencia. |
| **C. Software libre** | Licencia MIT, Apache o GPL y vendes el soporte o un «pague lo que quiera». | Comunidad. | Casi nadie paga. |

En cualquier caso: **quita el paso de GitHub Releases públicas** del workflow o haz privado el repositorio antes de anunciar el precio.

### 1.2. Lo que va dentro del instalador (componentes de terceros)

El instalador (`empaquetado/detectame.spec`) mete: el intérprete de Python 3.13, todas las dependencias de `requirements.txt` y las suyas, las DLL de Microsoft (WebView2, Visual C++), OpenSSL, SQLite, las fuentes DejaVu, el diccionario, los relatos de ejemplo y el cargador de PyInstaller. Revisé las licencias de lo instalado en `.venv`:

| Componente | Licencia | Qué te obliga a hacer |
|---|---|---|
| anthropic, fastapi, pydantic, PyYAML, python-docx, pythonnet, clr_loader, pangram-sdk, h11, jiter, urllib3, fonttools, pillow (MIT-CMU), cffi… | MIT o similar | Incluir el aviso de copyright y el texto de la licencia. |
| scikit-learn, scipy, numpy, joblib, uvicorn, starlette, httpx, pypdf, pywebview, click, idna, python-dotenv, lxml… | BSD | Igual: aviso y texto. **numpy y scipy llevan dentro bibliotecas compiladas (OpenBLAS y otras)**: sus archivos `LICENSE.txt` las enumeran y hay que copiarlos. |
| requests, python-multipart, opentelemetry-api, OpenSSL 3 | Apache 2.0 | Aviso, texto de la licencia y, si traen archivo NOTICE, copiarlo. |
| certifi | MPL 2.0 | Si no lo modificas, basta con el aviso y decir dónde está su código fuente. |
| Python (intérprete) | PSF | Incluir el aviso de la PSF. |
| typing_extensions | PSF 2.0 | Aviso. |
| **fpdf2 2.9.0** | **LGPL 3.0** | Ver 1.3. |
| **PyInstaller (cargador)** | GPL 2 **con excepción** | La excepción permite vender el ejecutable con la licencia que quieras. Basta con mencionarlo en los avisos. PyInstaller no se instala en el ordenador del cliente, solo su cargador. |
| pyinstaller-hooks-contrib | GPL 2 / Apache 2 | Se usa solo al compilar, no va dentro del producto. |
| WebView2 (DLL de Microsoft) y runtime de Visual C++ | Licencias de Microsoft que **permiten redistribuir** esas DLL con tu programa | Mencionarlas. No hace falta pagar nada. |
| SQLite | Dominio público | Nada (se agradece mencionarlo). |
| **Fuentes DejaVu** (`detectame/fuentes/`) | Licencia Bitstream Vera / Arev (libre) | Ya está `LICENSE-DejaVu.txt`. Condiciones: no vender las fuentes **solas** y, si se modifican, cambiarles el nombre. Venderlas dentro de un programa está permitido. |
| **Diccionario español** (`detectame/datos/es_ES.dic.txt`, 660.186 formas) | Triple licencia: GPL 3+, LGPL 3+ o MPL 1.1+ (eliges una) | Ver 1.4. |
| Relatos de ejemplo de Claude (`detectame/datos/ia_ejemplo/`) | Según las Condiciones Comerciales de Anthropic, **el cliente es dueño de lo que genera** | Puedes incluirlos. Conviene que el `LEEME.txt` diga que se generaron con tu cuenta y en qué fecha (ya lo dice). Recuerda que, en Europa, un texto generado sin creatividad humana puede no tener derechos de autor: no sirve como «obra protegida», solo como dato de control. |

### 1.3. fpdf2 (LGPL 3.0): qué hacer en la práctica

La LGPL permite usar fpdf2 dentro de un programa de pago sin abrir tu código, siempre que:

1. Digas que el programa usa fpdf2 bajo LGPL 3 e incluyas los textos de la **LGPL 3 y la GPL 3**.
2. Indiques dónde conseguir su código fuente (o lo incluyas).
3. **El usuario pueda sustituir fpdf2 por otra versión.** Hoy PyInstaller lo mete compilado dentro de un archivo comprimido (`PYZ`), y eso hace difícil cambiarlo. La forma limpia: en `detectame.spec`, pedir a PyInstaller que deje fpdf como archivos `.py` sueltos (opción `module_collection_mode={"fpdf": "py"}` de `Analysis`), y explicar en los avisos que pueden reemplazar esa carpeta.
4. Tu EULA no puede prohibir la ingeniería inversa **en lo necesario** para depurar esa sustitución (la LGPL lo exige).

Alternativa si no quieres complicarte: cambiar a otra biblioteca de PDF con licencia MIT o BSD. No hace falta: con los cuatro puntos anteriores cumples.

### 1.4. El diccionario (GPL / LGPL / MPL)

- `LICENCIA-diccionario.txt` es el LEEME del proyecto de diccionarios de LibreOffice **con marcadores sin rellenar** (`__LOCALES__`, `__VERSION__`) y sin los textos completos de las licencias.
- La lista es una **obra derivada**: se expandieron las formas del Hunspell `es_ES`.

Qué hacer:

1. **Elige la MPL 1.1** (o la LGPL 3). La GPL no te conviene, porque podría interpretarse que contamina el conjunto.
2. Escribe un aviso claro: «Lista de palabras derivada del diccionario español de LibreOffice (proyecto RLA-ES, coord. Santiago Bosio), versión X, usada bajo MPL 1.1. Modificación: expansión de afijos a formas completas en [fecha]». Pon la versión exacta del diccionario de origen.
3. Incluye el texto completo de la MPL 1.1.
4. La MPL obliga a que el archivo modificado esté disponible en forma de código fuente. Como lo distribuyes en texto plano, ya cumples. Dilo en los avisos.

### 1.5. El archivo THIRD-PARTY-NOTICES

Hay que crearlo (por ejemplo `THIRD-PARTY-NOTICES.txt`), meterlo en el instalador junto al `.exe` y enlazarlo desde la ventana «Acerca de». Forma práctica de generarlo:

- Instalar `pip-licenses` en el entorno de compilación y ejecutar `pip-licenses --from=mixed --with-license-file --with-notice-file --format=plain-vertical --no-license-path` **solo con las dependencias de ejecución** (sin pytest).
- Añadir a mano: Python (PSF), OpenSSL, SQLite, WebView2, Visual C++, PyInstaller (excepción), DejaVu, diccionario (MPL 1.1 + aviso de modificación) y los textos de la LGPL 3 y la GPL 3 por fpdf2.
- Añadir al workflow un paso que lo regenere en cada versión, para que no se quede viejo.

---

## 2. Condiciones de los proveedores

### 2.1. Anthropic: el usuario pone su propia clave

Fuentes: [Condiciones Comerciales de Anthropic](https://www.anthropic.com/legal/commercial-terms) (consultadas el 30-11-2026); [Política de uso, vigente desde el 12-11-2026](https://www-cdn.anthropic.com/files/4zrzovbb/website/6ae2f5bb8675bcd9fac006125817ba1393b396e4.pdf); [Centro de privacidad: conservación de datos de la API](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data) (actualizado el 01-07-2026).

Lo importante:

- **Quién es el cliente de Anthropic:** cada usuario que crea su clave acepta las Condiciones Comerciales y es responsable de «toda la actividad en su cuenta». Tú no revendes la API (lo que está prohibido sin permiso) porque no pasas tu clave ni haces de intermediario. **No cambies eso**: nunca metas tu clave en el programa ni montes un servidor que llame a Claude por los clientes sin un acuerdo con Anthropic.
- **Las Condiciones Comerciales dicen que la API «no es para uso de consumidores».** Un novelista que la usa para su trabajo encaja como profesional. Un aficionado particular está en zona gris. En el README y en la pantalla de Configuración, di claramente: «La clave es tuya. Al crearla aceptas las condiciones de Anthropic, que es quien te factura el uso de Claude».
- **Propiedad del resultado:** el cliente es dueño de sus entradas y salidas. Bien para el humanizador y para los relatos de ejemplo.
- **Datos:** la API borra entradas y salidas en un máximo de **30 días**, salvo que se marquen por posible infracción de la política (hasta 2 años) o haya obligación legal. Según sus condiciones comerciales, no entrena con datos de la API por defecto. Pon esto en tu aviso de privacidad.
- **Política de uso: lo que afecta a Detectame.**
  - Prohíbe «plagiar o presentar trabajo hecho con ayuda de IA sin permiso o atribución» y «eludir las salvaguardas o condiciones de otras plataformas». Un humanizador anunciado para «pasar Turnitin» o «engañar a Pangram» choca de frente con esto. Lo que arriesga es la cuenta del usuario y tu reputación (y Anthropic podría considerar que tu producto fomenta esa infracción).
  - Considera **de alto riesgo** «determinar si hay fraude académico, o suspender o expulsar a un estudiante», y también evaluar a trabajadores. En esos casos exige que **una persona cualificada revise** la recomendación antes de decidir y que **la persona afectada sepa que intervino una IA**. El modo Juez usado por un profesor cae justo ahí. Tu EULA y tu interfaz deben trasladar esa condición al usuario (ver apartado 3).
- **Marca:** puedes decir «usa Claude, de Anthropic» para describir el producto, pero no uses el logotipo de Claude o de Anthropic ni insinúes que te avalan.

### 2.2. Pangram

Fuentes: [Condiciones de Pangram Labs](https://www.pangram.com/terms-of-service) (actualizadas el 14-08-2025); [Política de privacidad](https://www.pangram.com/privacy-policy) (14-08-2025); [página de la API](https://www.pangram.com/solutions/api).

- El SDK `pangram-sdk` tiene **licencia MIT**: lo puedes redistribuir sin problema.
- Las condiciones no tienen cláusulas específicas de la API. Prohíben «vender o transferir el acceso» y usar el servicio con «software distinto del que ofrece Pangram». Como usas su propio SDK y cada usuario pone su clave, encaja. Pero no es una autorización expresa: **escribe a Pangram (tú, no yo) y pide confirmación por escrito** de que una aplicación de pago con clave del usuario está permitida. Pregunta también si puedes usar su nombre en la web.
- Avisan de que su modelo es «probabilístico» y que cada predicción es «una señal entre muchas». Repítelo en tu informe.
- No entrena con lo enviado (según su política de privacidad). Lo guarda hasta 30 días después de cerrar la cuenta, y los datos van a EE. UU. **sin mencionar cláusulas contractuales tipo**: su política se apoya en el consentimiento del usuario. Para textos con datos personales de terceros, eso es débil frente al RGPD. Dilo en tu aviso de privacidad y deja Pangram desactivado por defecto (ya es opcional).
- **No uses nunca Pangram dentro del humanizador** para comprobar si la reescritura «ya no se detecta». Hoy no lo hace (`humanizador.py` filtra con el detector propio y con las cifras): mantenlo así. Usar un detector como oráculo para burlarlo es justo lo que una empresa de detección consideraría abuso.
- Preparación técnica: su web ya muestra un cliente nuevo (`Pangram(...)` con `model="pangram-4"`), mientras que Detectame usa `PangramText(...).predict(model="default")`. Comprueba antes de vender que la forma antigua sigue funcionando.

---

## 3. Honradez del producto y responsabilidad

### 3.1. Lo que ya está bien

- La interfaz (`static/comun.js`) y el PDF (`informe_pdf.py`, `NOTA_LIMITES`) dicen: «Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente».
- El programa mide su propia tasa de falsos positivos y la enseña al entrenar. Separa los «indicios no confirmados por Pangram». Avisa cuando la base es pequeña.
- En el modo Juez no se ofrece el humanizador (`web.py` lo bloquea).

Es mejor que la mayoría de la competencia y es un argumento de venta. Hay que reforzarlo.

### 3.2. Lo que hay que cambiar

1. **El PDF del Juez no muestra la tasa de falsos positivos** del detector propio. Debe aparecer en la primera página, por ejemplo: «En tus propios libros, este detector confunde X de cada 100 párrafos humanos con IA». Sin esa cifra, el informe parece más seguro de lo que es.
2. **Frases del README que exageran:**
   - «todo lo publicado antes [de 2022] garantiza autoría humana» → mejor: «lo publicado antes de 2022 es, con muchísima probabilidad, obra humana».
   - «revisar una novela entera de 50.000 palabras suele costar menos de 1 €» → compruébalo con el modelo por defecto (`claude-opus-5-5`) y la tarifa actual. Si no se cumple, quítalo o da un rango. Un coste prometido y falso es publicidad engañosa.
3. **Nunca des una cifra de precisión general** («98 % de acierto») en la web. Tu precisión depende de la base de cada usuario. Prometer una cifra que el programa no puede garantizar es una práctica engañosa según la Ley de Competencia Desleal (arts. 5 y 7) y la directiva europea de prácticas comerciales desleales.
4. **Pie fijo en el PDF del Juez** (propuesta de texto):

   > Este informe es una estimación automática. No prueba quién escribió el texto ni si se usó inteligencia artificial. Los detectores se equivocan, también con personas que escriben de forma sencilla, con quienes escriben en una lengua que no es la suya y con textos muy corregidos. No uses este informe como única base para acusar, sancionar, suspender, rechazar o despedir a nadie. Antes de decidir, una persona debe revisar el texto, hablar con su autor y darle ocasión de explicarse. La persona evaluada tiene derecho a saber que se ha usado esta herramienta.

5. **Uso declarado.** Di en la web, en el EULA y en la ventana del Juez que el programa está pensado para **textos literarios y editoriales** (manuscritos, concursos, encargos) y **no para exámenes, evaluación académica, selección de personal ni decisiones sobre trabajadores**. Motivos:
   - La política de Anthropic considera esos usos de alto riesgo.
   - El Reglamento Europeo de IA califica de **alto riesgo** los sistemas destinados a evaluar el aprendizaje o a **detectar conductas prohibidas de estudiantes durante pruebas** (Anexo III, punto 3). Esas obligaciones se aplican desde el **2-12-2027** tras el Ómnibus Digital (Reglamento (UE) 2026/1744). Si lo vendes «para profesores», te conviertes en proveedor de un sistema de alto riesgo, con una carga enorme. Si declaras que ese no es su uso y no lo anuncias así, quedas fuera.
6. **Riesgo para el usuario del Juez:** si alguien acusa en público a un autor apoyándose en el informe y se equivoca, puede atentar contra su derecho al honor (LO 1/1982). La responsabilidad principal es de quien acusa, pero una web que anime a «desenmascarar» autores te pondría en el punto de mira. Nada de mensajes como «pilla a los tramposos».

### 3.3. El «humanizador»

**El riesgo:** el mercado de «humanizadores» está asociado a hacer trampas en clase y a engañar a editoriales y concursos. Venderlo como «hazlo indetectable»:

- choca con la política de Anthropic (plagio, eludir otras plataformas);
- puede hacer que Paddle o Stripe rechacen tu tienda (revisan los productos que facilitan engaños);
- contradice el modo Juez: venderías a la vez el veneno y el antídoto;
- daña tu imagen como novelista.

**Lo que haría:**

- **Cambiar el nombre** en la interfaz y en la web: «Propuestas de reescritura» o «Revisión de estilo». El código puede seguir llamándose `humanizador.py`.
- Pensarlo **solo para tus propios textos** (ya está limitado al modo Corrector). Añade una casilla la primera vez: «Confirmo que el texto es mío o que tengo permiso de su autor».
- Un texto honrado para la web:

  > Detectame te señala las frases que suenan mecánicas y te explica por qué, con cifras. Si quieres, te propone hasta tres versiones que suenan más a ti, y tú decides. No sirve para hacer pasar por tuyo un texto que no lo es, ni para engañar a profesores, editoriales o concursos: si te piden declarar el uso de IA, decláralo.

- **Palabras que no debes usar nunca:** «indetectable», «burla», «engaña», «pasa Turnitin/GPTZero/Pangram», «100 % humano garantizado».

---

## 4. Privacidad, RGPD, Reglamento de IA y derecho del consumidor

### 4.1. Qué datos se mueven

| Dato | Dónde va | Quién decide sobre él (responsable) |
|---|---|---|
| Libros de la base de referencia | Se copian en `%APPDATA%\Detectame\biblioteca` y sus cifras en la base local. **No salen del ordenador.** | El usuario |
| Texto analizado (modo completo) y fragmentos del humanizador | Anthropic (EE. UU.) y, si hay clave, Pangram (EE. UU.) | El usuario, que contrata con ellos |
| Claves de API | `%APPDATA%\Detectame\config.env`, **en texto plano** | El usuario |
| Datos de compra (nombre, correo, país, pago) | La plataforma de pago | La plataforma y tú |
| Correos de soporte | Tu buzón | Tú |

**Consecuencia:** como Detectame no tiene servidor, **tú no tratas los textos de nadie**. Solo eres responsable de los datos de venta y de soporte. Es una posición muy cómoda: no la estropees añadiendo telemetría, informes de errores automáticos o comprobaciones de licencia que envíen datos sin decirlo.

Mejora técnica recomendable: guardar las claves cifradas con el almacén de credenciales de Windows (DPAPI o `keyring`) en vez de en texto plano.

### 4.2. Aviso de privacidad (mínimo)

Uno solo, en la web y enlazado desde la app (pestaña Configuración y «Acerca de»), con:

1. Quién eres: nombre, NIF y correo de contacto.
2. Qué datos tratas tú (compra y soporte), para qué, con qué base legal (el contrato) y cuánto tiempo (los plazos fiscales: 4 a 6 años para las facturas).
3. Que la aplicación funciona en local y no te envía nada.
4. Que, en análisis completo y en propuestas de reescritura, **el texto va directamente a Anthropic y, si se activa, a Pangram**, con las claves del usuario; que ambos están en EE. UU.; enlaces a sus políticas, y lo que dicen sobre conservación (Anthropic, 30 días; Pangram, hasta 30 días tras cerrar la cuenta) y sobre entrenamiento (ninguno de los dos entrena con esos datos por defecto).
5. Una advertencia: «Si analizas textos de otras personas, eres tú quien decide enviarlos. Asegúrate de tener derecho a hacerlo. No envíes textos con datos personales sensibles».
6. Los derechos RGPD (acceso, supresión, etc.) y el derecho a reclamar ante la AEPD.

En la app: el aviso del recuento de palabras antes del análisis completo ya existe. Añade una línea: «Este texto se enviará a Anthropic (y a Pangram)».

**Dato personal en el Juez:** decir «este texto de Fulano parece de IA» es información sobre una persona. El usuario profesional que lo hace es el responsable de ese tratamiento, y el artículo 22 del RGPD prohíbe basar en exclusiva en un sistema automático decisiones con efectos importantes sobre alguien. El pie del PDF propuesto en 3.2 lo cubre.

### 4.3. Reglamento Europeo de IA

Fuentes: [artículo 50, AI Act Service Desk de la Comisión](https://ai-act-service-desk.ec.europa.eu/es/ai-act/article-50); [guía sobre el artículo 50 tras el Ómnibus](https://artificialintelligenceact.eu/es/transparency-rules-article-50/); [calendario tras el Reglamento 2026/1744](https://www.globalsuitesolutions.com/es/omnibus-digital-ia-reglamento-2026-1744/).

- Al poner en el mercado con tu nombre un programa que usa un modelo de IA, eres **proveedor de un sistema de IA**. No eres proveedor del modelo (ese es Anthropic).
- **Transparencia (art. 50, aplicable desde el 2-8-2026).** El apartado 2 exige que el texto generado por un sistema de IA lleve una **marca legible por máquina**. Hay excepción si el sistema «desempeña una función de apoyo a la edición estándar o no altera sustancialmente los datos de entrada o su semántica». Las propuestas de reescritura conservan el sentido y son párrafos sueltos que el autor elige, así que es razonable que encajen en esa excepción. Pero es un argumento que hay que poder defender, y choca con la idea de quitar rastros de IA. Otra razón para no venderlo como «borrar huellas de IA». Coméntalo con el abogado.
- **Alto riesgo:** ver 3.2, punto 5. Evitarlo depende de que no lo destines a la educación ni al empleo.
- **Alfabetización en IA (art. 4):** para un autónomo sin empleados es mínimo. Basta con explicar bien en el manual qué hace y qué no hace la IA.

### 4.4. Venta a consumidores en España y la UE

Si vendes **tú directamente** (sin plataforma como vendedor), tienes estas obligaciones. Si usas una plataforma *merchant of record*, ella es la vendedora ante el consumidor y asume la mayoría, pero el programa y la web tienen que cumplir igualmente.

1. **Información previa** (TRLGDCU art. 97) y **datos de la web** (LSSI art. 10): quién vende, NIF, dirección, correo, precio final con IVA, requisitos técnicos (Windows 10/11 de 64 bits, WebView2, **clave de Anthropic de pago aparte**, Pangram opcional y de pago), idioma, cómo se entrega y qué pasa con las actualizaciones. **El coste de Claude tiene que quedar clarísimo antes de comprar**: es un gasto extra que el cliente paga a otra empresa.
2. **Derecho de desistimiento (14 días):** en contenido digital descargable, se pierde solo si el comprador **consiente expresamente** que la descarga empiece ya y **reconoce que pierde el derecho** (TRLGDCU art. 103.m), y si se le confirma por escrito (correo). Hace falta una casilla obligatoria en el pago. Recomendación comercial: ofrece igualmente **devolución en 14 días sin preguntas**. Con el modo rápido gratuito como prueba, habrá pocas devoluciones y da confianza.
3. **Garantía legal de conformidad** del contenido digital (TRLGDCU, arts. 114 y ss., tras el RDL 7/2021): el programa tiene que funcionar como se anuncia, y debes dar las **actualizaciones de seguridad y corrección** que el cliente pueda esperar razonablemente. Esa garantía **no se puede excluir con un EULA** frente a consumidores.
4. **Factura:** como vendedor directo, factura con IVA del país del comprador a partir de 10.000 € al año de ventas a otros países de la UE, declarado en la **ventanilla única (OSS)**, modelo 369. Por debajo de ese umbral, IVA español del 21 %. Con una plataforma *merchant of record*, **tú facturas solo a la plataforma** (una factura al mes) y ella se ocupa del IVA de cada país.
5. **Verifactu** (software de facturación): la Agencia Tributaria amplió el plazo y los sistemas deben estar adaptados **antes del 6-10-2028** ([nota de la AEAT](https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/nota-informativa-ampliacion-plazo-adaptacion-facturacion.html)). Tu gestor lo resolverá con su programa de facturación.
6. **Alta fiscal:** si ya eres autónomo como escritor, tendrás que añadir la actividad de venta de software (modelo 036/037, epígrafe del IAE adecuado). Si no lo eres, la venta habitual de un programa lo exige. **Habla con tu gestor antes de lanzar**; esto no lo puedo concretar yo.
7. La antigua plataforma europea de resolución de litigios en línea (ODR) ya no existe; no hace falta enlazarla. Sí hay que informar de cómo reclamar (hojas de reclamaciones, consumo).

### 4.5. Qué debe contener el EULA o las condiciones de uso (mínimo)

Breve, en español claro, aceptado al instalar (Inno Setup permite mostrar un `LicenseFile`) y en la compra:

1. **Licencia de uso:** personal, no exclusiva e intransferible. Número de ordenadores (por ejemplo, hasta 3 de la misma persona). Prohibido revender o compartir el instalador.
2. **Qué es y qué no es:** una herramienta de estimación; no prueba autoría. Uso previsto: textos literarios y editoriales. **No destinada** a evaluación académica, exámenes, selección de personal ni decisiones sobre trabajadores.
3. **Obligaciones del usuario:**
   - tener derecho a analizar los textos que carga (los suyos, o con permiso o acceso lícito), y alimentar la base solo con libros adquiridos legalmente;
   - no usar el informe del Juez como única base para acusar o sancionar a nadie; revisión humana y aviso a la persona afectada;
   - no usar las propuestas de reescritura para presentar como propio un trabajo ajeno ni para eludir normas de centros, editoriales o concursos;
   - cumplir las condiciones de Anthropic y Pangram, con quienes contrata directamente.
4. **Servicios de terceros:** Anthropic y Pangram son independientes. Su precio, disponibilidad o cambios no dependen de ti. Si dejan de funcionar, el modo rápido sigue disponible.
5. **Privacidad:** remisión al aviso de privacidad.
6. **Garantía y responsabilidad:** «sin perjuicio de tus derechos como consumidor», con garantía legal de conformidad. Limita tu responsabilidad al precio pagado **solo en lo que la ley permita**. Frente a consumidores no se puede excluir la responsabilidad por dolo o culpa grave ni la garantía legal.
7. **Actualizaciones:** qué incluyen (por ejemplo, «correcciones y mejoras durante 12 meses; después, la versión que tienes sigue funcionando»).
8. **Componentes de terceros:** remisión a THIRD-PARTY-NOTICES. Permiso expreso para sustituir fpdf2 (LGPL).
9. **Ley aplicable:** española. Fuero: el que corresponda al consumidor (no se le puede imponer otro).
10. **Datos del vendedor** y contacto.

---

## 5. Preparación del producto para la venta

### 5.1. Firma de código (SmartScreen)

Hoy el manual avisa del cartel azul «Windows protegió su PC». Para un producto de pago ese cartel espanta a los clientes.

- **Opción más barata:** [Azure Artifact Signing](https://learn.microsoft.com/en-us/answers/questions/6041339/artifact-signing-trusted-signing-for-a-company-reg) (antes Trusted Signing), unos 10 $ al mes. Los certificados públicos se dan a organizaciones de EE. UU., Canadá, UE y Reino Unido. **Para particulares la disponibilidad fuera de EE. UU. y Canadá ha sido limitada: compruébalo al darte de alta.** La validación de identidad puede tardar semanas.
- **Alternativa:** certificado OV de una autoridad europea (por ejemplo Certum, que vende a particulares con firma en la nube), entre 100 y 300 € al año.
- **Ojo:** ni siquiera firmado desaparece el aviso desde el primer día. SmartScreen da confianza con el tiempo y las descargas. Firma **tanto `Detectame.exe` como el instalador** y usa siempre el mismo certificado.
- En `detectame.spec`, `codesign_identity=None`. La firma se añade en el workflow, después de PyInstaller y de Inno Setup (`signtool` o la acción de Azure).
- Rellena `AppPublisher` en `instalador.iss` con tu nombre o tu marca comercial real (hoy pone «Detectame») y añade `AppPublisherURL`, `AppSupportURL` y `LicenseFile`.

### 5.2. Versiones y actualizaciones

- La versión sale de la etiqueta git (`v1.0.0`). Añade un `__version__` en `detectame/__init__.py` y muéstralo en «Acerca de» y en el PDF. El PDF debe indicar la versión con la que se hizo el informe: es importante si alguien lo discute.
- Sin actualización automática al principio. Basta con que la app consulte al arrancar un pequeño JSON en tu web («hay una versión nueva») y lo diga. Si lo haces, **avísalo en el aviso de privacidad** (se envía la IP y la versión) y permite desactivarlo.
- Lleva un registro de cambios público (CHANGELOG) en español.

### 5.3. Claves de licencia: ¿sí o no?

- Con el código público, las claves no sirven de nada: cualquiera puede quitarlas.
- Con repositorio privado, al principio **no pondría claves**. Detectame no tiene coste por uso para ti (cada cliente paga su Claude) y la piratería de un programa de nicho para escritores será pequeña. Las claves dan soporte, tickets y errores (por ejemplo, gente sin conexión).
- Si más adelante quieres claves: Paddle no las genera solo. Puedes usar Keygen.sh o la API de claves de la plataforma que elijas, con una comprobación en local y sin conexión permanente.

### 5.4. Canales de venta y plataforma de pago

- **Lemon Squeezy queda descartado:** no acepta tiendas nuevas y deja de procesar pagos el 31-03-2027 ([anuncio oficial](https://www.lemonsqueezy.com/blog/saying-goodbye-to-lemon-squeezy), 16-18 de noviembre de 2026). Remite a Stripe Managed Payments.
- **Paddle** (vendedor ante el consumidor; gestiona el IVA, las facturas y los reembolsos). Cobra alrededor del 5 % + 0,50 $ por venta. Revisa su política de productos aceptables antes de darte de alta. Un «humanizador» anunciado como herramienta para burlar detectores puede ser motivo de rechazo.
- **Stripe Managed Payments** (vendedor ante el consumidor de Stripe), alrededor del 3,5 % adicional sobre la comisión de Stripe ([comparativa](https://www.chargeflow.io/comparisons/lemon-squeezy-vs-stripe)). Comprueba que admite vendedores con residencia en España.
- **Tu web:** una página sencilla con qué hace el programa, capturas, límites honrados, precio, requisitos (incluida la clave de Anthropic), aviso legal, privacidad, condiciones, política de reembolso y contacto.
- **Canales naturales:** tu propia comunidad de lectores y escritores, talleres de escritura, asociaciones de escritores y correctores, concursos literarios (como herramienta de cribado **con revisión humana**), editoriales pequeñas.

### 5.5. Precio (orientativo, sin estudio de mercado)

- El cliente ya paga Claude aparte. Un pago único encaja mejor que una suscripción: **entre 39 y 69 €** con 12 meses de actualizaciones y 15–25 € por renovar las actualizaciones. O dos niveles: «Escritor» (Corrector) y «Editorial» (Corrector + Juez + PDF, varias licencias).
- El modo rápido, que es gratuito y funciona sin conexión, puede ser la **versión de prueba**: por ejemplo, 14 días o 10.000 palabras con análisis completo.
- Compárate con las herramientas de escritura y de detección del mercado antes de fijar la cifra. Esto no lo he investigado a fondo.

### 5.6. Marca «Detectame»

Búsqueda rápida en la Global Brand Database de la OMPI (oficinas EUIPO, OEPM y Madrid), hecha el 30-11-2026:

- **No hay ninguna marca «Detectame» ni «Detéctame» registrada.**
- Parecidas en la búsqueda fonética:
  - **DETECTAMET** (Detectamet Ltd, Reino Unido): marca de la UE e internacional, **clase 9**, para productos detectables de seguridad alimentaria. Otro mercado, pero misma clase.
  - **DETECTA** (BP p.l.c.): marca de la UE en las clases 9, 37 y 42, registrada desde 1999. «Detectame» contiene «detecta» entero. Es el riesgo principal, aunque el sector es distinto.
  - **Detectime** (OEPM, clase 41).
  - «DAT DETECTA ASILO Y TRATA» (UE, clase 9).
- Otros usos sin registro: una app móvil de diagnóstico veterinario en GitHub y una canción.
- **Problema de fondo:** «Detéctame» describe lo que hace el producto. La EUIPO o la OEPM podrían considerarla poco distintiva, y te costaría impedir que otros la usen.
- **Recomendación:** antes de gastar en logotipo y dominio, que un agente de la propiedad industrial haga una búsqueda completa. Si sale bien, registra la marca en la **OEPM** (alrededor de 150 € por una clase) o en la **EUIPO** (alrededor de 850 € por una clase) en las **clases 9 (software) y 42**. Un nombre con más carácter, o «Detectame» con un logotipo distintivo, sería más fácil de proteger.
- Comprueba también que esté libre el dominio (`detectame.es` / `.com`) y los perfiles en redes.

### 5.7. Lo que no debe ir en el producto (revisión del repositorio)

Revisé los 83 archivos versionados (sin entrar en `corpus/`) y el historial de git:

- **`corpus/` nunca se ha subido a git** (está en `.gitignore` y no aparece en el historial). Tampoco `.env`, `config.env`, bases, modelos entrenados ni ningún EPUB o PDF.
- **No aparecen nombres de Z-Library, LibGen, Anna's Archive, EpubLibre, Lectulandia ni PDFDrive** en el código, los tests ni la documentación. La única coincidencia fue la palabra «hosannas» del diccionario.
- **No hay texto de libros con derechos de autor.** Los tests usan «Miau» de Galdós (dominio público) y el nombre de archivo «Ana María Matute - Primera memoria (1959)» solo como **título**, sin texto. Es aceptable. Si quieres ir sobre seguro, cámbialo por un autor inventado.
- **No hay claves ni datos personales** en los archivos. Aparece tu usuario de GitHub (`totolilo1774-ctrl`) en `docs/superpowers/progreso.md` y en `.claude/skills/detectame-contexto/SKILL.md`. No es grave, pero son notas internas.
- **Lo que entra en el instalador** (`detectame.spec`, `datas`): `static/`, `rasgos.yaml`, `datos/` (diccionario, anexo de rasgos, relatos de Claude y LEEME) y `fuentes/`. Correcto. No entran los tests, los documentos internos, `scripts/` ni `corpus/`.
- **Pendiente:** el `LICENCIA-diccionario.txt` incompleto (ver 1.4) y la ausencia de THIRD-PARTY-NOTICES y de EULA en el instalador.
- **Aviso al usuario sobre su biblioteca:** el programa copia los libros que el usuario mete en su carpeta local. Es uso privado sobre copias que debe haber obtenido legalmente. Dilo en el EULA y en la pantalla «Alimentar». El README ya recomienda la Biblioteca Virtual Miguel de Cervantes y Project Gutenberg. No recomiendes jamás webs de descarga dudosas, ni en el programa, ni en la web, ni en redes.

---

## 6. Lista de comprobación

### Imprescindible antes de vender

- [ ] Elegir el modelo de licencia (cerrado, código visible o libre) y añadir el archivo `LICENSE` (1.1).
- [ ] Hacer privado el repositorio o, como mínimo, **quitar la publicación del instalador en GitHub Releases públicas** del workflow, y cambiar el manual de instalación (1.1).
- [ ] Crear `THIRD-PARTY-NOTICES.txt` completo (con textos de MIT, BSD, Apache, PSF, MPL 2.0, LGPL 3, GPL 3, MPL 1.1, DejaVu y Microsoft), meterlo en el instalador y enlazarlo desde «Acerca de» (1.5).
- [ ] fpdf2: dejarlo sustituible (`module_collection_mode={"fpdf": "py"}`), con aviso LGPL y enlace a su código fuente (1.3).
- [ ] Diccionario: elegir MPL 1.1, rellenar bien `LICENCIA-diccionario.txt` con el origen, la versión, la modificación y el texto de la licencia (1.4).
- [ ] Redactar el EULA o las condiciones (4.5) y mostrarlo en el instalador (`LicenseFile` en Inno Setup) y en la compra.
- [ ] Redactar el aviso de privacidad (4.2) y enlazarlo desde la app.
- [ ] Rellenar `AppPublisher` y las URL de soporte en `instalador.iss` con tus datos reales (5.1).
- [ ] Cambiar el nombre visible del humanizador («Propuestas de reescritura») y revisar todos los textos para que no prometan evadir detectores (3.3).
- [ ] Añadir al PDF del Juez la tasa de falsos positivos y el pie de uso responsable (3.2).
- [ ] Declarar el uso previsto (literario o editorial; **no** educación ni empleo) en la web, el EULA y la pantalla del Juez (3.2.5).
- [ ] Corregir las frases exageradas del README (autoría «garantizada», coste «menos de 1 €») (3.2.2).
- [ ] Explicar en la web, antes de comprar, que hace falta una **clave de Anthropic de pago aparte** y cuánto suele costar (4.4.1).
- [ ] Darte de alta en una plataforma *merchant of record* (Paddle o Stripe Managed Payments). **No Lemon Squeezy** (5.4).
- [ ] Hablar con tu gestor: alta de actividad, epígrafe, facturas a la plataforma e IRPF (4.4.6).
- [ ] Revisión de un abogado de este documento, del EULA y del aviso de privacidad.

### Muy recomendable

- [ ] Firmar el código (Azure Artifact Signing o un certificado OV europeo) y el instalador (5.1).
- [ ] Pedir a Pangram, por escrito, permiso para una aplicación de pago con clave del usuario y para usar su nombre (2.2).
- [ ] Comprobar que la llamada `PangramText(...).predict(model="default")` sigue funcionando o pasarse al cliente nuevo (2.2).
- [ ] Búsqueda de marca profesional y registro de «Detectame» (o de otro nombre) en la OEPM o la EUIPO, clases 9 y 42. Comprar el dominio (5.6).
- [ ] Casilla de «el texto es mío o tengo permiso» la primera vez que se usan las propuestas de reescritura (3.3).
- [ ] Mostrar «este texto se enviará a Anthropic (y a Pangram)» junto al recuento de palabras (4.2).
- [ ] Guardar las claves de API cifradas (DPAPI o keyring) en vez de en `config.env` en texto plano (4.1).
- [ ] Añadir la versión del programa en «Acerca de» y en el PDF; publicar un CHANGELOG (5.2).
- [ ] Política de devolución en 14 días y casilla de desistimiento en la compra (4.4.2).
- [ ] Generar THIRD-PARTY-NOTICES automáticamente en el workflow (1.5).
- [ ] Quitar del repositorio público, o hacer privados, `docs/superpowers/` y `.claude/skills/` (5.7).

### Más adelante

- [ ] Aviso de nueva versión (consulta de un JSON en tu web), con aviso de privacidad y opción de desactivarlo (5.2).
- [ ] Claves de licencia, solo si ves piratería real (5.3).
- [ ] Niveles de precio («Escritor» y «Editorial»), versión de prueba con el modo rápido (5.5).
- [ ] Repasar la excepción del artículo 50.2 del Reglamento de IA con el abogado si las propuestas de reescritura crecen (textos más largos o capítulos enteros) (4.3).
- [ ] Repasar cada seis meses las condiciones de Anthropic, Pangram y la plataforma de pago; la política de uso de Anthropic cambió el 12-11-2026.
- [ ] Si algún día quieres venderlo a centros educativos o para selección de personal: **antes** hay que estudiar las obligaciones de sistema de alto riesgo del Reglamento de IA (desde el 2-12-2027) y las de Anthropic. No es un cambio pequeño.

---

## Fuentes consultadas (30-11-2026)

- Anthropic, Commercial Terms of Service: https://www.anthropic.com/legal/commercial-terms
- Anthropic, Usage Policy, vigente desde el 12-11-2026 (PDF): https://www-cdn.anthropic.com/files/4zrzovbb/website/6ae2f5bb8675bcd9fac006125817ba1393b396e4.pdf
- Anthropic Privacy Center, conservación de datos de la API (actualizado el 01-07-2026): https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data
- Pangram Labs, Terms of Service (14-08-2025): https://www.pangram.com/terms-of-service
- Pangram Labs, Privacy Policy (14-08-2025): https://www.pangram.com/privacy-policy
- Pangram, página de la API: https://www.pangram.com/solutions/api
- Comisión Europea, AI Act Service Desk, artículo 50: https://ai-act-service-desk.ec.europa.eu/es/ai-act/article-50
- Guía sobre el artículo 50 y el Ómnibus Digital: https://artificialintelligenceact.eu/es/transparency-rules-article-50/
- Calendario tras el Reglamento (UE) 2026/1744: https://www.globalsuitesolutions.com/es/omnibus-digital-ia-reglamento-2026-1744/
- Agencia Tributaria, ampliación del plazo de Verifactu: https://sede.agenciatributaria.gob.es/Sede/iva/sistemas-informaticos-facturacion-verifactu/nota-informativa-ampliacion-plazo-adaptacion-facturacion.html
- Lemon Squeezy, «Saying goodbye to Lemon Squeezy» (16/18-11-2026): https://www.lemonsqueezy.com/blog/saying-goodbye-to-lemon-squeezy
- Comparativa Lemon Squeezy / Stripe Managed Payments: https://www.chargeflow.io/comparisons/lemon-squeezy-vs-stripe
- Microsoft Q&A sobre los requisitos de Artifact Signing: https://learn.microsoft.com/en-us/answers/questions/6041339/artifact-signing-trusted-signing-for-a-company-reg
- OMPI, Global Brand Database (búsqueda «detectame», fonética, oficinas EM/ES/WO; «detecta», clase 9, EM/ES): https://branddb.wipo.int
- Licencias de los paquetes: metadatos de `.venv` del proyecto (`importlib.metadata`), `detectame/datos/LICENCIA-diccionario.txt` y `detectame/fuentes/LICENSE-DejaVu.txt`.
