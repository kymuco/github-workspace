"""Utilities for working with ordered numeric iterables.

Numeric functions accept finite real numbers (int, float, Fraction, Decimal,
and compatible numbers.Real implementations), but deliberately reject bool.
Input iterables are materialized once; mappings and unordered sets are rejected.
Empty inputs produce empty lists. Decimal and Fraction arithmetic is preserved
when the supplied values support the corresponding Python arithmetic.
"""

from collections.abc import Mapping, Set
from decimal import Decimal
from fractions import Fraction
import math
from numbers import Real
from typing import Iterable, List, Union, Any


Number = Union[Real, Decimal]


def _ordered_iterable(values, name):
    """Return an iterator, rejecting unordered/non-iterable containers."""
    if isinstance(values, (Mapping, Set)):
        raise TypeError(f"{name} must be an ordered iterable, not a mapping or set")
    try:
        return iter(values)
    except TypeError:
        raise TypeError(f"{name} must be iterable") from None


def _ordered_items(values, name):
    return list(_ordered_iterable(values, name))


def _is_finite_number(value):
    """Check finiteness without converting arbitrary-size integers/fractions."""
    if isinstance(value, (int, Fraction)):
        return True
    if isinstance(value, Decimal):
        return value.is_finite()
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _numeric_values(values, name="values"):
    if isinstance(values, (str, bytes, bytearray)):
        raise TypeError(f"{name} must contain numeric values, not text or bytes")
    items = _ordered_items(values, name)
    for index, value in enumerate(items):
        if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
            raise TypeError(
                f"{name}[{index}] must be a real number (bool is not accepted)"
            )
        if not _is_finite_number(value):
            raise ValueError(f"{name}[{index}] must be finite")
    return items


def _positive_integer(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be a positive integer")
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def cumulative_sum(values: Iterable[Number]) -> List[Number]:
    """Return the running totals of a finite numeric iterable.

    The result has one item per input item. Empty input returns an empty list.
    Values must be finite real numbers; bool, complex values, strings,
    text, bytes, mappings, sets, and non-numeric items are rejected. Python arithmetic is
    used without coercing values to float, preserving int, Fraction, and
    Decimal results where their operations are compatible.

    Raises:
        TypeError: if the input is not an ordered iterable or contains a
            non-real value (including bool).
        ValueError: if an input value or running total is non-finite.
    """
    items = _numeric_values(values)
    result = []
    total = 0
    for value in items:
        total = total + value
        if not _is_finite_number(total):
            raise ValueError("running total must remain finite")
        result.append(total)
    return result


def moving_average(values: Iterable[Number], window: int) -> List[Number]:
    """Return simple moving averages over complete, consecutive windows.

    window must be a positive int (bool is rejected). The result length is
    max(0, len(values) - window + 1). An empty input or a window larger than
    the input returns an empty list. The function does not pad partial
    windows. Arithmetic is performed using the input numeric types;
    incompatible mixed types raise the normal Python TypeError rather than
    being coerced.

    Raises:
        TypeError: if values are not an ordered iterable of real numbers, or
            window is not an int.
        ValueError: if window is not positive or values/results are non-finite.
    """
    _positive_integer(window, "window")
    items = _numeric_values(values)
    if window > len(items):
        return []

    averages = []
    for start in range(len(items) - window + 1):
        total = sum(items[start:start + window])
        if not _is_finite_number(total):
            raise ValueError("window total must be finite")
        average = total / window
        if not _is_finite_number(average):
            raise ValueError("moving average must be finite")
        averages.append(average)
    return averages


def chunked(iterable: Iterable[Any], size: int) -> List[List[Any]]:
    """Split an ordered iterable into lists of at most size items.

    The final chunk may be shorter than size. Empty input returns an empty
    list. The input is consumed once and is not modified. Mappings and sets
    are rejected because their iteration does not represent a sequence
    contract.

    Raises:
        TypeError: if the input is not an ordered iterable or size is not an
            int (bool is rejected).
        ValueError: if size is not positive.
    """
    _positive_integer(size, "size")
    iterator = _ordered_iterable(iterable, "iterable")
    chunks = []
    while True:
        chunk = []
        for _ in range(size):
            try:
                chunk.append(next(iterator))
            except StopIteration:
                break
        if not chunk:
            return chunks
        chunks.append(chunk)
