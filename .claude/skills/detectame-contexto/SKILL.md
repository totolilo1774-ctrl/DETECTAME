---
name: detectame-contexto
description: Contexto completo del proyecto Detectame (detector de IA para textos literarios en español con explicación exacta del porqué, alimentador de literatura humana, detector propio, humanizador con control de calidad e instalador para Windows). Úsala siempre que se trabaje en el repositorio Detectame, se retome su construcción, se hable del detector, de Pangram, del alimentador, de la base de referencia, del humanizador, del modo corrector o juez, o el autor pregunte «¿por dónde íbamos?», aunque no nombre la aplicación.
---

# Detectame: contexto para retomar el trabajo

Esta skill resume la conversación en la que se diseñó Detectame y se construyó su primera mitad. Léela entera antes de tocar nada. El diseño y el plan completos están en el repositorio. Esta skill dice qué se decidió y por qué, en qué punto está todo y qué falta.

## 1. Quién es el autor y cómo hablarle

- Es escritor y novelista en español de España. Es muy cuidadoso con la ortografía, usa mucha ironía y tiene un humor surrealista, en la línea de Groucho Marx, José Luis Cuerda o Berto Romero.
- Escríbele en un español directo y natural, que no suene a IA. Nada de entusiasmo de folleto, tríos de adjetivos, cierres con moraleja ni «cabe destacar». Una pizca de ironía es bienvenida.
- **No sabe nada de programación ni de jerga técnica** (API, MCP, repositorio, rama, terminal… le cuestan «horrores», en sus palabras). Pidió expresamente:
  1. que se le explique todo **muy mascado**: sin siglas, con comparaciones de la vida diaria y, si hace falta una palabra técnica, traducida en la misma frase;
  2. que **hagas tú todo lo que puedas hacer tú** (conectarte, descargar, configurar, subir a GitHub, buscar en su Drive…) en vez de pedirle pasos;
  3. que, cuando haya algo que solo pueda hacer él (crear una cuenta, poner una tarjeta, aprobar un permiso, pegar una clave), se lo des en pasos numerados muy cortos, uno por acción, diciéndole exactamente qué botón pulsar y qué verá.
- Prefiere decidir lo que afecta al resultado y que tú decidas lo técnico. Cuando haya una decisión suya, preséntale opciones concretas con tu recomendación.

## 2. Qué es Detectame

Una aplicación **local** para su portátil (ThinkPad con Windows) que dice si un texto en español está escrito con IA y, sobre todo, **explica el motivo de forma clara, exacta y comprobable**, con cifras comparadas con literatura humana real. Esa explicación es lo central del proyecto, la razón de que exista.

Tiene dos modos:
- **Corrector**, para sus propios textos. Subraya los fragmentos sospechosos, explica por qué y ofrece el humanizador.
- **Juez**, para textos ajenos. Da un veredicto con un informe de pruebas exportable a PDF y no ofrece humanizador.

Se sube **el libro entero de una vez**. Por dentro se trocea en bloques de 3.000 palabras como máximo, cortando en final de párrafo, y el resultado se recompone sobre el texto original.

## 3. Decisiones del autor (no las reabras)

1. **Las dos funciones**, corrector y juez.
2. **Aplicación local**, sin servidor en internet. Sus textos inéditos solo salen hacia Anthropic, y hacia Pangram si la usa.
3. **Repositorio aparte**: `totolilo1774-ctrl/detectame` (GitHub lo muestra como `DETECTAME`). Rama de trabajo `construccion` y solicitud de revisión en borrador #1 hacia `main`.
4. **Construcción por relevos**: un ayudante implementa cada tarea y otro la revisa (superpowers:subagent-driven-development).
5. **Alimentador con tres capas humanas**:
   - *clásicos* en dominio público;
   - *moderna*, solo libros **anteriores a 2022**;
   - *propia*, sus libros.

   Además hay una capa interna, `ia_control`, que necesita textos de **al menos tres IA distintas**.
6. **Cargar carpetas enteras** con subcarpetas, con una tabla de autor, título y año que él revisa antes de alimentar. Ojo: la fecha de un EPUB suele ser la de la edición digital, no la de la obra.
7. **Detector propio**: una regresión logística entrenada con la base, explicable. **Pangram pasa a ser una segunda opinión opcional.**
8. **Humanizador**: propone hasta 3 alternativas por fragmento y **el autor elige siempre**. Nunca aplica cambios por su cuenta.
9. **Instalador para Windows**: PyInstaller más Inno Setup, construido en GitHub Actions (`windows-latest`). Datos en `%APPDATA%\Detectame` y claves desde una pantalla de configuración.
10. Las skills que hagan falta se pueden instalar sin preguntar. Se buscaron y no había ninguna útil.

## 4. Principios técnicos que sostienen la «explicación exacta»

- **Las cifras las escribe el código, nunca la IA.** Las frases de `Evidencia.texto` (comparador) y `Prediccion.texto` (detector) se generan con plantillas. Si Claude mete en su explicación una cifra que no está en una evidencia, se borra.
- **Solo se cita lo que está de verdad en el texto.** Un rasgo solo entra en la explicación si su coeficiente empuja hacia IA **y** el rasgo aparece en el fragmento. Las métricas se nombran según el sentido del valor: «uniformidad» o «variedad», «pobreza» o «riqueza» de vocabulario.
- **El estilo del autor no cuenta como rasgo de IA.** La ironía, las enumeraciones absurdas y las frases cortas deliberadas no son indicios. Un giro solo es indicio si su frecuencia supera **3 veces** la de la base humana.
- **Una métrica es indicio** si su percentil humano es ≤ 5 o ≥ 95.
- **Base mínima**: 200.000 palabras humanas para comparar. Por debajo aparece el aviso «Base de referencia pequeña: las comparaciones aún no son fiables.»
- **La base no guarda el texto de los libros**, solo medidas y recuentos. Hay una copia de cada archivo en `biblioteca/` para poder recalcular.
- **El detector mide con honradez**: validación cruzada separando por libro y tasa de falsos positivos sobre sus libros a la vista. «Sin medir» nunca se convierte en 0 %. La cabecera va acotada entre «Menos del 1 %» y «Más del 99 % IA».
- **Español con normas de la RAE**: coma decimal, punto de millar a partir de cinco cifras («1234», «90.000»), comillas «», «menos del 0,1 %», redondeo hacia arriba en el 5. Usa siempre `detectame/formato.py` (`num`, `pct`).
- **Claude**: modelo `claude-opus-5-5` (configurable con `DETECTAME_MODELO`), `client.beta.messages.create` con `betas=["server-side-fallback-2026-07-01"]`, `fallbacks="default"`, salida estructurada en `output_config.format` y sin parámetro `thinking`. Comprueba siempre `stop_reason` antes de leer.
- **Pangram**: SDK `pangram-sdk==1.2.0`, `PangramText(api_key).predict(texto, model="default")`. Devuelve `fraction_ai`, `prediction_short` y `windows` con posiciones `start_index`/`end_index` sobre el texto que devuelve, que puede venir normalizado (de ahí la tarea 4).

## 5. Dónde está cada cosa

- Diseño: `docs/superpowers/specs/2026-11-28-detector-ia-design.md`. Apartados clave: 7.5 alimentador, 7.6 detector propio, 7.7 libros completos, 7.8 humanizador, 7.9 instalador.
- Plan: `docs/superpowers/plans/2026-11-28-detectame-plan.md`, con 18 tareas y notas de cambios al final.
- Registro de la construcción por relevos: `.superpowers/sdd/2026-11-28-detectame-plan/progress.md`. Está fuera de git, así que en una sesión nueva puede no existir. En ese caso manda `git log`.
- Código: `detectame/` (config, textos, metricas + rasgos.yaml, referencia, comparador, formato, detector, pangram_cliente), `scripts/` (prueba_espanol, generar_textos_ia) y `tests/`.
- Corpus privado: `corpus/humano/` guarda su novela *No quiero ir a trabajar* (PDF de 174 páginas, unas 41.300 palabras). **Nunca se sube a git ni se cita.**

## 6. Estado de la construcción (a 29-11-2026)

Orden acordado: 1, 2, 5, 6, 7, 15, 8, 16, 3, 4, 9, 19, 10, 11, 12, 13, **17**, 14 (solo manual), 18. Las tareas 15, 16, 17, 18 y 19 se añadieron después y llevan número alto solo para no renumerar el resto.

| Tarea | Qué | Estado |
|---|---|---|
| 1, 2, 5, 6, 7, 15, 8, 16 | Configuración, lectura (txt/md/docx/pdf/epub), métricas y rasgos, base de referencia, rasgos por párrafo, comparador, detector propio | ✅ |
| 3, 4 | Cliente de Pangram, prueba del español (solo falta la ejecución real con créditos) y recolocación de ventanas | ✅ |
| 9 | Lector Claude con citas y cifras verificadas y defensa contra órdenes incrustadas | ✅ |
| 19 | Comparador solo hacia el lado de la IA (≤ 1 %) y capa «traducida» fuera de la cifra principal | ✅ |
| 10, 11 | Veredicto y orquestación de libros enteros (capítulos, 4 bloques a la vez, Pangram parcial como segunda opinión) | ✅ |
| 12 | Página web: corrector, juez, alimentar, resumen del libro, modo demostración (`DETECTAME_FALSO=1`), solo acepta peticiones de la propia página | ✅ |
| 13 | Informe PDF del modo juez | ✅ |
| 17 | Humanizador (propone hasta 3, el autor elige; filtros de cifras, sentido y trampas; diccionario de `wordfreq`) | **construido** (commits ae2fc82 y ceb3fc3, 473 pruebas en verde). **Revisado: necesita arreglos** — la lista exacta está al final de `docs/superpowers/progreso.md` («Task 17: review 1»). Hazlos, pasa una revisión acotada y una prueba real con la API cuando el autor tenga clave |
| 14, 18 | Manual e instalador para Windows (PyInstaller + Inno Setup en GitHub Actions; el puerto debe coincidir con `DETECTAME_PUERTO`) | pendiente |
| Final | Revisión completa de la rama y fallos menores aplazados (lista en `docs/superpowers/progreso.md`) | pendiente |

Pruebas: 425 en verde al terminar la tarea 13.

**Base de prueba con libros reales:** el autor tiene en su Drive (carpeta «Libros») 7 novelas escritas en español (605.646 palabras) y 10 traducciones (1.443.455 palabras), que sirvieron para la prueba. No hay clásicos en su Drive. Esa base vivía en la máquina de la nube y se pierde; los archivos se pueden volver a bajar del Drive.

## 7. Pendiente del autor

- **Cuenta de Anthropic** (para las explicaciones de Claude): esperará a cobrar. Sin ella funciona el análisis rápido.
- **Complementos que no usa**: se le guió para desactivar en claude.ai los de biología, marketing, recursos humanos, etc., y las conexiones Canva, DocuSeal, Indeed, Make, Vercel, Windsor.ai y Higgsfield (ahorro de unos 97.000 trocitos de texto al empezar cada conversación). Confirmar si lo hizo.
- **Carta de presentación** para seguir en otra IA gratis: `docs/carta-de-presentacion.md`.
- **Créditos de API en Pangram.** La prueba de 1.000 palabras falló con «The connected API billing account needs more API credits». Los dos textos de esa prueba (un fragmento de su novela y uno de IA) se pueden repetir en cuanto haya saldo. El conector MCP de Pangram estaba conectado en la sesión.
- **Claves.** Rechazó el formulario de credenciales de este entorno, así que no se le vuelven a pedir: en su portátil irán en la pantalla de configuración. La prueba real del español (tarea 3, paso 5) queda para entonces.
- **Textos de IA para la capa de control**: unas 30.000 palabras de ChatGPT, Gemini y otras, guardadas a mano como `corpus/ia/<fuente>_NN.txt`. La parte de Claude la genera el script.
- **Clásicos y novela moderna** anterior a 2022 para alimentar la base.

## 8. Cómo retomar

1. Lee el registro (`progress.md`) si existe y `git log --oneline` en la rama `construccion`.
2. Sigue el orden de ejecución por relevos: un ayudante implementa con el *brief* de la tarea, otro revisa y, si hay hallazgos importantes, entra en el bucle de correcciones. Registra cada paso.
3. Después de cada tarea, `git push origin construccion`. La solicitud de revisión #1 ya existe, así que no abras otra.
   El registro detallado de la construcción por relevos (decisiones, fallos menores aplazados) está en `docs/superpowers/progreso.md`.
4. Cuando el autor cambie una decisión, actualiza el diseño y el plan antes de construir, y díselo en dos líneas.
5. Al terminar todas las tareas, haz la revisión final de toda la rama y repasa los fallos menores aplazados.
