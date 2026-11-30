# Instalar Detectame en Windows

Esta guía explica paso a paso cómo instalar, usar, actualizar y desinstalar Detectame en un ordenador con Windows, sin instalar Python ni tocar archivos de configuración.

---

## 1. Descargar el instalador

1. Abre la página del proyecto en GitHub y entra en la sección **Releases** (versiones publicadas, en la columna derecha).
2. En la versión más reciente, busca el archivo llamado `Detectame-Instalador-x.y.z.exe` (donde `x.y.z` es el número de versión) y haz clic para descargarlo.

## 2. Pasar el aviso «Windows protegió su PC»

Al hacer doble clic sobre `Detectame-Instalador-x.y.z.exe`, es normal que aparezca una ventana azul de Windows Defender SmartScreen con el mensaje **«Windows protegió su PC»**.

**Por qué sale:** los instaladores que no llevan un certificado digital de pago (cuesta varios cientos de euros al año) muestran siempre este aviso en Windows aunque el programa sea totalmente seguro y esté construido desde su código fuente público.

Para continuar:

1. Pulsa en el enlace **«Más información»** (debajo del texto del aviso).
2. Aparecerá un botón nuevo abajo: pulsa **«Ejecutar de todas formas»**.

## 3. Completar el asistente de instalación

1. El asistente está en español y **no pide permisos de administrador**: instala el programa solo para tu usuario.
2. Lee las **condiciones de uso**, marca **«Acepto el acuerdo»** y pulsa **Siguiente**. Puedes volver a leerlas cuando quieras en **Configuración → Condiciones y privacidad**.
3. Pulsa **Siguiente** para aceptar la carpeta de instalación por defecto (`%LOCALAPPDATA%\Programs\Detectame`).
4. Marca la casilla **«Crear un acceso directo en el escritorio»** si quieres tener el icono a mano.
5. Pulsa **Instalar** y espera unos segundos a que copie los archivos.
6. Pulsa **Finalizar** (puedes dejar marcada la casilla para abrir Detectame al instante).

## 4. Primer arranque y claves

1. Detectame se abre en su propia ventana, como cualquier programa. Mientras arranca verás «Abriendo Detectame…»: la primera vez puede tardar medio minuto.
2. Si Detectame ya estaba abierto y vuelves a pulsar el acceso directo, no arranca un segundo programa: abre otra ventana sobre el mismo.
3. La primera vez verás la pestaña **Configuración**. Pega tu clave de **Anthropic** (necesaria para el análisis completo, las explicaciones con palabras y las propuestas de reescritura) y, si tienes una, la clave opcional de **Pangram**. Pulsa **Guardar claves**.
4. Al terminar cada análisis se abre al lado la ventana **Detectame · Resultados**, con el veredicto, la explicación del fragmento elegido y la lista de fragmentos señalados; si la cierras, vuelve con **Ver resultados**.
5. La pestaña **Rasgos de IA** explica qué busca el programa en un texto, con ejemplos y cómo lo escribiría una persona; el PDF del Juez añade al final los rasgos que aparecen en ese informe.
6. ¿Letra pequeña? En **Configuración → Apariencia → Tamaño del texto** elige entre 90 % y 150 %; se aplica a las dos ventanas y se recuerda. También puedes agrandar o achicar todo con **Ctrl y la rueda del ratón**. Debajo verás la versión instalada (por ejemplo «Detectame 1.3.0»): dila si pides ayuda.
7. Cuando termines, cierra la ventana o pulsa **Salir** (arriba a la derecha). Si abres la dirección del programa a mano en el navegador, te pedirá abrirlo desde su icono: es una protección para que ninguna otra página ni programa pueda manejarlo.
8. En **Configuración → Condiciones y privacidad** tienes las condiciones de uso, el aviso de privacidad (qué se envía a Anthropic y a Pangram, cuándo, y qué se queda en tu ordenador) y las licencias de los componentes de otros autores, que también están en el archivo `THIRD-PARTY-NOTICES.txt` de la carpeta de instalación.
9. El modo **Juez** es para uso literario y editorial: no es una prueba concluyente ni sirve para decidir sanciones académicas. Su PDF dice cuántos párrafos humanos confunde tu detector con IA o, si aún no lo has entrenado, que esa fiabilidad está sin medir.
10. Si algo falla, el archivo **detectame.log** de tu carpeta de datos (ver abajo) guarda qué pasó, sin tus claves ni el texto de tus libros.

## 5. Dónde se guardan tus datos

Detectame separa el programa de tus datos personales. Todo lo tuyo vive en una única carpeta de tu usuario:

```text
%APPDATA%\Detectame
```

(Para abrirla en el Explorador de archivos de Windows, pulsa `Windows + R`, escribe `%APPDATA%\Detectame` y pulsa Intro.)

Dentro encontrarás:

- `referencia.sqlite`: tu base de referencia (solo cifras, sin el texto de los libros).
- `biblioteca\`: las copias de los libros que hayas añadido en la pestaña Alimentar, para poder recalcular cifras.
- `modelo.joblib` y `modelo.json`: tu detector propio entrenado y sus resultados de medición.
- `config.env`: tus claves de Anthropic y Pangram, guardadas solo en este ordenador.
- `detectame.log`: registro técnico por si alguna vez hubiera que diagnosticar un fallo.

## 6. Alimentar la base con libros de Google Drive

Detectame no se conecta a Google: lee carpetas de tu ordenador. Para usar los libros que tienes en Drive, instala **Google Drive para ordenadores**, la aplicación gratuita de Google, y tu Drive aparecerá en el Explorador como una unidad más.

1. Descarga **Google Drive para ordenadores** desde la página oficial de Google, instálalo e inicia sesión con tu cuenta.
2. En sus preferencias elige **«Transmitir archivos»**: así no llena el disco, porque cada archivo se descarga cuando se abre.
3. Tu Drive aparece en el Explorador como una unidad, normalmente `G:\Mi unidad`.
4. En Detectame, abre **Alimentar**, pulsa **Elegir carpeta** y busca la carpeta de tus libros dentro de esa unidad.

Ojo con los **Documentos de Google**: en esa unidad no son archivos de verdad sino accesos directos a la web, y Detectame no puede leerlos. Ábrelos en Drive y descárgalos antes con **Archivo → Descargar → Microsoft Word (.docx)**.

## 7. Añadir textos de IA (la capa «IA de control»)

Para entrenar su detector, Detectame necesita, además de tus libros, textos escritos por IA: al menos de **3 IA distintas** y **30.000 palabras** en total. En la pestaña **Alimentar**, el recuadro **Textos de IA para comparar** te dice cuánto llevas.

- **La forma rápida:** pulsa **Añadir textos de IA de ejemplo**. Detectame trae seis relatos escritos por tres modelos de Claude y los añade solos. Si vuelves a pulsarlo, no los repite. Como son todos de la misma casa, conviene sumar textos de otras IA.
- **Pegar un texto:** pide a ChatGPT, Gemini u otra IA un relato o un capítulo, copia su respuesta y pégala en **Pegar texto de IA**. Elige en **Qué IA lo escribió** cuál ha sido (si no está en la lista, elige **Otra** y escribe su nombre), ponle un título si quieres y pulsa **Añadir a la capa de IA**. Tiene que tener al menos 150 palabras. El texto se guarda en tu `biblioteca\` como un archivo `.txt`.

## 8. Cómo actualizar sin perder tu biblioteca

1. Cierra Detectame pulsando el botón **Salir** dentro de la aplicación.
2. Descarga el nuevo `Detectame-Instalador-x.y.z.exe` desde GitHub y ejecútalo siguiendo los mismos pasos.
3. El instalador actualiza solo los archivos del programa. Tu base de referencia, tus libros de `biblioteca\`, tu modelo entrenado y tus claves en `%APPDATA%\Detectame` permanecen intactos.
4. Si la versión nueva mide los libros de otra manera, **Alimentar** te pedirá pulsar **Recalcular**. Solo se rehacen los libros que lo necesitan, varios a la vez; si ya está todo al día, te lo dice.

## 9. Cómo desinstalar

1. Abre **Configuración de Windows → Aplicaciones → Aplicaciones instaladas** (o usa el acceso directo **Desinstalar Detectame** en el menú Inicio) y elige **Desinstalar**.
2. Por seguridad, el desinstalador **no borra** la carpeta `%APPDATA%\Detectame`, para que nunca pierdas tu biblioteca ni tu base por accidente.
3. Si realmente quieres borrar también tus libros, la base y las claves, abre `%APPDATA%` en el Explorador de archivos y elimina la carpeta `Detectame` a mano. La carpeta `pywebview`, en el mismo sitio, guarda los ajustes de la ventana (colores, tamaño de la letra) y también puedes borrarla.
