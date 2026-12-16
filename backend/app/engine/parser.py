"""Turns machine-readable maths written by the language model into SymPy objects.

`sympify` and `parse_expr` evaluate arbitrary Python, and the strings we handle are influenced by what a
student typed or photographed. So the text is parsed to a Python AST and only an explicit whitelist of
nodes, functions and constants is converted. Anything else raises `ParseError`.
"""

import ast
import re
from collections.abc import Callable
from typing import Any

import sympy as sp
from sympy.functions.elementary.trigonometric import InverseTrigonometricFunction

from app.engine.units import UNITS

MAX_LENGTH = 1200
MAX_NODES = 400
MAX_EXPONENT = 400


class ParseError(ValueError):
    """The text is not in the small expression language the engine accepts."""


def _matrix(rows: Any) -> Any:
    return sp.ImmutableMatrix(rows)


def _log(value: Any, base: Any = None) -> Any:
    return sp.log(value) if base is None else sp.log(value, base)


def _factorial(value: Any) -> Any:
    if value.is_number and value > 2000:
        raise ParseError("factorial is too large")
    return sp.factorial(value)


def _bracket(value: Any, limits: Any) -> Any:
    """`[F(x)]` from a to b, the line between an integral and its value."""
    variable, low, high = limits
    ends = [value.subs(variable, end) if end.is_finite else sp.Limit(value, variable, end) for end in (high, low)]
    return ends[0] - ends[1]


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sec": sp.sec,
    "csc": sp.csc,
    "cosec": sp.csc,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "acot": sp.acot,
    "asec": sp.asec,
    "acsc": sp.acsc,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "exp": sp.exp,
    "log": _log,
    "ln": sp.log,
    "log10": lambda value: sp.log(value, 10),
    "sqrt": sp.sqrt,
    "cbrt": lambda value: sp.real_root(value, 3),
    "root": sp.real_root,
    "abs": sp.Abs,
    "Abs": sp.Abs,
    "floor": sp.floor,
    "ceiling": sp.ceiling,
    "factorial": _factorial,
    "binomial": sp.binomial,
    "nCr": sp.binomial,
    "nPr": lambda n, r: sp.ff(n, r),
    "Max": sp.Max,
    "Min": sp.Min,
    "re": sp.re,
    "im": sp.im,
    "arg": sp.arg,
    "conjugate": sp.conjugate,
    "Derivative": sp.Derivative,
    "Integral": sp.Integral,
    "Bracket": _bracket,
    "Limit": sp.Limit,
    "Sum": sp.Sum,
    "Product": sp.Product,
    "Matrix": _matrix,
    "det": lambda m: m.det(),
    "transpose": lambda m: m.T,
    "inv": lambda m: m.inv(),
    "dot": lambda a, b: a.dot(b),
    "cross": lambda a, b: a.cross(b),
    "norm": lambda a: a.norm(),
    "deg": lambda value: value if value.has(InverseTrigonometricFunction) else value * sp.pi / 180,
}

# `E` and `I` stay ordinary letters: in physics they are energy or field, and current or moment of inertia.
CONSTANTS: dict[str, Any] = {
    "pi": sp.pi,
    "oo": sp.oo,
    "ImagUnit": sp.I,
    "EulerE": sp.E,
}

DOMAINS: dict[str, dict[str, bool]] = {
    "real": {"real": True},
    "positive": {"positive": True},
    "nonnegative": {"nonnegative": True},
    "integer": {"integer": True},
    "natural": {"integer": True, "positive": True},
    "complex": {},
}

_COMPARISONS: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Lt: sp.Lt,
    ast.LtE: sp.Le,
    ast.Gt: sp.Gt,
    ast.GtE: sp.Ge,
    ast.Eq: sp.Eq,
    ast.NotEq: sp.Ne,
}

_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,40}$")


class Parser:
    """Parses expressions that share one set of symbols and domain assumptions."""

    def __init__(self, domains: dict[str, str] | None = None, units: dict[str, Any] = UNITS) -> None:
        self.domains = domains or {}
        self._units = units
        self._symbols: dict[str, Any] = {}

    def symbol(self, name: str) -> Any:
        if not _NAME.match(name) or name in FUNCTIONS or name in CONSTANTS or name in UNITS:
            raise ParseError(f"'{name}' cannot be used as a symbol")
        if name not in self._symbols:
            assumptions = DOMAINS.get(self.domains.get(name, "real"), DOMAINS["real"])
            self._symbols[name] = sp.Symbol(name, **assumptions)
        return self._symbols[name]

    def expr(self, text: str) -> Any:
        """An expression: number, symbol, formula, matrix."""
        value = self._parse(text)
        if isinstance(value, (tuple, str)) or getattr(value, "is_Boolean", False):
            raise ParseError(f"expected an expression, got: {text[:80]}")
        if isinstance(value, sp.core.relational.Relational):
            raise ParseError(f"expected an expression without a comparison, got: {text[:80]}")
        return value

    def condition(self, text: str) -> Any:
        """An inequality, or several joined with `and` / `or`."""
        value = self._parse(text)
        if value is sp.true or value is sp.false:
            return value
        if not isinstance(value, (sp.core.relational.Relational, sp.logic.boolalg.BooleanFunction)):
            raise ParseError(f"expected a comparison, got: {text[:80]}")
        return value

    def equation(self, text: str) -> tuple[Any, Any]:
        """`lhs = rhs` (a double `==` is accepted too)."""
        parts = re.split(r"(?<![<>!=])={1,2}(?!=)", text)
        if len(parts) != 2:
            raise ParseError(f"expected exactly one '=' in: {text[:80]}")
        return self.expr(parts[0]), self.expr(parts[1])

    def _parse(self, text: str) -> Any:
        source = text.strip().replace("^", "**").replace("−", "-").replace("·", "*").replace("×", "*")
        if not source:
            raise ParseError("empty expression")
        if len(source) > MAX_LENGTH:
            raise ParseError("expression is too long")
        try:
            tree = ast.parse(source, mode="eval")
        except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
            raise ParseError(f"not a valid expression: {text[:80]}") from exc
        if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
            raise ParseError("expression is too complex")
        try:
            return self._convert(tree.body)
        except ParseError:
            raise
        except Exception as exc:  # SymPy raises many types for ill-formed maths (shape errors, bad limits...)
            raise ParseError(f"could not interpret: {text[:80]} ({type(exc).__name__})") from exc

    def _convert(self, node: ast.expr) -> Any:
        match node:
            case ast.Constant(value=bool()):
                raise ParseError("booleans are not allowed")
            case ast.Constant(value=int() as number):
                return sp.Integer(number)
            case ast.Constant(value=float() as number):
                return sp.Rational(repr(number))
            case ast.Name(id=name):
                if name in CONSTANTS:
                    return CONSTANTS[name]
                if name in UNITS:
                    return self._units[name]
                return self.symbol(name)
            case ast.UnaryOp(op=ast.USub(), operand=operand):
                return -self._convert(operand)
            case ast.UnaryOp(op=ast.UAdd(), operand=operand):
                return self._convert(operand)
            case ast.BinOp(left=left, op=op, right=right):
                return self._binary(op, self._convert(left), self._convert(right))
            case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
                if name not in FUNCTIONS:
                    raise ParseError(f"unknown function '{name}'")
                return FUNCTIONS[name](*(self._argument(arg) for arg in args))
            case ast.Compare(left=left, ops=ops, comparators=comparators):
                values = [self._convert(left), *(self._convert(c) for c in comparators)]
                relations = [self._comparison(op)(a, b) for op, a, b in zip(ops, values[:-1], values[1:], strict=True)]
                return sp.And(*relations) if len(relations) > 1 else relations[0]
            case ast.BoolOp(op=op, values=operands):
                join = sp.And if isinstance(op, ast.And) else sp.Or
                return join(*(self._convert(v) for v in operands))
        raise ParseError(f"'{type(node).__name__}' is not allowed")

    def _argument(self, node: ast.expr) -> Any:
        """Function arguments may also be tuples (integration limits), matrix rows, or a limit direction."""
        match node:
            case ast.Tuple(elts=items):
                return tuple(self._argument(item) for item in items)
            case ast.List(elts=items):
                return [self._argument(item) for item in items]
            case ast.Constant(value="+" | "-" | "+-" as direction):
                return direction
        return self._convert(node)

    @staticmethod
    def _comparison(op: ast.cmpop) -> Callable[[Any, Any], Any]:
        if type(op) not in _COMPARISONS:
            raise ParseError("that comparison is not allowed")
        return _COMPARISONS[type(op)]

    @staticmethod
    def _binary(op: ast.operator, left: Any, right: Any) -> Any:
        match op:
            case ast.Add():
                return left + right
            case ast.Sub():
                return left - right
            case ast.Mult():
                return left * right
            case ast.Div():
                if right == 0:
                    raise ParseError("division by zero")
                return left / right
            case ast.Pow():
                if right.is_number and abs(right) > MAX_EXPONENT:
                    raise ParseError("exponent is too large")
                return left**right
        raise ParseError(f"operator '{type(op).__name__}' is not allowed")
