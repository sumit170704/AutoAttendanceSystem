"""
Script 3 – Update Qdrant points with student metadata from CSV.
Run standalone:  python scripts/update_metadata.py
"""
import pandas as pd
from qdrant_client import QdrantClient

CSV_PATH        = "/Users/sumitdarji/Project_Env/MscIT3.csv"
COLLECTION_NAME = "student_faces"

df = pd.read_csv(CSV_PATH, dtype={"roll_number": str}, encoding="cp1252")
df["roll_number"]  = df["roll_number"].str.strip()
df["student_name"] = df["student_name"].fillna("").str.strip()
df["course"]       = df["course"].fillna("").str.strip()

if (df["student_name"] == "").any():
    raise ValueError("Some student names are missing in CSV!")
if df["roll_number"].duplicated().any():
    raise ValueError("Duplicate roll numbers found in CSV!")

print("Students in CSV:", len(df))

student_metadata = {
    row["roll_number"]: {
        "student_name": row["student_name"],
        "course":       row["course"],
        "semester":     int(row["semester"]),
    }
    for _, row in df.iterrows()
}

client = QdrantClient(url="http://localhost:6333")

roll_points = {}
offset = None
while True:
    points, next_offset = client.scroll(
        collection_name=COLLECTION_NAME,
        limit=256,
        offset=offset,
        with_payload=True,
        with_vectors=False,
    )
    for point in points:
        roll = point.payload["roll_number"]
        roll_points.setdefault(roll, []).append(point.id)
    if next_offset is None:
        break
    offset = next_offset

print("Students in Qdrant:", len(roll_points))

updated_points     = 0
missing_rolls      = []

for roll_number, point_ids in roll_points.items():
    if roll_number not in student_metadata:
        missing_rolls.append(roll_number)
        continue
    client.set_payload(
        collection_name=COLLECTION_NAME,
        payload=student_metadata[roll_number],
        points=point_ids,
        wait=True,
    )
    updated_points += len(point_ids)

print("\n========== METADATA UPDATE ==========")
print("CSV students  :", len(student_metadata))
print("Qdrant stud.  :", len(roll_points))
print("Updated points:", updated_points)
print("Missing rolls :", missing_rolls)
print("Done!")
