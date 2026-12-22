"""PostgreSQL-backed SmartLib domain models for UC-01 through UC-16."""

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models
from django.db.models import F, Func, Q, Value
from django.db.models.functions import Now


class User(models.Model):
    """University account and role discriminator for UC-01 and BR-03."""

    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        LIBRARIAN = "LIBRARIAN", "Librarian"

    user_id = models.BigAutoField(primary_key=True, db_column="user_id")
    full_name = models.CharField(max_length=100)
    email = models.EmailField(max_length=254, unique=True)
    role = models.CharField(max_length=10, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(role__in=("STUDENT", "LIBRARIAN")),
                name="user_role_valid",
            )
        ]


class Student(models.Model):
    """Student profile and booking-member identity for UC-01, UC-03, and BR-03."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="student_profile",
    )
    student_code = models.CharField(max_length=20, unique=True)


class Librarian(models.Model):
    """Librarian profile for booking review and room administration in UC-07–UC-09."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="librarian_profile",
    )
    staff_code = models.CharField(max_length=20, unique=True)


class Floor(models.Model):
    """Library floor and floor-plan reference for UC-02 and UC-15."""

    floor_number = models.SmallIntegerField(primary_key=True)
    floor_plan_url = models.URLField(max_length=255, null=True, blank=True)


class Room(models.Model):
    """Bookable room inventory for UC-02, UC-08, and UC-09 under BR-04–BR-06."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"

    room_id = models.BigAutoField(primary_key=True)
    floor = models.ForeignKey(
        Floor,
        on_delete=models.PROTECT,
        related_name="rooms",
        db_column="floor_number",
    )
    room_number = models.CharField(max_length=10)
    capacity = models.SmallIntegerField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    description = models.TextField(null=True, blank=True)
    photo_url = models.URLField(max_length=255, null=True, blank=True)
    equipment = models.ManyToManyField(
        "Equipment",
        through="RoomEquipment",
        related_name="rooms",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("floor", "room_number"),
                name="room_floor_number_uniq",
            ),
            models.CheckConstraint(
                condition=Q(capacity__gt=0),
                name="room_capacity_positive",
            ),
            models.CheckConstraint(
                condition=Q(status__in=("ACTIVE", "INACTIVE")),
                name="room_status_valid",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "capacity"), name="room_status_capacity_idx")
        ]


class Equipment(models.Model):
    """Equipment catalog used by room search in UC-02."""

    equipment_id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=50, unique=True)


class RoomEquipment(models.Model):
    """Join row associating a room and equipment type for UC-02 and UC-08."""

    pk = models.CompositePrimaryKey("room", "equipment")
    room = models.ForeignKey(Room, on_delete=models.CASCADE)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE)

    class Meta:
        indexes = [models.Index(fields=("equipment",), name="room_equipment_equip_idx")]


class MaintenancePeriod(models.Model):
    """Room maintenance interval and cancellation context for UC-09 and BR-06."""

    maintenance_id = models.BigAutoField(primary_key=True)
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="maintenance_periods",
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="maintenance_end_after_start",
            )
        ]
        indexes = [
            models.Index(
                fields=("room", "start_time", "end_time"),
                name="maintenance_room_times_idx",
            )
        ]


class Booking(models.Model):
    """Reservation lifecycle and time interval for UC-03–UC-07 and UC-10–UC-16."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"
        CANCELLED_BY_LIBRARY = "CANCELLED_BY_LIBRARY", "Cancelled by library"
        COMPLETED = "COMPLETED", "Completed"

    booking_id = models.BigAutoField(primary_key=True)
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="bookings")
    representative = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="represented_bookings",
        db_column="representative_id",
    )
    reviewed_by = models.ForeignKey(
        Librarian,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_bookings",
        db_column="reviewed_by",
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    purpose = models.CharField(max_length=255, null=True, blank=True)
    member_count = models.SmallIntegerField()
    status = models.CharField(
        max_length=25,
        choices=Status.choices,
        default=Status.PENDING,
    )
    status_reason = models.TextField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=Now())
    updated_at = models.DateTimeField(db_default=Now())
    members = models.ManyToManyField(
        Student,
        through="BookingMember",
        related_name="bookings",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="booking_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(member_count__gte=1),
                name="booking_member_count_positive",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=(
                        "PENDING",
                        "APPROVED",
                        "REJECTED",
                        "CANCELLED",
                        "CANCELLED_BY_LIBRARY",
                        "COMPLETED",
                    )
                ),
                name="booking_status_valid",
            ),
            ExclusionConstraint(
                name="booking_no_active_room_overlap",
                expressions=(
                    (F("room"), RangeOperators.EQUAL),
                    (
                        Func(
                            F("start_time"),
                            F("end_time"),
                            Value("[)"),
                            function="TSTZRANGE",
                            output_field=DateTimeRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ),
                condition=Q(status__in=("PENDING", "APPROVED")),
            ),
        ]
        indexes = [
            models.Index(
                fields=("representative", "-start_time"),
                name="booking_rep_start_idx",
            ),
            models.Index(
                fields=("created_at",),
                condition=Q(status="PENDING"),
                name="booking_pending_created_idx",
            ),
        ]


class BookingMember(models.Model):
    """Student participant relation for booking quotas and validation under BR-01–BR-03."""

    pk = models.CompositePrimaryKey("booking", "student")
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE)
    student = models.ForeignKey(Student, on_delete=models.PROTECT)

    class Meta:
        indexes = [models.Index(fields=("student",), name="booking_member_student_idx")]


class Setting(models.Model):
    """Key-value system setting for approval behavior in UC-11 and UC-12."""

    setting_name = models.CharField(max_length=50, primary_key=True)
    setting_value = models.CharField(max_length=255)


class Notification(models.Model):
    """Transactional email outbox record for UC-03, UC-06, UC-07, UC-09, UC-13, and BR-06."""

    class Type(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"
        MAINTENANCE_CANCELLED = "MAINTENANCE_CANCELLED", "Maintenance cancelled"

    class Status(models.TextChoices):
        NOT_SENT = "NOT_SENT", "Not sent"
        SENT = "SENT", "Sent"

    notification_id = models.BigAutoField(primary_key=True)
    booking = models.ForeignKey(
        Booking,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    recipient_email = models.EmailField(max_length=254)
    type = models.CharField(max_length=30, choices=Type.choices)
    message = models.TextField()
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.NOT_SENT,
    )
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=("NOT_SENT", "SENT")),
                name="notification_status_valid",
            )
        ]
