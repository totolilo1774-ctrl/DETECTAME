# Base de referencia inicial («clásicos»)

## Qué es

Detectame compara cada texto con una **base de referencia** de prosa humana. Hasta ahora esa base
empezaba vacía y cada persona tenía que alimentarla con sus propios libros. La base inicial es un
punto de partida que viene con el programa: las **medidas** de 28 obras en prosa escritas
originalmente en español, de autores muertos antes de 1946 y, por tanto, de dominio público en
España y en el resto de la Unión Europea.

Viven en `detectame/datos/base_inicial/`:

- `base_inicial.sqlite`: una base con el mismo esquema que la del usuario (la crea la clase
  `BaseReferencia`), con todas las obras en la capa «clasicos» y con su año real.
- `catalogo.json`: la procedencia de cada obra (edición, dirección de descarga, fecha, huella del
  archivo descargado), su licencia y lo que quitó la limpieza.

### Solo medidas, no textos

La base guarda, por cada obra, su ficha (autor, título, año, capa, palabras), una huella SHA-256 del
texto (para no meterla dos veces), las cuatro métricas de cada grupo de párrafos
(`variacion_frases`, `riqueza_lexica`, `inicios_repetidos`, `longitud_media_frase`) y los recuentos
de rasgos. **No guarda ni una frase de las obras**; el test `test_la_base_guarda_medidas_no_texto`
lo comprueba. La columna `ruta` lleva `gutenberg:<número>` en lugar de la carpeta de quien la
construyó.

No hace falta distribuir los textos: el análisis solo usa cifras. Las obras son de dominio público,
así que se podrían incluir, pero añadirían unos 16 MB al instalador sin aportar nada al análisis.
Quien los quiera los reconstruye con el script.

**En cifras:** 28 obras, 2.680.874 palabras y 28.004 grupos de párrafos medidos; la base ocupa 2,2 MB y el catálogo 36 kB. Descargadas el 2 de diciembre de 2026.

## Las obras

| Obra | Autor (muerte) | País | Año | Género | Palabras | Edición (Gutenberg) |
|---|---|---|---|---|---:|---|
| *Fortunata y Jacinta* | Benito Pérez Galdós (1920) | España | 1887 | novela | 394 823 | [#17013](https://www.gutenberg.org/ebooks/17013) |
| *Misericordia* | Benito Pérez Galdós (1920) | España | 1897 | novela | 83 907 | [#21831](https://www.gutenberg.org/ebooks/21831) |
| *Trafalgar* | Benito Pérez Galdós (1920) | España | 1873 | novela | 51 344 | [#16961](https://www.gutenberg.org/ebooks/16961) |
| *La Regenta* | Leopoldo Alas «Clarín» (1901) | España | 1885 (dos tomos, 1884 y 1885) | novela | 304 067 | [#17073](https://www.gutenberg.org/ebooks/17073) |
| *Su único hijo* | Leopoldo Alas «Clarín» (1901) | España | 1891 | novela | 89 356 | [#17341](https://www.gutenberg.org/ebooks/17341) |
| *Los pazos de Ulloa* | Emilia Pardo Bazán (1921) | España | 1886 | novela | 83 784 | [#18005](https://www.gutenberg.org/ebooks/18005) |
| *Cuentos de amor* | Emilia Pardo Bazán (1921) | España | 1898 | cuentos | 62 241 | [#55514](https://www.gutenberg.org/ebooks/55514) |
| *Pepita Jiménez* | Juan Valera (1905) | España | 1874 | novela | 56 638 | [#17223](https://www.gutenberg.org/ebooks/17223) |
| *La barraca* | Vicente Blasco Ibáñez (1928) | España | 1898 | novela | 52 943 | [#14944](https://www.gutenberg.org/ebooks/14944) |
| *Cañas y barro* | Vicente Blasco Ibáñez (1928) | España | 1902 | novela | 75 004 | [#57781](https://www.gutenberg.org/ebooks/57781) |
| *Cuentos valencianos* | Vicente Blasco Ibáñez (1928) | España | 1896 | cuentos | 40 704 | [#66514](https://www.gutenberg.org/ebooks/66514) |
| *El Niño de la Bola* | Pedro Antonio de Alarcón (1891) | España | 1880 | novela | 74 444 | [#59154](https://www.gutenberg.org/ebooks/59154) |
| *Sotileza* | José María de Pereda (1906) | España | 1885 | novela | 114 602 | [#49388](https://www.gutenberg.org/ebooks/49388) |
| *La hermana San Sulpicio* | Armando Palacio Valdés (1938) | España | 1889 | novela | 117 170 | [#31013](https://www.gutenberg.org/ebooks/31013) |
| *Niebla* | Miguel de Unamuno (1936) | España | 1914 | novela | 57 218 | [#49836](https://www.gutenberg.org/ebooks/49836) |
| *Abel Sánchez* | Miguel de Unamuno (1936) | España | 1917 | novela | 29 394 | [#44512](https://www.gutenberg.org/ebooks/44512) |
| *Tirano Banderas* | Ramón del Valle-Inclán (1936) | España | 1926 | novela | 48 994 | [#68154](https://www.gutenberg.org/ebooks/68154) |
| *La gaviota* | Fernán Caballero (1877) | España | 1849 | novela | 92 155 | [#23600](https://www.gutenberg.org/ebooks/23600) |
| *Pequeñeces* | Luis Coloma (1915) | España | 1891 (por entregas en 1890-1891) | novela | 140 773 | [#20011](https://www.gutenberg.org/ebooks/20011) |
| *Dulce y sabrosa* | Jacinto Octavio Picón (1923) | España | 1891 | novela | 84 468 | [#27064](https://www.gutenberg.org/ebooks/27064) |
| *Cuentos de amor de locura y de muerte* | Horacio Quiroga (1937) | Uruguay | 1917 | cuentos | 49 901 | [#13507](https://www.gutenberg.org/ebooks/13507) |
| *Pago Chico* | Roberto J. Payró (1928) | Argentina | 1908 | cuentos | 53 559 | [#62785](https://www.gutenberg.org/ebooks/62785) |
| *Cecilia Valdés o la Loma del Ángel* | Cirilo Villaverde (1894) | Cuba | 1882 | novela | 182 801 | [#28281](https://www.gutenberg.org/ebooks/28281) |
| *Angelina* | Rafael Delgado (1914) | México | 1895 (por entregas en 1893) | novela | 89 283 | [#16082](https://www.gutenberg.org/ebooks/16082) |
| *Sab* | Gertrudis Gómez de Avellaneda (1873) | Cuba | 1841 | novela | 54 280 | [#75126](https://www.gutenberg.org/ebooks/75126) |
| *Las fuerzas extrañas* | Leopoldo Lugones (1938) | Argentina | 1906 | cuentos | 45 366 | [#65689](https://www.gutenberg.org/ebooks/65689) |
| *Tradiciones peruanas (selección)* | Ricardo Palma (1919) | Perú | 1872 (selección; la primera serie es de 1872 y las últimas de 1910) | tradiciones | 48 087 | [#21282](https://www.gutenberg.org/ebooks/21282) |
| *El filibusterismo* | José Rizal (1896) | Filipinas | 1891 | novela | 103 568 | [#30903](https://www.gutenberg.org/ebooks/30903) |

Todas en la capa «clasicos». La dirección de descarga, la fecha, la huella del archivo y la nota de licencia de cada una están en `catalogo.json`.

Criterios: novelas sobre todo y algunas colecciones de cuentos; España (20 obras de 13 autores) y
América y Filipinas (8 obras de 8 autores); del romanticismo (1841) a las vanguardias (1926); tonos
que van del costumbrismo y el humor al naturalismo, el modernismo, lo fantástico y la novela de
ideas.

### Lo que se quedó fuera y por qué

- **Pío Baroja** (murió en 1956), **Ramón Pérez de Ayala** (1962), **Manuel Gálvez** (1962),
  **Benjamín Jarnés** (1949) y **Carlos María Ocantos** (1949): todavía no son de dominio público en
  España.
- **Jorge Isaacs** (*María*), **Alberto Blest Gana** y **Eduardo Acevedo Díaz**: no tienen edición en
  español en Project Gutenberg. Se pueden añadir más adelante desde Wikisource.
- **Rubén Darío**: su prosa en Gutenberg viene en tomos de unas *Obras completas* que mezclan verso
  y prosa, reúnen textos de muchos años (no hay un año de publicación claro) y alguno lleva
  material de compiladores aún protegidos (Alberto Ghiraldo murió en 1946).
- **Javier de Viana**, *Ranchos*: la edición de Gutenberg es de 1920 y no he podido comprobar el año
  de la primera edición. Sin año fiable, mejor no.
- Ediciones escolares estadounidenses con introducción, notas y vocabulario en inglés: se han
  evitado; siempre hay otra edición solo en español.

## Cómo se limpió cada texto

1. Se corta lo que hay entre las marcas `*** START OF ...` y `*** END OF ...` de Gutenberg: fuera la
   cabecera, la licencia y el pie.
2. Por cada edición, el catálogo del script fija dónde empieza y dónde acaba la obra (expresiones
   regulares `desde` y `hasta`). Fuera quedan portadas, notas del transcriptor, listas de «obras del
   mismo autor», índices, glosarios, anuncios del editor y los **prólogos de otras personas**. Dos
   casos importantes: el prólogo de Galdós a *La Regenta* y el de Ventura García Calderón a
   *Angelina* (que murió en 1959 y aún tiene derechos); también la semblanza de Avellaneda que trae
   la edición de *Sab*. Se conservan los prólogos que forman parte de la ficción (el de Víctor Goti
   en *Niebla*, el del editor de las cartas en *Pepita Jiménez*, el prólogo de *Tirano Banderas*) y
   las notas del propio autor.
3. Se quitan las marcas de cursiva y negrita (`_así_`, `=así=`, `#así#`), los avisos de ilustración y
   de página, y las líneas «Produced by…».
4. Cada párrafo de 12 palabras o más se clasifica por idioma contando palabras vacías (español,
   inglés, francés, italiano, catalán); los que no salen en español se quitan (citas latinas,
   francesas, versos en otra lengua). Si una obra entera no saliera en español con al menos el 85 %
   de las palabras vacías, se descartaría; ninguna lo ha necesitado.

## Cómo reconstruirla

Desde la raíz del repositorio, con una carpeta propia y vacía para las descargas, fuera del
repositorio:

```
.venv\Scripts\python.exe -I scripts\construir_base_inicial.py --cache C:\ruta\a\descargas
```

- Descarga cada obra una vez (las siguientes veces la toma de la caché), con unos segundos entre
  peticiones y un User-Agent genérico. Prueba primero `www.gutenberg.org` y, si no responde, el
  espejo oficial `gutenberg.pglaf.org` (el 2 de diciembre de 2026 la web principal estaba en
  mantenimiento y todo vino del espejo).
- `-I` aísla a Python: ningún archivo de la carpeta de descargas puede cargarse como módulo. Lo
  descargado se lee como texto y nunca se ejecuta.
- `--solo-limpiar` descarga y limpia sin construir la base; los textos limpios quedan en
  `<caché>/limpios` para revisarlos.
- Hay que reconstruirla cuando cambie `VERSION_METRICAS` o `MIN_PALABRAS_PARRAFO` en
  `detectame/referencia.py`: el test `test_version_de_las_metricas_es_la_del_programa` falla hasta
  que se haga.

La medida es determinista: con los mismos archivos y el mismo programa salen las mismas cifras.
Gutenberg corrige a veces sus ediciones; si cambia un archivo, cambia su `sha256_bruto` en el
catálogo y, quizá, el recorte `desde`/`hasta` deja de encontrarse (el script lo avisa y descarta la
obra en vez de medir de más).

## Razonamiento legal (no es asesoramiento jurídico)

- **España.** La Ley de Propiedad Intelectual da 70 años tras la muerte del autor, pero su
  disposición transitoria cuarta mantiene los 80 años de la ley de 1879 para los autores que
  murieron antes del 7 de diciembre de 1987. El plazo se cuenta desde el 1 de enero siguiente a la
  muerte. En 2026 son de dominio público los autores muertos en 1945 o antes. El más tardío de la
  lista murió en 1938 (Palacio Valdés y Lugones): libre desde 2019.
- **Unión Europea.** La Directiva 2006/116/CE fija 70 años tras la muerte y respeta los plazos
  nacionales más largos que ya corrieran, como el español. Para autores de fuera de la UE (Cuba,
  Argentina, Uruguay, México, Perú, Filipinas) la UE no concede más plazo que el de su país de
  origen ni que el propio (comparación de plazos), así que basta con el límite español.
- **Estados Unidos** (donde está Project Gutenberg): todas las obras se publicaron antes de 1931.
- **Ediciones y prólogos.** La transcripción de una obra de dominio público no crea derechos nuevos
  sobre el texto, pero los prólogos, notas y estudios de editores sí pueden tenerlos. Por eso se
  quitan, sobre todo los de autores muertos después de 1945.
- **Marca Project Gutenberg.** Su licencia regula la redistribución de sus archivos con su marca.
  Aquí no se redistribuye ningún archivo ni texto; solo cifras derivadas, sin la marca. El catálogo
  cita el número de cada edición como fuente.
- **Medidas.** Además, lo que se distribuye son estadísticas (longitudes de frase, riqueza léxica,
  recuentos), que no reproducen la obra.

## Lo que falta para usarla en el programa

Este paso deja los datos listos; el programa todavía no los usa. Hará falta:

1. Una función, por ejemplo `BaseReferencia.importar_base_inicial(ruta)`, que copie a la base del
   usuario las filas de `libros`, `parrafos`, `parrafos_sin_medir`, `rasgos`, `parrafos_rasgos` y
   `libros_version`, renumerando los `id` (los de la base inicial chocarán con los del usuario),
   saltando las obras cuya `huella` ya esté y en una sola transacción. Después, `_invalidar()`.
2. Decidir cuándo se ofrece: al crear una base nueva, o con un botón («Añadir los clásicos de
   dominio público»), y cómo se quitan (por la ruta `gutenberg:`).
3. «Recalcular» no puede rehacer estas obras, porque su `ruta` no apunta a un archivo: si cambia
   `VERSION_METRICAS`, hay que reconstruir la base inicial con el script, publicarla con la nueva
   versión y sustituir las filas `gutenberg:` del usuario por las nuevas. Hasta entonces,
   `recalcular()` las daría por «No encuentro el archivo».
4. El instalador ya copia toda la carpeta `detectame/datos`, así que la base viaja sin tocar
   `empaquetado/detectame.spec`.
