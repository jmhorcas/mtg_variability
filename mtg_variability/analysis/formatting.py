"""Human-readable forms of very large numbers (exact integers stay exact)."""

from __future__ import annotations

import math
from fractions import Fraction


def split_sci(value: Fraction | int, digits: int = 3) -> tuple[float, int]:
    """``value`` = mantissa x 10**exponent with 1 <= mantissa < 10."""
    fraction = Fraction(value)
    if fraction == 0:
        return 0.0, 0
    exponent = len(str(fraction.numerator)) - len(str(fraction.denominator))
    mantissa = fraction / (Fraction(10) ** exponent)
    while mantissa >= 10:
        mantissa /= 10
        exponent += 1
    while mantissa < 1:
        mantissa *= 10
        exponent -= 1
    return round(float(mantissa), digits - 1), exponent


def sci(value: int, digits: int = 3) -> str:
    """``16800`` -> ``1.68 x 10^4``; ``0`` -> ``0``."""
    mantissa, exponent = split_sci(value, digits)
    if value == 0:
        return "0"
    if mantissa >= 10:  # rounding carried over
        mantissa, exponent = mantissa / 10, exponent + 1
    return f"{mantissa:g} x 10^{exponent}"


def percent_sci(numerator: int, denominator: int, digits: int = 3) -> str:
    """``numerator / denominator`` as a percentage written ``a x 10^b %``."""
    if denominator <= 0 or numerator <= 0:
        return "0 %"
    mantissa, exponent = split_sci(Fraction(numerator * 100, denominator), digits)
    if mantissa >= 10:
        mantissa, exponent = mantissa / 10, exponent + 1
    return f"{mantissa:g} x 10^{exponent} %"


def log10_int(value: int) -> float:
    return math.log10(value) if value > 0 else 0.0


def log10_percent(numerator: int, denominator: int) -> float:
    """log10 of the percentage ``100 * numerator / denominator``."""
    if denominator <= 0 or numerator <= 0:
        return float("-inf")
    return log10_int(numerator) - log10_int(denominator) + 2
