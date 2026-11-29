"""Anexo «Rasgos de IA»: une los rasgos de `rasgos.yaml` con sus explicaciones y ejemplos
(`datos/anexo_rasgos.yaml`). Lo usan la pestaña «Rasgos de IA» y el anexo del PDF del Juez.

Las posiciones de lo subrayado en cada ejemplo las calcula aquí el propio buscador de rasgos,
para que la pestaña marque exactamente lo que el programa detecta.
"""

from functools import lru_cache
from pathlib import Path

import yaml

from detectame.comparador import FACTOR_RASGO
from detectame.metricas import METRICAS, buscar_rasgos, cargar_rasgos
from detectame.rutas import ruta_paquete

RUTA_ANEXO = ruta_paquete("datos", "anexo_rasgos.yaml")

_VECES = {2.0: "dos", 3.0: "tres", 4.0: "cuatro", 5.0: "cinco"}
COMO_SE_MIDE_PATRON = (
    "El programa busca esta construcción en tu texto con patrones fijos. Solo la cuenta como indicio "
    f"si aparece al menos {_VECES.get(FACTOR_RASGO, f'{FACTOR_RASGO:g}')} veces más a menudo que en los "
    "libros humanos de tu base, o si en tu base no aparece nunca."
)


def _plano(texto: object) -> str:
    return " ".join(str(texto or "").split())


def _utf16(texto: str, posicion: int) -> int:
    """Posición en unidades UTF-16, que es como cuenta el navegador."""
    return len(texto[:posicion].encode("utf-16-le")) // 2


@lru_cache(maxsize=None)
def _cargar(ruta_anexo: Path, ruta_rasgos: Path | None) -> dict:
    datos = yaml.safe_load(ruta_anexo.read_text(encoding="utf-8"))
    por_id = {r["id"]: r for r in datos.get("rasgos") or []}
    rasgos = []
    for r in cargar_rasgos(ruta_rasgos):
        a = por_id.get(r.id, {})
        ejemplos = []
        for texto in a.get("ejemplos") or []:
            texto = str(texto)
            marcas = [
                {
                    "inicio": c.tramo.inicio,
                    "fin": c.tramo.fin,
                    "inicio_js": _utf16(texto, c.tramo.inicio),
                    "fin_js": _utf16(texto, c.tramo.fin),
                }
                for c in buscar_rasgos(texto, [r])
            ] if r.patrones else []
            ejemplos.append({"texto": texto, "marcas": marcas})
        rasgos.append({
            "id": r.id,
            "nombre": r.nombre,
            "descripcion": r.descripcion,
            "por_que": _plano(a.get("por_que")),
            "ejemplos": ejemplos,
            "en_su_lugar": _plano(a.get("en_su_lugar")),
            "como_se_mide": _plano(a.get("como_se_mide")) or (COMO_SE_MIDE_PATRON if r.patrones else ""),
        })
    metricas_yaml = {m["id"]: m for m in datos.get("metricas") or []}
    metricas = [
        {
            "id": clave,
            "nombre": _plano(metricas_yaml[clave].get("nombre")),
            "por_que": _plano(metricas_yaml[clave].get("por_que")),
            "ejemplo": _plano(metricas_yaml[clave].get("ejemplo")),
            "como_se_mide": _plano(metricas_yaml[clave].get("como_se_mide")),
        }
        for clave in METRICAS
        if clave in metricas_yaml
    ]
    return {"aviso": _plano(datos.get("aviso")), "rasgos": rasgos, "metricas": metricas}


def cargar_anexo(ruta_anexo: Path | None = None, ruta_rasgos: Path | None = None) -> dict:
    """El anexo completo: `aviso`, `rasgos` (en el orden de rasgos.yaml) y `metricas`.

    El resultado se guarda en memoria y se comparte: no lo modifiques.
    """
    return _cargar(ruta_anexo or RUTA_ANEXO, ruta_rasgos)
