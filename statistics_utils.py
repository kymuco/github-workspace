"""Validated descriptive statistics for finite real-number sequences."""

import math
from collections.abc import Sequence
from numbers import Rational, Real
from statistics import mean as _mean
from statistics import median as _median
from statistics import pstdev as _pstdev
from statistics import pvariance as _pvariance


def _validated_values(values):
    """Return a validated tuple of finite real numbers."""
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(values, Sequence):
        raise TypeError("values must be a sequence of real numbers")

    data = tuple(values)
    if not data:
        raise ValueError("values must not be empty")

    for value in data:
        if isinstance(value, bool) or not isinstance(value, Real):
            raise TypeError("all values must be real numbers; bool is not accepted")
        # Rational values (including integers and Fractions) are always finite.
        if not isinstance(value, Rational) and not math.isfinite(value):
            raise ValueError("all values must be finite")

    return data


def mean(values):
    """Return the arithmetic mean of a non-empty sequence of finite real numbers."""
    return _mean(_validated_values(values))


def median(values):
    """Return the median of a non-empty sequence of finite real numbers."""
    return _median(_validated_values(values))


def variance(values):
    """Return the population variance (sum of squared deviations divided by N)."""
    return _pvariance(_validated_values(values))


def standard_deviation(values):
    """Return the population standard deviation."""
    return _pstdev(_validated_values(values))
