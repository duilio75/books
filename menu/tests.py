from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from menu.models import Menu, MenuItem


@override_settings(SECURE_SSL_REDIRECT=False)
class MenuItemUrlTests(TestCase):
    def setUp(self):
        self.menu = Menu.objects.create(name="main", slug="main")

    def item(self, **fields):
        return MenuItem(menu=self.menu, title="Item", **fields)

    def test_named_url_wins_over_url(self):
        self.assertEqual(self.item(named_url="books", url="/other/").get_url(), "/books/")

    def test_unknown_named_url_falls_back_to_url(self):
        self.assertEqual(self.item(named_url="Contact", url="/contact/").get_url(), "/contact/")
        self.assertEqual(self.item(named_url="Contact").get_url(), "#")

    def test_unknown_named_url_is_rejected_on_validation(self):
        with self.assertRaises(ValidationError) as raised:
            self.item(named_url="Contact").full_clean()
        self.assertIn("named_url", raised.exception.message_dict)
        self.item(named_url="books").full_clean()
        self.item(url="/contact/").full_clean()

    def test_page_renders_with_a_bad_named_url_in_the_menu(self):
        self.item(named_url="Contact", url="/contact/").save()
        r = self.client.get("/books/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'href="/contact/"')
