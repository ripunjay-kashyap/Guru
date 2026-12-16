import pytest

from app.tutor.leaks import LeakGuard, numbers_in


def guard(numeric: str, latex: str, *visible: str, symbol: str = "x", forms: tuple[str, ...] = ()) -> LeakGuard:
    return LeakGuard([{"symbol": symbol, "numeric": [numeric], "latex": [latex], "forms": list(forms)}], visible)


def test_numbers_include_fractions_signs_and_devanagari_digits() -> None:
    assert numbers_in(r"$-\frac{1}{2}$, 3/4, 1,20,000 and − 5") == {-0.5, 0.75, 120000.0, -5.0}
    assert numbers_in("उत्तर ४२ है") == {42.0}


@pytest.mark.parametrize("text", ["So $x = -5$.", "The answer is −5.", "उत्तर -५ है", r"It is $-\frac{10}{2}$"])
def test_answer_is_caught_in_any_spelling(text: str) -> None:
    assert guard("-5", "-5", "Solve 2(x-3) = 5x + 9").leaks(text)


@pytest.mark.parametrize("text", ["Move $5x$ across.", "What is 2 times 5?", "Try $y = 3$ in $2y = 6$."])
def test_ordinary_hints_pass(text: str) -> None:
    assert not guard("-5", "-5", "Solve 2(x-3) = 5x + 9").leaks(text)


def test_answer_that_also_appears_in_the_question_only_leaks_as_an_answer() -> None:
    g = guard("3", "3", "Solve $x^2 - 5x + 6 = 0$ for the root near 3")
    assert not g.leaks("Which two numbers near 3 multiply to 6?")
    assert g.leaks("so $x = 3$")


def test_formula_answers_are_caught_in_either_order() -> None:
    latex = r"x^{2} \cos{\left(x \right)} + 2 x \sin{\left(x \right)}"
    g = guard("None", latex, r"Differentiate $x^2 \sin x$", symbol="T")
    assert g.leaks(r"You should get $2x\sin x + x^2\cos x$.")
    assert not g.leaks(r"What is the derivative of $\sin x$? And of $x^2$?")


def test_magnitude_of_a_negative_quantity_is_also_the_answer() -> None:
    answer = {"symbol": "a", "numeric": ["-4"], "latex": ["-4"], "forms": [], "unit": r"\text{m}/\text{s}^{2}"}
    assert LeakGuard([answer], ["A car stops in 50 m"]).leaks("So it slows down at 4 m/s².")
    assert not LeakGuard([{**answer, "unit": ""}], ["x + 9 = 5"]).leaks("Subtract, and look at the 4 you get.")
