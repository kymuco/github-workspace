"""Small immutable linear algebra primitives (standard library only)."""

from dataclasses import dataclass
import math
from numbers import Real


def _finite_number(value, label):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{label} must be a real number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} is outside the finite floating-point range") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def _items(values, label):
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{label} must be an iterable of numbers")
    try:
        return tuple(values)
    except TypeError as exc:
        raise TypeError(f"{label} must be an iterable of numbers") from exc


@dataclass(frozen=True, init=False)
class Vector:
    """A vector of one or more finite real components."""

    values: tuple

    def __init__(self, values):
        components = _items(values, "vector")
        if not components:
            raise ValueError("vector dimension must be positive")
        object.__setattr__(
            self, "values",
            tuple(_finite_number(value, "vector component") for value in components),
        )

    def __len__(self):
        return len(self.values)

    def __add__(self, other):
        if not isinstance(other, Vector):
            raise TypeError("vector addition requires another Vector")
        if len(self) != len(other):
            raise ValueError("vector dimensions must match")
        return Vector(a + b for a, b in zip(self.values, other.values))

    def __sub__(self, other):
        if not isinstance(other, Vector):
            raise TypeError("vector subtraction requires another Vector")
        if len(self) != len(other):
            raise ValueError("vector dimensions must match")
        return Vector(a - b for a, b in zip(self.values, other.values))

    def __mul__(self, scalar):
        factor = _finite_number(scalar, "scalar")
        return Vector(value * factor for value in self.values)

    def __rmul__(self, scalar):
        return self * scalar

    def dot(self, other):
        if not isinstance(other, Vector):
            raise TypeError("dot product requires another Vector")
        if len(self) != len(other):
            raise ValueError("vector dimensions must match")
        return sum(a * b for a, b in zip(self.values, other.values))

    def __matmul__(self, other):
        return self.dot(other)

    def norm(self):
        return math.hypot(*self.values)


@dataclass(frozen=True, init=False)
class Matrix:
    """A nonempty rectangular matrix of finite real elements."""

    rows: tuple

    def __init__(self, rows):
        raw_rows = _items(rows, "matrix")
        if not raw_rows:
            raise ValueError("matrix must have at least one row")
        validated = []
        width = None
        for raw_row in raw_rows:
            elements = _items(raw_row, "matrix row")
            if not elements:
                raise ValueError("matrix must have at least one column")
            if width is None:
                width = len(elements)
            elif len(elements) != width:
                raise ValueError("matrix rows must have equal lengths")
            validated.append(tuple(
                _finite_number(value, "matrix element") for value in elements
            ))
        object.__setattr__(self, "rows", tuple(validated))

    @property
    def shape(self):
        return (len(self.rows), len(self.rows[0]))

    def __add__(self, other):
        if not isinstance(other, Matrix):
            raise TypeError("matrix addition requires another Matrix")
        if self.shape != other.shape:
            raise ValueError("matrix shapes must match")
        return Matrix(
            (a + b for a, b in zip(left, right))
            for left, right in zip(self.rows, other.rows)
        )

    def __sub__(self, other):
        if not isinstance(other, Matrix):
            raise TypeError("matrix subtraction requires another Matrix")
        if self.shape != other.shape:
            raise ValueError("matrix shapes must match")
        return Matrix(
            (a - b for a, b in zip(left, right))
            for left, right in zip(self.rows, other.rows)
        )

    def __mul__(self, scalar):
        factor = _finite_number(scalar, "scalar")
        return Matrix((value * factor for value in row) for row in self.rows)

    def __rmul__(self, scalar):
        return self * scalar

    def __matmul__(self, other):
        height, width = self.shape
        if isinstance(other, Vector):
            if width != len(other):
                raise ValueError("matrix columns must match vector dimension")
            return Vector(
                sum(a * b for a, b in zip(row, other.values))
                for row in self.rows
            )
        if isinstance(other, Matrix):
            other_height, _ = other.shape
            if width != other_height:
                raise ValueError("left columns must match right rows")
            columns = tuple(zip(*other.rows))
            return Matrix(
                tuple(sum(a * b for a, b in zip(row, column)) for column in columns)
                for row in self.rows
            )
        raise TypeError("matrix multiplication requires Matrix or Vector")

    def transpose(self):
        return Matrix(zip(*self.rows))

    def _square_dimension(self):
        height, width = self.shape
        if height != width:
            raise ValueError("determinant and inverse require a square matrix")
        return height

    def determinant(self):
        """Compute the determinant by elimination with partial pivoting.

        A singular square matrix has determinant zero. Non-square matrices
        raise ValueError.
        """
        size = self._square_dimension()
        work = [list(row) for row in self.rows]
        sign = 1.0
        for col in range(size):
            pivot_row = max(range(col, size), key=lambda row: abs(work[row][col]))
            if work[pivot_row][col] == 0.0:
                return 0.0
            if pivot_row != col:
                work[col], work[pivot_row] = work[pivot_row], work[col]
                sign = -sign
            pivot = work[col][col]
            for row in range(col + 1, size):
                factor = work[row][col] / pivot
                work[row][col] = 0.0
                for index in range(col + 1, size):
                    work[row][index] -= factor * work[col][index]
        result = sign * math.prod(work[index][index] for index in range(size))
        if not math.isfinite(result):
            raise ValueError("determinant is outside the finite floating-point range")
        return result

    def inverse(self):
        """Return the inverse via Gauss-Jordan elimination with partial pivoting.

        A non-square or singular matrix raises ValueError.
        """
        size = self._square_dimension()
        work = [list(row) for row in self.rows]
        inverse = [[float(row == col) for col in range(size)] for row in range(size)]
        for col in range(size):
            pivot_row = max(range(col, size), key=lambda row: abs(work[row][col]))
            pivot = work[pivot_row][col]
            if pivot == 0.0:
                raise ValueError("singular matrix has no inverse")
            if pivot_row != col:
                work[col], work[pivot_row] = work[pivot_row], work[col]
                inverse[col], inverse[pivot_row] = inverse[pivot_row], inverse[col]
            pivot = work[col][col]
            for index in range(size):
                work[col][index] /= pivot
                inverse[col][index] /= pivot
            for row in range(size):
                if row == col:
                    continue
                factor = work[row][col]
                if factor == 0.0:
                    continue
                for index in range(size):
                    work[row][index] -= factor * work[col][index]
                    inverse[row][index] -= factor * inverse[col][index]
                work[row][col] = 0.0
        return Matrix(inverse)
