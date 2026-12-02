# Segunda revisión de Detectame (versión 2.1)

2 de diciembre de 2026. Tres revisiones hechas a la vez, sin tocar el código y siempre con datos inventados en carpetas
temporales:

- [01-diseno.md](01-diseno.md): diseño y experiencia de uso, con 25 capturas en `capturas/`.
- [02-funcionamiento.md](02-funcionamiento.md): prueba de todos los flujos con una novela inventada de 90.000
  palabras.
- [03-producto.md](03-producto.md): funciones que faltan, mercado, competencia y precio.

## 1. Fallos (se arreglan primero)

| Gravedad | Fallo |
|---|---|
| Alto | Tras un análisis completo, «Reanalizar» no hace nada visible: la confirmación de coste queda dentro de una zona oculta. |
| Medio | Los .txt guardados con la codificación antigua de Windows (CP1252) pierden rayas, comillas y el €. |
| Medio | Con una clave falsa, el análisis completo «termina» sin veredicto y con 33 avisos, en lugar de un único «clave no válida». |
| Medio | El error de «Propuestas de reescritura» sale en inglés y con datos técnicos. |
| Medio | El PDF no muestra los emojis. |
| Bajo | Dos subidas simultáneas del mismo libro: la segunda dice «puede que esté dañado». |
| Bajo | Falta de concordancia en un aviso («se conservan la explicación»). |
| Bajo | La limpieza de memoria borra análisis completos terminados hace segundos. |
| Bajo | En modo navegador, la ventana de resultados salta sola y el navegador la bloquea. |

## 2. Por qué se ve anticuada (diseño)

La versión 2.1 parece una página web de 2014, no una aplicación de Windows de 2026. Las causas que señala la revisión:

- **Tipografía:** la serifa en todos los títulos, de modo que el manuscrito deja de destacar.
- **Botones y enlaces:**
  - seis botones con borde, en fila, al estilo Bootstrap;
  - enlaces subrayados que hacen de botones.
- **Líneas discontinuas** para tres cosas distintas: lo desactivado, lo seleccionado y la zona de soltar archivos.
- **Superficies:**
  - todo plano, sin materiales ni capas de Windows 11 y con esquinas casi rectas;
  - barras de progreso y desplegables sin estilo.
- **Ruido visual:**
  - textos del tipo «A · B · C»;
  - avisos amarillos en casi todas las pantallas.
- **El veredicto:** la regla es fina y técnica, y la cifra se repite tres veces.
- **La Biblioteca:** fichas con una franja de color en un lado.
- **Colores:**
  - paleta de tinta y papel muy conservadora y tema Papel en crema;
  - en oscuro, el botón principal parece desactivado.
- **Problemas de uso:**
  - a 1440×900, «Analizar» y sus mensajes de error quedan por debajo del pliegue;
  - el manuscrito empieza a unos 840 píxeles de la parte de arriba;
  - el rojo aparece en casi todo y deja de significar algo;
  - la ventana de resultados se abre sola y la principal pierde su panel.

**Tres direcciones posibles:**

1. **Fluent nativo:** aspecto de aplicación de Windows 11, con materiales Mica, controles redondeados y capas.
2. **Estudio de escritura**, al estilo de iA Writer, Ulysses o Craft: la página del manuscrito en el centro, un
   veredicto compacto en forma de pastilla, la explicación en un panel lateral y la serifa solo en la página.
3. **Herramienta de precisión**, al estilo de Linear o Arc: densa, neutra, rápida, con atajos de teclado.

**Recomendación de la revisión:** la 2, hecha con los materiales de Fluent.

## 3. Producto (aceptado por el autor)

**Ahora:**
- una base de partida ya hecha, con clásicos de dominio público y textos de IA de tres marcas;
- un veredicto con «zona gris» y su margen de error siempre a la vista;
- un informe para enviar al autor señalado;
- un interruptor visible de «sin conexión»;
- la variedad del español como ajuste;
- un botón «esto es mi estilo».

**Siguiente:**
- juzgar en lote para concursos, con plicas anónimas, tope de gasto y aviso de duplicados;
- devolver el Word con cada marca como comentario;
- un umbral de error y una hoja de calibración;
- comparar versiones del manuscrito y un archivo de autoría;
- cifras por variedad del español.

**Más adelante:**
- versión para Mac;
- perfil de estilo a lo largo del tiempo;
- integración con Scrivener y Word.

**Precio orientativo:** licencia Escritor de 49 a 69 € en un pago, Editorial de 149 a 249 € al año, y licencia por
concurso de 99 a 299 €.
