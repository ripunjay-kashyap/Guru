"""Decides whether two mathematical expressions are equal, and keeps the evidence for the decision."""

import signal
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

import sympy as sp

Verdict = Literal["pass", "fail", "unknown"]

EXACT = 1e-9
MEASURED = 0.002
DECIMAL = 0.01
ROUNDED = 0.02

_REAL = [2, 3, -1, sp.Rational(1, 2), 5, -2, sp.Rational(3, 2), sp.Rational(-1, 2), 4, sp.Rational(1, 3), 7]
_POSITIVE = [2, 3, sp.Rational(1, 2), 5, 4, sp.Rational(3, 2), sp.Rational(1, 3), 7, sp.Rational(5, 4), 6, 9]
_WHOLE = [2, 3, 5, 4, 7, 6, 8, 9, 10, 11, 12]
_MIN_POINTS = 4


class CheckTimeout(Exception):
    """A single check ran out of time."""


@contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """Interrupts pure-Python SymPy work. Signals only work in a main thread, which the worker process has."""
    if sys.platform == "win32" or threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(*_: object) -> None:
        raise CheckTimeout

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


@dataclass
class Outcome:
    """`public` may be shown to a student at any time. `private` can give the answer away."""

    verdict: Verdict
    code: str
    method: Literal["symbolic", "numeric"] | None = None
    public: dict[str, Any] = field(default_factory=dict)
    private: dict[str, Any] = field(default_factory=dict)


def settle(expr: Any, unknowns: frozenset[Any] | set[Any] = frozenset()) -> Any:
    """Carries out derivatives, limits, finite sums and products. Integrals are left for numeric evaluation.

    Those that contain something still unknown have to wait: dy/dx is not 0 just because y is not known yet.
    """

    def ready(e: Any, kind: Any) -> bool:
        return isinstance(e, kind) and not e.free_symbols & unknowns

    for kind in (sp.Derivative, sp.Limit, sp.Sum, sp.Product):
        if expr.has(kind):
            expr = expr.replace(lambda e, k=kind: ready(e, k), lambda e: e.doit())
    return expr


def number(expr: Any) -> complex | None:
    """Numeric value, or None when the expression is undefined or still has free symbols."""
    try:
        value = sp.N(expr, 25)
        if value.has(sp.nan, sp.zoo, sp.oo) or value.free_symbols:
            return None
        return complex(value)
    except (TypeError, ValueError, ArithmeticError, AttributeError):
        return None


def near(left: complex, right: complex, rel: float, scale: float = 0.0) -> bool:
    size = max(abs(left), abs(right), scale)
    return abs(left - right) <= rel * size or abs(left - right) < 1e-22 * max(1.0, scale)


def show(value: complex) -> str:
    """Short decimal for display."""

    def real(x: float) -> str:
        return f"{x:.4g}" if abs(x) < 1e4 else f"{x:.6g}"

    if abs(value.imag) <= 1e-12 * max(1.0, abs(value.real)):
        return real(value.real)
    sign = "+" if value.imag >= 0 else "-"
    return f"{real(value.real)} {sign} {real(abs(value.imag))}i"


def _scale(*sides: Any) -> float:
    """Largest additive term, so that `F - m*g = 0` is judged relative to m*g and not to zero."""
    sizes = [abs(v) for side in sides for term in sp.Add.make_args(side) if (v := number(term)) is not None]
    return max(sizes, default=0.0)


def _indefinite_variable(*sides: Any) -> Any | None:
    for side in sides:
        for integral in side.atoms(sp.Integral):
            for limit in integral.limits:
                if len(limit) == 1:
                    return limit[0]
    return None


def _choices(symbol: Any) -> list[Any]:
    if symbol.is_integer:
        return _WHOLE
    return _POSITIVE if symbol.is_nonnegative else _REAL


def _is_zero(expr: Any) -> bool:
    try:
        with_budget = sp.simplify(expr)
        return bool(with_budget == 0)
    except CheckTimeout:
        raise
    except Exception:  # SymPy's simplifier has many failure modes; the numeric evidence still stands
        return False


def compare(left: Any, right: Any, rel: float) -> Outcome:
    """Are the two sides equal for every allowed value of the symbols that remain in them?"""
    if isinstance(left, sp.MatrixBase) or isinstance(right, sp.MatrixBase):
        return _compare_matrices(left, right, rel)

    variable = _indefinite_variable(left, right)
    if variable is not None:
        # Antiderivatives agree up to a constant, so compare their derivatives.
        left, right = left.diff(variable), right.diff(variable)
    left, right = settle(left), settle(right)
    symbols = sorted(left.free_symbols | right.free_symbols, key=str)

    outcome = _compare_at_points(left, right, symbols, rel) if symbols else _compare_numbers(left, right, rel)
    if variable is not None and outcome.verdict == "fail":
        outcome.code = "antiderivative"
    if outcome.verdict == "pass" and rel == EXACT and _is_zero(left - right):
        outcome.method = "symbolic"
    return outcome


def _compare_numbers(left: Any, right: Any, rel: float) -> Outcome:
    a, b = number(left), number(right)
    if a is None or b is None:
        return Outcome("unknown", "undefined")
    private: dict[str, Any] = {"left": show(a), "right": show(b)}
    if near(a, b, rel, _scale(left, right)):
        return Outcome("pass", "equal", "numeric", private=private)
    if _is_rounding(a, right) or _is_rounding(b, left):
        return Outcome("pass", "rounded", "numeric", private=private)
    if abs(a) > 0 and abs(b) > 0:
        private["ratio"] = show(b / a)
    return Outcome("fail", "not_equal", "numeric", private=private)


def _is_rounding(exact: complex, claimed: Any) -> bool:
    """14 is an acceptable way to write 14.14, even without an explicit 'approximately equal'."""
    return bool(
        claimed.is_Integer
        and abs(claimed) >= 10
        and abs(exact.imag) < 1e-12
        and round(exact.real) == int(claimed)
        and abs(exact.real - int(claimed)) <= ROUNDED * abs(exact.real)
    )


def _compare_at_points(left: Any, right: Any, symbols: list[Any], rel: float) -> Outcome:
    complex_allowed = any(s.is_real is None for s in symbols) or (left + right).has(sp.I)
    agreed = 0
    for attempt in range(22):
        point = {s: _choices(s)[(attempt + 3 * i) % 11] for i, s in enumerate(symbols)}
        if attempt >= 11:
            # Second pass: shift off the tidy values, which can sit on poles of both sides.
            point = {s: v + (0 if s.is_integer else sp.Rational(1, 17 + i)) for i, (s, v) in enumerate(point.items())}
        x, y = left.subs(point), right.subs(point)
        a, b = number(x), number(y)
        if a is None or b is None:
            continue
        if not complex_allowed and (abs(a.imag) > 1e-12 or abs(b.imag) > 1e-12):
            continue
        if not near(a, b, rel, _scale(x, y)):
            shown = {str(s): str(v) for s, v in point.items()}
            return Outcome(
                "fail", "counterexample", "numeric", public={"point": shown, "left": show(a), "right": show(b)}
            )
        agreed += 1
        if agreed >= 8:
            break
    if agreed >= _MIN_POINTS:
        return Outcome("pass", "identity", "numeric", public={"points": agreed})
    if _is_zero(left - right):
        return Outcome("pass", "identity", "symbolic")
    return Outcome("unknown", "undefined")


def _compare_matrices(left: Any, right: Any, rel: float) -> Outcome:
    if not (isinstance(left, sp.MatrixBase) and isinstance(right, sp.MatrixBase)) or left.shape != right.shape:
        return Outcome("fail", "shape", "symbolic")
    method: Literal["symbolic", "numeric"] = "symbolic"
    for row in range(left.rows):
        for col in range(left.cols):
            outcome = compare(left[row, col], right[row, col], rel)
            if outcome.verdict != "pass":
                outcome.code = "matrix_entry" if outcome.verdict == "fail" else outcome.code
                outcome.public = {**outcome.public, "row": row + 1, "column": col + 1}
                return outcome
            if outcome.method == "numeric":
                method = "numeric"
    return Outcome("pass", "equal", method)
