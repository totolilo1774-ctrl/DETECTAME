/* Detectame — ventana de resultados. Las piezas de dibujo son las de comun.js.
 * No guarda nada propio: la ventana principal le manda por el canal el informe ya preparado y la
 * selección, y esta le devuelve los clics. El humanizador se pide a la principal, que es la que
 * cambia el texto. El texto del autor nunca pasa por innerHTML. */
"use strict";

const P = {
  de: new URLSearchParams(window.location.search).get("de") || null, // id de la ventana principal
  canal: null,
  vista: null, // "corrector" | "juez"; null hasta que habla la principal
  informe: null,
  generacion: 0,
  enCurso: false,
  seleccion: null,
  aviso: null,
  claude: false,
  sinConexion: false,
  titulo: "", // nombre del archivo analizado, para el nombre del PDF
  sospechosos: [],
  puntero: -1,
  pendientes: new Map(), // número de petición → {ok, mal}
  numero: 0,
  animar: false, // la aguja del tipómetro se desliza una vez, cuando acaba de terminar el análisis
};

const nombreVista = (v) => (v === "juez" ? "Juez" : "Corrector");

function enviar(mensaje) {
  if (P.canal) P.canal.postMessage({ ...mensaje, de: P.de });
}

/** Petición a la ventana principal; se resuelve con su respuesta. */
function pedir(tipo, datos) {
  return new Promise((ok, mal) => {
    const n = ++P.numero;
    P.pendientes.set(n, { ok, mal });
    enviar({ tipo, n, vista: P.vista, generacion: P.generacion, ...datos });
  });
}

function rechazarPendientes(mensaje) {
  for (const { mal } of P.pendientes.values()) mal(errorParaAutor(mensaje));
  P.pendientes.clear();
}

function mostrarEspera(mensaje) {
  $("#espera").textContent = mensaje;
  $("#espera").hidden = false;
  $("#contenido").hidden = true;
}

// --- Dibujo ------------------------------------------------------------------------------

function pintarTodo() {
  $("#vista-resultados").textContent = P.vista ? nombreVista(P.vista) : "";
  $("#aviso-sin-conexion").hidden = !P.sinConexion;
  const inf = P.informe;
  if (!inf) {
    mostrarEspera(P.enCurso
      ? "Analizando… Los resultados saldrán aquí en cuanto termine."
      : `Todavía no hay ningún análisis en el ${nombreVista(P.vista)}. Pega un texto en la ventana principal y pulsa «Analizar».`);
    return;
  }
  $("#espera").hidden = true;
  $("#contenido").hidden = false;
  vaciar($("#veredicto-cuerpo"), nodosVeredicto(inf, P.vista, P.animar, { estado: { claude: P.claude, sinConexion: P.sinConexion } }));
  P.animar = false;
  $("#veredicto").classList.toggle("alto", Nucleo.nivelDe(inf.veredicto) === "alto");
  const resumen = nodosResumen(inf, (indice) => enviar({ tipo: "capitulo", vista: P.vista, generacion: P.generacion, indice }));
  $("#resumen-libro").hidden = !resumen;
  if (resumen) vaciar($("#resumen-libro"), resumen);
  // Partes que Claude o Pangram no pudo leer: «Ir a esta parte» lleva allí el texto de la ventana principal.
  const fallidos = nodosFallidos(inf, (inicio) => enviar({ tipo: "posicion", vista: P.vista, generacion: P.generacion, inicio }), "h2");
  $("#fallidos").hidden = !fallidos.length;
  vaciar($("#fallidos"), fallidos);
  P.sospechosos = listaSospechosos(inf);
  pintarLista(inf);
  pintarFragmento();
  const juez = P.vista === "juez";
  $("#juez").hidden = !juez;
  $("#error-pdf").hidden = true;
  if (juez) vaciar($("#pruebas"), nodosPruebas(inf, (tipo, id) => elegir({ tipo, id })));
  else vaciar($("#pruebas"));
}

function pintarLista(inf) {
  const n = P.sospechosos.length;
  $("#sospechosos").hidden = n === 0;
  $("#titulo-sospechosos").textContent = n ? `Fragmentos señalados (${n})` : "Fragmentos señalados";
  const varios = inf.capitulos.length > 1;
  const partes = [];
  let lista = null;
  let capitulo = -1;
  P.sospechosos.forEach((s, k) => {
    if (!lista || (varios && s.capitulo !== capitulo)) {
      capitulo = s.capitulo;
      if (varios) partes.push(el("h4", { class: "lista-capitulo" }, inf.capitulos[capitulo].titulo));
      lista = el("ol", { class: "lista-sospechosos", start: String(k + 1) });
      partes.push(lista);
    }
    const obj = objetoDe(inf, s);
    const motivo = motivoBreve(inf, s);
    lista.append(el("li", {}, el("button", {
      type: "button", class: `i${obj.intensidad}`, dataset: { tipo: s.tipo, id: String(s.id) }, title: motivo,
      onclick: () => elegir(s),
    }, el("span", { class: "cita-corta" }, `«${cita(inf.texto, obj.inicio, obj.fin, 90)}»`), el("span", { class: "motivo" }, motivo))));
  });
  vaciar($("#lista-sospechosos"), partes);
  marcarLista();
}

function marcarLista() {
  document.querySelectorAll(".lista-sospechosos button").forEach((b) => {
    const activo = P.seleccion && b.dataset.tipo === P.seleccion.tipo && Number(b.dataset.id) === P.seleccion.id;
    if (activo) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
  });
}

/** El humanizador de esta ventana: todo lo hace la principal, que es donde está el texto. */
function accionesHumanizador(seleccion) {
  return {
    claude: P.claude,
    sinConexion: P.sinConexion,
    pedir: () => pedir("pedir-alternativas", { seleccion }),
    aplicar: (inicio, fin, texto) => pedir("aplicar-alternativa", { seleccion, texto }),
  };
}

function pintarFragmento() {
  const inf = P.informe;
  const obj = objetoDe(inf, P.seleccion);
  const cuerpo = $("#fragmento-cuerpo");
  P.puntero = obj ? P.sospechosos.findIndex((s) => s.tipo === P.seleccion.tipo && s.id === P.seleccion.id) : -1;
  if (!obj) {
    const texto = P.sospechosos.length
      ? "Elige un fragmento de la lista o pulsa un subrayado del texto para ver por qué."
      : textoSinSeleccion(inf, false, { claude: P.claude, sinConexion: P.sinConexion });
    vaciar(cuerpo, P.aviso ? el("p", { class: "aviso" }, P.aviso) : el("p", { class: "tenue" }, texto));
  } else {
    const seleccion = { ...P.seleccion };
    vaciar(cuerpo, P.aviso ? el("p", { class: "aviso" }, P.aviso) : null, nodosFragmento(inf, seleccion.tipo, obj, P.vista, (o) => crearBloqueHumanizador(o, accionesHumanizador(seleccion))));
  }
  const n = P.sospechosos.length;
  $("#boton-anterior").hidden = n === 0;
  $("#boton-siguiente").hidden = n === 0;
  // aria-disabled y no `disabled`: al llegar al final, el foco se queda en el botón en vez de perderse.
  $("#boton-anterior").setAttribute("aria-disabled", String(n === 0 || P.puntero === 0));
  $("#boton-siguiente").setAttribute("aria-disabled", String(n === 0 || P.puntero >= n - 1));
}

/** Que se vea la explicación sin mover la ventana si ya está a la vista. */
function acercarFragmento() {
  const caja = $("#fragmento");
  const r = caja.getBoundingClientRect();
  if (r.top < 0 || r.top > window.innerHeight - 80) caja.scrollIntoView({ block: "start", behavior: desplazamiento() });
}

/** Dice qué fragmento se explica ahora (el panel no es una región viva: se leería entero). */
function anunciarFragmento() {
  if (!P.seleccion || P.puntero < 0) return;
  const s = P.sospechosos[P.puntero];
  anunciar(`Fragmento ${P.puntero + 1} de ${P.sospechosos.length}: ${motivoBreve(P.informe, s)}`);
}

// --- Foco ----------------------------------------------------------------------------------
// Cada aviso de la ventana principal rehace la lista y el panel: el foco no se puede perder.

function recordarFoco() {
  const a = document.activeElement;
  if (!a || a === document.body) return null;
  const boton = a.closest(".lista-sospechosos button");
  if (boton) return { tipo: boton.dataset.tipo, id: boton.dataset.id };
  if (a.id) return { id: a.id };
  if ($("#fragmento").contains(a)) return { id: "fragmento" };
  return null;
}

function devolverFoco(f) {
  if (!f) return;
  const a = document.activeElement;
  if (a && a !== document.body && document.contains(a)) return; // sigue donde estaba
  let destino = null;
  if (f.tipo) destino = document.querySelector(`.lista-sospechosos button[data-tipo="${f.tipo}"][data-id="${f.id}"]`);
  else if (f.id) destino = document.getElementById(f.id);
  if (!destino || !visible(destino)) destino = visible($("#fragmento")) ? $("#fragmento") : null;
  if (destino) destino.focus({ preventScroll: true });
}

// --- Acciones ----------------------------------------------------------------------------

function elegir(s) {
  if (!P.informe) return;
  const mismo = P.seleccion && P.seleccion.tipo === s.tipo && P.seleccion.id === s.id;
  P.seleccion = { tipo: s.tipo, id: s.id };
  P.aviso = null;
  if (!mismo) { pintarFragmento(); marcarLista(); anunciarFragmento(); }
  acercarFragmento();
  enviar({ tipo: "seleccionar", vista: P.vista, generacion: P.generacion, seleccion: P.seleccion });
}

function mover(paso) {
  const n = P.sospechosos.length;
  if (!P.informe || !n) return;
  if ((paso > 0 && P.puntero >= n - 1) || (paso < 0 && P.puntero === 0)) {
    anunciar(paso > 0 ? "No hay más fragmentos señalados después de este." : "Este es el primer fragmento señalado.");
    return;
  }
  enviar({ tipo: "mover", vista: P.vista, generacion: P.generacion, paso });
}

// --- Mensajes de la ventana principal ----------------------------------------------------

function recibirEstado(m) {
  const foco = recordarFoco();
  const igual = P.informe && m.informe && m.vista === P.vista && m.generacion === P.generacion
    && Boolean(m.enCurso) === P.enCurso;
  const fragmentoIgual = igual && Boolean(m.claude) === P.claude && Boolean(m.sinConexion) === P.sinConexion
    && (m.aviso || null) === P.aviso && JSON.stringify(m.seleccion || null) === JSON.stringify(P.seleccion);
  P.animar = Boolean(P.enCurso && m.informe && !m.enCurso && m.vista === P.vista);
  P.vista = m.vista;
  P.informe = m.informe || null;
  P.generacion = m.generacion;
  P.enCurso = Boolean(m.enCurso);
  P.seleccion = m.seleccion || null;
  P.aviso = m.aviso || null;
  P.claude = Boolean(m.claude);
  P.sinConexion = Boolean(m.sinConexion);
  P.titulo = m.titulo || "";
  $("#aviso-sin-conexion").hidden = !P.sinConexion;
  // Mismo análisis: no se rehace la lista (el foco y la posición siguen donde estaban).
  if (fragmentoIgual) return;
  if (igual) { pintarFragmento(); marcarLista(); }
  else pintarTodo();
  devolverFoco(foco);
}

function recibirSeleccion(m) {
  if (m.vista !== P.vista || m.generacion !== P.generacion || !P.informe) return; // llegará un estado completo
  const antes = P.seleccion;
  const mismo = antes && m.seleccion && antes.tipo === m.seleccion.tipo && antes.id === m.seleccion.id;
  const avisoNuevo = (m.aviso || null) !== P.aviso;
  P.seleccion = m.seleccion || null;
  P.aviso = m.aviso || null;
  if (mismo && !avisoNuevo) return; // ya está pintado (o lo eligió esta ventana)
  const foco = recordarFoco();
  pintarFragmento();
  marcarLista();
  devolverFoco(foco);
  if (P.seleccion) { acercarFragmento(); if (!mismo) anunciarFragmento(); }
}

function principalCerrada(salir) {
  rechazarPendientes("La ventana principal se ha cerrado.");
  P.vista = null;
  P.informe = null;
  $("#vista-resultados").textContent = "";
  mostrarEspera(salir
    ? "Detectame se ha cerrado. Ya puedes cerrar esta ventana."
    : "La ventana principal se ha cerrado. Si la vuelves a abrir, los resultados saldrán otra vez aquí.");
}

function atender(m) {
  if (!m || typeof m !== "object") return;
  if (P.de && m.de !== P.de) return; // es de otra ventana principal
  switch (m.tipo) {
    case "estado":
      if (!P.de) P.de = m.de;
      recibirEstado(m);
      break;
    case "seleccion": recibirSeleccion(m); break;
    case "respuesta": {
      const pendiente = P.pendientes.get(m.n);
      if (!pendiente) break;
      P.pendientes.delete(m.n);
      if (m.ok) pendiente.ok(m.datos);
      else pendiente.mal(m.aviso ? avisoError(m.error) : errorParaAutor(m.error));
      break;
    }
    case "principal-lista": enviar({ tipo: "hola" }); break;
    case "sigues": enviar({ tipo: "sigo" }); break;
    case "principal-cerrada": principalCerrada(Boolean(m.salir)); break;
    default: break;
  }
}

// --- Arranque ----------------------------------------------------------------------------

function arrancar() {
  $("#boton-anterior").addEventListener("click", () => mover(-1));
  $("#boton-siguiente").addEventListener("click", () => mover(1));
  $("#boton-pdf").addEventListener("click", () => { if (P.informe) descargarPdf(P.informe, $("#boton-pdf"), $("#error-pdf"), "jurado", P.titulo); });
  $("#boton-pdf-autor").addEventListener("click", () => { if (P.informe) descargarPdf(P.informe, $("#boton-pdf-autor"), $("#error-pdf"), "autor", P.titulo); });
  document.addEventListener("keydown", (e) => {
    const paso = pasoDeTecla(e); // 0 si están desactivadas (Ajustes → Teclado) o se está escribiendo
    if (paso) mover(paso);
  });
  if (!("BroadcastChannel" in window)) {
    mostrarEspera("Esta ventana no puede hablar con la principal. Cierra esta y usa la columna de la derecha de la ventana principal.");
    return;
  }
  P.canal = new BroadcastChannel(NOMBRE_CANAL);
  P.canal.onmessage = (e) => atender(e.data);
  enviar({ tipo: "hola" });
  window.addEventListener("pagehide", () => enviar({ tipo: "adios" }));
  window.addEventListener("pageshow", (e) => { if (e.persisted) enviar({ tipo: "hola" }); });
  setTimeout(() => {
    if (!P.vista) mostrarEspera("No encuentro la ventana principal de Detectame. Ábrela y analiza un texto: los resultados saldrán aquí.");
  }, 3000);
}

arrancar();
