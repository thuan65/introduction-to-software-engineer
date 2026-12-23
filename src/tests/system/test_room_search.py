
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright


@pytest.fixture
def browser_page(student, room, live_server, settings):
    """Launch a browser after preparing the test database."""
    settings.SMARTLIB_MOCK_IDP_PASSWORD = "test-password"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        yield page
        browser.close()


def login_as_student(page, live_server, student):
    """Log in through the actual login page."""
    page.goto(f"{live_server.url}{reverse('auth:login')}")

    page.locator("#identifier").fill(student.user.email)
    page.locator("#password").fill("test-password")
    page.get_by_role("button", name="Log in").click()

    expect(page).to_have_url(
        f"{live_server.url}{reverse('student:room-search')}"
    )


def search_rooms(page, live_server, capacity):
    """Submit room-search criteria through the UI."""
    tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()

    page.goto(f"{live_server.url}{reverse('student:room-search')}")

    page.locator('input[name="date"]').fill(tomorrow)
    page.locator('input[name="start_time"]').fill("09:00")
    page.locator('input[name="end_time"]').fill("10:00")
    page.locator('input[name="capacity"]').fill(str(capacity))

    page.get_by_role("button", name="Search").click()


def test_room_search_returns_matching_rooms(
    browser_page, live_server, student
):
    login_as_student(browser_page, live_server, student)
    search_rooms(browser_page, live_server, capacity=4)

    expect(
        browser_page.get_by_role("heading", name="Room 101")
    ).to_be_visible()

    expect(
        browser_page.get_by_text("1 room(s) found.")
    ).to_be_visible()


def test_room_search_no_matching_rooms(
    browser_page, live_server, student
):
    login_as_student(browser_page, live_server, student)
    search_rooms(browser_page, live_server, capacity=5)

    expect(
        browser_page.get_by_role("heading", name="No rooms available")
    ).to_be_visible()

    expect(
        browser_page.get_by_text("0 room(s) found.")
    ).to_be_visible()
