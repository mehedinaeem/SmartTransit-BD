"""Validation at GPS model boundaries."""
from datetime import datetime

from django.core.exceptions import ValidationError
from django.utils import timezone


def validate_aware_timestamp(value):
    if not isinstance(value, datetime) or timezone.is_naive(value):
        raise ValidationError("Use a timezone-aware timestamp with an explicit UTC offset.")
