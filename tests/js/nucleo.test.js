// Pruebas de las cuentas puras de la página (detectame/static/nucleo.js). Sin dependencias:
//   node --test tests/js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const RUTA = path.join(__dirname, "..", "..", "detectame", "static", "nucleo.js");
const N = require(RUTA);

const copia = (x) => JSON.parse(JSON.stringify(x));

/** Informe mínimo con la forma del de /api/tareas (posiciones en UTF-16, como lo usa la página). */
function informe(texto, { capitulos = null, marcas = [], grupos = [] } = {}) {
  const caps = (capitulos || [[0, texto.length]]).map(([a, b], i) => ({
    titulo: `Capítulo ${i + 1}`, tramo: { inicio: a, fin: b, texto: texto.slice(a, b) }, hallazgos: 0,
  }));
  const inf = {
    texto, nivel: "rapido", capitulos: caps,
    marcas: marcas.map(([a, b, extra], i) => ({
      id: i, tipo: "hallazgo", inicio: a, fin: b, intensidad: 2, estilo: "solido", solo_claude: false,
      rasgos: ["Triada"], explicacion: null, predicciones_texto: [], evidencias_texto: [], capitulo: 0, ...(extra || {}),
    })),
    grupos: grupos.map(([a, b, p], i) => ({ id: i, inicio: a, fin: b, probabilidad: p, intensidad: p >= 0.8 ? 3 : p >= 0.5 ? 2 : 0, capitulo: 0 })),
    hallazgos: marcas.map(([a, b]) => ({ tramo: { inicio: a, fin: b, texto: texto.slice(a, b) }, evidencias: [] })),
    predicciones: grupos.map(([a, b, p]) => ({ tramo: { inicio: a, fin: b, texto: texto.slice(a, b) }, probabilidad_ia: p })),
    evidencias: [], ventanas: [],
    veredicto: { porcentaje_texto: "42 %", categoria: "mixto" },
  };
  inf.marcas.forEach((m) => { m.capitulo = N.capituloDePosicion(inf, m.inicio); });
  inf.grupos.forEach((g) => { g.capitulo = N.capituloDePosicion(inf, g.inicio); });
  N.contarHallazgos(inf);
  return inf;
}

const pos = (texto, trozo, desde = 0) => {
  const i = texto.indexOf(trozo, desde);
  assert.ok(i >= 0, `no está «${trozo}»`);
  return [i, i + trozo.length];
};

// --- Carga en el navegador ----------------------------------------------------------------

test("en el navegador deja una sola variable global, Nucleo", () => {
  const contexto = {};
  vm.createContext(contexto);
  vm.runInContext(fs.readFileSync(RUTA, "utf8"), contexto);
  assert.equal(typeof contexto.Nucleo, "object");
  assert.equal(typeof contexto.Nucleo.sustituirTramo, "function");
  assert.deepEqual(Object.keys(contexto).filter((k) => k !== "Nucleo"), []);
});

// --- Posiciones: puntos de código ⇄ UTF-16 ------------------------------------------------

test("sin emojis las posiciones no cambian (y no se recorre nada)", () => {
  const m = N.mapaPosiciones("—¿También? —dijo él, pequeño y ñoño.");
  assert.equal(m.identidad, true);
  assert.equal(m.aUtf16(7), 7);
  assert.equal(m.aCodigo(7), 7);
});

test("con emojis convierte en los dos sentidos", () => {
  const texto = "a😀b👍🏽c";
  // Puntos de código: a 😀 b 👍 🏽 c  → 0 1 2 3 4 5 (6 al final)
  const m = N.mapaPosiciones(texto);
  assert.equal(m.identidad, false);
  assert.deepEqual([0, 1, 2, 3, 4, 5, 6].map(m.aUtf16), [0, 1, 3, 4, 6, 8, 9]);
  assert.deepEqual([0, 1, 3, 4, 6, 8, 9].map(m.aCodigo), [0, 1, 2, 3, 4, 5, 6]);
  // En medio de un par cuenta como el inicio de ese carácter.
  assert.equal(m.aCodigo(2), 1);
  assert.equal([...texto].length, 6);
});

test("informeAUtf16 coloca las marcas sobre el texto aunque haya emojis delante", () => {
  const texto = "Hola 😀😀 mundo. —No es solo eso: es también lo otro —dijo.";
  const objetivoU16 = pos(texto, "es también lo otro");
  const enCodigos = (u) => [...texto.slice(0, u)].length;
  const [a, b] = objetivoU16.map(enCodigos);
  assert.notEqual(a, objetivoU16[0]); // sin convertir caería mal
  const delServidor = {
    texto, capitulos: [{ titulo: "Todo", tramo: { inicio: 0, fin: [...texto].length, texto } }],
    marcas: [{ id: 0, inicio: a, fin: b, tipo: "hallazgo" }],
    grupos: [{ id: 0, inicio: 0, fin: [...texto].length }],
    hallazgos: [{ tramo: { inicio: a, fin: b, texto: "x" }, evidencias: [{ tramo: { inicio: a, fin: b, texto: "x" } }] }],
    ventanas: [{ inicio: a, fin: b, puntuacion: 0.9 }],
    resumen_libro: { capitulos_sospechosos: [{ indice: 0, titulo: "Todo" }] },
  };
  const original = copia(delServidor);
  const inf = N.informeAUtf16(delServidor);
  assert.equal(inf.texto.slice(inf.marcas[0].inicio, inf.marcas[0].fin), "es también lo otro");
  assert.equal(inf.capitulos[0].tramo.fin, texto.length);
  assert.equal(inf.hallazgos[0].evidencias[0].tramo.inicio, objetivoU16[0]);
  assert.equal(inf.ventanas[0].fin, objetivoU16[1]);
  assert.equal(inf.resumen_libro.capitulos_sospechosos[0].indice, 0);
  // De vuelta al servidor: puntos de código otra vez, sin tocar el de la página.
  const vuelta = N.informeACodigos(inf);
  assert.deepEqual(vuelta, original);
  assert.equal(inf.marcas[0].inicio, objetivoU16[0]);
});

// --- Párrafos, subrayados y citas -----------------------------------------------------------

test("parrafos: líneas en blanco con espacios, tabuladores y saltos de Windows", () => {
  const texto = "  Uno.\n \t\nDos\nsigue.\r\n\r\nTres.  \n\n\n";
  const ps = N.parrafos(texto, 0, texto.length).map(([a, b]) => texto.slice(a, b));
  assert.deepEqual(ps, ["Uno.", "Dos\nsigue.", "Tres."]);
  assert.deepEqual(N.parrafos(texto, 3, 3), []);
  // Un rango que empieza a mitad de párrafo da posiciones del texto completo.
  const [[a, b]] = N.parrafos(texto, 4, 6);
  assert.equal(texto.slice(a, b), "o.");
});

test("trocear: manda el hallazgo sobre la cifra y, entre iguales, el más corto", () => {
  const texto = "AAAA BBBB CCCC";
  const marcas = [
    { id: 0, tipo: "evidencia", inicio: 0, fin: 14 },
    { id: 1, tipo: "hallazgo", inicio: 5, fin: 14 },
    { id: 2, tipo: "hallazgo", inicio: 5, fin: 9 },
  ];
  const t = N.trocear(texto, 0, texto.length, marcas);
  assert.deepEqual(t.map((x) => [x.texto, x.marca && x.marca.id]), [["AAAA ", 0], ["BBBB", 2], [" CCCC", 1]]);
  assert.equal(t.map((x) => x.texto).join(""), texto);
  // Una marca que se sale del párrafo solo pinta lo de dentro; las contiguas no se funden.
  const u = N.trocear(texto, 5, 9, [{ id: 0, tipo: "hallazgo", inicio: 0, fin: 7 }, { id: 1, tipo: "hallazgo", inicio: 7, fin: 9 }]);
  assert.deepEqual(u.map((x) => [x.texto, x.marca.id]), [["BB", 0], ["BB", 1]]);
});

test("cita: recorta con puntos suspensivos sin partir un emoji", () => {
  assert.equal(N.cita("—¿Qué?", 0, 6), "—¿Qué?");
  const texto = "abc😀def";
  assert.equal(N.cita(texto, 0, texto.length, 4), "abc…"); // el corte caía entre las dos mitades
  assert.equal(N.cita(texto, 0, texto.length, 5), "abc😀…");
  assert.equal(N.cita("uno   dos", 0, 9, 6), "uno…");
  for (let max = 1; max < texto.length; max++) {
    const c = N.cita(texto, 0, texto.length, max);
    assert.ok(!/[\uD800-\uDBFF](?![\uDC00-\uDFFF])/.test(c), `mitad suelta con máximo ${max}`);
  }
});

// --- Nombres y anuncios ------------------------------------------------------------------

test("el nombre de un subrayado dice el texto, la intensidad y el motivo", () => {
  const base = { tipo: "hallazgo", rasgos: ["Triada", "Cierre redondo"], solo_claude: false, evidencias_texto: [], predicciones_texto: [] };
  assert.equal(N.nombreSubrayado({ ...base, intensidad: 3 }, "Era así."), "Era así. (subrayado, señal intensa: Triada · Cierre redondo)");
  assert.match(N.nombreSubrayado({ ...base, intensidad: 2 }, "x"), /señal clara/);
  assert.match(N.nombreSubrayado({ ...base, intensidad: 1, solo_claude: true, rasgos: [], explicacion: "Suena hueco." }, "x"),
    /señal leve, solo Claude: Suena hueco\./);
  assert.match(N.nombreSubrayado({ tipo: "evidencia", intensidad: 1, evidencias_texto: ["3 veces más comas"] }, "x"),
    /cifras fuera de lo normal: 3 veces más comas/);
});

test("lista de sospechosos y motivo breve", () => {
  const inf = informe("Uno. Dos. Tres.", {
    marcas: [[5, 9, { solo_claude: true, rasgos: [], explicacion: "Hueco" }]], grupos: [[0, 4, 0.9], [10, 15, 0.2]],
  });
  inf.grupos[0].texto = "Detector propio: 90 %";
  const lista = N.listaSospechosos(inf);
  assert.deepEqual(lista.map((s) => s.tipo + s.id), ["g0", "m0"]); // el grupo flojo no entra
  assert.equal(N.motivoBreve(inf, lista[1]), "Solo Claude · Hueco");
  assert.equal(N.motivoBreve(inf, lista[0]), "Detector propio: 90 %");
  assert.equal(N.motivoBreve(inf, { tipo: "m", id: 7 }), "");
});

test("anuncios del análisis", () => {
  assert.equal(N.anuncioTerminado({ veredicto: { porcentaje_texto: "42 %", categoria: "mixto" } }, 3),
    "Análisis terminado. Veredicto: 42 % de IA, mixto. 3 fragmentos señalados.");
  assert.equal(N.anuncioTerminado({ veredicto: { categoria: "sin veredicto" } }, 1),
    "Análisis terminado. Veredicto: sin veredicto. 1 fragmento señalado.");
  assert.match(N.anuncioTerminado({}, 0), /Ningún fragmento/);
  // Pocos bloques: todos; muchos: cada 10 %; nunca el mismo dos veces.
  assert.equal(N.avanceQueAnunciar(-1, 1, 4), true);
  assert.equal(N.avanceQueAnunciar(1, 1, 4), false);
  const dichos = [];
  let ultimo = -1;
  for (let h = 0; h <= 100; h++) if (N.avanceQueAnunciar(ultimo, h, 100)) { dichos.push(h); ultimo = h; }
  assert.deepEqual(dichos, [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]);
});

test("atajos j/k: se pueden apagar y nunca saltan escribiendo ni con modificadores", () => {
  const e = (key, extra = {}) => ({ key, ...extra });
  assert.equal(N.pasoDeAtajo(e("j")), 1);
  assert.equal(N.pasoDeAtajo(e("k")), -1);
  assert.equal(N.pasoDeAtajo(e("J")), 0);
  assert.equal(N.pasoDeAtajo(e("j"), { activos: false }), 0);
  assert.equal(N.pasoDeAtajo(e("j"), { enCampo: true }), 0);
  for (const mod of ["ctrlKey", "altKey", "metaKey", "isComposing"]) assert.equal(N.pasoDeAtajo(e("k", { [mod]: true })), 0, mod);
});

// --- Capítulos y bloques -------------------------------------------------------------------

test("capituloDePosicion: en el borde, entre capítulos y al final", () => {
  const texto = "Uno uno.\n\n\nDos dos.";
  const inf = informe(texto, { capitulos: [[0, 8], [11, texto.length]] });
  assert.equal(N.capituloDePosicion(inf, 0), 0);
  assert.equal(N.capituloDePosicion(inf, 7), 0);
  assert.equal(N.capituloDePosicion(inf, 8), 1); // blanco entre capítulos: el siguiente, como el servidor
  assert.equal(N.capituloDePosicion(inf, 11), 1);
  assert.equal(N.capituloDePosicion(inf, texto.length), 1);
});

test("encontrarBloque: los grupos que toca o, si no hay, sus párrafos", () => {
  const texto = "Primero aquí.\n\nSegundo párrafo largo.\n\nTercero.";
  const [a, b] = pos(texto, "párrafo");
  const sin = informe(texto);
  assert.deepEqual(N.encontrarBloque(sin, 0, a, b), pos(texto, "Segundo párrafo largo."));
  const con = informe(texto, { grupos: [[0, 37, 0.9]] });
  assert.deepEqual(N.encontrarBloque(con, 0, a, b), [0, 37]);
});

// --- Aplicar una alternativa ---------------------------------------------------------------

const LIBRO = [
  "Capítulo 1",
  "—¿Vienes? —preguntó Inés—. No es solo una cena: es también una despedida.",
  "Ella asintió. El café 😀 se enfriaba, pequeño y amargo.",
  "Capítulo 2",
  "Llovía. Nadie dijo nada durante un rato largo, y eso también era una respuesta.",
].join("\n\n");

function libro() {
  const c2 = LIBRO.indexOf("Capítulo 2");
  const [m1a, m1b] = pos(LIBRO, "No es solo una cena: es también una despedida.");
  const [m2a, m2b] = pos(LIBRO, "pequeño y amargo");
  const [m3a, m3b] = pos(LIBRO, "y eso también era una respuesta");
  const [p2a, p2b] = pos(LIBRO, "Ella asintió. El café 😀 se enfriaba, pequeño y amargo.");
  return informe(LIBRO, {
    capitulos: [[0, c2 - 2], [c2, LIBRO.length]],
    marcas: [[m1a, m1b], [m2a, m2b, { intensidad: 1 }], [m3a, m3b, { intensidad: 3 }]],
    grupos: [[p2a, p2b, 0.85], [m3a - 20, LIBRO.length, 0.6]],
  });
}

function comprobarCoherencia(inf) {
  // Los tramos de los capítulos siguen sobre el texto, en orden y sin solaparse.
  let anterior = 0;
  for (const c of inf.capitulos) {
    assert.ok(c.tramo.inicio >= anterior && c.tramo.inicio <= c.tramo.fin && c.tramo.fin <= inf.texto.length);
    assert.equal(c.tramo.texto, inf.texto.slice(c.tramo.inicio, c.tramo.fin));
    anterior = c.tramo.fin;
  }
  assert.equal(inf.capitulos[inf.capitulos.length - 1].tramo.fin, inf.texto.length);
  inf.marcas.forEach((m, i) => { assert.equal(m.id, i); assert.ok(m.inicio < m.fin && m.fin <= inf.texto.length); });
  inf.grupos.forEach((g, i) => assert.equal(g.id, i));
}

for (const [nombre, nuevo] of [["más largo", "No era solo una cena —ni mucho menos—: era la última, y los dos lo sabían."],
  ["más corto", "Era una despedida."], ["vacío", ""]]) {
  test(`sustituirTramo con un texto ${nombre}: el texto queda exacto y lo de después se desplaza`, () => {
    const inf = libro();
    const antes = copia(inf);
    const [i, j] = pos(LIBRO, "No es solo una cena: es también una despedida.");
    const corte = N.sustituirTramo(inf, i, j, nuevo);
    assert.equal(inf.texto, LIBRO.slice(0, i) + nuevo + LIBRO.slice(j));
    assert.equal(corte.delta, nuevo.length - (j - i));
    assert.equal(corte.capitulo, 0);
    comprobarCoherencia(inf);
    // El capítulo 2 conserva su texto en su nuevo sitio.
    assert.equal(inf.capitulos[1].tramo.texto, antes.capitulos[1].tramo.texto);
    assert.equal(inf.capitulos[1].tramo.inicio, antes.capitulos[1].tramo.inicio + corte.delta);
    // La marca cambiada se va; las de después señalan el mismo texto que antes.
    assert.equal(inf.marcas.length, 2);
    const textos = inf.marcas.map((m) => inf.texto.slice(m.inicio, m.fin));
    assert.deepEqual(textos, ["pequeño y amargo", "y eso también era una respuesta"]);
    assert.deepEqual(inf.marcas.map((m) => m.capitulo), [0, 1]);
    assert.equal(inf.capitulos[1].hallazgos, 1);
    // El bloque reanalizado es el párrafo entero tras el cambio.
    assert.equal(inf.texto.slice(corte.bloqueIni, corte.bloqueFinDespues),
      `—¿Vienes? —preguntó Inés—. ${nuevo}`.slice(0));
  });
}

test("sustituirTramo: lo de antes del bloque no se mueve y un tramo fuera del texto se rechaza", () => {
  const inf = libro();
  const [i, j] = pos(LIBRO, "y eso también era una respuesta");
  const antes = copia(inf);
  N.sustituirTramo(inf, i, j, "y aquel silencio respondía");
  assert.deepEqual(inf.capitulos[0], antes.capitulos[0]);
  assert.deepEqual(inf.marcas.slice(0, 2), antes.marcas.slice(0, 2));
  assert.throws(() => N.sustituirTramo(libro(), 5, LIBRO.length + 1, "x"), RangeError);
});

test("sustituirTramo con tramos sin texto (el servidor ya no lo repite) no se lo inventa", () => {
  const inf = libro();
  for (const c of inf.capitulos) delete c.tramo.texto;
  const [i, j] = pos(LIBRO, "pequeño y amargo");
  N.sustituirTramo(inf, i, j, "amargo");
  assert.deepEqual(inf.capitulos.map((c) => Object.keys(c.tramo)), [["inicio", "fin"], ["inicio", "fin"]]);
  assert.equal(inf.texto.slice(inf.capitulos[1].tramo.inicio).startsWith("Capítulo 2"), true);
});

test("varios cambios seguidos en el mismo capítulo, con emoji y rayas, dan el texto esperado", () => {
  const inf = libro();
  let esperado = LIBRO;
  const cambios = [
    ["pequeño y amargo", "diminuto, amarguísimo 😬"],
    ["Ella asintió.", "—Sí —dijo ella."],
    ["—¿Vienes? —preguntó Inés—.", "—¿Vienes o no? —insistió Inés—."],
  ];
  for (const [viejo, nuevo] of cambios) {
    const [i, j] = pos(inf.texto, viejo);
    N.sustituirTramo(inf, i, j, nuevo);
    esperado = esperado.replace(viejo, nuevo);
    assert.equal(inf.texto, esperado);
    comprobarCoherencia(inf);
  }
  assert.equal(inf.texto.slice(inf.capitulos[1].tramo.inicio, inf.capitulos[1].tramo.inicio + 10), "Capítulo 2");
  // La única marca que no tocaba ningún cambio sigue en su sitio.
  assert.deepEqual(inf.marcas.map((m) => inf.texto.slice(m.inicio, m.fin)), ["y eso también era una respuesta"]);
});

test("fusionarBloque coloca las marcas nuevas, las ordena y renumera", () => {
  const inf = libro();
  const [i, j] = pos(LIBRO, "pequeño y amargo");
  const corte = N.sustituirTramo(inf, i, j, "pequeño, amargo y frío");
  const bloque = inf.texto.slice(corte.bloqueIni, corte.bloqueFinDespues);
  const [a, b] = pos(bloque, "amargo y frío");
  N.fusionarBloque(inf, corte.bloqueIni, {
    marcas: [{ tipo: "hallazgo", inicio: a, fin: b, intensidad: 3, rasgos: [] }],
    grupos: [{ inicio: 0, fin: bloque.length, probabilidad: 0.7, intensidad: 2 }],
  });
  comprobarCoherencia(inf);
  assert.deepEqual(inf.marcas.map((m) => inf.texto.slice(m.inicio, m.fin)),
    ["No es solo una cena: es también una despedida.", "amargo y frío", "y eso también era una respuesta"]);
  assert.deepEqual(inf.marcas.map((m) => m.capitulo), [0, 0, 1]);
  assert.equal(inf.grupos[0].inicio, corte.bloqueIni);
  assert.equal(inf.capitulos[0].hallazgos, 2);
});

test("las posiciones del bloque reanalizado se pasan a UTF-16 con el texto del bloque", () => {
  const bloque = "El café 😀 se enfriaba, amargo.";
  const enCodigos = [...bloque.slice(0, bloque.indexOf("amargo"))].length;
  const re = { marcas: [{ inicio: enCodigos, fin: enCodigos + 6 }], grupos: [] };
  N.convertirPosiciones(re, N.mapaPosiciones(bloque).aUtf16);
  assert.equal(bloque.slice(re.marcas[0].inicio, re.marcas[0].fin), "amargo");
});

// --- Deshacer ------------------------------------------------------------------------------

test("la pila de deshacer guarda como mucho 50 pasos y olvida los más antiguos", () => {
  let pila = [];
  for (let k = 0; k < 120; k++) pila = N.apilarDeshacer(pila, { paso: k });
  assert.equal(N.MAXIMO_DESHACER, 50);
  assert.equal(pila.length, 50);
  assert.equal(pila[0].paso, 70);
  assert.equal(pila[49].paso, 119);
  assert.equal(N.apilarDeshacer([], { paso: 0 }, 3).length, 1);
});

test("deshacer devuelve el informe exacto de antes, paso a paso", () => {
  const inf = libro();
  let pila = [];
  const fotos = [];
  for (const [viejo, nuevo] of [["pequeño y amargo", "amargo"], ["Llovía.", "Llovía a mares 🌧️."]]) {
    fotos.push(JSON.stringify(inf));
    pila = N.apilarDeshacer(pila, { informe: copia(inf), ediciones: {}, capituloCambiado: N.capituloDePosicion(inf, inf.texto.indexOf(viejo)) });
    const [i, j] = pos(inf.texto, viejo);
    N.sustituirTramo(inf, i, j, nuevo);
  }
  const ultimo = pila.pop();
  assert.equal(JSON.stringify(ultimo.informe), fotos[1]);
  assert.equal(JSON.stringify(pila.pop().informe), fotos[0]);
  assert.equal(JSON.parse(fotos[0]).texto, LIBRO);
});

test("deshacer no pierde lo escrito a mano después del cambio", () => {
  const previo = { ediciones: { 2: "cap. 2 editado antes" }, capituloCambiado: 0 };
  // Editado después en otro capítulo: se queda.
  assert.deepEqual(N.edicionesTrasDeshacer(previo, { 2: "cap. 2 editado antes", 1: "cap. 1 escrito después" }).ediciones,
    { 2: "cap. 2 editado antes", 1: "cap. 1 escrito después" });
  // Reescrito a mano el mismo capítulo del cambio: no se deshace, se avisa.
  const r = N.edicionesTrasDeshacer(previo, { 0: "el capítulo del cambio, reescrito" });
  assert.equal(r.ediciones, undefined);
  assert.match(r.aviso, /Reanalizar/);
  assert.deepEqual(N.edicionesTrasDeshacer(previo, { 2: "cap. 2 editado antes" }).ediciones, { 2: "cap. 2 editado antes" });
});

// --- Texto editado por el autor --------------------------------------------------------------

test("componerTexto empalma dos capítulos editados, de atrás adelante", () => {
  const texto = "Uno.\n\nCapítulo 2\n\nDos dos.\n\nCapítulo 3\n\nTres.";
  const c2 = pos(texto, "Capítulo 2\n\nDos dos.");
  const c3 = pos(texto, "Capítulo 3\n\nTres.");
  const caps = [[0, 4], c2, c3].map(([a, b]) => ({ tramo: { inicio: a, fin: b } }));
  const ediciones = { 0: "Uno, más largo — con raya —.", 2: "Capítulo 3\n\nTres 🌙." };
  assert.equal(N.componerTexto(texto, caps, ediciones),
    "Uno, más largo — con raya —.\n\nCapítulo 2\n\nDos dos.\n\nCapítulo 3\n\nTres 🌙.");
  assert.equal(N.componerTexto(texto, caps, {}), texto);
  assert.equal(N.componerTexto(texto, caps, { 1: "" }), "Uno.\n\n\n\nCapítulo 3\n\nTres.");
});

test("componerTexto conserva los blancos de los bordes del capítulo original", () => {
  const texto = "A.\n\n  Capítulo 2\n\nB.\n\n";
  const caps = [{ tramo: { inicio: 0, fin: 2 } }, { tramo: { inicio: 2, fin: texto.length } }];
  assert.equal(N.componerTexto(texto, caps, { 1: "Capítulo 2\n\nBe." }), "A.\n\n  Capítulo 2\n\nBe.\n\n");
});

test("normalizarPintado: espacios duros, saltos de Windows y líneas de sobra", () => {
  assert.equal(N.normalizarPintado("\n—Hola —dijo.\r\n\r\n\r\n \nY ya.\n\n"), "—Hola —dijo.\n\nY ya.");
  assert.equal(N.normalizarPintado("Verso uno\nverso dos\n\nOtra"), "Verso uno\nverso dos\n\nOtra");
});

/** Nodos de mentira con lo justo de la interfaz del DOM. */
const txt = (v) => ({ nodeType: 3, nodeValue: v, childNodes: [] });
const elem = (nombre, hijos = [], clases = []) => ({
  nodeType: 1, nodeName: nombre, childNodes: hijos, classList: { contains: (c) => clases.includes(c) },
});

test("textoDeNodos lee el capítulo pintado aunque no se vea, sin los botones del margen", () => {
  const raiz = elem("DIV", [
    elem("DIV", [elem("BUTTON", [txt("90 %")], ["margen"]), elem("P", [txt("—¿Vienes? "), elem("MARK", [txt("No es solo")]), txt(" eso.")])], ["parrafo"]),
    elem("DIV", [elem("P", [txt("Verso uno"), elem("BR"), txt("verso dos 😀")])], ["parrafo"]),
    elem("DIV", [txt("Párrafo nuevo escrito a mano")]), // lo que crea contenteditable al pulsar Intro
  ]);
  assert.equal(N.textoDeNodos(raiz), "—¿Vienes? No es solo eso.\n\nVerso uno\nverso dos 😀\n\nPárrafo nuevo escrito a mano");
});

test("leer lo pintado y componer de nuevo deja el libro igual si no se ha tocado", () => {
  const inf = libro();
  const cap = inf.capitulos[0].tramo;
  const pintado = elem("DIV", N.parrafos(inf.texto, cap.inicio, cap.fin).map(([a, b]) =>
    elem("DIV", [elem("P", N.trocear(inf.texto, a, b, inf.marcas).map((t) => (t.marca ? elem("MARK", [txt(t.texto)]) : txt(t.texto))))], ["parrafo"])));
  const leido = N.textoDeNodos(pintado);
  assert.equal(leido, cap.texto);
  assert.equal(N.componerTexto(inf.texto, inf.capitulos, { 0: leido }), LIBRO);
});


// --- Hallazgos previos, partes sin leer y bloque reanalizado completo ------------------------

test("hallazgosPrevios manda los hallazgos del bloque con la cita y los rasgos por su id", () => {
  const inf = libro();
  const [a, b] = pos(LIBRO, "No es solo una cena: es también una despedida.");
  inf.hallazgos[0] = { tramo: { inicio: a, fin: b, texto: "x" }, rasgos: ["contraste_no_es"], explicacion: "Fórmula hecha.",
    sugerencia: "Dilo sin el «no es».", intensidad: 3, opinion_del_modelo: false };
  inf.marcas[0].rasgos = ["Contraste «no es X, es Y»"]; // el nombre que se ve, no el id
  const p = N.hallazgosPrevios(inf, 0, LIBRO.indexOf("Capítulo 2"));
  assert.equal(p.length, 2); // la cifra del capítulo 2 y las evidencias no entran
  assert.deepEqual(p[0], { cita: "No es solo una cena: es también una despedida.", rasgos: ["contraste_no_es"],
    explicacion: "Fórmula hecha.", sugerencia: "Dilo sin el «no es».", intensidad: 3, opinion_del_modelo: false });
  assert.equal(p[1].cita, "pequeño y amargo");
  assert.deepEqual(p[1].rasgos, []); // sin hallazgo en bruto: sin ids que inventar
  assert.equal(N.hallazgosPrevios(inf, 0, LIBRO.length, 1).length, 1);
});

test("sustituirTramo devuelve los hallazgos que tenía el bloque, con la cita del texto de antes", () => {
  const inf = libro();
  const [i, j] = pos(LIBRO, "Ella asintió.");
  const corte = N.sustituirTramo(inf, i, j, "Ella dijo que sí.");
  assert.deepEqual(corte.previos.map((h) => h.cita), ["pequeño y amargo"]);
  assert.ok(inf.texto.slice(corte.bloqueIni, corte.bloqueFinDespues).includes("pequeño y amargo"));
});

test("las partes sin leer se desplazan con el cambio y siguen señalando su texto", () => {
  const inf = libro();
  const c2 = inf.capitulos[1].tramo;
  inf.bloques_fallidos = [{ bloque: 2, inicio: c2.inicio, fin: c2.fin, servicio: "Claude", motivo: "no hay conexión con Claude" }];
  const antes = LIBRO.slice(c2.inicio, c2.fin);
  const [i, j] = pos(LIBRO, "pequeño y amargo");
  N.sustituirTramo(inf, i, j, "diminuto");
  const f = inf.bloques_fallidos[0];
  assert.equal(inf.texto.slice(f.inicio, f.fin), antes);
  assert.equal(N.textoFallido(f), "Bloque 2: no lo ha podido leer Claude (no hay conexión con Claude).");
});

test("las partes sin leer llegan en puntos de código y se pasan a UTF-16", () => {
  const texto = "😀😀 Uno.\n\nDos dos.";
  const a = [...texto.slice(0, texto.indexOf("Dos"))].length;
  const inf = N.informeAUtf16({ texto, bloques_fallidos: [{ bloque: 2, inicio: a, fin: a + 8, servicio: "Pangram", motivo: "sin saldo" }] });
  const f = inf.bloques_fallidos[0];
  assert.equal(texto.slice(f.inicio, f.fin), "Dos dos.");
  assert.equal(N.informeACodigos(inf).bloques_fallidos[0].inicio, a);
});

test("fusionarBloque mete también los hallazgos en bruto (con sus rasgos) para el siguiente cambio", () => {
  const inf = libro();
  const [i, j] = pos(LIBRO, "Llovía.");
  const corte = N.sustituirTramo(inf, i, j, "Llovía mucho.");
  const bloque = inf.texto.slice(corte.bloqueIni, corte.bloqueFinDespues);
  const [a, b] = pos(bloque, "Llovía mucho.");
  N.fusionarBloque(inf, corte.bloqueIni, {
    marcas: [{ tipo: "hallazgo", inicio: a, fin: b, intensidad: 2, rasgos: ["Frase corta"] }], grupos: [],
    hallazgos: [{ tramo: { inicio: a, fin: b, texto: "Llovía mucho." }, rasgos: ["frase_corta"], explicacion: "Seco.", intensidad: 2 }],
    claude_fallo: true,
  });
  const h = inf.hallazgos.find((x) => x.rasgos && x.rasgos[0] === "frase_corta");
  assert.equal(inf.texto.slice(h.tramo.inicio, h.tramo.fin), "Llovía mucho.");
  const previos = N.hallazgosPrevios(inf, h.tramo.inicio, h.tramo.fin);
  assert.deepEqual(previos.map((p) => [p.cita, p.rasgos]), [["Llovía mucho.", ["frase_corta"]]]);
});

test("parrafoDePosicion elige el párrafo donde cae la posición", () => {
  assert.equal(N.parrafoDePosicion([0, 10, 30], 0), 0);
  assert.equal(N.parrafoDePosicion([0, 10, 30], 12), 1);
  assert.equal(N.parrafoDePosicion([0, 10, 30], 99), 2);
  assert.equal(N.parrafoDePosicion([5, 10], 1), 0);
});
// --- Sin veredicto, errores, progreso y nombres de PDF -------------------------------------

const sinCifra = (nivel) => ({ nivel, avisos: [], veredicto: { categoria: "sin veredicto", porcentaje_texto: null } });

test("sin veredicto en el rápido: el motivo es el detector y se ofrece Biblioteca y el completo si hay clave", () => {
  const conClave = N.motivoSinVeredicto(sinCifra("rapido"), { claude: true });
  assert.equal(conClave.motivo, "detector");
  assert.equal(conClave.titulo, "Todavía no puedo darte una cifra");
  assert.match(conClave.texto, /^No es que tu texto esté limpio/);
  assert.deepEqual(conClave.acciones, ["biblioteca", "completo"]);
  assert.deepEqual(N.motivoSinVeredicto(sinCifra("rapido"), { claude: false }).acciones, ["biblioteca", "ajustes"]);
  assert.deepEqual(N.motivoSinVeredicto(sinCifra("rapido"), { claude: true, sinConexion: true }).acciones, ["biblioteca"]);
  for (const r of [conClave, N.motivoSinVeredicto(sinCifra("rapido"))]) assert.doesNotMatch(r.texto, /detector propio|bloque|capa/);
});

test("sin veredicto en el completo: Claude no pudo leer; se ofrece volver a intentarlo", () => {
  const r = N.motivoSinVeredicto(sinCifra("completo"), { claude: true });
  assert.equal(r.motivo, "lectura");
  assert.deepEqual(r.acciones, ["reanalizar", "ajustes"]);
});

test("con cifra no hay motivo de sin veredicto", () => {
  const inf = { nivel: "rapido", avisos: [], veredicto: { categoria: "sin conclusión clara", porcentaje_texto: "40 %" } };
  assert.equal(N.motivoSinVeredicto(inf, { claude: true }), null);
});

test("el lápiz rojo solo se queda en el bote cuando de verdad se ha medido", () => {
  const sin = N.textoSinSeleccion(sinCifra("rapido"), false);
  assert.doesNotMatch(sin, /lápiz rojo/);
  assert.match(sin, /Sin tu detector preparado no puedo señalar fragmentos/);
  assert.doesNotMatch(N.textoSinSeleccion(sinCifra("completo"), false), /lápiz rojo/);
  const medido = { nivel: "rapido", avisos: [], veredicto: { categoria: "pocas señales de IA", porcentaje_texto: "8 %" } };
  assert.match(N.textoSinSeleccion(medido, false), /lápiz rojo se queda en el bote/);
  assert.match(N.textoSinSeleccion(medido, true), /^Pulsa un subrayado/);
});

test("mensajeParaAutor: los del servidor y los de la página pasan; los internos de JavaScript, no", () => {
  const delServidor = Object.assign(new Error("La clave de Anthropic no es válida."), { estado: 400 });
  assert.equal(N.mensajeParaAutor(delServidor), "La clave de Anthropic no es válida.");
  assert.equal(N.mensajeParaAutor(Object.assign(new Error("Hecho a mano."), { paraAutor: true })), "Hecho a mano.");
  assert.equal(N.mensajeParaAutor("Texto propio."), "Texto propio.");
  let interno;
  try { null.before(); } catch (e) { interno = e; }
  assert.equal(N.mensajeParaAutor(interno), N.MENSAJE_FALLO_INTERNO);
  assert.equal(N.mensajeParaAutor(new TypeError("Failed to fetch")), N.MENSAJE_FALLO_INTERNO);
  assert.equal(N.mensajeParaAutor(undefined), N.MENSAJE_FALLO_INTERNO);
  assert.ok(N.esFalloInterno(interno));
  assert.ok(!N.esFalloInterno(delServidor));
  assert.match(N.MENSAJE_FALLO_INTERNO, /cierra el programa y ábrelo otra vez/);
});

test("el progreso no promete que se pueda cerrar y no habla de bloques", () => {
  const t = N.textoProgreso(6, 30);
  assert.equal(t, "Analizando… 20 % (parte 6 de 30). No cierres Detectame hasta que termine.");
  assert.equal(N.textoProgreso(0, 3), "Analizando 3 partes… No cierres Detectame hasta que termine.");
  assert.doesNotMatch(t + N.textoProgreso(0, 3) + N.textoProgreso(0, 1), /pestaña|bloque/);
});

test("nombrePdf: título del archivo o primeras palabras, destinatario y fecha", () => {
  const fecha = new Date(2026, 11, 17);
  assert.equal(N.nombrePdf({ titulo: "El faro.docx", para: "autor", fecha }), "Informe para el autor - El faro - 2026-12-17.pdf");
  assert.equal(N.nombrePdf({ titulo: "El faro.docx", fecha }), "Informe del jurado - El faro - 2026-12-17.pdf");
  assert.equal(N.nombrePdf({ texto: "\n\nLa tarde caía sobre el pueblo como una manta vieja.", fecha }),
    "Informe del jurado - La tarde caía sobre el pueblo… - 2026-12-17.pdf");
  assert.equal(N.nombrePdf({ titulo: 'a/b:c*"d?.pdf', fecha }), "Informe del jurado - a b c d - 2026-12-17.pdf");
  assert.ok(N.nombrePdf({ titulo: "x".repeat(200), fecha }).length < 100);
  assert.equal(N.nombrePdf({ fecha }), "Informe del jurado - 2026-12-17.pdf");
});
