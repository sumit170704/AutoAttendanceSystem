from django.db import models
from django.utils import timezone


class AttendanceSession(models.Model):
    session_date = models.DateField(default=timezone.now)
    subject      = models.CharField(max_length=100, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    total_faces  = models.PositiveIntegerField(default=0)
    recognized   = models.PositiveIntegerField(default=0)
    unknown      = models.PositiveIntegerField(default=0)
    notes        = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Session {self.id} — {self.session_date} ({self.subject or 'No subject'})"


class SessionPhoto(models.Model):
    """Each uploaded group photo linked to a session."""
    session     = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name='photos')
    image       = models.ImageField(upload_to='group_photos/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    # GPS metadata (populated only for GPS-stamped images)
    is_gps_image   = models.BooleanField(default=False)
    gps_latitude   = models.CharField(max_length=30, blank=True)
    gps_longitude  = models.CharField(max_length=30, blank=True)
    gps_address    = models.TextField(blank=True)
    gps_date       = models.CharField(max_length=30, blank=True)
    gps_time       = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"Photo {self.id} — Session {self.session_id}"


class AttendanceRecord(models.Model):
    STATUS_CHOICES = [
        ('present', 'Present'),
        ('absent',  'Absent'),
        ('unknown', 'Unknown'),
    ]
    ROLE_CHOICES = [
        ('student', 'Student'),
        ('faculty', 'Faculty'),
        ('unknown', 'Unknown'),
    ]

    session      = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name='records')
    roll_number  = models.CharField(max_length=50)
    role         = models.CharField(max_length=10, choices=ROLE_CHOICES, default='student')
    status       = models.CharField(max_length=10, choices=STATUS_CHOICES, default='present')
    similarity   = models.FloatField(default=0.0)
    marked_at    = models.DateTimeField(auto_now_add=True)

    student_name = models.CharField(max_length=150, blank=True)
    course       = models.CharField(max_length=100, blank=True)
    semester     = models.CharField(max_length=20,  blank=True)
    admission_year = models.CharField(max_length=10, blank=True)

    faculty_name = models.CharField(max_length=150, blank=True)
    department   = models.CharField(max_length=150, blank=True)

    # Contact info
    mobile_number = models.CharField(max_length=15, blank=True)
    email         = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering        = ['roll_number']
        unique_together = ['session', 'roll_number']

    def __str__(self):
        return f"{self.roll_number} – {self.session}"
