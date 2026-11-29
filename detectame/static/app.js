/* Detectame — página. Sin dependencias externas.
 * El texto del autor nunca pasa por innerHTML: todo se construye con nodos y textContent.
 * Las cifras llegan ya redactadas del servidor (detectame/vista.py); aquí no se formatea ningún número. */
"use strict";

const $ = (sel) => document.querySelector(sel);

function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (clave === "class") nodo.className = valor;
    else if (clave === "dataset") Object.assign(nodo.dataset, valor);
    else if (clave.startsWith("on")) nodo.addEventListener(clave.slice(2), valor);
    else nodo.setAttribute(clave, valor === true ? "" : valor);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return nodo;
}

function vaciar(nodo, ...hijos) {
  nodo.replaceChildren(...hijos.flat().filter((h) => h !== null && h !== undefined && h !== false));
}

async function api(url, opciones = {}) {
  const respuesta = await fetch(url, opciones);
  if (respuesta.status === 204) return null;
  let datos = null;
  try { datos = await respuesta.json(); } catch (_) { /* sin cuerpo JSON */ }
  if (!respuesta.ok) {
    const error = new Error((datos && datos.error) || "El servidor no responde como debería.");
    error.estado = respuesta.status;
    throw error;
  }
  return datos;
}

const json = (cuerpo) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });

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
  $("#vista-alimentar").hidden = vista !== "alimentar";
  $("#vista-configuracion").hidden = vista !== "configuracion";
  if (recordar) guardar("detectame.vista", vista);
  if (vista === "alimentar") cargarLibros();
  else if (vista === "configuracion") cargarConfiguracion();
  else pintarAnalisis();
}

function pintarAnalisis() {
  const enCurso = S.tareas[S.vista] && !S.informes[S.vista];
  $("#entrada").hidden = Boolean(enCurso || informe());
  $("#progreso").hidden = !enCurso;
  $("#resultado").hidden = !informe();
  $("#confirmar").hidden = true;
  if (informe()) pintarResultado();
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
    sondear(modo);
  } catch (e) { mostrarError(e.message); }
}

function sondear(modo) {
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
      if (S.vista === modo) { S.capitulo = 0; S.seleccion = null; S.puntero = -1; pintarAnalisis(); }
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
  pintarVeredicto(inf);
  pintarIndice(inf);
  S.sospechosos = [
    ...inf.marcas.map((m) => ({ tipo: "m", id: m.id, inicio: m.inicio, capitulo: m.capitulo })),
    ...inf.grupos.filter((g) => g.intensidad >= 2).map((g) => ({ tipo: "g", id: g.id, inicio: g.inicio, capitulo: g.capitulo })),
  ].sort((a, b) => a.inicio - b.inicio || (a.tipo === "g" ? -1 : 1));
  pintarCapitulo(S.capitulo);
  pintarPruebas(inf, juez);
  pintarSueltas(inf);
  if (S.seleccion) seleccionar(S.seleccion.tipo, S.seleccion.id, false);
  else vaciar($("#fragmento-cuerpo"), el("p", { class: "tenue" }, textoSinSeleccion(inf)));
  actualizarNavegacion();
}

/** Qué decir en el panel del fragmento cuando no hay nada elegido. */
function textoSinSeleccion(inf) {
  if (S.sospechosos.length) return "Pulsa un subrayado o un porcentaje del margen para ver por qué.";
  const basePequena = inf.avisos.some((a) => a.startsWith("Base de referencia pequeña"));
  if (basePequena) {
    return "No hay ningún fragmento señalado, pero eso aún no significa nada: con la base de referencia casi vacía no hay con qué comparar. "
      + "Alimenta la base en «Alimentar» o lanza el análisis completo.";
  }
  return "No hay ningún fragmento señalado en este texto.";
}

function pintarResumen(inf) {
  const r = inf.resumen_libro;
  const caja = $("#resumen-libro");
  const libro = inf.capitulos.length > 1;
  caja.hidden = !(libro || r.rasgos_frecuentes.length);
  if (caja.hidden) return;
  const partes = [el("h3", {}, libro ? "Resumen del libro" : "Resumen"), el("p", { class: "resumen-veredicto" }, r.veredicto_texto)];
  if (libro && r.capitulos_sospechosos.length) {
    partes.push(el("div", {}, el("h4", {}, "Capítulos más sospechosos"), el("ol", {}, r.capitulos_sospechosos.map((c) => el("li", {},
      el("button", { type: "button", class: "enlace", onclick: () => { S.capitulo = c.indice; pintarCapitulo(c.indice); } }, c.titulo),
      ` · ${c.porcentaje_texto}`)))));
  }
  if (r.rasgos_frecuentes.length) {
    partes.push(el("div", {}, el("h4", {}, "Rasgos más frecuentes frente a la base"), el("ul", {}, r.rasgos_frecuentes.map((t) => el("li", {}, t)))));
  }
  vaciar(caja, partes);
}

function pintarVeredicto(inf) {
  const v = inf.veredicto;
  const partes = [];
  if (v.porcentaje_texto) {
    partes.push(el("p", { class: "cifra" }, v.porcentaje_texto, el("span", { class: "solo-lector" }, " de IA")));
    partes.push(el("p", { class: "categoria" }, `de IA · ${v.categoria}`));
  } else {
    partes.push(el("p", { class: "categoria" }, v.categoria.charAt(0).toUpperCase() + v.categoria.slice(1)));
  }
  if (v.fuente_texto) partes.push(el("p", { class: "fuente" }, `Fuente: ${v.fuente_texto}`));
  if (v.sin_veredicto_texto) partes.push(el("p", {}, v.sin_veredicto_texto));
  if (v.segunda_opinion_texto) partes.push(el("p", {}, `Segunda opinión. ${v.segunda_opinion_texto}`));
  if (v.discrepancia) partes.push(el("p", { class: "discrepancia" }, el("strong", {}, "Discrepancia. "), v.discrepancia));
  if (v.aviso) partes.push(el("p", { class: "aviso" }, v.aviso));
  if (v.fiabilidad) partes.push(el("p", { class: "tenue" }, v.fiabilidad));
  if (v.lectura_claude_texto) partes.push(el("p", { class: "tenue" }, v.lectura_claude_texto));
  const avisos = inf.avisos.filter((a) => a !== v.aviso && !(v.aviso || "").includes(a));
  if (avisos.length) partes.push(el("ul", { class: "avisos" }, avisos.map((a) => el("li", {}, a))));
  if (S.vista === "juez") {
    partes.push(el("p", { class: "datos-juez" }, `${inf.fecha_texto} · ${inf.palabras_texto} palabras · análisis ${inf.nivel === "rapido" ? "rápido" : "completo"}`));
  }
  vaciar($("#veredicto-cuerpo"), partes);
}

function pintarIndice(inf) {
  const varios = inf.capitulos.length > 1;
  $("#indice").hidden = !varios;
  if (!varios) return;
  vaciar($("#lista-capitulos"), inf.capitulos.map((c, i) =>
    el("li", {}, el("button", {
      type: "button", class: c.intensidad ? `cap-i${c.intensidad}` : null,
      "aria-current": i === S.capitulo ? "true" : null,
      onclick: () => { S.capitulo = i; pintarCapitulo(i); pintarIndiceActual(); window.scrollTo({ top: 0 }); },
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
  S.puntero = S.sospechosos.findIndex((s) => s.tipo === tipo && s.id === id);
  if (obj.capitulo !== S.capitulo) pintarCapitulo(obj.capitulo);
  marcarActiva();
  pintarFragmento(inf, tipo, obj);
  actualizarNavegacion();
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

function cita(texto, a, b, maximo = 420) {
  const t = texto.slice(a, b);
  return t.length > maximo ? `${t.slice(0, maximo).trimEnd()}…` : t;
}

function seccion(titulo, lineas, clase = null) {
  const lista = lineas.filter(Boolean);
  if (!lista.length) return null;
  return [el("h4", {}, titulo), ...lista.map((l) => el("p", { class: clase }, l))];
}

function pintarFragmento(inf, tipo, obj) {
  const corrector = S.vista === "corrector";
  const partes = [];
  if (tipo === "g") {
    partes.push(el("p", { class: "tenue" }, "Grupo de párrafos medido por el detector propio."));
    partes.push(seccion("Detector propio", [obj.texto], "cifra-linea"));
    partes.push(seccion("Cifras", obj.evidencias_texto, "cifra-linea"));
  } else {
    const etiquetas = [];
    if (obj.solo_claude) etiquetas.push(el("span", { class: "etiqueta-marca" }, "Solo Claude: ni Pangram ni el detector lo respaldan"));
    if (obj.tipo === "evidencia") etiquetas.push(el("span", { class: "etiqueta-marca" }, "Cifras sin hallazgo de Claude"));
    if (obj.opinion_del_modelo && obj.tipo === "hallazgo") etiquetas.push(el("span", { class: "etiqueta-marca" }, "Opinión del modelo"));
    partes.push(etiquetas.length ? el("p", {}, etiquetas) : null);
    partes.push(el("blockquote", {}, cita(inf.texto, obj.inicio, obj.fin)));
    // Orden fijo: predicción, cifras del comparador y, después, la explicación de Claude.
    partes.push(seccion("Detector propio", obj.predicciones_texto, "cifra-linea"));
    partes.push(seccion("Cifras", obj.evidencias_texto, "cifra-linea"));
    if (obj.pangram_texto) partes.push(seccion("Pangram", [`Puntuación de este tramo: ${obj.pangram_texto}`], "cifra-linea"));
    if (obj.rasgos.length) partes.push(seccion("Rasgos", [obj.rasgos.join(" · ")]));
    if (obj.explicacion) partes.push(seccion("Por qué (Claude)", [obj.explicacion]));
    if (corrector && obj.sugerencia) partes.push(seccion("Pista", [obj.sugerencia]));
  }
  const puedeHumanizar = corrector && ((tipo === "m" && obj.tipo === "hallazgo") || (tipo === "g" && obj.intensidad >= 2));
  if (puedeHumanizar) {
    partes.push(crearBloqueHumanizador(obj));
  }
  vaciar($("#fragmento-cuerpo"), partes.flat());
}

function crearBloqueHumanizador(obj) {
  const contenedor = el("div", { class: "humanizador" });
  if (!S.servidor.claude) {
    contenedor.append(
      el("button", { type: "button", class: "boton secundario pequeno", disabled: true, "aria-disabled": "true" }, "Proponer alternativas"),
      el("p", { class: "tenue" }, "Falta la clave de Anthropic: el humanizador necesita a Claude.")
    );
    return contenedor;
  }
  const estado = el("p", { class: "tenue", "aria-live": "polite" });
  const lista = el("div", { class: "lista-alternativas" });
  const boton = el("button", {
    type: "button",
    class: "boton secundario pequeno",
    onclick: () => pedirAlternativas(obj, boton, estado, lista, contenedor),
  }, "Proponer alternativas");
  contenedor.append(boton, estado, lista);
  return contenedor;
}

async function pedirAlternativas(obj, boton, estado, lista, contenedor) {
  if (S.aplicando) return;
  if (S.sucio || S.ediciones.corrector[S.capitulo] !== undefined) {
    estado.textContent = "Has editado este capítulo a mano: pulsa «Reanalizar» antes de pedir alternativas.";
    return;
  }
  const inf = informe();
  if (!inf) return;
  boton.disabled = true;
  estado.textContent = "Buscando alternativas que suenen a ti…";
  vaciar(lista);
  try {
    const res = await api("/api/humanizar", json({
      texto: inf.texto,
      inicio: obj.inicio,
      fin: obj.fin,
      modo: "corrector",
    }));
    if (informe() !== inf) return;
    estado.textContent = "";
    const nodos = [];
    if (res.aviso) nodos.push(el("p", { class: "aviso" }, res.aviso));
    for (const alt of res.alternativas || []) {
      nodos.push(crearTarjetaAlternativa(obj, alt, lista, estado, contenedor));
    }
    vaciar(lista, nodos);
  } catch (e) {
    if (informe() !== inf) return;
    estado.textContent = "";
    vaciar(lista, el("p", { class: "error" }, e.message));
  } finally {
    boton.disabled = false;
  }
}

function crearTarjetaAlternativa(obj, alt, lista, estado, contenedor) {
  const tarjeta = el("div", { class: "tarjeta-alternativa" });
  const parrafoTexto = el("p", { class: "alt-texto" }, alt.texto);
  const cifras = el("p", { class: "cifra-linea alt-cifras" }, alt.resumen_cifras);
  const zonaEditor = el("div", { class: "alt-zona-editor", hidden: true });
  const acciones = el("div", { class: "fila-controles alt-acciones" },
    el("button", {
      type: "button",
      class: "boton pequeno",
      onclick: () => aplicarAlternativa(obj.inicio, obj.fin, alt.texto, estado, contenedor),
    }, "Aplicar"),
    el("button", {
      type: "button",
      class: "boton secundario pequeno",
      onclick: () => abrirEditorAlternativa(obj, alt.texto, zonaEditor, acciones, estado, contenedor),
    }, "Editar y aplicar"),
    el("button", {
      type: "button",
      class: "boton secundario pequeno",
      onclick: () => {
        tarjeta.remove();
        if (!lista.querySelector(".tarjeta-alternativa")) {
          estado.textContent = "Alternativas descartadas.";
        }
      },
    }, "Descartar"),
  );
  tarjeta.append(parrafoTexto, cifras, acciones, zonaEditor);
  return tarjeta;
}

function abrirEditorAlternativa(obj, textoInicial, zonaEditor, acciones, estado, contenedor) {
  const area = el("textarea", { class: "alt-editor", rows: "4", "aria-label": "Editar alternativa" });
  area.value = textoInicial;
  const botones = el("div", { class: "fila-controles" },
    el("button", {
      type: "button",
      class: "boton pequeno",
      onclick: () => {
        const editado = area.value.trim();
        if (!editado) return;
        aplicarAlternativa(obj.inicio, obj.fin, editado, estado, contenedor);
      },
    }, "Aplicar edición"),
    el("button", {
      type: "button",
      class: "boton secundario pequeno",
      onclick: () => {
        vaciar(zonaEditor);
        zonaEditor.hidden = true;
        acciones.hidden = false;
      },
    }, "Cancelar"),
  );
  vaciar(zonaEditor, area, botones);
  zonaEditor.hidden = false;
  acciones.hidden = true;
  area.focus();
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

function pctEspanol(p) {
  const v = 100 * p;
  if (v === 0) return "0 %";
  if (v < 0.1) return "menos del 0,1 %";
  if (v < 1 && Math.round(v * 10) < 10) return `${(Math.round(v * 10) / 10).toFixed(1).replace(".", ",")} %`;
  return `${Math.round(v)} %`;
}

function actualizarCapitulos(inf) {
  for (let i = 0; i < inf.capitulos.length; i++) {
    const cap = inf.capitulos[i];
    cap.hallazgos = inf.marcas.filter((m) => m.capitulo === i && m.tipo === "hallazgo").length;
    const dentro = inf.grupos.filter((g) => solapa(g.inicio, g.fin, cap.tramo.inicio, cap.tramo.fin));
    if (dentro.length) {
      let suma = 0, peso = 0;
      for (const g of dentro) {
        const a = Math.max(g.inicio, cap.tramo.inicio), b = Math.min(g.fin, cap.tramo.fin);
        const w = (inf.texto.slice(a, b).match(/\S+/g) || []).length || 1;
        suma += g.probabilidad * w;
        peso += w;
      }
      const p = suma / peso;
      cap.porcentaje_ia = p;
      cap.porcentaje_texto = dentro.length === 1 ? dentro[0].porcentaje_texto : pctEspanol(p);
      cap.intensidad = p >= 0.8 ? 3 : p >= 0.5 ? 2 : 0;
    }
  }
  if (inf.veredicto && inf.veredicto.fuente === "propio" && inf.grupos.length) {
    let suma = 0, peso = 0;
    for (const g of inf.grupos) {
      const trozo = inf.texto.slice(g.inicio, g.fin);
      const w = (trozo.match(/\w+/g) || []).length || 1;
      suma += g.probabilidad * w;
      peso += w;
    }
    const pGlobal = suma / peso;
    const entero = Math.round(100 * pGlobal);
    inf.veredicto.porcentaje_ia = pGlobal;
    inf.veredicto.porcentaje_texto = pctEspanol(pGlobal);
    inf.veredicto.categoria = entero >= 70 ? "probablemente IA" : entero <= 30 ? "probablemente humano" : "mixto";
  }
  if (inf.resumen_libro) {
    const v = inf.veredicto;
    if (v) {
      const cat = v.categoria || "";
      const cabeza = v.porcentaje_texto ? [`${v.porcentaje_texto} de IA`, cat] : [cat.charAt(0).toUpperCase() + cat.slice(1)];
      inf.resumen_libro.veredicto_texto = [...cabeza, v.fuente_texto].filter(Boolean).join(" · ");
    }
    inf.resumen_libro.capitulos_sospechosos = inf.capitulos
      .map((c, i) => ({ indice: i, titulo: c.titulo, porcentaje_ia: c.porcentaje_ia, porcentaje_texto: c.porcentaje_texto }))
      .filter((c) => c.porcentaje_ia !== null && c.porcentaje_ia !== undefined)
      .sort((a, b) => b.porcentaje_ia - a.porcentaje_ia)
      .slice(0, 3)
      .map(({ indice, titulo, porcentaje_texto }) => ({ indice, titulo, porcentaje_texto }));
  }
}

function bloquearHumanizador(contenedor, bloqueado) {
  if (!contenedor) return;
  contenedor.querySelectorAll("button, textarea").forEach((n) => { n.disabled = bloqueado; });
}

async function aplicarAlternativa(inicio, fin, textoNuevo, estado, contenedor) {
  if (S.aplicando) return;
  const inf = informe();
  if (!inf) return;
  if (S.sucio || S.ediciones.corrector[S.capitulo] !== undefined) {
    if (estado) estado.textContent = "Has editado este capítulo a mano: pulsa «Reanalizar» antes de aplicar alternativas.";
    return;
  }

  S.aplicando = true;
  bloquearHumanizador(contenedor, true);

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
  actualizarCapitulos(inf);

  if (estado) estado.textContent = "Reanalizando este tramo…";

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

    actualizarCapitulos(inf);
    const grupoActual = inf.grupos.find((g) => solapa(g.inicio, g.fin, inicio, inicio + textoNuevo.length));
    S.seleccion = grupoActual ? { tipo: "g", id: grupoActual.id } : null;
    pintarResultado();
  } catch (e) {
    if (informe() !== inf) return;
    S.seleccion = null;
    pintarResultado();
    vaciar($("#fragmento-cuerpo"), el("p", { class: "aviso" }, `Cambio aplicado, pero no se pudo reanalizar el tramo: ${e.message}`));
  } finally {
    S.aplicando = false;
    bloquearHumanizador(contenedor, false);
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

function prueba(inf, m) {
  return el("li", { class: "prueba" },
    el("blockquote", {}, `«${cita(inf.texto, m.inicio, m.fin, 600)}»`),
    m.predicciones_texto.map((t) => el("p", { class: "cifra-linea" }, t)),
    m.evidencias_texto.map((t) => el("p", { class: "cifra-linea" }, t)),
    m.rasgos.length ? el("p", {}, el("strong", {}, "Rasgos: "), m.rasgos.join(" · ")) : null,
    m.opinion_del_modelo ? el("p", { class: "tenue" }, "Opinión del modelo: no encaja en ningún rasgo de la lista.") : null,
    m.explicacion ? el("p", {}, m.explicacion) : null,
    m.pangram_texto ? el("p", { class: "tenue" }, `Pangram en este tramo: ${m.pangram_texto}`) : null,
    el("p", {}, el("button", { type: "button", class: "enlace", onclick: () => seleccionar("m", m.id) }, "Ver en el texto")));
}

function porCapitulo(inf, lista, pintar) {
  if (inf.capitulos.length < 2) return [el("ol", {}, lista.map(pintar))];
  const salida = [];
  inf.capitulos.forEach((c, i) => {
    const aqui = lista.filter((x) => x.capitulo === i);
    if (aqui.length) salida.push(el("h4", {}, c.titulo), el("ol", {}, aqui.map(pintar)));
  });
  return salida;
}

function pintarPruebas(inf, juez) {
  const caja = $("#pruebas");
  caja.hidden = !juez;
  if (!juez) return;
  const hallazgos = inf.marcas.filter((m) => m.tipo === "hallazgo");
  const confirmadas = hallazgos.filter((m) => !m.solo_claude);
  const indicios = hallazgos.filter((m) => m.solo_claude);
  const partes = [];
  if (inf.capitulos.length > 1) {
    partes.push(el("h3", {}, "Capítulos"), el("div", { class: "tabla-envoltorio" }, el("table", { class: "tabla" },
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Capítulo"), el("th", { scope: "col", class: "num" }, "IA"), el("th", { scope: "col", class: "num" }, "Hallazgos"))),
      el("tbody", {}, inf.capitulos.map((c) => el("tr", {}, el("td", {}, c.titulo), el("td", { class: "num" }, c.porcentaje_texto), el("td", { class: "num" }, String(c.hallazgos))))))));
  }
  partes.push(el("h3", {}, "Pruebas"));
  if (confirmadas.length) partes.push(...porCapitulo(inf, confirmadas, (m) => prueba(inf, m)));
  else if (!hallazgos.length && inf.grupos.some((g) => g.intensidad >= 2)) {
    const grupos = inf.grupos.filter((g) => g.intensidad >= 2);
    partes.push(el("p", { class: "tenue" }, "Sin lectura de Claude: estos son los grupos de párrafos que el detector propio marca."));
    partes.push(...porCapitulo(inf, grupos, (g) => el("li", { class: "prueba" },
      el("blockquote", {}, `«${cita(inf.texto, g.inicio, g.fin, 300)}»`),
      el("p", { class: "cifra-linea" }, g.texto),
      g.evidencias_texto.map((t) => el("p", { class: "cifra-linea" }, t)),
      el("p", {}, el("button", { type: "button", class: "enlace", onclick: () => seleccionar("g", g.id) }, "Ver en el texto")))));
  } else partes.push(el("p", { class: "tenue" }, "Ninguna prueba confirmada en este análisis."));
  if (indicios.length) {
    partes.push(el("h3", {}, "Indicios no confirmados por Pangram"),
      el("p", { class: "tenue" }, "Claude los señala, pero ni Pangram ni el detector propio dan a ese tramo una puntuación de 0,5 o más."),
      ...porCapitulo(inf, indicios, (m) => prueba(inf, m)));
  }
  partes.push(el("p", { class: "nota-limites" }, "Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente."));
  vaciar(caja, partes);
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
  const boton = $("#boton-pdf");
  const error = $("#error-pdf");
  error.hidden = true;
  error.textContent = "";
  const textoOriginal = boton.textContent;
  boton.disabled = true;
  boton.textContent = "Generando PDF…";
  try {
    const respuesta = await fetch("/api/informe.pdf", json({ informe: inf }));
    if (!respuesta.ok) {
      let datos = null;
      try { datos = await respuesta.json(); } catch (_) { /* sin cuerpo JSON */ }
      throw new Error((datos && datos.error) || "No se ha podido generar el PDF.");
    }
    const blob = await respuesta.blob();
    const url = URL.createObjectURL(blob);
    const enlace = el("a", { href: url, download: "informe-detectame.pdf" });
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) {
    error.textContent = e.message || "No se ha podido generar el PDF.";
    error.hidden = false;
  } finally {
    boton.disabled = false;
    boton.textContent = textoOriginal;
  }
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
  f.titulo = el("input", { type: "text", value: p.titulo || "", "aria-label": "Título" });
  f.anio = el("input", { type: "number", value: p.anio ?? "", min: "1000", max: "2100", "aria-label": "Año" });
  f.capa = el("select", { "aria-label": "Capa" }, el("option", { value: "" }, "Lote"), CAPAS.map(([v, n]) => el("option", { value: v }, n)));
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
  vaciar($("#tabla-libros tbody"), d.libros.map((lb) => el("tr", {},
    el("td", {}, lb.titulo), el("td", {}, lb.autor), el("td", {}, String(lb.anio)), el("td", {}, lb.capa_texto),
    el("td", { class: "num" }, lb.palabras_texto),
    el("td", {}, el("button", { type: "button", class: "boton secundario pequeno", onclick: () => quitarLibro(lb) }, "Quitar")))));
  $("#sin-libros").hidden = d.libros.length > 0;
  vaciar($("#palabras-capa"),
    CAPAS.flatMap(([id, nombre]) => [el("dt", {}, nombre), el("dd", {}, d.palabras_por_capa_texto[id])]),
    el("dt", { class: "total" }, "Español original"), el("dd", { class: "total" }, d.palabras_originales_texto));
  $("#aviso-base").hidden = !d.aviso_base;
  $("#aviso-base").textContent = d.aviso_base || "";
  vaciar($("#avisos-apertura"), d.avisos_apertura.map((a) => el("li", {}, a)));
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

async function quitarLibro(lb) {
  if (!window.confirm(`¿Quitar «${lb.titulo}» de la base? También se borra su copia de la biblioteca.`)) return;
  try { await api(`/api/libros/${lb.id}`, { method: "DELETE" }); } catch (e) { window.alert(e.message); }
  cargarLibros();
}

async function recalcular() {
  const boton = $("#boton-recalcular");
  boton.disabled = true;
  vaciar($("#avisos-recalcular"), el("li", {}, "Recalculando…"));
  try {
    const r = await api("/api/recalcular", { method: "POST" });
    vaciar($("#avisos-recalcular"), r.avisos.length ? r.avisos.map((a) => el("li", {}, a)) : [el("li", {}, "Cifras recalculadas.")]);
  } catch (e) { vaciar($("#avisos-recalcular"), el("li", {}, e.message)); }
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
  actualizarEstadoClaude();
  pintarAvisoClavesExternas();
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
  $("#vista-analisis").hidden = true;
  $("#vista-alimentar").hidden = true;
  $("#vista-configuracion").hidden = true;
  $("#vista-cerrado").hidden = false;
  for (const b of document.querySelectorAll(".cabecera button")) b.disabled = true;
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
  $("#boton-recalcular").addEventListener("click", recalcular);
  $("#boton-entrenar").addEventListener("click", entrenarDetector);
}

async function arrancar() {
  enlazar();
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
    mostrarVista(["corrector", "juez", "alimentar", "configuracion"].includes(vista) ? vista : "corrector");
  }
}

arrancar();
