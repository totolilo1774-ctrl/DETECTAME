/* Detectame — piezas compartidas por la ventana principal (app.js) y la de resultados (resultados.js).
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
    error.paraAutor = true; // redactado por el servidor: se enseña tal cual
    throw error;
  }
  return datos;
}

const json = (cuerpo) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });

/** Canal entre la ventana principal y la de resultados (mismo origen). */
const NOMBRE_CANAL = "detectame-resultados";

/** Error que se enseña como aviso (no como fallo): «has editado el capítulo…». */
function avisoError(mensaje) {
  const e = new Error(mensaje);
  e.aviso = true;
  e.paraAutor = true;
  return e;
}

/** Error redactado por la página para el autor: se enseña tal cual (ver `textoDeError`). */
function errorParaAutor(mensaje) {
  const e = new Error(mensaje);
  e.paraAutor = true;
  return e;
}

/** Lo que se enseña de un error. Un fallo interno de JavaScript («Cannot read properties of null…») nunca
 * llega tal cual al autor: se cambia por un mensaje que dice qué hacer y el detalle va a la consola. */
function textoDeError(e) {
  if (Nucleo.esFalloInterno(e)) console.error("Detectame: fallo interno de la página", e);
  return Nucleo.mensajeParaAutor(e);
}

// --- Accesibilidad ------------------------------------------------------------------------

let esperaAnuncio = null;
/** Dice `texto` por la región #anuncio (aria-live polite, siempre en la página). Se vacía antes para
 * que el lector repita un mensaje igual al anterior. */
function anunciar(texto) {
  const zona = document.getElementById("anuncio");
  if (!zona || !texto) return;
  clearTimeout(esperaAnuncio);
  zona.textContent = "";
  esperaAnuncio = setTimeout(() => { zona.textContent = texto; }, 80);
}

/** «smooth» salvo que el sistema pida menos movimiento. */
const desplazamiento = () => (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");

/** Teclas j/k: se pueden quitar en Ajustes → Teclado (lo comparten las dos ventanas). */
const CLAVE_ATAJOS = "detectame-atajos";
function atajosActivos() {
  try { return localStorage.getItem(CLAVE_ATAJOS) !== "no"; } catch (_) { return true; }
}

/** True si el foco está donde se escribe: campos y texto editable (no los atajos de una letra). */
const enCampoDeTexto = (nodo) => Boolean(nodo && nodo.closest
  && nodo.closest("textarea, input, select, [contenteditable]:not([contenteditable='false'])"));

/** j/k → 1/-1 según el evento, o 0. */
const pasoDeTecla = (e) => Nucleo.pasoDeAtajo(e, { activos: atajosActivos(), enCampo: enCampoDeTexto(e.target) });

/** Asocia (o quita) un mensaje de error a un campo. */
function marcarCampo(campo, idMensaje, invalido) {
  if (!campo) return;
  if (invalido) {
    campo.setAttribute("aria-invalid", "true");
    const ids = new Set((campo.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean));
    ids.add(idMensaje);
    campo.setAttribute("aria-describedby", [...ids].join(" "));
  } else {
    campo.removeAttribute("aria-invalid");
    const ids = (campo.getAttribute("aria-describedby") || "").split(/\s+/).filter((x) => x && x !== idMensaje);
    if (ids.length) campo.setAttribute("aria-describedby", ids.join(" ")); else campo.removeAttribute("aria-describedby");
  }
}

/** Escribe el texto solo si cambia (evita que un aria-live repita lo mismo en cada sondeo). */
function ponerTexto(nodo, texto) {
  if (nodo.textContent !== texto) nodo.textContent = texto;
}

/** True si el nodo se ve (no está dentro de algo con display:none). */
const visible = (nodo) => Boolean(nodo && nodo.getClientRects().length);

// --- Piezas del informe -------------------------------------------------------------------

// Cuentas puras compartidas con las pruebas de Node (nucleo.js, que se carga antes que este archivo).
const { cita, listaSospechosos, objetoDe, motivoBreve } = Nucleo;

function seccion(titulo, lineas, clase = null) {
  const lista = lineas.filter(Boolean);
  if (!lista.length) return null;
  return [el("h4", {}, titulo), ...lista.map((l) => el("p", { class: clase }, l))];
}

/** Qué decir en el panel del fragmento cuando no hay nada elegido (nucleo.js). `estado`: {claude, sinConexion}. */
const textoSinSeleccion = (inf, haySospechosos, estado = {}) => Nucleo.textoSinSeleccion(inf, haySospechosos, estado);

/** Bloque del resumen del libro, o null si no hay nada que resumir. */
function nodosResumen(inf, alElegirCapitulo) {
  const r = inf.resumen_libro;
  const libro = inf.capitulos.length > 1;
  if (!(libro || r.rasgos_frecuentes.length)) return null;
  const partes = [el("h3", {}, libro ? "Resumen del libro" : "Resumen"), el("p", { class: "resumen-veredicto" }, r.veredicto_texto)];
  if (libro && r.capitulos_sospechosos.length) {
    partes.push(el("div", {}, el("h4", {}, "Capítulos más sospechosos"), el("ol", {}, r.capitulos_sospechosos.map((c) => el("li", {},
      el("button", { type: "button", class: "enlace", onclick: () => alElegirCapitulo(c.indice) }, c.titulo),
      ` · ${c.porcentaje_texto}`)))));
  }
  if (r.rasgos_frecuentes.length) {
    partes.push(el("div", {}, el("h4", {}, "Rasgos más frecuentes frente a la base"), el("ul", {}, r.rasgos_frecuentes.map((t) => el("li", {}, t)))));
  }
  return partes;
}

/** Pista de 0 a 100 en tres tramos («Suena humano», «Zona gris», «Suena a máquina») con la aguja en la
 * cifra (el tipómetro). Es dibujo: la cifra y la etiqueta van escritas al lado, así que para los lectores
 * de pantalla queda oculta. `animar`: la aguja se desliza una vez desde el cero (estilo.css la para si
 * el sistema pide reducir movimiento). */
function nodosTipometro(valor, animar) {
  const aguja = el("span", { class: animar ? "aguja anima" : "aguja" });
  aguja.style.setProperty("--valor", String(valor)); // CSSOM: lo permite la CSP, a diferencia de style=""
  return el("div", { class: "tipometro", "aria-hidden": "true" },
    el("span", { class: "regla" },
      el("span", { class: "zona-humano" }),
      el("span", { class: "zona-gris-tramo" }),
      el("span", { class: "zona-ia" })),
    el("span", { class: "numeros" },
      el("span", { class: "n0" }, "Suena humano"),
      el("span", { class: "n50" }, "Zona gris"),
      el("span", { class: "n100" }, "Suena a máquina")),
    aguja);
}

/** Rótulos de los botones que acompañan a «Todavía no puedo darte una cifra». */
const BOTONES_SIN_VEREDICTO = {
  biblioteca: "Preparar mi detector en Biblioteca",
  completo: "Analizar con explicaciones de Claude",
  ajustes: "Poner la clave en Ajustes",
  reanalizar: "Volver a intentarlo",
};

/** Aviso grande cuando no hay cifra: por qué y qué hacer, con un botón para cada camino. `acciones`: {nombre:
 * función}; los caminos sin función (la ventana de resultados no tiene Biblioteca) no se pintan. */
function nodosSinVeredicto(motivo, acciones = {}) {
  const botones = motivo.acciones.filter((a) => typeof acciones[a] === "function").map((a) => el("button", {
    type: "button", class: "boton secundario", dataset: { accion: a }, onclick: acciones[a],
  }, BOTONES_SIN_VEREDICTO[a]));
  return el("div", { class: "sin-veredicto", role: "note" },
    el("p", { class: "categoria titulo-sin-veredicto" }, motivo.titulo),
    el("p", { class: "texto-sin-veredicto" }, motivo.texto),
    botones.length ? el("p", { class: "fila-controles acciones-sin-veredicto" }, botones) : null);
}

/** «margen sin medir» no le dice nada a un escritor: mientras no haya margen, no se dice (la explicación
 * sigue en «Cómo se ha calculado»). */
const margenVisible = (texto) => (texto && !/sin medir/i.test(texto) ? texto : null);

/** «Fuente: detector propio» → «Fuente: tu detector». El resto de fuentes se dicen igual. */
const nombreFuente = (t) => (t === "detector propio" ? "tu detector" : t);

/** El veredicto: primero en palabras («Sin conclusión clara»…), después la cifra con su margen de error al
 * lado y el tipómetro; la fiabilidad en letra pequeña; lo demás, en notas. Todo llega redactado del servidor.
 * Sin cifra, arriba y en grande, por qué no la hay y qué hacer (`extra.estado`: {claude, sinConexion};
 * `extra.acciones`: funciones de los botones). */
function nodosVeredicto(inf, vista, animar = false, extra = {}) {
  const v = inf.veredicto;
  const sinVeredicto = Nucleo.motivoSinVeredicto(inf, extra.estado || {});
  const valor = Nucleo.valorAguja(v);
  const nivel = Nucleo.nivelDe(v);
  const lectura = el("div", { class: `lectura-veredicto${nivel ? ` ${nivel}` : ""}${sinVeredicto ? " sin-cifra" : ""}` });
  if (v.porcentaje_texto) {
    // append() escribe «null» si le llega un null: se filtran las piezas que no tocan.
    lectura.append(...[
      v.etiqueta ? el("p", { class: "categoria etiqueta-veredicto" }, v.etiqueta) : null,
      el("p", { class: "cifra" }, v.porcentaje_texto, el("span", { class: "de-ia" }, " de IA"),
        margenVisible(v.margen_texto) ? el("span", { class: "margen-cifra" }, ` ${margenVisible(v.margen_texto)}`) : null),
      v.etiqueta ? null : el("p", { class: "categoria" }, v.categoria.charAt(0).toUpperCase() + v.categoria.slice(1)),
    ].filter(Boolean));
  } else if (sinVeredicto) {
    lectura.append(nodosSinVeredicto(sinVeredicto, extra.acciones));
  } else {
    lectura.append(el("p", { class: "categoria" }, v.categoria.charAt(0).toUpperCase() + v.categoria.slice(1)));
  }
  const cabeza = el("div", { class: `cabeza-veredicto${nivel ? ` ${nivel}` : ""}` }, lectura,
    v.porcentaje_texto && valor !== null ? nodosTipometro(valor, animar) : null);
  const alertas = [];
  if (v.zona_gris_nota) alertas.push(el("p", { class: "aviso zona-gris" }, v.zona_gris_nota));
  if (v.discrepancia) alertas.push(el("p", { class: "discrepancia" }, el("strong", {}, "Discrepancia. "), v.discrepancia));
  const detalles = [];
  if (v.fiabilidad) detalles.push(el("p", { class: "fiabilidad" }, el("strong", {}, "Fiabilidad de tu detector. "), v.fiabilidad));
  if (v.margen_nota) detalles.push(el("p", { class: "tenue margen-nota" }, v.margen_nota));
  if (v.fuente_texto) detalles.push(el("p", { class: "fuente" }, `Fuente: ${nombreFuente(v.fuente_texto)}`));
  // Sin cifra, el motivo ya va arriba y en grande (y en palabras de escritor).
  if (v.sin_veredicto_texto && !sinVeredicto) detalles.push(el("p", {}, v.sin_veredicto_texto));
  if (v.segunda_opinion_texto) detalles.push(el("p", {}, `Segunda opinión. ${v.segunda_opinion_texto}`));
  if (v.aviso) detalles.push(el("p", { class: "aviso" }, v.aviso));
  if (v.lectura_claude_texto) detalles.push(el("p", { class: "tenue" }, v.lectura_claude_texto));
  const avisos = inf.avisos.filter((a) => a !== v.aviso && !(v.aviso || "").includes(a));
  if (avisos.length) detalles.push(el("ul", { class: "avisos" }, avisos.map((a) => el("li", {}, a))));
  if (inf.marcas_ocultas) {
    detalles.push(el("p", { class: "tenue" }, inf.marcas_ocultas === 1
      ? "1 marca oculta por «Tu estilo» (Ajustes). Las cifras no cambian."
      : `${inf.marcas_ocultas} marcas ocultas por «Tu estilo» (Ajustes). Las cifras no cambian.`));
  }
  if (vista === "juez") {
    detalles.push(el("p", { class: "datos-juez" }, `${inf.fecha_texto}. ${inf.palabras_texto} palabras, análisis ${inf.nivel === "rapido" ? "rápido" : "completo"}.`));
  }
  return [
    cabeza,
    ...alertas,
    detalles.length ? el("details", { class: "veredicto-detalles" },
      el("summary", {}, "Cómo se ha calculado"),
      el("div", { class: "veredicto-notas" }, detalles)) : null,
  ];
}

/** Aviso de las partes del texto que Claude o Pangram no pudo leer, con un botón para ir a cada una.
 * `irA(inicio)` lleva el texto a esa posición. Devuelve [] si no falló ninguna. */
function nodosFallidos(inf, irA, nivel = "h3") {
  const fallidos = inf.bloques_fallidos || [];
  if (!fallidos.length) return [];
  return [
    el(nivel, { id: "titulo-fallidos" }, fallidos.length === 1 ? "Una parte sin leer" : `${fallidos.length} partes sin leer`),
    el("p", {}, fallidos.length === 1
      ? "Esta parte del texto no se ha podido leer del todo; el resto del análisis sí está completo:"
      : "Estas partes del texto no se han podido leer del todo; el resto del análisis sí está completo:"),
    el("ul", { class: "lista-fallidos" }, fallidos.map((f) => el("li", {},
      el("p", {}, Nucleo.textoFallido(f)),
      el("p", { class: "cita-fallido" }, `«${cita(inf.texto, f.inicio, f.fin, 90)}»`),
      el("button", {
        type: "button", class: "enlace", "aria-label": `Ir al bloque ${f.bloque} en el texto`,
        onclick: () => irA(f.inicio),
      }, "Ir a esta parte")))),
    el("p", { class: "tenue" }, "Para completarlo, pulsa «Reanalizar» cuando el servicio vuelva a responder."),
  ];
}

/** Explicación de un fragmento. `humanizador(obj)` devuelve el bloque de propuestas de reescritura (solo corrector). */
function nodosFragmento(inf, tipo, obj, vista, humanizador) {
  const corrector = vista === "corrector";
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
  const puedeHumanizar = corrector && humanizador && ((tipo === "m" && obj.tipo === "hallazgo") || (tipo === "g" && obj.intensidad >= 2));
  if (puedeHumanizar) partes.push(humanizador(obj));
  if (corrector && tipo === "m") partes.push(nodosEstilo(inf, obj));
  return partes.flat();
}

/** Máximo de caracteres de una expresión que se puede marcar como estilo (preferencias.MAX_EXPRESION). */
const MAX_EXPRESION_ESTILO = 200;

/** «Esto es mi estilo»: lo que se señala en esta marca deja de marcarse en tus próximos análisis del corrector.
 * Con motivos (rasgos o medidas) se guardan esos; si no tiene (opinión de Claude), la expresión literal. */
function nodosEstilo(inf, obj) {
  const claves = obj.claves || [];
  const expresion = inf.texto.slice(obj.inicio, obj.fin);
  const expresionNorm = expresion.replace(/\s+/g, " ").trim();
  const porExpresion = !claves.length;
  if (porExpresion && (!expresionNorm || [...expresionNorm].length > MAX_EXPRESION_ESTILO)) return null;
  const estado = el("p", { class: "tenue", "aria-live": "polite" });
  const boton = el("button", {
    type: "button", class: "boton secundario pequeno",
    onclick: async () => {
      boton.disabled = true;
      estado.textContent = "Guardando…";
      try {
        if (porExpresion) await api("/api/estilo", json({ expresion }));
        else for (const clave of claves) await api("/api/estilo", json({ clave }));
        estado.textContent = "Hecho: dejará de marcarse en tus próximos análisis (al reanalizar). Puedes quitarlo en Ajustes, «Tu estilo».";
      } catch (e) {
        estado.textContent = textoDeError(e);
        boton.disabled = false;
      }
    },
  }, "Esto es mi estilo");
  const rasgos = obj.rasgos || [];
  let explicacion;
  if (porExpresion) {
    explicacion = "Si esta expresión es tuya, no se volverá a marcar en el corrector. Las cifras del análisis no cambian: solo se oculta la marca.";
  } else if (rasgos.length && rasgos.length === claves.length) {
    explicacion = `Si «${rasgos.join("», «")}» es tu estilo, no se volverá a marcar en el corrector. Las cifras no cambian: solo se ocultan las marcas.`;
  } else if (rasgos.length) {
    explicacion = `Si lo señalado aquí («${rasgos.join("», «")}» y las medidas asociadas) es tu estilo, no se volverá a marcar en el corrector. Las cifras no cambian: solo se ocultan las marcas.`;
  } else {
    explicacion = "Si esta medida es parte de tu estilo, no se volverá a marcar en el corrector. Las cifras no cambian: solo se ocultan las marcas.";
  }
  return el("div", { class: "estilo-propio" },
    el("h4", {}, "¿Escribes así a propósito?"),
    el("p", { class: "tenue" }, explicacion),
    boton, estado);
}

// --- Propuestas de reescritura (la misma interfaz en las dos ventanas) ----------------------
// En el código sigue llamándose «humanizador» (humanizador.py, /api/humanizar); el autor solo ve este nombre.

const TITULO_REESCRITURA = "Propuestas de reescritura";
const BOTON_REESCRITURA = "Pedir propuestas de reescritura";
const AYUDA_REESCRITURA = "Hasta tres versiones de este tramo que suenan más a ti. Para tus propios textos: tú decides si aplicas alguna. Si este pasaje es como tú escribes, déjalo: no toda marca hay que corregirla.";

/** acciones: {claude, pedir(obj) → respuesta de /api/humanizar o null si ya no vale,
 *             aplicar(inicio, fin, texto) → promesa}. Los avisos llegan como error con `.aviso`. */
function crearBloqueHumanizador(obj, acciones) {
  const contenedor = el("div", { class: "humanizador" }, el("h4", {}, TITULO_REESCRITURA),
    el("p", { class: "tenue" }, AYUDA_REESCRITURA));
  if (!acciones.claude || acciones.sinConexion) {
    contenedor.append(
      el("button", { type: "button", class: "boton secundario pequeno", disabled: true, "aria-disabled": "true" }, BOTON_REESCRITURA),
      el("p", { class: "tenue" }, acciones.sinConexion
        ? "Estás trabajando sin conexión: las propuestas de reescritura necesitan enviar el fragmento a Claude. Puedes cambiarlo en Ajustes."
        : "Falta la clave de Anthropic: las propuestas de reescritura necesitan a Claude."),
    );
    return contenedor;
  }
  const estado = el("p", { class: "tenue", "aria-live": "polite" });
  const lista = el("div", { class: "lista-alternativas" });
  const bloquear = (si) => contenedor.querySelectorAll("button, textarea").forEach((n) => { n.disabled = si; });

  const aplicar = async (texto) => {
    bloquear(true);
    estado.textContent = "Reanalizando este tramo…";
    try {
      await acciones.aplicar(obj.inicio, obj.fin, texto);
      estado.textContent = "";
    } catch (e) {
      estado.textContent = textoDeError(e);
    } finally {
      bloquear(false);
    }
  };

  const tarjeta = (alt) => {
    const caja = el("div", { class: "tarjeta-alternativa" });
    const zonaEditor = el("div", { class: "alt-zona-editor", hidden: true });
    const botones = el("div", { class: "fila-controles alt-acciones" },
      el("button", { type: "button", class: "boton pequeno", onclick: () => aplicar(alt.texto) }, "Aplicar"),
      el("button", { type: "button", class: "boton secundario pequeno", onclick: () => abrirEditor(alt.texto, zonaEditor, botones) }, "Editar y aplicar"),
      el("button", {
        type: "button", class: "boton secundario pequeno",
        onclick: () => {
          caja.remove();
          if (!lista.querySelector(".tarjeta-alternativa")) estado.textContent = "Propuestas descartadas.";
        },
      }, "Descartar"));
    caja.append(el("p", { class: "alt-texto" }, alt.texto), el("p", { class: "cifra-linea alt-cifras" }, alt.resumen_cifras), botones, zonaEditor);
    return caja;
  };

  const abrirEditor = (textoInicial, zonaEditor, botones) => {
    const area = el("textarea", { class: "alt-editor", rows: "4", "aria-label": "Editar propuesta" });
    area.value = textoInicial;
    vaciar(zonaEditor, area, el("div", { class: "fila-controles" },
      el("button", {
        type: "button", class: "boton pequeno",
        onclick: () => { const editado = area.value.trim(); if (editado) aplicar(editado); },
      }, "Aplicar edición"),
      el("button", {
        type: "button", class: "boton secundario pequeno",
        onclick: () => { vaciar(zonaEditor); zonaEditor.hidden = true; botones.hidden = false; },
      }, "Cancelar")));
    zonaEditor.hidden = false;
    botones.hidden = true;
    area.focus();
  };

  const boton = el("button", {
    type: "button", class: "boton secundario pequeno",
    onclick: async () => {
      boton.disabled = true;
      estado.textContent = "Buscando propuestas que suenen a ti…";
      vaciar(lista);
      try {
        const res = await acciones.pedir(obj);
        if (!res) { estado.textContent = ""; return; }
        estado.textContent = "";
        vaciar(lista, res.aviso ? el("p", { class: "aviso" }, res.aviso) : null, (res.alternativas || []).map(tarjeta));
      } catch (e) {
        if (e.aviso) estado.textContent = textoDeError(e);
        else { estado.textContent = ""; vaciar(lista, el("p", { class: "error" }, textoDeError(e))); }
      } finally {
        boton.disabled = false;
      }
    },
  }, BOTON_REESCRITURA);
  contenedor.append(boton, estado, lista);
  return contenedor;
}

// --- Juez ---------------------------------------------------------------------------------

/** Aviso de uso del modo Juez (el mismo texto que en index.html y en el PDF). */
const AVISO_USO_JUEZ = "Para uso literario y editorial. No es una prueba concluyente ni sirve para decidir sanciones académicas.";

function porCapitulo(inf, lista, pintar) {
  if (inf.capitulos.length < 2) return [el("ol", {}, lista.map(pintar))];
  const salida = [];
  inf.capitulos.forEach((c, i) => {
    const aqui = lista.filter((x) => x.capitulo === i);
    if (aqui.length) salida.push(el("h4", {}, c.titulo), el("ol", {}, aqui.map(pintar)));
  });
  return salida;
}

/** Tabla de capítulos, pruebas e indicios del modo juez. `verEnTexto(tipo, id)` lleva al fragmento. */
function nodosPruebas(inf, verEnTexto) {
  const prueba = (m) => el("li", { class: "prueba" },
    el("blockquote", {}, `«${cita(inf.texto, m.inicio, m.fin, 600)}»`),
    m.predicciones_texto.map((t) => el("p", { class: "cifra-linea" }, t)),
    m.evidencias_texto.map((t) => el("p", { class: "cifra-linea" }, t)),
    m.rasgos.length ? el("p", {}, el("strong", {}, "Rasgos: "), m.rasgos.join(" · ")) : null,
    m.opinion_del_modelo ? el("p", { class: "tenue" }, "Opinión del modelo: no encaja en ningún rasgo de la lista.") : null,
    m.explicacion ? el("p", {}, m.explicacion) : null,
    m.pangram_texto ? el("p", { class: "tenue" }, `Pangram en este tramo: ${m.pangram_texto}`) : null,
    el("p", {}, el("button", { type: "button", class: "enlace", onclick: () => verEnTexto("m", m.id) }, "Ver en el texto")));
  const hallazgos = inf.marcas.filter((m) => m.tipo === "hallazgo");
  const confirmadas = hallazgos.filter((m) => !m.solo_claude);
  const indicios = hallazgos.filter((m) => m.solo_claude);
  const partes = [el("p", { class: "aviso aviso-uso" }, AVISO_USO_JUEZ)];
  if (inf.capitulos.length > 1) {
    partes.push(el("h3", {}, "Capítulos"), el("div", { class: "tabla-envoltorio" }, el("table", { class: "tabla" },
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Capítulo"), el("th", { scope: "col", class: "num" }, "IA"), el("th", { scope: "col", class: "num" }, "Hallazgos"))),
      el("tbody", {}, inf.capitulos.map((c) => el("tr", {}, el("td", {}, c.titulo), el("td", { class: "num" }, c.porcentaje_texto), el("td", { class: "num" }, inf.nivel === "rapido" ? "—" : String(c.hallazgos))))))));
  }
  partes.push(el("h3", {}, "Pruebas"));
  if (confirmadas.length) partes.push(...porCapitulo(inf, confirmadas, prueba));
  else if (!hallazgos.length && inf.grupos.some((g) => g.intensidad >= 2)) {
    const grupos = inf.grupos.filter((g) => g.intensidad >= 2);
    partes.push(el("p", { class: "tenue" }, "Sin lectura de Claude: estos son los grupos de párrafos que el detector propio marca."));
    partes.push(...porCapitulo(inf, grupos, (g) => el("li", { class: "prueba" },
      el("blockquote", {}, `«${cita(inf.texto, g.inicio, g.fin, 300)}»`),
      el("p", { class: "cifra-linea" }, g.texto),
      g.evidencias_texto.map((t) => el("p", { class: "cifra-linea" }, t)),
      el("p", {}, el("button", { type: "button", class: "enlace", onclick: () => verEnTexto("g", g.id) }, "Ver en el texto")))));
  } else partes.push(el("p", { class: "tenue" }, "Ninguna prueba confirmada en este análisis."));
  if (indicios.length) {
    partes.push(el("h3", {}, "Indicios no confirmados por Pangram"),
      el("p", { class: "tenue" }, "Claude los señala, pero ni Pangram ni el detector propio dan a ese tramo una puntuación de 0,5 o más."),
      ...porCapitulo(inf, indicios, prueba));
  }
  partes.push(el("p", { class: "nota-limites" }, "Ningún detector es infalible. Este informe es un indicio, no una prueba concluyente."));
  return partes;
}

/** Pide el PDF del informe y lo descarga con un nombre útil (`Nucleo.nombrePdf`). `para`: «jurado» (el del juez)
 * o «autor» (el informe para el autor). `titulo`: nombre del archivo analizado, si lo hay. */
async function descargarPdf(inf, boton, error, para = "jurado", titulo = "") {
  error.hidden = true;
  error.textContent = "";
  const textoOriginal = boton.textContent;
  boton.disabled = true;
  boton.textContent = "Generando PDF…";
  try {
    // La página cuenta posiciones en UTF-16; el servidor, en puntos de código.
    const respuesta = await fetch("/api/informe.pdf", json({ informe: Nucleo.informeACodigos(inf), para }));
    if (!respuesta.ok) {
      let datos = null;
      try { datos = await respuesta.json(); } catch (_) { /* sin cuerpo JSON */ }
      throw errorParaAutor((datos && datos.error) || "No se ha podido generar el PDF.");
    }
    const blob = await respuesta.blob();
    const url = URL.createObjectURL(blob);
    const enlace = el("a", { href: url, download: Nucleo.nombrePdf({ titulo, texto: inf.texto, para }) });
    document.body.append(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) {
    error.textContent = textoDeError(e);
    error.hidden = false;
  } finally {
    boton.disabled = false;
    boton.textContent = textoOriginal;
  }
}
