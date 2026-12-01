// Para que `node --test tests/js` funcione también en Node 22+ (que toma la carpeta como un archivo):
// carga todas las pruebas de esta carpeta. Con `node --test tests/js/*.test.js` se pueden pasar sueltas.
"use strict";

const fs = require("node:fs");
const path = require("node:path");

for (const nombre of fs.readdirSync(__dirname).sort()) {
  if (nombre.endsWith(".test.js")) require(path.join(__dirname, nombre));
}
