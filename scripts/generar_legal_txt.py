"""Escribe docs/legal/condiciones.txt, la versión en texto plano de las condiciones que enseña el instalador.

Uso, desde la raíz del repositorio:

    .venv\\Scripts\\python -m scripts.generar_legal_txt

Hay que lanzarlo cada vez que cambie docs/legal/condiciones.md; la prueba
tests/test_legal.py avisa si el .txt se ha quedado viejo. Se guarda en UTF-8 con BOM y saltos de
línea de Windows, que es lo que Inno Setup lee bien en su página de licencia.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORIGEN = RAIZ / "docs" / "legal" / "condiciones.md"
DESTINO = RAIZ / "docs" / "legal" / "condiciones.txt"


def texto_instalador() -> str:
    sys.path.insert(0, str(RAIZ))
    from detectame.legal import a_texto_plano

    return a_texto_plano(ORIGEN.read_text(encoding="utf-8"))


def main() -> int:
    DESTINO.write_text(texto_instalador(), encoding="utf-8-sig", newline="\r\n")
    print(f"Escrito {DESTINO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
