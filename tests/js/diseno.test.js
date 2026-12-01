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
