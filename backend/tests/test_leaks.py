import pytest

from app.tutor.leaks import _HINDI, _WORDS, LeakGuard, _plain, _spoken, numbers_in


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


# ---- numbers written as words ----------------------------------------------------------------------------------------


def values(text: str) -> list[float]:
    return [round(spoken.value, 6) for spoken in _spoken(text)]


def test_hindi_number_words_are_complete_and_distinct() -> None:
    assert len(_HINDI) == 100
    spellings = [_plain(word) for words in _HINDI for word in words.split("/")]
    assert all(_WORDS[spelling] == i for i, words in enumerate(_HINDI) for spelling in map(_plain, words.split("/")))
    assert len(set(spellings)) >= 100


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("four", [4]),
        ("Twenty-one", [21]),
        ("ninety nine", [99]),
        ("minus five", [-5]),
        ("negative twelve", [-12]),
        ("minus 5", [-5]),
        ("a hundred", [100]),
        ("two hundred and fifty", [250]),
        ("three thousand six hundred", [3600]),
        ("two point five", [2.5]),
        ("zero point zero five", [0.05]),
        ("two and a half", [2.5]),
        ("three quarters", [0.75]),
        ("three over four", [0.75]),
        ("four, five and six", [4, 5, 6]),
        ("four. Five", [4, 5]),
        ("चार", [4]),
        ("पाँच पांच पाच", [5, 5, 5]),
        ("छह छः छ: छे", [6, 6, 6, 6]),
        ("ऋण पाँच", [-5]),
        ("माइनस बीस", [-20]),
        ("अड़तीस", [38]),
        ("निन्यानवे", [99]),
        ("एक सौ बीस", [120]),
        ("दो दशमलव पाँच", [2.5]),
        ("तीन बटा चार", [0.75]),
        ("साढ़े चार", [4.5]),
        ("ढाई", [2.5]),
        ("often weighted tense fortune", []),
        ("साथ में एकदम दोनों", []),
        ("7 and 8.5", []),
        ("at this point the sign flips", []),
    ],
)
def test_number_words_are_read(text: str, expected: list[float]) -> None:
    assert values(text) == expected


@pytest.mark.parametrize(
    ("answer", "text"),
    [
        ("4", "It comes out as four."),
        ("4", "So the value has to be four metres."),
        ("4", "यह चार आएगा।"),
        ("4", "क्या यह चार हो सकता है?"),
        ("-5", "It is minus five."),
        ("-5", "यह ऋण पाँच है"),
        ("-5", "यह माइनस पांच है"),
        ("21", "Did you get twenty-one?"),
        ("2.5", "Try two point five."),
        ("2.5", "दो दशमलव पाँच रखकर देखिए"),
        ("0.5", "x is half."),
        ("0.5", "उत्तर आधा है।"),
        ("720", "seven hundred and twenty metres"),
        ("1", "So $x$ is one."),
        ("1", "x equals one, right?"),
        ("1", "The answer is one."),
        ("1", "The answer to this one is just one."),
        ("1", "उत्तर एक है।"),
        ("1", "x का मान एक है"),
        ("1", "x एक होगा"),
        ("2", "You should get two."),
        ("2", "दोनों ओर से घटाने पर दो मिलेगा।"),
        ("3", "x = three"),
        ("0", "x must be zero."),
    ],
)
def test_answers_in_words_are_caught(answer: str, text: str) -> None:
    assert guard(answer, answer, "Solve the equation").leaks(text)


@pytest.mark.parametrize(
    ("answer", "text"),
    [
        ("1", "Keep x alone on one side."),
        ("1", "One more step and you are there."),
        ("1", "Which one changes sign? Look at the next one."),
        ("1", "Write a line like this one."),
        ("1", "Change one thing at a time, and x is one step away."),
        ("1", "एक बार फिर देखिए।"),
        ("1", "एक कदम और, फिर उत्तर मिलेगा।"),
        ("1", "x को एक तरफ रखिए।"),
        ("2", "Compare the two sides. Do these two lines agree?"),
        ("2", "मुझे कारण बता दो।"),
        ("2", "दोनों पक्षों की तुलना करिए, दो पदों को देखिए।"),
        ("3", "There are three terms here."),
        ("4", "There are four terms on the left."),
        ("4", "इसमें चार पद हैं।"),
        ("7", "मेरे साथ देखिए।"),
        ("0", "Make the right side zero first."),
        ("0.5", "You are half way there."),
        ("-5", "What is two times five?"),
        ("5", "Take the minus sign with you when a term moves."),
        ("9", "Now nothing is left, so look again."),
    ],
)
def test_everyday_number_words_pass(answer: str, text: str) -> None:
    assert not guard(answer, answer, "Solve the equation").leaks(text)


def test_word_for_a_number_in_the_question_only_leaks_as_the_answer() -> None:
    g = guard("5", "5", "Five friends share 25 sweets")
    assert not g.leaks("How do you share among five friends?")
    assert g.leaks("so x is five")
    assert not guard("5", "5", "5 friends share 25 sweets").leaks("What do five friends do?")
    assert not guard("5", "5", "पाँच मित्र").leaks("पांच मित्रों को देखिए")


def test_magnitude_in_words_of_a_negative_quantity_is_also_the_answer() -> None:
    answer = {"symbol": "a", "numeric": ["-4"], "latex": ["-4"], "forms": [], "unit": r"\text{m}/\text{s}^{2}"}
    assert LeakGuard([answer], ["A car stops in 50 m"]).leaks("It slows down at four metres per second squared.")


def test_numbers_in_still_reads_digits_only() -> None:
    assert numbers_in("-5") == {-5.0}
    assert numbers_in("four or 7") == {7.0}
