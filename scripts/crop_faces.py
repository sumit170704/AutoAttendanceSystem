"""
Script 1 – Crop & align faces to 112×112 using InsightFace.
Run standalone:  python scripts/crop_faces.py
"""
import cv2
import os
from pathlib import Path
from insightface.app import FaceAnalysis
from insightface.utils import face_align

DATASET_DIR = Path("/Users/sumitdarji/Project_Env/Dataset2/MscIT3")
OUTPUT_DIR  = Path("/Users/sumitdarji/Project_Env/MscIT3")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FaceAnalysis(
    name="buffalo_l",
    providers=["CoreMLExecutionProvider", "CPUExecutionProvider"],
)
app.prepare(ctx_id=0, det_size=(1280, 1280))
print("InsightFace ready")

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

total_images = successful = no_face = multiple_faces = errors = 0
failed_images = []

student_folders = sorted(
    [f for f in DATASET_DIR.iterdir() if f.is_dir()],
    key=lambda x: x.name,
)
print("Student folders:", len(student_folders))

for student_folder in student_folders:
    student_id = student_folder.name
    print(f"\nProcessing student: {student_id}")
    student_output = OUTPUT_DIR / student_id
    student_output.mkdir(parents=True, exist_ok=True)

    image_paths = sorted([
        p for p in student_folder.iterdir()
        if p.suffix.lower() in IMAGE_EXTENSIONS
    ])
    print("Images:", len(image_paths))

    for image_path in image_paths:
        total_images += 1
        try:
            img = cv2.imread(str(image_path))
            if img is None:
                print(f"[ERROR] Cannot read: {image_path.name}")
                errors += 1
                failed_images.append((student_id, image_path.name, "read_error"))
                continue

            faces = app.get(img)

            if len(faces) == 0:
                print(f"[NO FACE] {student_id}/{image_path.name}")
                no_face += 1
                failed_images.append((student_id, image_path.name, "no_face"))
                continue

            if len(faces) > 1:
                print(f"[MULTIPLE FACES] {student_id}/{image_path.name} -> {len(faces)} faces")
                multiple_faces += 1
                failed_images.append((student_id, image_path.name, f"multiple_faces_{len(faces)}"))
                continue

            face = faces[0]
            aligned_face = face_align.norm_crop(img, landmark=face.kps, image_size=112)
            output_path  = student_output / f"{image_path.stem}.jpg"
            cv2.imwrite(str(output_path), aligned_face)
            successful += 1
            print(f"[OK] {student_id}/{image_path.name} -> 112x112")

        except Exception as e:
            errors += 1
            failed_images.append((student_id, image_path.name, str(e)))
            print(f"[ERROR] {student_id}/{image_path.name}: {e}")

print("\n========== CROP SUMMARY ==========")
print("Total images  :", total_images)
print("Successful    :", successful)
print("No face       :", no_face)
print("Multiple faces:", multiple_faces)
print("Errors        :", errors)
