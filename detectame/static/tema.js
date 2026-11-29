/* Detectame — tema de colores elegido por el usuario (Configuración → Apariencia).
 * Se carga en <head>, antes de pintar, para que no se vea un destello con los colores de otro tema.
 * La elección vive en localStorage, compartido por la ventana principal y la de resultados:
 * al cambiarla en una, el evento «storage» la aplica en la otra al instante. */
(function () {
  "use strict";
  const CLAVE = "detectame-tema";
  const TEMAS = ["sistema", "claro", "oscuro", "papel", "contraste"];

  function leer() {
    try {
      const t = localStorage.getItem(CLAVE);
      return TEMAS.includes(t) ? t : "sistema";
    } catch (_) {
      return "sistema";
    }
  }

  function aplicar(tema) {
    if (tema === "sistema") document.documentElement.removeAttribute("data-tema");
    else document.documentElement.setAttribute("data-tema", tema);
    document.querySelectorAll('input[name="tema"]').forEach((r) => { r.checked = r.value === tema; });
  }

  aplicar(leer());

  window.addEventListener("storage", (e) => { if (e.key === CLAVE) aplicar(leer()); });

  document.addEventListener("DOMContentLoaded", () => {
    aplicar(leer());
    document.querySelectorAll('input[name="tema"]').forEach((r) => {
      r.addEventListener("change", () => {
        if (!r.checked) return;
        try { localStorage.setItem(CLAVE, r.value); } catch (_) { /* sin almacenamiento: solo esta vez */ }
        aplicar(r.value);
      });
    });
  });
})();
