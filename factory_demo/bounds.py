"""Inclusive numeric bounds."""


def clamp(value, minimum, maximum):
    """Restrict value to the inclusive interval [minimum, maximum]."""
    if minimum > maximum:
        raise ValueError("minimum must not exceed maximum")
    return min(max(value, minimum), maximum)
