from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import AcademicYear, Branch, User, UserBranchAccess


def style(form):
    for field in form.fields.values():
        if not isinstance(field.widget, forms.CheckboxInput):
            field.widget.attrs.setdefault("class", "form-control")


class Styled:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        style(self)


DATE = forms.DateInput(attrs={"type": "date"})


class LoginForm(Styled, AuthenticationForm):
    pass


class BranchForm(Styled, forms.ModelForm):
    class Meta:
        model = Branch
        fields = ["name", "code", "address", "phone", "is_active"]


class AcademicYearForm(Styled, forms.ModelForm):
    # Not a model field here: AcademicYear.save() un-marks the previous current year itself.
    make_current = forms.BooleanField(required=False, label="Make this the current year")

    class Meta:
        model = AcademicYear
        fields = ["name", "start_date", "end_date"]
        widgets = {"start_date": DATE, "end_date": DATE}

    def clean(self):
        data = super().clean()
        if data.get("start_date") and data.get("end_date") and data["end_date"] <= data["start_date"]:
            raise forms.ValidationError("The end date must be after the start date.")
        return data

    def save(self, commit=True):
        year = super().save(commit=False)
        year.is_current = self.cleaned_data["make_current"]
        if commit:
            year.save()
        return year


class NewUserForm(Styled, UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email"]


class AccessForm(Styled, forms.ModelForm):
    class Meta:
        model = UserBranchAccess
        fields = ["user", "branch", "group", "valid_from", "valid_to"]
        widgets = {"valid_from": DATE, "valid_to": DATE}

    def clean(self):
        data = super().clean()
        if data.get("valid_from") and data.get("valid_to") and data["valid_to"] < data["valid_from"]:
            raise forms.ValidationError("'Valid to' cannot be before 'valid from'.")
        return data
