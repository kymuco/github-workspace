"""Independent population-statistics helpers using only the Python standard library.

Public functions: mean(data), median(data), variance(data), stddev(data).
Each accepts a finite iterable of real numeric values (including a one-shot
iterator), consumes it exactly once, and returns a Python float. ``bool`` and
complex values are not accepted. ``int``, ``float``, ``Fraction``, ``Decimal``
and other ``numbers.Real`` values are supported when convertible to a finite
float. The conversion means that large integers and high-precision decimals
may lose precision; values outside the finite float range are rejected.

TypeError: non-iterable input or an element that is not a real number.
ValueError: empty input, NaN, infinity, or a result that cannot be represented
    as a finite float. Floating-point rounding and underflow remain possible.
Variance and standard deviation use population semantics (ddof=0).
"""

import math
from decimal import Decimal
from numbers import Real


def _validated_data(data):
    """Materialize an iterable once and validate its finite numeric elements."""
    try:
        iterator = iter(data)
    except TypeError:
        raise TypeError("data must be an iterable of real numbers") from None

    values = []
    for index, value in enumerate(iterator):
        if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
            raise TypeError(f"data[{index}] must be a real number, not bool")
        try:
            number = float(value)
        except OverflowError:
            raise ValueError(f"data[{index}] is outside the finite float range") from None
        except ValueError:
            raise ValueError(f"data[{index}] must be finite") from None
        if not math.isfinite(number):
            raise ValueError(f"data[{index}] must be finite")
        values.append(number)

    if not values:
        raise ValueError("data must not be empty")
    return values


def _mean_of_validated(values):
    """Use fsum on normalized values to avoid overflowing their raw sum."""
    n = len(values)
    try:
        result = math.fsum(value / n for value in values)
    except OverflowError:
        raise ValueError("mean cannot be represented as a finite float") from None
    if not math.isfinite(result):
        raise ValueError("mean cannot be represented as a finite float")
    return result


def _variance_of_validated(values):
    """Two-pass population variance, using a stable mean and compensated sum."""
    if len(values) == 1:
        return 0.0
    center = _mean_of_validated(values)  # First pass: mean.
    n = len(values)
    try:
        # Second pass: sum squared centered deviations, divided by N.
        # Divide before multiplying to avoid overflow in the raw sum of squares
        # and to avoid rounding from a separate sqrt(N) normalization.
        result = math.fsum(((value - center) / n) * (value - center) for value in values)
    except OverflowError:
        raise ValueError("variance cannot be represented as a finite float") from None
    if not math.isfinite(result):
        raise ValueError("variance cannot be represented as a finite float")
    return result


def mean(data):
    """Return the arithmetic mean as float using math.fsum.

    Accepts a finite iterable of real numbers; rejects bool. Raises TypeError
    for non-iterables/non-numeric elements and ValueError for empty/non-finite
    data or an unrepresentable result. A generator is consumed once.
    """
    return _mean_of_validated(_validated_data(data))


def median(data):
    """Return the median as float, averaging the middle pair for even counts.

    Accepts a finite iterable of real numbers; rejects bool. Raises TypeError
    for non-iterables/non-numeric elements and ValueError for empty/non-finite
    data. A generator is consumed once. Does not mutate the input.
    """
    values = sorted(_validated_data(data))
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    # Half before addition avoids overflow for two very large finite values.
    return math.fsum((values[middle - 1] / 2, values[middle] / 2))


def variance(data):
    """Return population variance (sum of squared deviations / N) as float.

    Uses a two-pass algorithm with math.fsum and centered deviations. A single
    element has variance 0.0. Raises TypeError for invalid input types and
    ValueError for empty/non-finite data or unrepresentable variance.
    """
    return _variance_of_validated(_validated_data(data))


def stddev(data):
    """Return population standard deviation as float (sqrt of variance).

    Uses math.sqrt on the two-pass population variance (ddof=0). A single
    element has standard deviation 0.0. Raises TypeError for invalid input
    types and ValueError for empty/non-finite data or unrepresentable variance.
    """
    return math.sqrt(_variance_of_validated(_validated_data(data)))
