"""Simple interval validation for the first feedback-loop stage."""


def validate_interval(start, end):
    """Return ``(start, end)`` when ``start < end``; otherwise raise ValueError."""
    if start >= end:
        raise ValueError("interval start must be less than end")
    return start, end
