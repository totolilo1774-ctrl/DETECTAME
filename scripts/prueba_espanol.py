"""Prueba de fuego: ¿distingue Pangram el español del autor del español de una IA?

Uso: python -m scripts.prueba_espanol --pdf corpus/humano/libro.pdf --bloques 10
Con --simular no se llama a Pangram (cliente falso, para ensayar).
"""

import argparse
import sys
from pathlib import Path

from detectame.config import cargar_ajustes
from detectame.formato import num
from detectame.pangram_cliente import PangramNoDisponible, analizar_con_pangram, evaluar_umbral
from detectame.textos import contar_palabras, leer_archivo, trocear

PALABRAS_BLOQUE = 800


def elegir_bloques(bloques: list, cuantos: int) -> list:
    """Elige `cuantos` bloques repartidos por igual de principio a fin."""
    if cuantos <= 0 or not bloques:
        return []
    if len(bloques) <= cuantos:
        return list(bloques)
    paso = len(bloques) / cuantos
    return [bloques[int(i * paso + paso / 2)] for i in range(cuantos)]


def formatear_tabla(filas: list[tuple[str, int, float]]) -> str:
    ancho = max([len("fuente")] + [len(f[0]) for f in filas])
    lineas = [f"{'fuente':<{ancho}}  {'palabras':>8}  {'fraction_ai':>11}"]
    lineas += [f"{n:<{ancho}}  {p:>8}  {num(f, 2):>11}" for n, p, f in filas]
    return "\n".join(lineas)


class _ClienteSimulado:
    """Devuelve 0,05 para el libro y 0,90 para los textos de IA, sin red."""

    def __init__(self, textos_ia: set[str]):
        self._ia = textos_ia

    def predict(self, texto: str, model: str = "default") -> dict:
        f = 0.9 if texto in self._ia else 0.05
        return {"text": texto, "prediction_short": "AI" if f > 0.5 else "Human", "fraction_ai": f,
                "fraction_ai_assisted": 0.0, "fraction_human": 1 - f, "windows": []}


def _leer(ruta: Path) -> str:
    return leer_archivo(ruta.name, ruta.read_bytes())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf", required=True, help="novela del autor (.pdf, .txt, .docx, .epub)")
    p.add_argument("--bloques", type=int, default=10)
    p.add_argument("--corpus-ia", default="corpus/ia", help="carpeta con los textos de IA (.txt)")
    p.add_argument("--simular", action="store_true", help="cliente falso, sin llamar a Pangram")
    args = p.parse_args(argv)

    libro = _leer(Path(args.pdf))
    bloques = [t.texto for t in trocear(libro, PALABRAS_BLOQUE)]
    humanos = elegir_bloques(bloques, args.bloques)
    archivos_ia = sorted(Path(args.corpus_ia).glob("*.txt"))
    textos_ia = [(a.stem, _leer(a)) for a in archivos_ia]

    if args.simular:
        cliente = _ClienteSimulado({t for _, t in textos_ia})
    else:
        clave = cargar_ajustes().clave_pangram
        if not clave:
            print("Falta PANGRAM_API_KEY en el archivo .env.")
            return 1
        from pangram import PangramText
        cliente = PangramText(api_key=clave)

    filas_h, filas_ia = [], []
    try:
        for i, texto in enumerate(humanos, 1):
            filas_h.append((f"humano_{i:02d}", contar_palabras(texto), analizar_con_pangram(texto, cliente).fraccion_ia))
        for nombre, texto in textos_ia:
            filas_ia.append((nombre, contar_palabras(texto), analizar_con_pangram(texto, cliente).fraccion_ia))
    except PangramNoDisponible as error:
        print(error)
        return 1

    print(formatear_tabla(filas_h + filas_ia))
    ok, motivo = evaluar_umbral([f[2] for f in filas_h], [f[2] for f in filas_ia])
    print(motivo)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
