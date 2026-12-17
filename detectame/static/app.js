/* Detectame — ventana principal. Sin dependencias externas.
 * Las piezas que comparte con la ventana de resultados (el, api, veredicto, fragmento, humanizador…) están en comun.js.
 * El texto del autor nunca pasa por innerHTML: todo se construye con nodos y textContent.
 * Las cifras llegan ya redactadas del servidor (detectame/vista.py); aquí no se formatea ningún número. */
"use strict";

function guardar(clave, valor) {
  try { valor === null ? localStorage.removeItem(clave) : localStorage.setItem(clave, valor); } catch (_) { /* sin almacenamiento */ }
}
function leer(clave) {
  try { return localStorage.getItem(clave); } catch (_) { return null; }
}

// --- Estado ------------------------------------------------------------------------------

const S = {
  vista: "corrector",
  servidor: { demo: false, claude: true, pangram: false, detector: false },
  informes: { corrector: null, juez: null },
  archivoDocx: { corrector: null, juez: null }, // último .docx subido en cada modo, para exportar con comentarios
  sesionActiva: { corrector: null, juez: null }, // resumen de la sesión local guardada (id, versiones…)
  cambiosAplicados: [], // [{original, nuevo}] aplicados en Corrector, para exportar Control de cambios en Word
  estiloAutorCache: { texto: null, datos: null }, // caché local del informe de estilo del autor
  subJuez: "uno", // "uno" | "lote" en la entrada de Juez
  tabLateral: "pasaje", // "pasaje" | "estilo" en el panel derecho del Corrector
  tareas: { corrector: null, juez: null },
  sondeos: { corrector: null, juez: null },
  sondeoRecalculo: null,
  recalculandoAqui: false, // esta ventana ha pedido «Recalcular» y espera la respuesta
  capitulo: 0,
  seleccion: null, // {tipo: "m"|"g", id}
  sospechosos: [],
  puntero: -1,
  ediciones: { corrector: {}, juez: {} }, // capítulo → texto tal como lo ha dejado el autor
  sucio: false, // el capítulo pintado tiene cambios aún sin guardar en `ediciones`
  pintado: null, // {modo, capitulo} que hay ahora mismo en #texto
  pendiente: null, // {texto, nivel} a la espera de confirmar
  pilaDeshacer: [], // instantáneas previas al aplicar alternativas en modo corrector (como mucho MAXIMO_DESHACER)
  aplicando: false, // evita races si se pulsa varias veces Aplicar
  avisoFragmento: null, // aviso para el panel del fragmento cuando no hay nada elegido
  anunciado: { corrector: -1, juez: -1 }, // último bloque anunciado del análisis en curso
  animarAguja: false, // la aguja del tipómetro se desliza una vez, al terminar un análisis
  libros: null, // cuántos libros hay en la biblioteca (para la bienvenida); null hasta saberlo
};

// Cuentas puras compartidas con las pruebas de Node (nucleo.js).
const { solapa, parrafos, trocear, capituloDePosicion, MAXIMO_DESHACER } = Nucleo;

const clave_tarea = (modo) => `detectame.tarea.${modo}`;
const informe = () => S.informes[S.vista];

// --- Secciones (barra lateral) -----------------------------------------------------------

const TITULOS_ANALISIS = {
  corrector: ["Corrector", "Tu mesa de edición: pule tu texto, localiza tus muletillas y revisa las frases que suenan mecánicas."],
  juez: ["Juez", "Mesa de dictamen en solo lectura: evalúa un manuscrito o criba una carpeta entera de concurso y exporta el acta."],
};

function mostrarVista(vista, recordar = true) {
  capturarEdicion();
  S.vista = vista;
  for (const b of document.querySelectorAll(".pestanas button")) {
    const elegida = b.dataset.vista === vista;
    b.setAttribute("aria-selected", String(elegida));
    b.tabIndex = elegida ? 0 : -1; // una sola parada de Tab en la fila de pestañas; las flechas mueven
  }
  const esAnalisis = vista === "corrector" || vista === "juez";
  if (esAnalisis) {
    $("#vista-analisis").setAttribute("aria-labelledby", `tab-${vista}`);
    $("#vista-analisis").classList.toggle("modo-juez", vista === "juez");
    $("#titulo-analisis").textContent = TITULOS_ANALISIS[vista][0];
    $("#subtitulo-analisis").textContent = TITULOS_ANALISIS[vista][1];
  }
  $("#vista-portada").hidden = vista !== "portada";
  $("#vista-analisis").hidden = !esAnalisis;
  $("#vista-rasgos").hidden = vista !== "rasgos";
  $("#vista-alimentar").hidden = vista !== "alimentar";
  $("#vista-configuracion").hidden = vista !== "configuracion";
  $("#aviso-uso-juez").hidden = vista !== "juez";
  if (recordar && vista !== "portada") guardar("detectame.vista", vista);
  if (esAnalisis) R.vista = vista;
  if (vista === "portada") return;
  if (vista === "alimentar") { cargarLibros(); if (!S.sondeoRecalculo) seguirRecalculo(); }
  else if (vista === "configuracion") cargarConfiguracion();
  else if (vista === "rasgos") cargarAnexoRasgos();
  else pintarAnalisis();
}

function pintarAnalisis() {
  const enCurso = S.tareas[S.vista] && !S.informes[S.vista];
  const hayResultado = Boolean(informe());
  const esJuez = S.vista === "juez";
  const mostrarEntrada = !enCurso && !hayResultado;
  const selJuez = $("#selector-juez");
  if (selJuez) {
    selJuez.hidden = !(esJuez && mostrarEntrada);
    $("#tab-juez-uno").setAttribute("aria-selected", String(S.subJuez === "uno"));
    $("#tab-juez-lote").setAttribute("aria-selected", String(S.subJuez === "lote"));
  }
  $("#entrada").hidden = !(mostrarEntrada && (!esJuez || S.subJuez === "uno"));
  $("#panel-lote-juez").hidden = !(esJuez && mostrarEntrada && S.subJuez === "lote");
  $("#boton-analizar").textContent = esJuez ? "Emitir dictamen" : "Revisar mi texto";
  $("#bienvenida").hidden = !(S.vista === "corrector" && mostrarEntrada && verBienvenida());
  $("#progreso").hidden = !enCurso;
  $("#resultado").hidden = !hayResultado;
  $("#confirmar").hidden = true;
  if (hayResultado) pintarResultado();
  else {
    if (!$("#entrada").hidden) cargarSesiones(S.vista);
    publicarEstado();
  }
}

// --- Entrada, presupuesto y lanzamiento --------------------------------------------------

const nivelElegido = () => document.querySelector('input[name="nivel"]:checked').value;
let esperaPresupuesto = null;

function pedirPresupuesto() {
  clearTimeout(esperaPresupuesto);
  esperaPresupuesto = setTimeout(async () => {
    const texto = $("#texto-entrada").value;
    if (!texto.trim()) { $("#presupuesto").textContent = ""; return; }
    try {
      const p = await api("/api/presupuesto", json({ texto, nivel: nivelElegido() }));
      $("#presupuesto").textContent = p.resumen;
    } catch (_) { $("#presupuesto").textContent = ""; }
  }, 350);
}

async function subirArchivo(archivo) {
  const error = $("#error-entrada");
  error.hidden = true;
  const datos = new FormData();
  datos.append("archivo", archivo, archivo.name);
  $("#nombre-archivo").textContent = `Leyendo ${archivo.name}…`;
  try {
    const r = await api("/api/leer", { method: "POST", body: datos });
    $("#texto-entrada").value = r.texto;
    $("#nombre-archivo").textContent = archivo.name;
    S.archivoDocx[S.vista] = archivo.name.toLowerCase().endsWith(".docx") ? archivo : null;
    pedirPresupuesto();
  } catch (e) {
    $("#nombre-archivo").textContent = "";
    mostrarError(e.message);
  }
}

function mostrarError(mensaje) {
  const error = $("#error-entrada");
  error.textContent = mensaje;
  error.hidden = false;
  if (informe()) {
    // Reanalizar ha fallado: se vuelve a la entrada con el texto, para corregirlo.
    $("#texto-entrada").value = componerTexto();
    S.informes[S.vista] = null;
    S.ediciones[S.vista] = {};
    pintarAnalisis();
  }
  const campo = $("#texto-entrada");
  marcarCampo(campo, "error-entrada", true);
  if (visible(campo)) campo.focus();
}

function limpiarError() {
  $("#error-entrada").hidden = true;
  marcarCampo($("#texto-entrada"), "error-entrada", false);
}

/** La confirmación del coste va donde está el autor: en la entrada o, al reanalizar, bajo la barra de
 * los resultados (la entrada está oculta y dentro de ella no se vería). */
function colocarConfirmacion() {
  const caja = $("#confirmar");
  if (visible($("#entrada"))) {
    const fila = $("#boton-analizar").closest(".fila-controles");
    if (caja.nextElementSibling !== fila) fila.before(caja);
  } else {
    const barra = $("#resultado .barra-herramientas");
    if (caja.previousElementSibling !== barra) barra.after(caja);
  }
}

async function prepararAnalisis(texto, nivel) {
  limpiarError();
  if (nivel === "rapido") return lanzar(texto, nivel);
  try {
    const p = await api("/api/presupuesto", json({ texto, nivel }));
    S.pendiente = { texto, nivel };
    $("#confirmar-texto").textContent = `Análisis completo: ${p.resumen}. ${p.aviso}`;
    colocarConfirmacion();
    $("#confirmar").hidden = false;
    $("#boton-confirmar").focus();
  } catch (e) { mostrarError(e.message); }
}

/** En el navegador la ventana de resultados no se abre sola (la bloquearía el filtro de emergentes). */
function invitarAResultados(mostrar) {
  $("#aviso-resultados").hidden = !mostrar;
  if (mostrar) anunciar("Pulsa «Ver resultados» para abrir el veredicto y la lista de fragmentos en otra ventana.");
}

async function lanzar(texto, nivel) {
  const modo = S.vista;
  $("#confirmar").hidden = true;
  invitarAResultados(false);
  bienvenidaPedida = false;
  try {
    const r = await api("/api/analizar", json({ texto, modo, nivel }));
    S.tareas[modo] = r.tarea;
    S.informes[modo] = null;
    S.ediciones[modo] = {};
    if (modo === "corrector") S.pilaDeshacer = [];
    if (S.pintado && S.pintado.modo === modo) S.sucio = false;
    guardar(clave_tarea(modo), r.tarea);
    $("#texto-entrada").value = texto;
    S.anunciado[modo] = -1;
    pintarAnalisis();
    $("#progreso-texto").textContent = "Preparando el análisis…";
    $("#progreso-barra").value = 0;
    // El botón pulsado se acaba de ocultar con la entrada: el foco pasa al progreso.
    $("#progreso").focus();
    anunciar("Análisis en marcha.");
    sondear(modo, true);
  } catch (e) { mostrarError(e.message); }
}

/** `recienLanzado`: el análisis lo acaba de pedir el autor. Al retomar uno guardado al abrir el programa,
 * los resultados no saltan solos en otra ventana: están a mano con «Ver resultados». */
function sondear(modo, recienLanzado = false) {
  clearInterval(S.sondeos[modo]);
  const paso = async () => {
    const id = S.tareas[modo];
    if (!id) return clearInterval(S.sondeos[modo]);
    let t;
    try { t = await api(`/api/tareas/${id}`); } catch (e) {
      clearInterval(S.sondeos[modo]);
      S.tareas[modo] = null;
      guardar(clave_tarea(modo), null);
      if (S.vista === modo) { pintarAnalisis(); if (e.estado !== 404) mostrarError(e.message); }
      return;
    }
    if (t.estado === "en_curso") {
      if (S.vista === modo) {
        ponerTexto($("#progreso-texto"), t.hecho
          ? `Analizando: bloque ${t.hecho} de ${t.total}. Puedes cerrar la pestaña; el análisis sigue y se recupera al volver.`
          : `Analizando ${t.total === 1 ? "1 bloque" : `${t.total} bloques`}…`);
        $("#progreso-barra").max = t.total || 1;
        $("#progreso-barra").value = t.hecho;
        if (Nucleo.avanceQueAnunciar(S.anunciado[modo], t.hecho, t.total)) {
          S.anunciado[modo] = t.hecho;
          anunciar(`Analizando: bloque ${t.hecho} de ${t.total}.`);
        }
      }
      return;
    }
    clearInterval(S.sondeos[modo]);
    if (t.estado === "hecho") {
      // El servidor cuenta en puntos de código y la página en UTF-16 (ver nucleo.js).
      S.informes[modo] = Nucleo.informeAUtf16(t.informe);
      guardarSesionActual(modo, S.informes[modo]);
      if (S.vista === modo) {
        S.capitulo = 0; S.seleccion = null; S.puntero = -1; S.avisoFragmento = null;
        S.animarAguja = true;
        const habiaFoco = recienLanzado || document.activeElement === $("#progreso");
        pintarAnalisis();
        anunciar(Nucleo.anuncioTerminado(t.informe, S.sospechosos.length));
        if (habiaFoco) $("#titulo-resultado").focus();
        // Los resultados salen en su propia ventana. Solo se abre sola en la ventana propia; en el navegador se
        // invita a pulsar «Ver resultados» y, si ya está abierta, le basta el aviso del canal.
        const accion = Nucleo.trasTerminar({ recienLanzado, ventanaPropia: enVentanaPropia(), abierta: R.abierta });
        if (accion === "abrir") abrirResultados();
        else if (accion === "invitar") invitarAResultados(true);
      }
    } else {
      S.tareas[modo] = null;
      guardar(clave_tarea(modo), null);
      if (S.vista === modo) { pintarAnalisis(); mostrarError(t.error); }
    }
  };
  paso();
  S.sondeos[modo] = setInterval(paso, 700);
}

// --- Resultado ---------------------------------------------------------------------------

function pintarResultado() {
  const inf = informe();
  const juez = S.vista === "juez";
  if (S.capitulo >= inf.capitulos.length) S.capitulo = 0;
  $("#hueco-pdf").hidden = !juez;
  const botonDocx = $("#boton-docx");
  botonDocx.hidden = !S.archivoDocx[S.vista];
  if (!juez && S.cambiosAplicados.length > 0) {
    botonDocx.textContent = `Word con cambios y comentarios (${S.cambiosAplicados.length})`;
  } else {
    botonDocx.textContent = "Word con comentarios";
  }
  pintarBarraVersiones();
  $("#veredicto").hidden = !juez;
  $("#resumen-corrector").hidden = juez;
  if (!juez) pintarResumenCorrector(inf, S.estiloAutorCache.texto === inf.texto ? S.estiloAutorCache.datos : null);
  const tabsLat = $("#tabs-lateral");
  if (tabsLat) {
    tabsLat.hidden = juez;
    $("#tab-lat-pasaje").setAttribute("aria-selected", String(S.tabLateral === "pasaje"));
    $("#tab-lat-estilo").setAttribute("aria-selected", String(S.tabLateral === "estilo"));
  }
  $("#fragmento").hidden = !juez && S.tabLateral === "estilo";
  $("#panel-estilo-autor").hidden = juez || S.tabLateral !== "estilo";
  if (!juez) cargarEstiloAutor(inf);
  $("#error-pdf").hidden = true;
  $("#error-pdf").textContent = "";
  const botonDeshacer = $("#boton-deshacer");
  botonDeshacer.hidden = juez;
  botonDeshacer.disabled = S.pilaDeshacer.length === 0;
  $("#editado").hidden = !hayEdiciones();
  pintarResumen(inf);
  vaciar($("#veredicto-cuerpo"), nodosVeredicto(inf, S.vista, S.animarAguja));
  S.animarAguja = false;
  const nivel = Nucleo.nivelDe(inf.veredicto);
  $("#veredicto").classList.toggle("alto", nivel === "alto");
  pintarIndice(inf);
  S.sospechosos = listaSospechosos(inf);
  pintarCapitulo(S.capitulo);
  pintarPruebas(inf, juez);
  pintarSueltas(inf);
  pintarFallidos(inf);
  if (S.seleccion) seleccionar(S.seleccion.tipo, S.seleccion.id, false, true);
  else pintarSinSeleccion(inf);
  actualizarNavegacion();
  publicarEstado();
}

function pintarSinSeleccion(inf) {
  vaciar($("#fragmento-cuerpo"), S.avisoFragmento
    ? el("p", { class: "aviso" }, S.avisoFragmento)
    : el("p", { class: "tenue" }, textoSinSeleccion(inf, S.sospechosos.length > 0)));
}

function irACapitulo(i) {
  S.capitulo = i;
  pintarCapitulo(i);
  window.scrollTo({ top: 0 });
  publicarSeleccion();
}

function pintarResumen(inf) {
  const caja = $("#resumen-libro");
  const partes = nodosResumen(inf, irACapitulo);
  caja.hidden = !partes;
  if (partes) vaciar(caja, partes);
}

function pintarIndice(inf) {
  const varios = inf.capitulos.length > 1;
  $("#indice").hidden = !varios;
  if (!varios) return;
  vaciar($("#lista-capitulos"), inf.capitulos.map((c, i) =>
    el("li", {}, el("button", {
      type: "button", class: c.intensidad ? `cap-i${c.intensidad}` : null,
      "aria-current": i === S.capitulo ? "true" : null,
      onclick: () => irACapitulo(i),
    }, el("span", {}, c.titulo), el("span", { class: "pct" }, c.porcentaje_texto)))));
}

function pintarIndiceActual() {
  document.querySelectorAll("#lista-capitulos button").forEach((b, i) => {
    if (i === S.capitulo) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
  });
}

function pintarCapitulo(i) {
  capturarEdicion(); // nunca se repinta encima de lo que el autor acaba de escribir
  const inf = informe();
  const cap = inf.capitulos[i];
  const a = cap.tramo.inicio, b = cap.tramo.fin;
  S.capitulo = i;
  S.pintado = { modo: S.vista, capitulo: i };
  const editado = S.ediciones[S.vista][i];
  const cabecera = $("#cabecera-capitulo");
  const titulo = inf.capitulos.length > 1 ? `${cap.titulo} · ${i + 1} de ${inf.capitulos.length}` : "";
  vaciar(cabecera, [titulo, editado !== undefined ? "Editado: las marcas vuelven al reanalizar." : ""].filter(Boolean).join(" · "));
  if (editado !== undefined) {
    vaciar($("#texto"), parrafos(editado, 0, editado.length).map(([pa, pb]) =>
      el("div", { class: "parrafo" }, el("p", { class: "cuerpo" }, editado.slice(pa, pb)))));
    prepararContenedor();
    pintarIndiceActual();
    return;
  }
  const marcas = inf.marcas.filter((m) => solapa(a, b, m.inicio, m.fin));
  const grupos = inf.grupos.filter((g) => solapa(a, b, g.inicio, g.fin));
  const conMargen = new Set();
  const nodos = parrafos(inf.texto, a, b).map(([pa, pb], n) => {
    const grupo = grupos.find((g) => g.inicio <= pa && pa < g.fin) || grupos.find((g) => solapa(pa, pb, g.inicio, g.fin));
    const clase = grupo && grupo.intensidad >= 2 ? ` g${grupo.intensidad}` : "";
    const div = el("div", { class: `parrafo${clase}`, dataset: { inicio: String(pa) } });
    if (grupo && !conMargen.has(grupo.id)) {
      conMargen.add(grupo.id);
      div.append(el("button", {
        type: "button", class: `margen${clase}`, contenteditable: "false", dataset: { grupo: grupo.id },
        "aria-label": `Detector propio: ${grupo.porcentaje_texto} de IA en este grupo de párrafos`,
        title: "Detector propio: probabilidad de IA de este grupo de párrafos",
      }, grupo.porcentaje_texto));
    }
    div.append(el("p", { class: "cuerpo" }, segmentos(inf.texto, pa, pb, marcas)));
    return div;
  });
  vaciar($("#texto"), nodos);
  prepararContenedor();
  pintarIndiceActual();
  if (S.seleccion) marcarActiva();
}

function prepararContenedor() {
  const contenedor = $("#texto");
  contenedor.setAttribute("contenteditable", S.vista === "corrector" ? "true" : "false");
  contenedor.setAttribute("aria-label", S.vista === "corrector" ? "Texto analizado (editable)" : "Texto analizado");
}

/** Texto del párrafo [a, b) con sus subrayados. Cada subrayado dice en su nombre accesible la
 * intensidad y el motivo (con aria-label: nada se añade al texto, que se vuelve a leer al editar). */
function segmentos(texto, a, b, marcas) {
  // Donde se pisan, manda el hallazgo sobre la cifra suelta; entre iguales, el más concreto.
  return trocear(texto, a, b, marcas).map(({ texto: trozo, marca: m }) => (!m ? trozo : el("mark", {
    class: `m i${m.intensidad} ${m.estilo}`, dataset: { marca: m.id }, tabindex: "0", role: "button",
    "aria-label": Nucleo.nombreSubrayado(m, trozo),
    title: m.solo_claude ? "Solo Claude" : m.tipo === "evidencia" ? "Cifras fuera de lo normal" : null,
  }, trozo)));
}

/** Tras elegir un fragmento: el foco va a la explicación si se ve aquí; si está en la otra ventana, se dice. */
function avisarFragmento(enfocar) {
  if (R.abierta) { anunciar("La explicación está en la ventana Resultados (Alt+Tab para ir a ella)."); return; }
  const caja = $("#fragmento");
  const n = S.sospechosos.length;
  anunciar(S.puntero >= 0 ? `Explicación del fragmento ${S.puntero + 1} de ${n}.` : "Explicación del fragmento actualizada.");
  if (enfocar && visible(caja)) caja.focus({ preventScroll: true });
}

/** `conservarAviso`: al repintar tras aplicar un cambio, el aviso del servidor (p. ej. «Claude no ha podido
 * releer el tramo…») se queda encima de la explicación; al elegir otro fragmento, se quita. */
function seleccionar(tipo, id, desplazar = true, conservarAviso = false) {
  const inf = informe();
  const obj = tipo === "m" ? inf.marcas[id] : inf.grupos[id];
  if (!obj) return;
  S.seleccion = { tipo, id };
  if (!conservarAviso) S.avisoFragmento = null;
  S.puntero = S.sospechosos.findIndex((s) => s.tipo === tipo && s.id === id);
  if (obj.capitulo !== S.capitulo) pintarCapitulo(obj.capitulo);
  marcarActiva();
  pintarFragmento(inf, tipo, obj);
  actualizarNavegacion();
  publicarSeleccion();
  if (desplazar) {
    const objetivo = tipo === "m" ? document.querySelector(`mark[data-marca="${id}"]`) : document.querySelector(`.margen[data-grupo="${id}"]`);
    if (objetivo) objetivo.scrollIntoView({ block: "center", behavior: desplazamiento() });
  }
}

function marcarActiva() {
  document.querySelectorAll("mark.activa").forEach((n) => n.classList.remove("activa"));
  document.querySelectorAll('.margen[aria-current="true"]').forEach((n) => n.removeAttribute("aria-current"));
  if (!S.seleccion) return;
  if (S.seleccion.tipo === "m") document.querySelectorAll(`mark[data-marca="${S.seleccion.id}"]`).forEach((n) => n.classList.add("activa"));
  else document.querySelectorAll(`.margen[data-grupo="${S.seleccion.id}"]`).forEach((n) => n.setAttribute("aria-current", "true"));
}

/** Lo que el humanizador hace en esta ventana; la de resultados lo pide por el canal (ver «Ventana de resultados»). */
const accionesHumanizador = () => ({
  claude: Boolean(S.servidor.claude),
  sinConexion: Boolean(S.servidor.sin_conexion),
  texto: informe() ? informe().texto : "",
  pedir: pedirAlternativas,
  aplicar: aplicarAlternativa,
});

function pintarFragmento(inf, tipo, obj) {
  vaciar($("#fragmento-cuerpo"), S.avisoFragmento ? el("p", { class: "aviso" }, S.avisoFragmento) : null,
    nodosFragmento(inf, tipo, obj, S.vista, (o) => crearBloqueHumanizador(o, accionesHumanizador())));
}

/** Lleva el texto al párrafo donde cae `pos` (p. ej. una parte que no se pudo leer) y le da el foco. */
function irAPosicion(pos) {
  const inf = informe();
  if (!inf) return;
  const cap = capituloDePosicion(inf, pos);
  if (cap !== S.capitulo || !S.pintado || S.pintado.capitulo !== cap) irACapitulo(cap);
  const divs = [...document.querySelectorAll("#texto .parrafo")];
  if (!divs.length) return;
  const inicios = divs.map((d) => Number(d.dataset.inicio || 0));
  const destino = divs[Nucleo.parrafoDePosicion(inicios, pos)];
  destino.setAttribute("tabindex", "-1");
  destino.addEventListener("blur", () => destino.removeAttribute("tabindex"), { once: true });
  destino.focus({ preventScroll: true });
  destino.scrollIntoView({ block: "center", behavior: desplazamiento() });
}

function pintarFallidos(inf) {
  const partes = nodosFallidos(inf, irAPosicion);
  $("#fallidos").hidden = !partes.length;
  vaciar($("#fallidos"), partes);
}

/** ¿Tiene el capítulo `i` cambios a mano (guardados o aún en pantalla)? */
function capituloEditado(i) {
  capturarEdicion();
  return S.ediciones.corrector[i] !== undefined;
}

/** Pide alternativas para el fragmento. Devuelve null si mientras tanto ha cambiado el análisis. */
async function pedirAlternativas(obj) {
  if (S.aplicando) return null;
  const inf = informe();
  if (!inf) return null;
  if (capituloEditado(capituloDePosicion(inf, obj.inicio))) {
    throw avisoError("Has editado este capítulo a mano: pulsa «Reanalizar» antes de pedir alternativas.");
  }
  const mapa = Nucleo.mapaPosiciones(inf.texto); // el servidor cuenta en puntos de código
  const res = await api("/api/humanizar", json({ texto: inf.texto, inicio: mapa.aCodigo(obj.inicio), fin: mapa.aCodigo(obj.fin), modo: "corrector" }));
  return informe() === inf ? res : null;
}

/** Pide al servidor los porcentajes de los capítulos y del libro tras un cambio (cuenta las palabras y
 * decide la categoría con las mismas reglas que el análisis). Devuelve un aviso si no ha podido. */
async function recomponerCifras(inf) {
  try {
    const { aCodigo } = Nucleo.mapaPosiciones(inf.texto);
    const r = await api("/api/recomponer", json({
      texto: inf.texto,
      capitulos: inf.capitulos.map((c) => ({ inicio: aCodigo(c.tramo.inicio), fin: aCodigo(c.tramo.fin), titulo: c.titulo || "" })),
      grupos: inf.grupos.map((g) => ({ inicio: aCodigo(g.inicio), fin: aCodigo(g.fin), probabilidad: g.probabilidad })),
      veredicto: inf.veredicto || null,
    }));
    r.capitulos.forEach((c, i) => { if (inf.capitulos[i]) Object.assign(inf.capitulos[i], c); });
    if (r.veredicto && inf.veredicto) Object.assign(inf.veredicto, r.veredicto);
    if (inf.resumen_libro && r.resumen_libro) {
      if (r.resumen_libro.veredicto_texto) inf.resumen_libro.veredicto_texto = r.resumen_libro.veredicto_texto;
      inf.resumen_libro.capitulos_sospechosos = r.resumen_libro.capitulos_sospechosos;
    }
    return null;
  } catch (e) {
    return `No se han podido rehacer los porcentajes: ${e.message}`;
  }
}

/** Sustituye [inicio, fin) por `textoNuevo` y reanaliza ese tramo. El aviso de «editado a mano» llega como error. */
async function aplicarAlternativa(inicio, fin, textoNuevo) {
  if (S.aplicando) return;
  const inf = informe();
  if (!inf) return;
  const capitulo = capituloDePosicion(inf, inicio);
  if (capituloEditado(capitulo)) throw avisoError("Has editado este capítulo a mano: pulsa «Reanalizar» antes de aplicar alternativas.");

  S.aplicando = true;
  let avisoFinal = null;
  try {
    // Instantánea previa (incluye ediciones de otros capítulos). La pila guarda como mucho MAXIMO_DESHACER pasos.
    const textoOriginalTramo = inf.texto.slice(inicio, fin);
    S.pilaDeshacer = Nucleo.apilarDeshacer(S.pilaDeshacer, {
      informe: JSON.parse(JSON.stringify(inf)),
      ediciones: { ...S.ediciones.corrector },
      cambiosAplicados: [...S.cambiosAplicados],
      capitulo: S.capitulo,
      capituloCambiado: capitulo,
      seleccion: S.seleccion ? { ...S.seleccion } : null,
    }, MAXIMO_DESHACER);
    S.cambiosAplicados.push({ original: textoOriginalTramo, nuevo: textoNuevo });

    // Quita lo que pisaba el bloque, cambia el texto y desplaza lo de después (nucleo.js).
    const corte = Nucleo.sustituirTramo(inf, inicio, fin, textoNuevo);
    informeCambiado(inf); // las posiciones ya no valen para la ventana de resultados

    try {
      const bloqueTexto = inf.texto.slice(corte.bloqueIni, corte.bloqueFinDespues);
      const re = await api("/api/reanalizar_bloque", json({
        texto: bloqueTexto,
        modo: "corrector",
        nivel: inf.nivel,
        // Si Claude no puede releer el tramo, el servidor conserva los hallazgos de antes que sigan en él.
        hallazgos_previos: corte.previos,
      }));
      if (informe() !== inf) return;
      // Con `claude_fallo`, las marcas que vuelven son las conservadas: se usan igual y se enseña su aviso.
      Nucleo.convertirPosiciones(re, Nucleo.mapaPosiciones(bloqueTexto).aUtf16);
      Nucleo.fusionarBloque(inf, corte.bloqueIni, re);
      const avisoCifras = await recomponerCifras(inf);
      if (informe() !== inf) return;
      informeCambiado(inf);
      const grupoActual = inf.grupos.find((g) => solapa(g.inicio, g.fin, inicio, inicio + textoNuevo.length));
      S.seleccion = grupoActual ? { tipo: "g", id: grupoActual.id } : null;
      S.avisoFragmento = [re.aviso, avisoCifras].filter(Boolean).join(" ") || null;
      avisoFinal = re.claude_fallo ? `Cambio aplicado. ${re.aviso || "Claude no ha podido releer el tramo."}` : "Cambio aplicado y tramo reanalizado.";
    } catch (e) {
      if (informe() !== inf) return;
      S.seleccion = null;
      const avisoCifras = await recomponerCifras(inf); // el tramo cambiado ya no tiene cifras propias
      if (informe() !== inf) return;
      informeCambiado(inf);
      S.avisoFragmento = [`Cambio aplicado, pero no se pudo reanalizar el tramo: ${e.message}`, avisoCifras].filter(Boolean).join(" ");
      avisoFinal = "Cambio aplicado, pero no se pudo reanalizar el tramo.";
    }
    pintarResultado();
    anunciar(avisoFinal);
    // El botón «Aplicar» ya no existe: el foco pasa a la explicación (o se queda en la otra ventana).
    if (!R.abierta && !visible(document.activeElement)) $("#fragmento").focus({ preventScroll: true });
  } finally {
    S.aplicando = false;
  }
}

function deshacerCambio() {
  if (S.aplicando || !S.pilaDeshacer.length || S.vista !== "corrector") return;
  capturarEdicion(); // lo escrito a mano después del cambio no se pierde
  const previo = S.pilaDeshacer[S.pilaDeshacer.length - 1];
  const r = Nucleo.edicionesTrasDeshacer(previo, S.ediciones.corrector);
  if (r.aviso) {
    S.avisoFragmento = r.aviso;
    if (!S.seleccion) pintarSinSeleccion(informe());
    anunciar(r.aviso);
    return;
  }
  S.pilaDeshacer.pop();
  S.informes.corrector = previo.informe;
  S.ediciones.corrector = r.ediciones;
  S.cambiosAplicados = previo.cambiosAplicados ? [...previo.cambiosAplicados] : [];
  S.capitulo = previo.capitulo;
  S.seleccion = previo.seleccion;
  S.sucio = false;
  pintarResultado();
  anunciar(S.pilaDeshacer.length ? "Cambio deshecho." : "Cambio deshecho. No quedan más cambios que deshacer.");
  if ($("#boton-deshacer").disabled) $("#titulo-resultado").focus();
}

/** Anterior y Siguiente no se desactivan con `disabled` (el foco se perdería al llegar al final):
 * llevan aria-disabled y `mover` no hace nada más allá de los extremos. */
function actualizarNavegacion() {
  const n = S.sospechosos.length;
  $("#boton-anterior").setAttribute("aria-disabled", String(n === 0 || S.puntero === 0));
  $("#boton-siguiente").setAttribute("aria-disabled", String(n === 0 || S.puntero >= n - 1));
}

function mover(paso) {
  const n = S.sospechosos.length;
  if (!n) return;
  if ((paso > 0 && S.puntero >= n - 1) || (paso < 0 && S.puntero === 0)) {
    anunciar(paso > 0 ? "No hay más fragmentos señalados después de este." : "Este es el primer fragmento señalado.");
    return;
  }
  let destino;
  if (S.puntero < 0) {
    // Sin selección: el primero del capítulo a la vista (o el siguiente a él).
    destino = S.sospechosos.findIndex((s) => s.capitulo >= S.capitulo);
    if (destino < 0) destino = n - 1;
    if (paso < 0) destino = Math.max(0, destino - 1);
  } else {
    destino = Math.min(n - 1, Math.max(0, S.puntero + paso));
  }
  const s = S.sospechosos[destino];
  seleccionar(s.tipo, s.id);
  avisarFragmento(true);
}

function pintarPruebas(inf, juez) {
  const caja = $("#pruebas");
  caja.hidden = !juez;
  if (juez) vaciar(caja, nodosPruebas(inf, seleccionar));
}

function pintarSueltas(inf) {
  const sueltas = inf.marcas.filter((m) => m.tipo === "evidencia");
  $("#cifras-sueltas").hidden = !sueltas.length;
  vaciar($("#lista-sueltas"), sueltas.map((m) => el("li", {},
    el("button", { type: "button", class: "enlace", onclick: () => seleccionar("m", m.id) }, `«${cita(inf.texto, m.inicio, m.fin, 90)}»`),
    m.evidencias_texto.map((t) => el("p", { class: "cifra-linea" }, t)))));
}

const hayEdiciones = () => S.sucio || Object.keys(S.ediciones[S.vista] || {}).length > 0;

/** Guarda en `ediciones` lo que el autor ha cambiado en el capítulo pintado, antes de repintar. */
function capturarEdicion() {
  if (!S.sucio || !S.pintado) return;
  S.ediciones[S.pintado.modo][S.pintado.capitulo] = leerPintado();
  S.sucio = false;
}

/** Texto completo con todos los capítulos editados tal como los ha dejado el autor. */
function componerTexto() {
  const inf = informe();
  if (!inf) return $("#texto-entrada").value;
  capturarEdicion();
  return Nucleo.componerTexto(inf.texto, inf.capitulos, S.ediciones[S.vista]);
}

/** El capítulo tal como está en pantalla, sin los botones del margen. Si el texto no se ve
 * (innerText de algo oculto pierde los saltos de párrafo), se lee recorriendo los nodos. */
function leerPintado() {
  const contenedor = $("#texto");
  if (!visible(contenedor)) return Nucleo.textoDeNodos(contenedor);
  const margenes = [...contenedor.querySelectorAll(".margen")];
  margenes.forEach((m) => { m.hidden = true; });
  try {
    return Nucleo.normalizarPintado(contenedor.innerText);
  } finally {
    margenes.forEach((m) => { m.hidden = false; });
  }
}

function textoNuevo() {
  const inf = informe();
  if (inf) $("#texto-entrada").value = componerTexto();
  S.informes[S.vista] = null;
  S.tareas[S.vista] = null;
  S.seleccion = null;
  S.avisoFragmento = null;
  S.ediciones[S.vista] = {};
  S.sesionActiva[S.vista] = null;
  if (S.vista === "corrector") { S.pilaDeshacer = []; S.cambiosAplicados = []; S.estiloAutorCache = { texto: null, datos: null }; }
  S.sucio = false;
  guardar(clave_tarea(S.vista), null);
  pintarAnalisis();
  pedirPresupuesto();
  $("#texto-entrada").focus();
}

async function exportarPdf(para = "jurado") {
  const inf = informe();
  if (!inf || S.vista !== "juez") return;
  await descargarPdf(inf, $(para === "autor" ? "#boton-pdf-autor" : "#boton-pdf"), $("#error-pdf"), para);
}

async function exportarDocx() {
  const inf = informe();
  const archivo = S.archivoDocx[S.vista];
  if (!inf || !archivo) return;
  const boton = $("#boton-docx");
  const error = $("#error-pdf");
  const textoOrig = boton.textContent;
  boton.disabled = true;
  boton.textContent = "Preparando Word…";
  error.hidden = true;
  try {
    const cambios = S.vista === "corrector" ? S.cambiosAplicados : [];
    const datos = new FormData();
    datos.append("archivo", archivo, archivo.name);
    datos.append("informe", JSON.stringify(Nucleo.informeACodigos(inf)));
    datos.append("cambios", JSON.stringify(cambios));
    const r = await fetch("/api/exportar_docx", { method: "POST", body: datos });
    if (!r.ok) {
      let msg = "No se ha podido crear el archivo Word con comentarios.";
      try { const j = await r.json(); if (j && j.error) msg = j.error; } catch (_) {}
      throw new Error(msg);
    }
    const blob = await r.blob();
    const sufijo = cambios.length > 0 ? "cambios" : "comentarios";
    const nombre = `${archivo.name.replace(/\.docx$/i, "")}-${sufijo}.docx`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = nombre; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (e) {
    error.textContent = e.message;
    error.hidden = false;
  } finally {
    boton.disabled = false;
    boton.textContent = textoOrig;
  }
}

// --- Sesiones guardadas y versiones (historial local) ------------------------------------

function _fechaCorta(iso) {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleString("es-ES", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  } catch (_) { return iso.slice(0, 16); }
}

async function guardarSesionActual(modo, inf, etiqueta = null) {
  try {
    const activa = S.sesionActiva[modo];
    const nombreArch = ($("#nombre-archivo") && $("#nombre-archivo").textContent) || "";
    const cuerpo = {
      informe: Nucleo.informeACodigos(inf),
      modo,
      titulo: activa ? activa.titulo : (nombreArch || null),
      etiqueta: etiqueta || (activa ? `Revisión ${activa.num_versiones + 1}` : "Análisis inicial"),
      sesion_id: activa ? activa.id : null,
    };
    const res = await api("/api/sesiones", json(cuerpo));
    S.sesionActiva[modo] = { ...res, version_activa: res.num_versiones - 1 };
    if (S.vista === modo && informe() === inf) pintarBarraVersiones();
  } catch (_) { /* guardar sesión nunca bloquea el flujo principal */ }
}

async function cargarSesiones(modo) {
  const panel = $("#panel-sesiones");
  const lista = $("#lista-sesiones");
  if (!panel || !lista) return;
  try {
    const sesiones = await api(`/api/sesiones?modo=${encodeURIComponent(modo)}`);
    if (!sesiones.length) { panel.hidden = true; vaciar(lista); return; }
    panel.hidden = false;
    vaciar(lista, sesiones.slice(0, 8).map((s) => {
      const versTxt = s.num_versiones > 1 ? ` · ${s.num_versiones} versiones` : "";
      const meta = `${_fechaCorta(s.actualizado)} · ${s.palabras} palabras · ${s.porcentaje_texto}${versTxt}`;
      return el("li", {},
        el("div", { class: "sesion-info" },
          el("span", { class: "sesion-titulo" }, s.titulo),
          el("span", { class: "sesion-meta" }, meta),
        ),
        el("div", { class: "sesion-acciones" },
          el("button", { type: "button", class: "boton secundario pequeno", onclick: () => abrirSesion(s.id) }, "Abrir"),
          el("button", { type: "button", class: "boton secundario pequeno", onclick: () => borrarSesionUI(s.id) }, "Borrar"),
        ),
      );
    }));
  } catch (_) {
    panel.hidden = true;
  }
}

async function abrirSesion(sid, version = null) {
  try {
    const qs = version !== null ? `?version=${encodeURIComponent(version)}` : "";
    const data = await api(`/api/sesiones/${encodeURIComponent(sid)}${qs}`);
    const modo = data.modo === "juez" ? "juez" : "corrector";
    S.informes[modo] = Nucleo.informeAUtf16(data.informe);
    S.sesionActiva[modo] = {
      id: data.id,
      titulo: data.titulo,
      num_versiones: data.num_versiones,
      primera_version: data.primera_version,
      versiones: data.versiones || [],
      version_activa: data.version_activa,
    };
    S.ediciones[modo] = {};
    S.sucio = false;
    S.capitulo = 0;
    S.seleccion = null;
    S.puntero = -1;
    S.avisoFragmento = null;
    if (modo === "corrector") { S.pilaDeshacer = []; S.cambiosAplicados = []; S.estiloAutorCache = { texto: null, datos: null }; }
    if (S.vista !== modo) mostrarVista(modo);
    else pintarAnalisis();
    anunciar(`Sesión «${data.titulo}» abierta.`);
  } catch (e) {
    mostrarError(e.message || "No se ha podido abrir esa sesión.");
  }
}

async function borrarSesionUI(sid) {
  try {
    await api(`/api/sesiones/${encodeURIComponent(sid)}`, { method: "DELETE" });
    if (S.sesionActiva[S.vista] && S.sesionActiva[S.vista].id === sid) S.sesionActiva[S.vista] = null;
    cargarSesiones(S.vista);
  } catch (e) {
    mostrarError(e.message || "No se ha podido borrar la sesión.");
  }
}

function pintarBarraVersiones() {
  const barra = $("#barra-versiones");
  if (!barra) return;
  const ses = S.sesionActiva[S.vista];
  if (!ses || !ses.versiones || ses.versiones.length < 2) {
    barra.hidden = true;
    vaciar(barra);
    return;
  }
  barra.hidden = false;
  const v0 = ses.versiones[0];
  const vUlt = ses.versiones[ses.versiones.length - 1];
  const resumen = `Evolución: ${v0.etiqueta} (${v0.porcentaje_texto}, ${v0.marcas_n} marcas) → ${vUlt.etiqueta} (${vUlt.porcentaje_texto}, ${vUlt.marcas_n} marcas)`;
  vaciar(barra, [
    el("span", { class: "delta-version" }, resumen),
    el("div", { class: "botones-version" }, ses.versiones.map((v, idx) =>
      el("button", {
        type: "button",
        class: "boton secundario pequeno",
        "aria-current": idx === ses.version_activa ? "true" : null,
        onclick: () => abrirSesion(ses.id, idx),
      }, `v${idx + 1}: ${v.porcentaje_texto}`),
    )),
  ]);
}

// --- Informe local de estilo del autor (Corrector) ---------------------------------------

async function cargarEstiloAutor(inf) {
  const cuerpo = $("#estilo-autor-cuerpo");
  if (!cuerpo || !inf || !inf.texto) return;
  if (S.estiloAutorCache.texto === inf.texto && S.estiloAutorCache.datos) {
    pintarEstiloAutor(S.estiloAutorCache.datos);
    return;
  }
  vaciar(cuerpo, el("p", { class: "tenue" }, "Analizando muletillas e informe de línea…"));
  try {
    const datos = await api("/api/estilo_autor", json({ texto: inf.texto }));
    S.estiloAutorCache = { texto: inf.texto, datos };
    if (informe() === inf && S.vista === "corrector") pintarEstiloAutor(datos);
  } catch (_) {
    vaciar(cuerpo, el("p", { class: "tenue" }, "No se ha podido calcular el informe de estilo."));
  }
}

function _bloqueChips(titulo, contador, items, vacioTxt, abierto = false) {
  const det = el("details", { open: abierto || null },
    el("summary", {},
      el("span", {}, titulo),
      el("span", { class: "tenue" }, contador),
    ),
  );
  if (!items.length) {
    det.appendChild(el("p", { class: "tenue" }, vacioTxt));
  } else {
    det.appendChild(el("div", { class: "chips-estilo" }, items.map((it) =>
      el("span", { class: "chip-estilo" }, it.texto, el("strong", {}, `×${it.veces}`)),
    )));
  }
  return det;
}

function pintarResumenCorrector(inf, est) {
  const caja = $("#resumen-corrector");
  if (!caja) return;
  const palabras = inf.palabras_texto || String(inf.palabras || 0);
  const senales = (inf.marcas || []).length;
  const mul = est ? ((est.muletillas?.expresiones?.length || 0) + (est.muletillas?.palabras?.length || 0)) : "…";
  const linea = est
    ? ((est.linea?.adverbios_mente?.total || 0) + (est.linea?.relleno?.total || 0) + (est.linea?.etiquetas_dialogo?.total || 0))
    : "…";
  const metrica = (valor, etiqueta) => el("div", { class: "metrica-editor" },
    el("span", { class: "valor" }, String(valor)),
    el("span", { class: "etiqueta" }, etiqueta),
  );
  vaciar(caja, [
    metrica(palabras, "Palabras"),
    metrica(senales, "Pasajes a revisar"),
    metrica(mul, "Muletillas propias"),
    metrica(linea, "Detalles de línea"),
  ]);
}

function pintarEstiloAutor(d) {
  const inf = informe();
  if (inf && S.vista === "corrector") pintarResumenCorrector(inf, d);
  const cuerpo = $("#estilo-autor-cuerpo");
  if (!cuerpo) return;
  const mul = d.muletillas || { palabras: [], expresiones: [] };
  const lin = d.linea || {};
  const adv = lin.adverbios_mente || { total: 0, por_mil: 0, top: [] };
  const rell = lin.relleno || { total: 0, por_mil: 0, top: [] };
  const etiq = lin.etiquetas_dialogo || { total: 0, por_mil: 0, top: [] };

  vaciar(cuerpo, [
    _bloqueChips(
      "Tus muletillas (expresiones)",
      `${mul.expresiones.length}`,
      mul.expresiones,
      "No destacan expresiones repetidas en este texto.",
      true,
    ),
    _bloqueChips(
      "Palabras más repetidas",
      `${mul.palabras.length}`,
      mul.palabras,
      "No destacan palabras repetidas por encima de lo habitual.",
      false,
    ),
    _bloqueChips(
      "Adverbios en «-mente»",
      `${adv.total} (${adv.por_mil}/1000)`,
      adv.top,
      "Sin adverbios en «-mente».",
      false,
    ),
    _bloqueChips(
      "Palabras y giros de relleno",
      `${rell.total} (${rell.por_mil}/1000)`,
      rell.top,
      "Sin giros de relleno frecuentes.",
      false,
    ),
    _bloqueChips(
      "Etiquetas de diálogo cargadas",
      `${etiq.total}`,
      etiq.top,
      "Sin etiquetas tipo «dijo sonriendo».",
      false,
    ),
  ]);
}

// --- Modo Juez por lotes (cribado local de carpetas de manuscritos) ----------------------

const LOTE_JUEZ = { filas: [], cancelado: false, enCurso: false };
const EXTENSIONES_MANUSCRITO = /\.(txt|md|docx|epub|pdf)$/i;

function pintarTablaLoteJuez() {
  const filas = LOTE_JUEZ.filas;
  $("#resultados-lote-juez").hidden = filas.length === 0;
  if (!filas.length) return;
  // Detección de manuscritos duplicados por huella del texto.
  const porHuella = new Map();
  for (const f of filas) {
    if (f.huella) porHuella.set(f.huella, (porHuella.get(f.huella) || 0) + 1);
  }
  const ordenadas = [...filas].sort((a, b) => (b.porcentaje_ia ?? -1) - (a.porcentaje_ia ?? -1));
  const duplicados = [...porHuella.values()].filter((n) => n > 1).length;
  $("#resumen-lote-juez").textContent = `${filas.length} ${filas.length === 1 ? "manuscrito" : "manuscritos"}`
    + (duplicados ? ` · ${duplicados} ${duplicados === 1 ? "texto repetido" : "textos repetidos"}` : "");
  const cuerpo = $("#tabla-lote-juez tbody");
  vaciar(cuerpo, ordenadas.map((f) => {
    const esDup = f.huella && porHuella.get(f.huella) > 1;
    const aviso = f.error || (esDup ? "Posible duplicado" : "");
    const cap = f.capitulo_peor ? `${f.capitulo_peor.titulo} (${f.capitulo_peor.porcentaje_texto})` : "—";
    const botonAbrir = f.file && !f.error
      ? el("button", {
        type: "button", class: "enlace",
        onclick: async () => { await subirArchivo(f.file); prepararAnalisis($("#texto-entrada").value, "rapido"); },
      }, "Ver")
      : el("span", { class: "tenue" }, "—");
    return el("tr", { class: aviso ? "con-aviso" : "" },
      el("td", { class: "archivo" }, f.archivo),
      el("td", { class: "num" }, f.palabras_texto || "—"),
      el("td", {}, f.etiqueta || "—"),
      el("td", { class: `num ${f.nivel === "alto" ? "estado-error" : ""}` }, f.porcentaje_texto || "—"),
      el("td", { class: "num" }, f.indicios_por_mil ?? "—"),
      el("td", {}, cap),
      el("td", { class: aviso ? "estado-error" : "tenue" }, aviso || "—"),
      el("td", {}, botonAbrir));
  }));
}

async function lanzarLoteJuez(listaArchivos) {
  const validos = [...listaArchivos].filter((f) => EXTENSIONES_MANUSCRITO.test(f.name));
  if (!validos.length) {
    mostrarError("No se ha encontrado ningún manuscrito admitido (.txt, .md, .docx, .epub o .pdf).");
    return;
  }
  limpiarError();
  LOTE_JUEZ.cancelado = false;
  LOTE_JUEZ.enCurso = true;
  const caja = $("#progreso-lote-juez");
  const barra = $("#barra-lote-juez");
  const texto = $("#texto-lote-juez");
  caja.hidden = false;
  barra.max = validos.length;
  barra.value = 0;
  for (let i = 0; i < validos.length; i++) {
    if (LOTE_JUEZ.cancelado) break;
    const f = validos[i];
    texto.textContent = `Analizando ${i + 1} de ${validos.length}: ${f.name}…`;
    const datos = new FormData();
    datos.append("archivo", f, f.name);
    try {
      const r = await api("/api/juez_lote", { method: "POST", body: datos });
      LOTE_JUEZ.filas.push({ ...r, file: f });
    } catch (e) {
      LOTE_JUEZ.filas.push({ archivo: f.name, error: e.message, porcentaje_ia: null });
    }
    barra.value = i + 1;
    pintarTablaLoteJuez();
  }
  LOTE_JUEZ.enCurso = false;
  caja.hidden = true;
  anunciar(`Cribado por lotes terminado: ${LOTE_JUEZ.filas.length} manuscritos en la tabla.`);
}

function exportarCsvLoteJuez() {
  if (!LOTE_JUEZ.filas.length) return;
  const porHuella = new Map();
  for (const f of LOTE_JUEZ.filas) if (f.huella) porHuella.set(f.huella, (porHuella.get(f.huella) || 0) + 1);
  const esc = (v) => {
    const s = String(v ?? "").replace(/[\r\n]+/g, " ");
    const seguro = /^[=+\-@\t]/.test(s.trimStart()) ? `'${s}` : s;
    return `"${seguro.replace(/"/g, '""')}"`;
  };
  const cab = ["Manuscrito", "Palabras", "Veredicto", "% IA", "Margen", "Indicios / 1000 palabras", "Capítulo más alto", "Aviso"];
  const ordenadas = [...LOTE_JUEZ.filas].sort((a, b) => (b.porcentaje_ia ?? -1) - (a.porcentaje_ia ?? -1));
  const lineas = [cab.map(esc).join(";")];
  for (const f of ordenadas) {
    const aviso = f.error || (f.huella && porHuella.get(f.huella) > 1 ? "Posible duplicado" : "");
    const cap = f.capitulo_peor ? `${f.capitulo_peor.titulo} (${f.capitulo_peor.porcentaje_texto})` : "";
    lineas.push([f.archivo, f.palabras ?? "", f.etiqueta ?? "", f.porcentaje_texto ?? "", f.margen_texto ?? "", f.indicios_por_mil ?? "", cap, aviso].map(esc).join(";"));
  }
  const blob = new Blob(["\uFEFF" + lineas.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = "juez-lote-detectame.csv"; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

// --- Ventana de resultados ---------------------------------------------------------------
// «Detectame · Resultados» (resultados.html) enseña veredicto, resumen, fragmento y lista. Esta ventana
// le manda por un BroadcastChannel el informe ya preparado y atiende sus clics; el humanizador de allí
// también corre aquí (pedirAlternativas / aplicarAlternativa), para que el texto solo cambie en un sitio.

const R = {
  id: idDeVentana(), // distingue esta ventana principal de otras abiertas sobre el mismo programa
  canal: null,
  abierta: false, // hay una ventana de resultados escuchando: se ocultan aquí la columna y los bloques de abajo
  ventana: null, // la que abre window.open en el navegador
  vista: "corrector", // último análisis a la vista (por si se está en Alimentar o Configuración)
  pregunta: null, // cuándo se preguntó «¿sigues ahí?» sin respuesta todavía
};

function idDeVentana() {
  let id = null;
  try { id = sessionStorage.getItem("detectame.ventana"); } catch (_) { /* sin almacenamiento */ }
  if (!id) {
    id = Math.random().toString(36).slice(2, 10);
    try { sessionStorage.setItem("detectame.ventana", id); } catch (_) { /* sin almacenamiento */ }
  }
  return id;
}

// Cada versión del informe lleva un número: lo que pide la otra ventana con un número viejo ya no vale.
let contadorGeneracion = 0;
const generaciones = new WeakMap();
function generacionDe(inf) {
  if (!inf) return 0;
  if (!generaciones.has(inf)) generaciones.set(inf, ++contadorGeneracion);
  return generaciones.get(inf);
}
function informeCambiado(inf) { if (inf) generaciones.delete(inf); }

function enviar(mensaje) {
  if (R.canal) R.canal.postMessage({ ...mensaje, de: R.id });
}

function publicarEstado() {
  if (!R.canal) return;
  const vista = S.vista === "corrector" || S.vista === "juez" ? S.vista : R.vista;
  const inf = S.informes[vista];
  const actual = vista === S.vista;
  enviar({
    tipo: "estado", vista, informe: inf, generacion: generacionDe(inf),
    enCurso: Boolean(S.tareas[vista] && !inf),
    seleccion: actual ? S.seleccion : null, capitulo: actual ? S.capitulo : 0,
    aviso: actual ? S.avisoFragmento : null,
    claude: Boolean(S.servidor.claude),
    sinConexion: Boolean(S.servidor.sin_conexion),
  });
}

function publicarSeleccion() {
  if (!R.canal || !informe()) return;
  enviar({
    tipo: "seleccion", vista: S.vista, generacion: generacionDe(informe()),
    seleccion: S.seleccion, capitulo: S.capitulo, aviso: S.avisoFragmento,
  });
}

function marcarResultados(abierta) {
  R.abierta = abierta;
  document.body.classList.toggle("con-resultados", abierta);
}
// La ventana nativa avisa así cuando se cierra la de resultados (por si la página no llega a despedirse).
window.detectameResultadosCerrada = () => marcarResultados(false);

/** True dentro de la ventana propia de Detectame (WebView2); allí no se usa window.open. */
const enVentanaPropia = () => Boolean(window.chrome && window.chrome.webview);

/** La API que pywebview inyecta al cargar la página; se espera un poco por si aún no ha llegado. */
function apiVentana() {
  const lista = () => window.pywebview && window.pywebview.api && typeof window.pywebview.api.abrir_resultados === "function";
  if (lista()) return Promise.resolve(window.pywebview.api);
  return new Promise((ok) => {
    const espera = setTimeout(() => ok(null), 5000);
    window.addEventListener("pywebviewready", () => { clearTimeout(espera); ok(lista() ? window.pywebview.api : null); }, { once: true });
  });
}

/** Abre la ventana de resultados, o la trae al frente si ya está abierta. */
async function abrirResultados() {
  if (enVentanaPropia()) {
    const pv = await apiVentana();
    if (!pv) return false;
    try { return Boolean(await pv.abrir_resultados(R.id)); } catch (_) { return false; }
  }
  // En el navegador, window.open va sin esperas delante para que no lo bloquee el filtro de ventanas emergentes.
  if (R.ventana && !R.ventana.closed) { R.ventana.focus(); return true; }
  const ventana = window.open(`/resultados?de=${encodeURIComponent(R.id)}`, "detectame-resultados", "width=560,height=860");
  if (!ventana) return false;
  R.ventana = ventana;
  return true;
}

/** Lleva la ventana principal al análisis del que habla la de resultados. */
function alAnalisisDe(m) {
  if (m.vista !== "corrector" && m.vista !== "juez") return false;
  if (S.vista !== m.vista) mostrarVista(m.vista);
  return Boolean(informe()) && m.generacion === generacionDe(informe());
}

async function responder(m) {
  const contestar = (datos) => enviar({ tipo: "respuesta", n: m.n, ...datos });
  const cambiado = "El análisis ha cambiado: vuelve a elegir el fragmento.";
  try {
    if (m.vista !== "corrector" || S.vista !== "corrector") throw avisoError("Las alternativas solo están en el corrector.");
    const inf = informe();
    if (!inf || m.generacion !== generacionDe(inf)) throw avisoError(cambiado);
    const obj = objetoDe(inf, m.seleccion);
    if (!obj) throw avisoError(cambiado);
    const datos = m.tipo === "pedir-alternativas" ? await pedirAlternativas(obj) : await aplicarAlternativa(obj.inicio, obj.fin, m.texto);
    contestar({ ok: true, datos: datos === undefined ? null : datos });
  } catch (e) {
    contestar({ ok: false, error: e.message, aviso: Boolean(e.aviso) });
  }
}

/** Por si la de resultados se cierra sin despedirse (pasa al cerrar la pestaña o la ventana de golpe):
 * cada pocos segundos se le pregunta si sigue ahí; si no contesta, aquí vuelve la columna de resultados. */
function vigilarResultados() {
  setInterval(() => {
    if (!R.abierta) return;
    if ((R.ventana && R.ventana.closed) || (R.pregunta && Date.now() - R.pregunta > 6000)) {
      R.pregunta = null;
      marcarResultados(false);
      return;
    }
    if (!R.pregunta) { R.pregunta = Date.now(); enviar({ tipo: "sigues" }); }
  }, 3000);
}

function atenderMensaje(m) {
  if (!m || typeof m !== "object") return;
  if (m.tipo === "hola" && (m.de === R.id || !m.de)) { R.pregunta = null; marcarResultados(true); publicarEstado(); return; }
  if (m.de !== R.id) return;
  if (m.tipo === "sigo") { R.pregunta = null; if (!R.abierta) marcarResultados(true); return; }
  switch (m.tipo) {
    case "adios": R.pregunta = null; marcarResultados(false); break;
    case "seleccionar": if (alAnalisisDe(m)) seleccionar(m.seleccion.tipo, m.seleccion.id); break;
    case "capitulo": if (alAnalisisDe(m)) irACapitulo(m.indice); break;
    case "posicion": if (alAnalisisDe(m)) irAPosicion(m.inicio); break;
    case "mover": if (alAnalisisDe(m)) mover(m.paso); break;
    case "pedir-alternativas":
    case "aplicar-alternativa": responder(m); break;
    default: break;
  }
}

function abrirCanal() {
  if (!("BroadcastChannel" in window)) return;
  R.canal = new BroadcastChannel(NOMBRE_CANAL);
  R.canal.onmessage = (e) => atenderMensaje(e.data);
  enviar({ tipo: "principal-lista" });
  window.addEventListener("pagehide", () => enviar({ tipo: "principal-cerrada" }));
  vigilarResultados();
}

// --- Alimentar ---------------------------------------------------------------------------

/** Tras dos puntos va minúscula, salvo siglas («IA»). */
const minusculaInicial = (t) => (t && !/^\p{Lu}{2}/u.test(t) ? t.charAt(0).toLowerCase() + t.slice(1) : t);

const CAPAS = [
  ["clasicos", "clásicos", "Dominio público (Galdós, Clarín, Pardo Bazán…). Solo obras anteriores a 2022."],
  ["moderna", "moderna", "Novela publicada antes de 2022: libre de IA por fecha, porque ChatGPT salió en noviembre de 2022."],
  ["propia", "tus libros", "Lo que has escrito tú. Admite cualquier año."],
  ["traducida", "traducciones", "Novela traducida al español, con la traducción publicada antes de 2022. Cuenta como humana, pero aparte."],
  ["ia_control", "IA de control", "Textos generados por IA para contrastar. En «Autor» va el modelo (ChatGPT, Gemini, Claude…); hacen falta al menos tres distintos."],
];
const nombreCapa = (id) => (CAPAS.find((c) => c[0] === id) || [id, id])[1];

const L = { filas: [] }; // {archivo: File, nombre, fila: <tr>, campos…}

function rellenarCapas() {
  const lote = $("#capa-lote");
  vaciar(lote, CAPAS.map(([id, nombre]) => el("option", { value: id }, nombre)));
  lote.value = leer("detectame.capa") || "moderna";
  explicarCapa();
}

function explicarCapa() {
  const capa = CAPAS.find((c) => c[0] === $("#capa-lote").value);
  $("#capa-explicacion").textContent = capa ? capa[2] : "";
  guardar("detectame.capa", $("#capa-lote").value);
  for (const f of L.filas) {
    const opcion = f.capa.querySelector('option[value=""]');
    if (opcion) opcion.textContent = `Lote (${nombreCapa($("#capa-lote").value)})`;
    if (f.pistaAutor) f.pistaAutor();
  }
}

async function leerCarpeta(entrada) {
  if (entrada.isFile) return new Promise((ok) => entrada.file((f) => ok([{ archivo: f, nombre: entrada.fullPath.replace(/^\//, "") }]), () => ok([])));
  if (!entrada.isDirectory) return [];
  const lector = entrada.createReader();
  const todas = [];
  for (;;) {
    const lote = await new Promise((ok) => lector.readEntries(ok, () => ok([])));
    if (!lote.length) break;
    todas.push(...lote);
  }
  const hijos = await Promise.all(todas.map(leerCarpeta));
  return hijos.flat();
}

async function recibirArchivos(lista) {
  const utiles = lista.filter(({ nombre }) => !nombre.split("/").pop().startsWith("."));
  if (!utiles.length) return;
  $("#progreso-lote").textContent = "Leyendo metadatos…";
  $("#propuestas").hidden = false;
  const propuestas = [];
  // Tandas de 25 archivos o de unos 80 MB, por debajo del límite del servidor por petición.
  const tandas = [];
  let tanda = [], bytes = 0;
  for (const u of utiles) {
    // Solo los EPUB necesitan el contenido para proponer; de los demás basta el nombre.
    const peso = u.nombre.toLowerCase().endsWith(".epub") ? u.archivo.size : 0;
    if (tanda.length && (tanda.length >= 25 || bytes + peso > 80 * 1024 * 1024)) { tandas.push(tanda); tanda = []; bytes = 0; }
    tanda.push(u);
    bytes += peso;
  }
  if (tanda.length) tandas.push(tanda);
  for (const grupo of tandas) {
    const datos = new FormData();
    for (const { archivo, nombre } of grupo) {
      const epub = nombre.toLowerCase().endsWith(".epub");
      datos.append("archivos", epub ? archivo : new Blob([]), nombre);
    }
    try { propuestas.push(...(await api("/api/proponer", { method: "POST", body: datos }))); } catch (e) {
      $("#progreso-lote").textContent = e.message;
      return;
    }
  }
  const cuerpo = $("#tabla-propuestas tbody");
  const saltados = [];
  propuestas.forEach((p, i) => {
    if (p.aviso && p.aviso.startsWith("Formato no admitido")) { saltados.push(`${p.archivo}: ${p.aviso}`); return; }
    L.filas.push(crearFila(p, utiles[i]));
  });
  vaciar(cuerpo, L.filas.map((f) => f.tr));
  vaciar($("#saltados"), saltados.length ? [el("p", {}, saltados.length === 1 ? "Se salta este archivo:" : "Se saltan estos archivos:"), el("ul", {}, saltados.map((s) => el("li", {}, s)))] : []);
  explicarCapa();
  $("#progreso-lote").textContent = L.filas.length ? "" : "Ningún archivo admitido.";
  $("#boton-alimentar").disabled = !L.filas.length;
}

function crearFila(p, { archivo, nombre }) {
  const f = { archivo, nombre };
  const id = `fila-${Math.random().toString(36).slice(2, 9)}`;
  f.incluir = el("input", { type: "checkbox", checked: true, "aria-label": `Incluir ${nombre}` });
  f.autor = el("input", { type: "text", value: p.autor || "", "aria-label": "Autor" });
  // En la capa de IA el «autor» dice qué IA lo escribió: el programa necesita tres distintas para entrenar.
  f.pistaAutor = () => {
    const ia = (f.capa.value || $("#capa-lote").value) === "ia_control";
    f.autor.placeholder = ia ? "Qué IA lo escribió: ChatGPT, Gemini…" : "";
    f.autor.setAttribute("aria-label", ia ? "IA que lo escribió" : "Autor");
  };
  f.titulo = el("input", { type: "text", value: p.titulo || "", "aria-label": "Título" });
  f.anio = el("input", { type: "number", value: p.anio ?? "", min: "1000", max: "2100", "aria-label": "Año" });
  f.capa = el("select", { "aria-label": "Capa" }, el("option", { value: "" }, "Lote"), CAPAS.map(([v, n]) => el("option", { value: v }, n)));
  f.capa.addEventListener("change", () => f.pistaAutor());
  f.pistaAutor();
  f.estado = el("td", { id }, p.aviso ? el("span", { class: "aviso-fila" }, p.aviso) : null);
  f.tr = el("tr", { class: p.aviso ? "con-aviso" : null },
    el("td", {}, f.incluir), el("td", { class: "archivo" }, nombre), el("td", {}, f.autor), el("td", {}, f.titulo),
    el("td", {}, f.anio), el("td", {}, f.capa), f.estado);
  return f;
}

function subirFila(f) {
  return new Promise((ok) => {
    const datos = new FormData();
    datos.append("archivo", f.archivo, f.nombre);
    datos.append("autor", f.autor.value);
    datos.append("titulo", f.titulo.value);
    datos.append("anio", f.anio.value);
    datos.append("capa", f.capa.value || $("#capa-lote").value);
    const barra = el("progress", { max: "1", value: "0", "aria-label": `Subiendo ${f.nombre}` });
    vaciar(f.estado, barra);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/alimentar");
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) { barra.max = e.total; barra.value = e.loaded; } };
    xhr.upload.onload = () => vaciar(f.estado, el("span", { class: "tenue" }, "Midiendo…"));
    xhr.onload = () => {
      let r = {};
      try { r = JSON.parse(xhr.responseText); } catch (_) { /* nada */ }
      if (xhr.status === 200) {
        vaciar(f.estado, el("span", { class: "estado-ok" }, `Añadido · ${r.palabras_texto} palabras`));
        f.hecho = true;
        f.incluir.checked = false;
        f.incluir.disabled = true;
        f.tr.classList.remove("con-aviso");
      } else {
        vaciar(f.estado, el("span", { class: "estado-error" }, r.error || "No se ha podido añadir."));
      }
      ok();
    };
    xhr.onerror = () => { vaciar(f.estado, el("span", { class: "estado-error" }, "Sin conexión con el programa.")); ok(); };
    xhr.send(datos);
  });
}

async function alimentarLote() {
  const pendientes = L.filas.filter((f) => f.incluir.checked && !f.hecho);
  if (!pendientes.length) return;
  $("#boton-alimentar").disabled = true;
  for (let i = 0; i < pendientes.length; i++) {
    $("#progreso-lote").textContent = `Libro ${i + 1} de ${pendientes.length}`;
    await subirFila(pendientes[i]);
  }
  $("#progreso-lote").textContent = "Lote terminado.";
  $("#boton-alimentar").disabled = false;
  cargarLibros();
}

function descartarLote() {
  L.filas = [];
  vaciar($("#tabla-propuestas tbody"));
  vaciar($("#saltados"));
  $("#propuestas").hidden = true;
  $("#progreso-lote").textContent = "";
}

/** Palabras en español original que necesita la base para comparar con soltura (referencia.PALABRAS_MINIMAS). */
const META_BASE = 200000;

async function cargarLibros() {
  let d;
  try { d = await api("/api/libros"); } catch (e) { $("#motivo-entrenar").textContent = e.message; return; }
  S.libros = d.libros.length;
  S.listaLibros = d.libros;
  pintarLibros();
  $("#sin-libros").hidden = d.libros.length > 0;
  $("#cuenta-libros").textContent = d.libros.length ? `(${d.libros.length})` : "";
  vaciar($("#palabras-capa"),
    CAPAS.flatMap(([id, nombre]) => [el("dt", {}, nombre), el("dd", {}, d.palabras_por_capa_texto[id])]),
    el("dt", { class: "total" }, "Español original"), el("dd", { class: "total" }, d.palabras_originales_texto));
  pintarMetaBase(d);
  $("#aviso-base").hidden = !d.aviso_base;
  $("#aviso-base").textContent = d.aviso_base || "";
  vaciar($("#avisos-apertura"), d.avisos_apertura.map((a) => el("li", {}, a)));
  $("#linea-ia").textContent = d.linea_ia || "";
  // El modelo guardado no se pudo usar: por qué y qué hacer, a la vista en el panel del detector.
  $("#aviso-detector").hidden = !d.aviso_detector;
  $("#aviso-detector").textContent = d.aviso_detector || "";
  pintarMedicion(d.medicion);
  $("#boton-entrenar").disabled = !d.puede_entrenar;
  $("#motivo-entrenar").textContent = d.puede_entrenar ? "" : `Para entrenar: ${minusculaInicial(d.motivo_entrenar)}`;
  $("#reentrenar").hidden = !d.necesita_reentreno;
  pintarBaseInicial(d.base_inicial);
}

// --- Base de partida: los clásicos de dominio público que trae el programa -----------------

function pintarBaseInicial(b) {
  const caja = $("#base-inicial");
  caja.hidden = !b || !b.disponible;
  if (caja.hidden) return;
  const yaEstan = b.en_tu_base > 0;
  $("#base-inicial-texto").textContent = yaEstan
    ? `Tienes ${b.en_tu_base === 1 ? "1 clásico" : `${b.en_tu_base} clásicos`} de serie en tu biblioteca.`
    : `${b.oferta}. Sirven para que las comparaciones funcionen desde el primer día.`;
  $("#base-inicial-nota").textContent = b.nota || "";
  $("#base-inicial-aviso").hidden = !b.aviso;
  $("#base-inicial-aviso").textContent = b.aviso || "";
  $("#boton-base-inicial").hidden = yaEstan && b.en_tu_base >= b.obras;
  $("#boton-base-inicial").disabled = Boolean(b.aviso);
  $("#boton-base-inicial").textContent = yaEstan ? "Añadir los que faltan" : "Añadir los clásicos";
  $("#boton-quitar-base-inicial").hidden = !yaEstan;
}

async function accionBaseInicial(boton, peticion) {
  const mensaje = $("#mensaje-base-inicial");
  boton.disabled = true;
  mensaje.className = "mensaje-claves";
  mensaje.textContent = "Un momento…";
  try {
    const r = await api("/api/base_inicial", peticion);
    mensaje.textContent = r.mensaje;
    await cargarLibros();
  } catch (e) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = e.message;
  } finally {
    boton.disabled = false;
  }
}

const importarBaseInicial = () => accionBaseInicial($("#boton-base-inicial"), { method: "POST" });

/** Diálogo propio de confirmación (sustituye window.confirm). */
function confirmarPropio(titulo, texto, aceptar = "Continuar") {
  const dlg = $("#dialogo-confirmar");
  if (!dlg || typeof dlg.showModal !== "function") return Promise.resolve(window.confirm(texto));
  $("#dialogo-titulo").textContent = titulo;
  $("#dialogo-texto").textContent = texto;
  $("#dialogo-aceptar").textContent = aceptar;
  return new Promise((resolve) => {
    const cerrar = (ok) => {
      dlg.removeEventListener("cancel", alCancelar);
      $("#dialogo-cancelar").onclick = null;
      $("#dialogo-aceptar").onclick = null;
      if (dlg.open) dlg.close();
      resolve(ok);
    };
    const alCancelar = (e) => { e.preventDefault(); cerrar(false); };
    dlg.addEventListener("cancel", alCancelar);
    $("#dialogo-cancelar").onclick = () => cerrar(false);
    $("#dialogo-aceptar").onclick = () => cerrar(true);
    dlg.showModal();
  });
}

async function quitarBaseInicial() {
  if (!await confirmarPropio(
    "Quitar los clásicos de serie",
    "Tus libros no se tocan y puedes volver a añadir los clásicos cuando quieras.",
    "Quitar clásicos",
  )) return;
  accionBaseInicial($("#boton-quitar-base-inicial"), { method: "DELETE" });
}

/** La barra hacia las 200.000 palabras, dentro y en la línea plegada de «Estado de la base». */
function pintarMetaBase(d) {
  const palabras = Number(d.palabras_originales) || 0;
  const llena = palabras >= META_BASE;
  $("#barra-base").value = Math.min(palabras, META_BASE);
  $("#texto-barra-base").textContent = llena
    ? `${d.palabras_originales_texto} palabras en español original: la base ya tiene con qué comparar.`
    : `${d.palabras_originales_texto} de las 200.000 palabras en español original que la base necesita para comparar con soltura.`;
  const avisos = Boolean(d.aviso_base || d.aviso_detector || d.necesita_reentreno || (d.avisos_apertura || []).length);
  $("#resumen-base").textContent = `${d.palabras_originales_texto} de 200.000 palabras${avisos ? ". Hay avisos dentro." : ""}`;
}

function pintarMedicion(m) {
  if (!m) { vaciar($("#medicion"), el("p", { class: "tenue" }, "Sin entrenar todavía.")); return; }
  const r = m.resumen;
  vaciar($("#medicion"), el("dl", { class: "medicion" },
    el("dt", {}, "Aciertos"), el("dd", {}, r.aciertos),
    el("dt", {}, "Párrafos humanos tomados por IA"), el("dd", {}, r.falsos_positivos_humanos),
    el("dt", {}, "De tus libros tomados por IA"), el("dd", {}, r.falsos_positivos_propios),
    el("dt", {}, "Aciertos sobre IA"), el("dd", {}, r.aciertos_ia)),
    el("p", { class: "tenue" }, `Entrenado el ${m.fecha_texto}, con ${m.palabras_base_texto} palabras.`));
}

/** Pinta las fichas que caben en la tanda actual, filtradas por el buscador. Con cientos de libros la
 * cuadrícula no se hace interminable: «Mostrar más» añade otra tanda. `minimo` garantiza que sigue a la
 * vista la ficha en la que estaba el foco. */
function pintarLibros(minimo = 0) {
  const todos = S.listaLibros || [];
  const consulta = $("#buscar-libros").value;
  const hallados = Nucleo.filtrarLibros(todos, consulta);
  if (!S.limiteLibros) S.limiteLibros = Nucleo.LIBROS_POR_TANDA;
  const n = Nucleo.librosVisibles(hallados.length, S.limiteLibros, minimo);
  vaciar($("#lista-libros"), hallados.slice(0, n).map(fichaLibro));
  $("#caja-buscar-libros").hidden = todos.length <= Nucleo.LIBROS_POR_TANDA;
  $("#sin-coincidencias").hidden = !todos.length || hallados.length > 0;
  $("#caja-mas-libros").hidden = n >= hallados.length;
  $("#boton-mas-libros").textContent = `Mostrar más libros (quedan ${hallados.length - n})`;
  $("#cuenta-filtro").textContent = consulta.trim()
    ? `${hallados.length} de ${todos.length} libros`
    : n < hallados.length ? `Se ven ${n} de ${todos.length}.` : "";
}

/** Un libro de la biblioteca: ficha con el lomo del color de su capa y el nombre de la capa escrito. */
function fichaLibro(lb) {
  const li = el("li", { class: `ficha capa-${lb.capa}`, dataset: { libro: String(lb.id) } });
  pintarFicha(lb, li);
  return li;
}

function pintarFicha(lb, li) {
  vaciar(li,
    el("span", { class: "capa" }, lb.capa_texto),
    el("h4", { class: "ficha-titulo" }, lb.titulo),
    el("p", { class: "ficha-autor" }, lb.anio === null || lb.anio === undefined ? lb.autor : `${lb.autor}, ${lb.anio_texto}`),
    el("p", { class: "ficha-palabras" }, `${lb.palabras_texto} palabras`),
    el("div", { class: "ficha-acciones" },
      el("button", {
        type: "button", class: "enlace", dataset: { accion: "editar" },
        "aria-label": `Editar «${lb.titulo}»`, onclick: () => editarLibro(lb, li),
      }, "Editar"),
      el("button", {
        type: "button", class: "enlace", dataset: { accion: "quitar" },
        "aria-label": `Quitar «${lb.titulo}»`, onclick: () => quitarLibro(lb, li),
      }, "Quitar")));
}

/** Tras rehacer la lista, el foco vuelve al «Editar» del libro `id`, o al de la ficha `posicion`
 * (la siguiente a la quitada), o al título de la sección si ya no hay libros. */
function enfocarLibro({ id = null, posicion = null } = {}) {
  if (id !== null) {
    // El libro editado sigue a la vista aunque quede más allá de la tanda.
    const indice = Nucleo.filtrarLibros(S.listaLibros || [], $("#buscar-libros").value).findIndex((l) => l.id === id);
    if (indice >= document.querySelectorAll("#lista-libros li").length) pintarLibros(indice + 1);
  }
  const fichas = [...document.querySelectorAll("#lista-libros li")];
  const ficha = id !== null ? fichas.find((f) => f.dataset.libro === String(id))
    : posicion !== null ? fichas[Math.min(posicion, fichas.length - 1)] : null;
  const boton = ficha && ficha.querySelector('button[data-accion="editar"]');
  if (boton) boton.focus();
  else $("#titulo-libros").focus();
}

/** Corrige autor, título y año de un libro. En la capa de IA, el «autor» es la IA que lo escribió. */
function editarLibro(lb, li) {
  const ia = lb.capa === "ia_control";
  const titulo = el("input", { type: "text", value: lb.titulo });
  const autor = el("input", {
    type: "text", value: lb.autor === "Autor desconocido" ? "" : lb.autor,
    placeholder: ia ? "ChatGPT, Gemini…" : "",
  });
  const anio = el("input", { type: "text", inputmode: "numeric", value: lb.anio ?? "", size: "6" });
  const idError = `error-libro-${lb.id}`;
  const error = el("span", { class: "estado-error", id: idError, role: "alert" });
  const campos = [titulo, autor, anio];
  const guardar = async () => {
    try {
      await api(`/api/libros/${lb.id}`, { ...json({ autor: autor.value, titulo: titulo.value, anio: anio.value }), method: "PATCH" });
      await cargarLibros();
      enfocarLibro({ id: lb.id });
    } catch (e) {
      error.textContent = e.message;
      campos.forEach((c) => marcarCampo(c, idError, true));
    }
  };
  const campo = (nombre, entrada) => el("label", { class: "campo-ficha" }, el("span", {}, nombre), entrada);
  vaciar(li,
    el("span", { class: "capa" }, lb.capa_texto),
    campo("Título", titulo),
    campo(ia ? "IA que lo escribió" : "Autor", autor),
    campo("Año", anio),
    el("div", { class: "fila-controles" },
      el("button", { type: "button", class: "boton pequeno", onclick: guardar }, "Guardar"),
      el("button", {
        type: "button", class: "boton secundario pequeno",
        onclick: () => { pintarFicha(lb, li); enfocarLibro({ id: lb.id }); },
      }, "Cancelar")),
    error);
  (ia ? autor : titulo).focus();
}

async function quitarLibro(lb, li) {
  const aviso = lb.de_serie
    ? "Es uno de los clásicos de serie; puedes volver a añadirlo cuando quieras."
    : "También se borra su copia de la carpeta biblioteca.";
  if (!await confirmarPropio(`¿Quitar «${lb.titulo}»?`, aviso, "Quitar libro")) return;
  const posicion = [...document.querySelectorAll("#lista-libros li")].indexOf(li);
  let quitado = true;
  try { await api(`/api/libros/${lb.id}`, { method: "DELETE" }); } catch (e) { quitado = false; window.alert(e.message); }
  await cargarLibros();
  if (quitado) { anunciar(`«${lb.titulo}» quitado de la biblioteca.`); enfocarLibro({ posicion: Math.max(0, posicion) }); }
  else enfocarLibro({ id: lb.id });
}

/** Barra de «Recalcular»: pregunta cada segundo por qué libro va. */
function seguirRecalculo() {
  clearInterval(S.sondeoRecalculo);
  const barra = $("#progreso-recalcular");
  const texto = $("#texto-recalcular");
  const paso = async () => {
    let p;
    try { p = await api("/api/recalcular"); } catch (_) { return; }
    if (!p.en_curso) {
      if (S.recalculandoAqui) return; // la petición aún no ha llegado al programa: seguir preguntando
      clearInterval(S.sondeoRecalculo);
      S.sondeoRecalculo = null;
      return;
    }
    $("#boton-recalcular").disabled = true;
    $("#boton-recalcular-todo").disabled = true;
    $("#caja-progreso-recalcular").hidden = false;
    barra.max = p.total || 1;
    barra.value = p.hecho; // libros ya medidos y guardados
    texto.textContent = p.total
      ? `Recalculando: ${p.hecho} de ${p.total} ${p.total === 1 ? "libro" : "libros"}${p.titulo ? ` (guardado «${p.titulo}»)` : ""}. Se miden varios a la vez; los PDF largos tardan más.`
      : "Preparando el recálculo…";
  };
  paso();
  S.sondeoRecalculo = setInterval(paso, 1000);
}

function terminarBarraRecalculo() {
  S.recalculandoAqui = false;
  clearInterval(S.sondeoRecalculo);
  S.sondeoRecalculo = null;
  $("#caja-progreso-recalcular").hidden = true;
  $("#boton-recalcular").disabled = false;
  $("#boton-recalcular-todo").disabled = false;
}

/** Sin `todo` solo rehace los libros medidos con una versión anterior; si no hay ninguno, lo dice. */
async function recalcular(todo = false) {
  $("#boton-recalcular").disabled = true;
  $("#boton-recalcular-todo").disabled = true;
  $("#caja-recalcular-todo").hidden = true;
  vaciar($("#avisos-recalcular"));
  $("#caja-progreso-recalcular").hidden = false;
  $("#texto-recalcular").textContent = "Preparando el recálculo…";
  $("#progreso-recalcular").removeAttribute("value");
  S.recalculandoAqui = true;
  seguirRecalculo();
  try {
    const r = await api(todo ? "/api/recalcular?todo=1" : "/api/recalcular", { method: "POST" });
    if (r.al_dia) {
      vaciar($("#avisos-recalcular"), el("li", {}, "Todo está al día: no hacía falta recalcular."));
      $("#caja-recalcular-todo").hidden = false;
    } else {
      const hecho = r.recalculados === 1 ? "1 libro recalculado." : `${r.recalculados} libros recalculados.`;
      vaciar($("#avisos-recalcular"), r.avisos.length ? r.avisos.map((a) => el("li", {}, a)) : [el("li", {}, hecho)]);
    }
  } catch (e) { vaciar($("#avisos-recalcular"), el("li", {}, e.message)); }
  terminarBarraRecalculo();
  cargarLibros();
}

// --- Textos de IA para la capa de control ---------------------------------------------------

async function anadirEjemplosIA() {
  const boton = $("#boton-ia-ejemplo");
  const estado = $("#estado-ia-ejemplo");
  boton.disabled = true;
  estado.textContent = "Añadiendo los textos de ejemplo…";
  try {
    const r = await api("/api/ia/ejemplo", { method: "POST" });
    const partes = [];
    if (r.anadidos.length) partes.push(r.anadidos.length === 1 ? "Añadido 1 texto de ejemplo." : `Añadidos ${r.anadidos.length} textos de ejemplo.`);
    if (r.ya_estaban.length) partes.push(r.ya_estaban.length === 1 ? "1 ya estaba en la base." : `${r.ya_estaban.length} ya estaban en la base.`);
    if (r.errores.length) partes.push(`No se han podido añadir: ${r.errores.join("; ")}`);
    estado.textContent = partes.join(" ");
  } catch (e) { estado.textContent = e.message; }
  boton.disabled = false;
  cargarLibros();
}

function nombreIAElegida() {
  const v = $("#cual-ia").value;
  return v === "otra" ? $("#otra-ia").value.trim() : v;
}

async function pegarTextoIA() {
  const boton = $("#boton-pegar-ia");
  const estado = $("#estado-pegar-ia");
  const texto = $("#texto-ia").value;
  const campos = [$("#texto-ia"), $("#cual-ia"), $("#otra-ia")];
  campos.forEach((c) => marcarCampo(c, "estado-pegar-ia", false));
  const fallo = (campo, mensaje) => { estado.textContent = mensaje; marcarCampo(campo, "estado-pegar-ia", true); campo.focus(); };
  if (!texto.trim()) return fallo($("#texto-ia"), "Pega primero el texto que escribió la IA.");
  if (!nombreIAElegida()) {
    const otra = $("#cual-ia").value === "otra";
    return fallo(otra ? $("#otra-ia") : $("#cual-ia"), otra ? "Escribe el nombre de la IA." : "Elige qué IA escribió el texto.");
  }
  boton.disabled = true;
  estado.textContent = "Midiendo…";
  try {
    const lb = await api("/api/ia/pegar", json({ texto, ia: nombreIAElegida(), titulo: $("#titulo-ia").value }));
    estado.textContent = `Añadido «${lb.titulo}» · ${lb.palabras_texto} palabras de ${lb.autor}.`;
    $("#texto-ia").value = "";
    $("#titulo-ia").value = "";
  } catch (e) { estado.textContent = e.message; }
  boton.disabled = false;
  cargarLibros();
}

async function entrenarDetector() {
  $("#boton-entrenar").disabled = true;
  $("#estado-entrenar").textContent = "Entrenando; puede tardar unos minutos…";
  try {
    const m = await api("/api/entrenar", { method: "POST" });
    pintarMedicion(m);
    $("#estado-entrenar").textContent = "Detector entrenado.";
    S.servidor.detector = true;
  } catch (e) { $("#estado-entrenar").textContent = e.message; }
  cargarLibros();
}

// --- Ajustes y cierre ----------------------------------------------------------------------

function actualizarEstadoClaude() {
  const completo = document.querySelector('input[name="nivel"][value="completo"]');
  const rapido = document.querySelector('input[name="nivel"][value="rapido"]');
  const sinConexion = Boolean(S.servidor.sin_conexion);
  const disponible = Boolean(S.servidor.claude) && !sinConexion;
  completo.disabled = !disponible;
  // El motivo de que «Completo» esté desactivado va asociado a la opción.
  if (disponible) completo.removeAttribute("aria-describedby"); else completo.setAttribute("aria-describedby", "sin-clave");
  if (!disponible && completo.checked) rapido.checked = true;
  $("#opcion-completo").classList.toggle("tenue", !disponible);
  const aviso = $("#sin-clave");
  aviso.textContent = sinConexion
    ? "Trabajas sin conexión: el análisis completo está desactivado (Ajustes, «Cómo trabajas»)."
    : "Falta la clave de Anthropic: el análisis completo no está disponible.";
  aviso.hidden = disponible;
}

function pintarEstadoClaves(cfg) {
  const pares = [
    ["anthropic", Boolean(cfg && cfg.anthropic)],
    ["pangram", Boolean(cfg && cfg.pangram)],
  ];
  for (const [nombre, activa] of pares) {
    const estado = $(`#estado-${nombre}`);
    estado.textContent = activa ? "Configurada" : "Sin configurar";
    estado.classList.toggle("configurada", activa);
    estado.classList.toggle("sin-configurar", !activa);
    $(`#quitar-${nombre}`).hidden = !activa;
  }
}

function pintarAvisoClavesExternas() {
  const aviso = $("#aviso-claves-externas");
  const ext = (S.servidor && S.servidor.claves_externas) || {};
  const cuales = [];
  if (ext.anthropic) cuales.push("Anthropic");
  if (ext.pangram) cuales.push("Pangram");
  if (!cuales.length) {
    aviso.hidden = true;
    aviso.textContent = "";
    return;
  }
  const sujeto = cuales.length === 2
    ? "Las claves de Anthropic y Pangram vienen"
    : `La clave de ${cuales[0]} viene`;
  aviso.textContent = `${sujeto} de un archivo .env o del entorno del sistema. Cambiarla o quitarla aquí no modifica ese archivo al reiniciar.`;
  aviso.hidden = false;
}

async function refrescarEstadoServidor() {
  try { S.servidor = await api("/api/estado"); } catch (_) { /* se queda como está */ }
  $("#aviso-demo").hidden = !S.servidor.demo;
  $("#aviso-sin-conexion").hidden = !S.servidor.sin_conexion;
  const btnCon = $("#boton-conexion");
  if (btnCon) {
    const enLinea = !S.servidor.sin_conexion;
    btnCon.setAttribute("aria-pressed", String(enLinea));
    $("#texto-conexion").textContent = enLinea ? "En línea" : "Sin conexión";
  }
  $("#version-app").textContent = S.servidor.version_texto || "";
  actualizarEstadoClaude();
  pintarAvisoClavesExternas();
  publicarEstado(); // las propuestas de reescritura de la ventana de resultados dependen de la clave de Anthropic
}

async function cargarConfiguracion() {
  const mensaje = $("#mensaje-claves");
  pintarAvisoClavesExternas();
  try {
    const cfg = await api("/api/configuracion");
    pintarEstadoClaves(cfg);
  } catch (e) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = e.message;
  }
  try {
    pintarPreferencias(await api("/api/preferencias"));
  } catch (e) {
    $("#mensaje-preferencias").className = "mensaje-claves error";
    $("#mensaje-preferencias").textContent = e.message;
  }
}

// --- Cómo trabajas y Tu estilo -------------------------------------------------------------

function pintarPreferencias(p) {
  $("#sin-conexion").checked = Boolean(p.sin_conexion);
  const select = $("#variedad");
  vaciar(select, (p.variedades || []).map((v) => el("option", { value: v.clave }, v.nombre)));
  select.value = p.variedad;
  pintarEstilo(p.estilo || []);
}

async function cambiarPreferencia(cambio) {
  const mensaje = $("#mensaje-preferencias");
  mensaje.className = "mensaje-claves";
  try {
    const p = await api("/api/preferencias", json(cambio));
    pintarPreferencias(p);
    mensaje.textContent = "sin_conexion" in cambio
      ? (p.sin_conexion ? "Trabajas sin conexión: ningún texto sale del ordenador." : "Conexión activada: el análisis completo vuelve a usar Claude.")
      : `Variedad guardada: ${p.variedad_texto}.`;
    await refrescarEstadoServidor();
  } catch (e) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = e.message;
    cargarConfiguracion();
  }
}

function pintarEstilo(estilo) {
  $("#estilo-vacio").hidden = estilo.length > 0;
  vaciar($("#lista-estilo"), estilo.map((e) => el("li", {},
    el("span", {}, e.nombre),
    " ",
    el("button", {
      type: "button", class: "boton secundario pequeno", "aria-label": `Quitar ${e.nombre} de tu estilo`,
      onclick: () => quitarDeEstilo(e),
    }, "Quitar"),
  )));
}

async function quitarDeEstilo(entrada) {
  const mensaje = $("#mensaje-estilo");
  mensaje.className = "mensaje-claves";
  try {
    const r = await api(`/api/estilo/${encodeURIComponent(entrada.id)}`, { method: "DELETE" });
    pintarEstilo(r.estilo);
    mensaje.textContent = `Quitado: ${entrada.nombre}. Volverá a marcarse en tus próximos análisis.`;
  } catch (e) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = e.message;
  }
}

// --- Condiciones y privacidad ------------------------------------------------------------

/** Pinta un documento de /api/legal con nodos y textContent: del servidor no llega HTML. */
function nodosDocumentoLegal(doc) {
  if (doc.formato === "texto") return [el("h4", {}, doc.titulo), el("pre", { class: "texto-terceros" }, doc.texto)];
  const etiquetas = { h1: "h4", h2: "h5", h3: "h6", p: "p", cita: "blockquote" };
  const partes = [];
  let lista = null;
  for (const b of doc.bloques || []) {
    if (b.tipo === "li") {
      if (!lista) { lista = el("ul", {}); partes.push(lista); }
      lista.append(el("li", {}, b.texto));
      continue;
    }
    lista = null;
    partes.push(el(etiquetas[b.tipo] || "p", {}, b.texto));
  }
  return partes;
}

async function mostrarDocumentoLegal(clave, boton) {
  const caja = $("#documento-legal");
  const error = $("#error-legal");
  error.hidden = true;
  for (const b of document.querySelectorAll("[data-legal]")) b.setAttribute("aria-pressed", String(b === boton));
  try {
    const doc = await api(`/api/legal/${encodeURIComponent(clave)}`);
    vaciar(caja, nodosDocumentoLegal(doc));
    caja.hidden = false;
    caja.focus();
  } catch (e) {
    caja.hidden = true;
    error.textContent = e.message;
    error.hidden = false;
  }
}

async function guardarClavesFormulario(e) {
  e.preventDefault();
  const entradaAnthropic = $("#clave-anthropic");
  const entradaPangram = $("#clave-pangram");
  const mensaje = $("#mensaje-claves");
  const cuerpo = {};
  if (entradaAnthropic.value.trim()) cuerpo.anthropic = entradaAnthropic.value.trim();
  if (entradaPangram.value.trim()) cuerpo.pangram = entradaPangram.value.trim();
  if (!Object.keys(cuerpo).length) {
    mensaje.className = "mensaje-claves tenue";
    mensaje.textContent = "Pega alguna clave antes de pulsar «Guardar claves».";
    return;
  }
  const boton = $("#boton-guardar-claves");
  boton.disabled = true;
  for (const campo of [entradaAnthropic, entradaPangram]) marcarCampo(campo, "mensaje-claves", false);
  mensaje.className = "mensaje-claves tenue";
  mensaje.textContent = "Guardando…";
  try {
    const cfg = await api("/api/configuracion", json(cuerpo));
    entradaAnthropic.value = "";
    entradaPangram.value = "";
    pintarEstadoClaves(cfg);
    await refrescarEstadoServidor();
    mensaje.className = "mensaje-claves estado-ok";
    mensaje.textContent = "Claves guardadas en este ordenador.";
  } catch (err) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = err.message;
    for (const campo of [entradaAnthropic, entradaPangram]) if (campo.value.trim()) marcarCampo(campo, "mensaje-claves", true);
  } finally {
    boton.disabled = false;
  }
}

async function quitarClave(cual) {
  const nombre = cual === "anthropic" ? "Anthropic" : "Pangram";
  if (!await confirmarPropio(`¿Quitar la clave de ${nombre}?`, "Podrás volver a ponerla cuando quieras en Ajustes.", "Quitar clave")) return;
  const mensaje = $("#mensaje-claves");
  const boton = $(`#quitar-${cual}`);
  boton.disabled = true;
  try {
    const cfg = await api("/api/configuracion", json({ [cual]: "" }));
    pintarEstadoClaves(cfg);
    await refrescarEstadoServidor();
    mensaje.className = "mensaje-claves tenue";
    mensaje.textContent = `Clave de ${nombre} quitada.`;
  } catch (err) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = err.message;
  } finally {
    boton.disabled = false;
  }
}

let ultimaActualizacion = null;

async function buscarActualizacion() {
  const boton = $("#boton-buscar-actualizacion");
  const instalar = $("#boton-instalar-actualizacion");
  const mensaje = $("#mensaje-actualizacion");
  const notas = $("#notas-actualizacion");
  boton.disabled = true;
  instalar.hidden = true;
  notas.hidden = true;
  mensaje.className = "mensaje-claves";
  mensaje.textContent = "Comprobando si hay una versión nueva…";
  try {
    const info = await api("/api/actualizacion");
    ultimaActualizacion = info;
    mensaje.textContent = info.mensaje || "";
    if (info.hay_actualizacion) {
      instalar.textContent = `Actualizar a ${info.version_nueva}`;
      instalar.hidden = false;
      if (info.notas) { notas.textContent = info.notas; notas.hidden = false; }
    }
  } catch (e) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = e.message;
  } finally {
    boton.disabled = false;
  }
}

async function instalarActualizacion() {
  const version = (ultimaActualizacion && ultimaActualizacion.version_nueva) || "la nueva versión";
  if (!await confirmarPropio(
    `¿Actualizar a Detectame ${version}?`,
    "Se descargará el instalador oficial y Detectame se cerrará un momento para actualizarse. Tu biblioteca y tus claves no se tocan.",
    "Actualizar ahora",
  )) return;
  const boton = $("#boton-instalar-actualizacion");
  const mensaje = $("#mensaje-actualizacion");
  boton.disabled = true;
  mensaje.className = "mensaje-claves";
  mensaje.textContent = "Descargando la actualización…";
  try {
    const r = await api("/api/actualizacion/instalar", { method: "POST" });
    mensaje.textContent = r.mensaje || "Actualizando Detectame…";
    for (const modo of ["corrector", "juez"]) clearInterval(S.sondeos[modo]);
    clearInterval(S.sondeoRecalculo);
  } catch (e) {
    mensaje.className = "mensaje-claves error";
    mensaje.textContent = e.message;
    boton.disabled = false;
  }
}

async function salirAplicacion() {
  if (!await confirmarPropio("¿Cerrar Detectame?", "Se cerrará la aplicación en este ordenador.", "Cerrar")) return;
  for (const modo of ["corrector", "juez"]) clearInterval(S.sondeos[modo]);
  try { await api("/api/salir", { method: "POST" }); } catch (_) { /* el servidor puede haberse apagado ya */ }
  enviar({ tipo: "principal-cerrada", salir: true });
  $("#vista-analisis").hidden = true;
  $("#vista-rasgos").hidden = true;
  $("#vista-alimentar").hidden = true;
  $("#vista-configuracion").hidden = true;
  $("#vista-cerrado").hidden = false;
  for (const b of document.querySelectorAll(".barra-lateral button")) b.disabled = true;
  $("#titulo-cerrado").focus(); // los botones de arriba ya no sirven: el foco va al aviso
}

// --- Rasgos de IA ------------------------------------------------------------------------

let anexoRasgos = null; // promesa de la carga, para pedirlo una sola vez

/** Un ejemplo entre comillas con lo que detecta el programa resaltado (posiciones calculadas en el servidor). */
function ejemploResaltado(ejemplo) {
  const partes = [];
  let pos = 0;
  for (const m of ejemplo.marcas) {
    if (m.inicio_js < pos) continue;
    partes.push(ejemplo.texto.slice(pos, m.inicio_js), el("mark", { class: "rasgo-marca" }, ejemplo.texto.slice(m.inicio_js, m.fin_js)));
    pos = m.fin_js;
  }
  partes.push(ejemplo.texto.slice(pos));
  return el("blockquote", { class: "rasgo-ejemplo" }, "«", partes, "»");
}

function apartadoRasgo(titulo, ...contenido) {
  return el("div", { class: "rasgo-apartado" }, el("p", { class: "rasgo-etiqueta" }, titulo), ...contenido);
}

function tarjetaRasgo(r) {
  const humano = r.en_su_lugar.startsWith("(") ? el("p", { class: "tenue" }, r.en_su_lugar)
    : el("blockquote", { class: "rasgo-humano" }, `«${r.en_su_lugar}»`);
  return el("article", { class: "caja rasgo", id: `rasgo-${r.id}`, tabindex: "-1", "aria-labelledby": `rasgo-${r.id}-titulo` },
    el("h4", { id: `rasgo-${r.id}-titulo` }, r.nombre),
    el("p", { class: "rasgo-descripcion" }, r.descripcion),
    apartadoRasgo("Por qué suena a IA", el("p", {}, r.por_que)),
    r.ejemplos.length ? apartadoRasgo(r.ejemplos.length > 1 ? "Ejemplos" : "Ejemplo", r.ejemplos.map(ejemploResaltado)) : null,
    r.en_su_lugar ? apartadoRasgo("Escrito por una persona", humano) : null,
    r.como_se_mide ? apartadoRasgo("Cómo lo mide el programa", el("p", { class: "tenue" }, r.como_se_mide)) : null);
}

function tarjetaMetrica(m) {
  return el("article", { class: "caja rasgo", id: `medida-${m.id}`, tabindex: "-1", "aria-labelledby": `medida-${m.id}-titulo` },
    el("h4", { id: `medida-${m.id}-titulo` }, m.nombre),
    apartadoRasgo("Por qué suena a IA", el("p", {}, m.por_que)),
    m.ejemplo ? apartadoRasgo("Ejemplo", el("p", { class: "rasgo-ejemplo-medida" }, m.ejemplo)) : null,
    m.como_se_mide ? apartadoRasgo("Cómo lo mide el programa", el("p", { class: "tenue" }, m.como_se_mide)) : null);
}

function indiceRasgos(titulo, entradas) {
  return el("div", {}, el("p", { class: "rasgo-etiqueta" }, titulo), el("ul", {}, entradas.map(([id, nombre]) => el("li", {},
    el("button", {
      type: "button", class: "enlace",
      onclick: () => {
        const destino = document.getElementById(id);
        if (!destino) return;
        destino.focus({ preventScroll: true }); // primero el foco: si no, cortaría el desplazamiento
        destino.scrollIntoView({ block: "start" });
      },
    }, nombre)))));
}

function pintarAnexoRasgos(a) {
  vaciar($("#rasgos-cuerpo"),
    el("p", { class: "aviso rasgos-aviso" }, a.aviso),
    el("nav", { class: "caja indice-rasgos", "aria-label": "Índice de rasgos" },
      el("h3", {}, "Índice"),
      el("div", { class: "indice-rasgos-columnas" },
        indiceRasgos("Rasgos del texto", a.rasgos.map((r) => [`rasgo-${r.id}`, r.nombre])),
        indiceRasgos("Medidas de las frases y del vocabulario", a.metricas.map((m) => [`medida-${m.id}`, m.nombre])))),
    el("section", { "aria-labelledby": "titulo-rasgos-texto" },
      el("h3", { id: "titulo-rasgos-texto", class: "rasgos-titulo" }, "Rasgos del texto"),
      el("div", { class: "rejilla-rasgos" }, a.rasgos.map(tarjetaRasgo))),
    el("section", { "aria-labelledby": "titulo-rasgos-medidas" },
      el("h3", { id: "titulo-rasgos-medidas", class: "rasgos-titulo" }, "Medidas de las frases y del vocabulario"),
      el("div", { class: "rejilla-rasgos" }, a.metricas.map(tarjetaMetrica))));
}

function cargarAnexoRasgos() {
  if (anexoRasgos) return anexoRasgos;
  anexoRasgos = api("/api/rasgos").then(pintarAnexoRasgos).catch((e) => {
    anexoRasgos = null; // se vuelve a intentar al volver a la pestaña
    vaciar($("#rasgos-cuerpo"), el("p", { class: "error", role: "alert" }, e.message));
  });
  return anexoRasgos;
}

// --- Bienvenida --------------------------------------------------------------------------
// La primera vez (sin libros y sin clave) el corrector enseña tres pasos. Se cierra y se vuelve a ver en Ajustes.

let bienvenidaPedida = false; // «Ver la bienvenida otra vez», aunque ya haya libros o clave

function verBienvenida() {
  if (bienvenidaPedida) return true;
  return Nucleo.debeVerBienvenida({
    libros: S.libros === null ? 1 : S.libros, // sin saberlo, mejor no estorbar
    claude: Boolean(S.servidor.claude),
    demo: Boolean(S.servidor.demo),
    cerrada: leer("detectame.bienvenida") === "cerrada",
  });
}

async function contarLibros() {
  try { S.libros = (await api("/api/libros")).libros.length; } catch (_) { /* sin saberlo, no se enseña */ }
}

function cerrarBienvenida() {
  guardar("detectame.bienvenida", "cerrada");
  bienvenidaPedida = false;
  $("#bienvenida").hidden = true;
  anunciar("Bienvenida cerrada. Puedes volver a verla en Ajustes.");
  const campo = $("#texto-entrada");
  (visible(campo) ? campo : $("#tab-corrector")).focus();
}

function volverABienvenida() {
  guardar("detectame.bienvenida", null);
  bienvenidaPedida = true;
  mostrarVista("corrector");
  if (informe()) $("#bienvenida").hidden = false; // con un análisis a la vista, encima de él
  $("#bienvenida").focus();
}

/** Lleva a otra sección y deja el foco en `destino` (o en su título). */
function irA(vista, destino) {
  mostrarVista(vista);
  const nodo = $(destino);
  if (nodo && visible(nodo)) nodo.focus();
}

// --- Arranque ----------------------------------------------------------------------------

function enlazar() {
  for (const b of document.querySelectorAll(".pestanas button")) b.addEventListener("click", () => mostrarVista(b.dataset.vista));
  $(".pestanas").addEventListener("keydown", (e) => {
    const botones = [...document.querySelectorAll(".pestanas button")];
    const i = botones.indexOf(document.activeElement);
    if (i < 0) return;
    const n = botones.length;
    // Barra vertical: arriba y abajo; izquierda y derecha también, por costumbre de las pestañas.
    const siguiente = (i + 1) % n, anterior = (i + n - 1) % n;
    const destino = { ArrowDown: siguiente, ArrowRight: siguiente, ArrowUp: anterior, ArrowLeft: anterior, Home: 0, End: n - 1 }[e.key];
    if (destino === undefined) return;
    e.preventDefault();
    botones[destino].focus();
    mostrarVista(botones[destino].dataset.vista);
  });
  $("#boton-buscar-actualizacion").addEventListener("click", buscarActualizacion);
  $("#boton-instalar-actualizacion").addEventListener("click", instalarActualizacion);
  $("#boton-salir").addEventListener("click", salirAplicacion);
  $("#form-claves").addEventListener("submit", guardarClavesFormulario);
  $("#quitar-anthropic").addEventListener("click", () => quitarClave("anthropic"));
  $("#quitar-pangram").addEventListener("click", () => quitarClave("pangram"));
  $("#texto-entrada").addEventListener("input", () => { limpiarError(); pedirPresupuesto(); });
  const hojaEntrada = $("#texto-entrada");
  hojaEntrada.addEventListener("dragover", (e) => { e.preventDefault(); hojaEntrada.classList.add("encima"); });
  hojaEntrada.addEventListener("dragleave", () => hojaEntrada.classList.remove("encima"));
  hojaEntrada.addEventListener("drop", (e) => {
    hojaEntrada.classList.remove("encima");
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) { e.preventDefault(); subirArchivo(f); }
  });
  for (const r of document.querySelectorAll('input[name="nivel"]')) r.addEventListener("change", pedirPresupuesto);
  $("#archivo-entrada").addEventListener("change", (e) => { if (e.target.files[0]) subirArchivo(e.target.files[0]); e.target.value = ""; });
  $("#boton-analizar").addEventListener("click", () => prepararAnalisis($("#texto-entrada").value, nivelElegido()));
  $("#boton-confirmar").addEventListener("click", () => { if (S.pendiente) lanzar(S.pendiente.texto, S.pendiente.nivel); });
  $("#boton-cancelar").addEventListener("click", () => {
    $("#confirmar").hidden = true;
    S.pendiente = null;
    // El botón pulsado se acaba de ocultar: el foco vuelve al que abrió la confirmación.
    (visible($("#entrada")) ? $("#boton-analizar") : $("#boton-reanalizar")).focus();
    anunciar("Análisis completo cancelado.");
  });
  $("#boton-reanalizar").addEventListener("click", () => prepararAnalisis(componerTexto(), informe().nivel));
  $("#boton-deshacer").addEventListener("click", deshacerCambio);
  $("#boton-nuevo").addEventListener("click", textoNuevo);
  $("#boton-inicio").addEventListener("click", () => mostrarVista("portada", false));
  $("#entrar-corrector").addEventListener("click", () => mostrarVista("corrector"));
  $("#entrar-juez").addEventListener("click", () => mostrarVista("juez"));
  $("#portada-biblioteca").addEventListener("click", () => mostrarVista("alimentar"));
  $("#portada-rasgos").addEventListener("click", () => mostrarVista("rasgos"));
  $("#portada-ajustes").addEventListener("click", () => mostrarVista("configuracion"));
  $("#boton-docx").addEventListener("click", exportarDocx);
  $("#tab-juez-uno").addEventListener("click", () => { S.subJuez = "uno"; pintarAnalisis(); });
  $("#tab-juez-lote").addEventListener("click", () => { S.subJuez = "lote"; pintarAnalisis(); });
  $("#tab-lat-pasaje").addEventListener("click", () => {
    S.tabLateral = "pasaje";
    $("#tab-lat-pasaje").setAttribute("aria-selected", "true");
    $("#tab-lat-estilo").setAttribute("aria-selected", "false");
    $("#fragmento").hidden = false;
    $("#panel-estilo-autor").hidden = true;
  });
  $("#tab-lat-estilo").addEventListener("click", () => {
    S.tabLateral = "estilo";
    $("#tab-lat-pasaje").setAttribute("aria-selected", "false");
    $("#tab-lat-estilo").setAttribute("aria-selected", "true");
    $("#fragmento").hidden = true;
    $("#panel-estilo-autor").hidden = false;
  });
  $("#carpeta-juez").addEventListener("change", (e) => { if (e.target.files.length) lanzarLoteJuez(e.target.files); e.target.value = ""; });
  $("#archivos-juez").addEventListener("change", (e) => { if (e.target.files.length) lanzarLoteJuez(e.target.files); e.target.value = ""; });
  $("#cancelar-lote-juez").addEventListener("click", () => { LOTE_JUEZ.cancelado = true; });
  $("#exportar-csv-juez").addEventListener("click", exportarCsvLoteJuez);
  $("#limpiar-lote-juez").addEventListener("click", () => { LOTE_JUEZ.filas = []; pintarTablaLoteJuez(); });
  $("#boton-pdf").addEventListener("click", () => exportarPdf());
  $("#boton-pdf-autor").addEventListener("click", () => exportarPdf("autor"));
  $("#sin-conexion").addEventListener("change", (e) => cambiarPreferencia({ sin_conexion: e.target.checked }));
  $("#boton-conexion").addEventListener("click", () => cambiarPreferencia({ sin_conexion: !S.servidor.sin_conexion }));
  $("#variedad").addEventListener("change", (e) => cambiarPreferencia({ variedad: e.target.value }));
  $("#boton-base-inicial").addEventListener("click", importarBaseInicial);
  $("#boton-quitar-base-inicial").addEventListener("click", quitarBaseInicial);
  $("#boton-ver-resultados").addEventListener("click", () => { invitarAResultados(false); abrirResultados(); });
  $("#boton-anterior").addEventListener("click", () => mover(-1));
  $("#boton-siguiente").addEventListener("click", () => mover(1));

  const texto = $("#texto");
  texto.addEventListener("click", (e) => {
    const margen = e.target.closest(".margen");
    // e.detail === 0: «clic» hecho con Intro o Espacio sobre el botón del margen.
    if (margen) { e.preventDefault(); seleccionar("g", Number(margen.dataset.grupo), false); avisarFragmento(e.detail === 0); return; }
    const marca = e.target.closest("mark.m");
    if (marca) { seleccionar("m", Number(marca.dataset.marca), false); avisarFragmento(false); }
  });
  texto.addEventListener("keydown", (e) => {
    const marca = e.target.closest && e.target.closest("mark.m");
    if (marca && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      seleccionar("m", Number(marca.dataset.marca), false);
      avisarFragmento(true);
    }
  });
  texto.addEventListener("input", () => { S.sucio = true; $("#editado").hidden = false; });
  document.addEventListener("keydown", (e) => {
    if (S.vista !== "corrector" && S.vista !== "juez") return;
    if ($("#resultado").hidden) return;
    const paso = pasoDeTecla(e);
    if (paso) mover(paso);
  });
  // Atajo para saltar los subrayados (cada uno es una parada de Tab): a la explicación del fragmento o,
  // si la columna está en la ventana Resultados, al final del texto.
  $("#saltar-subrayados").addEventListener("click", () => {
    const fragmento = $("#fragmento");
    (visible(fragmento) ? fragmento : $("#fin-texto")).focus();
  });
  const casilla = $("#atajos-jk");
  casilla.checked = atajosActivos();
  casilla.addEventListener("change", () => {
    try { localStorage.setItem(CLAVE_ATAJOS, casilla.checked ? "si" : "no"); } catch (_) { /* sin almacenamiento */ }
  });
  window.addEventListener("storage", (e) => { if (e.key === CLAVE_ATAJOS) casilla.checked = atajosActivos(); });

  $("#capa-lote").addEventListener("change", explicarCapa);
  const recoger = (input) => input.addEventListener("change", () => {
    recibirArchivos([...input.files].map((f) => ({ archivo: f, nombre: f.webkitRelativePath || f.name })));
    input.value = "";
  });
  recoger($("#elegir-archivos"));
  recoger($("#elegir-carpeta"));
  const zona = $("#zona-soltar");
  zona.addEventListener("dragover", (e) => { e.preventDefault(); zona.classList.add("encima"); });
  zona.addEventListener("dragleave", () => zona.classList.remove("encima"));
  zona.addEventListener("drop", async (e) => {
    e.preventDefault();
    zona.classList.remove("encima");
    const entradas = [...e.dataTransfer.items].map((it) => it.webkitGetAsEntry && it.webkitGetAsEntry()).filter(Boolean);
    const lista = entradas.length
      ? (await Promise.all(entradas.map(leerCarpeta))).flat()
      : [...e.dataTransfer.files].map((f) => ({ archivo: f, nombre: f.name }));
    recibirArchivos(lista);
  });
  $("#boton-alimentar").addEventListener("click", alimentarLote);
  $("#boton-descartar").addEventListener("click", descartarLote);
  $("#buscar-libros").addEventListener("input", () => { S.limiteLibros = Nucleo.LIBROS_POR_TANDA; pintarLibros(); });
  $("#boton-mas-libros").addEventListener("click", () => {
    const antes = document.querySelectorAll("#lista-libros li").length;
    S.limiteLibros = antes + Nucleo.LIBROS_POR_TANDA;
    pintarLibros();
    // El foco pasa a la primera ficha nueva, para seguir leyendo desde donde se estaba.
    const nueva = document.querySelectorAll("#lista-libros li")[antes];
    const boton = nueva && nueva.querySelector('button[data-accion="editar"]');
    if (boton) boton.focus();
  });
  $("#boton-recalcular").addEventListener("click", () => recalcular(false));
  $("#boton-recalcular-todo").addEventListener("click", () => recalcular(true));
  $("#boton-ia-ejemplo").addEventListener("click", anadirEjemplosIA);
  $("#boton-pegar-ia").addEventListener("click", pegarTextoIA);
  $("#cual-ia").addEventListener("change", () => {
    $("#caja-otra-ia").hidden = $("#cual-ia").value !== "otra";
    if (!$("#caja-otra-ia").hidden) $("#otra-ia").focus();
  });
  $("#boton-entrenar").addEventListener("click", entrenarDetector);
  $("#cerrar-bienvenida").addEventListener("click", cerrarBienvenida);
  $("#ver-bienvenida").addEventListener("click", volverABienvenida);
  $("#bienvenida-texto").addEventListener("click", () => {
    const campo = $("#texto-entrada");
    if (visible(campo)) { document.querySelector('input[name="nivel"][value="rapido"]').checked = true; campo.focus(); }
    else $("#boton-nuevo").focus();
  });
  $("#bienvenida-biblioteca").addEventListener("click", () => irA("alimentar", "#titulo-alimentar"));
  $("#bienvenida-ajustes").addEventListener("click", () => irA("configuracion", "#clave-anthropic"));
  for (const t of ["#titulo-alimentar", "#titulo-configuracion", "#titulo-rasgos"]) $(t).setAttribute("tabindex", "-1");
  // «Estado de la base» abierto o plegado: se recuerda en este ordenador.
  const estadoBase = $("#estado-base");
  estadoBase.open = leer("detectame.estado-base") === "abierto";
  estadoBase.addEventListener("toggle", () => guardar("detectame.estado-base", estadoBase.open ? "abierto" : null));
  for (const b of document.querySelectorAll("[data-legal]")) {
    b.addEventListener("click", () => mostrarDocumentoLegal(b.dataset.legal, b));
  }
}

async function arrancar() {
  enlazar();
  abrirCanal();
  rellenarCapas();
  await refrescarEstadoServidor();
  for (const modo of ["corrector", "juez"]) {
    const id = leer(clave_tarea(modo));
    if (id) { S.tareas[modo] = id; sondear(modo); }
  }
  // La primera vez se abre en el corrector con la bienvenida (antes se abría en las claves).
  await contarLibros();
  // Si hay un análisis en curso, volvemos a su vista; si no, abrimos siempre la pantalla de entrada.
  const enCurso = S.tareas.corrector ? "corrector" : (S.tareas.juez ? "juez" : null);
  mostrarVista(enCurso || "portada", false);
}

arrancar();
