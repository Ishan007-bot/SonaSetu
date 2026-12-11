"""Gold units. Weights are integer milligrams, purity is parts per thousand (916 = 22K).

Floats are never used for gold amounts (plan.md section 5).
"""


def fine_mg(gross_mg: int, purity_ppt: int) -> int:
    """Fine gold in mg = gross mg x purity / 1000, rounded half to even."""
    if not isinstance(gross_mg, int) or not isinstance(purity_ppt, int):
        raise TypeError("gross_mg and purity_ppt must be integers")
    if gross_mg < 0:
        raise ValueError("gross_mg must not be negative")
    if not 1 <= purity_ppt <= 1000:
        raise ValueError("purity_ppt must be between 1 and 1000")
    q, r = divmod(gross_mg * purity_ppt, 1000)
    if r > 500 or (r == 500 and q % 2 == 1):
        q += 1
    return q


def g(mg: int) -> str:
    """Display only: 19907 -> '19.907 g'."""
    sign = "-" if mg < 0 else ""
    whole, frac = divmod(abs(mg), 1000)
    return f"{sign}{whole}.{frac:03d} g"
