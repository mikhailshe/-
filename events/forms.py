from django import forms
from django.forms.models import BaseInlineFormSet
from django.utils import timezone
from .models import Event, OrderItem, Venue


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


class EventForm(forms.ModelForm):
    """Разрешаем менять только редакционные поля уже опубликованной карточки."""

    class Meta:
        model = Event
        fields = ("title", "category", "age_rating", "description")
        labels = {"age_rating": "Возраст"}
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Например, «Джаз на крыше»"}),
            "description": forms.Textarea(attrs={"rows": 4, "placeholder": "Что ждёт зрителей?"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"


class FirstSessionForm(forms.Form):
    """При создании можно сразу указать место, время и один тариф."""
    venue = forms.ModelChoiceField(label="Площадка", queryset=Venue.objects.all(), required=False,
                                   empty_label="Выберите зал", widget=forms.Select(attrs={"class": "form-select"}))
    starts_at = forms.DateTimeField(label="Начало по Москве", required=False,
                                    widget=forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"}))
    price = forms.DecimalField(label="Цена, ₽", max_digits=10, decimal_places=2, min_value=0, required=False,
                               widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "0 — бесплатно"}))
    limit_count = forms.IntegerField(label="Мест", min_value=1, max_value=100000, required=False,
                                     widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "60"}))

    def clean_starts_at(self):
        value = self.cleaned_data["starts_at"]
        if value is not None and value <= timezone.now():
            raise forms.ValidationError("Выберите дату и время в будущем.")
        return value

    def clean(self):
        data = super().clean()
        if self.has_changed():
            for field in self.fields:
                if field in data and data[field] is None:
                    self.add_error(field, "Заполните поле или оставьте весь сеанс пустым.")
        return data
