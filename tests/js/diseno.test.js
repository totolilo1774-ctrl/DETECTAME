// Pruebas de las cuentas del tipómetro y de la bienvenida (nucleo.js).
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const N = require("../../detectame/static/nucleo.js");

test("la aguja va donde dice la cifra, entre 0 y 100", () => {
  assert.equal(N.valorAguja({ porcentaje_ia: 0.72 }), 72);
  assert.equal(N.valorAguja({ porcentaje_ia: 0 }), 0);
  assert.equal(N.valorAguja({ porcentaje_ia: 1 }), 100);
  assert.equal(N.valorAguja({ porcentaje_ia: 0.4567 }), 45.7);
  assert.equal(N.valorAguja({ porcentaje_ia: 1.3 }), 100);
  assert.equal(N.valorAguja({ porcentaje_ia: -0.1 }), 0);
});

test("sin cifra no hay aguja", () => {
  assert.equal(N.valorAguja({ porcentaje_ia: null }), null);
  assert.equal(N.valorAguja({}), null);
  assert.equal(N.valorAguja(null), null);
  assert.equal(N.valorAguja({ porcentaje_ia: Number.NaN }), null);
});

test("el rojo es solo para «probablemente IA»", () => {
  assert.equal(N.nivelVeredicto("probablemente IA"), "alto");
  assert.equal(N.nivelVeredicto("mixto"), "medio");
  assert.equal(N.nivelVeredicto("probablemente humano"), "bajo");
  assert.equal(N.nivelVeredicto("sin veredicto"), null);
  assert.equal(N.nivelVeredicto(undefined), null);
});

test("la bienvenida sale solo la primera vez: sin libros, sin clave y sin cerrarla", () => {
  assert.equal(N.debeVerBienvenida({ libros: 0, claude: false }), true);
  assert.equal(N.debeVerBienvenida({ libros: 3, claude: false }), false);
  assert.equal(N.debeVerBienvenida({ libros: 0, claude: true }), false);
  assert.equal(N.debeVerBienvenida({ libros: 0, claude: false, cerrada: true }), false);
  assert.equal(N.debeVerBienvenida({ libros: 0, claude: false, demo: true }), false);
  assert.equal(N.debeVerBienvenida(), true);
});

const LIBROS = [
  { titulo: "Fortunata y Jacinta", autor: "Benito Pérez Galdós", capa_texto: "clásicos", anio_texto: "1887" },
  { titulo: "La Regenta", autor: "Leopoldo Alas Clarín", capa_texto: "clásicos", anio_texto: "1885" },
  { titulo: "Nada", autor: "Carmen Laforet", capa_texto: "moderna", anio_texto: "1945" },
];

test("la biblioteca se filtra por título, autor o capa, sin mirar tildes ni mayúsculas", () => {
  assert.deepEqual(N.filtrarLibros(LIBROS, "galdos").map((l) => l.titulo), ["Fortunata y Jacinta"]);
  assert.deepEqual(N.filtrarLibros(LIBROS, "CLÁSICOS").length, 2);
  assert.deepEqual(N.filtrarLibros(LIBROS, "carmen nada").map((l) => l.titulo), ["Nada"]);
  assert.deepEqual(N.filtrarLibros(LIBROS, "  ").length, 3);
  assert.deepEqual(N.filtrarLibros(LIBROS, "tolkien"), []);
  assert.notEqual(N.filtrarLibros(LIBROS, ""), LIBROS, "devuelve una copia");
});

test("la biblioteca enseña los libros por tandas sin esconder el que se está editando", () => {
  assert.equal(N.LIBROS_POR_TANDA, 24);
  assert.equal(N.librosVisibles(366, 24), 24);
  assert.equal(N.librosVisibles(10, 24), 10);
  assert.equal(N.librosVisibles(366, 24, 40), 40);
  assert.equal(N.librosVisibles(30, 24, 40), 30);
});

test("al terminar, la ventana de resultados solo se abre sola en la ventana propia", () => {
  // En el navegador, window.open sin un clic del autor lo bloquea el filtro de ventanas emergentes.
  assert.equal(N.trasTerminar({ recienLanzado: true, ventanaPropia: true, abierta: false }), "abrir");
  assert.equal(N.trasTerminar({ recienLanzado: true, ventanaPropia: true, abierta: true }), "abrir");
  assert.equal(N.trasTerminar({ recienLanzado: true, ventanaPropia: false, abierta: false }), "invitar");
  assert.equal(N.trasTerminar({ recienLanzado: true, ventanaPropia: false, abierta: true }), "nada");
  assert.equal(N.trasTerminar({ recienLanzado: false, ventanaPropia: true, abierta: false }), "nada");
});

test("el nivel lo decide el servidor (zona gris) y, sin él, la categoría", () => {
  assert.equal(N.nivelDe({ nivel: "medio", categoria: "probablemente IA" }), "medio");
  assert.equal(N.nivelDe({ categoria: "probablemente IA" }), "alto");
  assert.equal(N.nivelDe({ nivel: "raro", categoria: "mixto" }), "medio");
  assert.equal(N.nivelDe(null), null);
});

test("anuncioTerminado usa la etiqueta y el margen cuando llegan del servidor", () => {
  assert.equal(
    N.anuncioTerminado({ veredicto: { porcentaje_texto: "75 %", etiqueta: "Sin conclusión clara", margen_texto: "± 30 puntos", categoria: "probablemente IA" } }, 2),
    "Análisis terminado. Veredicto: Sin conclusión clara, 75 % de IA (± 30 puntos). 2 fragmentos señalados.",
  );
});
