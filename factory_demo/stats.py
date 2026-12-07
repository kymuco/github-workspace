"""Arithmetic mean for factory reports."""

from statistics import mean as _mean


def mean(values):
    """Return the arithmetic mean; raise ValueError for empty input."""
    return _mean(values)
