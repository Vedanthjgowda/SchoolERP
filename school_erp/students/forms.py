from django import forms

from core.models import AcademicYear, Branch
from .models import Enrollment, Guardian, Section, Student, StudentGuardian


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ["branch", "admission_no", "first_name", "last_name", "date_of_birth", "gender", "address", "photo", "admission_date", "status"]
        widgets = {
            "branch": forms.Select(attrs={"class": "form-control"}),
            "admission_no": forms.TextInput(attrs={"class": "form-control"}),
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "date_of_birth": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "gender": forms.Select(choices=[("", "Select"), ("male", "Male"), ("female", "Female")], attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "admission_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "status": forms.Select(attrs={"class": "form-control"}),
        }


class EnrollmentForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ["student", "academic_year", "branch", "section", "roll_no", "start_date", "end_date", "status"]
        widgets = {field: forms.Select(attrs={"class": "form-control"}) for field in ["student", "academic_year", "branch", "section", "status"]}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["roll_no"].widget.attrs.update({"class": "form-control"})
        self.fields["start_date"].widget.attrs.update({"class": "form-control", "type": "date"})
        self.fields["end_date"].widget.attrs.update({"class": "form-control", "type": "date"})


class GuardianForm(forms.ModelForm):
    class Meta:
        model = Guardian
        fields = ["name", "phone", "email", "occupation"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "occupation": forms.TextInput(attrs={"class": "form-control"}),
        }


class StudentGuardianForm(forms.ModelForm):
    class Meta:
        model = StudentGuardian
        fields = ["guardian", "relation", "is_primary", "receives_alerts"]
        widgets = {
            "guardian": forms.Select(attrs={"class": "form-control"}),
            "relation": forms.TextInput(attrs={"class": "form-control"}),
        }
