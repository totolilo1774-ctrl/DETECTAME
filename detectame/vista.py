"""Del informe a lo que se ve: cifras ya redactadas en español y marcas sobre el texto.

La página no formatea números ni decide intensidades: todo sale de aquí, para que la web y el
PDF (Tarea 13) digan lo mismo.
"""

from dataclasses import asdict
from datetime import datetime

from detectame.analisis import Informe, Presupuesto
from detectame.formato import num, pct
from detectame.humanizador import ResultadoHumanizar
from detectame.metricas import Rasgo
from detectame.textos import Tramo
from detectame.veredicto import SIN_VEREDICTO

UMBRAL_SOPORTE = 0.5
FUENTES = {"propio": "detector propio", "pangram": "Pangram", "respaldo": "lectura orientativa de Claude y cifras de la base"}
SIN_VEREDICTO_TEXTO = (
    "El análisis rápido no da porcentaje sin el detector propio. "
    "Entrénalo en «Alimentar» o lanza el análisis completo."
)
SIN_CIFRA = "—"
MAX_TITULO = 120
INDICIOS_INTRO = (
    "Claude los señala por su impresión de conjunto, pero ni Pangram ni el detector propio puntúan esos tramos "
    "con 0,5 o más, y algunos no responden a ninguno de los rasgos medidos."
)
TOP_RESUMEN = 3
LECTURAS_CLAUDE = {
    "probablemente IA": "Claude, por su parte, cree que probablemente es IA.",
    "probablemente humano": "Claude, por su parte, lo ve probablemente humano.",
    "mixto": "Claude, por su parte, lo ve mixto.",
}
NOMBRES_CAPA = {
    "clasicos": "clásicos", "moderna": "moderna", "propia": "tus libros",
    "traducida": "traducciones", "ia_control": "IA de control",
}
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


def fecha_larga(iso: str) -> str:
    f = datetime.fromisoformat(iso)
    return f"{f.day} de {_MESES[f.month - 1]} de {f.year}"


def vista_base(por_capa: dict[str, int]) -> list[dict]:
    """Tamaño de la base de referencia por capa, con nombres en español; las capas vacías no salen."""
    return [{"capa": NOMBRES_CAPA.get(c, c), "palabras_texto": num(n)} for c, n in por_capa.items() if n > 0]


def acortar(titulo: str, maximo: int = MAX_TITULO) -> str:
    return titulo if len(titulo) <= maximo else titulo[: maximo - 1].rstrip() + "…"


def _senalados(total: int, sin_confirmar: int) -> str:
    return f"{total} ({sin_confirmar} sin confirmar)" if sin_confirmar else str(total)


def _sin_repetir(textos: list[str]) -> list[str]:
    return list(dict.fromkeys(t for t in textos if t))


def _veredicto(v: dict) -> dict:
    v["porcentaje_texto"] = _porcentaje(v["porcentaje_ia"])
    v["fuente_texto"] = FUENTES[v["fuente"]]
    v["segunda_opinion_texto"] = None
    if v["segunda_opinion"] is not None:
        texto = f"Pangram: {pct(100 * v['segunda_opinion'])} de IA"
        if v["pangram_parcial"] and v["pangram_bloques"]:
            n, m = v["pangram_bloques"]
            texto += f" (sobre {n} de {m} bloques)"
        v["segunda_opinion_texto"] = texto
    v["sin_veredicto_texto"] = SIN_VEREDICTO_TEXTO if v["categoria"] == SIN_VEREDICTO else None
    lectura = v["lectura_claude"]
    v["lectura_claude_texto"] = LECTURAS_CLAUDE.get(lectura, f"Claude, por su parte, lo ve {lectura}.") if lectura else None
    return v


def _resumen_libro(inf: Informe, v: dict) -> dict:
    """Lo de arriba del todo (spec §7.7): veredicto en una línea, capítulos más sospechosos y
    rasgos más frecuentes frente a la base (por cociente frecuencia en el texto / en la base)."""
    cabeza = [v["porcentaje_texto"] + " de IA", v["categoria"]] if v["porcentaje_texto"] else [v["categoria"].capitalize()]
    con_cifra = [(i, c) for i, c in enumerate(inf.capitulos) if c.porcentaje_ia is not None]
    con_cifra.sort(key=lambda par: -par[1].porcentaje_ia)
    mejores: dict[str, tuple[float, str]] = {}
    for e in inf.evidencias:
        if e.tipo != "rasgo" or e.frecuencia_texto is None or e.frecuencia_base is None:
            continue
        cociente = e.frecuencia_texto / e.frecuencia_base if e.frecuencia_base else float("inf")
        if e.clave not in mejores or cociente > mejores[e.clave][0]:
            mejores[e.clave] = (cociente, e.texto)
    rasgos = sorted(mejores.values(), key=lambda par: -par[0])[:TOP_RESUMEN]
    return {
        "veredicto_texto": " · ".join(cabeza + [v["fuente_texto"]]),
        "capitulos_sospechosos": [
            {"indice": i, "titulo": c.titulo, "porcentaje_texto": pct(100 * c.porcentaje_ia)} for i, c in con_cifra[:TOP_RESUMEN]
        ],
        "rasgos_frecuentes": [texto for _, texto in rasgos],
    }


def _marcas(inf: Informe, nombres: dict[str, str]) -> list[dict]:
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
            "opinion_del_modelo": h.opinion_del_modelo,
            "explicacion": h.explicacion, "sugerencia": h.sugerencia,
            "pangram_texto": None if pv is None else num(pv, 2),
        })
    sueltas: dict[tuple[int, int], list[str]] = {}
    for e in inf.evidencias:
        if (e.tramo.inicio, e.tramo.fin, e.clave) not in usadas:
            sueltas.setdefault((e.tramo.inicio, e.tramo.fin), []).append(e.texto)
    for (a, b), textos in sueltas.items():
        pv, pp, textos_pred = respaldo(a, b)
        apoyos = [x for x in (pv, pp) if x is not None]
        marcas.append({
            "tipo": "evidencia", "inicio": a, "fin": b,
            "intensidad": intensidad(max(apoyos)) if apoyos else 1,
            "solo_claude": False, "estilo": "punteado",
            "predicciones_texto": textos_pred, "evidencias_texto": _sin_repetir(textos),
            "rasgos": [], "opinion_del_modelo": False, "explicacion": None, "sugerencia": None,
            "pangram_texto": None if pv is None else num(pv, 2),
        })
    marcas.sort(key=lambda m: (m["inicio"], -m["fin"]))
    for i, m in enumerate(marcas):
        m["id"] = i
        m["capitulo"] = _capitulo(inf, m["inicio"])
    return marcas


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


def vista_informe(inf: Informe, rasgos: list[Rasgo]) -> dict:
    d = inf.a_dict()
    d["veredicto"] = _veredicto(d["veredicto"])
    d["resumen_libro"] = _resumen_libro(inf, d["veredicto"])
    d["palabras_texto"] = num(inf.palabras)
    d["fecha_texto"] = fecha_texto(inf.fecha)
    d["marcas"] = _marcas(inf, {r.id: r.nombre for r in rasgos})
    d["grupos"] = _grupos(inf)
    for c, cap in zip(d["capitulos"], inf.capitulos):
        c["porcentaje_texto"] = _porcentaje(cap.porcentaje_ia) or SIN_CIFRA
        p = cap.porcentaje_ia
        c["intensidad"] = intensidad(p) if p is not None and p >= UMBRAL_SOPORTE else 0
    for i, c in enumerate(d["capitulos"]):
        # Una sola definición para la página y el PDF: todo lo que Claude ha señalado en el capítulo.
        sin = sum(1 for m in d["marcas"] if m["tipo"] == "hallazgo" and m["solo_claude"] and m["capitulo"] == i)
        c["sin_confirmar"] = min(sin, c["hallazgos"])
        c["senalados_texto"] = _senalados(c["hallazgos"], c["sin_confirmar"])
        c["titulo_corto"] = acortar(c["titulo"])
    d["indicios_intro"] = INDICIOS_INTRO
    return d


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


_NOMBRES_DESCARTE = {"cifras": "por las cifras", "sentido": "por el sentido", "trampas": "por trampas"}


def _descartadas_texto(descartadas: dict[str, int]) -> str:
    """«Descartadas: 1 por las cifras y 2 por el sentido.» / «Ninguna descartada.»"""
    partes = [f"{num(n)} {_NOMBRES_DESCARTE.get(m, m)}" for m, n in descartadas.items() if n]
    if not partes:
        return "Ninguna descartada."
    lista = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]
    return f"Descartadas: {lista}."


def vista_humanizar(r: ResultadoHumanizar, fragmento: Tramo) -> dict:
    d = asdict(r)
    d["descartadas_texto"] = _descartadas_texto(r.descartadas)
    d["inicio"], d["fin"], d["original"] = fragmento.inicio, fragmento.fin, fragmento.texto
    return d
