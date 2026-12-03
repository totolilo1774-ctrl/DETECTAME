# Relevo: estado de Detectame (3 de diciembre de 2026)

Resumen de todo el trabajo hecho con Claude entre el 29 de noviembre y el 3 de diciembre, para que otra sesión (u otra
persona) lo retome sin perder nada.

## 1. Qué es y quién decide

- **Detectame:** aplicación de escritorio para Windows que dice si un texto en español suena escrito con IA y explica
  por qué, con cifras comparadas con una base de libros humanos que elige el usuario. Funciona en el propio ordenador.
- **Modos:** Corrector (textos propios, con «Propuestas de reescritura»), Juez (textos ajenos, veredicto e informe
  PDF), Rasgos de IA (anexo con ejemplos), Biblioteca (la base de referencia) y Ajustes.
- **Autor y dueño:** Óscar Montejo, novelista en español de España, no programador. Escribe con ironía. Decide lo que
  afecta al resultado y deja lo técnico a Claude. Hay que hablarle claro, sin jerga y sin tono de folleto.
- **Repositorio:** `C:\Users\totol\Projects\detectame`, en GitHub `totolilo1774-ctrl/DETECTAME`, rama de trabajo
  `construccion`. **El repositorio es público.** Hacerlo privado está pendiente y es decisión del autor.
- **Datos reales del autor:** `%APPDATA%\Detectame`, con 366 libros en la base (clasicos 106, moderna 46, traducida 190,
  ia_control 24). **No se tocan nunca.** Cualquier copia de prueba se arranca con `DETECTAME_DATOS` apuntando a una
  carpeta temporal, y antes de nada se comprueba que `/api/libros` devuelve 0 libros. Nunca se toca el puerto 8765, el
  del programa del autor.
- **Corpus privado:** `corpus/` guarda la novela del autor. Nunca se lee, se cita ni se sube.

## 2. Versión instalada y estado del código

- **Instalado en el portátil:** Detectame **2.1.0**, en `%LOCALAPPDATA%\Programs\Detectame`, con acceso directo en el
  escritorio. Se abre en su propia ventana (pywebview sobre WebView2).
- **Último commit subido:** `bdc6945`. Contiene los nueve fallos de la segunda revisión y la base de partida.
- **Sin commit, a medias y SIN REVISAR:** la tanda de «funciones de producto» (14 archivos modificados y 8 nuevos). Se
  cortó dos veces, primero por la red y después por el límite de uso; el último paso era `nivelDe` en `nucleo.js`.
  Antes de hacer commit: terminarla, pasar todas las pruebas y revisarla.
- **Pruebas:** 772 en verde en `bdc6945` (`.venv\Scripts\python.exe -m pytest -q`), más `node --test tests/js`.
- **Fabricación:**
  - `.venv\Scripts\python.exe -m PyInstaller --noconfirm empaquetado/detectame.spec`, y después
    `"%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" empaquetado\instalador.iss`. Instalador en `dist\instalador\`.
  - **Mirar siempre que el registro termine en «COLLECT … completed» y que `/api/salud` dé la versión esperada.** Una
    fabricación falló una vez sin que se notara.
  - La versión vive solo en `detectame/__init__.py`.
- **Instalar sin cortar nada:**
  1. Comprobar que el programa del autor no está recalculando: `GET /api/recalcular` con la cabecera
     `X-Detectame-Token` sacada de `%APPDATA%\Detectame\sesion.json`.
  2. Cerrarlo con `POST /api/salir`.
  3. Instalar con `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS=desktopicon`.
  4. Volver a abrirlo.

## 3. Lo hecho, por etapas

1. **Construcción de las 18 tareas del plan**, por relevos: corrector, juez, PDF, humanizador, base de referencia,
   detector propio, instalador.
2. **Peticiones del autor:**
   - ventana propia en lugar del navegador;
   - Google Drive descartado: se usa Google Drive para ordenadores y «Elegir carpeta»;
   - fichas de libro incompletas permitidas;
   - frases del comparador con recuentos y «de cada 1000»;
   - ventana de resultados aparte;
   - cinco temas de color y tamaño de texto;
   - barra de progreso al recalcular;
   - recálculo incremental y en paralelo, de unos 20 minutos a 5;
   - textos de IA de ejemplo (seis relatos de tres modelos de Claude) y caja para pegar textos de IA;
   - las IA se cuentan por familia, con la primera palabra del autor;
   - botón «Editar» en las fichas;
   - anexo «Rasgos de IA».
3. **Primera revisión para la venta** (`docs/revision/`): seguridad, código, pruebas, accesibilidad, rendimiento y
   venta. Se aplicaron lo «imprescindible» y lo «muy recomendable»:
   - contraseña de sesión y protección frente a otras webs;
   - tope contra archivos trucados;
   - registro de errores sin claves ni texto del libro;
   - versión única;
   - licencias de terceros y condiciones de uso y privacidad, como plantillas con «[RELLENAR]»;
   - «Propuestas de reescritura» en lugar de «humanizador»;
   - claves en el almacén de credenciales de Windows;
   - arranque de 30 s a 7 s;
   - tolerancia a fallos por bloque;
   - accesibilidad;
   - pruebas de la página con Node;
   - CI endurecida.
4. **Diseño:**
   - 2.0, «la mesa del corrector»: tinta y papel, lápiz rojo y tipómetro;
   - 2.1, segunda pasada con la skill **UI UX Pro Max**, ya instalada en `~/.claude/skills/ui-ux-pro-max`, revisada a
     mano porque SkillSpector no conectaba.
5. **Segunda revisión** (`docs/revision-2/`):
   - nueve fallos, ya arreglados en `bdc6945`;
   - diseño: «se ve anticuada»;
   - producto: mercado, competencia y precio.
6. **Base de partida:** 28 obras de dominio público en España y la UE, de autores muertos en 1938 o antes, con 2,68
   millones de palabras. Va en `detectame/datos/base_inicial/` (solo cifras, procedencia en `catalogo.json`) y se
   rehace con `scripts/construir_base_inicial.py`. **Aún no está conectada a la aplicación.**

## 4. Decisiones del autor vigentes

- **Diseño elegido para la próxima versión:** «Estudio de escritura», al estilo de iA Writer, Ulysses o Craft, con
  materiales de Windows 11:
  - la página del manuscrito en el centro;
  - un veredicto compacto en forma de pastilla;
  - la explicación en un panel lateral;
  - la serifa solo en el texto del libro.

  Las causas de que la 2.1 se vea anticuada están en `docs/revision-2/01-diseno.md`.
- **Funciones aceptadas («Ahora» de `docs/revision-2/03-producto.md`)**, en curso en la tanda sin commit:
  1. Botón para cargar la base de partida.
  2. Veredicto con «zona gris» y margen de error a la vista.
  3. «Informe para el autor» en el Juez.
  4. Interruptor «Trabajar sin conexión», aplicado también en el servidor.
  5. «Variedad del español» en Ajustes.
  6. «Esto es mi estilo» en el Corrector.
- **Textos de IA de Claude:** cuentan como una sola IA. Para entrenar hacen falta tres familias distintas.
- **Libros en otro idioma o de autoayuda en su base:** el autor los quiere conservar.
- **Modo Juez:** se vende para uso literario y editorial, no académico, por las normas de Anthropic.

## 5. Siguiente paso, en orden

1. Terminar la tanda de funciones de producto. Si la sesión que la llevaba no se puede retomar, mirar el `git diff`
   actual y completar lo que falte. Pasar todas las pruebas y revisarla antes de hacer commit.
2. Rediseño «Estudio de escritura», que integre esas funciones.
3. Revisión, fabricación de la 2.2.0 o la 3.0.0, instalación y commit.

**Más adelante** (lista «Siguiente» de la revisión de producto):
- juzgar en lote para concursos;
- devolver el Word con las marcas como comentarios;
- hoja de calibración;
- comparar versiones del manuscrito.

**Pendientes del autor, antes de vender:**
- hacer privado el repositorio y elegir licencia;
- rellenar los «[RELLENAR]» de `docs/legal/` y que los revise un abogado;
- preguntar a Pangram por escrito si permite este uso;
- elegir pasarela de pago: Paddle o Stripe, porque Lemon Squeezy ya no admite tiendas nuevas;
- certificado de firma de código;
- búsqueda profesional de la marca «Detectame».

## 6. Lecciones para quien siga

- **Fabricación:** comprobar el código de salida de PyInstaller en sí, no el de un `grep` posterior.
- **Pruebas que borran:** nunca ejecutar `--borrar-claves` ni nada que borre sin `DETECTAME_DATOS` temporal.
- **Ayudantes en paralelo:**
  - cada uno con archivos propios y su propia subcarpeta de borrador;
  - antes de arrancar su copia de prueba, que compruebe que la carpeta de datos está vacía.
- **Revisiones:** cada tanda pasa por un revisor antes del commit.
- **Capturas con títulos reales** de la biblioteca del autor: no se suben, porque el repositorio es público.
- **Registro de task-observer:** `C:/Users/totol/task-observer`. Hasta hoy, sin observaciones.
