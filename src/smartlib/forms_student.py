"""Forms for the student portal."""

from datetime import datetime, time

from django import forms
from django.utils import timezone

from smartlib.models import Equipment, Room, Student, User
from smartlib.services.booking_service import CLOSE_TIME, OPEN_TIME


class EquipmentChoiceField(forms.ModelMultipleChoiceField):
    """Display equipment names in checkbox labels."""

    def label_from_instance(self, equipment):
        return equipment.name


class RoomSearchForm(forms.Form):
    """Validate room-search criteria."""

    date = forms.DateField(
        label="Date",
        initial=timezone.localdate,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    start_time = forms.TimeField(
        label="Start time",
        initial=time(8, 0),
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )
    end_time = forms.TimeField(
        label="End time",
        initial=time(10, 0),
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
    )
    capacity = forms.IntegerField(
        label="Minimum capacity",
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={"placeholder": "Any"}),
    )
    equipment = EquipmentChoiceField(
        label="Equipment",
        queryset=Equipment.objects.order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def clean(self):
        """Require the end time to follow the start time."""
        cleaned_data = super().clean()
        start = cleaned_data.get("start_time")
        end = cleaned_data.get("end_time")

        if start and end and start >= end:
            self.add_error(
                "end_time",
                "End time must be later than start time.",
            )

        if start and end and start < end:
            if start < OPEN_TIME or end > CLOSE_TIME:
                self.add_error(
                    None,
                    "Bookings are only allowed within official library operating "
                    "hours (08:00–17:00).",
                )

        return cleaned_data


class RoomChoiceField(forms.ModelChoiceField):
    """Display a readable room label."""

    def label_from_instance(self, room):
        return f"Room {room.room_number} — {room.capacity} people"


class BookingCreateForm(RoomSearchForm):
    """Validate booking input before calling the booking service."""

    # These search-only fields are not used in the booking form.
    capacity = None
    equipment = None

    room = RoomChoiceField(
        label="Room",
        queryset=Room.objects.filter(
            status=Room.Status.ACTIVE
        ).order_by("floor_id", "room_number"),
    )
    member_codes = forms.CharField(
        label="Other members' student IDs",
        required=False,
        max_length=1000,
        help_text=(
            "Separate IDs with commas. You are included automatically. "
            "Leave blank if booking for yourself."
        ),
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    purpose = forms.CharField(
        label="Purpose",
        max_length=255,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def clean_member_codes(self):
        """Resolve student codes and reject invalid or duplicate members."""
        raw = self.cleaned_data.get("member_codes", "")
        codes = [
            code.strip()
            for code in raw.replace("\n", ",").split(",")
            if code.strip()
        ]

        if len(codes) != len(set(codes)):
            raise forms.ValidationError(
                "Each student ID must appear only once."
            )

        members = list(
            Student.objects.select_related("user").filter(
                student_code__in=codes,
                user__is_active=True,
                user__role=User.Role.STUDENT,
            )
        )

        if len(members) != len(codes):
            raise forms.ValidationError(
                "One or more student IDs are invalid or inactive."
            )

        return members

    def clean(self):
        """Reject a booking whose start time has already passed."""
        cleaned_data = super().clean()
        date = cleaned_data.get("date")
        start = cleaned_data.get("start_time")

        if date and start:
            starts_at = timezone.make_aware(
                datetime.combine(date, start)
            )
            if starts_at <= timezone.now():
                self.add_error(
                    "start_time",
                    "Please choose a future date and time.",
                )

        return cleaned_data


class BookingCancelForm(forms.Form):
    """Collect an optional cancellation reason."""

    reason = forms.CharField(
        label="Reason",
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class BookingRescheduleForm(BookingCreateForm):
    """Reuse booking date/time validation for rescheduling."""

    room = None
    member_codes = None
    purpose = None
