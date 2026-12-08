"""
Script 2 – Generate 512-D embeddings and upload to Qdrant.
Run standalone:  python scripts/generate_embeddings.py
"""
import os
import cv2
import uuid
import numpy as np
from insightface.app import FaceAnalysis
from qdrant_client import QdrantClient, models

ALIGNED_FACES_PATH = "/Users/sumitdarji/Project_Env/MscIT3"
COLLECTION_NAME    = "student_faces"
IMAGE_EXTENSIONS   = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
BATCH_SIZE         = 64

client = QdrantClient(url="http://localhost:6333")
if not client.collection_exists(COLLECTION_NAME):
    raise ValueError(f"Collection '{COLLECTION_NAME}' does not exist.")
print("Connected to Qdrant successfully!")

app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
app.prepare(ctx_id=0, det_size=(1280, 1280))
recognition_model = app.models["recognition"]
print("InsightFace recognition model loaded!")

if not os.path.isdir(ALIGNED_FACES_PATH):
    raise FileNotFoundError(f"Aligned faces folder not found: {ALIGNED_FACES_PATH}")

student_folders = sorted(
    folder for folder in os.listdir(ALIGNED_FACES_PATH)
    if os.path.isdir(os.path.join(ALIGNED_FACES_PATH, folder)) and folder != ".DS_Store"
)
print("Student folders found:", len(student_folders))

points_batch = []
total_images = successful_images = failed_images = skipped_images = uploaded_points = 0


def upload_batch(points):
    global uploaded_points
    if points:
        client.upsert(collection_name=COLLECTION_NAME, points=points, wait=True)
        uploaded_points += len(points)
        points.clear()


for roll_number in student_folders:
    student_path = os.path.join(ALIGNED_FACES_PATH, roll_number)
    for image_name in sorted(os.listdir(student_path)):
        if not image_name.lower().endswith(IMAGE_EXTENSIONS):
            continue
        total_images += 1
        image_path = os.path.join(student_path, image_name)
        try:
            img = cv2.imread(image_path)
            if img is None:
                failed_images += 1
                print("Could not read:", image_path)
                continue
            if img.shape[:2] != (112, 112):
                skipped_images += 1
                print("Skipped: unexpected size", img.shape[:2], image_path)
                continue

            feature   = recognition_model.get_feat(img)
            embedding = np.asarray(feature, dtype=np.float32).reshape(-1)

            if embedding.shape[0] != 512:
                failed_images += 1
                print("Unexpected embedding dim:", embedding.shape, image_path)
                continue

            relative_path = f"{roll_number}/{image_name}"
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"student_faces/{relative_path}"))

            points_batch.append(models.PointStruct(
                id=point_id,
                vector=embedding.tolist(),
                payload={
                    "roll_number": roll_number,
                    "image_name":  image_name,
                    "image_path":  relative_path,
                }
            ))
            successful_images += 1

            if len(points_batch) >= BATCH_SIZE:
                upload_batch(points_batch)

        except Exception as e:
            failed_images += 1
            print(f"Error processing {image_path}: {e}")

    print(f"Processed student: {roll_number} | Successful: {successful_images}")

upload_batch(points_batch)
final_count = client.count(collection_name=COLLECTION_NAME, exact=True).count

print("\n========== EMBEDDING SUMMARY ==========")
print("Student folders :", len(student_folders))
print("Processed       :", total_images)
print("Successful      :", successful_images)
print("Failed          :", failed_images)
print("Skipped         :", skipped_images)
print("Uploaded        :", uploaded_points)
print("Total in Qdrant :", final_count)
