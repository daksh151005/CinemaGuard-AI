"""
CinemaGuard AI — Seat Calibration Helper
Validates and modifies polygon seat layouts programmatically.
"""

from typing import Dict, List, Tuple


def validate_seat_polygon(polygon: List[List[float]]) -> Tuple[bool, str]:
    """Validates that a polygon has at least 3 vertices and coordinates within [0.0, 1.0]."""
    if len(polygon) < 3:
        return False, "Polygon must have at least 3 vertices."

    for pt in polygon:
        if len(pt) != 2:
            return False, f"Invalid point: {pt}"
        x, y = pt
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            return False, f"Coordinates must be normalized between 0.0 and 1.0: ({x}, {y})"

    return True, "Valid"


def create_grid_layout(rows: List[str], cols: int, top_y: float = 0.2, bottom_y: float = 0.9) -> List[Dict]:
    """Generates standard grid seating layout for auditorium setups."""
    seats = []
    num_rows = len(rows)
    row_height = (bottom_y - top_y) / float(num_rows)
    col_width = 0.90 / float(cols)

    for r_idx, row in enumerate(rows):
        y1 = top_y + r_idx * row_height + 0.02
        y2 = y1 + row_height - 0.04
        for c in range(1, cols + 1):
            x1 = 0.05 + (c - 1) * col_width + 0.01
            x2 = x1 + col_width - 0.02
            seat_id = f"{row}{c}"
            seats.append({
                "id": seat_id,
                "row": row,
                "number": c,
                "polygon": [
                    [round(x1, 3), round(y1, 3)],
                    [round(x2, 3), round(y1, 3)],
                    [round(x2, 3), round(y2, 3)],
                    [round(x1, 3), round(y2, 3)]
                ]
            })
    return seats
