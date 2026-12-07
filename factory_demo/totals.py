"""Aggregate numeric energy."""


def sum_squares(values):
    """Return the sum of squared values, or zero for empty input."""
    return sum(value * value for value in values)
