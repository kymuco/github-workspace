"""Integrated factory report."""

from .bounds import clamp
from .labels import normalize_label
from .stats import mean
from .totals import sum_squares


def build_report(label, values):
    """Summarize the original values and clamp their mean for the level."""
    values = tuple(values)
    average = mean(values)
    return {
        "label": normalize_label(label),
        "mean": average,
        "energy": sum_squares(values),
        "level": clamp(average, 0, 10),
    }
