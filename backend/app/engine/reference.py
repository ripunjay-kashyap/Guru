"""Works out the true values behind a problem.

The language model only translates the problem into equations. SymPy solves them here, so the values that a
student's working is judged against are computed, never taken from the model.
"""

from dataclasses import dataclass, field
from typing import Any

import sympy as sp
from sympy.functions.elementary.trigonometric import TrigonometricFunction

from app.engine.compare import DECIMAL, CheckTimeout, compare, number, settle
from app.engine.parser import ParseError, Parser

Assignment = dict[Any, Any]
Equation = tuple[Any, Any]

MAX_BRANCHES = 40
WINDOW = 4 * sp.pi


class UnsolvableReference(ValueError):
    """The translated problem cannot be solved, so it must not be used to judge anybody."""


@dataclass
class Reference:
    assignments: list[Assignment] = field(default_factory=list)
    condition: Any | None = None
    windowed: bool = False
    """True when there are infinitely many solutions and `assignments` only holds those in +-4 pi."""

    @property
    def solved(self) -> bool:
        return bool(self.assignments) or self.condition is not None


def build_reference(
    parser: Parser,
    equations: list[str],
    constraints: list[str],
    condition: str | None,
    quantities: set[str],
) -> Reference:
    if condition:
        return Reference(condition=sp.And(parser.condition(condition), *map(parser.condition, constraints)))
    if not equations:
        return Reference()
    system = [parser.equation(text) for text in equations]
    limits = [parser.condition(text) for text in constraints]
    unknowns = {parser.symbol(name) for name in quantities}
    return solve_system(system, unknowns, limits)


def solve_system(system: list[Equation], unknowns: set[Any], constraints: list[Any]) -> Reference:
    reference = Reference()
    branches: list[tuple[Assignment, list[Equation]]] = [({}, system)]
    while branches:
        known, pending = branches.pop()
        if len(branches) + len(reference.assignments) > MAX_BRANCHES:
            raise UnsolvableReference("the equations have too many separate solutions")
        step = _advance(known, pending, unknowns, constraints, reference)
        if step is None:
            continue
        if isinstance(step, dict):
            complete = _resolve(step)
            if _allowed(complete, constraints):
                _add_unique(reference.assignments, complete)
        else:
            branches.extend(step)
    if not reference.assignments:
        raise UnsolvableReference("no values satisfy the equations together with the domains and constraints")
    return reference


def _advance(
    known: Assignment,
    pending: list[Equation],
    unknowns: set[Any],
    constraints: list[Any],
    reference: Reference,
) -> Assignment | list[tuple[Assignment, list[Equation]]] | None:
    """One elimination: a finished assignment, new branches to explore, or None for a contradiction."""
    remaining: list[Equation] = []
    for pair in pending:
        left, right = (settle(side.subs(known), unknowns) for side in pair)
        if (left.free_symbols | right.free_symbols) & unknowns:
            remaining.append((left, right))
        elif compare(left, right, DECIMAL).verdict == "fail":
            return None
    if not remaining:
        return known

    def rest(skip: int) -> list[Equation]:
        return remaining[:skip] + remaining[skip + 1 :]

    # 1. `symbol = value` with nothing left to find on the other side.
    for i, (left, right) in enumerate(remaining):
        for symbol, value in ((left, right), (right, left)):
            if symbol in unknowns and not value.free_symbols & unknowns:
                return [({**known, symbol: value}, rest(i))]
    # 2. An equation in a single unknown.
    for i, (left, right) in enumerate(remaining):
        free = (left.free_symbols | right.free_symbols) & unknowns
        if len(free) == 1:
            symbol = free.pop()
            roots, windowed = solve_one(left, right, symbol, constraints)
            reference.windowed = reference.windowed or windowed
            return [({**known, symbol: root}, rest(i)) for root in roots]
    # 3. A definition in terms of other unknowns: eliminate it.
    for i, (left, right) in enumerate(remaining):
        for symbol, value in ((left, right), (right, left)):
            if symbol in unknowns and symbol not in value.free_symbols and len(remaining) > 1:
                return [({**known, symbol: value}, rest(i))]
    # 4. Genuinely simultaneous equations.
    names = sorted(set().union(*(a.free_symbols | b.free_symbols for a, b in remaining)) & unknowns, key=str)
    solutions = sp.solve([a - b for a, b in remaining], names, dict=True)
    return [({**known, **solution}, []) for solution in solutions if _is_real_enough(solution)]


def solve_one(left: Any, right: Any, symbol: Any, constraints: list[Any]) -> tuple[list[Any], bool]:
    """Roots of one equation in one unknown, and whether they are only a window onto infinitely many."""
    expr = left - right
    periodic = any(symbol in f.free_symbols for f in expr.atoms(TrigonometricFunction))
    if not periodic:
        try:
            roots = [r for r in sp.solve(expr, symbol) if _is_real_enough({symbol: r})]
            if roots or expr.is_polynomial(symbol):
                return roots, False
        except NotImplementedError:
            pass
        return _scan(expr, symbol, -60, 60), False

    domain = _domain(symbol, constraints)
    windowed = not (domain.inf.is_finite and domain.sup.is_finite)
    if windowed:
        domain = domain.intersect(sp.Interval(-WINDOW, WINDOW))
    try:
        found = sp.solveset(expr, symbol, domain)
        if isinstance(found, sp.FiniteSet):
            return list(found), windowed
    except (NotImplementedError, ValueError, TypeError):
        pass
    low, high = number(domain.inf), number(domain.sup)
    if low is None or high is None:
        raise UnsolvableReference("the domain of the unknown is not clear")
    return _scan(expr, symbol, low.real, high.real), windowed


def _domain(symbol: Any, constraints: list[Any]) -> Any:
    domain = sp.Interval(0, sp.oo) if symbol.is_nonnegative else sp.S.Reals
    for constraint in constraints:
        if constraint.free_symbols == {symbol}:
            domain = domain.intersect(constraint.as_set())
    return domain


def _scan(expr: Any, symbol: Any, low: float, high: float) -> list[Any]:
    """Finds sign changes on a grid and refines them, for equations with no closed-form solution."""
    if symbol.is_nonnegative:
        low = max(low, 0.0)
    roots: list[Any] = []
    previous: tuple[float, float] | None = None
    steps = 1200
    function = sp.lambdify(symbol, expr, "mpmath")
    for i in range(steps + 1):
        x = low + (high - low) * i / steps
        try:
            value = complex(function(x))
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            previous = None
            continue
        if abs(value.imag) > 1e-12:
            previous = None
            continue
        y = value.real
        if abs(y) < 1e-13:
            roots.append(sp.Float(x, 20))
            previous = None
            continue
        if previous and previous[1] * y < 0 and abs(y) < 1e6:
            try:
                root = sp.nsolve(expr, symbol, (previous[0], x), solver="bisect", tol=1e-18, prec=25)
                roots.append(root)
            except (ValueError, ZeroDivisionError):
                pass
        previous = (x, y)
    return roots


def _is_real_enough(solution: Assignment) -> bool:
    for symbol, value in solution.items():
        if symbol.is_real and not value.free_symbols:
            numeric = number(value)
            if numeric is None or abs(numeric.imag) > 1e-9 * max(1.0, abs(numeric)):
                return False
            if symbol.is_positive and numeric.real <= 0:
                return False
            if symbol.is_nonnegative and numeric.real < 0:
                return False
    return True


def _resolve(assignment: Assignment) -> Assignment:
    """Substitutes until no value refers to another solved symbol."""
    for _ in range(len(assignment)):
        resolved = {s: v.subs(assignment) if v.free_symbols & assignment.keys() else v for s, v in assignment.items()}
        if resolved == assignment:
            break
        assignment = resolved
    return assignment


def _allowed(assignment: Assignment, constraints: list[Any]) -> bool:
    if not _is_real_enough(assignment):
        return False
    for constraint in constraints:
        try:
            if constraint.subs(assignment) is sp.false:
                return False
        except TypeError:
            return False
    return True


def _add_unique(assignments: list[Assignment], new: Assignment) -> None:
    for existing in assignments:
        if existing.keys() == new.keys() and all(same_value(existing[k], new[k]) for k in new):
            return
    assignments.append(new)


def same_value(left: Any, right: Any, rel: float = 1e-9) -> bool:
    try:
        return compare(left, right, rel).verdict == "pass"
    except (CheckTimeout, ParseError):
        return False
