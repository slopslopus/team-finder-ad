"""Вьюхи приложения пользователей."""

import json

from django.contrib.auth import (
    authenticate,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    ChangePasswordForm,
    LoginForm,
    ProfileEditForm,
    RegistrationForm,
)
from .models import Skill, User


def _query_prefix(request):
    params = request.GET.copy()
    params.pop("page", None)
    encoded = params.urlencode()
    return (encoded + "&") if encoded else ""


def register(request):
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("users:login")
    else:
        form = RegistrationForm()
    return render(request, "users/register.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data["email"].strip().lower(),
                password=form.cleaned_data["password"],
            )
            if user is not None:
                login(request, user)
                return redirect("projects:list")
            form.add_error(None, "Неверный email или пароль")
    else:
        form = LoginForm()
    return render(request, "users/login.html", {"form": form})


def logout_view(request):
    logout(request)
    return redirect("projects:list")


def _apply_user_filter(qs, request):
    """Фильтрация участников (вариант 1). Только для авторизованных."""
    if not request.user.is_authenticated:
        return qs, ""
    name = request.GET.get("filter", "")
    me = request.user
    if name == "owners-of-favorite-projects":
        qs = qs.filter(owned_projects__in=me.favorites.all()).distinct()
    elif name == "owners-of-participating-projects":
        qs = qs.filter(
            owned_projects__in=me.participated_projects.all()
        ).distinct()
    elif name == "interested-in-my-projects":
        qs = qs.filter(favorites__owner=me).distinct()
    elif name == "participants-of-my-projects":
        qs = qs.filter(participated_projects__owner=me).distinct()
    else:
        return qs, ""
    return qs, name


def user_list(request):
    qs = User.objects.all().order_by("id")
    active_filter = ""
    # Вариант 1: фильтр по четырём критериям.
    if request.GET.get("filter") and request.user.is_authenticated:
        qs, active_filter = _apply_user_filter(qs, request)
    # Вариант 2: фильтр по навыку (?skill=Название).
    active_skill = request.GET.get("skill", "")
    if active_skill:
        qs = qs.filter(skills__name=active_skill).distinct()
    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))
    all_skills = list(
        Skill.objects.order_by("name").values_list(
            "name", flat=True
        )
    )
    return render(
        request,
        "users/participants.html",
        {
            "participants": page_obj,
            "page_obj": page_obj,
            "paginator": paginator,
            "active_filter": active_filter,
            "active_skill": active_skill,
            "all_skills": all_skills,
            "query_prefix": _query_prefix(request),
        },
    )


def user_detail(request, user_id):
    profile_user = get_object_or_404(User, pk=user_id)
    return render(request, "users/user-details.html", {"user": profile_user})


@login_required
def edit_profile(request):
    if request.method == "POST":
        form = ProfileEditForm(
            request.POST, request.FILES, instance=request.user
        )
        if form.is_valid():
            form.save()
            return redirect("users:detail", user_id=request.user.pk)
    else:
        form = ProfileEditForm(instance=request.user)
    return render(request, "users/edit_profile.html", {"form": form})


@login_required
def change_password(request):
    if request.method == "POST":
        form = ChangePasswordForm(request.user, request.POST)
        if form.is_valid():
            request.user.set_password(form.cleaned_data["new_password1"])
            request.user.save()
            update_session_auth_hash(request, request.user)
            return redirect("users:detail", user_id=request.user.pk)
    else:
        form = ChangePasswordForm(request.user)
    return render(request, "users/change_password.html", {"form": form})


def skills_autocomplete(request):
    q = (request.GET.get("q") or "").strip()
    skills = Skill.objects.all()
    if q:
        skills = skills.filter(name__istartswith=q)
    skills = skills.order_by("name")[:10]
    return JsonResponse(
        [{"id": s.id, "name": s.name} for s in skills],
        safe=False,
    )


def _read_payload(request):
    if request.content_type == "application/json":
        try:
            return json.loads(request.body.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


@login_required
def skill_add(request, user_id):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    if request.user.pk != int(user_id):
        return JsonResponse({"status": "error"}, status=403)
    profile_user = get_object_or_404(User, pk=user_id)
    payload = _read_payload(request)
    created = False
    if payload.get("skill_id"):
        skill = get_object_or_404(Skill, pk=payload["skill_id"])
    elif (payload.get("name") or "").strip():
        skill, created = Skill.objects.get_or_create(
            name=payload["name"].strip()
        )
    else:
        return JsonResponse({"status": "error"}, status=400)
    added = False
    if not profile_user.skills.filter(pk=skill.pk).exists():
        profile_user.skills.add(skill)
        added = True
    return JsonResponse(
        {
            "id": skill.id,
            "name": skill.name,
            "skill_id": skill.id,
            "created": created,
            "added": added,
        }
    )


@login_required
def skill_remove(request, user_id, skill_id):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    if request.user.pk != int(user_id):
        return JsonResponse({"status": "error"}, status=403)
    profile_user = get_object_or_404(User, pk=user_id)
    skill = get_object_or_404(Skill, pk=skill_id)
    if not profile_user.skills.filter(pk=skill.pk).exists():
        return JsonResponse({"status": "error"}, status=404)
    profile_user.skills.remove(skill)
    return JsonResponse({"status": "ok", "removed": True})
