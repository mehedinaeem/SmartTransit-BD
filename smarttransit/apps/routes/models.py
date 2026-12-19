"""Route descriptions and spatially indexed ordered stops."""
from django.contrib.gis.db import models
from django.core.validators import MinValueValidator
from django.db.models.functions import Lower

from .validators import validate_wgs84_point


class Route(models.Model):
    name = models.CharField(max_length=150)
    origin = models.CharField(max_length=200)
    destination = models.CharField(max_length=200)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "pk"]
        indexes = [models.Index(fields=["active", "name"], name="route_active_name_idx")]
        constraints = [models.UniqueConstraint(
            Lower("name"), Lower("origin"), Lower("destination"),
            name="route_description_ci_unique",
        )]

    def __str__(self):
        return self.name


class Stop(models.Model):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="stops")
    name = models.CharField(max_length=150)
    location = models.PointField(
        srid=4326, geography=True, spatial_index=True, validators=[validate_wgs84_point],
    )
    sequence = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["route_id", "sequence"]
        constraints = [
            models.UniqueConstraint(fields=["route", "sequence"], name="stop_route_sequence_unique"),
            models.CheckConstraint(condition=models.Q(sequence__gte=1), name="stop_sequence_positive"),
        ]

    def __str__(self):
        return f"{self.route.name} / {self.sequence}: {self.name}"
