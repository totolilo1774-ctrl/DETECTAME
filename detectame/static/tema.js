/* Detectame — tema de colores y tamaño del texto elegidos por el usuario (Ajustes → Apariencia).
 * Se carga en <head>, antes de pintar, para que no se vea un destello con los colores o la letra de antes.
 * La elección vive en localStorage, compartido por la ventana principal y la de resultados:
 * al cambiarla en una, el evento «storage» la aplica en la otra al instante.
 * El tamaño se aplica a la letra de la raíz (100 % = 16 px): todo lo demás va en rem y crece con ella. */
(function () {
  "use strict";
  const CLAVE = "detectame-tema";
  const TEMAS = ["sistema", "claro", "oscuro", "papel", "contraste"];
  const CLAVE_TAMANO = "detectame-tamano";
  const TAMANOS = ["90", "100", "115", "130", "150"];

  function leer(clave, validos, porDefecto) {
    try {
      const v = localStorage.getItem(clave);
      return validos.includes(v) ? v : porDefecto;
    } catch (_) {
      return porDefecto;
    }
  }

  function guardar(clave, valor) {
    try { localStorage.setItem(clave, valor); } catch (_) { /* sin almacenamiento: solo esta vez */ }
  }

  function aplicar(tema) {
    if (tema === "sistema") document.documentElement.removeAttribute("data-tema");
    else document.documentElement.setAttribute("data-tema", tema);
    document.querySelectorAll('input[name="tema"]').forEach((r) => { r.checked = r.value === tema; });
  }

  function aplicarTamano(tamano) {
    document.documentElement.style.fontSize = tamano === "100" ? "" : `${tamano}%`;
    // Con la letra muy grande, la barra lateral se queda en los iconos (estilo.css, [data-tamano]).
    document.documentElement.setAttribute("data-tamano", tamano);
    document.querySelectorAll('input[name="tamano"]').forEach((r) => { r.checked = r.value === tamano; });
  }

  aplicar(leer(CLAVE, TEMAS, "sistema"));
  aplicarTamano(leer(CLAVE_TAMANO, TAMANOS, "100"));

  window.addEventListener("storage", (e) => {
    if (e.key === CLAVE) aplicar(leer(CLAVE, TEMAS, "sistema"));
    if (e.key === CLAVE_TAMANO) aplicarTamano(leer(CLAVE_TAMANO, TAMANOS, "100"));
  });

  document.addEventListener("DOMContentLoaded", () => {
    aplicar(leer(CLAVE, TEMAS, "sistema"));
    aplicarTamano(leer(CLAVE_TAMANO, TAMANOS, "100"));
    document.querySelectorAll('input[name="tema"]').forEach((r) => {
      r.addEventListener("change", () => {
        if (!r.checked) return;
        guardar(CLAVE, r.value);
        aplicar(r.value);
      });
    });
    document.querySelectorAll('input[name="tamano"]').forEach((r) => {
      r.addEventListener("change", () => {
        if (!r.checked) return;
        guardar(CLAVE_TAMANO, r.value);
        aplicarTamano(r.value);
      });
    });
  });
})();
