"""Lector Claude: explica con palabras lo que el código mide, citando el texto; lo que no se puede comprobar se descarta."""

import copy
import re
from dataclasses import dataclass, field
from typing import Literal

import anthropic
from pydantic import BaseModel, ValidationError

from detectame.comparador import Evidencia
from detectame.formato import num
from detectame.metricas import Rasgo
from detectame.normalizacion import normalizar_con_indices
from detectame.textos import Tramo

BETAS = ["server-side-fallback-2026-07-01"]
MAX_TOKENS = 16000


class Hallazgo(BaseModel):
    cita: str
    rasgos: list[str]
    explicacion: str
    sugerencia: str | None
    intensidad: Literal[1, 2, 3]


class LecturaClaude(BaseModel):
    lectura_global: Literal["probablemente IA", "mixto", "probablemente humano"]
    resumen: str
    hallazgos: list[Hallazgo]


@dataclass
class HallazgoVerificado:
    tramo: Tramo
    rasgos: list[str]
    opinion_del_modelo: bool
    explicacion: str
    sugerencia: str | None
    intensidad: int
    evidencias: list[Evidencia] = field(default_factory=list)


@dataclass
class LecturaVerificada:
    lectura_global: str
    resumen: str
    hallazgos: list[HallazgoVerificado]
    descartados: int
    error: str | None = None


class LecturaFallida(Exception):
    """Claude no ha devuelto una lectura utilizable."""


# --- Esquema JSON estricto ---------------------------------------------------

def esquema_json(modelo: type[BaseModel]) -> dict:
    """Esquema del modelo sin `$ref`, con `additionalProperties: false` y todas las propiedades requeridas."""
    esquema = modelo.model_json_schema()
    defs = esquema.pop("$defs", {})

    def resolver(nodo):
        if isinstance(nodo, dict):
            if "$ref" in nodo:
                return resolver(copy.deepcopy(defs[nodo["$ref"].rsplit("/", 1)[-1]]))
            nodo = {k: resolver(v) for k, v in nodo.items()}
            if nodo.get("type") == "object" or "properties" in nodo:
                nodo["additionalProperties"] = False
                nodo["required"] = list(nodo.get("properties", {}))
            nodo.pop("default", None)
            return nodo
        if isinstance(nodo, list):
            return [resolver(v) for v in nodo]
        return nodo

    return resolver(esquema)


# --- Petición ------------------------------------------------------------------

def construir_system(rasgos: list[Rasgo]) -> str:
    lista = "\n".join(f"- {r.id} | {r.nombre}: {r.descripcion}" for r in rasgos)
    return f"""Eres un lector de español de España que ayuda a una novelista a distinguir su prosa de la escritura de una IA. Recibirás un bloque de texto, a veces con evidencias medidas por un programa y con ventanas que un detector externo (Pangram) ha marcado. Tu trabajo es leer y explicar con palabras, no medir.

Rasgos de escritura de IA que puedes señalar (id | nombre: descripción):
{lista}

Reglas:
1. Cita siempre el texto literalmente, carácter por carácter, tal como aparece en el bloque. La cita de cada hallazgo debe ser un fragmento breve y exacto; si no puedes copiarlo tal cual, no lo señales. Toda cita que no se encuentre en el bloque se descarta.
2. No escribas nunca cifras, recuentos ni porcentajes, ni en palabras ni en dígitos. Las cifras las genera el programa y se muestran aparte; una frase tuya con un número se elimina.
3. Cuando haya evidencias, apoya cada hallazgo en ellas: explica con palabras qué dicen y por qué ese pasaje suena a IA o no. Si no hay evidencias, razona solo con lo que ves en el texto y no afirmes cómo de raro es un rasgo en comparación con otros textos.
4. En el campo rasgos usa solo ids de la lista anterior. Si algo te huele raro pero no encaja en ningún rasgo, déjalo con la lista de rasgos vacía: será tu opinión y se mostrará como tal.
5. Respeta el estilo de la autora: su humor es irónico y surrealista (Groucho Marx, José Luis Cuerda). La ironía, las enumeraciones absurdas, los disparates deliberados y las frases cortas a propósito NO son señales de IA; no los señales. Señala solo lo que de verdad suena a plantilla automática.
6. No emitas veredictos sobre la autoría ni acuses a nadie: describe el texto. Un rasgo es una pista, no una prueba.
7. Escribe en español de España, con tono sobrio y claro.
8. La intensidad es 1 (leve), 2 (clara) o 3 (muy marcada). La lectura global es una de: probablemente IA, mixto, probablemente humano. El resumen son dos o tres frases sin cifras.
9. El modo de trabajo (corrector o juez) te lo indica el mensaje del usuario. En modo corrector, sugerencia es una pista de una sola línea sobre qué cambiar, nunca un párrafo reescrito. En modo juez, sugerencia es siempre null.
10. Si el bloque no tiene nada que señalar, devuelve la lista de hallazgos vacía."""


_MODOS = {
    "corrector": "Modo: corrector. Cada hallazgo lleva en `sugerencia` una pista de una sola línea (qué tocar, no cómo reescribirlo); nunca un párrafo reescrito.",
    "juez": "Modo: juez. Solo dictaminas: `sugerencia` es null en todos los hallazgos.",
}


def _fmt_ventana(v: dict) -> str:
    fragmento = v.get("fragmento", v.get("texto", ""))
    puntuacion = v.get("puntuacion")
    cola = f" (puntuación {num(puntuacion, 2)})" if isinstance(puntuacion, (int, float)) else ""
    return f"- «{fragmento}»{cola}"


def construir_mensaje(texto: str, evidencias: list[Evidencia], contexto_pangram: list[dict], modo: str) -> str:
    partes = [_MODOS[modo], "", "TEXTO DEL BLOQUE:", texto]
    if evidencias:
        partes += ["", "EVIDENCIAS MEDIDAS POR EL PROGRAMA (explícalas con palabras, sin repetir sus cifras):"]
        partes += [f"- {e.texto}\n  Fragmento: «{e.tramo.texto}»" for e in evidencias]
    if contexto_pangram:
        partes += ["", "VENTANAS MARCADAS POR PANGRAM (fragmento y puntuación de 0 a 1):"]
        partes += [_fmt_ventana(v) for v in contexto_pangram]
    return "\n".join(partes)


def leer_con_claude(
    texto: str,
    evidencias: list[Evidencia],
    contexto_pangram: list[dict],
    modo: Literal["corrector", "juez"],
    rasgos: list[Rasgo],
    cliente: anthropic.Anthropic,
    modelo: str,
) -> LecturaClaude:
    respuesta = cliente.beta.messages.create(
        model=modelo,
        max_tokens=MAX_TOKENS,
        betas=BETAS,
        fallbacks="default",
        cache_control={"type": "ephemeral"},
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": esquema_json(LecturaClaude)}},
        system=construir_system(rasgos),
        messages=[{"role": "user", "content": construir_mensaje(texto, evidencias, contexto_pangram, modo)}],
    )
    if respuesta.stop_reason == "refusal":
        raise LecturaFallida("Claude ha rechazado analizar este bloque")
    if respuesta.stop_reason == "max_tokens":
        raise LecturaFallida("respuesta cortada")
    bloque = next((b for b in respuesta.content if getattr(b, "type", None) == "text"), None)
    if bloque is None:
        raise LecturaFallida("Claude no ha devuelto ningún texto")
    try:
        return LecturaClaude.model_validate_json(bloque.text)
    except ValidationError as error:
        raise LecturaFallida(f"la respuesta de Claude no tiene el formato esperado: {error.error_count()} errores") from error
    except ValueError as error:
        raise LecturaFallida(f"la respuesta de Claude no es JSON válido: {error}") from error


# --- Verificación ----------------------------------------------------------------

_FRASES = re.compile(r"(?<=[.!?…])\s+")
_NUMERO = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)*(?:[  ]%)?(?![\d])")


def _buscar_cita(cita: str, norm: str, origen: list[int], usados: list[tuple[int, int]]) -> tuple[int, int] | None:
    buscada, _ = normalizar_con_indices(cita.strip(), a_fondo=True)
    buscada = buscada.strip()
    if not buscada:
        return None
    desde = 0
    while (pos := norm.find(buscada, desde)) != -1:
        ini = origen[pos]
        fin = origen[pos + len(buscada) - 1] + 1
        if not any(ini < f and i < fin for i, f in usados):
            return ini, fin
        desde = pos + 1
    return None


def _plano(s: str) -> str:
    return s.replace(" ", " ")


def _depurar_cifras(texto: str, permitido: str | None) -> str:
    """Quita las frases con dígitos; con `permitido`, conserva las cuyas cifras figuran tal cual en ese texto."""
    if not texto:
        return texto
    base = _plano(permitido) if permitido else None
    conservadas = []
    for frase in _FRASES.split(texto.strip()):
        if re.search(r"\d", frase):
            if base is None:
                continue
            numeros = [_plano(m.group()) for m in _NUMERO.finditer(frase)]
            if not numeros or not all(re.search(r"(?<![\d.,])" + re.escape(n) + r"(?![\d])", base) for n in numeros):
                continue
        conservadas.append(frase)
    return " ".join(conservadas)


def verificar(
    texto: str,
    lectura: LecturaClaude,
    ids_rasgos: set[str],
    evidencias: list[Evidencia],
    modo: Literal["corrector", "juez"] = "corrector",
) -> LecturaVerificada:
    norm, origen = normalizar_con_indices(texto, a_fondo=True)
    usados: list[tuple[int, int]] = []
    verificados: list[HallazgoVerificado] = []
    descartados = 0
    for h in lectura.hallazgos:
        posicion = _buscar_cita(h.cita, norm, origen, usados)
        if posicion is None:
            descartados += 1
            continue
        ini, fin = posicion
        usados.append(posicion)
        conocidos = [r for r in h.rasgos if r in ids_rasgos]
        adjuntas = [e for e in evidencias if e.tramo.inicio < fin and ini < e.tramo.fin]
        cifras = "\n".join(e.texto for e in adjuntas)
        sugerencia = None if modo == "juez" or h.sugerencia is None else _depurar_cifras(h.sugerencia, None)
        verificados.append(
            HallazgoVerificado(
                tramo=Tramo(ini, fin, texto[ini:fin]),
                rasgos=conocidos,
                opinion_del_modelo=len(conocidos) < len(h.rasgos) or not conocidos,
                explicacion=_depurar_cifras(h.explicacion, cifras),
                sugerencia=sugerencia or None,
                intensidad=h.intensidad,
                evidencias=adjuntas,
            )
        )
    return LecturaVerificada(
        lectura_global=lectura.lectura_global,
        resumen=_depurar_cifras(lectura.resumen, None),
        hallazgos=verificados,
        descartados=descartados,
        error=None,
    )
