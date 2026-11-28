"""Формы приложения пользователей."""

import re
from urllib.parse import urlparse

from django import forms
from django.contrib.auth import password_validation

from .models import User

PHONE_RE = re.compile(r"^(?:\+7\d{10}|8\d{10})$")


def normalize_phone(value):
    """Приводит номер к формату +7XXXXXXXXXX для сравнения и хранения."""
    value = (value or "").strip()
    if re.fullmatch(r"8\d{10}", value):
        return "+7" + value[1:]
    return value


def validate_github_url(value):
    if not value:
        return value
    host = (urlparse(value).hostname or "").lower()
    if "github.com" not in host:
        raise forms.ValidationError("Ссылка должна вести на Github.")
    return value


class RegistrationForm(forms.ModelForm):
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("name", "surname", "email", "password")
        labels = {
            "name": "Имя",
            "surname": "Фамилия",
            "email": "Адрес электронной почты",
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "Пользователь с таким email уже зарегистрирован."
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"].strip().lower()
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    email = forms.EmailField(label="Адрес электронной почты")
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput)


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("name", "surname", "avatar", "about", "phone", "github_url")
        labels = {
            "name": "Имя",
            "surname": "Фамилия",
            "avatar": "Аватарка",
            "about": "О себе",
            "phone": "Номер телефона",
            "github_url": "Ссылка на Github",
        }

    def clean_phone(self):
        raw = (self.cleaned_data.get("phone") or "").strip()
        if not raw:
            return ""
        phone = normalize_phone(raw)
        if not PHONE_RE.fullmatch(raw) and not PHONE_RE.fullmatch(phone):
            raise forms.ValidationError(
                "Номер телефона должен быть в формате "
                "8XXXXXXXXXX или +7XXXXXXXXXX."
            )
        qs = User.objects.filter(phone__in=[raw, phone])
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(
                "Пользователь с таким номером телефона уже существует."
            )
        return phone

    def clean_github_url(self):
        return validate_github_url(self.cleaned_data.get("github_url") or "")


class ChangePasswordForm(forms.Form):
    old_password = forms.CharField(
        label="Текущий пароль", widget=forms.PasswordInput
    )
    new_password1 = forms.CharField(
        label="Новый пароль", widget=forms.PasswordInput
    )
    new_password2 = forms.CharField(
        label="Подтвердите новый пароль", widget=forms.PasswordInput
    )

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_old_password(self):
        old = self.cleaned_data.get("old_password") or ""
        if not self.user.check_password(old):
            raise forms.ValidationError("Неверный текущий пароль.")
        return old

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password1") or ""
        p2 = cleaned.get("new_password2") or ""
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "Пароли не совпадают.")
        if p1:
            try:
                password_validation.validate_password(p1, self.user)
            except forms.ValidationError as exc:
                self.add_error("new_password2", exc)
        return cleaned
