/* Detectame — cuentas puras sobre el texto y el informe, sin DOM ni red.
 * Las cargan las dos ventanas (antes que comun.js) y las pruebas de Node (tests/js), por eso van en
 * una sola variable global, `Nucleo`, y en `module.exports` cuando hay CommonJS.
 *
 * Posiciones: el servidor (Python) cuenta en puntos de código y el navegador en unidades UTF-16.
 * Sin emojis ni otros caracteres fuera del plano básico son lo mismo; con ellos no. La página pasa
 * el informe a UTF-16 al recibirlo (`informeAUtf16`) y vuelve a puntos de código lo que manda
 * (`aCodigo`, `informeACodigos`). Así el servidor siempre recibe y da puntos de código. */
(function (raiz, fabrica) {
  "use strict";
  const modulo = fabrica();
  if (typeof module === "object" && module && module.exports) module.exports = modulo;
  else raiz.Nucleo = modulo;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  /** Pasos de «Deshacer» que se guardan; al pasar de ahí se olvida el más antiguo (nunca el texto actual). */
  const MAXIMO_DESHACER = 50;

  const solapa = (a, b, c, d) => a < d && c < b;

  // --- Posiciones: puntos de código ⇄ UTF-16 ---------------------------------------------------

  const ASTRAL = /[\uD800-\uDFFF]/;

  /** Conversores de posiciones para `texto`. Sin pares sustitutos son la identidad. */
  function mapaPosiciones(texto) {
    if (!ASTRAL.test(texto)) return { identidad: true, aUtf16: (p) => p, aCodigo: (p) => p };
    const u16 = [0]; // u16[k] = unidades UTF-16 antes del punto de código k
    for (let i = 0; i < texto.length;) {
      const c = texto.charCodeAt(i);
      const par = c >= 0xd800 && c <= 0xdbff && i + 1 < texto.length
        && texto.charCodeAt(i + 1) >= 0xdc00 && texto.charCodeAt(i + 1) <= 0xdfff;
      i += par ? 2 : 1;
      u16.push(i);
    }
    const ultimo = u16.length - 1;
    const aUtf16 = (p) => u16[Math.max(0, Math.min(ultimo, p))];
    const aCodigo = (p) => {
      // Búsqueda binaria; una posición en medio de un par cuenta como el inicio de ese carácter.
      let lo = 0, hi = ultimo;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (u16[mid] <= p) lo = mid; else hi = mid - 1;
      }
      return lo;
    };
    return { identidad: false, aUtf16, aCodigo };
  }

  /** Cambia en su sitio todo `inicio`/`fin` numérico de `obj` (marcas, grupos, tramos, ventanas…). */
  function convertirPosiciones(obj, conversor) {
    if (Array.isArray(obj)) { obj.forEach((x) => convertirPosiciones(x, conversor)); return obj; }
    if (!obj || typeof obj !== "object") return obj;
    if (typeof obj.inicio === "number" && typeof obj.fin === "number") {
      obj.inicio = conversor(obj.inicio);
      obj.fin = conversor(obj.fin);
    }
    for (const [clave, valor] of Object.entries(obj)) {
      if (clave !== "texto" && valor && typeof valor === "object") convertirPosiciones(valor, conversor);
    }
    return obj;
  }

  /** El informe tal como llega del servidor, con sus posiciones pasadas a UTF-16 (en su sitio). */
  function informeAUtf16(inf) {
    if (!inf || typeof inf.texto !== "string") return inf;
    const mapa = mapaPosiciones(inf.texto);
    if (!mapa.identidad) {
      for (const [clave, valor] of Object.entries(inf)) {
        if (clave !== "texto" && valor && typeof valor === "object") convertirPosiciones(valor, mapa.aUtf16);
      }
    }
    return inf;
  }

  /** Copia del informe con las posiciones en puntos de código, para mandarla al servidor. */
  function informeACodigos(inf) {
    const copia = JSON.parse(JSON.stringify(inf));
    const mapa = mapaPosiciones(copia.texto || "");
    if (!mapa.identidad) {
      for (const [clave, valor] of Object.entries(copia)) {
        if (clave !== "texto" && valor && typeof valor === "object") convertirPosiciones(valor, mapa.aCodigo);
      }
    }
    return copia;
  }

  // --- Párrafos y subrayados ------------------------------------------------------------------

  /** Párrafos [inicio, fin) dentro de [a, b), con las posiciones del texto completo. */
  function parrafos(texto, a, b) {
    const trozos = [];
    const separador = /\n[ \t\r]*\n\s*/g; // también «\r\n\r\n»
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

  /** Corta [a, b) en trozos {texto, marca}; donde se pisan marcas manda el hallazgo y, entre iguales, la más corta. */
  function trocear(texto, a, b, marcas) {
    const aqui = marcas.filter((m) => solapa(a, b, m.inicio, m.fin));
    const cortes = new Set([a, b]);
    for (const m of aqui) { cortes.add(Math.max(a, m.inicio)); cortes.add(Math.min(b, m.fin)); }
    const orden = [...cortes].sort((x, y) => x - y);
    const salida = [];
    for (let k = 0; k < orden.length - 1; k++) {
      const x = orden[k], y = orden[k + 1];
      const encima = aqui.filter((m) => m.inicio <= x && y <= m.fin);
      encima.sort((p, q) => (p.tipo === "hallazgo" ? 0 : 1) - (q.tipo === "hallazgo" ? 0 : 1) || (p.fin - p.inicio) - (q.fin - q.inicio));
      salida.push({ texto: texto.slice(x, y), marca: encima[0] || null });
    }
    return salida;
  }

  /** Cita de [a, b) con «…» si pasa de `maximo` unidades; nunca parte un emoji por la mitad. */
  function cita(texto, a, b, maximo = 420) {
    const t = texto.slice(a, b);
    if (t.length <= maximo) return t;
    let corte = maximo;
    const c = t.charCodeAt(corte - 1);
    if (c >= 0xd800 && c <= 0xdbff) corte -= 1; // el corte caería entre las dos mitades de un par
    return `${t.slice(0, corte).trimEnd()}…`;
  }

  // --- Lista de fragmentos y nombres -----------------------------------------------------------

  /** Fragmentos sospechosos en orden de lectura: marcas y grupos del detector con intensidad ≥ 2. */
  function listaSospechosos(inf) {
    return [
      ...inf.marcas.map((m) => ({ tipo: "m", id: m.id, inicio: m.inicio, capitulo: m.capitulo })),
      ...inf.grupos.filter((g) => g.intensidad >= 2).map((g) => ({ tipo: "g", id: g.id, inicio: g.inicio, capitulo: g.capitulo })),
    ].sort((a, b) => a.inicio - b.inicio || (a.tipo === "g" ? -1 : 1));
  }

  const objetoDe = (inf, sel) => (!inf || !sel ? null : sel.tipo === "m" ? inf.marcas[sel.id] : inf.grupos[sel.id]) || null;

  /** Por qué se señala una marca, sin el «Solo Claude» delante. */
  function motivoDeMarca(m) {
    if (m.tipo === "evidencia") return (m.evidencias_texto || [])[0] || "Cifras fuera de lo normal";
    return (m.rasgos || []).length ? m.rasgos.join(" · ")
      : m.explicacion || (m.predicciones_texto || [])[0] || (m.evidencias_texto || [])[0] || "Hallazgo de Claude";
  }

  /** Una línea que diga por qué se señala el fragmento, para la lista numerada. */
  function motivoBreve(inf, s) {
    const obj = objetoDe(inf, s);
    if (!obj) return "";
    if (s.tipo === "g") return obj.texto || `Detector propio: ${obj.porcentaje_texto}`;
    const motivo = motivoDeMarca(obj);
    return obj.solo_claude && obj.tipo !== "evidencia" ? `Solo Claude · ${motivo}` : motivo;
  }

  const NIVELES = { 1: "señal leve", 2: "señal clara", 3: "señal intensa" };

  /** Cómo se llama un subrayado para un lector de pantalla: el texto, la intensidad y el motivo. */
  function nombreSubrayado(m, trozo) {
    const nivel = m.tipo === "evidencia" ? "cifras fuera de lo normal" : NIVELES[m.intensidad] || "señal";
    const tipo = m.solo_claude && m.tipo !== "evidencia" ? `${nivel}, solo Claude` : nivel;
    return `${trozo} (subrayado, ${tipo}: ${motivoDeMarca(m)})`;
  }

  /** Lo que se anuncia al terminar un análisis. */
  function anuncioTerminado(inf, sospechosos) {
    const v = inf.veredicto || {};
    const partes = ["Análisis terminado."];
    if (v.porcentaje_texto) {
      if (v.etiqueta) {
        const margen = v.margen_texto ? ` (${v.margen_texto})` : "";
        partes.push(`Veredicto: ${v.etiqueta}, ${v.porcentaje_texto} de IA${margen}.`);
      } else {
        partes.push(`Veredicto: ${v.porcentaje_texto} de IA, ${v.categoria}.`);
      }
    } else if (v.categoria) {
      partes.push(`Veredicto: ${v.categoria}.`);
    }
    partes.push(sospechosos === 0 ? "Ningún fragmento señalado."
      : sospechosos === 1 ? "1 fragmento señalado." : `${sospechosos} fragmentos señalados.`);
    return partes.join(" ");
  }

  /** ¿Merece la pena anunciar este avance? Cada bloque si hay pocos; si no, cada 10 %. */
  function avanceQueAnunciar(anterior, hecho, total) {
    if (!total || hecho <= 0 || hecho === anterior) return false;
    if (total <= 10) return true;
    return Math.floor((10 * hecho) / total) > Math.floor((10 * Math.max(0, anterior)) / total);
  }

  // --- Aplicar una alternativa -----------------------------------------------------------------

  /** Capítulo de una posición; entre capítulos, el siguiente que empiece después (como el servidor). */
  function capituloDePosicion(inf, pos) {
    const caps = inf.capitulos;
    for (let i = 0; i < caps.length; i++) {
      const t = caps[i].tramo;
      if (t.inicio <= pos && pos < t.fin) return i;
    }
    const despues = caps.findIndex((c) => c.tramo.inicio > pos);
    return despues >= 0 ? despues : Math.max(0, caps.length - 1);
  }

  function desplazarRango(obj, corte, delta) {
    if (obj.inicio >= corte) obj.inicio += delta;
    if (obj.fin >= corte) obj.fin += delta;
  }

  /** Recuenta los hallazgos de cada capítulo. Los porcentajes los rehace el servidor. */
  function contarHallazgos(inf) {
    inf.capitulos.forEach((cap, i) => {
      cap.hallazgos = inf.marcas.filter((m) => m.capitulo === i && m.tipo === "hallazgo").length;
    });
  }

  /** Tramo que se reanaliza tras cambiar [inicio, fin): los grupos que toca o, sin grupos, sus párrafos. */
  function encontrarBloque(inf, capitulo, inicio, fin) {
    const grupos = inf.grupos.filter((g) => solapa(g.inicio, g.fin, inicio, fin));
    if (grupos.length) {
      return [Math.min(inicio, ...grupos.map((g) => g.inicio)), Math.max(fin, ...grupos.map((g) => g.fin))];
    }
    const cap = inf.capitulos[capitulo];
    if (cap) {
      const tocados = parrafos(inf.texto, cap.tramo.inicio, cap.tramo.fin).filter(([pa, pb]) => solapa(pa, pb, inicio, fin));
      if (tocados.length) return [Math.min(tocados[0][0], inicio), Math.max(tocados[tocados.length - 1][1], fin)];
    }
    return [inicio, fin];
  }

  function renumerar(inf) {
    inf.marcas.forEach((m, i) => { m.id = i; m.capitulo = capituloDePosicion(inf, m.inicio); });
    inf.grupos.forEach((g, i) => { g.id = i; g.capitulo = capituloDePosicion(inf, g.inicio); });
    contarHallazgos(inf);
  }

  /** Hallazgos de Claude que hay en [a, b), para /api/reanalizar_bloque (`hallazgos_previos`): si Claude
   * no puede releer el tramo, el servidor conserva los que siguen en el texto. Los rasgos van por su id
   * (los de `inf.hallazgos`); las marcas solo traen el nombre que se ve. */
  function hallazgosPrevios(inf, a, b, maximo = 500) {
    const crudos = inf.hallazgos || [];
    return inf.marcas
      .filter((m) => m.tipo === "hallazgo" && solapa(m.inicio, m.fin, a, b))
      .slice(0, maximo)
      .map((m) => {
        const h = crudos.find((x) => x.tramo && x.tramo.inicio === m.inicio && x.tramo.fin === m.fin) || {};
        return {
          cita: inf.texto.slice(m.inicio, m.fin),
          rasgos: Array.isArray(h.rasgos) ? h.rasgos.slice() : [],
          explicacion: h.explicacion || m.explicacion || "",
          sugerencia: h.sugerencia ?? m.sugerencia ?? null,
          intensidad: Math.min(3, Math.max(1, Number(h.intensidad || m.intensidad) || 1)),
          opinion_del_modelo: Boolean(h.opinion_del_modelo ?? m.opinion_del_modelo),
        };
      });
  }

  /** Sustituye [inicio, fin) por `textoNuevo` en el informe (en su sitio): quita lo que pisaba el bloque
   * que se va a reanalizar y desplaza todo lo de después. Devuelve el bloque antes y después del cambio
   * y los hallazgos que tenía (`previos`, con sus citas del texto de antes). */
  function sustituirTramo(inf, inicio, fin, textoNuevo) {
    if (!(0 <= inicio && inicio <= fin && fin <= inf.texto.length)) throw new RangeError("Tramo fuera del texto.");
    const capitulo = capituloDePosicion(inf, inicio);
    const [bloqueIni, bloqueFinAntes] = encontrarBloque(inf, capitulo, inicio, fin);
    const delta = textoNuevo.length - (fin - inicio);
    const fuera = (t) => !solapa(t.inicio, t.fin, bloqueIni, bloqueFinAntes);
    const previos = hallazgosPrevios(inf, bloqueIni, bloqueFinAntes);

    inf.marcas = inf.marcas.filter(fuera);
    inf.grupos = inf.grupos.filter(fuera);
    inf.hallazgos = (inf.hallazgos || []).filter((h) => fuera(h.tramo));
    inf.predicciones = (inf.predicciones || []).filter((p) => fuera(p.tramo));
    inf.evidencias = (inf.evidencias || []).filter((e) => fuera(e.tramo));
    inf.ventanas = (inf.ventanas || []).filter(fuera);

    inf.texto = inf.texto.slice(0, inicio) + textoNuevo + inf.texto.slice(fin);
    for (const c of inf.capitulos) {
      desplazarRango(c.tramo, fin, delta);
      if ("texto" in c.tramo) c.tramo.texto = inf.texto.slice(c.tramo.inicio, c.tramo.fin);
    }
    for (const m of inf.marcas) desplazarRango(m, bloqueFinAntes, delta);
    for (const g of inf.grupos) desplazarRango(g, bloqueFinAntes, delta);
    for (const h of inf.hallazgos) desplazarRango(h.tramo, bloqueFinAntes, delta);
    for (const p of inf.predicciones) desplazarRango(p.tramo, bloqueFinAntes, delta);
    for (const e of inf.evidencias) desplazarRango(e.tramo, bloqueFinAntes, delta);
    for (const v of inf.ventanas) desplazarRango(v, bloqueFinAntes, delta);
    // Las partes que no se pudieron leer siguen señalando el mismo texto (se desplazan como los capítulos).
    for (const f of inf.bloques_fallidos || []) desplazarRango(f, fin, delta);
    renumerar(inf);
    return { capitulo, bloqueIni, bloqueFinAntes, bloqueFinDespues: bloqueFinAntes + delta, delta, previos };
  }

  /** Mete en el informe lo del bloque reanalizado: marcas, grupos y los hallazgos, cifras y predicciones
   * en bruto (posiciones relativas al bloque, ya en UTF-16). */
  function fusionarBloque(inf, bloqueIni, re) {
    const mover = (x) => ({ ...x, inicio: x.inicio + bloqueIni, fin: x.fin + bloqueIni });
    const moverTramo = (x) => ({ ...x, tramo: mover(x.tramo) });
    const porTramo = (a, b) => a.tramo.inicio - b.tramo.inicio;
    inf.marcas = inf.marcas.concat((re.marcas || []).map(mover)).sort((a, b) => a.inicio - b.inicio || b.fin - a.fin);
    inf.grupos = inf.grupos.concat((re.grupos || []).map(mover)).sort((a, b) => a.inicio - b.inicio);
    for (const clave of ["hallazgos", "evidencias", "predicciones"]) {
      const nuevos = (re[clave] || []).filter((x) => x && x.tramo).map(moverTramo);
      if (nuevos.length) inf[clave] = (inf[clave] || []).concat(nuevos).sort(porTramo);
    }
    renumerar(inf);
    return inf;
  }

  /** Texto del aviso de una parte que no se pudo leer. */
  function textoFallido(f) {
    return `Bloque ${f.bloque}: no lo ha podido leer ${f.servicio} (${f.motivo}).`;
  }

  /** Índice del párrafo (de `inicios`, ordenados) donde cae `pos`: el último que empieza antes o en ella. */
  function parrafoDePosicion(inicios, pos) {
    let k = 0;
    for (let i = 0; i < inicios.length; i++) if (inicios[i] <= pos) k = i;
    return k;
  }

  // --- Deshacer --------------------------------------------------------------------------------

  /** Pila nueva con `instantanea` encima y, como mucho, `maximo` pasos. */
  function apilarDeshacer(pila, instantanea, maximo = MAXIMO_DESHACER) {
    const nueva = pila.concat([instantanea]);
    return nueva.length > maximo ? nueva.slice(nueva.length - maximo) : nueva;
  }

  /** Ediciones a mano que quedan al deshacer `previo` sin perder lo escrito después del cambio.
   * Si el autor ha reescrito a mano el mismo capítulo del cambio, no se deshace: devuelve un aviso. */
  function edicionesTrasDeshacer(previo, actuales) {
    const antes = previo.ediciones || {};
    const resultado = { ...antes };
    for (const [cap, texto] of Object.entries(actuales || {})) {
      if (antes[cap] === texto) continue;
      if (Number(cap) === previo.capituloCambiado) {
        return { aviso: "Has editado a mano el capítulo del cambio después de aplicarlo: deshazlo a mano o pulsa «Reanalizar»." };
      }
      resultado[cap] = texto; // escrito después del cambio, en otro capítulo: se queda
    }
    return { ediciones: resultado };
  }

  // --- Texto editado por el autor --------------------------------------------------------------

  /** Texto completo con los capítulos que ha editado el autor. `ediciones`: capítulo → texto. */
  function componerTexto(texto, capitulos, ediciones) {
    let salida = texto;
    // De atrás adelante, para que las posiciones de los capítulos anteriores sigan valiendo.
    for (let i = capitulos.length - 1; i >= 0; i--) {
      const editado = ediciones[i];
      if (editado === undefined || editado === null) continue;
      const t = capitulos[i].tramo;
      const original = salida.slice(t.inicio, t.fin);
      // Lo leído de la pantalla va sin blancos en los bordes: se conservan los del original.
      const delante = original.trim() ? /^\s*/.exec(original)[0] : "";
      const detras = original.trim() ? /\s*$/.exec(original)[0] : "";
      salida = salida.slice(0, t.inicio) + delante + editado + detras + salida.slice(t.fin);
    }
    return salida;
  }

  /** Limpia lo que devuelve `innerText` del capítulo pintado: espacios duros, saltos de Windows y líneas de sobra. */
  function normalizarPintado(crudo) {
    return crudo.replace(/\r\n?/g, "\n").replace(/ /g, " ").replace(/\n[ \t]*\n(?:[ \t]*\n)+/g, "\n\n").trim();
  }

  const BLOQUES = new Set(["DIV", "P", "LI", "BLOCKQUOTE", "H1", "H2", "H3", "H4", "H5", "H6"]);

  /** Texto de un árbol de nodos sin depender de que esté a la vista (innerText de un nodo oculto
   * pierde los saltos de párrafo). Se salta los botones del margen. Un <p> separa con línea en
   * blanco, un <div> con salto y un <br> es un salto. */
  function textoDeNodos(nodo) {
    const partes = [];
    const salto = (n) => { partes.push({ salto: n }); };
    const recorrer = (x) => {
      if (x.nodeType === 3) { partes.push(x.nodeValue || ""); return; }
      if (x.nodeType !== 1) return;
      const nombre = String(x.nodeName).toUpperCase();
      if (nombre === "BUTTON" || (x.classList && x.classList.contains && x.classList.contains("margen"))) return;
      if (nombre === "BR") { partes.push("\n"); return; }
      const bloque = BLOQUES.has(nombre);
      const n = nombre === "P" ? 2 : 1;
      if (bloque) salto(n);
      for (const hijo of x.childNodes || []) recorrer(hijo);
      if (bloque) salto(n);
    };
    for (const hijo of nodo.childNodes || []) recorrer(hijo);
    // Los saltos de bloque seguidos se funden en el mayor, como hace el navegador con innerText.
    let salida = "", pendiente = 0;
    for (const p of partes) {
      if (typeof p === "object") { pendiente = Math.max(pendiente, p.salto); continue; }
      if (!p) continue;
      if (pendiente && salida) salida += "\n".repeat(pendiente);
      pendiente = 0;
      salida += p;
    }
    return normalizarPintado(salida);
  }

  // --- Atajos de teclado -----------------------------------------------------------------------

  /** Paso de j/k (1, -1) o 0 si no toca: desactivados, con modificadores, escribiendo o en un campo. */
  function pasoDeAtajo(evento, { activos = true, enCampo = false } = {}) {
    if (!activos || enCampo || evento.isComposing || evento.ctrlKey || evento.altKey || evento.metaKey) return 0;
    if (evento.key === "j") return 1;
    if (evento.key === "k") return -1;
    return 0;
  }

  // --- Tipómetro y bienvenida ------------------------------------------------------------------

  /** Dónde va la aguja del tipómetro (0–100), o null si el veredicto no tiene cifra.
   * `porcentaje_ia` llega del servidor entre 0 y 1. */
  function valorAguja(veredicto) {
    const p = veredicto && veredicto.porcentaje_ia;
    if (typeof p !== "number" || !Number.isFinite(p)) return null;
    return Math.max(0, Math.min(100, Math.round(p * 1000) / 10));
  }

  /** «alto», «medio» o «bajo» según la categoría que da el servidor (el rojo solo para «alto»). */
  function nivelVeredicto(categoria) {
    const c = String(categoria || "").toLowerCase();
    if (c === "probablemente ia") return "alto";
    if (c === "probablemente humano") return "bajo";
    if (c === "mixto") return "medio";
    return null;
  }

  /** El nivel del veredicto: el que manda el servidor (tiene en cuenta la zona gris y el margen); si un
   * informe antiguo no lo trae, el de la categoría. */
  function nivelDe(veredicto) {
    const n = veredicto && veredicto.nivel;
    if (n === "alto" || n === "medio" || n === "bajo") return n;
    return nivelVeredicto(veredicto && veredicto.categoria);
  }

  /** La bienvenida sale la primera vez: sin libros, sin clave y sin haberla cerrado. */
  function debeVerBienvenida({ libros = 0, claude = false, cerrada = false, demo = false } = {}) {
    return !demo && !cerrada && !claude && libros === 0;
  }

  /** Qué hacer con la ventana de resultados cuando acaba un análisis que acaba de pedir el autor.
   * Solo se abre sola en la ventana propia (WebView2): en el navegador, un window.open que llega segundos
   * después del clic lo bloquea el filtro de ventanas emergentes, así que se invita a pulsar «Ver resultados»
   * (salvo que esa ventana ya esté abierta: el canal ya la avisa). */
  function trasTerminar({ recienLanzado = false, ventanaPropia = false, abierta = false } = {}) {
    if (!recienLanzado) return "nada";
    if (ventanaPropia) return "abrir";
    return abierta ? "nada" : "invitar";
  }

  /** Libros que se pintan de una vez en la biblioteca; «Mostrar más» añade otros tantos. */
  const LIBROS_POR_TANDA = 24;

  /** Minúsculas y sin tildes, para buscar «galdos» y encontrar «Galdós». */
  const plegar = (t) => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

  /** Los libros cuyo título, autor o capa contienen todas las palabras de `consulta` (sin mirar tildes). */
  function filtrarLibros(libros, consulta) {
    const palabras = plegar(consulta).split(/\s+/).filter(Boolean);
    if (!palabras.length) return libros.slice();
    return libros.filter((lb) => {
      const pajar = plegar(`${lb.titulo} ${lb.autor} ${lb.capa_texto || ""} ${lb.anio_texto || ""}`);
      return palabras.every((p) => pajar.includes(p));
    });
  }

  /** Cuántos libros se enseñan: al menos `minimo` (para no esconder el que se acaba de editar) y
   * nunca más de los que hay. */
  function librosVisibles(total, limite, minimo = 0) {
    return Math.min(total, Math.max(limite, minimo));
  }

  // --- Sin veredicto, errores, progreso y nombres de archivo ----------------------------------

  /** Categoría que da el servidor cuando no hay cifra (veredicto.SIN_VEREDICTO). */
  const SIN_VEREDICTO = "sin veredicto";

  /** Por qué no hay cifra y qué hacer, en palabras de escritor; null si hay veredicto.
   * `motivo`: «detector» (análisis rápido sin el detector preparado) o «lectura» (completo, pero Claude no
   * pudo leer nada y tampoco hay detector ni Pangram). `acciones`: botones que ofrecer, en orden:
   * «biblioteca» (preparar el detector), «completo» (analizar con explicaciones), «ajustes» (poner la clave)
   * y «reanalizar» (volver a intentarlo). */
  function motivoSinVeredicto(inf, { claude = false, sinConexion = false } = {}) {
    const v = (inf && inf.veredicto) || {};
    if (v.categoria !== SIN_VEREDICTO || v.porcentaje_texto) return null;
    const completoDisponible = claude && !sinConexion;
    if (inf.nivel === "completo") {
      return {
        motivo: "lectura",
        titulo: "Esta vez no hay cifra",
        texto: "Claude no ha podido leer el texto y tu detector todavía no está preparado, así que no tengo con qué medirlo. "
          + "Suele ser cosa de la conexión o de la clave: vuelve a intentarlo dentro de un rato y, si se repite, revisa la clave en Ajustes.",
        acciones: ["reanalizar", "ajustes"],
      };
    }
    let siguiente;
    let acciones;
    if (completoDisponible) {
      siguiente = "Tienes dos caminos: añadir en Biblioteca textos escritos por tres IA distintas (los ejemplos que trae Detectame y otros de ChatGPT y Gemini, por ejemplo) para que tu detector aprenda, "
        + "o pedir el análisis completo, en el que Claude lee el texto y explica cada marca (cuesta unos céntimos).";
      acciones = ["biblioteca", "completo"];
    } else if (sinConexion) {
      siguiente = "Añade en Biblioteca textos escritos por tres IA distintas (los ejemplos que trae Detectame y otros de ChatGPT y Gemini, por ejemplo) para que tu detector aprenda. "
        + "El análisis completo, con Claude, está apagado porque trabajas sin conexión.";
      acciones = ["biblioteca"];
    } else {
      siguiente = "Añade en Biblioteca textos escritos por tres IA distintas (los ejemplos que trae Detectame y otros de ChatGPT y Gemini, por ejemplo) para que tu detector aprenda, "
        + "o pon tu clave de Anthropic en Ajustes y pide el análisis completo, en el que Claude lee el texto y explica cada marca.";
      acciones = ["biblioteca", "ajustes"];
    }
    return {
      motivo: "detector",
      titulo: "Todavía no puedo darte una cifra",
      texto: `No es que tu texto esté limpio: es que me falta aprender cómo escribe una IA. ${siguiente}`,
      acciones,
    };
  }

  /** Qué decir en el panel del fragmento cuando no hay nada elegido. El lápiz rojo solo se queda en el bote
   * cuando de verdad se ha podido medir y no hay nada. */
  function textoSinSeleccion(inf, haySospechosos, estado = {}) {
    if (haySospechosos) return "Pulsa un subrayado o un porcentaje del margen para ver por qué.";
    const sinVeredicto = motivoSinVeredicto(inf, estado);
    if (sinVeredicto && sinVeredicto.motivo === "detector") {
      return "Sin tu detector preparado no puedo señalar fragmentos con fundamento. Que no haya subrayados no quiere decir que el texto esté limpio.";
    }
    if (sinVeredicto) {
      return "Como no se ha podido leer el texto, no hay fragmentos señalados. Que no haya subrayados no quiere decir que el texto esté limpio.";
    }
    const basePequena = ((inf && inf.avisos) || []).some((a) => a.startsWith("Base de referencia pequeña"));
    if (basePequena) {
      return "No hay ningún fragmento señalado, pero eso aún no significa nada: con la biblioteca casi vacía no hay con qué comparar. "
        + "Añade libros en «Biblioteca» o lanza el análisis completo.";
    }
    return "No hay ningún fragmento señalado en este texto. El lápiz rojo se queda en el bote.";
  }

  /** Lo que se le dice al autor cuando algo falla. Los mensajes del servidor (llevan `estado`) y los que
   * redacta la propia página (`paraAutor`, o un texto suelto) se enseñan tal cual; cualquier otro es un
   * fallo interno de JavaScript, en inglés técnico, y se sustituye por uno que diga qué hacer. */
  const MENSAJE_FALLO_INTERNO = "Algo se ha torcido por dentro de Detectame (no es culpa de tu texto). "
    + "Vuelve a intentarlo; si se repite, cierra el programa y ábrelo otra vez.";
  function mensajeParaAutor(e) {
    if (typeof e === "string") return e || MENSAJE_FALLO_INTERNO;
    if (e && (e.paraAutor || e.aviso || typeof e.estado === "number") && e.message) return e.message;
    return MENSAJE_FALLO_INTERNO;
  }
  const esFalloInterno = (e) => mensajeParaAutor(e) === MENSAJE_FALLO_INTERNO && typeof e !== "string";

  /** Rótulo del progreso de un análisis. Cerrar la ventana propia apaga Detectame (y el análisis con ella),
   * así que no se promete lo contrario. */
  function textoProgreso(hecho, total) {
    const aviso = "No cierres Detectame hasta que termine.";
    if (!hecho) return `${total > 1 ? `Analizando ${total} partes…` : "Analizando…"} ${aviso}`;
    const pct = Math.floor((100 * hecho) / Math.max(1, total));
    return `Analizando… ${pct} % (parte ${hecho} de ${total}). ${aviso}`;
  }

  /** Nombre del PDF: «Informe del jurado - El faro - 2026-12-17.pdf». El título sale del archivo subido
   * (sin extensión) o, si se pegó el texto, de sus primeras palabras. Sin caracteres que Windows no admite. */
  function nombrePdf({ titulo = "", texto = "", para = "jurado", fecha = new Date() } = {}) {
    const limpiar = (t) => String(t || "").replace(/[\\/:*?"<>|\u0000-\u001f«»]+/g, " ").replace(/\s+/g, " ").trim();
    let base = limpiar(String(titulo || "").replace(/\.(docx|txt|md|epub|pdf)$/i, ""));
    if (!base) {
      const primera = String(texto || "").split(/\n/).map((l) => l.trim()).find(Boolean) || "";
      const palabras = limpiar(primera).split(" ").filter(Boolean);
      base = palabras.slice(0, 6).join(" ").replace(/[.,;:¡!¿?…—–-]+$/, "");
      if (palabras.length > 6) base += "…";
    }
    if (base.length > 60) base = `${base.slice(0, 59).trim()}…`;
    const d = fecha instanceof Date ? fecha : new Date(fecha);
    const dos = (n) => String(n).padStart(2, "0");
    const dia = `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())}`;
    const quien = para === "autor" ? "Informe para el autor" : "Informe del jurado";
    return `${[quien, base, dia].filter(Boolean).join(" - ")}.pdf`;
  }

  return {
    SIN_VEREDICTO, motivoSinVeredicto, textoSinSeleccion, MENSAJE_FALLO_INTERNO, mensajeParaAutor, esFalloInterno, textoProgreso, nombrePdf,
    LIBROS_POR_TANDA, filtrarLibros, librosVisibles,
    MAXIMO_DESHACER, solapa, mapaPosiciones, convertirPosiciones, informeAUtf16, informeACodigos,
    parrafos, trocear, cita, listaSospechosos, objetoDe, motivoDeMarca, motivoBreve, nombreSubrayado,
    anuncioTerminado, avanceQueAnunciar, capituloDePosicion, desplazarRango, contarHallazgos,
    encontrarBloque, hallazgosPrevios, sustituirTramo, fusionarBloque, textoFallido, parrafoDePosicion, apilarDeshacer, edicionesTrasDeshacer,
    componerTexto, normalizarPintado, textoDeNodos, pasoDeAtajo, valorAguja, nivelVeredicto, nivelDe, debeVerBienvenida, trasTerminar,
  };
});
