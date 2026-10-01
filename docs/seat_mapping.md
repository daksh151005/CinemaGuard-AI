# CinemaGuard AI — Seat Mapping Specification

## 1. Principle of Strict Attribution
CinemaGuard AI adheres to the strict anti-piracy operational rule:
**NEVER GUESS A SEAT.**
- If a phone is detected in the aisle, hallway, or outside configured seat boundaries, the seat attribute is strictly `"UNKNOWN"`.
- If an ambiguous detection overlaps multiple defined seat polygons, the seat attribute is strictly `"UNKNOWN"`.
- If the detection confidence is below the threshold, it is never attributed to an auditorium seat.

## 2. Seating Geometry Configuration
Auditorium seating geometry is specified in `seats/layout.json`:
```json
{
  "description": "Cinema theatre seating layout configuration for CinemaGuard AI.",
  "coordinate_type": "normalized",
  "seats": [
    {
      "id": "A1",
      "row": "A",
      "number": 1,
      "polygon": [[0.05, 0.20], [0.25, 0.20], [0.25, 0.42], [0.05, 0.42]]
    }
  ]
}
```

## 3. Geometric Ray-Casting Point Containment
Mapping utilizes OpenCV's `cv2.pointPolygonTest` contour algorithm.
- Primary anchor: $(x_{\text{center}}, y_{\text{bottom}})$ targeting the patron's hands/lap.
- Fallback anchor: Bounding box centroid $(x_{\text{center}}, y_{\text{center}})$.

## 4. Visual Calibration Studio
Operators can calibrate seating layouts live through the web dashboard at `http://<pi-ip>:8080/calibration`:
- Click 4 corner points directly over the live camera stream.
- Enter the Seat ID (e.g. `B12`).
- Instantly save the geometry to `seats/layout.json` without stopping the service.
