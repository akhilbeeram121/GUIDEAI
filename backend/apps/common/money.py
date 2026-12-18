"""Decimal money helpers. Arithmetic stays in Decimal; rounding happens only for display."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

CURRENCY_SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£", "AED": "AED ", "SGD": "S$", "AUD": "A$"}
SUPPORTED_CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "AUD", "CAD", "JPY"]


class MoneyError(ValueError):
    pass


def to_decimal(value: Any, *, field: str = "value") -> Decimal:
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, bool):
        raise MoneyError(f"{field} must be a number")
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, float):
        result = Decimal(str(value))
    elif isinstance(value, str):
        cleaned = value.replace(",", "").replace("₹", "").strip()
        try:
            result = Decimal(cleaned)
        except InvalidOperation as exc:
            raise MoneyError(f"{field} must be a number") from exc
    else:
        raise MoneyError(f"{field} must be a number")
    if not result.is_finite():
        raise MoneyError(f"{field} must be a finite number")
    return result


def plain_decimal(value: Decimal) -> str:
    """Decimal → plain string without exponent notation (200000, 12.5)."""
    if value == value.to_integral_value():
        return str(value.quantize(Decimal(1)))
    return format(value.normalize(), "f")


def decimal_str(value: Decimal | None, places: int = 2) -> str | None:
    """Serialise a Decimal for JSON without float conversion (rounded for display)."""
    if value is None:
        return None
    quant = Decimal(1).scaleb(-places)
    return str(value.quantize(quant, rounding=ROUND_HALF_UP))


def _group_indian(integer_digits: str) -> str:
    if len(integer_digits) <= 3:
        return integer_digits
    last3 = integer_digits[-3:]
    rest = integer_digits[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return ",".join(groups + [last3])


def format_money(value: Decimal | None, currency: str = "INR", *, places: int = 2, symbol: bool = True) -> str:
    if value is None:
        return "Unavailable"
    if not isinstance(value, Decimal):
        value = to_decimal(value)
    quant = Decimal(1).scaleb(-places)
    rounded = value.quantize(quant, rounding=ROUND_HALF_UP)
    negative = rounded < 0
    text = f"{abs(rounded):.{places}f}"
    integer, _, fraction = text.partition(".")
    if currency == "INR":
        integer = _group_indian(integer)
    else:
        integer = f"{int(integer):,}"
    body = integer + (f".{fraction}" if fraction else "")
    prefix = CURRENCY_SYMBOLS.get(currency, f"{currency} ") if symbol else f"{currency} "
    return f"-{prefix}{body}" if negative else f"{prefix}{body}"
