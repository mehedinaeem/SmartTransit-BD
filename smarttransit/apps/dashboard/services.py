"""Passenger-home data boundary. Replace the demo provider with PostGIS later."""
from dataclasses import dataclass
from decimal import Decimal


class NearbyBusesUnavailable(Exception):
    """The provider could not supply a nearby-bus result."""


@dataclass(frozen=True)
class NearbyBus:
    vehicle_code: str
    origin: str
    destination: str
    distance_km: Decimal
    eta_minutes: int
    available_seats: int
    status: str = ""


@dataclass(frozen=True)
class NearbyBusesResult:
    buses: tuple[NearbyBus, ...]
    is_demo: bool = True
    source_label: str = "Demo preview"
    source_description: str = "Distances, arrival times and seat availability are sample data."


DEMO_BUSES = (
    NearbyBus("BUS-06", "JKKNIU", "Mymensingh", Decimal("1.2"), 6, 8, "Approaching"),
    NearbyBus("BUS-12", "Trishal", "Mymensingh", Decimal("2.8"), 12, 15),
    NearbyBus("BUS-19", "JKKNIU", "Netrokona", Decimal("4.1"), 18, 5),
)


def get_nearby_buses(*, query=""):
    """Filter the explicitly demo-only records; no distance calculation or ORM scan."""
    terms = query.casefold().split()
    buses = tuple(
        bus for bus in DEMO_BUSES
        if all(term in f"{bus.vehicle_code} {bus.origin} {bus.destination}".casefold() for term in terms)
    )
    return NearbyBusesResult(buses=buses)
