"""Smoke-тесты TeamFinder: базовая функциональность + все три варианта."""

import json
import tempfile

from django.test import TestCase, override_settings
from django.urls import reverse

from projects.models import Project
from users.models import Skill, User

TEMP_MEDIA = tempfile.mkdtemp(prefix="teamfinder-tests-")


def make_user(email="user@example.com", password="password123", **kwargs):
    kwargs.setdefault("name", "Иван")
    kwargs.setdefault("surname", "Петров")
    user = User(email=email, **kwargs)
    user.set_password(password)
    user.save()
    return user


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class AuthFlowTests(TestCase):
    def test_register_then_login(self):
        resp = self.client.post(
            "/users/register/",
            {
                "name": "Мария",
                "surname": "Иванова",
                "email": "maria@yandex.ru",
                "password": "password",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].endswith("/users/login/"))
        self.assertTrue(User.objects.filter(email="maria@yandex.ru").exists())
        # аватарка сгенерирована автоматически
        user = User.objects.get(email="maria@yandex.ru")
        self.assertTrue(bool(user.avatar))

        resp = self.client.post(
            "/users/login/",
            {"email": "maria@yandex.ru", "password": "password"},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].endswith("/projects/list/"))

    def test_login_bad_credentials_shows_form_error(self):
        make_user()
        resp = self.client.post(
            "/users/login/", {"email": "user@example.com", "password": "wrong"}
        )
        self.assertEqual(resp.status_code, 200)
        form = resp.context["form"]
        self.assertTrue(form.non_field_errors())

    def test_logout_redirects_to_main(self):
        user = make_user()
        self.client.force_login(user)
        resp = self.client.get("/users/logout/")
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].endswith("/projects/list/"))


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ProjectFlowTests(TestCase):
    def setUp(self):
        self.owner = make_user(email="owner@example.com")
        self.guest = make_user(
            email="guest@example.com", name="Гость", surname="Гостев"
        )

    def test_root_redirects_to_project_list(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp["Location"].endswith("/projects/list/"))

    def test_create_project_sets_owner_and_participant(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            "/projects/create-project/",
            {
                "name": "Мой проект",
                "description": "Описание",
                "github_url": "",
                "status": "open",
            },
        )
        self.assertEqual(resp.status_code, 302)
        project = Project.objects.get(name="Мой проект")
        self.assertEqual(project.owner, self.owner)
        self.assertTrue(project.participants.filter(pk=self.owner.pk).exists())
        self.assertTrue(resp["Location"].endswith(f"/projects/{project.pk}/"))

    def test_project_list_order_and_pagination(self):
        self.client.force_login(self.owner)
        for i in range(13):
            p = Project.objects.create(
                name=f"P{i}", owner=self.owner, status="open"
            )
            p.participants.add(self.owner)
        resp = self.client.get("/projects/list/")
        self.assertEqual(resp.status_code, 200)
        page_obj = resp.context["page_obj"]
        self.assertEqual(len(page_obj.object_list), 12)
        names = [p.name for p in page_obj.object_list]
        self.assertEqual(names[0], "P12")  # новые первыми
        resp2 = self.client.get("/projects/list/?page=2")
        self.assertEqual(len(resp2.context["page_obj"].object_list), 1)

    def test_user_list_pagination(self):
        for i in range(13):
            make_user(email=f"u{i}@example.com")
        resp = self.client.get("/users/list/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["page_obj"].object_list), 12)

    def test_toggle_participate_and_complete(self):
        project = Project.objects.create(
            name="P", owner=self.owner, status="open"
        )
        project.participants.add(self.owner)
        self.client.force_login(self.guest)
        resp = self.client.post(f"/projects/{project.pk}/toggle-participate/")
        self.assertEqual(
            json.loads(resp.content), {"status": "ok", "participant": True}
        )
        resp = self.client.post(f"/projects/{project.pk}/toggle-participate/")
        self.assertEqual(json.loads(resp.content)["participant"], False)

        # завершить чужой проект нельзя
        resp = self.client.post(f"/projects/{project.pk}/complete/")
        self.assertEqual(resp.status_code, 403)
        self.client.force_login(self.owner)
        resp = self.client.post(f"/projects/{project.pk}/complete/")
        self.assertEqual(
            json.loads(resp.content),
            {"status": "ok", "project_status": "closed"},
        )
        project.refresh_from_db()
        self.assertEqual(project.status, "closed")

    def test_edit_project_only_owner(self):
        project = Project.objects.create(
            name="P", owner=self.owner, status="open"
        )
        self.client.force_login(self.guest)
        resp = self.client.post(
            f"/projects/{project.pk}/edit/",
            {
                "name": "Взлом",
                "description": "",
                "github_url": "",
                "status": "open",
            },
        )
        self.assertEqual(resp.status_code, 302)  # редирект на страницу проекта
        project.refresh_from_db()
        self.assertEqual(project.name, "P")

    def test_project_github_validation(self):
        self.client.force_login(self.owner)
        resp = self.client.post(
            "/projects/create-project/",
            {
                "name": "Bad",
                "description": "",
                "github_url": "https://example.com/repo",
                "status": "open",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["form"].errors)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class FavoritesVariantTests(TestCase):
    def setUp(self):
        self.me = make_user(email="me@example.com")
        self.other = make_user(
            email="other@example.com",
            name="Друг",
            surname="Другов",
        )

    def test_toggle_favorite_and_favorites_page(self):
        project = Project.objects.create(
            name="Fav", owner=self.other, status="open"
        )
        # гость не может: редирект на логин
        resp = self.client.post(f"/projects/{project.pk}/toggle-favorite/")
        self.assertEqual(resp.status_code, 302)
        self.client.force_login(self.me)
        resp = self.client.post(f"/projects/{project.pk}/toggle-favorite/")
        self.assertEqual(json.loads(resp.content)["favorite"], True)
        resp = self.client.get("/projects/favorites/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(project, list(resp.context["projects"]))
        resp = self.client.post(f"/projects/{project.pk}/toggle-favorite/")
        self.assertEqual(json.loads(resp.content)["favorite"], False)

    def test_user_filters_variant1(self):
        fav = Project.objects.create(
            name="Fav", owner=self.other, status="open"
        )
        mine = Project.objects.create(
            name="Mine", owner=self.me, status="open"
        )
        mine.participants.add(self.other)  # other — участник моего проекта
        self.me.favorites.add(fav)  # other — автор избранного
        self.client.force_login(self.me)
        cases = [
            "owners-of-favorite-projects",
            "owners-of-participating-projects",
            "interested-in-my-projects",
            "participants-of-my-projects",
        ]
        for f in cases:
            resp = self.client.get(f"/users/list/?filter={f}")
            self.assertEqual(resp.status_code, 200, f)
            self.assertEqual(resp.context["active_filter"], f, f)
        # автор моего избранного — other
        resp = self.client.get(
            "/users/list/?filter=owners-of-favorite-projects"
        )
        ids = [u.pk for u in resp.context["participants"]]
        self.assertIn(self.other.pk, ids)
        # гостю фильтр недоступен (игнорируется)
        self.client.logout()
        resp = self.client.get(
            "/users/list/?filter=owners-of-favorite-projects"
        )
        self.assertEqual(resp.context["active_filter"], "")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class UserSkillsVariantTests(TestCase):
    def setUp(self):
        self.me = make_user(email="me@example.com")
        self.other = make_user(email="other@example.com")

    def _post_json(self, url, payload):
        return self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )

    def test_user_skills_add_autocomplete_remove(self):
        self.client.force_login(self.me)
        # создать новый навык по имени
        resp = self._post_json(
            f"/users/{self.me.pk}/skills/add/",
            {"name": "Python"},
        )
        data = json.loads(resp.content)
        self.assertEqual((data["created"], data["added"]), (True, True))
        self.assertEqual(data["name"], "Python")
        # повторное добавление: не создано, не добавлено
        resp = self._post_json(
            f"/users/{self.me.pk}/skills/add/",
            {"name": "Python"},
        )
        data = json.loads(resp.content)
        self.assertEqual((data["created"], data["added"]), (False, False))
        resp = self.client.get("/users/skills/?q=py")
        items = json.loads(resp.content)
        self.assertEqual([i["name"] for i in items], ["Python"])
        # чужой профиль трогать нельзя
        resp = self._post_json(
            f"/users/{self.other.pk}/skills/add/",
            {"name": "Go"},
        )
        self.assertEqual(resp.status_code, 403)
        # удаление
        skill = Skill.objects.get(name="Python")
        resp = self.client.post(
            f"/users/{self.me.pk}/skills/{skill.pk}/remove/"
        )
        self.assertEqual(json.loads(resp.content)["status"], "ok")
        self.assertFalse(self.me.skills.filter(pk=skill.pk).exists())

    def test_user_list_skill_filter(self):
        skill = Skill.objects.create(name="Django")
        self.me.skills.add(skill)
        resp = self.client.get("/users/list/?skill=Django")
        self.assertEqual(resp.status_code, 200)
        ids = [u.pk for u in resp.context["page_obj"]]
        self.assertIn(self.me.pk, ids)
        self.assertNotIn(self.other.pk, ids)
        self.assertEqual(resp.context["active_skill"], "Django")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ProjectSkillsVariantTests(TestCase):
    def setUp(self):
        self.owner = make_user(email="owner@example.com")
        self.guest = make_user(email="guest@example.com")

    def _post_json(self, url, payload):
        return self.client.post(
            url, data=json.dumps(payload), content_type="application/json"
        )

    def test_project_skills_flow_and_filter(self):
        project = Project.objects.create(
            name="P", owner=self.owner, status="open"
        )
        self.client.force_login(self.owner)
        resp = self._post_json(
            f"/projects/{project.pk}/skills/add/",
            {"name": "React"},
        )
        data = json.loads(resp.content)
        self.assertEqual((data["created"], data["added"]), (True, True))
        skill_id = data["skill_id"]
        # добавить существующий по id
        resp = self._post_json(
            f"/projects/{project.pk}/skills/add/", {"skill_id": skill_id}
        )
        self.assertEqual(json.loads(resp.content)["added"], False)
        # автодополнение
        resp = self.client.get("/projects/skills/?q=re")
        self.assertEqual(
            [i["name"] for i in json.loads(resp.content)],
            ["React"],
        )
        # фильтр проектов по навыку
        resp = self.client.get("/projects/list/?skill=React")
        self.assertIn(project, list(resp.context["projects"]))
        # чужой не может управлять навыками
        self.client.force_login(self.guest)
        resp = self._post_json(
            f"/projects/{project.pk}/skills/add/",
            {"name": "Vue"},
        )
        self.assertEqual(resp.status_code, 403)
        # удаление владельцем
        self.client.force_login(self.owner)
        resp = self.client.post(
            f"/projects/{project.pk}/skills/{skill_id}/remove/"
        )
        self.assertEqual(json.loads(resp.content)["status"], "ok")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ProfileEditTests(TestCase):
    def setUp(self):
        self.me = make_user(email="me@example.com", phone="")
        self.other = make_user(email="other@example.com", phone="+79990000001")

    def test_phone_validation(self):
        self.client.force_login(self.me)
        # неверный формат
        resp = self.client.post(
            "/users/edit-profile/",
            {
                "name": "Иван",
                "surname": "Петров",
                "about": "",
                "phone": "123",
                "github_url": "",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["form"].errors.get("phone"))
        # дубль номера (8... == +7...)
        resp = self.client.post(
            "/users/edit-profile/",
            {
                "name": "Иван",
                "surname": "Петров",
                "about": "",
                "phone": "89990000001",
                "github_url": "",
            },
        )
        self.assertTrue(resp.context["form"].errors.get("phone"))
        # корректный номер нормализуется к +7
        resp = self.client.post(
            "/users/edit-profile/",
            {
                "name": "Иван",
                "surname": "Петров",
                "about": "Привет",
                "phone": "89990000002",
                "github_url": "https://github.com/ivan",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.me.refresh_from_db()
        self.assertEqual(self.me.phone, "+79990000002")

    def test_change_password(self):
        self.client.force_login(self.me)
        resp = self.client.post(
            "/users/change-password/",
            {
                "old_password": "password123",
                "new_password1": "newpass456",
                "new_password2": "newpass456",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.client.logout()
        self.assertTrue(
            self.client.login(username="me@example.com", password="newpass456")
        )

    def test_user_detail_page(self):
        project = Project.objects.create(
            name="P", owner=self.me, status="open"
        )
        resp = self.client.get(f"/users/{self.me.pk}/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(project, list(resp.context["user"].owned_projects.all()))

    def test_admin_registered(self):
        self.assertTrue(reverse("admin:index"))
