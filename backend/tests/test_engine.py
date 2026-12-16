"""The engine decides who is right, so it gets the most thorough tests."""

from typing import Any

import pytest

from app.engine.display import to_latex
from app.engine.parser import ParseError, Parser
from app.engine.verify import verify
from app.engine.worker import EngineUnavailable, run_engine


def eq(lhs: str, rhs: str, **extra: Any) -> dict[str, Any]:
    return {"kind": "equation", "lhs": lhs, "rhs": rhs, **extra}


def ident(lhs: str, rhs: str, **extra: Any) -> dict[str, Any]:
    return {"kind": "identity", "lhs": lhs, "rhs": rhs, **extra}


def ans(symbol: str, *values: str, **extra: Any) -> dict[str, Any]:
    return {"kind": "answer", "symbol": symbol, "values": list(values), **extra}


def run(
    symbols: dict[str, str],
    equations: list[str],
    *steps: Any,
    params: tuple[str, ...] = (),
    constraints: tuple[str, ...] = (),
    condition: str | None = None,
    asked: tuple[str, ...] = ("x",),
    expected: Any = None,
    units: tuple[str, ...] = (),
) -> dict[str, Any]:
    return verify(
        {
            "symbols": [
                {"name": n, "domain": d, "role": "parameter" if n in params else "quantity"} for n, d in symbols.items()
            ],
            "reference": {"equations": equations, "constraints": list(constraints), "condition": condition},
            "asked": list(asked),
            "expected": expected or [],
            "units": list(units),
            "steps": [{"index": i, "checks": s if isinstance(s, list) else [s]} for i, s in enumerate(steps, 1)],
        }
    )


def verdicts(result: dict[str, Any]) -> list[str]:
    return [s["verdict"] for s in result["steps"]]


LINEAR = ({"x": "real"}, ["2*(x-3) = 5*x + 9"])


def test_sign_error_is_found_at_the_exact_step_and_later_steps_are_carried() -> None:
    r = run(*LINEAR, eq("2*x-6", "5*x+9"), eq("2*x-5*x", "9-6"), eq("-3*x", "3"), ans("x", "-1"))
    assert verdicts(r) == ["pass", "fail", "fail", "fail"]
    assert r["first_error"] == 2
    assert [s["carried"] for s in r["steps"]] == [False, False, True, True]
    assert r["reference"]["answers"][0]["latex"] == ["-5"]


def test_correct_linear_working_passes() -> None:
    r = run(*LINEAR, eq("2*x-6", "5*x+9"), eq("-3*x", "15"), ans("x", "-5"))
    assert r["first_error"] is None
    assert r["answer_reached"] is True


def test_unfinished_working_has_no_error_and_no_answer() -> None:
    r = run(*LINEAR, eq("2*x-6", "5*x+9"))
    assert r["first_error"] is None
    assert r["answer_reached"] is False


def test_dividing_by_x_loses_a_solution() -> None:
    r = run({"x": "real"}, ["x^2 = 3*x"], eq("x", "3"))
    assert r["steps"][0]["checks"][0]["code"] == "lost_solution"


def test_split_cases_are_accepted_when_marked() -> None:
    r = run(
        {"x": "real"}, ["x^2 - 5*x + 6 = 0"], eq("(x-2)*(x-3)", "0"), eq("x-2", "0", any_case=True), ans("x", "2", "3")
    )
    assert verdicts(r) == ["pass", "pass", "pass"]


@pytest.mark.parametrize(
    ("values", "code"),
    [(["2"], "missing_solution"), (["2", "3", "4"], "extra_solution"), (["7"], "wrong_answer")],
)
def test_final_answer_must_be_the_exact_solution_set(values: list[str], code: str) -> None:
    r = run({"x": "real"}, ["x^2 - 5*x + 6 = 0"], ans("x", *values))
    assert r["steps"][0]["checks"][0]["code"] == code


def test_extraneous_root_is_excluded_by_the_original_equation() -> None:
    r = run({"x": "real"}, ["sqrt(x+7) = x - 5"], eq("x+7", "(x-5)**2"), eq("x**2-11*x+18", "0"), ans("x", "9", "2"))
    assert verdicts(r) == ["pass", "pass", "fail"]
    assert r["steps"][2]["checks"][0]["code"] == "extra_solution"


def test_unit_conversion_error_in_kinematics() -> None:
    r = run(
        {"u": "nonnegative", "v": "real", "a": "real", "s": "real"},
        ["u = 72*u_km/u_h", "v = 0", "s = 50", "v**2 = u**2 + 2*a*s"],
        eq("u", "72"),
        eq("0", "72**2 + 2*a*50"),
        ans("a", "-51.84"),
        asked=("a",),
    )
    assert r["first_error"] == 1
    assert r["steps"][0]["checks"][0]["private"]["ratio"] == "3.6"
    assert [s["carried"] for s in r["steps"]] == [False, True, True]
    assert r["reference"]["answers"][0]["numeric"] == ["-4"]


def test_rounded_physics_answer_is_accepted() -> None:
    r = run(
        {"h": "positive", "g": "positive", "v": "positive"},
        ["h = 10", "g = 9.8", "v**2 = 2*g*h"],
        ans("v", "14"),
        asked=("v",),
    )
    assert verdicts(r) == ["pass"]


def test_symbolic_answer_with_free_parameters() -> None:
    symbols = {"v": "positive", "g": "positive", "h": "positive", "m": "positive"}
    law = ["m*g*h = m*v**2/2"]
    good = run(symbols, law, ans("v", "sqrt(2*g*h)"), params=("g", "h", "m"), asked=("v",))
    bad = run(symbols, law, ans("v", "sqrt(g*h)"), params=("g", "h", "m"), asked=("v",))
    assert verdicts(good) == ["pass"]
    assert verdicts(bad) == ["fail"]


def test_product_rule_mistake_comes_with_a_counterexample() -> None:
    r = run(
        {"x": "real", "T": "real"},
        ["T = Derivative(x**2*sin(x), x)"],
        eq("T", "2*x*cos(x)"),
        params=("x",),
        asked=("T",),
    )
    check = r["steps"][0]["checks"][0]
    assert check["verdict"] == "fail"
    assert set(check["public"]) == {"point", "left", "right"}


def test_indefinite_integral_ignores_the_constant() -> None:
    symbols = {"x": "real", "T": "real", "C": "real"}
    ref = ["T = Integral(x*exp(x), x)"]
    good = run(
        symbols,
        ref,
        eq("T", "x*exp(x) - Integral(exp(x), x)"),
        ans("T", "x*exp(x) - exp(x) + C"),
        params=("x", "C"),
        asked=("T",),
    )
    bad = run(symbols, ref, ans("T", "x*exp(x) + exp(x) + C"), params=("x", "C"), asked=("T",))
    assert verdicts(good) == ["pass", "pass"]
    assert verdicts(bad) == ["fail"]
    assert set(bad["steps"][0]["checks"][0]["public"]) == {"point", "left", "right"}


def test_definite_integral_and_limit() -> None:
    r = run(
        {"A": "real", "L": "real", "x": "real"},
        ["A = Integral(x**2, (x, 0, 3))", "L = Limit(sin(3*x)/x, x, 0)"],
        ans("A", "9"),
        ans("L", "1"),
        params=("x",),
        asked=("A", "L"),
    )
    assert verdicts(r) == ["pass", "fail"]


def test_trig_equation_on_an_interval_and_general_solution() -> None:
    on_interval = run({"x": "real"}, ["2*sin(x) = 1"], ans("x", "pi/6"), constraints=("x >= 0", "x <= 2*pi"))
    assert on_interval["steps"][0]["checks"][0]["code"] == "missing_solution"
    symbols = {"x": "real", "n": "integer"}
    good = run(symbols, ["tan(x) = 1"], ans("x", "n*pi + pi/4"), params=("n",))
    bad = run(symbols, ["tan(x) = 1"], ans("x", "2*n*pi + pi/4"), params=("n",))
    assert verdicts(good) == ["pass"]
    assert bad["steps"][0]["checks"][0]["code"] == "missing_solution"


def test_inequality_sign_must_flip() -> None:
    def solve(*steps: Any) -> dict[str, Any]:
        return run({"x": "real"}, [], *steps, condition="-2*x + 3 > 7")

    step = {"kind": "condition", "condition": "-2*x > 4"}
    wrong = {"kind": "condition", "condition": "x > -2"}
    assert verdicts(solve(step, wrong)) == ["pass", "fail"]
    assert verdicts(solve(step, {"kind": "answer", "condition": "x < -2"})) == ["pass", "pass"]
    assert verdicts(solve({"kind": "answer", "condition": "x < 0"})) == ["fail"]


def test_simultaneous_equations() -> None:
    r = run(
        {"x": "real", "y": "real"}, ["2*x + 3*y = 12", "x - y = 1"], [ans("x", "3"), ans("y", "2")], asked=("x", "y")
    )
    assert verdicts(r) == ["pass"]


def test_matrices_and_determinants() -> None:
    r = run(
        {"D": "real"},
        ["D = det(Matrix([[1,2],[3,4]]))"],
        ident("Matrix([[1,2],[3,4]])*Matrix([[1,0],[0,1]])", "Matrix([[1,2],[3,5]])"),
        ans("D", "-2"),
        asked=("D",),
    )
    assert r["steps"][0]["checks"][0]["public"]["row"] == 2
    assert verdicts(r) == ["fail", "pass"]


def test_very_small_physical_quantities_are_compared_relatively() -> None:
    r = run(
        {"E": "positive", "h": "positive", "f": "positive"},
        ["h = 6.63e-34", "f = 5e14", "E = h*f"],
        ans("E", "3.3e-19"),
        ans("E", "3.3e-20"),
        asked=("E",),
    )
    assert verdicts(r) == ["pass", "fail"]


def test_arithmetic_slip_does_not_expose_the_correct_value_publicly() -> None:
    r = run({"x": "real"}, ["x = 20*36"], ident("20*36", "700"))
    check = r["steps"][0]["checks"][0]
    assert check["code"] == "arithmetic"
    assert check["public"] == {}
    assert "720" not in (check["read_as"] or "")


def test_mislabelled_identity_is_not_an_accusation() -> None:
    assert verdicts(run(*LINEAR, ident("2*x-6", "5*x+9"))) == ["pass"]


def test_bad_translation_never_becomes_a_verdict() -> None:
    contradiction = run({"x": "real"}, ["x = 1", "x = 2"], eq("x", "1"))
    assert contradiction["reference"]["status"] == "failed"
    assert verdicts(contradiction) == ["unknown"]
    undefined = run(*LINEAR, eq("q*x", "3"), eq("2x", "4"))
    assert verdicts(undefined)[1] == "unknown"


def test_expected_answer_cross_check() -> None:
    assert run(*LINEAR, expected=[{"symbol": "x", "values": ["-5"]}])["reference"]["expected_matches"] is True
    assert run(*LINEAR, expected=[{"symbol": "x", "values": ["5"]}])["reference"]["expected_matches"] is False


@pytest.mark.parametrize(
    "text",
    [
        "__import__('os').system('true')",
        "x.__class__",
        "(lambda: 1)()",
        "[i for i in range(9)]",
        "open('a')",
        "x if x else 1",
        "f'{x}'",
        "9**9**9",
        "x" * 2000,
        "",
        "2x",
    ],
)
def test_parser_rejects_everything_outside_the_whitelist(text: str) -> None:
    with pytest.raises(ParseError):
        Parser().expr(text)


def test_letters_used_in_physics_stay_symbols() -> None:
    parser = Parser()
    assert parser.expr("E + I").free_symbols == {parser.symbol("E"), parser.symbol("I")}


def test_worker_process_returns_results_and_can_be_stopped() -> None:
    payload = {
        "symbols": [{"name": "x", "domain": "real", "role": "quantity"}],
        "reference": {"equations": ["2*x = 4"], "constraints": [], "condition": None},
        "asked": ["x"],
        "expected": [],
        "steps": [{"index": 1, "checks": [ans("x", "2")]}],
    }
    assert run_engine(payload)["answer_reached"] is True
    with pytest.raises(EngineUnavailable):
        run_engine(payload, timeout=0)


@pytest.mark.parametrize(
    ("text", "latex"),
    [
        ("20*36", r"20 \cdot 36"),
        ("72**2 + 2*a*50", r"72^{2} + 2 a \cdot 50"),
        ("72*u_km/u_h", r"\frac{72\,\text{km}}{\,\text{h}}"),
        ("-(x - 2)*3", r"-\left(x - 2\right) \cdot 3"),
        ("a - (b - c)", r"a - \left(b - c\right)"),
        ("v0 + theta_1", r"v_{0} + \theta_{1}"),
        ("Integral(x**2, (x, 0, 3))", r"\int_{0}^{3} x^{2} \, dx"),
        ("x < 1 or x > 3", r"x < 1\ \text{or}\ x > 3"),
    ],
)
def test_lines_are_quoted_exactly_as_written(text: str, latex: str) -> None:
    assert to_latex(text) == latex


def test_error_made_while_substituting_is_carried_until_a_second_slip() -> None:
    problem = (
        {"u": "nonnegative", "v": "real", "a": "real", "s": "real"},
        ["u = 72*u_km/u_h", "v = 0", "s = 50", "v**2 = u**2 + 2*a*s"],
    )
    substitution = (eq("v**2", "u**2 + 2*a*s"), eq("0", "72**2 + 2*a*50"), eq("0", "5184 + 100*a"))
    r = run(*problem, *substitution, ans("a", "-51.84"), asked=("a",))
    assert [s["carried"] for s in r["steps"]] == [False, False, True, True]
    r = run(*problem, *substitution, ans("a", "-5.184"), asked=("a",))
    assert [s["carried"] for s in r["steps"]] == [False, False, True, False]


@pytest.mark.parametrize(
    ("value", "unit", "latex", "numeric"),
    [
        ("-4*u_m/u_s**2", r"\text{m}/\text{s}^{2}", "-4", ["-4"]),
        ("5*u_km", r"\text{km}", "5", ["5000", "5"]),
        ("8*u_J/u_kg/u_K", r"\text{J}/(\text{kg}\,\text{K})", "8", ["8"]),
        ("12", "", "12", ["12"]),
    ],
)
def test_answer_is_reported_in_the_unit_it_was_asked_in(value: str, unit: str, latex: str, numeric: list[str]) -> None:
    r = run({"q": "real"}, [f"q = {value}"], asked=("q",), expected=[{"symbol": "q", "values": [value]}])
    answer = r["reference"]["answers"][0]
    assert (answer["unit"], answer["latex"], answer["numeric"]) == (unit, [latex], numeric)


def test_heat_problem_in_mixed_units_is_verified() -> None:
    r = run(
        {"m": "positive", "c": "positive", "dT": "real", "Q": "real"},
        ["m = 200*u_g", "c = 4200*u_J/(u_kg*u_K)", "dT = 30*u_K", "Q = m*c*dT"],
        eq("Q", "200*4200*30"),
        ans("Q", "25.2*u_kJ"),
        asked=("Q",),
        expected=[{"symbol": "Q", "values": ["25.2*u_kJ"]}],
    )
    assert verdicts(r) == ["fail", "pass"]
    assert r["reference"]["answers"][0]["unit"] == r"\text{kJ}"
    assert r["reference"]["answers"][0]["latex"] == ["25.2"]
    assert r["reference"]["expected_matches"] is True


def test_angle_is_reported_in_degrees() -> None:
    expected = [{"symbol": "t", "values": ["30*u_deg"]}]
    r = run({"t": "real"}, ["sin(t) = 1/2"], asked=("t",), constraints=("t > 0", "t < pi/2"), expected=expected)
    answer = r["reference"]["answers"][0]
    assert (answer["latex"], answer["unit"], r["reference"]["expected_matches"]) == (["30"], r"\text{°}", True)


def test_indefinite_integral_is_shown_with_its_constant() -> None:
    indefinite = run({"y": "real", "x": "real"}, ["y = Integral(2*x, x)"], asked=("y",), params=("x",))
    assert indefinite["reference"]["answers"][0]["latex"] == ["x^{2} + C"]
    definite = run({"y": "real", "x": "real"}, ["y = Integral(2*x, (x, 0, 3))"], asked=("y",), params=("x",))
    assert definite["reference"]["answers"][0]["latex"] == ["9"]


DEFINITE = ({"T": "real"}, ["T = Integral(3*x**2 + 2*x, (x, 0, 1))"])


def test_limits_on_a_bracket_are_followed_to_the_slip() -> None:
    bracket = eq("T", "Bracket(x**3 + x**2, (x, 0, 1))")
    r = run(*DEFINITE, bracket, eq("T", "(1 + 1) - 0"), ans("T", "3"), asked=("T",))
    assert verdicts(r) == ["pass", "pass", "fail"]
    assert r["steps"][0]["checks"][0]["read_as"] == r"T = \left[x^{3} + x^{2}\right]_{0}^{1}"
    r = run(
        {"T": "real"}, ["T = Integral(exp(-x), (x, 0, oo))"], eq("T", "Bracket(-exp(-x), (x, 0, oo))"), asked=("T",)
    )
    assert verdicts(r) == ["pass"]


def test_a_line_that_lost_its_limits_is_never_called_wrong() -> None:
    r = run(*DEFINITE, eq("T", "x**3 + x**2"), ans("T", "x**3 + x**2"), asked=("T",))
    assert verdicts(r) == ["unknown", "unknown"]
    assert r["steps"][0]["checks"][0]["private"]["dummies"] == ["x"]


# ---- Working in the problem's own units ------------------------------------------------------------------------------

LENS = (
    {"u": "real", "v": "real", "f": "real"},
    ["u = -30*u_cm", "f = 20*u_cm", "1/v - 1/u = 1/f"],
)
LENS_ASKED = {"asked": ("v",), "expected": [{"symbol": "v", "values": ["60*u_cm"]}]}


def test_a_lens_problem_worked_in_centimetres_is_right() -> None:
    r = run(
        *LENS,
        eq("1/v - 1/u", "1/f"),
        eq("1/v", "1/20 - 1/30"),
        eq("1/v", "1/60"),
        ans("v", "60*u_cm"),
        **LENS_ASKED,
    )
    assert verdicts(r) == ["pass"] * 4
    assert r["answer_reached"] is True


@pytest.mark.parametrize("sign", ["", "-"])
def test_centimetres_stay_right_when_the_model_turned_the_givens_into_metres(sign: str) -> None:
    """Seen live: correct work was marked wrong, because nothing in the model said the problem was in cm."""
    lens = ["u = 0.3*u_m", "f = 0.2*u_m", "1/v + 1/u = 1/f"]
    if sign:
        lens = ["u = -0.3*u_m", "f = 0.2*u_m", "1/v - 1/u = 1/f"]
    working = (eq("1/v + 1/u", "1/f"), eq("1/v", "1/20 - 1/30"), ans("v", "60*u_cm"))
    r = run(LENS[0], lens, *working, units=("cm",), **LENS_ASKED)
    assert verdicts(r) == ["pass"] * 3
    wrong = run(LENS[0], lens, eq("1/v", "1/20 + 1/30"), units=("cm",), **LENS_ASKED)
    assert wrong["first_error"] == 1


def test_knowing_the_units_excuses_no_forgotten_conversion() -> None:
    train = ({"v": "real", "t": "real", "d": "real"}, ["v = 20*u_m/u_s", "t = 10*u_s", "d = v*t"])
    far: dict[str, Any] = {"asked": ("d",), "expected": [{"symbol": "d", "values": ["200*u_m"]}]}
    assert run(*train, eq("d", "72*10"), units=("h", "km", "s"), **far)["first_error"] == 1
    push = ({"F": "real", "m": "positive", "a": "real"}, ["F = 2*u_N", "m = 0.4*u_kg", "F = m*a"])
    fast: dict[str, Any] = {"asked": ("a",), "expected": [{"symbol": "a", "values": ["5*u_m/u_s**2"]}]}
    assert run(*push, eq("2", "400*a"), units=("N", "g"), **fast)["first_error"] == 1
    weigh = ({"W": "real", "m": "positive", "g": "real"}, ["m = 0.2*u_kg", "g = 9.8*u_m/u_s**2", "W = m*g"])
    heavy: dict[str, Any] = {"asked": ("W",), "expected": [{"symbol": "W", "values": ["1.96*u_N"]}]}
    assert run(*weigh, eq("W", "200*9.8"), units=("g", "m", "s"), **heavy)["first_error"] == 1


def test_a_sign_error_in_centimetres_is_still_an_error() -> None:
    r = run(*LENS, eq("1/v", "1/20 + 1/30"), eq("1/v", "1/12"), **LENS_ASKED)
    assert r["first_error"] == 1


def test_a_circuit_in_kilohm_and_milliampere_is_right() -> None:
    circuit = ({"V": "real", "R": "real", "I": "real"}, ["V = 12*u_V", "R = 4*u_kohm", "V = I*R"])
    asked: dict[str, Any] = {"asked": ("I",), "expected": [{"symbol": "I", "values": ["3*u_mA"]}]}
    assert verdicts(run(*circuit, eq("I", "12/4"), ans("I", "3*u_mA"), **asked)) == ["pass", "pass"]
    assert run(*circuit, eq("I", "4/12"), **asked)["first_error"] == 1


@pytest.mark.parametrize("distance", ["50*u_m", "0.05*u_km"])
def test_kilometres_per_hour_mixed_with_metres_is_an_error(distance: str) -> None:
    r = run(
        {"u": "nonnegative", "v": "real", "a": "real", "s": "real"},
        ["u = 72*u_km/u_h", "v = 0*u_m/u_s", f"s = {distance}", "v**2 = u**2 + 2*a*s"],
        eq("0", "72**2 + 2*a*50"),
        ans("a", "-51.84"),
        asked=("a",),
        expected=[{"symbol": "a", "values": ["-4*u_m/u_s**2"]}],
    )
    assert r["first_error"] == 1


@pytest.mark.parametrize(("speed", "right"), [("72*1000", False), ("72/3600", False), ("72/3.6", True), ("20", True)])
def test_a_conversion_left_half_done_is_an_error(speed: str, right: bool) -> None:
    r = run(
        {"u": "nonnegative", "v": "real", "a": "real", "s": "real"},
        ["u = 72*u_km/u_h", "v = 0*u_m/u_s", "s = 50*u_m", "v**2 = u**2 + 2*a*s"],
        eq("0", f"({speed})**2 + 2*a*50"),
        asked=("a",),
        expected=[{"symbol": "a", "values": ["-4*u_m/u_s**2"]}],
    )
    assert verdicts(r) == ["pass" if right else "fail"]


def test_a_journey_worked_in_kilometres_and_hours_is_right() -> None:
    r = run(
        {"t": "positive", "v": "positive"},
        ["t = 150*u_km/(60*u_km/u_h) + 100*u_km/(50*u_km/u_h)", "v = 250*u_km/t"],
        eq("t", "150/60 + 100/50"),
        eq("v", "250/4.5"),
        ans("v", "55.6*u_km/u_h", approx=True),
        asked=("v",),
        expected=[{"symbol": "v", "values": ["500/9*u_km/u_h"]}],
    )
    assert verdicts(r) == ["pass"] * 3


def test_grams_used_as_kilograms_in_a_force_is_an_error() -> None:
    r = run(
        {"m": "positive", "g": "positive", "F": "real"},
        ["m = 200*u_g", "g = 9.8*u_m/u_s**2", "F = m*g"],
        eq("F", "200*9.8"),
        asked=("F",),
        expected=[{"symbol": "F", "values": ["1.96*u_N"]}],
    )
    assert r["first_error"] == 1


def test_an_answer_in_the_wrong_unit_is_an_error() -> None:
    r = run(
        {"u": "real", "t": "positive", "s": "real"},
        ["u = 36*u_km/u_h", "t = 10*u_s", "s = u*t"],
        ans("s", "360"),
        asked=("s",),
        expected=[{"symbol": "s", "values": ["100*u_m"]}],
    )
    assert r["first_error"] == 1


def test_degrees_may_be_written_without_the_sign() -> None:
    incline = ({"theta": "positive"}, ["tan(theta) = 1"])
    asked: dict[str, Any] = {
        "constraints": ("theta > 0", "theta < pi/2"),
        "asked": ("theta",),
        "expected": [{"symbol": "theta", "values": ["45*u_deg"]}],
    }
    assert verdicts(run(*incline, ans("theta", "45"), **asked)) == ["pass"]
    assert verdicts(run(*incline, ans("theta", "60"), **asked)) == ["fail"]


def test_an_expected_angle_in_degrees_without_its_unit_still_confirms_the_reference() -> None:
    r = run(
        {"theta": "positive"},
        ["tan(theta) = 4"],
        ans("theta", "75.96*u_deg", approx=True),
        constraints=("theta > 0", "theta < pi/2"),
        asked=("theta",),
        expected=[{"symbol": "theta", "values": ["atan(4)*180/pi"]}],
    )
    assert r["reference"]["expected_matches"] is True
    assert verdicts(r) == ["pass"]


def test_calories_on_the_way_to_an_answer_in_kilocalories() -> None:
    r = run(
        {"m": "positive", "c": "positive", "d": "positive", "Q": "real"},
        ["m = 500*u_g", "c = 1*u_cal/(u_g*u_K)", "d = 40*u_K", "Q = m*c*d"],
        eq("Q", "500*1*40"),
        ans("Q", "20000*u_cal"),
        ans("Q", "20*u_kcal"),
        asked=("Q",),
        expected=[{"symbol": "Q", "values": ["20*u_kcal"]}],
    )
    assert verdicts(r) == ["pass"] * 3


def test_a_letter_the_problem_does_not_define_is_no_evidence_against_the_student() -> None:
    law = ["v0 = 20*u_m/u_s", "theta = 30*u_deg", "g = 9.8*u_m/u_s**2", "H = (v0*sin(theta))**2/(2*g)"]
    quantities = {"v0": "positive", "theta": "positive", "g": "positive", "H": "positive"}
    steps = [eq("u_y", "20*sin(30*u_deg)"), eq("0", "u_y**2 - 2*g*H"), ans("H", "5.1*u_m", approx=True)]
    for symbols, params in ((quantities, ()), ({**quantities, "u_y": "real"}, ("u_y",))):
        r = run(symbols, law, *steps, params=params, asked=("H",))
        assert verdicts(r) == ["unknown", "unknown", "pass"]
        assert r["steps"][0]["checks"][0]["private"]["symbols"] == ["u_y"]


def test_a_wrong_integral_is_caught_whether_or_not_c_is_declared() -> None:
    r = run({"T": "real", "x": "real"}, ["T = Integral(2*x, x)"], eq("T", "x**3 + C"), params=("x",), asked=("T",))
    assert r["first_error"] == 1


ROOTS = ({"x": "real"}, ["2*x**2 - 4*x - 3 = 0"])


def test_plus_or_minus_sent_as_two_checks_is_one_right_line() -> None:
    both = [eq("x", "1 + sqrt(10)/2"), eq("x", "1 - sqrt(10)/2")]
    assert verdicts(run(*ROOTS, both)) == ["pass"]
    assert verdicts(run(*ROOTS, [ans("x", "1 + sqrt(10)/2"), ans("x", "1 - sqrt(10)/2")])) == ["pass"]


def test_two_checks_that_miss_a_solution_or_add_one_are_still_wrong() -> None:
    assert verdicts(run(*ROOTS, [eq("x", "1 + sqrt(10)/2"), eq("2*x", "2 + sqrt(10)")])) == ["fail"]
    assert verdicts(run(*ROOTS, [eq("x", "1 + sqrt(10)/2"), eq("x", "2")])) == ["fail"]
    assert verdicts(run(*ROOTS, [ans("x", "1 + sqrt(10)/2"), ans("x", "2")])) == ["fail"]


def test_an_angle_is_shown_in_degrees_when_the_student_answers_in_degrees() -> None:
    r = run(
        {"theta": "positive"},
        ["tan(theta) = 4"],
        ans("theta", "63.4*u_deg", approx=True),
        constraints=("theta > 0", "theta < pi/2"),
        asked=("theta",),
        expected=[{"symbol": "theta", "values": ["atan(4)"]}],
    )
    assert verdicts(r) == ["fail"]
    assert r["reference"]["answers"][0]["latex"] == ["75.96"]


def test_centimetres_used_as_metres_in_a_spring_is_an_error_even_if_k_lost_its_unit() -> None:
    for stiffness in ("100", "100*u_N/u_m"):
        r = run(
            {"k": "positive", "x": "positive", "F": "real"},
            [f"k = {stiffness}", "x = 5*u_cm", "F = k*x"],
            eq("F", "100*5"),
            asked=("F",),
            expected=[{"symbol": "F", "values": ["5*u_N"]}],
        )
        assert r["first_error"] == 1


def test_a_lens_maker_problem_in_centimetres_with_a_plain_refractive_index() -> None:
    r = run(
        {"n": "positive", "R": "positive", "f": "real"},
        ["n = 1.5", "R = 20*u_cm", "1/f = (n - 1)*(2/R)"],
        eq("1/f", "(1.5 - 1)*(2/20)"),
        ans("f", "20*u_cm"),
        asked=("f",),
        expected=[{"symbol": "f", "values": ["20*u_cm"]}],
    )
    assert verdicts(r) == ["pass", "pass"]


def test_a_symbol_that_looks_like_a_unit_does_not_break_the_check() -> None:
    r = run(
        {"u_init": "nonnegative", "a": "real", "s": "positive"},
        ["u_init = 72*u_km/u_h", "s = 50*u_m", "0 = u_init**2 + 2*a*s"],
        eq("0", "72**2 + 2*a*50"),
        asked=("a",),
        expected=[{"symbol": "a", "values": ["-4*u_m/u_s**2"]}],
    )
    assert r["first_error"] == 1


def test_a_symbol_named_like_a_unit_is_reported_so_that_it_can_be_renamed() -> None:
    r = run({"u_A": "real"}, ["u_A = 5*u_m/u_s"], eq("u_A", "5"), asked=("u_A",))
    assert r["reference"]["status"] == "failed"
    assert "u_A is a unit" in r["reference"]["reason"]
    assert verdicts(r) == ["unknown"]


def test_derivative_of_a_named_function_uses_its_definition() -> None:
    r = run(
        {"x": "real", "y": "real", "T": "real"},
        ["T = Derivative(y, x)", "y = sin(3*x**2 + 1)"],
        eq("T", "cos(3*x**2 + 1)*Derivative(3*x**2 + 1, x)"),
        eq("Derivative(y, x)", "6*x*cos(3*x**2 + 1)"),
        eq("T", "cos(3*x**2 + 1)"),
        params=("x",),
        asked=("T",),
        expected=[{"symbol": "T", "values": ["6*x*cos(3*x**2 + 1)"]}],
    )
    assert r["reference"]["expected_matches"] is True
    assert verdicts(r) == ["pass", "pass", "fail"]


def test_a_rise_in_celsius_is_a_rise_in_kelvin() -> None:
    r = run(
        {"m": "positive", "c": "positive", "d": "positive", "Q": "real"},
        ["m = 500*u_g", "c = 1*u_cal/(u_g*u_degC)", "d = 40*u_degC", "Q = m*c*d"],
        eq("Q", "500*1*40"),
        ans("Q", "20*u_kcal"),
        asked=("Q",),
        expected=[{"symbol": "Q", "values": ["20*u_kcal"]}],
    )
    assert verdicts(r) == ["pass", "pass"]


GAS = (
    {"P1": "positive", "V1": "positive", "T1": "positive", "P2": "positive", "V2": "positive", "T2": "positive"},
    ["P1 = 1*u_atm", "V1 = 2*u_litre", "T1 = 300*u_K", "T2 = 400*u_K", "P1*V1/T1 = P2*V2/T2"],
)


def test_a_gas_worked_in_litres_and_atmospheres_is_right() -> None:
    volume: dict[str, Any] = {"asked": ("V2",), "expected": [{"symbol": "V2", "values": ["4/3*u_litre"]}]}
    given = (GAS[0], [*GAS[1], "P2 = 2*u_atm"])
    assert verdicts(run(*given, eq("V2", "1*2*400/(300*2)"), ans("V2", "1.33*u_litre", approx=True), **volume)) == [
        "pass",
        "pass",
    ]
    assert run(*given, eq("V2", "1*2*127/(27*2)"), **volume)["first_error"] == 1

    pressure: dict[str, Any] = {"asked": ("P2",), "expected": [{"symbol": "P2", "values": ["8/3*u_atm"]}]}
    given = (GAS[0], [*GAS[1], "V2 = 1*u_litre"])
    assert verdicts(run(*given, eq("P2", "1*2*400/(300*1)"), ans("P2", "2.67*u_atm", approx=True), **pressure)) == [
        "pass",
        "pass",
    ]


def test_litres_used_as_cubic_metres_in_work_is_an_error() -> None:
    r = run(
        {"P": "positive", "V": "positive", "W": "real"},
        ["P = 10**5*u_Pa", "V = 2*u_litre", "W = P*V"],
        eq("W", "10**5*2"),
        ans("W", "200000*u_J"),
        asked=("W",),
        expected=[{"symbol": "W", "values": ["200*u_J"]}],
    )
    assert r["first_error"] == 1


def test_density_in_grams_per_millilitre_is_right() -> None:
    r = run(
        {"m": "positive", "V": "positive", "d": "positive"},
        ["m = 200*u_g", "V = 50*u_mL", "d = m/V"],
        eq("d", "200/50"),
        asked=("d",),
        expected=[{"symbol": "d", "values": ["4*u_g/u_mL"]}],
    )
    assert verdicts(r) == ["pass"]


LENS_SYMBOLS = {"u": "real", "v": "real", "f": "real"}


def test_the_other_sign_convention_is_not_a_mistake_when_the_rest_is_right() -> None:
    r = run(
        LENS_SYMBOLS,
        ["u = 30*u_cm", "f = 20*u_cm", "1/v + 1/u = 1/f"],
        eq("1/v - 1/u", "1/f"),
        eq("1/v", "1/20 - 1/30"),
        ans("v", "60*u_cm"),
        **LENS_ASKED,
    )
    assert verdicts(r) == ["pass"] * 3


def test_a_wrong_sign_in_a_formula_is_a_mistake_when_it_leads_to_a_wrong_answer() -> None:
    r = run(
        {"u": "real", "v": "positive", "a": "real", "s": "real"},
        ["u = 20*u_m/u_s", "a = 2*u_m/u_s**2", "s = 50*u_m", "v**2 = u**2 + 2*a*s"],
        eq("v**2", "u**2 - 2*a*s"),
        eq("v**2", "400 - 200"),
        asked=("v",),
    )
    assert r["first_error"] == 1
    assert r["steps"][0]["other_sign"] == "a"


def test_a_given_with_the_wrong_sign_is_named() -> None:
    r = run(
        {**LENS_SYMBOLS, "u": "positive"},
        ["u = 30*u_cm", "f = 20*u_cm", "1/v - 1/u = 1/f"],
        eq("1/v", "1/20 - 1/30"),
        **LENS_ASKED,
    )
    assert r["reference"]["expected_matches"] is False
    assert r["reference"]["other_sign"] == "u"


def test_273_and_273_15_are_equally_good() -> None:
    gas = (GAS[0], ["P1 = 1*u_atm", "V1 = 2*u_litre", "T1 = 300.15*u_K", "T2 = 400.15*u_K", "P2 = 2*u_atm", GAS[1][-1]])
    asked: dict[str, Any] = {"asked": ("V2",), "expected": [{"symbol": "V2", "values": ["1.3332*u_litre"]}]}
    assert verdicts(run(*gas, eq("V2", "1*2*400/(300*2)"), **asked)) == ["pass"]
    assert verdicts(run(*gas, eq("V2", "1*2*400/(310*2)"), **asked)) == ["fail"]


SPEED = (
    {"u": "real", "v": "real", "a": "real", "s": "real"},
    ["u = 20*u_m/u_s", "a = 2*u_m/u_s**2", "s = 50*u_m", "v**2 = u**2 + 2*a*s"],
)


def test_the_negative_root_of_a_speed_is_not_a_lost_solution() -> None:
    asked: dict[str, Any] = {"asked": ("v",), "expected": [{"symbol": "v", "values": ["sqrt(600)*u_m/u_s"]}]}
    r = run(*SPEED, eq("v**2", "400 + 200"), ans("v", "24.5*u_m/u_s", approx=True), **asked)
    assert r["reference"]["expected_matches"] is True
    assert verdicts(r) == ["pass", "pass"]
    wrong = run(*SPEED, eq("v**2", "u**2 - 2*a*s"), eq("v**2", "400 - 200"), **asked)
    assert wrong["first_error"] == 1


def test_the_negative_root_still_counts_in_pure_maths() -> None:
    r = run({"x": "real"}, ["x**2 = 9"], ans("x", "3"), expected=[{"symbol": "x", "values": ["3"]}])
    assert r["reference"]["expected_matches"] is False


def test_a_helper_letter_that_nobody_declared_is_still_worked_out() -> None:
    r = run(
        {"u": "positive", "g": "positive", "theta": "positive"},
        ["R = u**2*sin(2*theta)/g", "H = u**2*sin(theta)**2/(2*g)", "R = H"],
        eq("tan(theta)", "4"),
        eq("tan(theta)", "2"),
        params=("u", "g"),
        constraints=("theta > 0", "theta < pi/2"),
        asked=("theta",),
        expected=[{"symbol": "theta", "values": ["atan(4)"]}],
    )
    assert r["reference"]["expected_matches"] is True
    assert verdicts(r) == ["pass", "fail"]


def test_deg_around_an_inverse_function_means_the_angle_itself() -> None:
    """`deg(30)` is 30 degrees, but `deg(atan(4))` is the angle 76 degrees, not 1.33 degrees."""
    angle: dict[str, Any] = {"asked": ("theta",), "constraints": ("theta > 0", "theta < pi/2")}
    expected = [{"symbol": "theta", "values": ["deg(atan(4))"]}]
    r = run({"theta": "real"}, ["tan(theta) = 4"], ans("theta", "63.4*u_deg", approx=True), expected=expected, **angle)
    assert r["reference"]["expected_matches"] is True
    assert verdicts(r) == ["fail"]
    r = run({"theta": "real"}, ["tan(theta) = 1/sqrt(3)"], ans("theta", "deg(30)"), **angle)
    assert verdicts(r) == ["pass"]


@pytest.mark.parametrize("speed", ["real", "positive"])
def test_a_ball_that_was_never_thrown_does_not_hide_the_wrong_line(speed: str) -> None:
    """Seen live: with u free to be 0 the angle could be anything, and the blame slid from line 3 to line 4."""
    r = run(
        {"u": speed, "g": "positive", "theta": "real", "R": "real", "H": "real"},
        ["R = u**2*sin(2*theta)/g", "H = u**2*sin(theta)**2/(2*g)", "R = H"],
        eq("2*sin(theta)*cos(theta)", "sin(theta)**2/2"),
        eq("tan(theta)", "2"),
        ans("theta", "63.4*u_deg"),
        constraints=("theta > 0", "theta < pi/2"),
        asked=("theta",),
        expected=[{"symbol": "theta", "values": ["atan(4)"]}],
    )
    assert verdicts(r) == ["pass", "fail", "fail"]
