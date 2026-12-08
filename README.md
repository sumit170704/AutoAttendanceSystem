# Upasthiti — Smart Attendance System Using Face Recognition and GPS

A full-stack web-based automated attendance system built with Django, InsightFace and Qdrant. Upload a group photo, and the system detects every face, matches it against stored embeddings, and marks attendance — all in seconds.

---

## Features

- **Face Recognition** — InsightFace (buffalo_l) detects and recognizes faces from one or more group photos
- **Vector Search** — 512-D face embeddings stored in Qdrant; Cosine Similarity search with threshold 0.40
- **GPS Extraction** — Tesseract OCR reads GPS stamp from photos (latitude, longitude, address, date, time) with Google Maps link
- **ML Pipeline** — Crop & align faces → generate embeddings → upload to Qdrant; processed folders auto-move to avoid reprocessing
- **Metadata Management** — CSV bulk upload (partial update) or Manual Entry form (name, course, semester, admission year, mobile, email)
- **Role-Based Access** — Admin (full access) and Faculty / CR (attendance only); all pages are login-protected
- **Responsive UI** — Bootstrap 5; fixed sidebar on desktop, hamburger menu on mobile, horizontal-scroll tables
- **Dashboard** — 7-day session chart, attendance rate ring, today's stats, recent sessions
- **CSV Export** — Session info + attendance records + GPS data in one file
- **Multiple Photos** — Upload several group photos per session; same person across photos counted once

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3, Django |
| Face Analysis | InsightFace (buffalo_l), ONNX Runtime |
| Vector Database | Qdrant (local — port 6333) |
| OCR | Tesseract / pytesseract |
| Image Processing | OpenCV, Pillow |
| Data | NumPy, Pandas |
| Frontend | Bootstrap 5.3.3, Bootstrap Icons, JavaScript |
| Database | SQLite (Django ORM) |

---

## Project Structure

```
attendance_project/
├── attendance/              # Main Django app
│   ├── models.py            # AttendanceSession, SessionPhoto, AttendanceRecord
│   ├── views.py             # All views (dashboard, recognize, pipeline, users)
│   ├── forms.py             # RecognizeForm, CropAndEmbedForm, ManualMetadataForm
│   ├── face_service.py      # InsightFace + Qdrant recognition logic
│   ├── gps_service.py       # Tesseract OCR GPS extraction
│   ├── urls.py              # URL routing
│   └── admin.py             # Django admin registration
├── templates/
│   └── attendance/          # All HTML templates
├── Image_Data/
│   ├── Student/             # Raw student photos (roll-number folders)
│   ├── Faculty/             # Raw faculty photos (ID folders)
│   └── process_data/        # Auto-moved after crop
├── Cropped_Image_Data/
│   ├── Student/             # 112×112 aligned crops
│   ├── Faculty/
│   └── embedded_img/        # Auto-moved after embedding
├── media/
│   ├── group_photos/        # Uploaded session photos
│   └── annotated/           # Annotated output images
├── scripts/                 # Standalone pipeline scripts
├── manage.py
└── README.md
```

---

## Setup

### Requirements

- Python 3.10+
- Qdrant server running on `http://localhost:6333`
- Tesseract OCR installed on the system

### Install Tesseract

**macOS:**
```bash
brew install tesseract
```

**Ubuntu/Debian:**
```bash
sudo apt install tesseract-ocr
```

**Windows:**
Download installer from [github.com/UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)

### Install Qdrant

```bash
# Using Docker
docker run -p 6333:6333 qdrant/qdrant

# Or download binary from https://qdrant.tech/documentation/quick-start/
```

### Create Qdrant Collection

```python
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

client = QdrantClient(url="http://localhost:6333")
client.create_collection(
    collection_name="student_faces",
    vectors_config=VectorParams(size=512, distance=Distance.COSINE),
)
```

### Install Python Dependencies

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# Install packages
pip install django insightface qdrant-client opencv-python numpy pandas \
            pytesseract pillow onnxruntime
```

### Run the Project

```bash
cd attendance_project

# Apply migrations
python manage.py migrate

# Create admin user
python manage.py createsuperuser

# Start server
python manage.py runserver
```

Open `http://127.0.0.1:8000` in your browser.

---

## Usage Flow

### Step 1 — Add Person (Admin)
Go to **Add Person** → select Student or Faculty → enter Roll Number / ID as folder name → upload photos.

### Step 2 — Crop & Embed (Admin)
Go to **Pipeline → Step 1** → select Student or Faculty → click **Run**.
- Faces are detected, aligned to 112×112 px, embedded (512-D) and uploaded to Qdrant.
- Raw folders auto-move to `process_data/`; cropped folders auto-move to `embedded_img/`.

### Step 3 — Update Metadata (Admin)
Go to **Pipeline → Step 2** → upload CSV or use Manual Entry form to add name, course, semester, mobile, email.

**Student CSV format:**
```
roll_number, student_name, course, semester, admission_year, mobile_number, email
```

**Faculty CSV format:**
```
roll_number, faculty_name, department, mobile_number, email
```
Only `roll_number` is required. All other columns are optional — blank cells are skipped.

### Step 4 — Take Attendance (Faculty / CR / Admin)
Go to **Take Attendance** → upload group photo(s) → enter subject and date → submit.
- System detects all faces, searches Qdrant (Cosine Similarity, top-5), marks Present / Unknown.
- If photo has GPS stamp → location, date, time extracted automatically.

### Step 5 — Review & Export
Session Detail page shows:
- Annotated photos with bounding boxes and names
- Attendance table grouped by Course / Department
- GPS location with Google Maps link
- Mobile (tap to call) and Email (tap to mail)
- Toggle Present / Absent (AJAX)
- Export CSV (Admin only)

---

## Default Login

| Username | Password | Role |
|---|---|---|
| admin | admin123 | Administrator |

Change password after first login from **Manage Users** page.

---

## Configuration

Key settings in `attendance_project/settings.py`:

```python
QDRANT_URL        = "http://localhost:6333"
COLLECTION_NAME   = "student_faces"
IMAGE_DATA_BASE   = BASE_DIR / "Image_Data"
CROPPED_DATA_BASE = BASE_DIR / "Cropped_Image_Data"
INSIGHTFACE_MODEL    = "buffalo_l"
INSIGHTFACE_DET_SIZE = (1280, 1280)
SIMILARITY_THRESHOLD = 0.40
```

---

## Screenshots

| Page | Description |
|---|---|
| Dashboard | Stats, 7-day chart, attendance rate ring |
| Take Attendance | Multiple photo upload with GPS support |
| Session Detail | Annotated photo + grouped attendance table |
| Pipeline | Crop & Embed + Metadata Update |
| Manage Users | Add / Delete / Reset Password |

---

## License

This project is developed for academic purposes.
