from django.contrib import admin
from .models import AttendanceSession, AttendanceRecord, SessionPhoto


class SessionPhotoInline(admin.TabularInline):
    model         = SessionPhoto
    extra         = 0
    readonly_fields = ('image', 'uploaded_at')


class AttendanceRecordInline(admin.TabularInline):
    model         = AttendanceRecord
    extra         = 0
    fields        = ('roll_number', 'role', 'student_name', 'faculty_name',
                     'course', 'department', 'semester', 'status', 'similarity')
    readonly_fields = ('similarity', 'marked_at')


@admin.register(AttendanceSession)
class AttendanceSessionAdmin(admin.ModelAdmin):
    list_display  = ('id', 'session_date', 'subject', 'total_faces',
                     'recognized', 'unknown', 'created_at')
    list_filter   = ('session_date',)
    search_fields = ('subject',)
    inlines       = [SessionPhotoInline, AttendanceRecordInline]


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display  = ('roll_number', 'role', 'student_name', 'faculty_name',
                     'course', 'department', 'semester', 'session',
                     'status', 'similarity', 'marked_at')
    list_filter   = ('role', 'status', 'session__session_date')
    search_fields = ('roll_number', 'student_name', 'faculty_name')
