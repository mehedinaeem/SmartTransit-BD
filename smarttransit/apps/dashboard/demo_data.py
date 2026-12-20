"""Development/demo transit data used only when backend database tables have no records.

All view responses using this module set `is_demo_data = True` so templates clearly
label preview values and seamlessly prefer real PostgreSQL/PostGIS records once seeded.
"""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone


# Approximate locations for explicitly labeled frontend examples, never telemetry.
ROUTE_STOPS = {
    'uttara-mirpur': [
        {'name': 'Uttara', 'sequence': 1, 'latitude': 23.8759, 'longitude': 90.3795},
        {'name': 'Airport', 'sequence': 2, 'latitude': 23.8514, 'longitude': 90.4083},
        {'name': 'Kalshi', 'sequence': 3, 'latitude': 23.8225, 'longitude': 90.3750},
        {'name': 'Mirpur 10', 'sequence': 4, 'latitude': 23.8067, 'longitude': 90.3686},
    ],
    'gabtoli-mohakhali': [
        {'name': 'Gabtoli', 'sequence': 1, 'latitude': 23.7834, 'longitude': 90.3448},
        {'name': 'Shyamoli', 'sequence': 2, 'latitude': 23.7740, 'longitude': 90.3652},
        {'name': 'Farmgate', 'sequence': 3, 'latitude': 23.7578, 'longitude': 90.3901},
        {'name': 'Mohakhali', 'sequence': 4, 'latitude': 23.7776, 'longitude': 90.4007},
    ],
    'mymensingh-netrokona': [
        {'name': 'Mymensingh', 'sequence': 1, 'latitude': 24.7471, 'longitude': 90.4203},
        {'name': 'Shambhuganj', 'sequence': 2, 'latitude': 24.7565, 'longitude': 90.4495},
        {'name': 'Netrokona', 'sequence': 3, 'latitude': 24.8835, 'longitude': 90.7279},
    ],
    'dhaka-mymensingh': [
        {'name': 'Mohakhali', 'sequence': 1, 'latitude': 23.7776, 'longitude': 90.4007},
        {'name': 'Airport', 'sequence': 2, 'latitude': 23.8514, 'longitude': 90.4083},
        {'name': 'Gazipur', 'sequence': 3, 'latitude': 24.0023, 'longitude': 90.4264},
        {'name': 'Bhaluka', 'sequence': 4, 'latitude': 24.4078, 'longitude': 90.3863},
        {'name': 'Trishal', 'sequence': 5, 'latitude': 24.5827, 'longitude': 90.3945},
        {'name': 'Mymensingh', 'sequence': 6, 'latitude': 24.7471, 'longitude': 90.4203},
    ],
    'mymensingh-jamalpur': [
        {'name': 'Mymensingh', 'sequence': 1, 'latitude': 24.7471, 'longitude': 90.4203},
        {'name': 'Muktagachha', 'sequence': 2, 'latitude': 24.7642, 'longitude': 90.2564},
        {'name': 'Jamalpur', 'sequence': 3, 'latitude': 24.9182, 'longitude': 89.9481},
    ],
}

REGIONAL_ROUTE_LABELS = {
    'uttara-mirpur': ('Uttara', 'Mirpur 10', 'Dhaka City Service 01'),
    'gabtoli-mohakhali': ('Gabtoli', 'Mohakhali', 'Dhaka City Link 02'),
    'mymensingh-netrokona': ('Mymensingh', 'Netrokona', 'Mymensingh–Netrokona Express'),
    'dhaka-mymensingh': ('Dhaka', 'Mymensingh', 'Dhaka–Mymensingh Express'),
    'mymensingh-jamalpur': ('Mymensingh', 'Jamalpur', 'Mymensingh–Jamalpur Service'),
}

def get_demo_fleet():
    now = timezone.now()
    fleet = [
        {
            "id": "BUS-06",
            "trip_id": 1,
            "vehicle_code": "BUS-06",
            "registration_number": "MYM-BA-11-4026",
            "route_key": "uttara-mirpur",
            "route_name": "Dhaka City Service 01",
            "origin": "Dhaka",
            "destination": "Mymensingh",
            "status": "ON_ROUTE",
            "status_label": "On Route",
            "badge_tone": "success",
            "fleet_status": "IN_SERVICE",
            "distance_km": 1.2,
            "eta_minutes": 6,
            "speed_kmh": 32,
            "heading": 14,
            "latitude": 24.6185,
            "longitude": 90.3988,
            "capacity": 40,
            "occupied_seats": 32,
            "reserved_seats": 2,
            "available_seats": 8,
            "fare": Decimal("40.00"),
            "next_stop": "Trishal",
            "approach_label": "Approaching",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 3,
            "gnss": "3D Fix (GPS+BDS)",
            "satellites": 11,
            "hdop": "0.92",
            "last_update": now - timedelta(seconds=3),
            "departure_time": now - timedelta(minutes=14),
            "expected_arrival_time": now + timedelta(minutes=34),
            "progress": [
                {"name": "Dhaka", "status": "Completed", "state": "completed", "time": "08:30 AM"},
                {"name": "Trishal", "status": "Next Stop", "state": "current", "time": "ETA 6 min"},
                {"name": "Bhaluka", "status": "Upcoming", "state": "upcoming", "time": "09:02 AM"},
                {"name": "Mymensingh", "status": "Destination", "state": "destination", "time": "09:20 AM"},
            ],
        },
        {
            "id": "BUS-12",
            "trip_id": 2,
            "vehicle_code": "BUS-12",
            "registration_number": "MYM-BA-11-4092",
            "route_key": "gabtoli-mohakhali",
            "route_name": "Highway Shuttle 02",
            "origin": "Trishal",
            "destination": "Mymensingh",
            "status": "ON_ROUTE",
            "status_label": "On Route",
            "badge_tone": "success",
            "fleet_status": "IN_SERVICE",
            "distance_km": 2.8,
            "eta_minutes": 12,
            "speed_kmh": 38,
            "heading": 9,
            "latitude": 24.6610,
            "longitude": 90.4085,
            "capacity": 40,
            "occupied_seats": 25,
            "reserved_seats": 3,
            "available_seats": 15,
            "fare": Decimal("35.00"),
            "next_stop": "Bailor",
            "approach_label": "On Route",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 5,
            "gnss": "3D Fix (GPS+GLO)",
            "satellites": 10,
            "hdop": "1.05",
            "last_update": now - timedelta(seconds=5),
            "departure_time": now - timedelta(minutes=18),
            "expected_arrival_time": now + timedelta(minutes=26),
            "progress": [
                {"name": "Trishal", "status": "Completed", "state": "completed", "time": "08:25 AM"},
                {"name": "Bailor", "status": "Next Stop", "state": "current", "time": "ETA 12 min"},
                {"name": "Churkhai", "status": "Upcoming", "state": "upcoming", "time": "08:58 AM"},
                {"name": "Mymensingh", "status": "Destination", "state": "destination", "time": "09:12 AM"},
            ],
        },
        {
            "id": "BUS-19",
            "trip_id": 3,
            "vehicle_code": "BUS-19",
            "registration_number": "MYM-BA-14-1189",
            "route_key": "mymensingh-netrokona",
            "route_name": "Inter-District Express 04",
            "origin": "Dhaka",
            "destination": "Netrokona",
            "status": "ON_ROUTE",
            "status_label": "On Route",
            "badge_tone": "success",
            "fleet_status": "IN_SERVICE",
            "distance_km": 4.1,
            "eta_minutes": 18,
            "speed_kmh": 41,
            "heading": 42,
            "latitude": 24.7510,
            "longitude": 90.4405,
            "capacity": 40,
            "occupied_seats": 35,
            "reserved_seats": 2,
            "available_seats": 5,
            "fare": Decimal("75.00"),
            "next_stop": "Shambhuganj",
            "approach_label": "On Route",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 8,
            "gnss": "3D Fix (GPS)",
            "satellites": 9,
            "hdop": "1.18",
            "last_update": now - timedelta(seconds=8),
            "departure_time": now - timedelta(minutes=35),
            "expected_arrival_time": now + timedelta(minutes=55),
            "progress": [
                {"name": "Dhaka", "status": "Completed", "state": "completed", "time": "08:10 AM"},
                {"name": "Trishal", "status": "Completed", "state": "completed", "time": "08:22 AM"},
                {"name": "Mymensingh Bridge", "status": "Completed", "state": "completed", "time": "08:46 AM"},
                {"name": "Shambhuganj", "status": "Next Stop", "state": "current", "time": "ETA 18 min"},
                {"name": "Netrokona", "status": "Destination", "state": "destination", "time": "09:40 AM"},
            ],
        },
        {
            "id": "BUS-03",
            "trip_id": 4,
            "vehicle_code": "BUS-03",
            "registration_number": "MYM-BA-11-3914",
            "route_key": "dhaka-mymensingh",
            "route_name": "Dhaka City Service 01",
            "origin": "Dhaka",
            "destination": "Mymensingh",
            "status": "DELAYED",
            "status_label": "Delayed",
            "badge_tone": "warning",
            "fleet_status": "IN_SERVICE",
            "distance_km": 5.4,
            "eta_minutes": 21,
            "speed_kmh": 11,
            "heading": 16,
            "latitude": 24.6960,
            "longitude": 90.4158,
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
                {"name": "Dhaka", "status": "Completed", "state": "completed", "time": "08:15 AM"},
                {"name": "Trishal", "status": "Completed", "state": "completed", "time": "08:27 AM"},
                {"name": "Bailor", "status": "Completed", "state": "completed", "time": "08:41 AM"},
                {"name": "Churkhai", "status": "Next Stop", "state": "current", "time": "Delayed +8 min"},
                {"name": "Mymensingh", "status": "Destination", "state": "destination", "time": "09:10 AM"},
            ],
        },
        {
            "id": "BUS-08",
            "trip_id": 5,
            "vehicle_code": "BUS-08",
            "registration_number": "MYM-BA-12-2208",
            "route_key": "mymensingh-jamalpur",
            "route_name": "West Corridor 03",
            "origin": "Mymensingh",
            "destination": "Jamalpur",
            "status": "STOPPED",
            "status_label": "Stopped",
            "badge_tone": "info",
            "fleet_status": "AVAILABLE",
            "distance_km": 6.8,
            "eta_minutes": 24,
            "speed_kmh": 0,
            "heading": 282,
            "latitude": 24.7565,
            "longitude": 90.3410,
            "capacity": 40,
            "occupied_seats": 18,
            "reserved_seats": 4,
            "available_seats": 18,
            "fare": Decimal("65.00"),
            "next_stop": "Muktagachha",
            "approach_label": "At Stop",
            "gps_status": "Live",
            "gps_tone": "success",
            "gps_age_seconds": 15,
            "gnss": "3D Fix (GPS)",
            "satellites": 10,
            "hdop": "0.98",
            "last_update": now - timedelta(seconds=15),
            "departure_time": now - timedelta(minutes=10),
            "expected_arrival_time": now + timedelta(minutes=65),
            "progress": [
                {"name": "Mymensingh", "status": "Completed", "state": "completed", "time": "08:35 AM"},
                {"name": "Muktagachha", "status": "Next Stop", "state": "current", "time": "Boarding"},
                {"name": "Nandina", "status": "Upcoming", "state": "upcoming", "time": "09:15 AM"},
                {"name": "Jamalpur", "status": "Destination", "state": "destination", "time": "09:40 AM"},
            ],
        },
        {
            "id": "BUS-21",
            "trip_id": 6,
            "vehicle_code": "BUS-21",
            "registration_number": "MYM-BA-15-0521",
            "route_key": "gabtoli-mohakhali",
            "route_name": "Highway Shuttle 02",
            "origin": "Trishal",
            "destination": "Mymensingh",
            "status": "OFFLINE",
            "status_label": "Offline",
            "badge_tone": "danger",
            "fleet_status": "MAINTENANCE",
            "distance_km": 9.2,
            "eta_minutes": None,
            "speed_kmh": 0,
            "heading": 0,
            "latitude": 24.5855,
            "longitude": 90.3912,
            "capacity": 40,
            "occupied_seats": 0,
            "reserved_seats": 0,
            "available_seats": 0,
            "fare": Decimal("35.00"),
            "next_stop": "Depot",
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

    for bus in fleet:
        origin, destination, name = REGIONAL_ROUTE_LABELS[bus['route_key']]
        bus.update(origin=origin, destination=destination, route_name=name)
        stops = ROUTE_STOPS[bus['route_key']]
        if bus['status'] != 'OFFLINE':
            bus.update(latitude=stops[1]['latitude'], longitude=stops[1]['longitude'], next_stop=stops[1]['name'])
            bus['progress'] = [
                {'name': stop['name'],
                 'status': 'Completed' if index == 0 else 'Next Stop' if index == 1 else 'Destination' if index == len(stops)-1 else 'Upcoming',
                 'state': 'completed' if index == 0 else 'current' if index == 1 else 'destination' if index == len(stops)-1 else 'upcoming',
                 'time': ''}
                for index, stop in enumerate(stops)
            ]
    return fleet


def get_demo_bus(identifier):
    key = str(identifier).strip().upper()
    fleet = get_demo_fleet()
    for bus in fleet:
        if bus["vehicle_code"].upper() == key or str(bus["trip_id"]) == key:
            return bus
    return fleet[0]


def get_demo_routes():
    fleet = get_demo_fleet()
    routes = [
        {
            "id": 1,
            "code": "RT-01",
            "name": "Dhaka City Service 01",
            "origin": "Dhaka",
            "destination": "Mymensingh",
            "distance_km": "22.4 km",
            "duration": "42 min",
            "fare": Decimal("40.00"),
            "frequency": "Every 15 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["uttara-mirpur"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-06", "BUS-03")],
            "available_seats": 11,
        },
        {
            "id": 2,
            "code": "RT-02",
            "name": "Highway Shuttle 02",
            "origin": "Trishal",
            "destination": "Mymensingh",
            "distance_km": "20.1 km",
            "duration": "36 min",
            "fare": Decimal("35.00"),
            "frequency": "Every 20 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["gabtoli-mohakhali"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-12",)],
            "available_seats": 15,
        },
        {
            "id": 3,
            "code": "RT-03",
            "name": "Inter-District Express 04",
            "origin": "Dhaka",
            "destination": "Netrokona",
            "distance_km": "56.8 km",
            "duration": "1 hr 25 min",
            "fare": Decimal("75.00"),
            "frequency": "Every 45 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["mymensingh-netrokona"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-19",)],
            "available_seats": 5,
        },
        {
            "id": 4,
            "code": "RT-04",
            "name": "West Corridor 03",
            "origin": "Mymensingh",
            "destination": "Jamalpur",
            "distance_km": "52.0 km",
            "duration": "1 hr 15 min",
            "fare": Decimal("65.00"),
            "frequency": "Every 30 min",
            "status": "Active",
            "stops": [s["name"] for s in ROUTE_STOPS["mymensingh-jamalpur"]],
            "buses": [b for b in fleet if b["vehicle_code"] in ("BUS-08",)],
            "available_seats": 18,
        },
    ]

    keys = ['uttara-mirpur', 'gabtoli-mohakhali', 'mymensingh-netrokona', 'mymensingh-jamalpur']
    for route, key in zip(routes, keys):
        route['origin'], route['destination'], route['name'] = REGIONAL_ROUTE_LABELS[key]
        route['stops'] = [stop['name'] for stop in ROUTE_STOPS[key]]
        route['buses'] = [bus for bus in fleet if bus['route_key'] == key]
    return routes


def build_demo_seat_states(trip_id=1, vehicle_code="BUS-06", fare=Decimal("40.00"), mode="passenger"):
    """Build a realistic 40-seat (10 rows x 4 seats: A1-J4) state table."""
    row_letters = "ABCDEFGHIJ"
    if mode == "operator" and vehicle_code == "BUS-06":
        # Operator spec: 40 Total, 31 Occupied, 2 Reserved, 7 Available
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
        # Passenger default BUS-06: 8 available, 2 reserved, 2 blocked, 28 occupied (total 40)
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
        "stale_after_seconds": 120,
        "server_time": now.isoformat(),
        "tile_url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "tile_attribution": '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        "is_demo_data": True,
    }


def get_demo_tickets(passenger_name="Naeem"):
    now = timezone.now()
    tickets = [
        {
            "reference": "STB-2026-84K2P",
            "vehicle_code": "BUS-06",
            "origin": "Dhaka",
            "destination": "Mymensingh",
            "route_name": "Dhaka City Service 01",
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
            "origin": "Trishal",
            "destination": "Mymensingh",
            "route_name": "Highway Shuttle 02",
            "passenger_name": passenger_name,
            "phone": "+880 1712-458901",
            "email": "naeem@smarttransit.bd",
            "seat_code": "D1",
            "departure_time": now - timedelta(days=1, hours=3),
            "fare": Decimal("35.00"),
            "status": "COMPLETED",
            "status_display": "Completed",
            "badge_tone": "neutral",
            "payment_method": "Nagad",
            "is_demo": True,
        },
    ]

    fleet = {bus['vehicle_code']: bus for bus in get_demo_fleet()}
    for ticket in tickets:
        bus = fleet[ticket['vehicle_code']]
        ticket.update(origin=bus['origin'], destination=bus['destination'], route_name=bus['route_name'])
    return tickets


def get_demo_community_updates():
    now = timezone.now()
    return [
        {
            "id": "UPD-104",
            "category": "Traffic",
            "tone": "warning",
            "route": "Uttara → Mirpur 10",
            "location": "Churkhai Crossing",
            "summary": "Moderate highway congestion near Churkhai market causing 6–8 min delays for northbound buses.",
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
            "route": "Gabtoli → Mohakhali",
            "location": "Trishal Bus Stand",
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
            "route": "Uttara → Mirpur 10",
            "location": "BUS-06",
            "summary": "Navy laptop sleeve turned in at Mymensingh terminal dispatch desk. Reference #LF-208.",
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
            "route": "Gabtoli → Mohakhali",
            "severity": "Critical",
            "severity_key": "critical",
            "status": "Open",
            "status_key": "open",
            "message": "No GNSS telemetry packet received for 15 min 40 sec. Last position at Trishal Depot.",
            "created_at": now - timedelta(minutes=15),
            "device": "GPS-SIM7600-21",
        },
        {
            "id": "ALT-308",
            "type": "High Occupancy",
            "vehicle_code": "BUS-03",
            "route": "Uttara → Mirpur 10",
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
            "route": "Gabtoli → Mohakhali",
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
            "message": "Occupancy at 87.5% (35 / 40 seats) departing Mymensingh Bridge.",
            "created_at": now - timedelta(minutes=48),
            "device": "RPI-CAM-19",
        },
        {
            "id": "ALT-305",
            "type": "GPS Lost",
            "vehicle_code": "BUS-06",
            "route": "Uttara → Mirpur 10",
            "severity": "Info",
            "severity_key": "info",
            "status": "Resolved",
            "status_key": "resolved",
            "message": "Brief GNSS signal drop (28 sec) near Trishal overpass automatically recovered.",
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
            {"label": "On-Time Adherence", "value": "91.4%", "delta": "4 corridors tracked"},
        ],
        "passengers_by_hour": {
            "labels": ["06:00", "07:00", "08:00", "09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
            "values": [64, 148, 265, 212, 134, 98, 115, 142, 168, 195, 228, 174],
        },
        "occupancy_by_route": {
            "labels": ["Uttara → Mirpur 10", "Gabtoli → Mohakhali", "Mymensingh → Netrokona", "Mymensingh → Jamalpur"],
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
            {"route": "Uttara → Mirpur 10", "trips": 28, "passengers": 694, "avg_occupancy": 84, "revenue": "৳ 27,760"},
            {"route": "Gabtoli → Mohakhali", "trips": 22, "passengers": 412, "avg_occupancy": 71, "revenue": "৳ 14,420"},
            {"route": "Mymensingh → Netrokona", "trips": 12, "passengers": 248, "avg_occupancy": 88, "revenue": "৳ 18,600"},
            {"route": "Mymensingh → Jamalpur", "trips": 10, "passengers": 128, "avg_occupancy": 56, "revenue": "৳ 8,320"},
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
