from django.urls import path
from . import views

app_name = 'attendance'

urlpatterns = [
    # ── Auth ────────────────────────────────────────────────────────────────
    path('login/',  views.login_view,  name='login'),
    path('logout/', views.logout_view, name='logout'),

    # ── User Management (admin only) ───────────────────────────────────────
    path('users/', views.manage_users, name='manage_users'),
    path('add-person/', views.add_person, name='add_person'),

    # ── Dashboard ───────────────────────────────────────────────────────────
    path('', views.dashboard, name='dashboard'),

    # ── Take Attendance ──────────────────────────────────────────────────────
    path('recognize/', views.recognize_view, name='recognize'),

    # ── History ──────────────────────────────────────────────────────────────
    path('history/',                          views.history_view,   name='history'),
    path('session/<int:session_id>/',         views.session_detail, name='session_detail'),
    path('session/<int:session_id>/export/',  views.export_csv,     name='export_csv'),
    path('session/<int:session_id>/delete/',  views.delete_session, name='delete_session'),

    # ── AJAX ──────────────────────────────────────────────────────────────────
    path('record/<int:record_id>/toggle/', views.toggle_status, name='toggle_status'),

    # ── Pipeline (admin only) ────────────────────────────────────────────────
    path('pipeline/crop-embed/', views.pipeline_crop_embed, name='pipeline_crop_embed'),
    path('pipeline/metadata/',   views.pipeline_metadata,   name='pipeline_metadata'),

    # ── Legacy redirects ──────────────────────────────────────────────────────
    path('pipeline/crop/',          views.run_crop,     name='run_crop'),
    path('pipeline/embed/',         views.run_embed,    name='run_embed'),
    path('pipeline/metadata-old/',  views.run_metadata, name='run_metadata'),
]
