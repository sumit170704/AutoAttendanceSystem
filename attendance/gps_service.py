"""
gps_service.py
--------------
Extract GPS metadata from a stamped image using pytesseract OCR.

Returns a dict:
{
    "is_gps_image": bool,
    "latitude":     str | None,
    "longitude":    str | None,
    "address":      str | None,
    "date":         str | None,
    "time":         str | None,
    "raw_text":     str,
}

An image is considered a "GPS image" only when both latitude AND longitude
are successfully extracted from the OCR text.
"""

import re


def extract_gps_info(image_path: str) -> dict:
    try:
        import pytesseract
        from PIL import Image
        image    = Image.open(image_path)
        raw_text = pytesseract.image_to_string(image)
    except Exception as e:
        return _empty(error=str(e))

    # ── Latitude & Longitude ──────────────────────────────────────────────
    gps = re.search(
        r'Lat\s*[:]?\s*([+-]?\d+\.\d+).*?Long\s*[:]?\s*([+-]?\d+\.\d+)',
        raw_text,
        re.IGNORECASE | re.DOTALL,
    )

    if not gps:
        # Try alternate patterns: "23.0225° N" / decimal-only pairs
        gps = re.search(
            r'([+-]?\d{1,3}\.\d{4,})[\s°,NnSs]*[\s,]+([+-]?\d{1,3}\.\d{4,})',
            raw_text,
        )

    if not gps:
        return _empty(raw_text=raw_text)

    latitude  = gps.group(1).strip()
    longitude = gps.group(2).strip()

    # ── Address ───────────────────────────────────────────────────────────
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]

    gps_line_idx = None
    for i, line in enumerate(lines):
        if re.search(r'\bLat\s*[:]?\s*[+-]?\d+\.\d+', line, re.IGNORECASE):
            gps_line_idx = i
            break

    address = ""
    if gps_line_idx is not None:
        possible = lines[:gps_line_idx]
        start    = None
        for i, line in enumerate(possible):
            if (
                ',' in line
                and len(re.findall(r'[A-Za-z]', line)) >= 3
                and not re.search(r'GPS Map Camera|Google', line, re.IGNORECASE)
            ):
                start = i
                break

        if start is not None:
            clean = []
            for line in possible[start:]:
                line = re.sub(r'GPS Map Camera|Google', '', line, flags=re.IGNORECASE)
                line = re.sub(r'^[^A-Za-z0-9]+', '', line)
                line = re.sub(r'[^A-Za-z0-9,.\-# ]+$', '', line)
                line = line.strip()
                if line:
                    clean.append(line)
            address = "\n".join(clean)

    # ── Date ──────────────────────────────────────────────────────────────
    date_match = re.search(r'\b\d{1,2}/\d{1,2}/\d{4}\b', raw_text)
    date = date_match.group() if date_match else None

    # ── Time ──────────────────────────────────────────────────────────────
    time_match = re.search(
        r'\d{1,2}:\d{2}\s*(?:AM|PM)(?:\s*GMT\s*[+-]\d{2}:\d{2})?',
        raw_text,
        re.IGNORECASE,
    )
    time = time_match.group().strip() if time_match else None

    return {
        "is_gps_image": True,
        "latitude":     latitude,
        "longitude":    longitude,
        "address":      address or None,
        "date":         date,
        "time":         time,
        "raw_text":     raw_text,
    }


def _empty(raw_text="", error=""):
    return {
        "is_gps_image": False,
        "latitude":     None,
        "longitude":    None,
        "address":      None,
        "date":         None,
        "time":         None,
        "raw_text":     raw_text,
        "error":        error,
    }
