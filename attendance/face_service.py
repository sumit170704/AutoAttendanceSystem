"""
face_service.py
---------------
Wraps InsightFace + Qdrant so Django views stay clean.
All heavy ML objects are cached at module level (lazy init).

Qdrant payload structure (after metadata update):
  Student: { roll_number, image_name, image_path,
             student_name, course, semester,  role="student" (optional) }
  Faculty: { roll_number, image_name, image_path,
             faculty_name, department,         role="faculty" }
  If 'role' key is absent we auto-detect from which name key is present.
"""

import os
import cv2
import numpy as np
from collections import defaultdict
from django.conf import settings

# ── Lazy singletons ────────────────────────────────────────────────────────────
_app               = None
_recognition_model = None
_qdrant_client     = None


def _get_app():
    global _app, _recognition_model
    if _app is None:
        from insightface.app import FaceAnalysis
        _app = FaceAnalysis(
            name=settings.INSIGHTFACE_MODEL,
            providers=["CoreMLExecutionProvider", "CPUExecutionProvider"],
        )
        _app.prepare(ctx_id=0, det_size=settings.INSIGHTFACE_DET_SIZE)
        _recognition_model = _app.models["recognition"]
    return _app, _recognition_model


def _get_qdrant():
    global _qdrant_client
    if _qdrant_client is None:
        from qdrant_client import QdrantClient
        _qdrant_client = QdrantClient(url=settings.QDRANT_URL)
    return _qdrant_client


def _extract_meta(payload: dict) -> dict:
    """
    Parse a Qdrant point payload into a normalised metadata dict.

    Handles three cases:
      1. Student with metadata  → role=student, student_name, course, semester
      2. Faculty with metadata  → role=faculty, faculty_name, department
      3. No metadata yet        → role=unknown, all name fields empty
    """
    role = payload.get("role", "").lower()

    student_name   = (payload.get("student_name")   or "").strip()
    faculty_name   = (payload.get("faculty_name")   or "").strip()
    course         = (payload.get("course")         or "").strip()
    semester       = str(payload.get("semester")    or "").strip()
    department     = (payload.get("department")     or "").strip()
    mobile_number  = str(payload.get("mobile_number") or "").strip()
    email          = (payload.get("email")          or "").strip()
    admission_year = str(payload.get("admission_year") or "").strip()

    if not role:
        if faculty_name:
            role = "faculty"
        elif student_name:
            role = "student"
        else:
            role = "unknown"

    return {
        "role":           role,
        "student_name":   student_name,
        "faculty_name":   faculty_name,
        "course":         course,
        "semester":       semester,
        "department":     department,
        "mobile_number":  mobile_number,
        "email":          email,
        "admission_year": admission_year,
    }


# ── Public API ─────────────────────────────────────────────────────────────────

def detect_and_recognize(image_path: str) -> dict:
    """
    Given a path to a group photo:
      1. Detect all faces with InsightFace.
      2. Recognise each face against the Qdrant collection.

    Returns:
    {
        "total_faces":  int,
        "recognized":   int,
        "unknown":      int,
        "results": [
            {
                "face_index":    int,
                "roll_number":   str,       # "Unknown" if below threshold
                "role":          str,       # "student" | "faculty" | "unknown"
                "student_name":  str,
                "faculty_name":  str,
                "course":        str,
                "semester":      str,
                "department":    str,
                "similarity":    float,
                "bbox":          [x1, y1, x2, y2],
            },
            ...
        ],
        "annotated_image_path": str,
    }
    """
    app, _rec   = _get_app()
    client      = _get_qdrant()
    collection  = settings.COLLECTION_NAME
    threshold   = settings.SIMILARITY_THRESHOLD

    img = cv2.imread(image_path)
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {image_path}")

    faces      = app.get(img)
    output_img = img.copy()

    results          = []
    recognized_count = 0
    unknown_count    = 0

    for face_idx, face in enumerate(faces, start=1):
        embedding = face.normed_embedding.astype(np.float32)

        search_results = client.query_points(
            collection_name=collection,
            query=embedding.tolist(),
            limit=5,
            with_payload=True,
            with_vectors=False,
        ).points

        # ── Aggregate scores and collect payload per roll_number ──────────
        person_scores = defaultdict(list)
        person_meta   = {}          # roll → parsed meta dict

        for point in search_results:
            roll = point.payload.get("roll_number", "")
            if not roll:
                continue
            person_scores[roll].append(float(point.score))
            if roll not in person_meta:
                person_meta[roll] = _extract_meta(point.payload)

        # ── Rank by best score ────────────────────────────────────────────
        ranked = sorted(
            [(roll, max(scores)) for roll, scores in person_scores.items()],
            key=lambda x: x[1],
            reverse=True,
        )

        x1, y1, x2, y2 = map(int, face.bbox)

        if ranked:
            predicted_roll, best_score = ranked[0]
        else:
            predicted_roll, best_score = "Unknown", 0.0

        if best_score < threshold:
            predicted_roll = "Unknown"

        # ── Build result entry ────────────────────────────────────────────
        if predicted_roll != "Unknown":
            meta   = person_meta[predicted_roll]
            colour = (0, 200, 0)
            recognized_count += 1
        else:
            meta = {
                "role": "unknown", "student_name": "", "faculty_name": "",
                "course": "", "semester": "", "department": "",
                "mobile_number": "", "email": "", "admission_year": "",
            }
            colour = (0, 0, 220)
            unknown_count += 1

        # Annotate bounding box on image
        cv2.rectangle(output_img, (x1, y1), (x2, y2), colour, 2)

        # Label: show name if available, else roll number
        if predicted_roll != "Unknown":
            display = (
                meta["faculty_name"] or meta["student_name"] or predicted_roll
            )
        else:
            display = "Unknown"

        label = f"{display} ({best_score:.2f})"
        cv2.putText(
            output_img, label,
            (x1, max(y1 - 10, 25)),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 2,
        )

        results.append({
            "face_index":     face_idx,
            "roll_number":    predicted_roll,
            "role":           meta["role"],
            "student_name":   meta["student_name"],
            "faculty_name":   meta["faculty_name"],
            "course":         meta["course"],
            "semester":       meta["semester"],
            "department":     meta["department"],
            "mobile_number":  meta["mobile_number"],
            "email":          meta["email"],
            "admission_year": meta["admission_year"],
            "similarity":     round(best_score, 4),
            "bbox":           [x1, y1, x2, y2],
        })

    # ── Save annotated image ──────────────────────────────────────────────────
    from django.conf import settings as djconf
    annotated_name = "annotated_" + os.path.basename(image_path)
    annotated_dir  = os.path.join(str(djconf.MEDIA_ROOT), "annotated")
    os.makedirs(annotated_dir, exist_ok=True)
    annotated_path = os.path.join(annotated_dir, annotated_name)
    cv2.imwrite(annotated_path, output_img)

    return {
        "total_faces":          len(faces),
        "recognized":           recognized_count,
        "unknown":              unknown_count,
        "results":              results,
        "annotated_image_path": annotated_path,
    }
