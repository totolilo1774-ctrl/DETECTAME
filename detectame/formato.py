"""Formato de números en español (RAE), compartido por el comparador y el detector."""

from decimal import ROUND_HALF_UP, Decimal


def redondear(x: float, decimales: int) -> Decimal:
    return Decimal(repr(x)).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


def num(x: float, decimales: int = 0) -> str:
    """Formato español (RAE): coma decimal; punto de millar solo desde cinco cifras enteras."""
    d = redondear(x, decimales)
    entero, _, frac = f"{abs(d):f}".partition(".")
    if len(entero) >= 5:
        entero = f"{int(entero):,}".replace(",", ".")
    return ("-" if d < 0 else "") + entero + (f",{frac}" if frac else "")


def pct(p: float) -> str:
    """Porcentaje con «%»: entero; con un decimal si es menor que 1; «menos del 0,1 %» si es casi cero."""
    if p == 0:
        return "0 %"
    if p < 0.1:
        return "menos del 0,1 %"
    if p < 1 and redondear(p, 1) < 1:
        return f"{num(p, 1)} %"
    return f"{num(p)} %"


def entre_comillas(nombre: str) -> str:
    """«nombre», salvo que ya lleve sus propias comillas latinas (no se anidan «« »»)."""
    return nombre if "«" in nombre else f"«{nombre}»"
