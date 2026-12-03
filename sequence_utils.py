"""Utilities for finite real-number iterables."""

import math
from numbers import Real


def _validated_values(data):
    """Consume an iterable once and return its values as finite floats."""
    if isinstance(data, (str, bytes, bytearray)):
        raise TypeError("data must be an iterable of real numbers")
    try:
        iterator = iter(data)
    except TypeError as exc:
        raise TypeError("data must be an iterable of real numbers") from exc

    values = []
    for item in iterator:
        if isinstance(item, bool) or not isinstance(item, Real):
            raise TypeError("data elements must be real numbers, excluding bool")
        try:
            number = float(item)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("data elements must be finite real numbers") from exc
        if not math.isfinite(number):
            raise ValueError("data elements must be finite real numbers")
        values.append(number)
    return values


def cumulative_sum(data):
    """Return running totals, or [] for empty input."""
    values = _validated_values(data)
    result = []
    total = 0.0
    for value in values:
        total += value
        result.append(total)
    return result


def first_differences(data):
    """Return consecutive differences; fewer than two items yields []."""
    values = _validated_values(data)
    return [values[i] - values[i - 1] for i in range(1, len(values))]


def moving_average(data, window):
    """Return means of complete windows without edge padding."""
    if isinstance(window, bool) or not isinstance(window, int):
        raise TypeError("window must be an integer, excluding bool")
    if window <= 0:
        raise ValueError("window must be positive")

    values = _validated_values(data)
    if not values or window > len(values):
        raise ValueError("window must fit within nonempty data")

    return [
        math.fsum(values[start + offset] / window for offset in range(window))
        for start in range(len(values) - window + 1)
    ]
