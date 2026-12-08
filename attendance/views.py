import os
import csv as csv_module
import io

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.http import JsonResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import AttendanceRecord, AttendanceSession, SessionPhoto
from .forms import RecognizeForm, CropAndEmbedForm, UpdateMetadataForm, ManualMetadataForm, AddPersonForm


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — role checks
# ─────────────────────────────────────────────────────────────────────────────

def is_admin(user):
    return user.is_authenticated and user.is_staff


# ─────────────────────────────────────────────────────────────────────────────
# 0. Login / Logout
# ─────────────────────────────────────────────────────────────────────────────

def login_view(request):
    if request.user.is_authenticated:
        return redirect('attendance:dashboard')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('attendance:dashboard')
        else:
            error = 'Invalid username or password.'

    return render(request, 'attendance/login.html', {'error': error})


def logout_view(request):
    logout(request)
    return redirect('attendance:login')


# ─────────────────────────────────────────────────────────────────────────────
# 0b. User Management (admin only)
# ─────────────────────────────────────────────────────────────────────────────

@user_passes_test(is_admin)
def manage_users(request):
    users = User.objects.all().order_by('-is_staff', 'username')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '')
            full_name = request.POST.get('full_name', '').strip()
            role     = request.POST.get('role', 'faculty')

            if not username or not password:
                messages.error(request, "Username and password are required.")
            elif User.objects.filter(username=username).exists():
                messages.error(request, f"Username '{username}' already exists.")
            else:
                user = User.objects.create_user(
                    username=username,
                    password=password,
                )
                if full_name:
                    parts = full_name.split(' ', 1)
                    user.first_name = parts[0]
                    user.last_name  = parts[1] if len(parts) > 1 else ''
                if role == 'admin':
                    user.is_staff = True
                user.save()
                role_label = 'Admin' if role == 'admin' else 'Faculty / CR'
                messages.success(request, f"User '{username}' added as {role_label}.")

        elif action == 'delete':
            uid = request.POST.get('user_id')
            target = User.objects.filter(id=uid).first()
            if target and target.id != request.user.id:
                target.delete()
                messages.success(request, f"User '{target.username}' deleted.")
            elif target and target.id == request.user.id:
                messages.error(request, "You cannot delete yourself.")

        elif action == 'reset_password':
            uid = request.POST.get('user_id')
            new_pass = request.POST.get('new_password', '').strip()
            target = User.objects.filter(id=uid).first()
            if target and new_pass:
                target.set_password(new_pass)
                target.save()
                messages.success(request, f"Password reset for '{target.username}'.")
            else:
                messages.error(request, "User not found or empty password.")

    return render(request, 'attendance/manage_users.html', {'users': users})


# ─────────────────────────────────────────────────────────────────────────────
# 0c. Add Person — upload photos into Image_Data/<Student|Faculty>/<folder_name>/
# ─────────────────────────────────────────────────────────────────────────────

@user_passes_test(is_admin)
def add_person(request):
    form    = AddPersonForm()
    log     = None
    success = None

    if request.method == 'POST':
        form = AddPersonForm(request.POST, request.FILES)
        if form.is_valid():
            person_type = form.cleaned_data['person_type']
            folder_name = form.cleaned_data['folder_name'].strip()
            photos     = request.FILES.getlist('photos')

            if not photos:
                messages.error(request, "Please select at least one photo.")
            else:
                dest_dir = os.path.join(
                    str(settings.IMAGE_DATA_BASE),
                    person_type,
                    folder_name,
                )
                os.makedirs(dest_dir, exist_ok=True)

                saved = 0
                skipped = 0
                lines = []

                for photo in photos:
                    ext = os.path.splitext(photo.name)[1].lower()
                    if ext not in ('.jpg', '.jpeg', '.png', '.webp'):
                        skipped += 1
                        lines.append(f"  ✗ Skipped (not image): {photo.name}")
                        continue
                    # Use original filename
                    save_path = os.path.join(dest_dir, photo.name)
                    # Avoid overwrite — add suffix if exists
                    if os.path.exists(save_path):
                        base = os.path.splitext(photo.name)[0]
                        save_path = os.path.join(dest_dir, f"{base}_{saved+1}{ext}")

                    with open(save_path, 'wb') as f:
                        for chunk in photo.chunks():
                            f.write(chunk)
                    saved += 1
                    lines.append(f"  ✓ {os.path.basename(save_path)}")

                lines.insert(0, f"Saved {saved} photo(s) to:")
                lines.insert(1, f"  Image_Data/{person_type}/{folder_name}/")
                if skipped:
                    lines.append(f"  Skipped: {skipped} (not image files)")

                log     = "\n".join(lines)
                success = saved > 0

                if success:
                    messages.success(
                        request,
                        f"{saved} photo(s) saved to Image_Data/{person_type}/{folder_name}/"
                    )

    # Show existing folders count for reference
    student_folders  = []
    faculty_folders   = []
    for ptype in ['Student', 'Faculty']:
        base = os.path.join(str(settings.IMAGE_DATA_BASE), ptype)
        if os.path.isdir(base):
            folders = [d for d in os.listdir(base)
                       if os.path.isdir(os.path.join(base, d)) and d != 'process_data']
            if ptype == 'Student':
                student_folders = sorted(folders)
            else:
                faculty_folders = sorted(folders)

    return render(request, 'attendance/add_person.html', {
        'form':           form,
        'log':            log,
        'success':        success,
        'student_folders': student_folders,
        'faculty_folders':  faculty_folders,
    })


# ─────────────────────────────────────────────────────────────────────────────
# 1. Dashboard
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def dashboard(request):
    today = timezone.localdate()

    total_sessions = AttendanceSession.objects.count()
    today_sessions = AttendanceSession.objects.filter(session_date=today).count()
    recent_sessions = AttendanceSession.objects.all()[:6]

    # Aggregate stats
    total_records   = AttendanceRecord.objects.count()
    total_present   = AttendanceRecord.objects.filter(status='present').count()
    total_absent    = AttendanceRecord.objects.filter(status='absent').count()
    total_students  = AttendanceRecord.objects.filter(role='student').values('roll_number').distinct().count()
    total_faculty   = AttendanceRecord.objects.filter(role='faculty').values('roll_number').distinct().count()

    # Today's stats
    today_records  = AttendanceRecord.objects.filter(session__session_date=today)
    today_present  = today_records.filter(status='present').count()
    today_absent   = today_records.filter(status='absent').count()

    # Last 7 days chart data
    days = []
    for i in range(6, -1, -1):
        d = today - timezone.timedelta(days=i)
        count = AttendanceSession.objects.filter(session_date=d).count()
        days.append({'date': d.strftime('%a'), 'sessions': count})

    return render(request, 'attendance/dashboard.html', {
        "total_sessions":  total_sessions,
        "today_sessions":  today_sessions,
        "recent_sessions": recent_sessions,
        "total_records":   total_records,
        "total_present":   total_present,
        "total_absent":    total_absent,
        "total_students":  total_students,
        "total_faculty":   total_faculty,
        "today_present":   today_present,
        "today_absent":    today_absent,
        "chart_days":      days,
    })


# ─────────────────────────────────────────────────────────────────────────────
# 2. Recognize — group photo → detect + recognize → save attendance
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def recognize_view(request):
    form = RecognizeForm()
    if request.method == 'POST':
        form = RecognizeForm(request.POST, request.FILES)
        if form.is_valid():
            subject      = form.cleaned_data.get('subject', '')
            session_date = form.cleaned_data.get('session_date') or timezone.localdate()

            # Get all uploaded files (multiple)
            photos = request.FILES.getlist('group_photos')
            if not photos:
                messages.error(request, "Please select at least one photo.")
                return render(request, 'attendance/recognize.html', {'form': form})

            session = AttendanceSession.objects.create(
                session_date=session_date,
                subject=subject,
            )

            try:
                from .face_service import detect_and_recognize
                from .gps_service  import extract_gps_info

                total_faces      = 0
                total_recognized = 0
                total_unknown    = 0
                seen_rolls       = set()
                records          = []
                saved_photos     = []

                for photo in photos:
                    # Save photo
                    sp = SessionPhoto.objects.create(session=session, image=photo)
                    saved_photos.append(sp)

                    # ── GPS info extract (optional, if stamped) ──────────
                    gps = extract_gps_info(sp.image.path)
                    if gps['is_gps_image']:
                        sp.is_gps_image  = True
                        sp.gps_latitude  = gps['latitude']  or ''
                        sp.gps_longitude = gps['longitude'] or ''
                        sp.gps_address   = gps['address']   or ''
                        sp.gps_date      = gps['date']      or ''
                        sp.gps_time      = gps['time']      or ''
                        sp.save()

                    # ── Face detection + recognition (ALWAYS runs) ────────
                    result = detect_and_recognize(sp.image.path)

                    total_faces      += result['total_faces']
                    total_recognized += result['recognized']
                    total_unknown    += result['unknown']

                    for r in result['results']:
                        roll = r['roll_number']
                        if roll == 'Unknown' or roll in seen_rolls:
                            continue
                        seen_rolls.add(roll)
                        records.append(AttendanceRecord(
                            session=session,
                            roll_number=roll,
                            role=r.get('role', 'student'),
                            student_name=r.get('student_name', ''),
                            faculty_name=r.get('faculty_name', ''),
                            course=r.get('course', ''),
                            semester=r.get('semester', ''),
                            department=r.get('department', ''),
                            mobile_number=r.get('mobile_number', ''),
                            email=r.get('email', ''),
                            admission_year=r.get('admission_year', ''),
                            status='present',
                            similarity=r['similarity'],
                        ))

                session.total_faces = total_faces
                session.recognized   = total_recognized
                session.unknown      = total_unknown
                session.save()

                AttendanceRecord.objects.bulk_create(records)

                messages.success(
                    request,
                    f"Recognition complete — {len(records)} unique students identified, "
                    f"{total_unknown} unknown faces (across {len(saved_photos)} photos).",
                )
                return redirect('attendance:session_detail', session_id=session.id)

            except Exception as exc:
                session.notes = str(exc)
                session.save()
                messages.error(request, f"Recognition failed: {exc}")
                return redirect('attendance:session_detail', session_id=session.id)

    return render(request, 'attendance/recognize.html', {'form': form})


# ─────────────────────────────────────────────────────────────────────────────
# 3. History
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def history_view(request):
    sessions = AttendanceSession.objects.all()
    return render(request, 'attendance/history.html', {'sessions': sessions})


# ─────────────────────────────────────────────────────────────────────────────
# 4. Session Detail
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def session_detail(request, session_id):
    session = get_object_or_404(AttendanceSession, id=session_id)
    records = session.records.all()
    photos      = session.photos.all()
    gps_photos  = photos.filter(is_gps_image=True)

    # Collect annotated image paths for all photos
    annotated_paths = []
    for sp in photos:
        base          = os.path.basename(sp.image.name)
        annotated_rel = f"annotated/annotated_{base}"
        full_path     = os.path.join(str(settings.MEDIA_ROOT), annotated_rel)
        if os.path.exists(full_path):
            annotated_paths.append(annotated_rel)

    # Group records by course (students) or department (faculty)
    grouped = {}
    for rec in records:
        if rec.role == 'faculty':
            group_key = rec.department or 'Unknown Department'
        else:
            group_key = rec.course or 'Unknown Course'
        grouped.setdefault(group_key, []).append(rec)

    sorted_groups = sorted(grouped.items(), key=lambda x: (
        0 if any(r.role == 'faculty' for r in x[1]) else 1,
        x[0]
    ))

    return render(request, 'attendance/session_detail.html', {
        'session':          session,
        'records':          records,
        'sorted_groups':    sorted_groups,
        'photos':           photos,
        'gps_photos':       gps_photos,
        'annotated_paths':  annotated_paths,
        'media_url':        settings.MEDIA_URL,
    })


# ─────────────────────────────────────────────────────────────────────────────
# 5. Export CSV
# ─────────────────────────────────────────────────────────────────────────────

@user_passes_test(is_admin)
def export_csv(request, session_id):
    session = get_object_or_404(AttendanceSession, id=session_id)
    records = session.records.all()

    response = HttpResponse(content_type='text/csv')
    filename = f"attendance_{session.session_date}_{session.subject or 'session'}.csv"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    writer = csv_module.writer(response)

    # ── Attendance Records ────────────────────────────────────────────────
    writer.writerow(['Roll Number', 'Role', 'Name', 'Course / Department',
                     'Semester', 'Admission Year', 'Mobile', 'Email', 'Status', 'Marked At'])
    for rec in records:
        if rec.role == 'faculty':
            name   = rec.faculty_name or rec.roll_number
            course = rec.department or '—'
            sem    = '—'
            adm    = '—'
        else:
            name   = rec.student_name or rec.roll_number
            course = rec.course or '—'
            sem    = rec.semester or '—'
            adm    = rec.admission_year or '—'
        writer.writerow([
            rec.roll_number, rec.get_role_display(), name, course, sem, adm,
            rec.mobile_number or '—', rec.email or '—',
            rec.get_status_display(),
            rec.marked_at.strftime('%Y-%m-%d %H:%M:%S'),
        ])

    # ── GPS Location Info (if any GPS photos were uploaded) ───────────────
    gps_photos = session.photos.filter(is_gps_image=True)
    if gps_photos.exists():
        writer.writerow([])  # blank row separator
        writer.writerow(['--- GPS LOCATION INFO ---'])
        writer.writerow(['Photo', 'Latitude', 'Longitude', 'Address', 'Date', 'Time'])
        for i, sp in enumerate(gps_photos, start=1):
            writer.writerow([
                f"Photo {i}",
                sp.gps_latitude  or '—',
                sp.gps_longitude or '—',
                sp.gps_address   or '—',
                sp.gps_date      or '—',
                sp.gps_time      or '—',
            ])

    return response


# ─────────────────────────────────────────────────────────────────────────────
# 6. Toggle present / absent (AJAX)
# ─────────────────────────────────────────────────────────────────────────────

@require_POST
def toggle_status(request, record_id):
    record        = get_object_or_404(AttendanceRecord, id=record_id)
    record.status = 'absent' if record.status == 'present' else 'present'
    record.save()
    return JsonResponse({'status': record.status, 'label': record.get_status_display()})


# ─────────────────────────────────────────────────────────────────────────────
# 7. Delete session
# ─────────────────────────────────────────────────────────────────────────────

@user_passes_test(is_admin)
def delete_session(request, session_id):
    session = get_object_or_404(AttendanceSession, id=session_id)
    if request.method == 'POST':
        session.delete()
        messages.success(request, f"Session #{session_id} deleted successfully.")
    return redirect('attendance:history')


# ─────────────────────────────────────────────────────────────────────────────
# 8. Pipeline — Crop + Embed (merged Step 1 & 2)
# ─────────────────────────────────────────────────────────────────────────────

@user_passes_test(is_admin)
def pipeline_crop_embed(request):
    """
    User selects Student or Faculty.
    1. Crop raw images → Cropped_Image_Data/<type>/   (raw folder → process_data)
    2. Embed cropped   → Qdrant                       (cropped folder → embedded_img)
    """
    form        = CropAndEmbedForm(initial={'collection_name': settings.COLLECTION_NAME})
    log         = None
    success     = None
    input_path  = os.path.join(str(settings.IMAGE_DATA_BASE),   'Student')
    output_path = os.path.join(str(settings.CROPPED_DATA_BASE), 'Student')

    if request.method == 'POST':
        form = CropAndEmbedForm(request.POST)
        if form.is_valid():
            person_type     = form.cleaned_data['person_type']
            input_folder    = form.cleaned_data['input_folder']
            output_folder   = form.cleaned_data['output_folder']
            collection_name = settings.COLLECTION_NAME
            input_path      = input_folder
            output_path     = output_folder

            try:
                # Step 1: Crop → move raw to process_data
                crop_log, crop_ok = _run_crop_inline(input_folder, output_folder)

                # Step 2: Embed → move cropped to embedded_img
                embed_log, embed_ok = _run_embed_inline(output_folder, collection_name)

                log     = crop_log + "\n\n" + ("=" * 50) + "\n\n" + embed_log
                success = crop_ok and embed_ok

                if success:
                    messages.success(
                        request,
                        f"{person_type} pipeline complete — faces cropped, "
                        "embeddings uploaded to Qdrant!"
                    )
                else:
                    messages.error(request, "Pipeline finished with some errors. See log.")

            except Exception as exc:
                log     = str(exc)
                success = False
                messages.error(request, f"Pipeline failed: {exc}")

    return render(request, 'attendance/pipeline_crop_embed.html', {
        'form':        form,
        'log':         log,
        'success':     success,
        'input_path':  input_path,
        'output_path': output_path,
    })


def _run_crop_inline(input_folder, output_folder):
    """Crop & align faces to 112×112, then move processed folders to process_data.
    Returns (log_text, bool)."""
    import cv2
    import shutil
    from pathlib import Path
    from insightface.app import FaceAnalysis
    from insightface.utils import face_align

    IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

    output_path = Path(output_folder)
    output_path.mkdir(parents=True, exist_ok=True)

    # process_data folder: Image_Data/process_data/<Student|Faculty>/
    input_path   = Path(input_folder)
    person_type  = input_path.name                          # "Student" or "Faculty"
    process_base = input_path.parent / "process_data" / person_type
    process_base.mkdir(parents=True, exist_ok=True)

    app = FaceAnalysis(
        name=settings.INSIGHTFACE_MODEL,
        providers=["CoreMLExecutionProvider", "CPUExecutionProvider"],
    )
    app.prepare(ctx_id=0, det_size=settings.INSIGHTFACE_DET_SIZE)

    person_folders = sorted(
        [f for f in input_path.iterdir() if f.is_dir()],
        key=lambda x: x.name,
    )

    total = successful = no_face = multi = errors = 0
    moved = 0
    lines = [
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "STEP 1 — CROP FACES",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f"Input      : {input_folder}",
        f"Output     : {output_folder}",
        f"Processed  : {process_base}",
        f"Folders    : {len(person_folders)}",
        "",
    ]

    for person_folder in person_folders:
        person_id     = person_folder.name
        person_output = output_path / person_id
        person_output.mkdir(parents=True, exist_ok=True)

        image_paths = sorted([
            p for p in person_folder.iterdir()
            if p.suffix.lower() in IMAGE_EXTENSIONS
        ])
        lines.append(f"[{person_id}] — {len(image_paths)} images")

        folder_successful = 0
        folder_errors     = 0

        for image_path in image_paths:
            total += 1
            try:
                img = cv2.imread(str(image_path))
                if img is None:
                    lines.append(f"  ✗ Cannot read: {image_path.name}")
                    folder_errors += 1
                    errors += 1
                    continue

                faces = app.get(img)

                if len(faces) == 0:
                    lines.append(f"  ✗ No face: {image_path.name}")
                    no_face += 1
                    continue

                if len(faces) > 1:
                    lines.append(f"  ✗ Multi({len(faces)}): {image_path.name}")
                    multi += 1
                    continue

                aligned  = face_align.norm_crop(img, landmark=faces[0].kps, image_size=112)
                out_file = person_output / f"{image_path.stem}.jpg"
                cv2.imwrite(str(out_file), aligned)
                successful     += 1
                folder_successful += 1
                lines.append(f"  ✓ {image_path.name} → 112×112")

            except Exception as exc:
                errors        += 1
                folder_errors += 1
                lines.append(f"  ✗ ERROR {image_path.name}: {exc}")

        # ── Move this person's folder to process_data after crop ──────────
        dest = process_base / person_id
        try:
            if dest.exists():
                # Already exists — merge by moving contents
                for f in person_folder.iterdir():
                    shutil.move(str(f), str(dest / f.name))
                person_folder.rmdir()
            else:
                shutil.move(str(person_folder), str(dest))
            moved += 1
            lines.append(f"  → Moved to process_data/{person_type}/{person_id}")
        except Exception as exc:
            lines.append(f"  ⚠ Could not move {person_id}: {exc}")

    lines += [
        "",
        f"Total images   : {total}",
        f"Cropped OK     : {successful}",
        f"No face        : {no_face}",
        f"Multiple faces : {multi}",
        f"Errors         : {errors}",
        f"Folders moved  : {moved} → process_data/{person_type}/",
    ]
    return "\n".join(lines), (errors == 0 and successful > 0)


def _run_embed_inline(cropped_folder, collection_name):
    """Generate embeddings and upload to Qdrant, then move processed folders to embedded_img.
    Returns (log_text, bool)."""
    import cv2
    import uuid
    import shutil
    import numpy as np
    from pathlib import Path
    from insightface.app import FaceAnalysis
    from qdrant_client import QdrantClient, models as qdrant_models

    IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    BATCH_SIZE       = 64

    client = QdrantClient(url=settings.QDRANT_URL)
    if not client.collection_exists(collection_name):
        raise ValueError(
            f"Collection '{collection_name}' does not exist in Qdrant. "
            "Please create it first."
        )

    app = FaceAnalysis(
        name=settings.INSIGHTFACE_MODEL,
        providers=["CPUExecutionProvider"],
    )
    app.prepare(ctx_id=0, det_size=settings.INSIGHTFACE_DET_SIZE)
    rec_model = app.models["recognition"]

    # embedded_img folder: Cropped_Image_Data/embedded_img/<Student|Faculty>/
    cropped_path = Path(cropped_folder)
    person_type  = cropped_path.name                               # "Student" or "Faculty"
    embedded_base = cropped_path.parent / "embedded_img" / person_type
    embedded_base.mkdir(parents=True, exist_ok=True)

    person_folders = sorted(
        f for f in os.listdir(cropped_folder)
        if os.path.isdir(os.path.join(cropped_folder, f)) and f != ".DS_Store"
    )

    lines = [
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "STEP 2 — GENERATE & UPLOAD EMBEDDINGS",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f"Cropped folder : {cropped_folder}",
        f"Collection     : {collection_name}",
        f"Embedded dest  : {embedded_base}",
        f"Folders        : {len(person_folders)}",
        "",
    ]

    points_batch = []
    total = successful = failed = skipped = uploaded = moved = 0

    def upload_batch(pts):
        nonlocal uploaded
        if pts:
            client.upsert(collection_name=collection_name, points=pts, wait=True)
            uploaded += len(pts)
            pts.clear()

    for roll_number in person_folders:
        person_path = os.path.join(cropped_folder, roll_number)
        img_count   = 0
        img_errors  = 0

        for image_name in sorted(os.listdir(person_path)):
            if not image_name.lower().endswith(IMAGE_EXTENSIONS):
                continue
            total += 1
            image_path = os.path.join(person_path, image_name)
            try:
                img = cv2.imread(image_path)
                if img is None:
                    failed += 1
                    img_errors += 1
                    lines.append(f"  ✗ Cannot read: {image_name}")
                    continue

                if img.shape[:2] != (112, 112):
                    skipped += 1
                    lines.append(f"  ✗ Wrong size {img.shape[:2]}: {image_name}")
                    continue

                feature   = rec_model.get_feat(img)
                embedding = np.asarray(feature, dtype=np.float32).reshape(-1)

                if embedding.shape[0] != 512:
                    failed += 1
                    img_errors += 1
                    lines.append(f"  ✗ Bad dim {embedding.shape}: {image_name}")
                    continue

                relative_path = f"{roll_number}/{image_name}"
                point_id      = str(uuid.uuid5(
                    uuid.NAMESPACE_URL, f"student_faces/{relative_path}"
                ))

                points_batch.append(qdrant_models.PointStruct(
                    id=point_id,
                    vector=embedding.tolist(),
                    payload={
                        "roll_number": roll_number,
                        "image_name":  image_name,
                        "image_path":  relative_path,
                    },
                ))
                successful += 1
                img_count  += 1

                if len(points_batch) >= BATCH_SIZE:
                    upload_batch(points_batch)

            except Exception as exc:
                failed     += 1
                img_errors += 1
                lines.append(f"  ✗ ERROR {image_name}: {exc}")

        lines.append(f"[{roll_number}] — {img_count} embeddings done")

        # ── Move this person's cropped folder to embedded_img ─────────────
        dest = embedded_base / roll_number
        try:
            if dest.exists():
                # Merge — move individual files
                for f in Path(person_path).iterdir():
                    shutil.move(str(f), str(dest / f.name))
                Path(person_path).rmdir()
            else:
                shutil.move(person_path, str(dest))
            moved += 1
            lines.append(f"  → Moved to embedded_img/{person_type}/{roll_number}")
        except Exception as exc:
            lines.append(f"  ⚠ Could not move {roll_number}: {exc}")

    upload_batch(points_batch)

    final_count = client.count(collection_name=collection_name, exact=True).count
    lines += [
        "",
        f"Persons          : {len(person_folders)}",
        f"Images processed : {total}",
        f"Uploaded         : {uploaded}",
        f"Failed           : {failed}",
        f"Skipped          : {skipped}",
        f"Folders moved    : {moved} → embedded_img/{person_type}/",
        f"Total in Qdrant  : {final_count}",
    ]
    return "\n".join(lines), (failed == 0 and successful > 0)


# ─────────────────────────────────────────────────────────────────────────────
# 9. Pipeline — Step 3: Update Metadata
# ─────────────────────────────────────────────────────────────────────────────

@user_passes_test(is_admin)
def pipeline_metadata(request):
    csv_form    = UpdateMetadataForm()
    manual_form = ManualMetadataForm()
    csv_log     = None
    csv_success = None
    manual_log  = None
    manual_success = None

    # ── CSV Upload ────────────────────────────────────────────────────────────
    if request.method == 'POST' and 'submit_csv' in request.POST:
        csv_form = UpdateMetadataForm(request.POST, request.FILES)
        if csv_form.is_valid():
            try:
                csv_log, csv_success = _run_metadata_inline(
                    csv_form.cleaned_data['csv_file'],
                    settings.COLLECTION_NAME,
                )
                if csv_success:
                    messages.success(request, "CSV metadata updated successfully in Qdrant!")
                else:
                    messages.error(request, "CSV update finished with some issues. See log.")
            except Exception as exc:
                csv_log     = str(exc)
                csv_success = False
                messages.error(request, f"CSV update failed: {exc}")

    # ── Manual Single Entry ───────────────────────────────────────────────────
    elif request.method == 'POST' and 'submit_manual' in request.POST:
        manual_form = ManualMetadataForm(request.POST)
        if manual_form.is_valid():
            cleaned = manual_form.cleaned_data
            cleaned['collection_name'] = settings.COLLECTION_NAME
            try:
                manual_log, manual_success = _run_manual_metadata(cleaned)
                if manual_success:
                    messages.success(
                        request,
                        f"Metadata updated for roll number: "
                        f"{manual_form.cleaned_data['roll_number']}"
                    )
                else:
                    messages.error(request, f"Update issue: {manual_log}")
            except Exception as exc:
                manual_log     = str(exc)
                manual_success = False
                messages.error(request, f"Manual update failed: {exc}")

    return render(request, 'attendance/pipeline_metadata.html', {
        'csv_form':       csv_form,
        'manual_form':    manual_form,
        'csv_log':        csv_log,
        'csv_success':    csv_success,
        'manual_log':     manual_log,
        'manual_success': manual_success,
    })


def _run_metadata_inline(csv_file, collection_name):
    """
    Read uploaded CSV and update Qdrant payload.

    Rules:
    - Only 'roll_number' column is required (identity key).
    - Every other column present in the CSV is used to update that field.
    - Columns absent from the CSV are NOT touched in Qdrant (partial update).
    - Empty/blank cell values are skipped (not overwritten).

    Supported columns (any subset):
      student_name, faculty_name, course, semester, department,
      mobile_number, email, admission_year, role
    """
    import pandas as pd
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Filter, FieldCondition, MatchValue, FilterSelector

    content = csv_file.read()
    try:
        df = pd.read_csv(io.BytesIO(content), dtype=str, encoding="utf-8")
    except Exception:
        df = pd.read_csv(io.BytesIO(content), dtype=str, encoding="cp1252")

    # Normalise column names
    df.columns = [c.strip().lower().replace(' ', '_') for c in df.columns]

    if 'roll_number' not in df.columns:
        raise ValueError("CSV must have a 'roll_number' column.")

    df['roll_number'] = df['roll_number'].astype(str).str.strip()

    # Remove rows with empty roll_number
    df = df[df['roll_number'] != '']

    if df['roll_number'].duplicated().any():
        raise ValueError("Duplicate roll_number values found in CSV.")

    # All known updatable columns (besides roll_number)
    KNOWN_COLUMNS = {
        'student_name', 'faculty_name', 'course', 'semester',
        'department', 'mobile_number', 'email', 'admission_year', 'role',
    }

    # Columns actually present in this CSV (excluding roll_number)
    present_cols = [c for c in df.columns if c in KNOWN_COLUMNS]

    # Integer columns
    INT_COLS = {'semester', 'admission_year'}

    lines = [
        f"Columns found  : roll_number + {', '.join(present_cols) if present_cols else '(none)'}",
        f"Rows           : {len(df)}",
        "",
    ]

    client = QdrantClient(url=settings.QDRANT_URL)
    updated       = 0
    missing_rolls = []

    for _, row in df.iterrows():
        roll = row['roll_number']

        # Build payload from only the present columns that have a non-blank value
        payload = {}
        for col in present_cols:
            val = str(row.get(col, '') or '').strip()
            if not val:
                continue                   # skip empty cells
            if col in INT_COLS:
                try:
                    payload[col] = int(float(val))
                except (ValueError, TypeError):
                    pass                   # skip bad int values silently
            else:
                payload[col] = val

        if not payload:
            lines.append(f"  ⚠ Skipped {roll} — no valid fields to update")
            continue

        # Filter for this roll_number only
        roll_filter = Filter(
            must=[FieldCondition(key="roll_number", match=MatchValue(value=roll))]
        )

        count = client.count(
            collection_name=collection_name,
            count_filter=roll_filter, exact=True,
        ).count

        if count == 0:
            missing_rolls.append(roll)
            lines.append(f"  ⚠ Not in Qdrant: {roll}")
            continue

        client.set_payload(
            collection_name=collection_name,
            payload=payload,
            points=FilterSelector(filter=roll_filter),
            wait=True,
        )
        updated += count
        # Build a readable summary of what was updated
        summary = ', '.join(f"{k}={v}" for k, v in payload.items())
        lines.append(f"  ✓ {roll} — {summary} → {count} pts")

    lines += [
        "",
        f"Updated points : {updated}",
        f"Missing rolls  : {missing_rolls if missing_rolls else 'None'}",
    ]
    return "\n".join(lines), (len(missing_rolls) == 0)

    lines += [
        "",
        f"Updated points : {updated}",
        f"Missing rolls  : {missing_rolls if missing_rolls else 'None'}",
    ]
    return "\n".join(lines), (len(missing_rolls) == 0)


def _run_manual_metadata(cleaned_data: dict):
    """Update Qdrant payload for a single roll_number using a Qdrant filter."""
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Filter, FieldCondition, MatchValue, FilterSelector

    roll            = cleaned_data['roll_number'].strip()
    ptype           = cleaned_data['person_type']
    collection_name = cleaned_data['collection_name'].strip()

    # ── Build payload ──────────────────────────────────────────────────────
    if ptype == 'student':
        payload = {
            'role':         'student',
            'student_name': cleaned_data.get('student_name', '').strip(),
            'course':       cleaned_data.get('course', '').strip(),
            'semester':     int(cleaned_data.get('semester') or 0),
        }
        display = payload['student_name']
    else:
        payload = {
            'role':         'faculty',
            'faculty_name': cleaned_data.get('faculty_name', '').strip(),
            'department':   cleaned_data.get('department', '').strip(),
        }
        display = payload['faculty_name']

    # Common — mobile, email always included now (mandatory)
    mobile = (cleaned_data.get('mobile_number') or '').strip()
    email  = (cleaned_data.get('email') or '').strip()
    adm_yr = cleaned_data.get('admission_year')

    if mobile:
        payload['mobile_number'] = mobile
    if email:
        payload['email'] = email
    if adm_yr and ptype == 'student':
        payload['admission_year'] = int(adm_yr)

    client = QdrantClient(url=settings.QDRANT_URL)

    roll_filter = Filter(
        must=[FieldCondition(key="roll_number", match=MatchValue(value=roll))]
    )
    matching = client.count(
        collection_name=collection_name, count_filter=roll_filter, exact=True,
    ).count

    if matching == 0:
        return (
            f"Roll number '{roll}' not found in collection '{collection_name}'.\n"
            "Make sure embeddings are uploaded first (Step 1).",
            False,
        )

    client.set_payload(
        collection_name=collection_name,
        payload=payload,
        points=FilterSelector(filter=roll_filter),
        wait=True,
    )

    lines = [
        f"✓ Roll          : {roll}",
        f"  Name          : {display}",
        f"  Role          : {ptype}",
        f"  Points updated: {matching}",
    ]
    if ptype == 'student':
        lines.append(f"  Course        : {payload.get('course', '')}  Sem: {payload.get('semester', '')}")
        if adm_yr:
            lines.append(f"  Admission Year: {adm_yr}")
    else:
        lines.append(f"  Department    : {payload.get('department', '')}")

    if mobile:
        lines.append(f"  Mobile        : {mobile}")
    if email:
        lines.append(f"  Email         : {email}")

    return "\n".join(lines), True


# ─────────────────────────────────────────────────────────────────────────────
# Legacy redirects
# ─────────────────────────────────────────────────────────────────────────────

def run_crop(request):
    return redirect('attendance:pipeline_crop_embed')

def run_embed(request):
    return redirect('attendance:pipeline_crop_embed')

def run_metadata(request):
    return redirect('attendance:pipeline_metadata')
