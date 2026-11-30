from django.test import TestCase, override_settings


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
