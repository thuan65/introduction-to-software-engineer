from datetime import datetime, time, timedelta

import pytest
from django.utils import timezone

from smartlib.models import MaintenancePeriod
from smartlib.services.room_service import RoomService


def _at(day, hour):
    return timezone.make_aware(
        datetime.combine(day, time(hour, 0))
    )


@pytest.mark.django_db
def test_tc_08_room_under_maintenance_is_excluded(room):
    booking_date = timezone.localdate() + timedelta(days=1)
    start_time = _at(booking_date, 9)
    end_time = _at(booking_date, 11)

    MaintenancePeriod.objects.create(
        room=room,
        start_time=_at(booking_date, 10),
        end_time=_at(booking_date, 12),
        reason="Scheduled maintenance",
    )

    available_rooms = RoomService().search_available_rooms(
        start_time=start_time,
        end_time=end_time,
    )

    assert room not in available_rooms