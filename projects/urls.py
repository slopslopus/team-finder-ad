from django.urls import path

from . import views

app_name = "projects"

urlpatterns = [
    path("list/", views.project_list, name="list"),
    path("favorites/", views.favorites, name="favorites"),
    path("create-project/", views.project_create, name="create"),
    path("skills/", views.skills_autocomplete, name="skills"),
    path("<int:pk>/", views.project_detail, name="detail"),
    path("<int:pk>/edit/", views.project_edit, name="edit"),
    path(
        "<int:pk>/toggle-favorite/",
        views.toggle_favorite,
        name="toggle-favorite",
    ),
    path("<int:pk>/complete/", views.complete_project, name="complete"),
    path(
        "<int:pk>/toggle-participate/",
        views.toggle_participate,
        name="toggle-participate",
    ),
    path("<int:pk>/skills/add/", views.skill_add, name="skill-add"),
    path(
        "<int:pk>/skills/<int:skill_id>/remove/",
        views.skill_remove,
        name="skill-remove",
    ),
]
