"""Punto de entrada del ejecutable de Windows empaquetado con PyInstaller."""

import multiprocessing

# Lo primero de todo: «Recalcular» mide los libros en procesos aparte, y en el .exe cada uno de ellos
# vuelve a arrancar este mismo programa. freeze_support() los reconoce, hace su trabajo y los cierra
# aquí, antes de que lleguen a abrir el servidor o la ventana.
multiprocessing.freeze_support()

import sys  # noqa: E402

if __name__ == "__main__" and "--borrar-claves" in sys.argv[1:]:
    # Lo llama el desinstalador (empaquetado\instalador.iss) si el usuario pide borrar sus claves:
    # las quita del Administrador de credenciales de Windows y de config.env, y sale sin abrir nada.
    from detectame.config import borrar_claves_cli

    raise SystemExit(borrar_claves_cli())

from detectame.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
