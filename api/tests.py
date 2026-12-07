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
