"""Del informe a lo que se ve: cifras ya redactadas en español y marcas sobre el texto.

La página no formatea números ni decide intensidades: todo sale de aquí, para que la web y el
PDF (Tarea 13) digan lo mismo. También las cifras rehechas tras una reescritura (`recomponer`).
"""

from dataclasses import asdict
from datetime import datetime
from types import SimpleNamespace

from detectame.analisis import Informe, Presupuesto, _media_ponderada
from detectame.formato import num, pct
from detectame.metricas import Rasgo
from detectame.preferencias import claves_y_expresiones, normalizar_expresion
from detectame.textos import Tramo, contar_palabras
from detectame.veredicto import AVISO_RESPALDO, SIN_VEREDICTO, UMBRAL_ALTO, UMBRAL_BAJO, _categoria, _entero

UMBRAL_SOPORTE = 0.5
FUENTES = {"propio": "detector propio", "pangram": "Pangram", "respaldo": "lectura de Claude"}
SIN_VEREDICTO_TEXTO = (
    "El análisis rápido no da porcentaje sin el detector propio. "
    "Entrénalo en «Biblioteca» o lanza el análisis completo."
)
SIN_CIFRA = "—"
TOP_RESUMEN = 3
LECTURAS_CLAUDE = {
    "probablemente IA": "Claude, por su parte, cree que probablemente es IA.",
    "probablemente humano": "Claude, por su parte, lo ve probablemente humano.",
    "mixto": "Claude, por su parte, lo ve mixto.",
}
ETIQUETA_POCAS = "Pocas señales de IA"
ETIQUETA_GRIS = "Sin conclusión clara"
ETIQUETA_MUCHAS = "Muchas señales de IA"
NOTA_ZONA_GRIS = (
    "Sin conclusión clara: la cifra cae entre el 30 % y el 70 %, o su margen de error no deja claro de qué "
    "lado de la mitad está. Con esta cifra no se puede concluir nada sobre el texto."
)
NOTA_MARGEN_PROPIO_SIN_MEDIR = (
    "Margen sin medir: el detector se entrenó con una versión anterior del programa o sin textos de prueba "
    "bastantes. Vuelve a entrenar el detector en «Biblioteca» para medirlo."
)
NOTA_MARGEN_PANGRAM = "Margen sin medir: Detectame no puede medir el error de la cifra de Pangram."
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")


def intensidad(x: float) -> int:
    """≥ 0,8 → 3; ≥ 0,5 → 2; si no → 1."""
    return 3 if x >= 0.8 else 2 if x >= 0.5 else 1


def _solapa(a: int, b: int, c: int, d: int) -> bool:
    return a < d and c < b


def _porcentaje(p: float | None) -> str | None:
    return None if p is None else pct(100 * p)


def fecha_texto(iso: str) -> str:
    f = datetime.fromisoformat(iso)
    return f"{f.day} de {_MESES[f.month - 1]} de {f.year}, {f:%H:%M}"


def _sin_repetir(textos: list[str]) -> list[str]:
    return list(dict.fromkeys(t for t in textos if t))


def _margen_texto(m: float | None) -> str:
    if m is None:
        return "margen sin medir"
    return "± menos de 1 punto" if m < 0.5 else f"± {num(m)} {'punto' if num(m) == '1' else 'puntos'}"


def zona_y_margen(v: dict) -> dict:
    """Lo que se lee primero: la etiqueta en palabras, si cae en la zona gris, el color (`nivel`) y el
    margen de error al lado de la cifra. Sale de la cifra y del margen; la página no lo calcula."""
    p = v.get("porcentaje_ia")
    m = v.get("margen")
    m = float(m) if isinstance(m, (int, float)) and not isinstance(m, bool) else None
    if p is None:
        return {"zona_gris": False, "etiqueta": None, "nivel": None, "margen_texto": None, "margen_nota": None,
                "zona_gris_nota": None}
    e = _entero(p)
    gris = 100 * UMBRAL_BAJO < e < 100 * UMBRAL_ALTO or (m is not None and e - m <= 50 <= e + m)
    if gris:
        etiqueta, nivel = ETIQUETA_GRIS, "medio"
    elif e >= 100 * UMBRAL_ALTO:
        etiqueta, nivel = ETIQUETA_MUCHAS, "alto"
    else:
        etiqueta, nivel = ETIQUETA_POCAS, "bajo"
    if m is not None:
        w = v.get("margen_palabras")
        tamano = f" de unas {num(w)} palabras" if isinstance(w, int) and not isinstance(w, bool) else ""
        cota = num(max(m, 1))
        unidad = "punto" if cota == "1" else "puntos"
        nota = (f"Margen de error medido al entrenar el detector: en 9 de cada 10 textos de prueba{tamano}, "
                f"la cifra se alejó de la realidad menos de {cota} {unidad}.")
    elif v.get("fuente") == "pangram":
        nota = NOTA_MARGEN_PANGRAM
    else:
        nota = NOTA_MARGEN_PROPIO_SIN_MEDIR
    return {"zona_gris": gris, "etiqueta": etiqueta, "nivel": nivel, "margen_texto": _margen_texto(m),
            "margen_nota": nota, "zona_gris_nota": NOTA_ZONA_GRIS if gris else None}


def cabeza_veredicto(v: dict) -> list[str]:
    """«Sin conclusión clara», «50 % de IA, ± 5 puntos»; sin cifra, la categoría con mayúscula."""
    cifra = v.get("porcentaje_texto") or _porcentaje(v.get("porcentaje_ia"))
    cat = str(v.get("categoria") or "")
    if not cifra:
        return [cat[:1].upper() + cat[1:]]
    z = zona_y_margen(v)
    return [z["etiqueta"], f"{cifra} de IA, {z['margen_texto']}"]


def _veredicto(v: dict) -> dict:
    v = dict(v)
    fuente = str(v.get("fuente") or "respaldo")
    v["fuente"] = fuente
    v["porcentaje_texto"] = _porcentaje(v.get("porcentaje_ia"))
    # Sin veredicto no hay fuente que nombrar: «respaldo» es un nombre interno del programa.
    v["fuente_texto"] = None if v.get("categoria") == SIN_VEREDICTO else FUENTES.get(fuente, fuente)
    v["segunda_opinion_texto"] = None
    if v.get("segunda_opinion") is not None:
        texto = f"Pangram: {pct(100 * v['segunda_opinion'])} de IA"
        if v.get("pangram_parcial") and v.get("pangram_bloques"):
            n, m = v["pangram_bloques"]
            texto += f" (sobre {num(n)} de {num(m)} bloques)"
        v["segunda_opinion_texto"] = texto
    categoria = str(v.get("categoria") or "")
    v["categoria"] = categoria
    if categoria == SIN_VEREDICTO:
        v["sin_veredicto_texto"] = v.get("detector_no_fiable") or SIN_VEREDICTO_TEXTO
    else:
        v["sin_veredicto_texto"] = None
    lectura = str(v.get("lectura_claude") or "")
    v["lectura_claude"] = lectura
    v["lectura_claude_texto"] = LECTURAS_CLAUDE.get(lectura, f"Claude, por su parte, lo ve {lectura}.") if lectura else None
    if fuente == "respaldo" and not v.get("aviso") and categoria != SIN_VEREDICTO:
        v["aviso"] = AVISO_RESPALDO
    v.update(zona_y_margen(v))
    return v


def _resumen_libro(inf: Informe, v: dict, claves_estilo: set[str] | None = None) -> dict:
    """Lo de arriba del todo (spec §7.7): veredicto en una línea, capítulos más sospechosos y
    rasgos más frecuentes frente a la base (por cociente frecuencia en el texto / en la base)."""
    cabeza = cabeza_veredicto(v)
    con_cifra = [(i, c) for i, c in enumerate(inf.capitulos) if c.porcentaje_ia is not None]
    con_cifra.sort(key=lambda par: -par[1].porcentaje_ia)
    mejores: dict[str, tuple[float, str]] = {}
    for e in inf.evidencias:
        if e.tipo != "rasgo" or e.frecuencia_texto is None or e.frecuencia_base is None or e.clave in (claves_estilo or ()):
            continue
        cociente = e.frecuencia_texto / e.frecuencia_base if e.frecuencia_base else float("inf")
        if e.clave not in mejores or cociente > mejores[e.clave][0]:
            mejores[e.clave] = (cociente, e.texto)
    rasgos = sorted(mejores.values(), key=lambda par: -par[0])[:TOP_RESUMEN]
    return {
        "veredicto_texto": " · ".join([*cabeza, v["fuente_texto"]] if v["fuente_texto"] else cabeza),
        "capitulos_sospechosos": [
            {"indice": i, "titulo": c.titulo, "porcentaje_texto": pct(100 * c.porcentaje_ia)} for i, c in con_cifra[:TOP_RESUMEN]
        ],
        "rasgos_frecuentes": [texto for _, texto in rasgos],
    }


def _oculta_por_estilo(m: dict, texto: str, claves: set[str], expresiones: set[str]) -> bool:
    """Una marca se oculta si todos sus motivos (rasgos y medidas) son estilo del autor, o si su texto es
    una expresión que el autor ha marcado como suya."""
    if m["claves"] and set(m["claves"]) <= claves:
        return True
    return bool(expresiones) and normalizar_expresion(texto[m["inicio"]:m["fin"]]) in expresiones


def _marcas(inf: Informe, nombres: dict[str, str], estilo: list[dict] | None = None) -> list[dict]:
    return _marcas_y_ocultas(inf, nombres, estilo)[0]


def _marcas_y_ocultas(inf: Informe, nombres: dict[str, str], estilo: list[dict] | None = None) -> tuple[list[dict], int]:
    def respaldo(a: int, b: int) -> tuple[float | None, float | None, list[str]]:
        ventanas = [v.puntuacion for v in inf.ventanas if _solapa(a, b, v.inicio, v.fin)]
        preds = [p for p in inf.predicciones if _solapa(a, b, p.tramo.inicio, p.tramo.fin)]
        pv = max(ventanas) if ventanas else None
        pp = max((p.probabilidad_ia for p in preds), default=None)
        return pv, pp, _sin_repetir([p.texto for p in preds])

    marcas = []
    usadas = set()
    for h in inf.hallazgos:
        a, b = h.tramo.inicio, h.tramo.fin
        pv, pp, textos_pred = respaldo(a, b)
        apoyos = [x for x in (pv, pp) if x is not None]
        soporte = max(apoyos) if apoyos else None
        solo = soporte is None or soporte < UMBRAL_SOPORTE
        usadas.update((e.tramo.inicio, e.tramo.fin, e.clave) for e in h.evidencias)
        marcas.append({
            "tipo": "hallazgo", "inicio": a, "fin": b,
            "intensidad": 1 if solo else max(h.intensidad, intensidad(soporte)),
            "solo_claude": solo, "estilo": "discontinuo" if solo else "solido",
            "predicciones_texto": textos_pred,
            "evidencias_texto": _sin_repetir([e.texto for e in h.evidencias]),
            "rasgos": [nombres.get(r, r) for r in h.rasgos],
            "claves": _sin_repetir([*h.rasgos, *(e.clave for e in h.evidencias)]),
            "opinion_del_modelo": h.opinion_del_modelo,
            "explicacion": h.explicacion, "sugerencia": h.sugerencia,
            "pangram_texto": _porcentaje(pv),
        })
    sueltas: dict[tuple[int, int], list[str]] = {}
    claves_sueltas: dict[tuple[int, int], list[str]] = {}
    for e in inf.evidencias:
        if (e.tramo.inicio, e.tramo.fin, e.clave) not in usadas:
            sueltas.setdefault((e.tramo.inicio, e.tramo.fin), []).append(e.texto)
            claves_sueltas.setdefault((e.tramo.inicio, e.tramo.fin), []).append(e.clave)
    for (a, b), textos in sueltas.items():
        pv, pp, textos_pred = respaldo(a, b)
        apoyos = [x for x in (pv, pp) if x is not None]
        marcas.append({
            "tipo": "evidencia", "inicio": a, "fin": b,
            "intensidad": intensidad(max(apoyos)) if apoyos else 1,
            "solo_claude": False, "estilo": "punteado",
            "predicciones_texto": textos_pred, "evidencias_texto": _sin_repetir(textos),
            "rasgos": [], "claves": _sin_repetir(claves_sueltas[(a, b)]),
            "opinion_del_modelo": False, "explicacion": None, "sugerencia": None,
            "pangram_texto": _porcentaje(pv),
        })
    ocultas = 0
    if estilo:
        claves, expresiones = claves_y_expresiones(estilo)
        texto = getattr(inf, "texto", "") or ""
        visibles = [m for m in marcas if not _oculta_por_estilo(m, texto, claves, expresiones)]
        ocultas = len(marcas) - len(visibles)
        marcas = visibles
    marcas.sort(key=lambda m: (m["inicio"], -m["fin"]))
    for i, m in enumerate(marcas):
        m["id"] = i
        m["capitulo"] = _capitulo(inf, m["inicio"])
    return marcas, ocultas


def _capitulo(inf: Informe, posicion: int) -> int:
    for i, c in enumerate(inf.capitulos):
        if c.tramo.inicio <= posicion < c.tramo.fin:
            return i
    # Entre capítulos (espacio en blanco): el siguiente que empiece después, o el último.
    return next((i for i, c in enumerate(inf.capitulos) if c.tramo.inicio > posicion), max(len(inf.capitulos) - 1, 0))


def _grupos(inf: Informe) -> list[dict]:
    grupos = []
    for i, p in enumerate(inf.predicciones):
        a, b = p.tramo.inicio, p.tramo.fin
        grupos.append({
            "id": i, "inicio": a, "fin": b, "probabilidad": p.probabilidad_ia,
            "porcentaje_texto": pct(100 * p.probabilidad_ia),
            "intensidad": intensidad(p.probabilidad_ia) if p.probabilidad_ia >= UMBRAL_SOPORTE else 0,
            "texto": p.texto,
            "evidencias_texto": _sin_repetir([e.texto for e in inf.evidencias if _solapa(a, b, e.tramo.inicio, e.tramo.fin)]),
            "capitulo": _capitulo(inf, a),
        })
    return grupos


def _sin_texto_de_tramo(elementos: list[dict]) -> None:
    """La página y el PDF solo leen `inicio` y `fin` de estos tramos: su `texto` es el del libro otra vez."""
    for x in elementos:
        x["tramo"].pop("texto", None)


def _aligerar(d: dict) -> None:
    """Quita del informe lo que repite el texto del libro (hasta cuatro veces en una novela).
    Se conservan `texto`, la cita de cada hallazgo (`hallazgos[].tramo.texto`) y todo lo demás."""
    d.pop("metricas", None)  # cifras por grupo: nadie las lee después del análisis
    _sin_texto_de_tramo(d.get("predicciones") or [])
    _sin_texto_de_tramo(d.get("capitulos") or [])
    _sin_texto_de_tramo(d.get("evidencias") or [])
    for h in d.get("hallazgos") or []:
        _sin_texto_de_tramo(h.get("evidencias") or [])


def vista_informe(inf: Informe, rasgos: list[Rasgo], estilo: list[dict] | None = None) -> dict:
    """`estilo`: lo marcado como «Esto es mi estilo» (solo en el corrector). Sus marcas se ocultan y se
    cuentan en `marcas_ocultas`; las cifras (veredicto, grupos, capítulos) no cambian."""
    d = inf.a_dict()
    _aligerar(d)
    d["veredicto"] = _veredicto(d["veredicto"])
    d["resumen_libro"] = _resumen_libro(inf, d["veredicto"], claves_y_expresiones(estilo)[0])
    d["palabras_texto"] = num(inf.palabras)
    d["fecha_texto"] = fecha_texto(inf.fecha)
    d["marcas"], d["marcas_ocultas"] = _marcas_y_ocultas(inf, {r.id: r.nombre for r in rasgos}, estilo)
    d["grupos"] = _grupos(inf)
    for c, cap in zip(d["capitulos"], inf.capitulos):
        c["porcentaje_texto"] = _porcentaje(cap.porcentaje_ia) or SIN_CIFRA
        p = cap.porcentaje_ia
        c["intensidad"] = intensidad(p) if p is not None and p >= UMBRAL_SOPORTE else 0
    return d


def recomponer(texto: str, capitulos: list[dict], grupos: list[dict], veredicto: dict | None) -> dict:
    """Cifras de capítulos y libro tras aplicar una reescritura, con las reglas del análisis:
    cada grupo pesa por sus palabras (`contar_palabras`) y la categoría sale de `veredicto._categoria`.
    `capitulos`: [{inicio, fin, titulo}]; `grupos`: [{inicio, fin, probabilidad}] del detector propio;
    `veredicto`: el de la página. Devuelve `veredicto=None` si el veredicto no depende de los grupos."""
    caps = []
    for c in capitulos:
        a, b = c["inicio"], c["fin"]
        dentro = [
            (g["probabilidad"], contar_palabras(texto[max(g["inicio"], a):min(g["fin"], b)]))
            for g in grupos if _solapa(g["inicio"], g["fin"], a, b)
        ]
        p = _media_ponderada(dentro)
        caps.append({
            "porcentaje_ia": p,
            "porcentaje_texto": _porcentaje(p) or SIN_CIFRA,
            "intensidad": intensidad(p) if p is not None and p >= UMBRAL_SOPORTE else 0,
        })

    v = dict(veredicto or {})
    nuevo = None
    if v.get("fuente") == "propio" and grupos:
        p = _media_ponderada([(g["probabilidad"], contar_palabras(texto[g["inicio"]:g["fin"]])) for g in grupos])
        nuevo = {"porcentaje_ia": p, "porcentaje_texto": _porcentaje(p), "categoria": _categoria(p)}
        v.update(nuevo)
        nuevo.update(zona_y_margen(v))  # el margen no cambia; la zona gris y la etiqueta, sí

    cabeza = cabeza_veredicto(v)
    fuente_texto = v.get("fuente_texto")
    con_cifra = [(i, c) for i, c in enumerate(caps) if c["porcentaje_ia"] is not None]
    con_cifra.sort(key=lambda par: -par[1]["porcentaje_ia"])
    return {
        "capitulos": caps,
        "veredicto": nuevo,
        "resumen_libro": {
            "veredicto_texto": " · ".join([*cabeza, fuente_texto] if fuente_texto else cabeza) if v else None,
            "capitulos_sospechosos": [
                {"indice": i, "titulo": capitulos[i].get("titulo", ""), "porcentaje_texto": c["porcentaje_texto"]}
                for i, c in con_cifra[:TOP_RESUMEN]
            ],
        },
    }


def vista_presupuesto(p: Presupuesto, nivel: str = "completo") -> dict:
    d = asdict(p)
    partes = [f"{num(p.palabras)} palabras", f"{num(p.bloques)} {'bloque' if p.bloques == 1 else 'bloques'}"]
    if nivel == "rapido":
        partes.append("gratis")
    else:
        coste = p.coste_claude_estimado_eur
        partes.append("menos de 0,01 € de Claude" if coste < 0.005 else f"~{num(coste, 2)} € de Claude")
        if p.usa_pangram:
            partes.append("Pangram si hay saldo")
    d["resumen"] = " · ".join(partes)
    return d


def vista_bloque(
    texto: str,
    hallazgos: list,
    evidencias: list,
    predicciones: list,
    ventanas: list,
    rasgos: list[Rasgo],
    estilo: list[dict] | None = None,
) -> dict:
    """Marcas y grupos con posiciones relativas a un bloque reanalizado."""
    falso = SimpleNamespace(
        texto=texto,
        hallazgos=hallazgos,
        evidencias=evidencias,
        predicciones=predicciones,
        ventanas=ventanas,
        capitulos=[SimpleNamespace(tramo=Tramo(0, len(texto), texto))],
    )
    marcas, ocultas = _marcas_y_ocultas(falso, {r.id: r.nombre for r in rasgos}, estilo)
    d = {
        "marcas": marcas,
        "marcas_ocultas": ocultas,
        "grupos": _grupos(falso),
        "evidencias": [asdict(e) for e in evidencias],
        "predicciones": [asdict(p) for p in predicciones],
        "hallazgos": [asdict(h) for h in hallazgos],
    }
    _aligerar(d)
    return d
