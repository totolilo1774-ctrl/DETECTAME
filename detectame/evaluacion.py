"""Modo de evaluación temporal (7 días desde la primera ejecución) para copias de prueba de Detectame.

En la versión completa NO existe `detectame/_evaluacion.json`, por lo que este módulo
devuelve siempre `es_prueba=False` sin crear archivos ni alterar el funcionamiento.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

_MARCA_EVALUACION = Path(__file__).resolve().parent / "_evaluacion.json"
_SECRETO_HMAC = b"buena-letra-detectame-evaluacion-v1"
_SEGUNDOS_DIA = 86400


@dataclass(frozen=True)
class EstadoEvaluacion:
    es_prueba: bool
    caducada: bool
    dias_restantes: int
    dias_totales: int = 0
    reloj_alterado: bool = False


def dias_de_prueba_configurados(ruta_marca: Path = _MARCA_EVALUACION) -> int:
    if not ruta_marca.exists():
        return 0
    try:
        datos = json.loads(ruta_marca.read_text(encoding="utf-8"))
        dias = int(datos.get("dias") or 0)
        return max(0, dias)
    except (OSError, ValueError, TypeError):
        return 0


def _firmar(inicio: int, ultimo_visto: int) -> str:
    msg = f"{inicio}|{ultimo_visto}".encode("ascii")
    return hmac.new(_SECRETO_HMAC, msg, hashlib.sha256).hexdigest()


def evaluar_prueba(
    carpeta_datos: Path,
    *,
    dias_prueba: int | None = None,
    ahora: float | None = None,
    ruta_marca: Path = _MARCA_EVALUACION,
) -> EstadoEvaluacion:
    dias = dias_prueba if dias_prueba is not None else dias_de_prueba_configurados(ruta_marca)
    if dias <= 0:
        return EstadoEvaluacion(es_prueba=False, caducada=False, dias_restantes=0, dias_totales=0)

    ahora_s = int(ahora if ahora is not None else time.time())
    archivo = Path(carpeta_datos) / "evaluacion.json"
    inicio = ahora_s
    ultimo_visto = ahora_s

    if archivo.exists():
        try:
            reg = json.loads(archivo.read_text(encoding="utf-8"))
            ini_leido = int(reg["inicio"])
            ult_leido = int(reg["ultimo_visto"])
            firma = str(reg.get("firma") or "")
            if hmac.compare_digest(firma, _firmar(ini_leido, ult_leido)):
                inicio = ini_leido
                ultimo_visto = ult_leido
            else:
                # Archivo manipulado manualmente: considerar caducada
                return EstadoEvaluacion(es_prueba=True, caducada=True, dias_restantes=0, dias_totales=dias, reloj_alterado=True)
        except (OSError, ValueError, KeyError, TypeError):
            return EstadoEvaluacion(es_prueba=True, caducada=True, dias_restantes=0, dias_totales=dias, reloj_alterado=True)

    reloj_alterado = (ahora_s + 60) < ultimo_visto
    reloj_efectivo = max(ahora_s, ultimo_visto)
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(
            json.dumps(
                {
                    "inicio": inicio,
                    "ultimo_visto": reloj_efectivo,
                    "firma": _firmar(inicio, reloj_efectivo),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass

    transcurrido = max(0, reloj_efectivo - inicio)
    limite = dias * _SEGUNDOS_DIA
    restante = limite - transcurrido
    if restante <= 0:
        return EstadoEvaluacion(es_prueba=True, caducada=True, dias_restantes=0, dias_totales=dias, reloj_alterado=reloj_alterado)

    dias_restantes = max(1, min(dias, math.ceil(restante / _SEGUNDOS_DIA)))
    return EstadoEvaluacion(
        es_prueba=True,
        caducada=False,
        dias_restantes=dias_restantes,
        dias_totales=dias,
        reloj_alterado=reloj_alterado,
    )


PAGINA_PRUEBA_CADUCADA = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <title>Detectame · Semana de prueba finalizada</title>
  <style>
    body { margin: 0; min-height: 100vh; display: grid; place-items: center;
           background: #0f1014; color: #efece4; font: 16px/1.6 system-ui, sans-serif; padding: 24px; }
    .caja { max-width: 520px; background: #17191e; border: 1px solid #cfa968;
            border-radius: 14px; padding: 32px; }
    .eyebrow { color: #cfa968; font-size: 12px; letter-spacing: .12em; text-transform: uppercase; margin: 0 0 10px; }
    h1 { font: 500 28px/1.2 Georgia, serif; margin: 0 0 14px; }
    p { color: #9ea2ad; margin: 0; }
  </style>
</head>
<body>
  <main class="caja">
    <p class="eyebrow">Buena Letra · Detectame</p>
    <h1>Tu semana de prueba ha terminado</h1>
    <p>Gracias por probar Detectame durante estos 7 días. Tu opinión nos ayuda a mejorar la versión definitiva. Escribe al autor para contarnos qué te ha parecido o solicitar la versión completa.</p>
  </main>
</body>
</html>
"""
