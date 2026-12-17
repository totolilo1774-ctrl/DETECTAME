# Revisión de Detectame antes de venderlo

30 de noviembre de 2026 · versión revisada: 1.3.0 (commit `4e8b9d1`)

Seis revisiones hechas a la vez, cada una por un especialista distinto. Ninguna tocó el código.
Los informes completos están en esta misma carpeta:

| Informe | Qué mira | Veredicto en una línea |
|---|---|---|
| [01-seguridad.md](01-seguridad.md) | ataques, claves, instalador | Nada grave ni crítico. 6 puntos medios, 7 leves. Dependencias sin vulnerabilidades conocidas. |
| [02-codigo.md](02-codigo.md) | orden y mantenimiento | Funciona, pero hay deuda: un archivo enorme, reglas duplicadas que ya no coinciden, sin registro de errores, sin número de versión único. |
| [03-pruebas.md](03-pruebas.md) | pruebas automáticas | 588 pruebas y 91 % de cobertura en el servidor. La página (2.100 líneas) no tiene ninguna prueba. |
| [04-accesibilidad.md](04-accesibilidad.md) | uso por cualquiera | 1 fallo crítico: no se puede agrandar el texto. 6 serios. El contraste de los temas, bien. |
| [05-rendimiento.md](05-rendimiento.md) | velocidad y tamaño | Tarda 30 s en abrir. Se puede bajar a 8-12 s. El análisis rápido puede ir 2,6 veces más deprisa. |
| [06-venta.md](06-venta.md) | licencias, leyes, cobrar | Lo más urgente: el repositorio es público y sin licencia. Hay que ajustar el modo Juez y el humanizador a las normas de Anthropic. |

Aviso: lo legal es una orientación para un no jurista, no asesoramiento legal. Antes de vender conviene que lo
revise un abogado o una gestoría.

---

## 1. Imprescindible antes de vender

### Decisiones tuyas (no son de código)

1. **Hacer privado el repositorio de GitHub y poner una licencia propia.** Ahora es público y sin licencia: cualquiera
   ve el código y, cuando se publique una versión, puede descargarse el instalador gratis desde GitHub. *(06-venta)*
2. **Para qué se vende el modo Juez.** Las normas de uso de Anthropic tratan como de alto riesgo decidir si alguien ha
   hecho trampa en lo académico: exigen revisión humana y avisar a la persona. Recomendación: venderlo para uso
   literario y editorial (manuscritos, concursos, editoriales), no para colegios ni universidades. Si se vende para
   educación, en la UE puede contar como sistema de IA de alto riesgo desde diciembre de 2027. *(06-venta)*
3. **El humanizador no se puede anunciar como «para que no te pillen».** Las normas de Anthropic prohíben ayudar al
   plagio y a saltarse las reglas de otras plataformas. Propuesta: llamarlo **«Propuestas de reescritura»** y
   presentarlo como ayuda de estilo para tus propios textos. *(06-venta)*
4. **Pangram:** sus condiciones no prohíben este uso, pero tampoco lo permiten con claridad. Hay que preguntarles por
   escrito antes de venderlo con esa opción. *(06-venta)*
5. **Cobro:** Lemon Squeezy dejó de admitir tiendas nuevas. Usa Paddle o Stripe como «vendedor oficial»: ellos se
   ocupan del IVA europeo y de las facturas. *(06-venta)*
6. **Firma del instalador** (certificado de firma de código, unos cientos de euros al año). Sin firma, Windows avisa
   de que «protegió su PC» y muchos compradores se asustan. *(01-seguridad, 06-venta)*

### Arreglos técnicos (los puedo hacer yo)

7. **Agrandar el texto.** Permitir Ctrl+rueda y Ctrl+más/menos en la ventana y añadir «Tamaño del texto» en
   Configuración → Apariencia. *(04-accesibilidad, crítico)*
8. **Archivo de licencias de terceros** (THIRD-PARTY-NOTICES), terminar la licencia del diccionario (está a medias) y
   dejar fpdf2 como exige su licencia LGPL. *(06-venta, 02-codigo)*
9. **Condiciones de uso y aviso de privacidad** dentro del programa y del instalador: qué se envía a Anthropic y a
   Pangram, qué se guarda en el ordenador y el derecho de desistimiento. *(06-venta)*
10. **Honestidad en los textos:**
    - que el PDF del Juez diga la tasa de falsos positivos medida del detector;
    - suavizar en el README que los libros anteriores a 2022 «garantizan» autoría humana;
    - revisar el coste por novela que se promete. *(06-venta)*
11. **Un EPUB o DOCX trucado puede bloquear el programa** porque se descomprime sin límite (bomba zip). Hay que
    ponerle tope. *(01-seguridad)*
12. **Que otra web no pueda manejar el programa por debajo:** cabeceras contra el «clickjacking» y una contraseña
    interna por sesión entre la ventana y el servidor. *(01-seguridad)*
13. **Un número de versión único**, visible en el programa, en el instalador y en el PDF. Así se puede dar soporte.
    *(02-codigo)*
14. **Registro de errores en el servidor**, para poder averiguar qué pasó cuando un cliente diga «se ha roto».
    *(02-codigo)*
15. **Contar palabras igual en la página y en el servidor:** la página cuenta «canción» o «también» como dos palabras
    y el porcentaje cambia tras aplicar una reescritura. *(02-codigo, 03-pruebas)*

## 2. Muy recomendable

- **Abrir en 8-12 s en vez de 30:**
  - cargar las piezas de Anthropic y Pangram solo cuando se usan;
  - sustituir scikit-learn por un cálculo sencillo, con el mismo modelo, que además ahorra 75 MB de memoria y 88 MB
    de disco. *(05-rendimiento)*
- **Análisis rápido 2,6 veces más deprisa:**
  - evitar miles de consultas repetidas a la base;
  - reutilizar las cifras entre análisis. *(05-rendimiento)*
- **Pruebas de la página**, sobre todo de lo que reconstruye tu manuscrito al aplicar una reescritura, y una prueba de
  punta a punta: pegar texto → analizar → resultados → PDF. *(03-pruebas)*
- **Accesibilidad:**
  - anunciar cuándo termina un análisis;
  - que los subrayados digan su intensidad;
  - que la ventana de resultados no robe el foco;
  - bordes de las casillas con más contraste;
  - que la barra de pestañas no se salga con letra grande. *(04-accesibilidad)*
- **Fallos que pierden trabajo o confunden:**
  - un fallo de Claude en un bloque hace desaparecer los hallazgos sin avisar;
  - un error en un bloque tira un análisis completo ya pagado;
  - entrenar y recalcular a la vez pueden pisarse;
  - una actualización de scikit-learn descarta el detector entrenado sin decir nada. *(02-codigo, 03-pruebas)*
- **Memoria:** los análisis terminados no se liberan nunca y el historial de «Deshacer» crece sin límite.
  *(02-codigo, 05-rendimiento)*
- **La construcción en GitHub:**
  - fijar las versiones de las herramientas;
  - usar el mismo Python que en el portátil (3.13);
  - quitar permisos de escritura que no hacen falta;
  - pasar las pruebas en cada cambio, no solo al publicar. *(01-seguridad, 02-codigo)*
- **Claves guardadas sin cifrar** en `config.env`: usar el almacén de credenciales de Windows. *(01-seguridad,
  06-venta)*
- **Marca:** no hay ninguna «Detectame» registrada, pero hay parecidas (DETECTAMET, DETECTA) y el nombre es bastante
  descriptivo. Antes de registrarla, una búsqueda profesional en la OEPM y la EUIPO. *(06-venta)*

## 3. Más adelante

- **Ordenar el código:**
  - partir `web.py` (900 líneas en un solo bloque);
  - una sola fuente para reglas y nombres de capas;
  - quitar las comprobaciones de base que se repiten en cada petición. *(02-codigo)*
- **Actualizaciones:** un aviso de «hay versión nueva» dentro del programa y sumas de comprobación del instalador.
  *(01-seguridad)*
- **Instalador más ligero:**
  - quitar piezas que no se usan (`pytest`, `pygments`, `setuptools`);
  - borrar los instaladores viejos de `dist/instalador`, que ocupan 483 MB. *(05-rendimiento)*
- **Desinstalar:** ofrecer borrar también las claves. *(01-seguridad)*
- **Pruebas lentas o frágiles:**
  - las que miden tiempos;
  - los avisos de bases SQLite sin cerrar, que pueden ser una fuga real. *(03-pruebas)*

## Lo que está bien y no hay que tocar

- **Seguridad:**
  - el servidor solo escucha en el propio ordenador;
  - rechaza las peticiones de otras webs;
  - los nombres de archivo subidos son seguros;
  - el texto del autor nunca se interpreta como código;
  - ninguna dependencia tiene vulnerabilidades conocidas.
- **Contraste:** el texto se lee bien en los cinco temas, y el de alto contraste lo pasa todo.
- **Rendimiento de la página:** una novela entera se pinta en menos de una décima de segundo.
- **Repositorio limpio:** no hay textos de libros con derechos, ni claves, ni rastro de la carpeta `corpus/` en el
  historial.
