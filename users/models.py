"""Модели приложения пользователей: кастомный User и Skill (вариант 2)."""

import io
import random
import uuid

from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.core.files.base import ContentFile
from django.db import models

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    Image = None


# Спокойные фоновые цвета для автогенерации аватарок: буква остаётся читаемой.
AVATAR_BG_COLORS = [
    (76, 110, 168),
    (84, 140, 120),
    (128, 110, 160),
    (168, 120, 90),
    (90, 130, 150),
    (140, 100, 120),
    (100, 140, 100),
    (110, 120, 170),
]


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("У пользователя должен быть email")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(email, password, **extra_fields)


class Skill(models.Model):
    """Навык: используется и пользователями
    (вариант 2), и проектами (вариант 3)."""

    name = models.CharField("Название навыка", max_length=124, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Навык"
        verbose_name_plural = "Навыки"

    def __str__(self):
        return self.name


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField("Адрес электронной почты", unique=True)
    name = models.CharField("Имя", max_length=124)
    surname = models.CharField("Фамилия", max_length=124)
    avatar = models.ImageField("Аватарка", upload_to="avatars/", blank=True)
    phone = models.CharField(
        "Номер телефона",
        max_length=12,
        blank=True,
        default="",
    )
    github_url = models.URLField("Ссылка на Github", blank=True)
    about = models.TextField("Описание профиля", max_length=256, blank=True)
    is_active = models.BooleanField("Активный пользователь", default=True)
    is_staff = models.BooleanField("Администратор", default=False)

    # Вариант 1: избранное.
    favorites = models.ManyToManyField(
        "projects.Project",
        related_name="interested_users",
        blank=True,
        verbose_name="Избранные проекты",
    )
    # Вариант 2: навыки пользователя.
    skills = models.ManyToManyField(
        Skill,
        related_name="users",
        blank=True,
        verbose_name="Навыки",
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "surname"]

    class Meta:
        ordering = ["id"]
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    def __str__(self):
        return f"{self.name} {self.surname} <{self.email}>"

    def get_full_name(self):
        return f"{self.name} {self.surname}".strip()

    def get_short_name(self):
        return self.name

    # -- Автогенерация аватарки: первая буква имени на спокойном фоне. --
    def save(self, *args, **kwargs):
        if not self.avatar:
            generated_name, generated_file = self._build_avatar()
            self.avatar.save(generated_name, generated_file, save=False)
        super().save(*args, **kwargs)

    def _build_avatar(self):
        letter = (self.name or "?").strip()[:1].upper() or "?"
        bg = random.choice(AVATAR_BG_COLORS)
        size = 256
        image = Image.new("RGB", (size, size), bg)
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.load_default(size=120)
        except TypeError:
            font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), letter, font=font)
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(
            ((size - w) / 2 - bbox[0], (size - h) / 2 - bbox[1]),
            letter,
            fill="white",
            font=font,
        )
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return f"avatar_{uuid.uuid4().hex}.png", ContentFile(buf.getvalue())
