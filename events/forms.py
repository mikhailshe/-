from django import forms
from django.forms.models import BaseInlineFormSet
from .models import OrderItem


class EventImageInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        if sum(bool(form.cleaned_data.get("is_cover")) for form in self.forms if not form.cleaned_data.get("DELETE")) > 1:
            raise forms.ValidationError("Выберите только одну обложку мероприятия.")

    def save(self, commit=True):
        if commit:
            return super().save(commit=commit)
        return sorted(super().save(commit=False), key=lambda image: image.is_cover)


class OrderItemForm(forms.ModelForm):
    class Meta:
        model = OrderItem
        fields = ("order", "ticket", "status")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for name in ("order", "ticket"):
                if name in self.fields:
                    self.fields[name].disabled = True


class OrderItemInlineFormSet(BaseInlineFormSet):
    def add_fields(self, form, index):
        super().add_fields(form, index)
        if form.instance.pk and "ticket" in form.fields:
            form.fields["ticket"].disabled = True
