"""Forms for the student portal."""

from datetime import time

from django import forms
from django.utils import timezone

from smartlib.models import Equipment


class RoomSearchForm(forms.Form):
    """Validate room-search criteria."""

    date = forms.DateField(
        label="Date",
        initial=timezone.localdate,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    start_time = forms.TimeField(
        label="Start time",
        initial=time(8, 0),
        widget=forms.TimeInput(attrs={"type": "time"}),
    )
    end_time = forms.TimeField(
        label="End time",
        initial=time(10, 0),
        widget=forms.TimeInput(attrs={"type": "time"}),
    )
    capacity = forms.IntegerField(
        label="Minimum capacity",
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={"placeholder": "Any"}),
    )
    equipment = forms.ModelMultipleChoiceField(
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

        return cleaned_data
