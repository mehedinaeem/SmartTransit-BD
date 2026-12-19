"""Coordinate validation only; geographic distance belongs in PostGIS."""
from math import isfinite

from django.contrib.gis.geos import Point
from django.core.exceptions import ValidationError


def validate_wgs84_point(value):
    if (
        not isinstance(value, Point) or value.empty or value.hasz
        or value.srid not in (None, 4326)
        or not isfinite(value.x) or not isfinite(value.y)
        or not -180 <= value.x <= 180 or not -90 <= value.y <= 90
    ):
        raise ValidationError("Use a finite two-dimensional WGS84 point in longitude, latitude order.")
