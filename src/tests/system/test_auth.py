import pytest
from playwright.sync_api import expect, sync_playwright
from django.urls import reverse


@pytest.fixture
def browser_page(student, live_server):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        yield page
        browser.close()


def test_student_login_success(browser_page, live_server, student, settings):
    settings.SMARTLIB_MOCK_IDP_PASSWORD = "test-password"

    browser_page.goto(f"{live_server.url}/auth/login/")

    browser_page.locator("#identifier").fill(student.user.email)
    browser_page.locator("#password").fill("test-password")
    browser_page.get_by_role("button", name="Log in").click()

    expect(browser_page).to_have_url(
        f"{live_server.url}{reverse('student:room-search')}"
    )


def test_student_login_invalid_password(
    browser_page, live_server, student, settings
):
    settings.SMARTLIB_MOCK_IDP_PASSWORD = "test-password"

    browser_page.goto(f"{live_server.url}/auth/login/")

    browser_page.locator("#identifier").fill(student.user.email)
    browser_page.locator("#password").fill("wrong-password")
    browser_page.get_by_role("button", name="Log in").click()

    expect(browser_page.locator("#login-error")).to_have_text(
        "Invalid username or password."
    )
    expect(browser_page).to_have_url(f"{live_server.url}/auth/login/")
