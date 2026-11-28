"""Вьюхи приложения проектов."""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from users.models import Skill
from users.views import _query_prefix, _read_payload

from .forms import ProjectForm
from .models import Project


def project_list(request):
    qs = Project.objects.all().order_by("-created_at")
    # Вариант 3: фильтр проектов по необходимому навыку (?skill=Название).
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
        "projects/project_list.html",
        {
            "projects": qs,
            "page_obj": page_obj,
            "paginator": paginator,
            "all_skills": all_skills,
            "active_skill": active_skill,
            "query_prefix": _query_prefix(request),
        },
    )


@login_required
def favorites(request):
    projects = request.user.favorites.all().order_by("-created_at")
    return render(
        request,
        "projects/favorite_projects.html",
        {"projects": projects},
    )


def project_detail(request, pk):
    project = get_object_or_404(Project, pk=pk)
    return render(
        request,
        "projects/project-details.html",
        {"project": project},
    )


@login_required
def project_create(request):
    if request.method == "POST":
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()
            form.save_m2m()
            project.participants.add(request.user)
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectForm()
    return render(
        request,
        "projects/create-project.html",
        {"form": form, "is_edit": False},
    )


@login_required
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if project.owner_id != request.user.pk:
        return redirect("projects:detail", pk=project.pk)
    if request.method == "POST":
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            return redirect("projects:detail", pk=project.pk)
    else:
        form = ProjectForm(instance=project)
    return render(
        request,
        "projects/create-project.html",
        {"form": form, "is_edit": True},
    )


@login_required
def toggle_favorite(request, pk):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    project = get_object_or_404(Project, pk=pk)
    if request.user.favorites.filter(pk=project.pk).exists():
        request.user.favorites.remove(project)
        favorite = False
    else:
        request.user.favorites.add(project)
        favorite = True
    return JsonResponse({"status": "ok", "favorite": favorite})


@login_required
def complete_project(request, pk):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    project = get_object_or_404(Project, pk=pk)
    if project.owner_id != request.user.pk or project.status != "open":
        return JsonResponse({"status": "error"}, status=403)
    project.status = "closed"
    project.save(update_fields=["status"])
    return JsonResponse({"status": "ok", "project_status": "closed"})


@login_required
def toggle_participate(request, pk):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    project = get_object_or_404(Project, pk=pk)
    if project.participants.filter(pk=request.user.pk).exists():
        project.participants.remove(request.user)
        participant = False
    else:
        project.participants.add(request.user)
        participant = True
    return JsonResponse({"status": "ok", "participant": participant})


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


@login_required
def skill_add(request, pk):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    project = get_object_or_404(Project, pk=pk)
    if project.owner_id != request.user.pk:
        return JsonResponse({"status": "error"}, status=403)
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
    if not project.skills.filter(pk=skill.pk).exists():
        project.skills.add(skill)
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
def skill_remove(request, pk, skill_id):
    if request.method != "POST":
        return JsonResponse({"status": "error"}, status=405)
    project = get_object_or_404(Project, pk=pk)
    if project.owner_id != request.user.pk:
        return JsonResponse({"status": "error"}, status=403)
    skill = get_object_or_404(Skill, pk=skill_id)
    if not project.skills.filter(pk=skill.pk).exists():
        return JsonResponse({"status": "error"}, status=404)
    project.skills.remove(skill)
    return JsonResponse({"status": "ok", "removed": True})
