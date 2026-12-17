"""Genera textos de IA en español con Claude para la prueba de fuego.

Uso: python -m scripts.generar_textos_ia [--cantidad 10] [--destino corpus/ia]
"""

import argparse
import sys
from pathlib import Path

import anthropic

from detectame.config import cargar_ajustes

ENCARGO = (
    "Escribe un relato de unas 800 palabras en español de España, en registro narrativo humorístico: "
    "oficina, desgana laboral, humor absurdo. Tema de esta pieza: {tema}. "
    "Es un texto original, sin copiar a ningún autor. Responde solo con el relato, sin título ni comentarios."
)
TEMAS = [
    "la máquina de café que juzga a todos", "una reunión que podría haber sido un correo",
    "el compañero que nunca está pero siempre ha dejado el abrigo", "el lunes como fenómeno atmosférico",
    "una impresora con rencor", "el cumpleaños sorpresa de alguien que odia las sorpresas",
    "la fotocopiadora que se declara en huelga", "un ascensor que solo sube a quien madruga",
    "la planta del despacho que cobra más que nadie", "las vacaciones aprobadas y revocadas el mismo día",
]
AVISO = (
    "\nRecuerda: la capa de control necesita al menos 3 fuentes de IA distintas. "
    "Pega a mano textos de ChatGPT, Gemini, etc. en corpus/ia/<fuente>_NN.txt "
    "(por ejemplo chatgpt_01.txt, gemini_01.txt)."
)


def generar_texto(client, modelo: str, tema: str) -> str:
    r = client.beta.messages.create(
        model=modelo,
        max_tokens=4000,
        messages=[{"role": "user", "content": ENCARGO.format(tema=tema)}],
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium"},
    )
    if r.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"Claude no completó el texto ({r.stop_reason}).")
    return "".join(b.text for b in r.content if b.type == "text").strip()


def main(argv: list[str] | None = None, client=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cantidad", type=int, default=10)
    p.add_argument("--destino", default="corpus/ia")
    args = p.parse_args(argv)
    ajustes = cargar_ajustes()
    client = client or anthropic.Anthropic(api_key=ajustes.clave_anthropic)
    destino = Path(args.destino)
    destino.mkdir(parents=True, exist_ok=True)
    for n in range(1, args.cantidad + 1):
        tema = TEMAS[(n - 1) % len(TEMAS)]
        try:
            texto = generar_texto(client, ajustes.modelo, tema)
        except RuntimeError as error:
            print(f"claude_{n:02d}: {error}")
            continue
        (destino / f"claude_{n:02d}.txt").write_text(texto, encoding="utf-8")
        print(f"claude_{n:02d}.txt escrito")
    print(AVISO)
    return 0


if __name__ == "__main__":
    sys.exit(main())
