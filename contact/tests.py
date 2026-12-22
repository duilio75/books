from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import resolve, reverse

from contact.models import ContactMessage
from contact.views import contact_view


@override_settings(
    SECURE_SSL_REDIRECT=False,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CONTACT_RECIPIENT_EMAIL="support@example.com",
)
class ContactTests(TestCase):
    url = "/contact/"
    valid = {
        "name": "Ada Lovelace",
        "email": "ada@example.com",
        "subject": "A question",
        "message": "Hello,\nhow do I register a book?",
    }

    def post(self, **overrides):
        return self.client.post(self.url, {**self.valid, **overrides})

    def test_route_is_not_shadowed_by_the_basic_page_catch_all(self):
        self.assertEqual(reverse("contact"), self.url)
        self.assertIs(resolve(self.url).func, contact_view)

    def test_get_renders_the_form(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'name="message"')

    def test_email_is_prefilled_for_a_logged_in_user(self):
        user = User.objects.create_user("ada", "ada@example.com", "pw")
        self.client.force_login(user)
        with mock.patch("users.middleware.outstanding_documents", return_value=[]):
            r = self.client.get(self.url)
        self.assertEqual(r.context["form"]["email"].value(), "ada@example.com")

    def test_valid_submission_is_saved_and_emailed(self):
        r = self.post()
        self.assertRedirects(r, self.url)

        saved = ContactMessage.objects.get()
        self.assertEqual(saved.email, "ada@example.com")
        self.assertTrue(saved.email_sent)

        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ["support@example.com"])
        self.assertEqual(sent.reply_to, ["ada@example.com"])
        self.assertEqual(sent.subject, "[Contact] A question")
        self.assertIn("how do I register a book?", sent.body)

    def test_invalid_submission_is_rejected(self):
        r = self.post(email="not-an-email", message="")
        self.assertEqual(r.status_code, 200)
        self.assertIn("email", r.context["form"].errors)
        self.assertIn("message", r.context["form"].errors)
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_honeypot_submission_is_dropped_but_looks_successful(self):
        r = self.post(website="http://spam.example")
        self.assertRedirects(r, self.url)
        self.assertFalse(ContactMessage.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_line_breaks_in_the_subject_are_collapsed(self):
        self.post(subject="Hi\r\nBcc: victim@example.com")
        self.assertEqual(ContactMessage.objects.get().subject, "Hi Bcc: victim@example.com")
        self.assertEqual(len(mail.outbox), 1)

    def test_message_is_kept_when_the_email_fails(self):
        with mock.patch("contact.views.EmailMessage.send", side_effect=OSError("smtp down")):
            with self.assertLogs("contact.views", level="ERROR"):
                r = self.post()
        self.assertRedirects(r, self.url)
        self.assertFalse(ContactMessage.objects.get().email_sent)

    @override_settings(CONTACT_RECIPIENT_EMAIL="")
    def test_message_is_kept_when_no_recipient_is_configured(self):
        with self.assertLogs("contact.views", level="WARNING"):
            self.post()
        self.assertFalse(ContactMessage.objects.get().email_sent)
        self.assertEqual(mail.outbox, [])

    def test_reachable_with_outstanding_terms(self):
        user = User.objects.create_user("ada", "ada@example.com", "pw")
        self.client.force_login(user)
        with mock.patch("users.middleware.outstanding_documents", return_value=["doc"]):
            self.assertEqual(self.client.get(self.url).status_code, 200)
            self.assertRedirects(
                self.client.get("/books/"), reverse("dashboard"),
                fetch_redirect_response=False,
            )


@override_settings(
    SECURE_SSL_REDIRECT=False,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    EMAIL_HOST_PASSWORD="s3cret-smtp-password",
)
class SmtpTestPageTests(TestCase):
    url = "/admin/smtp-test/"
    valid = {"recipient": "to@example.com", "subject": "Hi", "message": "Body"}

    def setUp(self):
        self.admin = User.objects.create_superuser("root", "root@example.com", "pw")
        self.client.force_login(self.admin)

    def test_route_is_not_shadowed_by_the_admin_catch_all(self):
        self.assertEqual(reverse("admin-smtp-test"), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_anonymous_visitor_is_sent_to_the_admin_login(self):
        self.client.logout()
        r = self.client.get(self.url)
        self.assertRedirects(
            r, f"/admin/login/?next={self.url}", fetch_redirect_response=False
        )

    def test_staff_without_superuser_is_refused(self):
        staff = User.objects.create_user("staff", "s@example.com", "pw", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, self.valid).status_code, 403)
        self.assertEqual(mail.outbox, [])

    def test_form_is_prefilled_and_shows_settings_without_the_password(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'value="root@example.com"')
        self.assertContains(r, "locmem.EmailBackend")
        self.assertNotContains(r, "s3cret-smtp-password")

    def test_post_sends_the_email(self):
        r = self.client.post(self.url, self.valid, follow=True)
        self.assertRedirects(r, self.url)
        self.assertContains(r, "accepted the message for to@example.com")
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ["to@example.com"])
        self.assertEqual(sent.subject, "Hi")
        self.assertIn("Body", sent.body)

    def test_invalid_recipient_sends_nothing(self):
        r = self.client.post(self.url, {**self.valid, "recipient": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(mail.outbox, [])

    def test_send_failure_shows_the_error(self):
        with mock.patch(
            "contact.smtp_test.EmailMessage.send",
            side_effect=ConnectionRefusedError(111, "Connection refused"),
        ):
            r = self.client.post(self.url, self.valid)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ConnectionRefusedError")
        self.assertContains(r, 'value="to@example.com"')

    def test_admin_index_links_to_the_page(self):
        self.assertContains(self.client.get("/admin/"), f'href="{self.url}"')
