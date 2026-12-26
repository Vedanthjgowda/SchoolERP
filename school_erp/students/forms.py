from django import forms

from core.forms import DATE, Styled
from core.models import Branch

from .models import Enrollment, Guardian, Section, Student, StudentGuardian


class StudentForm(Styled, forms.ModelForm):
    gender = forms.ChoiceField(required=False, choices=[("", "Select"), ("male", "Male"), ("female", "Female")])

    class Meta:
        model = Student
        fields = ["branch", "admission_no", "first_name", "last_name", "date_of_birth", "gender",
                  "address", "photo", "admission_date", "status"]
        widgets = {"date_of_birth": DATE, "admission_date": DATE, "address": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, branch_ids, **kwargs):
        super().__init__(*args, **kwargs)
        allowed = set(branch_ids)
        if self.instance.pk:  # keeping the current admission branch is always allowed
            allowed.add(self.instance.branch_id)
        self.fields["branch"].queryset = Branch.objects.filter(pk__in=allowed)


class EnrollmentForm(Styled, forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ["academic_year", "branch", "section", "roll_no", "start_date"]
        widgets = {"start_date": DATE}

    def __init__(self, *args, branch_ids, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branch"].queryset = Branch.objects.filter(pk__in=branch_ids)
        self.fields["section"].queryset = (Section.objects.filter(school_class__branch_id__in=branch_ids)
                                           .select_related("school_class__branch"))

    def clean(self):
        data = super().clean()
        year = data.get("academic_year")
        if year and Enrollment.objects.filter(student=self.instance.student, academic_year=year,
                                              status=Enrollment.Status.ENROLLED).exists():
            raise forms.ValidationError("This student is already enrolled for that year. Use Transfer instead.")
        return data


class GuardianForm(Styled, forms.ModelForm):
    class Meta:
        model = Guardian
        fields = ["name", "phone", "email", "occupation"]


class StudentGuardianForm(Styled, forms.ModelForm):
    class Meta:
        model = StudentGuardian
        fields = ["relation", "is_primary", "receives_alerts"]


class TransferForm(Styled, forms.Form):
    to_section = forms.ModelChoiceField(queryset=Section.objects.none(), label="Receiving section")
    transfer_date = forms.DateField(widget=DATE)
    reason = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))
    approver_username = forms.CharField()
    approver_password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, *args, enrollment, **kwargs):
        super().__init__(*args, **kwargs)
        self.enrollment = enrollment
        self.fields["to_section"].queryset = (Section.objects.exclude(school_class__branch=enrollment.branch)
                                              .select_related("school_class__branch"))

    def clean_transfer_date(self):
        value = self.cleaned_data["transfer_date"]
        if value < self.enrollment.start_date:
            raise forms.ValidationError("This is before the current enrollment started.")
        return value


class ImportForm(Styled, forms.Form):
    branch = forms.ModelChoiceField(queryset=Branch.objects.none())
    file = forms.FileField(label="CSV or .xlsx file")

    def __init__(self, *args, branch_ids, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branch"].queryset = Branch.objects.filter(pk__in=branch_ids, is_active=True)

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith((".csv", ".xlsx")):
            raise forms.ValidationError("Upload a .csv or .xlsx file.")
        if f.size > 2 * 1024 * 1024:
            raise forms.ValidationError("The file must be under 2 MB.")
        return f
