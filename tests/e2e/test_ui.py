"""T40-T44: the web app in a real browser, including axe-core accessibility scans.

Run with `pytest -m e2e` after `playwright install chromium`.
"""

from pathlib import Path
from typing import Literal

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, expect

from tests.factories import EVENT_DATE

pytestmark = pytest.mark.e2e

PLAN_TIMEOUT_MS = 15_000


def plan_example(page: Page, example: str = "Workshop") -> None:
    """Load an example, submit it and wait until focus moves to the finished plan."""
    page.get_by_role("button", name=example, exact=True).click()
    page.get_by_role("button", name="Plan my event").click()
    expect(page.locator("#results-heading")).to_be_focused(timeout=PLAN_TIMEOUT_MS)


def tab_until(page: Page, selector: str, limit: int = 80) -> None:
    """Press Tab until the element matching `selector` has focus."""
    target = page.locator(selector)
    for _ in range(limit):
        page.keyboard.press("Tab")
        if target.evaluate("node => node === document.activeElement"):
            return
    raise AssertionError(f"could not reach {selector} with the keyboard")


def assert_no_axe_violations(page: Page) -> None:
    results = Axe().run(page)
    assert results.violations_count == 0, results.generate_report()


def assert_no_horizontal_scroll(page: Page) -> None:
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 0, f"page is {overflow}px wider than the viewport"


def test_t40_keyboard_only_user_can_plan_and_tick_a_task(page: Page) -> None:
    page.goto("/")
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Skip to main content")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#main")).to_be_focused()

    tab_until(page, "[data-example='workshop']")
    page.keyboard.press("Enter")
    expect(page.locator("#event_type")).to_be_focused()
    tab_until(page, "#guests")
    page.keyboard.press("Control+A")
    page.keyboard.type("40")
    tab_until(page, "#submit-button")
    page.keyboard.press("Enter")

    expect(page.locator("#results-heading")).to_be_focused(timeout=PLAN_TIMEOUT_MS)
    expect(page.locator("#timeline li").first).to_be_visible()
    tab_until(page, "#task-0")
    page.keyboard.press("Space")
    expect(page.locator("#task-0")).to_be_checked()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_t41_axe_finds_no_violations_in_any_state(
    page: Page, scheme: Literal["light", "dark"]
) -> None:
    page.emulate_media(color_scheme=scheme)
    page.goto("/")
    assert_no_axe_violations(page)

    page.get_by_role("button", name="Plan my event").click()
    expect(page.locator("#error-summary")).to_be_visible()
    assert_no_axe_violations(page)

    page.reload()
    plan_example(page)
    page.locator("details.more").evaluate("node => { node.open = true; }")
    assert_no_axe_violations(page)


@pytest.mark.parametrize("width", [320, 768, 1440])
def test_t42_no_horizontal_scroll_at_any_width(page: Page, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    page.goto("/")
    assert_no_horizontal_scroll(page)
    plan_example(page, "College fest")
    assert_no_horizontal_scroll(page)


def test_t43_invalid_submit_shows_a_focused_error_summary(page: Page) -> None:
    page.goto("/")
    page.get_by_role("button", name="Plan my event").click()

    summary = page.locator("#error-summary")
    expect(summary).to_be_focused()
    expect(summary.locator("li")).to_have_count(4)
    expect(page.locator("#event_type")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#event_type-error")).to_have_text("Choose an event type.")

    summary.get_by_role("link").first.click()
    expect(page.locator("#event_type")).to_be_focused()


def test_t44_checklist_ticks_persist_after_reload(page: Page) -> None:
    page.goto("/")
    plan_example(page)
    page.locator("#task-0").check()
    expect(page.locator("#progress-label")).to_contain_text("1 of")

    page.reload()
    plan_example(page)
    expect(page.locator("#task-0")).to_be_checked()
    expect(page.locator("#progress-label")).to_contain_text("1 of")


def test_timeline_shows_devils_advocate_sending_work_back(page: Page, send_back_url: str) -> None:
    page.goto(send_back_url)
    page.locator("#event_type").select_option("workshop")
    page.locator("#event_date").fill(EVENT_DATE.isoformat())
    page.locator("#budget").fill("100000")
    page.locator("#guests").fill("50")
    page.get_by_role("button", name="Plan my event").click()

    expect(page.locator("#results-heading")).to_be_focused(timeout=PLAN_TIMEOUT_MS)
    expect(page.locator("#timeline")).to_contain_text("sent the budget back to Workhorse")
    expect(page.get_by_role("heading", name="Round 1: sent back to Workhorse")).to_be_visible()
    expect(page.get_by_role("heading", name="Round 2: approved")).to_be_visible()


def test_plan_exports_as_markdown_and_calendar_file(page: Page) -> None:
    page.goto("/")
    plan_example(page)

    with page.expect_download() as markdown:
        page.get_by_role("button", name="Download as Markdown").click()
    assert "## Budget" in Path(markdown.value.path()).read_text(encoding="utf-8")

    with page.expect_download() as calendar:
        page.get_by_role("button", name="Add to calendar (.ics)").click()
    ics = Path(calendar.value.path()).read_bytes()
    lines = ics.decode("utf-8").split("\r\n")
    assert lines[0] == "BEGIN:VCALENDAR"
    assert any(line.startswith("DTSTART:") and line.endswith("T100000") for line in lines)
    assert all(len(line.encode("utf-8")) <= 75 for line in lines)
