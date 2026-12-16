"""Renders the engine's expression language as LaTeX exactly as written.

SymPy's own printer reorders terms and works out arithmetic, which would misquote the student and could even show
a corrected value. This walks the same syntax tree as the parser and changes nothing.
"""

import ast
import re

from app.engine.units import UNITS

_GREEK = set(
    [
        "alpha",
        "beta",
        "gamma",
        "delta",
        "epsilon",
        "theta",
        "lambda",
        "mu",
        "nu",
        "pi",
        "rho",
        "sigma",
        "tau",
        "phi",
        "omega",
        "Delta",
        "Omega",
        "Theta",
        "Phi",
        "eta",
    ]
)
_PLAIN_FUNCTIONS = set(
    ["sin", "cos", "tan", "cot", "sec", "csc", "sinh", "cosh", "tanh", "exp", "log", "ln", "det", "arg"]
)
_INVERSE = {"asin": "sin", "acos": "cos", "atan": "tan", "acot": "cot", "asec": "sec", "acsc": "csc"}
_COMPARE = {ast.Lt: "<", ast.LtE: r"\le", ast.Gt: ">", ast.GtE: r"\ge", ast.Eq: "=", ast.NotEq: r"\ne"}
_CONSTANTS = {"pi": r"\pi", "oo": r"\infty", "EulerE": "e", "ImagUnit": "i"}
_UNIT_NAMES = {
    "angstrom": "Å",
    "um": "μm",
    "us": "μs",
    "uA": "μA",
    "uF": "μF",
    "uC": "μC",
    "kohm": "kΩ",
    "ohm": "Ω",
    "deg": "°",
    "degC": "°C",
    "dioptre": "D",
    "litre": "L",
}

_SUM, _PRODUCT, _UNARY, _POWER, _ATOM = range(1, 6)


def to_latex(text: str) -> str:
    """Raises ValueError or SyntaxError when the text cannot be shown."""
    return _render(ast.parse(text.strip().replace("^", "**"), mode="eval").body)[0]


def _render(node: ast.expr) -> tuple[str, int]:
    match node:
        case ast.Constant(value=int() | float() as number):
            return _number(number)
        case ast.Name(id=name):
            return _name(name), _ATOM
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return f"-{_wrap(operand, _PRODUCT)}", _PRODUCT
        case ast.UnaryOp(op=ast.UAdd(), operand=operand):
            return _render(operand)
        case ast.BinOp(left=left, op=op, right=right):
            return _binary(left, op, right)
        case ast.Call(func=ast.Name(id=name), args=args):
            return _call(name, args)
        case ast.Compare(left=left, ops=ops, comparators=comparators):
            parts = [_render(left)[0]]
            for relation, side in zip(ops, comparators, strict=True):
                parts += [_COMPARE[type(relation)], _render(side)[0]]
            return " ".join(parts), 0
        case ast.BoolOp(op=op, values=values):
            word = r"\ \text{and}\ " if isinstance(op, ast.And) else r"\ \text{or}\ "
            return word.join(_render(v)[0] for v in values), 0
    raise ValueError("not displayable")


def _number(number: float) -> tuple[str, int]:
    text = repr(number)
    if "e" in text:
        mantissa, exponent = text.split("e")
        return rf"{mantissa} \times 10^{{{int(exponent)}}}", _PRODUCT
    return text, _ATOM


def _name(name: str) -> str:
    if name in _CONSTANTS:
        return _CONSTANTS[name]
    if name in UNITS:
        unit = name.removeprefix("u_")
        return rf"\,\text{{{_UNIT_NAMES.get(unit, unit)}}}"
    head, _, tail = name.partition("_")
    if not tail and len(head) > 1 and head.rstrip("0123456789") != head:
        stripped = head.rstrip("0123456789")
        head, tail = stripped, head[len(stripped) :]
    base = f"\\{head}" if head in _GREEK else head if len(head) == 1 else rf"\mathrm{{{head}}}"
    return rf"{base}_{{{tail.replace('_', ',')}}}" if tail else base


def _wrap(node: ast.expr, minimum: int) -> str:
    latex, strength = _render(node)
    return latex if strength >= minimum else rf"\left({latex}\right)"


def _second(node: ast.expr) -> str:
    """The right side of a plus or minus, where a leading minus needs brackets: a - (-b)."""
    latex = _wrap(node, _PRODUCT)
    return rf"\left({latex}\right)" if latex.startswith("-") else latex


def _binary(left: ast.expr, op: ast.operator, right: ast.expr) -> tuple[str, int]:
    match op:
        case ast.Add():
            return f"{_wrap(left, _SUM)} + {_second(right)}", _SUM
        case ast.Sub():
            return f"{_wrap(left, _SUM)} - {_second(right)}", _SUM
        case ast.Div():
            return rf"\frac{{{_render(left)[0]}}}{{{_render(right)[0]}}}", _UNARY
        case ast.Pow():
            return f"{_wrap(left, _ATOM)}^{{{_render(right)[0]}}}", _POWER
        case ast.Mult():
            a, b = _wrap(left, _PRODUCT), _wrap(right, _UNARY)
            return f"{a}{_times(b)}{b}", _PRODUCT
    raise ValueError("not displayable")


def _times(right: str) -> str:
    """`2 x` needs no sign between its factors, but `20 \\cdot 36` does."""
    if right.startswith(r"\,\text"):
        return ""
    return r" \cdot " if right[0].isdigit() or right.startswith(r"\frac") else " "


def _call(name: str, args: list[ast.expr]) -> tuple[str, int]:
    shown = [_render(a)[0] if not isinstance(a, (ast.Tuple, ast.List)) else "" for a in args]
    if name == "sqrt":
        return rf"\sqrt{{{shown[0]}}}", _ATOM
    if name in ("cbrt", "root"):
        return rf"\sqrt[{shown[1] if name == 'root' else 3}]{{{shown[0]}}}", _ATOM
    if name in ("Abs", "abs", "norm"):
        return rf"\left|{shown[0]}\right|", _ATOM
    if name == "deg":
        return rf"{shown[0]}^{{\circ}}", _POWER
    if name == "factorial":
        return f"{_wrap(args[0], _ATOM)}!", _POWER
    if name in ("binomial", "nCr"):
        return rf"\binom{{{shown[0]}}}{{{shown[1]}}}", _ATOM
    if name == "transpose":
        return f"{_wrap(args[0], _ATOM)}^{{T}}", _POWER
    if name == "inv":
        return f"{_wrap(args[0], _ATOM)}^{{-1}}", _POWER
    if name in ("dot", "cross"):
        sign = r"\cdot" if name == "dot" else r"\times"
        return f"{_wrap(args[0], _UNARY)} {sign} {_wrap(args[1], _UNARY)}", _PRODUCT
    if name == "Matrix":
        return _matrix(args[0]), _ATOM
    if name == "Derivative":
        return _derivative(args), _PRODUCT
    if name in ("Integral", "Sum", "Product"):
        return _big_operator(name, args), _PRODUCT
    if name == "Bracket" and isinstance(args[1], ast.Tuple):
        _, low, high = (_render(e)[0] for e in args[1].elts)
        return rf"\left[{shown[0]}\right]_{{{low}}}^{{{high}}}", _ATOM
    if name == "Limit":
        return rf"\lim_{{{shown[1]} \to {shown[2]}}} {_wrap(args[0], _PRODUCT)}", _PRODUCT
    if name == "log" and len(args) == 2:
        return rf"\log_{{{shown[1]}}}\left({shown[0]}\right)", _ATOM
    if name in _INVERSE:
        return rf"\{_INVERSE[name]}^{{-1}}\left({shown[0]}\right)", _ATOM
    if name == "log10":
        return rf"\log_{{10}}\left({shown[0]}\right)", _ATOM
    command = f"\\{name}" if name in _PLAIN_FUNCTIONS else rf"\operatorname{{{name}}}"
    return rf"{command}\left({', '.join(shown)}\right)", _ATOM


def _derivative(args: list[ast.expr]) -> str:
    target = args[1]
    if isinstance(target, ast.Tuple):
        variable, order = (_render(e)[0] for e in target.elts)
    else:
        variable, order = _render(target)[0], _render(args[2])[0] if len(args) > 2 else "1"
    power = "" if order == "1" else f"^{{{order}}}"
    return rf"\frac{{d{power}}}{{d{variable}{power}}} \left({_render(args[0])[0]}\right)"


def _big_operator(name: str, args: list[ast.expr]) -> str:
    body, scope = _wrap(args[0], _PRODUCT), args[1]
    parts = [_render(e)[0] for e in scope.elts] if isinstance(scope, ast.Tuple) else [_render(scope)[0]]
    if name == "Integral":
        limits = f"_{{{parts[1]}}}^{{{parts[2]}}}" if len(parts) == 3 else ""
        return rf"\int{limits} {body} \, d{parts[0]}"
    symbol = r"\sum" if name == "Sum" else r"\prod"
    return rf"{symbol}_{{{parts[0]}={parts[1]}}}^{{{parts[2]}}} {body}"


def _matrix(rows: ast.expr) -> str:
    if not isinstance(rows, ast.List):
        raise ValueError("not displayable")
    lines = [
        " & ".join(_render(cell)[0] for cell in row.elts) if isinstance(row, ast.List) else _render(row)[0]
        for row in rows.elts
    ]
    return r"\begin{bmatrix}" + r" \\ ".join(lines) + r"\end{bmatrix}"


def unit_latex(tail: str) -> str:
    """`*u_kg*u_m/u_s**2` as `kg m/s^2`, on one line the way units are written after a number."""
    parts = re.findall(r"([*/])u_([A-Za-z]+)(?:\*\*(-?\d+))?", tail)
    written = [
        (sign, rf"\text{{{_UNIT_NAMES.get(name, name)}}}" + (f"^{{{power}}}" if power else ""))
        for sign, name, power in parts
    ]
    over = r"\,".join(text for sign, text in written if sign == "*")
    under = [text for sign, text in written if sign == "/"]
    if not under:
        return over
    return f"{over or 1}/" + (under[0] if len(under) == 1 else rf"({r'\,'.join(under)})")
