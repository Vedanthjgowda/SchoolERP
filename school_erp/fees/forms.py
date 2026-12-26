import uuid

from django import forms
from django.contrib.auth import authenticate

from core.forms import DATE, Styled
from core.models import Branch

from .models import FeeHead, FeeStructure, Payment


class Approval(forms.Form):
    """A second person signs off by entering their own login."""
    approver_username = forms.CharField()
    approver_password = forms.CharField(widget=forms.PasswordInput)

    def clean(self):
        data = super().clean()
        if data.get("approver_username") and data.get("approver_password"):
            data["approver"] = authenticate(username=data["approver_username"], password=data["approver_password"])
            if data["approver"] is None:
                raise forms.ValidationError("Approver login is incorrect or temporarily locked.")
        return data


class PaymentForm(Styled, forms.Form):
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2)
    mode = forms.ChoiceField(choices=Payment.Mode.choices)
    reference = forms.CharField(required=False, max_length=60)
    key = forms.CharField(widget=forms.HiddenInput, initial=lambda: uuid.uuid4().hex)


class ConcessionForm(Styled, Approval):
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2)
    reason = forms.CharField()


class FineForm(Styled, forms.Form):
    installment = forms.ModelChoiceField(queryset=None)
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2)
    reason = forms.CharField()

    def __init__(self, *args, fees, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["installment"].queryset = fees
        self.fields["installment"].label_from_instance = (
            lambda f: f"{f.fee_structure.fee_head} #{f.fee_structure.installment_no}")


class ReverseForm(Styled, Approval):
    reason = forms.CharField()


class RefundForm(Styled, Approval):
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2)
    mode = forms.ChoiceField(choices=Payment.Mode.choices)
    reason = forms.CharField()


class HeadForm(Styled, forms.ModelForm):
    class Meta:
        model = FeeHead
        fields = ["branch", "name", "is_recurring"]

    def __init__(self, *args, branch_ids, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branch"].queryset = Branch.objects.filter(pk__in=branch_ids)


class StructureForm(Styled, forms.ModelForm):
    class Meta:
        model = FeeStructure
        fields = ["academic_year", "school_class", "fee_head", "amount", "installment_no", "due_date"]
        widgets = {"due_date": DATE}

    def __init__(self, *args, branch_ids, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["school_class"].queryset = self.fields["school_class"].queryset.filter(branch_id__in=branch_ids)
        self.fields["school_class"].label_from_instance = lambda c: f"{c.branch.code} - {c.name}"
        self.fields["fee_head"].queryset = FeeHead.objects.filter(branch_id__in=branch_ids)
        self.fields["fee_head"].label_from_instance = lambda h: f"{h.branch.code} - {h.name}"
        self.fields["amount"].min_value = 1

    def clean(self):
        data = super().clean()
        cls, head = data.get("school_class"), data.get("fee_head")
        if cls and head and cls.branch_id != head.branch_id:
            raise forms.ValidationError("The class and fee head must be from the same branch.")
        if (data.get("amount") or 1) <= 0:
            raise forms.ValidationError("Amount must be positive.")
        return data
