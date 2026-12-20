"""Development/demo transit data centered on Mymensingh (24.7471, 90.4203).

Used only when backend database tables have no records yet. All view responses
using this module set `is_demo_data = True` and automatically prefer real
PostgreSQL/PostGIS records once seeded.
"""
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone


MYMENSINGH_CENTER = [24.7471, 90.4203]

# Real Mymensingh city and regional corridor stop coordinates.
ROUTE_STOPS = {
    "mymensingh-trishal": [
        {"name": "Mymensingh Town Hall", "sequence": 1, "latitude": 24.7471, "longitude": 90.4203},
        {"name": "Charpara", "sequence": 2, "latitude": 24.7365, "longitude": 90.4165},
        {"name": "Maskanda", "sequence": 3, "latitude": 24.7250, "longitude": 90.4128},
        {"name": "Churkhai", "sequence": 4, "latitude": 24.6912, "longitude": 90.4150},
        {"name": "Bailor", "sequence": 5, "latitude": 24.6420, "longitude": 90.4025},
        {"name": "Trishal", "sequence": 6, "latitude": 24.5827, "longitude": 90.3945},
    ],
    "mymensingh-bau": [
        {"name": "Mymensingh Town Hall", "sequence": 1, "latitude": 24.7471, "longitude": 90.4203},
        {"name": "Ganginarpar", "sequence": 2, "latitude": 24.7538, "longitude": 90.4068},
        {"name": "Station Road", "sequence": 3, "latitude": 24.7520, "longitude": 90.4125},
        {"name": "Kewatkhali", "sequence": 4, "latitude": 24.7358, "longitude": 90.4255},
        {"name": "BAU Campus", "sequence": 5, "latitude": 24.7244, "longitude": 90.4372},
    ],
    "mymensingh-netrokona": [
        {"name": "Mymensingh", "sequence": 1, "latitude": 24.7471, "longitude": 90.4203},
        {"name": "Patgudam Bridge", "sequence": 2, "latitude": 24.7489, "longitude": 90.4310},
        {"name": "Shambhuganj", "sequence": 3, "latitude": 24.7565, "longitude": 90.4495},
        {"name": "Gouripur", "sequence": 4, "latitude": 24.7590, "longitude": 90.5730},
        {"name": "Netrokona", "sequence": 5, "latitude": 24.8835, "longitude": 90.7279},
    ],
    "mymensingh-muktagachha": [
        {"name": "Mymensingh Town Hall", "sequence": 1, "latitude": 24.7471, "longitude": 90.4203},
        {"name": "Kachari", "sequence": 2, "latitude": 24.7568, "longitude": 90.4018},
        {"name": "Rahamatpur Bypass", "sequence": 3, "latitude": 24.7605, "longitude": 90.3690},
        {"name": "Muktagachha", "sequence": 4, "latitude": 24.7642, "longitude": 90.2564},
    ],
}

REGIONAL_ROUTE_LABELS = {
    "mymensingh-trishal": ("Mymensingh", "Trishal", "Mymensingh–Trishal Shuttle 01"),
    "mymensingh-bau": ("Town Hall", "BAU Campus", "City Loop 02"),
    "mymensingh-netrokona": ("Mymensingh", "Netrokona", "Mymensingh–Netrokona Express"),
    "mymensingh-muktagachha": ("Mymensingh", "Muktagachha", "West Corridor 04"),
}


def get_demo_fleet():
    now = timezone.now()
    return [
        {
            "id": "BUS-06",
            "trip_id": 1,
            "vehicle_code": "BUS-06",
            "registration_number": "MYM-BA-11-4026",
            "route_key": "mymensingh-trishal",
            "route_name": "Mymensingh–Trishal Shuttle 01",
            "origin": "Mymensingh",
            "destination": "Trishal",
            "status": "ON_ROUTE",
            "status_label": "On Route",
            "badge_tone": "success",
            "fleet_status": "IN_SERVICE",
            "distance_km": 1.2,
            "eta_minutes": 6,
            "speed_kmh": 32,
            "heading": 192,
            "latitude": 24.7365,
            "longitude": 90.4165,
            "capacity": 40,
            "occupied_seats": 32,
            "reserved_seats": 2,
            "available_seats": 8,
            "fare": Decimal("40.00"),
            "next_stop": "Maskanda",
            "approach_label": "Approaching",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 3,
            "gnss": "3D Fix (GPS+BDS)",
            "satellites": 11,
            "hdop": "0.92",
            "last_update": now - timedelta(seconds=3),
            "departure_time": now - timedelta(minutes=14),
            "expected_arrival_time": now + timedelta(minutes=28),
            "progress": [
                {"name": "Mymensingh Town Hall", "status": "Completed", "state": "completed", "time": "08:30 AM"},
                {"name": "Charpara", "status": "Completed", "state": "completed", "time": "08:37 AM"},
                {"name": "Maskanda", "status": "Next Stop", "state": "current", "time": "ETA 6 min"},
                {"name": "Churkhai", "status": "Upcoming", "state": "upcoming", "time": "08:54 AM"},
                {"name": "Trishal", "status": "Destination", "state": "destination", "time": "09:12 AM"},
            ],
        },
        {
            "id": "BUS-12",
            "trip_id": 2,
            "vehicle_code": "BUS-12",
            "registration_number": "MYM-BA-11-4092",
            "route_key": "mymensingh-bau",
            "route_name": "City Loop 02",
            "origin": "Town Hall",
            "destination": "BAU Campus",
            "status": "ON_ROUTE",
            "status_label": "On Route",
            "badge_tone": "success",
            "fleet_status": "IN_SERVICE",
            "distance_km": 1.8,
            "eta_minutes": 8,
            "speed_kmh": 28,
            "heading": 145,
            "latitude": 24.7445,
            "longitude": 90.4215,
            "capacity": 40,
            "occupied_seats": 25,
            "reserved_seats": 3,
            "available_seats": 15,
            "fare": Decimal("25.00"),
            "next_stop": "Kewatkhali",
            "approach_label": "On Route",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 5,
            "gnss": "3D Fix (GPS+GLO)",
            "satellites": 10,
            "hdop": "1.05",
            "last_update": now - timedelta(seconds=5),
            "departure_time": now - timedelta(minutes=11),
            "expected_arrival_time": now + timedelta(minutes=14),
            "progress": [
                {"name": "Mymensingh Town Hall", "status": "Completed", "state": "completed", "time": "08:32 AM"},
                {"name": "Ganginarpar", "status": "Completed", "state": "completed", "time": "08:38 AM"},
                {"name": "Kewatkhali", "status": "Next Stop", "state": "current", "time": "ETA 8 min"},
                {"name": "BAU Campus", "status": "Destination", "state": "destination", "time": "08:55 AM"},
            ],
        },
        {
            "id": "BUS-19",
            "trip_id": 3,
            "vehicle_code": "BUS-19",
            "registration_number": "MYM-BA-14-1189",
            "route_key": "mymensingh-netrokona",
            "route_name": "Mymensingh–Netrokona Express",
            "origin": "Mymensingh",
            "destination": "Netrokona",
            "status": "ON_ROUTE",
            "status_label": "On Route",
            "badge_tone": "success",
            "fleet_status": "IN_SERVICE",
            "distance_km": 3.4,
            "eta_minutes": 14,
            "speed_kmh": 39,
            "heading": 64,
            "latitude": 24.7565,
            "longitude": 90.4495,
            "capacity": 40,
            "occupied_seats": 35,
            "reserved_seats": 2,
            "available_seats": 5,
            "fare": Decimal("75.00"),
            "next_stop": "Gouripur",
            "approach_label": "On Route",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 8,
            "gnss": "3D Fix (GPS)",
            "satellites": 9,
            "hdop": "1.18",
            "last_update": now - timedelta(seconds=8),
            "departure_time": now - timedelta(minutes=20),
            "expected_arrival_time": now + timedelta(minutes=52),
            "progress": [
                {"name": "Mymensingh", "status": "Completed", "state": "completed", "time": "08:20 AM"},
                {"name": "Patgudam Bridge", "status": "Completed", "state": "completed", "time": "08:29 AM"},
                {"name": "Shambhuganj", "status": "Completed", "state": "completed", "time": "08:36 AM"},
                {"name": "Gouripur", "status": "Next Stop", "state": "current", "time": "ETA 14 min"},
                {"name": "Netrokona", "status": "Destination", "state": "destination", "time": "09:30 AM"},
            ],
        },
        {
            "id": "BUS-03",
            "trip_id": 4,
            "vehicle_code": "BUS-03",
            "registration_number": "MYM-BA-11-3914",
            "route_key": "mymensingh-trishal",
            "route_name": "Mymensingh–Trishal Shuttle 01",
            "origin": "Mymensingh",
            "destination": "Trishal",
            "status": "DELAYED",
            "status_label": "Delayed",
            "badge_tone": "warning",
            "fleet_status": "IN_SERVICE",
            "distance_km": 4.9,
            "eta_minutes": 19,
            "speed_kmh": 14,
            "heading": 185,
            "latitude": 24.6960,
            "longitude": 90.4152,
            "capacity": 40,
            "occupied_seats": 37,
            "reserved_seats": 1,
            "available_seats": 3,
            "fare": Decimal("40.00"),
            "next_stop": "Churkhai",
            "approach_label": "Delayed",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 12,
            "gnss": "3D Fix (GPS+BDS)",
            "satellites": 8,
            "hdop": "1.34",
            "last_update": now - timedelta(seconds=12),
            "departure_time": now - timedelta(minutes=29),
            "expected_arrival_time": now + timedelta(minutes=21),
            "progress": [
                {"name": "Mymensingh Town Hall", "status": "Completed", "state": "completed", "time": "08:15 AM"},
                {"name": "Maskanda", "status": "Completed", "state": "completed", "time": "08:27 AM"},
                {"name": "Churkhai", "status": "Next Stop", "state": "current", "time": "Delayed +8 min"},
                {"name": "Trishal", "status": "Destination", "state": "destination", "time": "09:10 AM"},
            ],
        },
        {
            "id": "BUS-08",
            "trip_id": 5,
            "vehicle_code": "BUS-08",
            "registration_number": "MYM-BA-12-2208",
            "route_key": "mymensingh-muktagachha",
            "route_name": "West Corridor 04",
            "origin": "Mymensingh",
            "destination": "Muktagachha",
            "status": "STOPPED",
            "status_label": "Stopped",
            "badge_tone": "info",
            "fleet_status": "AVAILABLE",
            "distance_km": 2.9,
            "eta_minutes": 11,
            "speed_kmh": 0,
            "heading": 278,
            "latitude": 24.7595,
            "longitude": 90.3820,
            "capacity": 40,
            "occupied_seats": 18,
            "reserved_seats": 4,
            "available_seats": 18,
            "fare": Decimal("45.00"),
            "next_stop": "Rahamatpur Bypass",
            "approach_label": "At Stop",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 15,
            "gnss": "3D Fix (GPS)",
            "satellites": 10,
            "hdop": "0.98",
            "last_update": now - timedelta(seconds=15),
            "departure_time": now - timedelta(minutes=10),
            "expected_arrival_time": now + timedelta(minutes=35),
            "progress": [
                {"name": "Mymensingh Town Hall", "status": "Completed", "state": "completed", "time": "08:35 AM"},
                {"name": "Kachari", "status": "Completed", "state": "completed", "time": "08:40 AM"},
                {"name": "Rahamatpur Bypass", "status": "Next Stop", "state": "current", "time": "Boarding"},
                {"name": "Muktagachha", "status": "Destination", "state": "destination", "time": "09:15 AM"},
            ],
        },
        {
            "id": "BUS-21",
            "trip_id": 6,
            "vehicle_code": "BUS-21",
            "registration_number": "MYM-BA-15-0521",
            "route_key": "mymensingh-trishal",
            "route_name": "Mymensingh–Trishal Shuttle 01",
            "origin": "Mymensingh",
            "destination": "Trishal",
            "status": "OFFLINE",
            "status_label": "Offline",
            "badge_tone": "danger",
            "fleet_status": "MAINTENANCE",
            "distance_km": 2.4,
            "eta_minutes": None,
            "speed_kmh": 0,
            "heading": 0,
            "latitude": 24.7250,
            "longitude": 90.4128,
            "capacity": 40,
            "occupied_seats": 0,
            "reserved_seats": 0,
            "available_seats": 0,
            "fare": Decimal("40.00"),
            "next_stop": "Maskanda Depot",
            "approach_label": "Offline",
            "gps_status": "GPS Lost",
            "gps_tone": "danger",
            "gps_age_seconds": 940,
            "gnss": "No Fix",
            "satellites": 0,
            "hdop": "—",
            "last_update": now - timedelta(minutes=15, seconds=40),
            "departure_time": now + timedelta(hours=2),
            "expected_arrival_time": now + timedelta(hours=3),
            "progress": [],
        },
    ]


def get_demo_bus(identifier):
    key = str(identifier).strip().upper()
    fleet = get_demo_fleet()
    for bus in fleet:
        if bus["vehicle_code"].upper() == key or str(bus["trip_id"]) == key:
            return bus
    return fleet[0]


def get_demo_routes():
    fleet = get_demo_fleet()
    return [
        {
            "id": 1,
            "code": "RT-01",
            "name": "Mymensingh–Trishal Shuttle 01",
            "origin": "Mymensingh",
            "destination": "Trishal",
            "distance_km": "20.4 km",
            "duration": "38 min",
            "fare": Decimal("40.00"),
            "frequency": "Every 15 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["mymensingh-trishal"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-06", "BUS-03")],
            "available_seats": 11,
        },
        {
            "id": 2,
            "code": "RT-02",
            "name": "City Loop 02",
            "origin": "Town Hall",
            "destination": "BAU Campus",
            "distance_km": "6.5 km",
            "duration": "22 min",
            "fare": Decimal("25.00"),
            "frequency": "Every 12 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["mymensingh-bau"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-12",)],
            "available_seats": 15,
        },
        {
            "id": 3,
            "code": "RT-03",
            "name": "Mymensingh–Netrokona Express",
            "origin": "Mymensingh",
            "destination": "Netrokona",
            "distance_km": "42.5 km",
            "duration": "1 hr 10 min",
            "fare": Decimal("75.00"),
            "frequency": "Every 30 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["mymensingh-netrokona"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-19",)],
            "available_seats": 5,
        },
        {
            "id": 4,
            "code": "RT-04",
            "name": "West Corridor 04",
            "origin": "Mymensingh",
            "destination": "Muktagachha",
            "distance_km": "17.8 km",
            "duration": "35 min",
            "fare": Decimal("45.00"),
            "frequency": "Every 20 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["mymensingh-muktagachha"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-08",)],
            "available_seats": 18,
        },
    ]


def build_demo_seat_states(trip_id=1, vehicle_code="BUS-06", fare=Decimal("40.00"), mode="passenger"):
    """Build a realistic 40-seat (10 rows x 4 seats: A1-J4) state table."""
    row_letters = "ABCDEFGHIJ"
    if mode == "operator" and vehicle_code == "BUS-06":
        available_codes = {"B3", "C4", "E2", "F3", "G1", "H4", "I2"}
        reserved_codes = {"D2", "G4"}
        blocked_codes = set()
    elif vehicle_code == "BUS-12":
        available_codes = {"A3", "A4", "B3", "C2", "C3", "D1", "D4", "E3", "F1", "F4", "G2", "H1", "H3", "I4", "J1"}
        reserved_codes = {"B1", "E2", "G4"}
        blocked_codes = {"J4"}
    elif vehicle_code == "BUS-19":
        available_codes = {"B3", "D4", "G2", "I1", "J3"}
        reserved_codes = {"C2", "F4"}
        blocked_codes = {"J4"}
    else:
        available_codes = {"B3", "C4", "D2", "E3", "F2", "G4", "H3", "I2"}
        reserved_codes = {"A4", "F3"}
        blocked_codes = {"J3", "J4"}

    seat_states = []
    seat_id = 100 * int(trip_id)
    for row_idx, letter in enumerate(row_letters, start=1):
        for col_idx in range(1, 5):
            seat_id += 1
            code = f"{letter}{col_idx}"
            if code in blocked_codes:
                state = "BLOCKED"
            elif code in available_codes:
                state = "AVAILABLE"
            elif code in reserved_codes:
                state = "RESERVED"
            else:
                state = "OCCUPIED"
            seat_states.append({
                "seat_id": seat_id,
                "seat_code": code,
                "row": row_idx,
                "column": col_idx,
                "final_state": state,
                "fare": fare,
            })
    return seat_states


def get_demo_tracking_snapshot():
    now = timezone.now()
    fleet = get_demo_fleet()
    buses = []
    for bus in fleet:
        stops = ROUTE_STOPS.get(bus["route_key"], [])
        buses.append({
            "vehicle_id": bus["vehicle_code"],
            "trip_id": bus["trip_id"],
            "bus_url": f"/app/bus/{bus['vehicle_code']}/",
            "seats_url": f"/app/trip/{bus['trip_id']}/seats/",
            "registration": bus["registration_number"],
            "status": bus["status"],
            "status_label": bus["status_label"],
            "eta_minutes": bus["eta_minutes"],
            "available_seats": bus["available_seats"],
            "occupied_seats": bus["occupied_seats"],
            "capacity": bus["capacity"],
            "next_stop": bus["next_stop"],
            "gnss": bus["gnss"],
            "satellites": bus["satellites"],
            "hdop": bus["hdop"],
            "route": {
                "name": bus["route_name"],
                "origin": bus["origin"],
                "destination": bus["destination"],
                "stops": stops,
            },
            "position": {
                "type": "vehicle.location",
                "vehicle_id": bus["vehicle_code"],
                "latitude": bus["latitude"],
                "longitude": bus["longitude"],
                "speed": bus["speed_kmh"],
                "heading": bus["heading"],
                "gps_fix": bus["status"] != "OFFLINE",
                "timestamp": bus["last_update"].isoformat(),
                "received_at": bus["last_update"].isoformat(),
            },
        })
    return {
        "buses": buses,
        "center": MYMENSINGH_CENTER,
        "zoom": 12,
        "stale_after_seconds": settings.GPS_STALE_AFTER_SECONDS,
        "server_time": now.isoformat(),
        "tile_url": settings.MAP_TILE_URL,
        "tile_attribution": settings.MAP_TILE_ATTRIBUTION,
        "is_demo_data": True,
    }


def get_demo_tickets(passenger_name="Naeem"):
    now = timezone.now()
    return [
        {
            "reference": "STB-2026-84K2P",
            "vehicle_code": "BUS-06",
            "origin": "Mymensingh",
            "destination": "Trishal",
            "route_name": "Mymensingh–Trishal Shuttle 01",
            "passenger_name": passenger_name,
            "phone": "+880 1712-458901",
            "email": "naeem@smarttransit.bd",
            "seat_code": "B3",
            "departure_time": now + timedelta(minutes=20),
            "fare": Decimal("40.00"),
            "status": "CONFIRMED",
            "status_display": "Confirmed",
            "badge_tone": "success",
            "payment_method": "bKash",
            "is_demo": True,
        },
        {
            "reference": "STB-2026-71M9Q",
            "vehicle_code": "BUS-12",
            "origin": "Town Hall",
            "destination": "BAU Campus",
            "route_name": "City Loop 02",
            "passenger_name": passenger_name,
            "phone": "+880 1712-458901",
            "email": "naeem@smarttransit.bd",
            "seat_code": "D1",
            "departure_time": now - timedelta(days=1, hours=3),
            "fare": Decimal("25.00"),
            "status": "COMPLETED",
            "status_display": "Completed",
            "badge_tone": "neutral",
            "payment_method": "Nagad",
            "is_demo": True,
        },
    ]


def get_demo_community_updates():
    now = timezone.now()
    return [
        {
            "id": "UPD-104",
            "category": "Traffic",
            "tone": "warning",
            "route": "Mymensingh → Trishal",
            "location": "Churkhai Crossing",
            "summary": "Moderate highway congestion near Churkhai market causing 6–8 min delays for southbound buses.",
            "reported_at": now - timedelta(minutes=11),
            "source": "Verified Passenger Report",
            "status": "Active",
            "vehicle_code": "BUS-03",
        },
        {
            "id": "UPD-103",
            "category": "Delay",
            "tone": "warning",
            "route": "Mymensingh → Netrokona",
            "location": "Shambhuganj Bridge",
            "summary": "Toll queue at Shambhuganj Bridge adding ~10 minutes to inter-district departure windows.",
            "reported_at": now - timedelta(minutes=28),
            "source": "Operations Advisory",
            "status": "Monitoring",
            "vehicle_code": "BUS-19",
        },
        {
            "id": "UPD-102",
            "category": "Crowding",
            "tone": "info",
            "route": "Town Hall → BAU Campus",
            "location": "Ganginarpar",
            "summary": "Peak morning student boarding complete; BUS-12 departed with 15 seats still available.",
            "reported_at": now - timedelta(minutes=42),
            "source": "Operations Advisory",
            "status": "Resolved",
            "vehicle_code": "BUS-12",
        },
        {
            "id": "UPD-101",
            "category": "Lost & Found",
            "tone": "neutral",
            "route": "Mymensingh → Trishal",
            "location": "Maskanda Terminal",
            "summary": "Navy laptop sleeve turned in at Mymensingh Maskanda dispatch desk. Reference #LF-208.",
            "reported_at": now - timedelta(hours=2),
            "source": "Terminal Desk",
            "status": "Open",
            "vehicle_code": "BUS-06",
        },
    ]


COMMUNITY_CATEGORIES = [
    "Traffic",
    "Delay",
    "Crowding",
    "Safety",
    "Road Block",
    "Lost & Found",
    "Complaint",
]


def get_demo_alerts():
    now = timezone.now()
    return [
        {
            "id": "ALT-309",
            "type": "GPS Lost",
            "vehicle_code": "BUS-21",
            "route": "Mymensingh → Trishal",
            "severity": "Critical",
            "severity_key": "critical",
            "status": "Open",
            "status_key": "open",
            "message": "No GNSS telemetry packet received for 15 min 40 sec. Last position at Maskanda Depot.",
            "created_at": now - timedelta(minutes=15),
            "device": "GPS-SIM7600-21",
        },
        {
            "id": "ALT-308",
            "type": "High Occupancy",
            "vehicle_code": "BUS-03",
            "route": "Mymensingh → Trishal",
            "severity": "Warning",
            "severity_key": "warning",
            "status": "Open",
            "status_key": "open",
            "message": "Cabin occupancy reached 92.5% (37 / 40 seats) approaching Churkhai Crossing.",
            "created_at": now - timedelta(minutes=9),
            "device": "RPI-CAM-03",
        },
        {
            "id": "ALT-307",
            "type": "Device Offline",
            "vehicle_code": "BUS-21",
            "route": "Mymensingh → Trishal",
            "severity": "Critical",
            "severity_key": "critical",
            "status": "Acknowledged",
            "status_key": "acknowledged",
            "message": "Raspberry Pi edge node heartbeat timed out during maintenance window.",
            "created_at": now - timedelta(minutes=34),
            "device": "RPI-CAM-21",
        },
        {
            "id": "ALT-306",
            "type": "High Occupancy",
            "vehicle_code": "BUS-19",
            "route": "Mymensingh → Netrokona",
            "severity": "Warning",
            "severity_key": "warning",
            "status": "Acknowledged",
            "status_key": "acknowledged",
            "message": "Occupancy at 87.5% (35 / 40 seats) departing Shambhuganj Bridge.",
            "created_at": now - timedelta(minutes=48),
            "device": "RPI-CAM-19",
        },
        {
            "id": "ALT-305",
            "type": "GPS Lost",
            "vehicle_code": "BUS-06",
            "route": "Mymensingh → Trishal",
            "severity": "Info",
            "severity_key": "info",
            "status": "Resolved",
            "status_key": "resolved",
            "message": "Brief GNSS signal drop (28 sec) near Charpara intersection automatically recovered.",
            "created_at": now - timedelta(hours=2, minutes=12),
            "device": "GPS-SIM7600-06",
        },
    ]


def get_demo_analytics():
    return {
        "has_data": True,
        "summary": [
            {"label": "Avg Daily Passengers", "value": "1,482", "delta": "+8.4% vs last week"},
            {"label": "Peak Hour Occupancy", "value": "88.2%", "delta": "08:00–09:00 AM"},
            {"label": "Active Fleet Utilization", "value": "83.3%", "delta": "5 of 6 vehicles on service"},
            {"label": "On-Time Adherence", "value": "91.4%", "delta": "4 Mymensingh corridors"},
        ],
        "passengers_by_hour": {
            "labels": ["06:00", "07:00", "08:00", "09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
            "values": [64, 148, 265, 212, 134, 98, 115, 142, 168, 195, 228, 174],
        },
        "occupancy_by_route": {
            "labels": ["Mymensingh → Trishal", "Town Hall → BAU Campus", "Mymensingh → Netrokona", "Mymensingh → Muktagachha"],
            "values": [84, 71, 88, 56],
        },
        "vehicle_utilization": {
            "labels": ["BUS-06", "BUS-12", "BUS-19", "BUS-03", "BUS-08", "BUS-21"],
            "values": [92, 86, 89, 84, 68, 18],
        },
        "bookings_over_time": {
            "labels": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "values": [312, 348, 365, 391, 210, 276, 384],
        },
        "popular_routes": [
            {"route": "Mymensingh → Trishal", "trips": 28, "passengers": 694, "avg_occupancy": 84, "revenue": "৳ 27,760"},
            {"route": "Town Hall → BAU Campus", "trips": 22, "passengers": 412, "avg_occupancy": 71, "revenue": "৳ 10,300"},
            {"route": "Mymensingh → Netrokona", "trips": 12, "passengers": 248, "avg_occupancy": 88, "revenue": "৳ 18,600"},
            {"route": "Mymensingh → Muktagachha", "trips": 10, "passengers": 128, "avg_occupancy": 56, "revenue": "৳ 5,760"},
        ],
    }


def get_demo_devices():
    now = timezone.now()
    return [
        {"identifier": "GPS-SIM7600-06", "vehicle_code": "BUS-06", "type": "GPS Tracker", "status": "Online", "tone": "success", "last_seen": now - timedelta(seconds=3), "firmware": "v2.4.1"},
        {"identifier": "RPI-CAM-06", "vehicle_code": "BUS-06", "type": "Raspberry Pi", "status": "Integration In Progress", "tone": "warning", "last_seen": now - timedelta(seconds=18), "firmware": "edge-0.9-rc2"},
        {"identifier": "GPS-SIM7600-12", "vehicle_code": "BUS-12", "type": "GPS Tracker", "status": "Online", "tone": "success", "last_seen": now - timedelta(seconds=5), "firmware": "v2.4.1"},
        {"identifier": "RPI-CAM-12", "vehicle_code": "BUS-12", "type": "Raspberry Pi", "status": "Integration In Progress", "tone": "warning", "last_seen": now - timedelta(seconds=24), "firmware": "edge-0.9-rc2"},
        {"identifier": "GPS-SIM7600-19", "vehicle_code": "BUS-19", "type": "GPS Tracker", "status": "Online", "tone": "success", "last_seen": now - timedelta(seconds=8), "firmware": "v2.4.1"},
        {"identifier": "GPS-SIM7600-21", "vehicle_code": "BUS-21", "type": "GPS Tracker", "status": "Offline", "tone": "danger", "last_seen": now - timedelta(minutes=16), "firmware": "v2.3.8"},
    ]
