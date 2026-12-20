"""Seat-map presentation shared by passenger selection and operator monitoring."""
from collections import defaultdict


def build_seat_layout(seat_states):
    """Preserve configured coordinates and gaps, with an aisle after column two.

    Four columns form the standard 2+2 layout. Wider configurations retain all
    columns; missing positions remain blank rather than inventing seats.
    """
    rows = defaultdict(dict)
    column_count = 4
    for seat in seat_states:
        rows[seat['row']][seat['column']] = seat
        column_count = max(column_count, seat['column'])
    return [
        {'number': number,
         'left': [seats.get(column) for column in range(1, 3)],
         'right': [seats.get(column) for column in range(3, column_count + 1)]}
        for number, seats in sorted(rows.items())
    ]
