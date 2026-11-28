"""Normalización de texto con tabla de posiciones de vuelta al original (compartida por Pangram y el lector Claude)."""

_COMILLAS = {c: '"' for c in "«»“”„‟"} | {c: "'" for c in "‘’‚‛"}
_RAYAS = {c: "-" for c in "—–‒―−‐‑"}


def normalizar_con_indices(original: str, *, a_fondo: bool = False) -> tuple[str, list[int]]:
    """Devuelve el texto normalizado y, para cada carácter, su posición en el original.

    Siempre: comillas tipográficas y angulares a rectas; espacios y saltos de línea repetidos se colapsan.
    Con `a_fondo`: además rayas y guiones a «-», y cualquier espacio (también el no separable o un salto)
    cuenta como un único espacio.
    """
    salida: list[str] = []
    origen: list[int] = []
    previo = ""
    for i, c in enumerate(original):
        c = _COMILLAS.get(c, c)
        if a_fondo:
            c = _RAYAS.get(c, c)
            if c.isspace():
                c = " "
        if c in " \n" and previo == c:
            continue  # los espacios y saltos de línea repetidos se colapsan
        salida.append(c)
        origen.append(i)
        previo = c
    return "".join(salida), origen
