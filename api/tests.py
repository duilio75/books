from unittest import mock

from django.test import Client, SimpleTestCase, TestCase, override_settings


@override_settings(SECURE_SSL_REDIRECT=False)
class NotFoundPageTests(TestCase):
    def assert_custom_404(self, path):
        r = self.client.get(path)
        self.assertEqual(r.status_code, 404)
        self.assertTemplateUsed(r, "404.html")
        self.assertContains(r, "Page not found", status_code=404)

    def test_unknown_basic_page_alias(self):
        self.assert_custom_404("/no-such-page/")

    def test_path_matching_no_route(self):
        self.assert_custom_404("/no/such/route/")


# SimpleTestCase forbids database queries, which proves the 500 page can be
# rendered while the database is unreachable.
@override_settings(SECURE_SSL_REDIRECT=False)
class ServerErrorPageTests(SimpleTestCase):
    def test_crashing_view_renders_the_custom_page(self):
        client = Client(raise_request_exception=False)
        with mock.patch("contact.views.ContactForm", side_effect=RuntimeError("boom")):
            with self.assertLogs("django.request", level="ERROR"):
                r = client.get("/contact/")
        self.assertEqual(r.status_code, 500)
        self.assertTemplateUsed(r, "500.html")
        self.assertContains(r, "Something went wrong", status_code=500)


@override_settings(SECURE_SSL_REDIRECT=False)
class RobotsTxtTests(SimpleTestCase):
    def test_robots_txt_is_served_as_plain_text(self):
        r = self.client.get("/robots.txt")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "text/plain")
        self.assertContains(r, "User-agent: *")
        self.assertContains(r, "Disallow: /admin/")


@override_settings(SECURE_SSL_REDIRECT=False)
class AdminStaysOnChangePageTests(TestCase):
    """common.admin: "Save" in the admin reloads the object's change page."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_superuser("root", "root@example.com", "pw")
        self.client.force_login(user)

    def test_save_on_change_form_stays_on_the_change_page(self):
        from django.contrib.auth.models import Group

        group = Group.objects.create(name="editors")
        url = f"/admin/auth/group/{group.pk}/change/"
        r = self.client.post(url, {"name": "writers", "_save": "Save"})
        self.assertRedirects(r, url, fetch_redirect_response=False)
        group.refresh_from_db()
        self.assertEqual(group.name, "writers")

    def test_save_on_add_form_goes_to_the_new_object(self):
        from django.contrib.auth.models import Group

        r = self.client.post("/admin/auth/group/add/", {"name": "editors", "_save": "Save"})
        group = Group.objects.get(name="editors")
        self.assertRedirects(
            r, f"/admin/auth/group/{group.pk}/change/", fetch_redirect_response=False
        )

    def test_save_and_add_another_is_unchanged(self):
        from django.contrib.auth.models import Group

        group = Group.objects.create(name="editors")
        r = self.client.post(
            f"/admin/auth/group/{group.pk}/change/",
            {"name": "editors", "_addanother": "1"},
        )
        self.assertRedirects(r, "/admin/auth/group/add/", fetch_redirect_response=False)

    def test_changelist_filters_are_preserved(self):
        from django.contrib.auth.models import Group

        group = Group.objects.create(name="editors")
        url = f"/admin/auth/group/{group.pk}/change/?_changelist_filters=q%3Ded"
        r = self.client.post(url, {"name": "editors", "_save": "Save"})
        self.assertRedirects(r, url, fetch_redirect_response=False)
