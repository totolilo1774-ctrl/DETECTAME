# Dirección visual de Detectame 2.0

## Tema, público y tarea

- **Tema:** la mesa del corrector de pruebas. Galeradas, lápiz rojo, signos de corrección en el margen, el tipómetro del
  linotipista.
- **Público:** novelistas y editores en español, muchos mayores de 50 años y no técnicos.
- **Tarea principal:** enseñar qué partes de un texto suenan a máquina, con pruebas, y dejar que el autor decida.

## Por qué cambia

La versión actual tiene fondo marrón oscuro, acento naranja arcilla, cajas iguales apiladas y títulos en versalitas. Es
justo el aspecto genérico de una página generada por IA, lo peor que le puede pasar a un detector de IA.

## Color

Tinta y papel de imprenta, no crema ni terracota.

| Nombre | Claro | Oscuro | Uso |
|---|---|---|---|
| papel | `#F7F7F4` (blanco gris de galerada) | `#1B1F27` (pizarra) | fondo de la mesa |
| hoja | `#FFFFFF` | `#232833` | la página del manuscrito y los paneles |
| tinta | `#1E2433` (azul tinta) | `#E7E9EE` | texto |
| grafito | `#5B6270` | `#A3A9B6` | texto secundario, reglas |
| cobalto | `#2F4BA0` | `#8FA6F0` | acciones y foco: el lápiz azul del editor |
| lápiz rojo | `#C0182D` | `#FF7A85` | solo marcas de IA y el veredicto alto: el rojo del corrector |
| resaltado | `#FFF1B8` | `#4A4120` | fondo de los subrayados leves |

Los temas Papel (sepia) y Alto contraste se rehacen con estos mismos papeles, con valores propios.

## Tipografía

Fuentes de Windows, sin descargas.

- **Manuscrito:** Sitka Text, la letra de lectura de Windows hecha para pantalla. Si no está, Cambria y después Georgia.
  Interlineado de 1,65 y unos 68 caracteres por línea.
- **Interfaz:** Segoe UI Variable. Si no está, Segoe UI.
- **Títulos de pantalla:** Sitka Display (o Sitka Heading) en tamaño grande, redonda y sin mayúsculas forzadas.
- **Escala:** 14 / 15 / 17 / 21 / 28 / 40, en rem para que funcione el tamaño de texto (ver `segunda-pasada.md`).

## Composición

```
┌────────┬──────────────────────────────────────────────┐
│ ⌕ logo │  Corrector                                    │
│        │  ┌──────────── hoja ───────────┐  margen     │
│ ✎ Corr │  │ Capítulo II                 │  ‸ 72 %     │
│ ⚖ Juez │  │ En un mundo donde la tecno- │  ✎ rasgo    │
│ ¶ Rasg │  │ logía avanza…  (subrayado   │             │
│ ▤ Bibl │  │ en lápiz rojo)              │             │
│ ⚙ Ajus │  └─────────────────────────────┘             │
└────────┴──────────────────────────────────────────────┘
```

- **Barra lateral fija** con iconos SVG dibujados para el programa y el nombre de cada sección, que ya no son pestañas
  de texto.
- **El manuscrito es una hoja.** Va sobre la mesa, centrado y alineado a la izquierda. Las marcas se ven como
  correcciones de lápiz rojo: subrayado de trazo irregular y, en el margen, el signo de llamada (‸) con el porcentaje.
- **El veredicto es un tipómetro:** una regla de 0 a 100 con marcas, la aguja en la cifra y la categoría escrita al
  lado. Sin semicírculos ni degradados.
- **Biblioteca** (la antigua Alimentar): los libros como lomos o fichas en una cuadrícula, con un gran espacio para
  soltar archivos arriba. La parte técnica va en un panel plegable, «Estado de la base», con la barra hacia las 200.000
  palabras.
- **Bienvenida, la primera vez:** tres pasos reales (analiza un texto, añade tus libros, conecta tu clave si quieres
  más). Son una secuencia, así que llevan número.
- **Estados vacíos:** una frase útil, con una pizca de ironía, y un botón de acción.

## Principios

1. **Lo memorable es la hoja con el lápiz rojo.** Todo lo demás es callado: superficies planas, sin sombras de tarjeta
   ni degradados.
2. **El rojo solo aparece donde hay sospecha de IA.** El azul es para lo que el usuario puede hacer.
3. **Un solo botón principal por pantalla.**
4. **Las palabras son del usuario, no del sistema:** Biblioteca, no «base de referencia» como título; Ajustes, no
   Configuración.
5. **Movimiento solo como respuesta.** Al terminar el análisis, la aguja del tipómetro se desliza una vez. Con «reducir
   movimiento» activado, no se mueve.
6. **Se conservan la accesibilidad conseguida** (contraste, foco visible, regiones vivas, tamaño de texto) **y los
   cinco temas.**
