"""Standalone idempotent seed script for SmartLib dummy data."""

import argparse
from datetime import datetime, timedelta, timezone
import os

import django
from django.db import transaction
from pathlib import Path
from django.conf import settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from smartlib.models import (  # noqa: E402
    Booking,
    BookingMember,
    Equipment,
    Floor,
    Librarian,
    MaintenancePeriod,
    Notification,
    Room,
    RoomEquipment,
    Setting,
    Student,
    User,
)

STUDENTS = [
    ("Nguyen Van An", "student1@student.hcmus.edu.vn", "24127106"),
    ("Tran Thi Binh", "student2@student.hcmus.edu.vn", "24127086"),
    ("Le Minh Chau", "student3@student.hcmus.edu.vn", "24127087"),
    ("Pham Quoc Dung", "student4@student.hcmus.edu.vn", "24127088"),
    ("Hoang Gia Han", "student5@student.hcmus.edu.vn", "24127089"),
    ("Vo Duc Khang", "student6@student.hcmus.edu.vn", "24127090"),
]

LIBRARIANS = [
    ("Library Admin A", "librarian1@hcmus.edu.vn", "LIB-001"),
    ("Library Admin B", "librarian2@hcmus.edu.vn", "LIB-002"),
]

EQUIPMENT_NAMES = ["TV", "Whiteboard", "Projector", "PC"]

FLOORS = [1, 2, 3, 4]

# (floor_number, room_number, capacity, status, description, equipment_list)
ROOMS = [
    (
        2,
        "01",
        6,
        Room.Status.ACTIVE,
        "Standard group study room near the east stairs.",
        ["TV", "Whiteboard"],
    ),
    (
        2,
        "02",
        4,
        Room.Status.ACTIVE,
        "Quiet small group discussion room.",
        ["Whiteboard"],
    ),
    (
        3,
        "03",
        8,
        Room.Status.ACTIVE,
        "Large collaboration room with presentation setup.",
        ["TV", "Projector", "Whiteboard"],
    ),
    (
        3,
        "04",
        6,
        Room.Status.ACTIVE,
        "Study room equipped with desktop workstation.",
        ["PC", "Whiteboard"],
    ),
    (
        3,
        "05",
        10,
        Room.Status.ACTIVE,
        "Seminar room (seeded with an upcoming maintenance window).",
        ["TV", "PC", "Whiteboard"],
    ),
    (
        3,
        "06",
        6,
        Room.Status.INACTIVE,
        "Temporarily disabled room for inventory testing.",
        ["Whiteboard"],
    ),
]


def clear_data() -> None:
    """Delete all SmartLib records in FK-safe order (respecting PROTECT)."""
    Notification.objects.all().delete()
    BookingMember.objects.all().delete()
    Booking.objects.all().delete()
    MaintenancePeriod.objects.all().delete()
    RoomEquipment.objects.all().delete()
    Room.objects.all().delete()
    Equipment.objects.all().delete()
    Floor.objects.all().delete()
    Student.objects.all().delete()
    Librarian.objects.all().delete()
    User.objects.all().delete()
    Setting.objects.all().delete()


def seed(reset: bool = False) -> None:
    """Create baseline SmartLib users, rooms, equipment, and settings."""
    with transaction.atomic():
        if reset:
            clear_data()
            print("Cleared existing SmartLib data.")

        # 1. Settings
        Setting.objects.get_or_create(
            setting_name="auto_approval_enabled",
            defaults={"setting_value": "false"},
        )

        # 2. Students (skip if student_code or email already exists)
        for full_name, email, student_code in STUDENTS:
            if Student.objects.filter(student_code=student_code).exists():
                print(f"Skipping student {student_code} (code already exists).")
                continue
            if User.objects.filter(email=email).exists():
                print(f"Skipping student {email} (email already exists).")
                continue

            user = User.objects.create(
                full_name=full_name,
                email=email,
                role=User.Role.STUDENT,
                is_active=True,
            )
            Student.objects.create(user=user, student_code=student_code)

        # 3. Librarians (skip if staff_code or email already exists)
        for full_name, email, staff_code in LIBRARIANS:
            if Librarian.objects.filter(staff_code=staff_code).exists():
                print(f"Skipping librarian {staff_code} (code already exists).")
                continue
            if User.objects.filter(email=email).exists():
                print(f"Skipping librarian {email} (email already exists).")
                continue

            user = User.objects.create(
                full_name=full_name,
                email=email,
                role=User.Role.LIBRARIAN,
                is_active=True,
            )
            Librarian.objects.create(user=user, staff_code=staff_code)

        # 4. Floors
        media_root = Path(
            getattr(settings, "MEDIA_ROOT", Path(__file__).resolve().parent / "media")
        )
        floor_plans_dir = media_root / "floor_plans"

        floors = {}
        for floor_number in FLOORS:
            plan_url = None
            for ext in ("png", "jpeg", "jpg"):
                candidate = floor_plans_dir / f"floor_{floor_number:02d}.{ext}"
                if candidate.is_file():
                    plan_url = f"/media/floor_plans/floor_{floor_number:02d}.{ext}"
                    break
            plan_url = plan_url or f"/media/floor_plans/floor_{floor_number:02d}.png"
            floor, created = Floor.objects.get_or_create(
                floor_number=floor_number,
                defaults={"floor_plan_url": plan_url},
            )
            if not created and plan_url and floor.floor_plan_url != plan_url:
                floor.floor_plan_url = plan_url
                floor.save(update_fields=["floor_plan_url"])

            floors[floor_number] = floor

        # 5. Equipment
        equipment_map = {}
        for eq_name in EQUIPMENT_NAMES:
            eq, _ = Equipment.objects.get_or_create(name=eq_name)
            equipment_map[eq_name] = eq

        # 6. Rooms & RoomEquipment
        rooms = {}
        for floor_num, room_num, capacity, status, desc, eq_list in ROOMS:
            room, _ = Room.objects.get_or_create(
                floor=floors[floor_num],
                room_number=room_num,
                defaults={
                    "capacity": capacity,
                    "status": status,
                    "description": desc,
                },
            )
            rooms[room_num] = room

            for eq_name in eq_list:
                RoomEquipment.objects.get_or_create(
                    room=room,
                    equipment=equipment_map[eq_name],
                )

        # 7. Sample Maintenance Period on Room 05 (tomorrow 10:00 - 12:00 UTC)
        tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
        m_start = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0)
        m_end = tomorrow.replace(hour=12, minute=0, second=0, microsecond=0)
        MaintenancePeriod.objects.get_or_create(
            room=rooms["05"],
            start_time=m_start,
            end_time=m_end,
            defaults={"reason": "Scheduled projector & AC maintenance"},
        )

    print(
        f"Seed complete: {Student.objects.count()} students, "
        f"{Librarian.objects.count()} librarians, "
        f"{Floor.objects.count()} floors, "
        f"{Room.objects.count()} rooms, "
        f"{Equipment.objects.count()} equipment types, "
        f"{MaintenancePeriod.objects.count()} maintenance periods."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed SmartLib database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete all existing SmartLib data before seeding.",
    )
    args = parser.parse_args()
    seed(reset=args.reset)


if __name__ == "__main__":
    main()
