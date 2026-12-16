"""The two pictures that react to a choice on the whiteboard: a balance for equations, and a road for motion.

Both are worked out from the expressions on the board, so a picture can never disagree with the maths.
"""

import ast
from typing import Any

from app.engine.display import to_latex

BLANK = "BLANK"


def fill(text: str, piece: str) -> str:
    return text.replace(BLANK, f" {piece} ")


def scale(before: str, claim: str, pieces: list[str], symbol: str, value: float) -> dict[str, Any]:
    """A balance before the step, and after it for each choice."""
    return {
        "kind": "scale",
        "start": _balance(before, symbol, value),
        "after": [_balance(fill(claim, piece), symbol, value) for piece in pieces],
    }


def _balance(equation: str, symbol: str, value: float) -> dict[str, Any]:
    sides, weights = [], []
    for text in equation.split("="):
        parts = parts_of(text)
        weights.append(sum(sign * evaluate(part, {symbol: value}) for part, sign in parts))
        sides.append(
            [
                {"label": to_latex(ast.unparse(part)), "lifts": sign < 0, "unknown": mentions(part, symbol)}
                for part, sign in parts
            ]
        )
    difference, largest = weights[1] - weights[0], max(abs(weights[0]), abs(weights[1]), 1)
    tilt = 0.0 if abs(difference) < 1e-9 * largest else max(-1.0, min(1.0, 2 * difference / largest))
    return {"left": sides[0], "right": sides[1], "tilt": round(tilt, 3)}


def parts_of(text: str) -> list[tuple[ast.expr, int]]:
    """`5*x - 4` as its terms, each with its sign."""
    parts: list[tuple[ast.expr, int]] = []

    def split(part: ast.expr, sign: int) -> None:
        match part:
            case ast.BinOp(left=left, op=ast.Add() | ast.Sub() as op, right=right):
                split(left, sign)
                split(right, sign if isinstance(op, ast.Add) else -sign)
            case ast.UnaryOp(op=ast.USub(), operand=operand):
                split(operand, -sign)
            case _:
                parts.append((part, sign))

    split(ast.parse(text.strip(), mode="eval").body, 1)
    return parts


def mentions(node: ast.expr, symbol: str) -> bool:
    return any(isinstance(n, ast.Name) and n.id == symbol for n in ast.walk(node))


def is_linear(node: ast.expr, symbol: str) -> bool:
    one, two, three = (evaluate(node, {symbol: x}) for x in (1.0, 2.0, 3.0))
    return abs((three - two) - (two - one)) < 1e-9


def road(distance: str, pieces: list[str], right: int) -> dict[str, Any]:
    """How far the traveller gets with each choice. The flag stands where the right one stops."""
    reaches = [evaluate(ast.parse(fill(distance, piece).strip(), mode="eval").body, {}) for piece in pieces]
    return {
        "kind": "road",
        "goal": round(reaches[right], 2),
        "after": [{"reach": round(reach, 2)} for reach in reaches],
    }


def evaluate(node: ast.expr, values: dict[str, float]) -> float:
    """Plain arithmetic only. Anything else is a ValueError."""
    match node:
        case ast.Constant(value=bool()):
            raise ValueError("not a number")
        case ast.Constant(value=int() | float() as number):
            return float(number)
        case ast.Name(id=name) if name in values:
            return values[name]
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            return -evaluate(operand, values)
        case ast.BinOp(left=left, op=op, right=right):
            a, b = evaluate(left, values), evaluate(right, values)
            match op:
                case ast.Add():
                    return a + b
                case ast.Sub():
                    return a - b
                case ast.Mult():
                    return a * b
                case ast.Div():
                    return a / b
    raise ValueError("not simple arithmetic")
