import pytest
from unittest.mock import Mock

from smartlib.models import User
from smartlib.adapters.auth_adapter import InvalidCredentialsError
from smartlib.services.auth_service import AuthService


@pytest.mark.django_db
def test_tc_03_invalid_credentials_are_rejected(student):
    adapter = Mock()
    adapter.authenticate.side_effect = InvalidCredentialsError(
        "Invalid credentials."
    )

    service = AuthService(adapter)

    with pytest.raises(InvalidCredentialsError):
        service.authenticate("student@example.edu", "wrong-password")

    adapter.authenticate.assert_called_once_with(
        "student@example.edu",
        "wrong-password",
    )


@pytest.mark.django_db
def test_tc_04_student_cannot_authorize_librarian_action(student):
    service = AuthService(Mock())

    result = service.authorize(
        student.user,
        User.Role.LIBRARIAN,
    )

    assert result is False