from datetime import UTC, datetime, timedelta

from django.conf import settings
from rest_framework import serializers

INTERVAL_CHOICES = (10, 25, 50)
MAX_LOAD_LB = 80_000


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=200)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class TripRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"],
        default_timezone=None,
        help_text="Wall-clock time at the origin, without a UTC offset (e.g. 2026-12-03T08:00).",
    )
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=INTERVAL_CHOICES)

    def validate_departure(self, value: datetime) -> datetime:
        if value.tzinfo is not None:
            value = value.replace(tzinfo=None)
        # Cheap sanity check before any API call; the exact check (in the
        # origin's time zone) happens in the planner. +/-14 h covers every zone.
        now = datetime.now(UTC).replace(tzinfo=None)
        if value < now - timedelta(hours=15):
            raise serializers.ValidationError("Departure time is in the past.")
        if value > now + timedelta(days=settings.MAX_DEPARTURE_DAYS_AHEAD, hours=15):
            raise serializers.ValidationError(
                f"Departure must be within {settings.MAX_DEPARTURE_DAYS_AHEAD} days (forecast horizon)."
            )
        return value
