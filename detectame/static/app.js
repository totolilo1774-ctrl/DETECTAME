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
  pilaDeshacer: [], // instantáneas previas al aplicar alternativas en modo corrector
  aplicando: false, // evita races si se pulsa varias veces Aplicar
  avisoFragmento: null, // aviso para el panel del fragmento cuando no hay nada elegido
};

const clave_tarea = (modo) => `detectame.tarea.${modo}`;
const informe = () => S.informes[S.vista];

// --- Pestañas ----------------------------------------------------------------------------

function mostrarVista(vista, recordar = true) {
  capturarEdicion();
  S.vista = vista;
  for (const b of document.querySelectorAll(".pestanas button")) b.setAttribute("aria-selected", String(b.dataset.vista === vista));
  const esAnalisis = vista === "corrector" || vista === "juez";
  $("#vista-analisis").hidden = !esAnalisis;
  $("#vista-rasgos").hidden = vista !== "rasgos";
  $("#vista-alimentar").hidden = vista !== "alimentar";
  $("#vista-configuracion").hidden = vista !== "configuracion";
  $("#aviso-uso-juez").hidden = vista !== "juez";
  if (recordar) guardar("detectame.vista", vista);
  if (esAnalisis) R.vista = vista;
  if (vista === "alimentar") { cargarLibros(); if (!S.sondeoRecalculo) seguirRecalculo(); }
  else if (vista === "configuracion") cargarConfiguracion();
  else if (vista === "rasgos") cargarAnexoRasgos();
  else pintarAnalisis();
}

function pintarAnalisis() {
  const enCurso = S.tareas[S.vista] && !S.informes[S.vista];
  $("#entrada").hidden = Boolean(enCurso || informe());
  $("#progreso").hidden = !enCurso;
  $("#resultado").hidden = !informe();
  $("#confirmar").hidden = true;
  if (informe()) pintarResultado();
  else publicarEstado();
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
}

async function prepararAnalisis(texto, nivel) {
  $("#error-entrada").hidden = true;
  if (nivel === "rapido") return lanzar(texto, nivel);
  try {
    const p = await api("/api/presupuesto", json({ texto, nivel }));
    S.pendiente = { texto, nivel };
    $("#confirmar-texto").textContent = `Análisis completo: ${p.resumen}. ${p.aviso}`;
    $("#confirmar").hidden = false;
    $("#boton-confirmar").focus();
  } catch (e) { mostrarError(e.message); }
}

async function lanzar(texto, nivel) {
  const modo = S.vista;
  $("#confirmar").hidden = true;
  try {
    const r = await api("/api/analizar", json({ texto, modo, nivel }));
    S.tareas[modo] = r.tarea;
    S.informes[modo] = null;
    S.ediciones[modo] = {};
    if (modo === "corrector") S.pilaDeshacer = [];
    if (S.pintado && S.pintado.modo === modo) S.sucio = false;
    guardar(clave_tarea(modo), r.tarea);
    $("#texto-entrada").value = texto;
    $("#progreso-texto").textContent = "Preparando el análisis…";
    $("#progreso-barra").value = 0;
    pintarAnalisis();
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
        $("#progreso-texto").textContent = t.hecho
          ? `Analizando: bloque ${t.hecho} de ${t.total}. Puedes cerrar la pestaña; el análisis sigue y se recupera al volver.`
          : `Analizando ${t.total === 1 ? "1 bloque" : `${t.total} bloques`}…`;
        $("#progreso-barra").max = t.total || 1;
        $("#progreso-barra").value = t.hecho;
      }
      return;
    }
    clearInterval(S.sondeos[modo]);
    if (t.estado === "hecho") {
      S.informes[modo] = t.informe;
      if (S.vista === modo) {
        S.capitulo = 0; S.seleccion = null; S.puntero = -1; S.avisoFragmento = null;
        pintarAnalisis();
        // Los resultados salen en su propia ventana; si ya está abierta en el navegador, le basta el aviso del canal.
        if (recienLanzado && (!R.abierta || enVentanaPropia())) abrirResultados();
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
  $("#error-pdf").hidden = true;
  $("#error-pdf").textContent = "";
  const botonDeshacer = $("#boton-deshacer");
  botonDeshacer.hidden = juez;
  botonDeshacer.disabled = S.pilaDeshacer.length === 0;
  $("#editado").hidden = !hayEdiciones();
  pintarResumen(inf);
  vaciar($("#veredicto-cuerpo"), nodosVeredicto(inf, S.vista));
  pintarIndice(inf);
  S.sospechosos = listaSospechosos(inf);
  pintarCapitulo(S.capitulo);
  pintarPruebas(inf, juez);
  pintarSueltas(inf);
  if (S.seleccion) seleccionar(S.seleccion.tipo, S.seleccion.id, false);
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

const solapa = (a, b, c, d) => a < d && c < b;

/** Párrafos [inicio, fin) dentro de [a, b), con las posiciones del texto completo. */
function parrafos(texto, a, b) {
  const trozos = [];
  const separador = /\n[ \t]*\n\s*/g;
  const tramo = texto.slice(a, b);
  let desde = 0, m;
  const anadir = (x, y) => {
    while (x < y && /\s/.test(tramo[x])) x++;
    while (y > x && /\s/.test(tramo[y - 1])) y--;
    if (y > x) trozos.push([a + x, a + y]);
  };
  while ((m = separador.exec(tramo)) !== null) { anadir(desde, m.index); desde = m.index + m[0].length; }
  anadir(desde, tramo.length);
  return trozos;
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
    const div = el("div", { class: `parrafo${clase}` });
    if (grupo && !conMargen.has(grupo.id)) {
      conMargen.add(grupo.id);
      div.append(el("button", {
        type: "button", class: `margen${clase}`, contenteditable: "false", dataset: { grupo: grupo.id },
        "aria-pressed": "false", title: "Detector propio: probabilidad de IA de este grupo de párrafos",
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

function segmentos(texto, a, b, marcas) {
  const aqui = marcas.filter((m) => solapa(a, b, m.inicio, m.fin));
  const cortes = new Set([a, b]);
  for (const m of aqui) { cortes.add(Math.max(a, m.inicio)); cortes.add(Math.min(b, m.fin)); }
  const orden = [...cortes].sort((x, y) => x - y);
  const salida = [];
  for (let k = 0; k < orden.length - 1; k++) {
    const x = orden[k], y = orden[k + 1];
    const trozo = texto.slice(x, y);
    const encima = aqui.filter((m) => m.inicio <= x && y <= m.fin);
    if (!encima.length) { salida.push(trozo); continue; }
    // Manda el hallazgo sobre la cifra suelta; entre iguales, el más concreto.
    encima.sort((p, q) => (p.tipo === "hallazgo" ? 0 : 1) - (q.tipo === "hallazgo" ? 0 : 1) || (p.fin - p.inicio) - (q.fin - q.inicio));
    const m = encima[0];
    salida.push(el("mark", {
      class: `m i${m.intensidad} ${m.estilo}`, dataset: { marca: m.id }, tabindex: "0", role: "button",
      title: m.solo_claude ? "Solo Claude" : m.tipo === "evidencia" ? "Cifras fuera de lo normal" : null,
    }, trozo));
  }
  return salida;
}

function seleccionar(tipo, id, desplazar = true) {
  const inf = informe();
  const obj = tipo === "m" ? inf.marcas[id] : inf.grupos[id];
  if (!obj) return;
  S.seleccion = { tipo, id };
  S.avisoFragmento = null;
  S.puntero = S.sospechosos.findIndex((s) => s.tipo === tipo && s.id === id);
  if (obj.capitulo !== S.capitulo) pintarCapitulo(obj.capitulo);
  marcarActiva();
  pintarFragmento(inf, tipo, obj);
  actualizarNavegacion();
  publicarSeleccion();
  if (desplazar) {
    const objetivo = tipo === "m" ? document.querySelector(`mark[data-marca="${id}"]`) : document.querySelector(`.margen[data-grupo="${id}"]`);
    if (objetivo) objetivo.scrollIntoView({ block: "center", behavior: "smooth" });
  }
}

function marcarActiva() {
  document.querySelectorAll("mark.activa").forEach((n) => n.classList.remove("activa"));
  document.querySelectorAll('.margen[aria-pressed="true"]').forEach((n) => n.setAttribute("aria-pressed", "false"));
  if (!S.seleccion) return;
  if (S.seleccion.tipo === "m") document.querySelectorAll(`mark[data-marca="${S.seleccion.id}"]`).forEach((n) => n.classList.add("activa"));
  else document.querySelectorAll(`.margen[data-grupo="${S.seleccion.id}"]`).forEach((n) => n.setAttribute("aria-pressed", "true"));
}

/** Lo que el humanizador hace en esta ventana; la de resultados lo pide por el canal (ver «Ventana de resultados»). */
const accionesHumanizador = () => ({
  claude: Boolean(S.servidor.claude),
  pedir: pedirAlternativas,
  aplicar: aplicarAlternativa,
});

function pintarFragmento(inf, tipo, obj) {
  vaciar($("#fragmento-cuerpo"), nodosFragmento(inf, tipo, obj, S.vista, (o) => crearBloqueHumanizador(o, accionesHumanizador())));
}

const capituloEditado = () => S.sucio || S.ediciones.corrector[S.capitulo] !== undefined;

/** Pide alternativas para el fragmento. Devuelve null si mientras tanto ha cambiado el análisis. */
async function pedirAlternativas(obj) {
  if (S.aplicando) return null;
  if (capituloEditado()) throw avisoError("Has editado este capítulo a mano: pulsa «Reanalizar» antes de pedir alternativas.");
  const inf = informe();
  if (!inf) return null;
  const res = await api("/api/humanizar", json({ texto: inf.texto, inicio: obj.inicio, fin: obj.fin, modo: "corrector" }));
  return informe() === inf ? res : null;
}

function encontrarBloqueParaReanalizar(inf, inicio, fin) {
  const cap = inf.capitulos[S.capitulo];
  const grupos = inf.grupos.filter((g) => solapa(g.inicio, g.fin, inicio, fin));
  if (grupos.length) {
    return [
      Math.min(inicio, ...grupos.map((g) => g.inicio)),
      Math.max(fin, ...grupos.map((g) => g.fin)),
    ];
  }
  const ps = parrafos(inf.texto, cap.tramo.inicio, cap.tramo.fin);
  const tocados = ps.filter(([pa, pb]) => solapa(pa, pb, inicio, fin));
  if (tocados.length) return [Math.min(tocados[0][0], inicio), Math.max(tocados[tocados.length - 1][1], fin)];
  return [inicio, fin];
}

function desplazarRango(obj, corte, delta) {
  if (obj.inicio >= corte) obj.inicio += delta;
  if (obj.fin >= corte) obj.fin += delta;
}

function capituloDePosicion(inf, pos) {
  for (let i = 0; i < inf.capitulos.length; i++) {
    const t = inf.capitulos[i].tramo;
    if (t.inicio <= pos && pos < t.fin) return i;
  }
  return Math.max(0, inf.capitulos.length - 1);
}

/** Recuenta los hallazgos de cada capítulo. Los porcentajes no se calculan aquí: los rehace el servidor. */
function contarHallazgos(inf) {
  inf.capitulos.forEach((cap, i) => {
    cap.hallazgos = inf.marcas.filter((m) => m.capitulo === i && m.tipo === "hallazgo").length;
  });
}

/** Pide al servidor los porcentajes de los capítulos y del libro tras un cambio (cuenta las palabras y
 * decide la categoría con las mismas reglas que el análisis). Devuelve un aviso si no ha podido. */
async function recomponerCifras(inf) {
  try {
    const r = await api("/api/recomponer", json({
      texto: inf.texto,
      capitulos: inf.capitulos.map((c) => ({ inicio: c.tramo.inicio, fin: c.tramo.fin, titulo: c.titulo || "" })),
      grupos: inf.grupos.map((g) => ({ inicio: g.inicio, fin: g.fin, probabilidad: g.probabilidad })),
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
  if (capituloEditado()) throw avisoError("Has editado este capítulo a mano: pulsa «Reanalizar» antes de aplicar alternativas.");

  S.aplicando = true;

  // Instantánea previa (incluye ediciones de otros capítulos).
  S.pilaDeshacer.push({
    informe: JSON.parse(JSON.stringify(inf)),
    ediciones: { ...S.ediciones.corrector },
    capitulo: S.capitulo,
    seleccion: S.seleccion ? { ...S.seleccion } : null,
  });

  const [bloqueIni, bloqueFinAntes] = encontrarBloqueParaReanalizar(inf, inicio, fin);
  const delta = textoNuevo.length - (fin - inicio);

  // 1. Eliminar primero todo lo que solapa con el bloque antes de desplazar índices.
  inf.marcas = inf.marcas.filter((m) => !solapa(m.inicio, m.fin, bloqueIni, bloqueFinAntes));
  inf.grupos = inf.grupos.filter((g) => !solapa(g.inicio, g.fin, bloqueIni, bloqueFinAntes));
  inf.hallazgos = (inf.hallazgos || []).filter((h) => !solapa(h.tramo.inicio, h.tramo.fin, bloqueIni, bloqueFinAntes));
  inf.predicciones = (inf.predicciones || []).filter((p) => !solapa(p.tramo.inicio, p.tramo.fin, bloqueIni, bloqueFinAntes));
  inf.evidencias = (inf.evidencias || []).filter((e) => !solapa(e.tramo.inicio, e.tramo.fin, bloqueIni, bloqueFinAntes));
  inf.ventanas = (inf.ventanas || []).filter((v) => !solapa(v.inicio, v.fin, bloqueIni, bloqueFinAntes));

  // 2. Sustituir el texto y desplazar los elementos posteriores al bloque.
  inf.texto = inf.texto.slice(0, inicio) + textoNuevo + inf.texto.slice(fin);
  const bloqueFinDespues = bloqueFinAntes + delta;

  for (const c of inf.capitulos) {
    desplazarRango(c.tramo, fin, delta);
    c.tramo.texto = inf.texto.slice(c.tramo.inicio, c.tramo.fin);
  }
  for (const m of inf.marcas) desplazarRango(m, bloqueFinAntes, delta);
  for (const g of inf.grupos) desplazarRango(g, bloqueFinAntes, delta);
  for (const h of inf.hallazgos) desplazarRango(h.tramo, bloqueFinAntes, delta);
  for (const p of inf.predicciones) desplazarRango(p.tramo, bloqueFinAntes, delta);
  for (const e of inf.evidencias) desplazarRango(e.tramo, bloqueFinAntes, delta);
  for (const v of inf.ventanas) desplazarRango(v, bloqueFinAntes, delta);

  inf.marcas.forEach((m, i) => { m.id = i; m.capitulo = capituloDePosicion(inf, m.inicio); });
  inf.grupos.forEach((g, i) => { g.id = i; g.capitulo = capituloDePosicion(inf, g.inicio); });
  contarHallazgos(inf);
  informeCambiado(inf); // las posiciones ya no valen para la ventana de resultados

  try {
    const bloqueTexto = inf.texto.slice(bloqueIni, bloqueFinDespues);
    const re = await api("/api/reanalizar_bloque", json({
      texto: bloqueTexto,
      modo: "corrector",
      nivel: inf.nivel,
    }));
    if (informe() !== inf) return;

    const nuevasMarcas = (re.marcas || []).map((m) => ({
      ...m,
      inicio: m.inicio + bloqueIni,
      fin: m.fin + bloqueIni,
      capitulo: capituloDePosicion(inf, m.inicio + bloqueIni),
    }));
    const nuevosGrupos = (re.grupos || []).map((g) => ({
      ...g,
      inicio: g.inicio + bloqueIni,
      fin: g.fin + bloqueIni,
      capitulo: capituloDePosicion(inf, g.inicio + bloqueIni),
    }));
    inf.marcas = inf.marcas.concat(nuevasMarcas).sort((a, b) => a.inicio - b.inicio || b.fin - a.fin);
    inf.marcas.forEach((m, i) => { m.id = i; m.capitulo = capituloDePosicion(inf, m.inicio); });

    inf.grupos = inf.grupos.concat(nuevosGrupos).sort((a, b) => a.inicio - b.inicio);
    inf.grupos.forEach((g, i) => { g.id = i; g.capitulo = capituloDePosicion(inf, g.inicio); });

    contarHallazgos(inf);
    const avisoCifras = await recomponerCifras(inf);
    if (informe() !== inf) return;
    informeCambiado(inf);
    const grupoActual = inf.grupos.find((g) => solapa(g.inicio, g.fin, inicio, inicio + textoNuevo.length));
    S.seleccion = grupoActual ? { tipo: "g", id: grupoActual.id } : null;
    S.avisoFragmento = [re.aviso, avisoCifras].filter(Boolean).join(" ") || null;
    pintarResultado();
  } catch (e) {
    if (informe() !== inf) return;
    S.seleccion = null;
    const avisoCifras = await recomponerCifras(inf); // el tramo cambiado ya no tiene cifras propias
    if (informe() !== inf) return;
    informeCambiado(inf);
    S.avisoFragmento = [`Cambio aplicado, pero no se pudo reanalizar el tramo: ${e.message}`, avisoCifras].filter(Boolean).join(" ");
    pintarResultado();
  } finally {
    S.aplicando = false;
  }
}

function deshacerCambio() {
  if (S.aplicando || !S.pilaDeshacer.length || S.vista !== "corrector") return;
  const previo = S.pilaDeshacer.pop();
  S.informes.corrector = previo.informe;
  S.ediciones.corrector = { ...(previo.ediciones || {}) };
  S.capitulo = previo.capitulo;
  S.seleccion = previo.seleccion;
  S.sucio = false;
  pintarResultado();
}

function actualizarNavegacion() {
  const n = S.sospechosos.length;
  $("#boton-anterior").disabled = n === 0 || S.puntero === 0;
  $("#boton-siguiente").disabled = n === 0 || S.puntero >= n - 1;
}

function mover(paso) {
  const n = S.sospechosos.length;
  if (!n) return;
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
  $("#fragmento").focus({ preventScroll: true });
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
  const ediciones = S.ediciones[S.vista];
  let texto = inf.texto;
  // De atrás adelante, para que las posiciones de los capítulos anteriores sigan valiendo.
  for (let i = inf.capitulos.length - 1; i >= 0; i--) {
    if (ediciones[i] === undefined) continue;
    const t = inf.capitulos[i].tramo;
    texto = texto.slice(0, t.inicio) + ediciones[i] + texto.slice(t.fin);
  }
  return texto;
}

function leerPintado() {
  const contenedor = $("#texto");
  contenedor.classList.add("componiendo");
  const margenes = [...contenedor.querySelectorAll(".margen")];
  margenes.forEach((m) => { m.hidden = true; });
  const nuevo = contenedor.innerText.replace(/ /g, " ").replace(/\n{3,}/g, "\n\n").trim();
  margenes.forEach((m) => { m.hidden = false; });
  contenedor.classList.remove("componiendo");
  return nuevo;
}

function textoNuevo() {
  const inf = informe();
  if (inf) $("#texto-entrada").value = componerTexto();
  S.informes[S.vista] = null;
  S.tareas[S.vista] = null;
  S.seleccion = null;
  S.avisoFragmento = null;
  S.ediciones[S.vista] = {};
  if (S.vista === "corrector") S.pilaDeshacer = [];
  S.sucio = false;
  guardar(clave_tarea(S.vista), null);
  pintarAnalisis();
  pedirPresupuesto();
  $("#texto-entrada").focus();
}

async function exportarPdf() {
  const inf = informe();
  if (!inf || S.vista !== "juez") return;
  await descargarPdf(inf, $("#boton-pdf"), $("#error-pdf"));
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

async function cargarLibros() {
  let d;
  try { d = await api("/api/libros"); } catch (e) { $("#motivo-entrenar").textContent = e.message; return; }
  vaciar($("#tabla-libros tbody"), d.libros.map(filaLibro));
  $("#sin-libros").hidden = d.libros.length > 0;
  vaciar($("#palabras-capa"),
    CAPAS.flatMap(([id, nombre]) => [el("dt", {}, nombre), el("dd", {}, d.palabras_por_capa_texto[id])]),
    el("dt", { class: "total" }, "Español original"), el("dd", { class: "total" }, d.palabras_originales_texto));
  $("#aviso-base").hidden = !d.aviso_base;
  $("#aviso-base").textContent = d.aviso_base || "";
  vaciar($("#avisos-apertura"), d.avisos_apertura.map((a) => el("li", {}, a)));
  $("#linea-ia").textContent = d.linea_ia || "";
  pintarMedicion(d.medicion);
  $("#boton-entrenar").disabled = !d.puede_entrenar;
  $("#motivo-entrenar").textContent = d.puede_entrenar ? "" : `Para entrenar: ${minusculaInicial(d.motivo_entrenar)}`;
  $("#reentrenar").hidden = !d.necesita_reentreno;
}

function pintarMedicion(m) {
  if (!m) { vaciar($("#medicion"), el("p", { class: "tenue" }, "Sin entrenar.")); return; }
  const r = m.resumen;
  vaciar($("#medicion"), el("dl", { class: "medicion" },
    el("dt", {}, "Aciertos"), el("dd", {}, r.aciertos),
    el("dt", {}, "Párrafos humanos tomados por IA"), el("dd", {}, r.falsos_positivos_humanos),
    el("dt", {}, "De tus libros tomados por IA"), el("dd", {}, r.falsos_positivos_propios),
    el("dt", {}, "Aciertos sobre IA"), el("dd", {}, r.aciertos_ia)),
    el("p", { class: "tenue" }, `Entrenado el ${m.fecha_texto}, con ${m.palabras_base_texto} palabras.`));
}

function filaLibro(lb) {
  const tr = el("tr", {},
    el("td", {}, lb.titulo), el("td", {}, lb.autor), el("td", {}, lb.anio_texto), el("td", {}, lb.capa_texto),
    el("td", { class: "num" }, lb.palabras_texto),
    el("td", { class: "acciones" },
      el("button", { type: "button", class: "boton secundario pequeno", onclick: () => editarLibro(lb, tr) }, "Editar"),
      " ",
      el("button", { type: "button", class: "boton secundario pequeno", onclick: () => quitarLibro(lb) }, "Quitar")));
  return tr;
}

/** Corrige autor, título y año de un libro de la lista. En la capa de IA, el «autor» es la IA que lo escribió. */
function editarLibro(lb, tr) {
  const ia = lb.capa === "ia_control";
  const titulo = el("input", { type: "text", value: lb.titulo, "aria-label": "Título" });
  const autor = el("input", {
    type: "text", value: lb.autor === "Autor desconocido" ? "" : lb.autor,
    placeholder: ia ? "Qué IA lo escribió: ChatGPT, Gemini…" : "Autor", "aria-label": ia ? "IA que lo escribió" : "Autor",
  });
  const anio = el("input", { type: "text", inputmode: "numeric", value: lb.anio ?? "", "aria-label": "Año", size: "6" });
  const error = el("span", { class: "estado-error" });
  const guardar = async () => {
    try {
      await api(`/api/libros/${lb.id}`, { ...json({ autor: autor.value, titulo: titulo.value, anio: anio.value }), method: "PATCH" });
      cargarLibros();
    } catch (e) { error.textContent = e.message; }
  };
  vaciar(tr,
    el("td", {}, titulo), el("td", {}, autor), el("td", {}, anio), el("td", {}, lb.capa_texto),
    el("td", { class: "num" }, lb.palabras_texto),
    el("td", { class: "acciones" },
      el("button", { type: "button", class: "boton pequeno", onclick: guardar }, "Guardar"), " ",
      el("button", { type: "button", class: "boton secundario pequeno", onclick: () => cargarLibros() }, "Cancelar"), error));
  (ia ? autor : titulo).focus();
}

async function quitarLibro(lb) {
  if (!window.confirm(`¿Quitar «${lb.titulo}» de la base? También se borra su copia de la biblioteca.`)) return;
  try { await api(`/api/libros/${lb.id}`, { method: "DELETE" }); } catch (e) { window.alert(e.message); }
  cargarLibros();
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
  if (!texto.trim()) { estado.textContent = "Pega primero el texto que escribió la IA."; $("#texto-ia").focus(); return; }
  if (!nombreIAElegida()) {
    estado.textContent = $("#cual-ia").value === "otra" ? "Escribe el nombre de la IA." : "Elige qué IA escribió el texto.";
    ($("#cual-ia").value === "otra" ? $("#otra-ia") : $("#cual-ia")).focus();
    return;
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

// --- Configuración y cierre --------------------------------------------------------------

function actualizarEstadoClaude() {
  const completo = document.querySelector('input[name="nivel"][value="completo"]');
  const rapido = document.querySelector('input[name="nivel"][value="rapido"]');
  const disponible = Boolean(S.servidor.claude);
  completo.disabled = !disponible;
  if (!disponible && completo.checked) rapido.checked = true;
  $("#opcion-completo").classList.toggle("tenue", !disponible);
  $("#sin-clave").hidden = disponible;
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
  } finally {
    boton.disabled = false;
  }
}

async function quitarClave(cual) {
  const nombre = cual === "anthropic" ? "Anthropic" : "Pangram";
  if (!window.confirm(`¿Quitar la clave de ${nombre}?`)) return;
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

async function salirAplicacion() {
  if (!window.confirm("¿Cerrar Detectame?")) return;
  for (const modo of ["corrector", "juez"]) clearInterval(S.sondeos[modo]);
  try { await api("/api/salir", { method: "POST" }); } catch (_) { /* el servidor puede haberse apagado ya */ }
  enviar({ tipo: "principal-cerrada", salir: true });
  $("#vista-analisis").hidden = true;
  $("#vista-rasgos").hidden = true;
  $("#vista-alimentar").hidden = true;
  $("#vista-configuracion").hidden = true;
  $("#vista-cerrado").hidden = false;
  for (const b of document.querySelectorAll(".cabecera button")) b.disabled = true;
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

// --- Arranque ----------------------------------------------------------------------------

function enlazar() {
  for (const b of document.querySelectorAll(".pestanas button")) b.addEventListener("click", () => mostrarVista(b.dataset.vista));
  $(".pestanas").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const botones = [...document.querySelectorAll(".pestanas button")];
    const i = botones.indexOf(document.activeElement);
    const j = (i + (e.key === "ArrowRight" ? 1 : botones.length - 1)) % botones.length;
    botones[j].focus();
    mostrarVista(botones[j].dataset.vista);
  });
  $("#boton-salir").addEventListener("click", salirAplicacion);
  $("#form-claves").addEventListener("submit", guardarClavesFormulario);
  $("#quitar-anthropic").addEventListener("click", () => quitarClave("anthropic"));
  $("#quitar-pangram").addEventListener("click", () => quitarClave("pangram"));
  $("#texto-entrada").addEventListener("input", pedirPresupuesto);
  for (const r of document.querySelectorAll('input[name="nivel"]')) r.addEventListener("change", pedirPresupuesto);
  $("#archivo-entrada").addEventListener("change", (e) => { if (e.target.files[0]) subirArchivo(e.target.files[0]); e.target.value = ""; });
  $("#boton-analizar").addEventListener("click", () => prepararAnalisis($("#texto-entrada").value, nivelElegido()));
  $("#boton-confirmar").addEventListener("click", () => { if (S.pendiente) lanzar(S.pendiente.texto, S.pendiente.nivel); });
  $("#boton-cancelar").addEventListener("click", () => { $("#confirmar").hidden = true; S.pendiente = null; });
  $("#boton-reanalizar").addEventListener("click", () => prepararAnalisis(componerTexto(), informe().nivel));
  $("#boton-deshacer").addEventListener("click", deshacerCambio);
  $("#boton-nuevo").addEventListener("click", textoNuevo);
  $("#boton-pdf").addEventListener("click", exportarPdf);
  $("#boton-ver-resultados").addEventListener("click", abrirResultados);
  $("#boton-anterior").addEventListener("click", () => mover(-1));
  $("#boton-siguiente").addEventListener("click", () => mover(1));

  const texto = $("#texto");
  texto.addEventListener("click", (e) => {
    const margen = e.target.closest(".margen");
    if (margen) { e.preventDefault(); seleccionar("g", Number(margen.dataset.grupo), false); return; }
    const marca = e.target.closest("mark.m");
    if (marca) seleccionar("m", Number(marca.dataset.marca), false);
  });
  texto.addEventListener("keydown", (e) => {
    const marca = e.target.closest && e.target.closest("mark.m");
    if (marca && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); seleccionar("m", Number(marca.dataset.marca), false); }
  });
  texto.addEventListener("input", () => { S.sucio = true; $("#editado").hidden = false; });
  document.addEventListener("keydown", (e) => {
    if (S.vista !== "corrector" && S.vista !== "juez") return;
    if (e.target.closest && e.target.closest("textarea, input, select, [contenteditable='true']")) return;
    if (e.key === "j") mover(1);
    if (e.key === "k") mover(-1);
  });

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
  $("#boton-recalcular").addEventListener("click", () => recalcular(false));
  $("#boton-recalcular-todo").addEventListener("click", () => recalcular(true));
  $("#boton-ia-ejemplo").addEventListener("click", anadirEjemplosIA);
  $("#boton-pegar-ia").addEventListener("click", pegarTextoIA);
  $("#cual-ia").addEventListener("change", () => {
    $("#caja-otra-ia").hidden = $("#cual-ia").value !== "otra";
    if (!$("#caja-otra-ia").hidden) $("#otra-ia").focus();
  });
  $("#boton-entrenar").addEventListener("click", entrenarDetector);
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
  const vista = leer("detectame.vista");
  if (!S.servidor.demo && !S.servidor.claude && !vista) {
    mostrarVista("configuracion", false);
  } else {
    mostrarVista(["corrector", "juez", "rasgos", "alimentar", "configuracion"].includes(vista) ? vista : "corrector");
  }
}

arrancar();
