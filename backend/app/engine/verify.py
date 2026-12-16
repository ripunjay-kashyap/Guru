"""Judges each line of a student's working against values SymPy derived from the problem.

Two rules do most of the work:

* Every true solution of the problem must satisfy every correct line. A line that one of them breaks is wrong,
  and the first such line is where the student slipped.
* A final answer must be exactly the set of true solutions: nothing missing, nothing extra.
"""

import ast
import logging
import math
import re
import time
from contextlib import suppress
from functools import cached_property
from typing import Any

import sympy as sp

from app.engine.compare import (
    DECIMAL,
    EXACT,
    MEASURED,
    ROUNDED,
    CheckTimeout,
    Outcome,
    compare,
    number,
    show,
    time_limit,
)
from app.engine.display import to_latex, unit_latex
from app.engine.parser import ParseError, Parser
from app.engine.reference import (
    Assignment,
    Equation,
    Reference,
    UnsolvableReference,
    build_reference,
    same_value,
    solve_system,
)
from app.engine.units import UNITS, WITHOUT_MASS, WITHOUT_TIME, System, sizes, systems_for

CHECK_SECONDS = 6.0
OTHER_UNITS_SECONDS = 8.0
OTHER_READINGS_SECONDS = 12.0
MAX_SYSTEMS = 8
REFERENCE_SECONDS = 14.0

Check = dict[str, Any]

log = logging.getLogger("guru.engine")


def verify(payload: dict[str, Any]) -> dict[str, Any]:
    """Entry point used by the worker process. Input and output are plain JSON-compatible data."""
    domains = {s["name"]: s.get("domain", "real") for s in payload["symbols"]}
    quantities = {s["name"] for s in payload["symbols"] if s.get("role") != "parameter"}
    parser = Parser(domains)
    reference, status, reason = Reference(), "none", None
    source = {**payload["reference"], "units": payload.get("units") or []}
    # A helper such as `R = u**2*sin(2*theta)/g` has a value even if nobody listed R.
    helpers = {text.partition("=")[0].strip() for text in source.get("equations") or []}
    quantities |= {name for name in helpers if re.fullmatch(r"[A-Za-z]\w*", name) and name not in domains}
    try:
        if clashes := sorted(set(domains) & set(UNITS)):
            raise ParseError(f"{', '.join(clashes)} is a unit and cannot be used as a symbol")
        with time_limit(REFERENCE_SECONDS):
            reference = build_reference(
                parser,
                source.get("equations") or [],
                source.get("constraints") or [],
                source.get("condition") or None,
                quantities,
            )
        _drop_idle_solutions(parser, reference, payload.get("asked") or [], quantities)
        status = "solved" if reference.solved else "none"
    except (ParseError, UnsolvableReference) as exc:
        status, reason = "failed", str(exc)
    except CheckTimeout:
        status, reason = "failed", "solving the problem took too long"
    except Exception as exc:  # a SymPy internal error must degrade to "could not verify", never to a verdict
        status, reason = "failed", f"could not solve the problem ({type(exc).__name__})"

    expected = payload.get("expected") or []
    judge = _Judge(parser, reference, quantities, source, expected)
    matches = judge.expected_matches(expected)
    if matches is False:
        # `atan(4)*180/pi` is a number of degrees that lost its unit, not a wrong angle.
        degrees = [{**item, "values": [f"({value})*u_deg" for value in item["values"]]} for item in expected]
        if judge.expected_matches(degrees):
            expected = judge.expected = degrees
            matches = True
        elif judge.drop_negative_root():
            matches = True
    in_degrees = {
        check["symbol"]
        for step in payload["steps"]
        for check in step["checks"]
        if check["kind"] == "answer" and check.get("values") and all("u_deg" in value for value in check["values"])
    }
    if matches:
        # The answer is shown the way the student gives it: 76 degrees, not 1.33.
        expected = judge.expected = [
            {**item, "values": [f"({value})*180/pi*u_deg" for value in item["values"]]}
            if item["symbol"] in in_degrees and not any("u_" in value for value in item["values"])
            else item
            for item in expected
        ]
    steps = judge.steps(payload["steps"])
    errors = [s["index"] for s in steps if s["verdict"] == "fail"]
    return {
        "reference": {
            "status": status,
            "reason": reason,
            "answers": _answers(
                parser,
                reference,
                payload.get("asked") or [],
                expected,
                " + C" if any(_is_indefinite(text) for text in source.get("equations") or []) else "",
            ),
            "condition": sp.latex(reference.condition) if reference.condition is not None else None,
            "expected_matches": matches,
            "other_sign": judge.given_with_other_sign() if matches is False else None,
        },
        "steps": steps,
        "first_error": errors[0] if errors else None,
        "answer_reached": any(
            check["kind"] == "answer" and check["verdict"] == "pass" for step in steps for check in step["checks"]
        ),
    }


def _drop_idle_solutions(parser: Parser, reference: Reference, asked: list[str], quantities: set[str]) -> None:
    """A ball thrown at u = 0 has any angle you like. Such a solution answers nothing, and would leave every true line
    about the angle undecided, so it goes if another solution does settle what is asked."""
    with suppress(ParseError):
        symbols = [parser.symbol(name) for name in asked]

        def settles(assignment: Assignment) -> bool:
            values = [assignment.get(symbol) for symbol in symbols]
            return all(v is not None and not {str(s) for s in v.free_symbols} & quantities for v in values)

        if symbols and (settled := [a for a in reference.assignments if settles(a)]):
            reference.assignments = settled


# Letters that school physics only uses for things without a unit: friction, refractive index, efficiency, angles.
_PURE_NUMBERS = re.compile(r"(mu|n|eta|epsilon_r|theta|phi)(_?\w+)?")


def _lacks_unit(equation: str) -> bool:
    """`s = 50` may be 50 m or 50 km as far as another unit system can tell, so it cannot be rescaled."""
    name, _, value = equation.partition("=")
    try:
        return float(value) != 0 and not _PURE_NUMBERS.fullmatch(name.strip())
    except ValueError:
        return False


def _negate(name: str, text: str) -> str:
    return re.sub(rf"\b{name}\b", f"(-{name})", text)


class _Judge:
    def __init__(
        self,
        parser: Parser,
        reference: Reference,
        quantities: set[str],
        source: dict[str, Any],
        expected: list[dict[str, Any]],
    ) -> None:
        self.parser = parser
        self.reference = reference
        self.quantities = quantities
        self.source = source
        self.equations: list[str] = source.get("equations") or []
        self.constraints: list[str] = source.get("constraints") or []
        self.expected = expected
        self._stated_units = [f"u_{name}" for name in source.get("units") or []]
        """What the problem is written in, which a model that tidied 30 cm into 0.3 m would otherwise hide."""
        self.precision = MEASURED if any(re.search(r"\d\.\d", text) for text in self.equations) else EXACT
        """With a measured constant in the problem, 273 K and 273.15 K have to be equally good."""
        self.dummies = self._dummies()
        """Letters that only live inside an integral or sum with limits, such as the x in `T = Integral(x, (x, 0, 1))`."""
        self.worlds: list[Assignment] = []
        """What the student would believe the values are, after their first wrong line."""

    def steps(self, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
        results = []
        failed = False
        for step in steps:
            checks = [self._run(check) for check in step["checks"]]
            if any(c["verdict"] == "fail" for c in checks):
                checks = self._read_kindly(step["checks"], checks, last=step is steps[-1])
            verdicts = {c["verdict"] for c in checks}
            verdict = "fail" if "fail" in verdicts else "pass" if verdicts == {"pass"} else "unknown"
            follows = failed and verdict == "fail" and self._follows(step["checks"])
            other_sign = None
            if verdict == "fail" and not failed:
                failed = True
                other_sign = self._other_sign(step["checks"])
                self._enter_student_world(step["checks"], checks)
            results.append(
                {
                    "index": step["index"],
                    "verdict": verdict,
                    "carried": follows,
                    "checks": checks,
                    "other_sign": other_sign,
                }
            )
        self._allow_other_convention(results)
        return results

    # ---- sign conventions ------------------------------------------------------------------------------------

    def _other_sign(self, checks: list[Check]) -> str | None:
        """The quantity whose sign the student counts the other way round, if that alone makes the line true."""
        if any(check["kind"] != "equation" for check in checks):
            return None
        words: set[str] = {w for c in checks for w in re.findall(r"[A-Za-z]\w*", f"{c['lhs']} {c['rhs']}")}
        for name in sorted(words & self.quantities):
            turned = [{**c, "lhs": _negate(name, c["lhs"]), "rhs": _negate(name, c["rhs"])} for c in checks]
            if all(self._run(check)["verdict"] == "pass" for check in turned):
                return name
        return None

    @staticmethod
    def _allow_other_convention(results: list[dict[str, Any]]) -> None:
        """`1/v - 1/u = 1/f` with u = -30 or `1/v + 1/u = 1/f` with u = 30 is a choice, if all that follows is right."""
        at = next((i for i, r in enumerate(results) if r["verdict"] == "fail"), None)
        if at is None or not results[at]["other_sign"]:
            return
        after = results[at + 1 :]
        answered = any(c["kind"] == "answer" and c["verdict"] == "pass" for r in after for c in r["checks"])
        if answered and all(r["verdict"] == "pass" for r in after):
            results[at]["verdict"] = "pass"
            for check in results[at]["checks"]:
                check.update(verdict="pass", code="equal", public={}, private={})

    def given_with_other_sign(self) -> str | None:
        """The given whose sign has to change for the equations to lead to the expected answer."""
        with suppress(CheckTimeout, ParseError, UnsolvableReference), time_limit(OTHER_READINGS_SECONDS):
            for i, text in enumerate(self.equations):
                name, _, value = (part.strip() for part in text.partition("="))
                if name not in self.quantities or not self.parser.expr(value).is_number:
                    continue
                turned = [*self.equations[:i], f"{name} = -({value})", *self.equations[i + 1 :]]
                parser = Parser({**self.parser.domains, name: "real"})
                with suppress(UnsolvableReference):
                    reference = build_reference(parser, turned, self.constraints, None, self.quantities)
                    judge = _Judge(parser, reference, self.quantities, {**self.source, "equations": turned}, [])
                    if judge.expected_matches(self.expected):
                        return name
        return None

    def expected_matches(self, expected: list[dict[str, Any]]) -> bool | None:
        """Does the model's own answer agree with SymPy's? A mismatch means the translation is suspect."""
        if not self.reference.assignments or not expected:
            return None
        verdicts = [self._run({"kind": "answer", "approx": True, **item})["verdict"] for item in expected]
        return None if "unknown" in verdicts and "fail" not in verdicts else "fail" not in verdicts

    def _read_kindly(self, checks: list[Check], results: list[dict[str, Any]], last: bool) -> list[dict[str, Any]]:
        """Looks for a fair reading that makes a failing line true, before anyone is told that it is wrong."""
        if time.monotonic() > self._patience:
            return results
        try:
            return self._as_cases(checks, results) or self._in_other_units(checks, last) or results
        except Exception:  # a second reading is extra, so a problem in it must not cost the first one
            log.exception("could not try other readings of a line")
            return results

    @cached_property
    def _patience(self) -> float:
        return time.monotonic() + OTHER_READINGS_SECONDS

    def _as_cases(self, checks: list[Check], results: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
        """`x = 1 ± 2` may arrive as two checks. Neither holds for every solution, but the line says "one or the other"."""
        wrong = [c for c, r in zip(checks, results, strict=True) if r["verdict"] == "fail"]
        if len(wrong) < 2:
            return None
        if all(c["kind"] == "answer" and c["symbol"] == wrong[0]["symbol"] for c in wrong):
            whole = {**wrong[0], "values": [value for c in wrong for value in c["values"]]}
            return [self._run(whole)]
        if any(r["verdict"] == "fail" and r["code"] != "lost_solution" for r in results):
            return None
        with time_limit(CHECK_SECONDS):
            for assignment in self.reference.assignments:
                if not any(self._equation(check, [assignment]).verdict == "pass" for check in wrong):
                    return None
        return [self._run({**check, "any_case": True}) for check in checks]

    # ---- units -----------------------------------------------------------------------------------------------

    def _in_other_units(self, checks: list[Check], last: bool) -> list[dict[str, Any]] | None:
        """The same checks in one consistent unit system that makes all of them true, if there is such a system."""
        for system, judge in self._other_judges.items():
            if not all(self._meant_in(system, judge, check, last) for check in checks):
                continue
            results = [judge._run(check) for check in checks]
            if all(r["verdict"] == "pass" for r in results):
                return results
        degrees = [self._as_degrees(check) for check in checks]
        if degrees != checks:
            results = [self._run(check) for check in degrees]
            if all(r["verdict"] == "pass" for r in results):
                return results
        return None

    @cached_property
    def _other_judges(self) -> dict[System, "_Judge"]:
        written = " ".join(
            [*self._stated_units, *self.equations, *(v for item in self.expected for v in item["values"])]
        )
        judges: dict[System, _Judge] = {}
        if self.reference.assignments and not any(_lacks_unit(equation) for equation in self.equations):
            with suppress(CheckTimeout), time_limit(OTHER_UNITS_SECONDS):
                possible = systems_for(set(re.findall(r"\bu_([A-Za-z]+)", written)))
                for system in [s for s in possible if self._states_givens(s)][:MAX_SYSTEMS]:
                    judges[system] = self._solved_in(system)
        return judges

    def _states_givens(self, system: System) -> bool:
        """Whether every given comes out in SI or in a unit that the problem uses.

        Metres and hours are consistent, but 72 km/h as 72000 m/h is a conversion that was left half done.
        """
        plain, there = Parser(units=dict.fromkeys(UNITS, sp.S.One)), Parser(units=sizes(system))
        givens = [text.partition("=")[2] for text in self.equations]
        words = {word for text in [*self._stated_units, *givens] for word in re.findall(r"\bu_\w+", text)}
        known = {1.0, *(float(UNITS[word]) for word in words if word in UNITS)}
        scales = set()
        for text in givens:
            with suppress(ParseError):
                in_si, as_stated, rescaled = (p.expr(text) for p in (Parser(), plain, there))
                if in_si.is_number and in_si != 0:
                    known.add(float(in_si / as_stated))
                    scales.add(float(in_si / rescaled))
        return all(any(math.isclose(scale, unit) for unit in known) for scale in scales)

    @cached_property
    def _probes(self) -> list["_Judge"]:
        with suppress(CheckTimeout), time_limit(OTHER_UNITS_SECONDS):
            return [self._solved_in(WITHOUT_MASS), self._solved_in(WITHOUT_TIME)]
        return []

    def _solved_in(self, system: System) -> "_Judge":
        parser = Parser(self.parser.domains, sizes(system))
        reference = Reference()
        with suppress(ParseError, UnsolvableReference):
            reference = build_reference(parser, self.equations, self.constraints, None, self.quantities)
        judge = _Judge(parser, reference, self.quantities, self.source, self.expected)
        judge.drop_negative_root()
        return judge

    def _meant_in(self, system: System, judge: "_Judge", check: Check, last: bool) -> bool:
        """Whether someone writing this line could have meant it in that system.

        Speeds in km/h and distances in cm are used as they are. But `F = 200*9.8` for 200 g is a forgotten
        conversion, even though it happens to be true in g m/s^2, and the final answer has to be in the unit asked for.
        """
        stated = check.get("symbol") or (check.get("lhs") or "").strip()
        for item in self.expected:
            if item["symbol"] == stated and (last or check["kind"] == "answer"):
                scale, unit = _unit(judge.parser, item["values"])
                if not unit or scale != 1:
                    return False
        if not system.mechanical:
            return True
        text = " ".join([check.get("symbol") or "", check.get("lhs") or "", check.get("rhs") or ""])
        names = set(re.findall(r"[A-Za-z]\w*", text)) & self.quantities
        return any(all(self._unchanged(name, probe) for name in names) for probe in self._probes)

    def _unchanged(self, name: str, probe: "_Judge") -> bool:
        symbol = self.parser.symbol(name)
        mine, theirs = ([a.get(symbol) for a in judge.reference.assignments] for judge in (self, probe))
        return len(mine) == len(theirs) and all(
            a is not None and b is not None and same_value(a, b) for a, b in zip(mine, theirs, strict=True)
        )

    def _as_degrees(self, check: Check) -> Check:
        """`theta = 76` when the question wants degrees."""
        wanted = any(
            item["symbol"] == check.get("symbol") and all("u_deg" in value for value in item["values"])
            for item in self.expected
        )
        if not wanted or any("deg" in value for value in check.get("values") or []):
            return check
        return {**check, "values": [f"({value})*u_deg" for value in check["values"]]}

    def drop_negative_root(self) -> bool:
        """`v**2 = 600` also has v = -24.5. When the question is about a speed, only the positive root is meant."""
        if len(self.expected) != 1 or not all("u_" in value for value in self.expected[0]["values"]):
            return False
        with suppress(ParseError):
            symbol = self.parser.symbol(self.expected[0]["symbol"])
            wanted = [self.parser.expr(value) for value in self.expected[0]["values"]]
            found = [(a, a[symbol]) for a in self.reference.assignments if symbol in a]
            if len(found) < len(self.reference.assignments) or not all(x.is_real for _, x in found):
                return False
            kept = [a for a, x in found if any(compare(x, w, ROUNDED).verdict == "pass" for w in wanted)]
            dropped = [x for a, x in found if a not in kept]
            if kept and dropped and all(x < 0 for x in dropped) and all(a[symbol] > 0 for a in kept):
                self.reference.assignments = kept
                return True
        return False

    def _dummies(self) -> set[Any]:
        sides: list[Any] = []
        with suppress(ParseError):  # a reference that does not parse has already been reported
            sides = [side for text in self.equations for side in self.parser.equation(text)]
        free = {s for side in sides for s in side.free_symbols}
        return {s for side in sides for s in side.atoms(sp.Symbol)} - free

    # ---- a single check -------------------------------------------------------------------------------------

    def _run(self, check: Check) -> dict[str, Any]:
        try:
            with time_limit(CHECK_SECONDS):
                outcome = self._judge(check)
                if outcome.verdict == "fail" and (strangers := self._strangers(check)):
                    outcome = Outcome("unknown", "undetermined", private={"symbols": strangers})
        except ParseError as exc:
            outcome = Outcome("unknown", "unparsed", private={"reason": str(exc)})
        except CheckTimeout:
            outcome = Outcome("unknown", "timeout")
        except Exception as exc:  # SymPy internals: report "could not check", never guess
            outcome = Outcome("unknown", "unsupported", private={"reason": type(exc).__name__})
        return {
            "kind": check["kind"],
            "verdict": outcome.verdict,
            "code": outcome.code,
            "method": outcome.method,
            "read_as": _read_as(check),
            "public": outcome.public,
            "private": outcome.private,
        }

    def _strangers(self, check: Check) -> list[str]:
        """Letters that the problem says nothing about, so their being free proves nothing against the student."""
        if not self.equations:
            return []
        texts = [check.get("lhs"), check.get("rhs"), *(check.get("values") or [])]
        free = {s for text in texts if text for s in self.parser.expr(text).free_symbols}
        used = {str(s) for s in free if not s.is_integer}  # the n of a general solution is nobody's unknown
        values = [value for item in self.expected for value in item["values"]]
        known = set(re.findall(r"[A-Za-z]\w*", " ".join([*self.equations, *self.constraints, *values])))
        if any(_is_indefinite(text) for text in self.equations):
            known.add("C")
        return sorted(used - known - self.quantities)

    def _judge(self, check: Check) -> Outcome:
        match check["kind"]:
            case "identity":
                return self._identity(check)
            case "equation":
                return self._equation(check, self.reference.assignments)
            case "answer":
                return self._answer(check)
            case "condition":
                return self._condition(check)
        raise ParseError(f"unknown check kind {check['kind']}")

    def _sides(self, check: Check) -> Equation:
        return self.parser.expr(check["lhs"]), self.parser.expr(check["rhs"])

    def _identity(self, check: Check) -> Outcome:
        left, right = self._sides(check)
        outcome = compare(left, right, _tolerance(check))
        names = {str(s) for s in left.free_symbols | right.free_symbols}
        if outcome.verdict == "fail" and names & self.quantities and self.reference.assignments:
            # An equation that was mislabelled as an identity still holds for the true values.
            as_equation = self._equation(check, self.reference.assignments)
            if as_equation.verdict == "pass":
                return as_equation
        if outcome.verdict == "fail" and not names:
            outcome.code = "arithmetic"
        return outcome

    def _equation(self, check: Check, assignments: list[Assignment]) -> Outcome:
        if not assignments:
            return Outcome("unknown", "no_reference")
        left, right = self._sides(check)
        free = left.free_symbols | right.free_symbols
        if free & self.dummies and {str(s) for s in free} & self.quantities:
            # The limits were lost in translation: no value of x can tell whether `T = x^3` was meant well.
            return Outcome("unknown", "undetermined", private={"dummies": sorted(map(str, free & self.dummies))})
        outcomes = []
        for assignment in assignments:
            a, b = left.subs(assignment), right.subs(assignment)
            loose = {str(s) for s in a.free_symbols | b.free_symbols} & self.quantities
            if loose:
                return Outcome("unknown", "undetermined", private={"symbols": sorted(loose)})
            outcomes.append(compare(a, b, max(_tolerance(check), self.precision)))
        passes = [o for o in outcomes if o.verdict == "pass"]
        fails = [o for o in outcomes if o.verdict == "fail"]
        if not fails and len(passes) == len(outcomes):
            return passes[0]
        if check.get("any_case") and passes:
            return passes[0]
        if not fails:
            return Outcome("unknown", "undefined")
        failure = fails[0]
        if passes:
            failure.code = "lost_solution"
        elif failure.code in ("not_equal", "arithmetic"):
            failure.code = "breaks_solution"
        return failure

    def _answer(self, check: Check) -> Outcome:
        if self.reference.condition is not None and check.get("condition"):
            return self._condition(check)
        if not self.reference.assignments:
            return Outcome("unknown", "no_reference")
        symbol = self.parser.symbol(check["symbol"])
        truths = _distinct([a[symbol] for a in self.reference.assignments if symbol in a])
        if not truths:
            return Outcome("unknown", "undetermined", private={"symbols": [check["symbol"]]})
        claimed = [self.parser.expr(text) for text in check.get("values") or []]
        if self.reference.windowed:
            claimed = _expand(claimed)
        if not claimed:
            return Outcome("unknown", "undefined")
        if stray := {s for value in claimed for s in value.free_symbols} & self.dummies:
            return Outcome("unknown", "undetermined", private={"dummies": sorted(map(str, stray))})
        rel = max(_tolerance(check), self.precision)
        outcomes = [[compare(truth, value, rel) for truth in truths] for value in claimed]
        methods = {o.method for row in outcomes for o in row if o.verdict == "pass"}
        extra = [v for v, row in zip(claimed, outcomes, strict=True) if all(o.verdict == "fail" for o in row)]
        missing = [
            t for i, t in enumerate(truths) if all(outcomes[j][i].verdict == "fail" for j in range(len(claimed)))
        ]
        if any(o.verdict == "unknown" for row in outcomes for o in row) and (extra or missing):
            return Outcome("unknown", "undefined")
        private = {"true": [sp.latex(t) for t in truths[:6]]}
        if not extra and not missing:
            return Outcome("pass", "answer", "symbolic" if methods == {"symbolic"} else "numeric", private=private)
        if len(extra) == len(claimed):
            evidence = outcomes[0][0] if len(claimed) == len(truths) == 1 else Outcome("fail", "wrong_answer")
            return Outcome("fail", "wrong_answer", "numeric", evidence.public, {**evidence.private, **private})
        return Outcome("fail", "extra_solution" if extra else "missing_solution", "numeric", private=private)

    def _condition(self, check: Check) -> Outcome:
        truth = self.reference.condition
        claimed = self.parser.condition(check["condition"])
        if truth is None:
            if not self.reference.assignments:
                return Outcome("unknown", "no_reference")
            results = [claimed.subs(a) for a in self.reference.assignments]
            if any(r not in (sp.true, sp.false) for r in results):
                return Outcome("unknown", "undetermined")
            if all(r is sp.true for r in results):
                return Outcome("pass", "equal", "symbolic")
            return Outcome("fail", "breaks_solution", "symbolic")
        names = truth.free_symbols | claimed.free_symbols
        if len(names) != 1:
            return Outcome("unknown", "undefined")
        symbol = names.pop()
        final = check["kind"] == "answer"
        for x in _grid(symbol, truth, claimed):
            inside, accepted = _holds(truth, symbol, x), _holds(claimed, symbol, x)
            if inside is None or accepted is None:
                continue
            if inside and not accepted:
                return Outcome("fail", "excludes_solutions", "numeric", private={"point": str(x)})
            if final and accepted and not inside:
                return Outcome("fail", "admits_wrong_values", "numeric", private={"point": str(x)})
        return Outcome("pass", "same_region", "numeric")

    # ---- error carried forward -------------------------------------------------------------------------------

    def _enter_student_world(self, checks: list[Check], results: list[dict[str, Any]]) -> None:
        """Re-solves the problem as if the first wrong line were true, to see what correctly follows from it."""
        wrong = next(c for c, r in zip(checks, results, strict=True) if r["verdict"] == "fail")
        if wrong["kind"] not in ("equation", "answer"):
            return
        try:
            with time_limit(CHECK_SECONDS):
                self.worlds = self._solve_with(wrong)
        except Exception:  # only a courtesy annotation depends on this, so any failure means "don't claim it"
            self.worlds = []

    def _solve_with(self, wrong: Check) -> list[Assignment]:
        if wrong["kind"] == "answer":
            symbol = self.parser.symbol(wrong["symbol"])
            claims: list[Equation] = [(symbol, self.parser.expr(v)) for v in wrong["values"]]
        else:
            claims = [self._sides(wrong)]
        limits = [self.parser.condition(text) for text in self.constraints]
        system = [self.parser.equation(text) for text in self.equations]
        worlds: list[Assignment] = []
        for left, right in claims:
            names = {s for s in left.free_symbols | right.free_symbols if str(s) in self.quantities}
            unknowns = {s for pair in system for side in pair for s in side.free_symbols if str(s) in self.quantities}
            if left in unknowns:
                # Drop one equation that says something else about this symbol, and keep the rest of the physics.
                related = [pair for pair in system if left in pair] + [
                    pair for pair in system if left not in pair and left in pair[0].free_symbols | pair[1].free_symbols
                ]
                options = [[pair for pair in system if pair is not dropped] for dropped in related]
            elif len(names) == 1:
                # The line on its own already says what the student takes this one quantity to be.
                options, unknowns = [[]], names
            else:
                return []
            worlds.extend(_first_solvable((left, right), options, names | unknowns, limits))
        return worlds

    def _follows(self, checks: list[Check]) -> bool:
        if not self.worlds:
            return False
        original, self.reference = self.reference, Reference(self.worlds, windowed=self.reference.windowed)
        try:
            return all(self._run(check)["verdict"] == "pass" for check in checks)
        finally:
            self.reference = original


def _first_solvable(
    claim: Equation, options: list[list[Equation]], unknowns: set[Any], limits: list[Any]
) -> list[Assignment]:
    for kept in options:
        try:
            return solve_system([claim, *kept], unknowns, limits).assignments
        except UnsolvableReference:
            continue
    return []


def _tolerance(check: Check) -> float:
    if check.get("approx"):
        return ROUNDED
    text = " ".join([check.get("lhs") or "", check.get("rhs") or "", *(check.get("values") or [])])
    return DECIMAL if re.search(r"\d\.\d", text) else EXACT


def _distinct(values: list[Any]) -> list[Any]:
    unique: list[Any] = []
    for value in values:
        if not any(same_value(value, seen) for seen in unique):
            unique.append(value)
    return unique


def _expand(values: list[Any]) -> list[Any]:
    """Turns a general solution such as `n*pi + pi/6` into its members inside the reference window."""
    window = 4 * float(sp.pi) + 1e-9
    expanded: list[Any] = []
    for value in values:
        integers = [s for s in value.free_symbols if s.is_integer]
        if len(integers) != 1:
            expanded.append(value)
            continue
        for n in range(-30, 31):
            member = value.subs(integers[0], n)
            numeric = number(member)
            if numeric is not None and abs(numeric) <= window:
                expanded.append(member)
    return _distinct(expanded)


def _grid(symbol: Any, *conditions: Any) -> list[Any]:
    points = {sp.Rational(n, 4) for n in range(-80, 81)} | {sp.Integer(n) for n in (-1000, -100, 100, 1000)}
    nudge = sp.Rational(1, 1000)
    for condition in conditions:
        for relation in condition.atoms(sp.core.relational.Relational):
            try:
                boundaries = sp.solve(relation.lhs - relation.rhs, symbol)
            except NotImplementedError:
                continue
            for boundary in boundaries:
                if number(boundary) is not None and boundary.is_real:
                    points |= {boundary, boundary - nudge, boundary + nudge}
    if symbol.is_integer:
        points = {p for p in points if p.is_integer}
    if symbol.is_nonnegative:
        points = {p for p in points if p >= 0}
    return sorted(points, key=float)


def _holds(condition: Any, symbol: Any, x: Any) -> bool | None:
    try:
        value = condition.subs(symbol, x)
    except (TypeError, ValueError):
        return None
    if value is sp.true or value is sp.false:
        return bool(value)
    return None


def _answers(
    parser: Parser, reference: Reference, asked: list[str], expected: list[dict[str, Any]], constant: str
) -> list[dict[str, Any]]:
    answers = []
    suggested = {item["symbol"]: item["values"] for item in expected}
    for name in asked:
        try:
            symbol = parser.symbol(name)
        except ParseError:
            continue
        values = _distinct([a[symbol] for a in reference.assignments if symbol in a])
        if not values:
            continue
        numeric = [number(v) for v in values]
        scale, unit = _unit(parser, suggested.get(name, []))
        if unit and scale != 1:
            values = [v / scale for v in values]
            # Guard both spellings: "5 km" gives the answer away as surely as "5000 m".
            numeric += [number(v) for v in values]
        answers.append(
            {
                "symbol": name,
                "name": to_latex(name),
                "latex": _general_form(suggested.get(name, []))
                if reference.windowed
                else [_tidy(v, decimals=unit != "") + constant for v in values],
                "unit": unit,
                "numeric": [show(v) if v is not None else None for v in numeric],
                "windowed": reference.windowed,
                "forms": _forms(parser, values, suggested.get(name, [])),
            }
        )
    return answers


_UNIT_TAIL = re.compile(r"(?:[*/]u_\w+(?:\*\*-?\d+)?)+$")


def _unit(parser: Parser, suggested: list[str]) -> tuple[Any, str]:
    """The unit the answer is wanted in (`-4*u_m/u_s**2` gives 1 and `m/s^2`), with its size in SI."""
    tails = {match[0] if (match := _UNIT_TAIL.search(value.replace(" ", ""))) else "" for value in suggested}
    tail = tails.pop() if len(tails) == 1 else ""
    if not tail:
        return 1, ""
    with suppress(ParseError):
        return parser.expr(f"1{tail}"), unit_latex(tail)
    return 1, ""


def _is_indefinite(equation: str) -> bool:
    """`Integral(f, x)` has no limits, so its answer is only complete with a constant."""
    with suppress(SyntaxError):
        for node in ast.walk(ast.parse(equation.replace("^", "**").replace("=", ","), mode="eval")):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Integral":
                return len(node.args) == 2 and isinstance(node.args[1], ast.Name)
    return False


def _general_form(suggested: list[str]) -> list[str]:
    """Infinitely many solutions are shown as `n pi + pi/4`, which `expected_matches` has already confirmed."""
    with suppress(ValueError, SyntaxError):
        return [to_latex(value) for value in suggested]
    return []


def _forms(parser: Parser, values: list[Any], suggested: list[str]) -> list[str]:
    """Other ways the same answer may be written, so that it can be recognised before it is unlocked."""
    forms: set[str] = set()
    for value in [*values, *suggested]:
        with suppress(Exception), time_limit(3):  # extra spellings are a bonus
            expr = parser.expr(value) if isinstance(value, str) else value.doit()
            forms |= {str(sp.latex(expr)), str(sp.latex(sp.expand(expr))), str(sp.latex(sp.simplify(expr)))}
    return sorted(forms)


def _tidy(value: Any, *, decimals: bool = False) -> str:
    """Finished form of a value: integrals evaluated, unwieldy exact numbers shown as decimals."""
    with suppress(Exception), time_limit(3):  # cosmetic only, so keep whatever we have
        value = sp.simplify(value.doit())
    latex = str(sp.latex(value))
    numeric = number(value)
    if numeric is not None and decimals and value.atoms(sp.Function):
        return show(numeric)
    if numeric is not None and (len(latex) > 40 or (value.is_Rational and value.q > (1 if decimals else 1000))):
        return show(numeric)
    return latex


def _read_as(check: Check) -> str | None:
    """LaTeX of what the engine read, quoted exactly so that it never shows a computed result."""
    try:
        if check.get("condition"):
            return to_latex(check["condition"])
        if check["kind"] == "answer":
            return f"{to_latex(check['symbol'])} = " + r",\ ".join(to_latex(v) for v in check["values"])
        return f"{to_latex(check['lhs'])} = {to_latex(check['rhs'])}"
    except (ValueError, SyntaxError, KeyError, IndexError, RecursionError):
        return None
