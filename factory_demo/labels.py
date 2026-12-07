"""Label normalization."""


def normalize_label(label):
    """Strip and collapse whitespace into single ASCII spaces."""
    return " ".join(label.split())
