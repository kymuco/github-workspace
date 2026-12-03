def clamp(value, minimum, maximum):
    """Constrain value to the inclusive interval [minimum, maximum]."""
    if minimum > maximum:
        raise ValueError("minimum must be less than or equal to maximum")
    return min(max(value, minimum), maximum)
