"""Simple interval validation for the first feedback-loop stage."""


def validate_interval(start, end):
    """Return ``(start, end)`` when ``start < end``; otherwise raise ValueError."""
    if start >= end:
        raise ValueError("interval start must be less than end")
    return start, end


def overlaps(a, b):
    """Check whether two half-open intervals overlap."""
    return a[0] <= b[1] and b[0] <= a[1]
