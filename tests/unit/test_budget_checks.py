"""T10-T14 and B2/B6: budget validators."""

from app.models.plan import Budget, BudgetLine, Issue
from app.validators.budget import check_budget
from tests.factories import good_budget, make_request


def codes(issues: list[Issue]) -> list[str]:
    return [issue.code for issue in issues]


def with_line(category: str, amount: int) -> Budget:
    """The good budget with one line's amount replaced."""
    lines = [
        line.model_copy(update={"amount": amount}) if line.category == category else line
        for line in good_budget().lines
    ]
    return Budget(lines=lines)


def test_t11_good_budget_has_no_issues() -> None:
    assert check_budget(good_budget(), make_request()) == []


def test_t10_sum_below_total_is_critical() -> None:
    issues = check_budget(with_line("Venue", 24_500), make_request())

    assert codes(issues) == ["B1"]
    assert issues[0].severity == "critical"
    assert "500 under" in issues[0].message


def test_sum_above_total_is_critical() -> None:
    issues = check_budget(with_line("Venue", 26_000), make_request())

    assert codes(issues) == ["B1"]
    assert "1,000 over" in issues[0].message


def test_rounding_difference_of_one_is_tolerated() -> None:
    assert check_budget(with_line("Venue", 25_001), make_request()) == []


def test_b2_zero_or_negative_amount_is_critical() -> None:
    budget = Budget(lines=[*good_budget().lines, BudgetLine(category="Decor", amount=0)])

    assert codes(check_budget(budget, make_request())) == ["B2"]


def test_t12_missing_contingency_is_major() -> None:
    lines = [line for line in good_budget().lines if line.category != "Contingency"]
    lines[0] = lines[0].model_copy(update={"amount": 35_000})

    issues = check_budget(Budget(lines=lines), make_request())

    assert codes(issues) == ["B3"]
    assert issues[0].severity == "major"
    assert "no contingency" in issues[0].message


def test_contingency_below_five_percent_is_major() -> None:
    budget = with_line("Contingency", 4_000)
    budget.lines[0] = budget.lines[0].model_copy(update={"amount": 31_000})

    issues = check_budget(budget, make_request())

    assert codes(issues) == ["B3"]
    assert "below 5%" in issues[0].message


def test_t13_one_category_over_sixty_percent_is_major() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Venue", amount=75_000),
            BudgetLine(category="Food", amount=15_000),
            BudgetLine(category="Contingency", amount=10_000),
        ]
    )

    issues = check_budget(budget, make_request())

    assert "B4" in codes(issues)


def test_wedding_venue_may_take_up_to_seventy_percent() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Venue", amount=650_000),
            BudgetLine(category="Food & Catering", amount=250_000),
            BudgetLine(category="Contingency", amount=100_000),
        ]
    )
    request = make_request(event_type="wedding", budget=1_000_000, guests=200)

    assert check_budget(budget, request) == []


def test_t14_food_per_guest_too_low_for_wedding_is_major() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Venue", amount=500_000),
            BudgetLine(category="Food & Catering", amount=4_000),
            BudgetLine(category="Decor", amount=396_000),
            BudgetLine(category="Contingency", amount=100_000),
        ]
    )
    request = make_request(event_type="wedding", budget=1_000_000, guests=200)

    issues = check_budget(budget, request)

    assert codes(issues) == ["B5"]
    assert issues[0].severity == "major"


def test_tight_total_budget_gives_minor_general_warning() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Food", amount=9_000),
            BudgetLine(category="Venue", amount=10_000),
            BudgetLine(category="Contingency", amount=1_000),
        ]
    )
    request = make_request(event_type="wedding", budget=20_000, guests=200)

    issues = check_budget(budget, request)

    assert [(i.code, i.section, i.severity) for i in issues] == [("B5", "general", "minor")]


def test_food_floor_is_scaled_for_usd() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Food", amount=300),
            BudgetLine(category="Venue", amount=600),
            BudgetLine(category="Contingency", amount=100),
        ]
    )

    assert check_budget(budget, make_request(currency="USD", budget=1_000, guests=50)) == []


def test_meetup_has_no_food_minimum() -> None:
    budget = Budget(
        lines=[
            BudgetLine(category="Venue", amount=9_000),
            BudgetLine(category="Contingency", amount=1_000),
        ]
    )
    request = make_request(event_type="meetup", budget=10_000, guests=30)

    assert "B5" not in codes(check_budget(budget, request))


def test_b6_duplicate_category_is_minor() -> None:
    lines = good_budget().lines
    lines[0] = lines[0].model_copy(update={"amount": 12_500})
    lines.append(BudgetLine(category="venue ", amount=12_500))

    issues = check_budget(Budget(lines=lines), make_request())

    assert codes(issues) == ["B6"]
    assert issues[0].severity == "minor"
