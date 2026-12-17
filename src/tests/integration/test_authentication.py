"""Authentication and role-access integration tests for UC-01."""

import pytest
from django.urls import reverse

from smartlib.models import Booking, Librarian, MaintenancePeriod, Room, Student, User
from smartlib.services.auth_service import SESSION_USER_KEY

pytestmark = pytest.mark.django_db

MOCK_IDP_PASSWORD = "TestPassword123!"


@pytest.fixture(autouse=True)
def configure_mock_idp_password(settings):
    settings.SMARTLIB_MOCK_IDP_PASSWORD = MOCK_IDP_PASSWORD


@pytest.fixture
def student_account():
    user = User.objects.create(
        full_name="Student A",
        email="student1@student.hcmus.edu.vn",
        role=User.Role.STUDENT,
    )
    Student.objects.create(user=user, student_code="24127106")
    return user


@pytest.fixture
def librarian_account():
    user = User.objects.create(
        full_name="Librarian A",
        email="librarian1@hcmus.edu.vn",
        role=User.Role.LIBRARIAN,
    )
    Librarian.objects.create(user=user, staff_code="LIB-001")
    return user


def test_tc_01_student_with_valid_credentials_is_logged_in(client, student_account):
    response = client.post(
        reverse("auth:login"),
        {
            "identifier": student_account.email,
            "password": MOCK_IDP_PASSWORD,
        },
    )

    assert response.status_code == 302
    assert response["Location"] == reverse("student:room-search")
    assert client.session[SESSION_USER_KEY] == student_account.pk


def test_tc_02_librarian_with_valid_credentials_is_logged_in(
    client, librarian_account
):
    response = client.post(
        reverse("auth:login"),
        {
            "identifier": librarian_account.email,
            "password": MOCK_IDP_PASSWORD,
        },
    )

    assert response.status_code == 302
    assert response["Location"] == reverse("librarian:pending-bookings")
    assert client.session[SESSION_USER_KEY] == librarian_account.pk


def test_tc_03_invalid_credentials_are_rejected_without_a_session(client):
    response = client.post(
        reverse("auth:login"),
        {
            "identifier": "invalid@student.hcmus.edu.vn",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 200
    assert b"Invalid username or password." in response.content
    assert SESSION_USER_KEY not in client.session


def test_tc_04_student_is_denied_access_to_librarian_pages(client, student_account):
    login_response = client.post(
        reverse("auth:login"),
        {
            "identifier": student_account.email,
            "password": MOCK_IDP_PASSWORD,
        },
    )
    assert login_response.status_code == 302
    assert client.session[SESSION_USER_KEY] == student_account.pk

    state_before = (
        Room.objects.count(),
        Booking.objects.count(),
        MaintenancePeriod.objects.count(),
    )
    restricted_paths = (
        reverse("librarian:pending-bookings"),
        reverse("librarian:room-inventory"),
    )

    for path in restricted_paths:
        response = client.get(path)

        assert response.status_code == 403
        assert b"You can't open this page" in response.content
        assert b"Approve" not in response.content
        assert b"Add New Room" not in response.content
        assert b"Apply Maintenance" not in response.content

    assert client.session[SESSION_USER_KEY] == student_account.pk
    assert state_before == (
        Room.objects.count(),
        Booking.objects.count(),
        MaintenancePeriod.objects.count(),
    )
