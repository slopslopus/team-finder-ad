from django.urls import path

from . import views

app_name = "users"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("list/", views.user_list, name="list"),
    path("edit-profile/", views.edit_profile, name="edit-profile"),
    path("change-password/", views.change_password, name="change-password"),
    path("skills/", views.skills_autocomplete, name="skills"),
    path("<int:user_id>/", views.user_detail, name="detail"),
    path("<int:user_id>/skills/add/", views.skill_add, name="skill-add"),
    path(
        "<int:user_id>/skills/<int:skill_id>/remove/",
        views.skill_remove,
        name="skill-remove",
    ),
]
