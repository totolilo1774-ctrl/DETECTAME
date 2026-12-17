# Segunda pasada de diseño (UI UX Pro Max)

Revisión de Detectame 2.0 con la skill «UI UX Pro Max»: sistema de diseño generado, consultas de UX, tipografía y color,
y la lista de comprobación previa a la entrega (`references/pro-rules.md`). Las capturas nuevas están en `capturas-2/`.

## Qué recomendó la skill

- **Primera consulta** («desktop writing tool for novelists… AI-text detection»): estilo *Minimalism & Swiss*, morado IA
  `#7C3AED` con cian, Space Grotesk y DM Sans. Es justo el aspecto genérico de producto de IA que la dirección visual
  quiere evitar. Descartada.
- **Segunda consulta** («editorial manuscript writing app publishing»): mismo estilo, azul marino `#1E3A5F` con dorado de
  cita `#B45309` sobre `#F8FAFC`, y Cormorant Garamond con Libre Baskerville. Coincide con lo que ya tenemos (tinta azul
  sobre papel), lo que confirma la dirección.
- **UX y escritorio:** objetivos de 44 px (24 px como mínimo WCAG 2.2 en web), estados de encima, pulsado, foco y
  desactivado en todo control, ritmo de 4/8 px, escala tipográfica constante, movimiento con fichas compartidas (la
  salida más rápida que la llegada), estados vacíos con acción, listas de más de 50 elementos troceadas, separadores
  visibles en los dos temas y un solo grosor de trazo en los iconos. Para WinUI, *NavigationView* en modo
  *LeftCompact*: la barra lateral que se queda en iconos, que ya teníamos.

## Qué se queda y qué cambia

| Tema | Decisión | Por qué |
|---|---|---|
| Concepto «mesa del corrector», hoja y lápiz rojo | Se queda | Es lo memorable y lo que diferencia el producto. |
| Paleta tinta y papel | Se queda | La paleta editorial de la skill dice lo mismo; su morado IA, no. |
| Fuentes de la skill (Google Fonts) | Rechazadas | Se prohíben las descargas; Sitka y Segoe UI Variable cumplen el mismo papel. |
| Escala tipográfica | 13 → **14** px como mínimo | La skill no admite letra de 13 px; 14 es el «Body» de Windows. Escala: 14/15/17/21/28/40. |
| Espaciado | **Ritmo de 4 px** (`--e-1`…`--e-12`) | Había .35, .45, .55, .6, .9 rem sueltos; todos pasan al múltiplo de .25rem más cercano. |
| Zona de pulsación | **44 px** (`--toque`) en botones, campos, opciones, barra lateral, índice y resúmenes plegables | Los botones medían 34 px; los pequeños, 27. El pequeño se ve de 36 px y su zona llega a 44. |
| Llamadas del margen (‸ 72 %) | **32 px**, excepción documentada | 44 px se solaparían entre párrafos de una línea; cumple los 24 px de WCAG 2.2. |
| Subrayados del texto | Sin cambio de tamaño | Son texto en línea, excepción de WCAG; ganan un contorno al pasar el ratón. |
| Estados | Encima, **pulsado** (nuevo), foco y **desactivado legible** | Antes: brillo con `filter` y opacidad del 50 %. Ahora fondos por tema (`--acento-encima`, `--acento-hondo`, `--acento-pulsado`) y desactivado con borde de trazos. |
| Movimiento | Fichas `--dur-pulsar` 90 ms, `--dur-estado` 160 ms, `--dur-llegar` 240 ms | Solo color, fondo y borde (nada que mueva la maqueta). Con «reducir movimiento», nada. La aguja del tipómetro sigue siendo el único movimiento grande. |
| Iconos | Un trazo de **1,6 px** en todos (`vector-effect: non-scaling-stroke`) | Había 1,6, 1,8 y escalados distintos según el tamaño. |
| Separadores en oscuro | `--borde` `#363c49` → `#414857` | Apenas se veían sobre la pizarra. En claro, un punto más oscuros. |
| Densidad del corrector | El índice de capítulos pasa a **tira de botones** por debajo de 1600 px y a 130/150 % | Con tres columnas la línea del manuscrito se quedaba en unos 45 caracteres; ahora ronda los 68. |
| Biblioteca con cientos de libros | **Buscador** sin tildes y **tandas de 24** con «Mostrar más libros» | 366 fichas seguidas eran una pared; la skill pide trocear las listas largas. |
| Patrón «Product Demo + Features», revelado al desplazar | Rechazado | Es de página de aterrizaje, no de herramienta de escritorio. |

## Pendiente

- La ventana de Resultados mide 560 px de ancho: se ha comprobado a ese tamaño, no en modo apaisado ni a 375 px (no aplica
  a una aplicación de escritorio).
- Los diálogos `confirm()` y `alert()` de «Quitar libro» son los del sistema; un diálogo propio con «Deshacer» sería mejor.
