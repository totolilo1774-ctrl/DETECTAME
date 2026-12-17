"""Exporta los 20 rasgos y las cifras de referencia de los 28 clásicos para la app Android autónoma."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from detectame.metricas import METRICAS, cargar_rasgos
from detectame.referencia import RUTA_BASE_INICIAL, BaseReferencia

RAIZ = Path(__file__).resolve().parent.parent
SALIDA_JSON = RAIZ / "android" / "app" / "src" / "main" / "assets" / "detectame_datos.json"
BANNER_ORIGEN = RAIZ / "detectame" / "static" / "gabinete-banner.jpg"
BANNER_DESTINO = RAIZ / "android" / "app" / "src" / "main" / "res" / "drawable-nodpi" / "gabinete_banner.jpg"


def _percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    orden = sorted(valores)
    k = (len(orden) - 1) * p
    i = int(k)
    if i + 1 >= len(orden):
        return float(orden[-1])
    return float(orden[i] + (orden[i + 1] - orden[i]) * (k - i))


def exportar() -> Path:
    rasgos = cargar_rasgos()
    rasgos_out = [
        {
            "id": r.id,
            "nombre": r.nombre,
            "descripcion": r.descripcion,
            "patrones": list(r.patrones),
            "tasa_por_mil": 0.0,
        }
        for r in rasgos
    ]
    metricas_out: dict[str, dict[str, float]] = {}
    palabras_base = 0
    obras_base = 0

    if RUTA_BASE_INICIAL.exists():
        import sqlite3

        base = BaseReferencia(RUTA_BASE_INICIAL)
        try:
            palabras_base = base.palabras()
            obras_base = len(base.libros())
            for r in rasgos_out:
                tasa = base.frecuencia(r["id"])
                if isinstance(tasa, tuple) and len(tasa) >= 2 and tasa[1]:
                    val = float(tasa[0]) * 1000.0 / float(tasa[1])
                elif isinstance(tasa, (int, float)) and palabras_base > 0:
                    val = float(tasa) * 1000.0 / palabras_base
                else:
                    val = 0.0
                r["tasa_por_mil"] = round(val, 5)
        finally:
            base.cerrar()

        con = sqlite3.connect(f"file:{RUTA_BASE_INICIAL}?mode=ro", uri=True)
        try:
            cols = {row[1] for row in con.execute("PRAGMA table_info(parrafos)")}
            for m in METRICAS:
                if m in cols:
                    filtro = f"{m} IS NOT NULL AND {m} > 0" if m in ("variacion_frases", "longitud_media_frase") else f"{m} IS NOT NULL"
                    vals = [float(x[0]) for x in con.execute(f"SELECT {m} FROM parrafos WHERE {filtro}")]
                    if vals:
                        metricas_out[m] = {
                            "p5": round(_percentil(vals, 0.05), 4),
                            "p50": round(_percentil(vals, 0.50), 4),
                            "p95": round(_percentil(vals, 0.95), 4),
                        }
        finally:
            con.close()

    SALIDA_JSON.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_JSON.write_text(
        json.dumps(
            {
                "palabras_base": palabras_base,
                "obras_base": obras_base,
                "rasgos": rasgos_out,
                "metricas": metricas_out,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if BANNER_ORIGEN.exists():
        BANNER_DESTINO.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BANNER_ORIGEN, BANNER_DESTINO)
    return SALIDA_JSON


if __name__ == "__main__":
    destino = exportar()
    print(f"Exportado: {destino} ({destino.stat().st_size} bytes)")
