import os
from django import forms
from django.conf import settings
from django.utils import timezone


class RecognizeForm(forms.Form):
    group_photos = forms.FileField(
        label="Group Photos",
        widget=forms.ClearableFileInput(attrs={
            'accept': 'image/*',
            'id': 'id_group_photos',
        }),
    )
    subject = forms.CharField(
        max_length=100, required=False, label="Subject / Lecture",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Data Structures'}),
    )
    session_date = forms.DateField(
        required=False, label="Date", initial=timezone.localdate,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )


class CropAndEmbedForm(forms.Form):
    PERSON_TYPE_CHOICES = [('Student', 'Student'), ('Faculty', 'Faculty')]
    person_type = forms.ChoiceField(
        choices=PERSON_TYPE_CHOICES, label="Person Type",
        widget=forms.RadioSelect, initial='Student',
    )

    def clean(self):
        cleaned     = super().clean()
        person_type = cleaned.get('person_type', 'Student')
        input_path  = os.path.join(str(settings.IMAGE_DATA_BASE),   person_type)
        output_path = os.path.join(str(settings.CROPPED_DATA_BASE), person_type)
        if not os.path.isdir(input_path):
            raise forms.ValidationError(f"Input folder not found: {input_path}")
        subdirs = [
            d for d in os.listdir(input_path)
            if os.path.isdir(os.path.join(input_path, d)) and d not in ('.DS_Store', 'process_data')
        ]
        if not subdirs:
            raise forms.ValidationError(
                f"No new person folders found in: {input_path}\n"
                "Add roll-number folders with images before running."
            )
        cleaned['input_folder']  = input_path
        cleaned['output_folder'] = output_path
        return cleaned


class UpdateMetadataForm(forms.Form):
    csv_file = forms.FileField(
        label="Student / Faculty CSV File",
        help_text=(
            "Student CSV: roll_number, student_name, course, semester, "
            "mobile_number (opt), email (opt), admission_year (opt)  |  "
            "Faculty CSV: roll_number, faculty_name, department, "
            "mobile_number (opt), email (opt)"
        ),
        widget=forms.FileInput(attrs={'accept': '.csv'}),
    )

    def clean_csv_file(self):
        f = self.cleaned_data['csv_file']
        if not f.name.lower().endswith('.csv'):
            raise forms.ValidationError("Only .csv files are allowed.")
        return f


class ManualMetadataForm(forms.Form):
    PERSON_TYPE_CHOICES = [('student', 'Student'), ('faculty', 'Faculty')]

    person_type = forms.ChoiceField(
        choices=PERSON_TYPE_CHOICES, label="Person Type",
        widget=forms.RadioSelect, initial='student',
    )
    roll_number = forms.CharField(
        max_length=50, label="Roll Number",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. 250160450050', 'class': 'form-control'}),
    )

    # ── Student fields ──────────────────────────────────────────
    student_name = forms.CharField(
        max_length=150, required=False, label="Student Name",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Rahul Sharma', 'class': 'form-control'}),
    )
    course = forms.CharField(
        max_length=100, required=False, label="Course",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. MScIT', 'class': 'form-control'}),
    )
    semester = forms.IntegerField(
        required=False, label="Semester", min_value=1, max_value=10,
        widget=forms.NumberInput(attrs={'placeholder': 'e.g. 3', 'class': 'form-control'}),
    )
    admission_year = forms.IntegerField(
        required=True, label="Admission Year", min_value=2000, max_value=2100,
        widget=forms.NumberInput(attrs={'placeholder': 'e.g. 2024', 'class': 'form-control'}),
    )

    # ── Faculty fields ──────────────────────────────────────────
    faculty_name = forms.CharField(
        max_length=150, required=False, label="Faculty Name",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Dr. Priya Patel', 'class': 'form-control'}),
    )
    department = forms.CharField(
        max_length=150, required=False, label="Department",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. Computer Science', 'class': 'form-control'}),
    )

    # ── Common fields (both student & faculty) ──────────────────
    mobile_number = forms.CharField(
        max_length=15, required=True, label="Mobile Number",
        widget=forms.TextInput(attrs={'placeholder': 'e.g. 9876543210', 'class': 'form-control'}),
    )
    email = forms.EmailField(
        required=True, label="Email ID",
        widget=forms.EmailInput(attrs={'placeholder': 'e.g. rahul@example.com', 'class': 'form-control'}),
    )

    def clean(self):
        cleaned = super().clean()
        ptype   = cleaned.get('person_type', 'student')
        roll    = (cleaned.get('roll_number') or '').strip()
        if not roll:
            self.add_error('roll_number', 'Roll number is required.')

        if ptype == 'student':
            if not (cleaned.get('student_name') or '').strip():
                self.add_error('student_name', 'Student name is required.')
            if not (cleaned.get('course') or '').strip():
                self.add_error('course', 'Course is required.')
            if not cleaned.get('semester'):
                self.add_error('semester', 'Semester is required.')
            if not cleaned.get('admission_year'):
                self.add_error('admission_year', 'Admission year is required.')
        else:
            if not (cleaned.get('faculty_name') or '').strip():
                self.add_error('faculty_name', 'Faculty name is required.')
            if not (cleaned.get('department') or '').strip():
                self.add_error('department', 'Department is required.')

        # Common — required for both
        if not (cleaned.get('mobile_number') or '').strip():
            self.add_error('mobile_number', 'Mobile number is required.')
        if not (cleaned.get('email') or '').strip():
            self.add_error('email', 'Email ID is required.')

        return cleaned


class AddPersonForm(forms.Form):
    PERSON_TYPE_CHOICES = [('Student', 'Student'), ('Faculty', 'Faculty')]
    person_type = forms.ChoiceField(
        choices=PERSON_TYPE_CHOICES, label="Person Type",
        widget=forms.RadioSelect, initial='Student',
    )
    folder_name = forms.CharField(
        max_length=100, label="Folder Name (Roll Number / ID)",
        widget=forms.TextInput(attrs={
            'placeholder': 'e.g. 250160450050 or CS006', 'class': 'form-control',
        }),
    )
    photos = forms.FileField(
        label="Photos",
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*', 'id': 'id_photos'}),
    )

    def clean_folder_name(self):
        name = self.cleaned_data['folder_name'].strip()
        if not name:
            raise forms.ValidationError("Folder name is required.")
        if '/' in name or '\\' in name or '..' in name:
            raise forms.ValidationError("Folder name cannot contain /, \\, or ..")
        return name
