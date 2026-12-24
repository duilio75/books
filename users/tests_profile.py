from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from users.models import EmailChangeRequest

PASSWORD = "old-Passw0rd!x"


@override_settings(REQUIRED_TERMS_TYPES=[], SECURE_SSL_REDIRECT=False)
class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("reader", "reader@example.com", PASSWORD)
        self.other = User.objects.create_user("other", "taken@example.com", PASSWORD)
        self.url = reverse("profile")
        self.client.force_login(self.user)

    def post_email(self, email, password=PASSWORD):
        return self.client.post(self.url, {
            "change_email": "",
            "email-email": email,
            "email-current_password": password,
        })

    def post_password(self, old, new1, new2=None):
        return self.client.post(self.url, {
            "change_password": "",
            "password-old_password": old,
            "password-new_password1": new1,
            "password-new_password2": new1 if new2 is None else new2,
        })

    def test_url_is_profile(self):
        self.assertEqual(self.url, "/profile")

    def test_anonymous_is_sent_to_signin(self):
        self.client.logout()
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/signin"))

    def test_email_field_starts_empty_with_a_hint(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'value="reader@example.com"')
        self.assertContains(r, "Your current address is")
        self.assertContains(r, "reader@example.com")
        self.assertContains(r, 'placeholder="Insert your new email address"')

    def test_no_field_grabs_the_focus_on_load(self):
        r = self.client.get(self.url)
        self.assertNotContains(r, "autofocus")

    def test_email_form_keeps_the_saved_login_out(self):
        form = self.client.get(self.url).context["email_form"]
        self.assertEqual(form.fields["email"].widget.attrs["autocomplete"], "off")
        self.assertEqual(
            form.fields["current_password"].widget.attrs["autocomplete"],
            "new-password",
        )

    def test_password_form_keeps_the_saved_login_out(self):
        form = self.client.get(self.url).context["password_form"]
        for name in ("old_password", "new_password1", "new_password2"):
            self.assertEqual(
                form.fields[name].widget.attrs["autocomplete"], "new-password"
            )

    def confirm_url(self):
        change = EmailChangeRequest.objects.get(user=self.user)
        return reverse("confirm_email_change", args=[change.token])

    def test_change_email_waits_for_confirmation(self):
        r = self.post_email("new@example.com")
        self.assertRedirects(r, self.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["new@example.com"])
        self.assertIn(self.confirm_url(), mail.outbox[0].body)
        self.assertContains(self.client.get(self.url), "Waiting for confirmation")

    def test_confirmation_link_changes_the_email(self):
        self.post_email("new@example.com")
        r = self.client.get(self.confirm_url())
        self.assertRedirects(r, self.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")
        self.assertFalse(EmailChangeRequest.objects.exists())

    def test_confirmation_link_works_signed_out(self):
        self.post_email("new@example.com")
        url = self.confirm_url()
        self.client.logout()
        self.client.get(url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")

    def test_confirmation_link_works_once(self):
        self.post_email("new@example.com")
        url = self.confirm_url()
        self.client.get(url)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_expired_link_is_refused(self):
        self.post_email("new@example.com")
        url = self.confirm_url()
        EmailChangeRequest.objects.update(
            created_at=timezone.now() - EmailChangeRequest.VALID_FOR - timedelta(minutes=1)
        )
        self.client.get(url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")
        self.assertFalse(EmailChangeRequest.objects.exists())

    def test_address_taken_before_confirmation_is_refused(self):
        self.post_email("new@example.com")
        self.other.email = "new@example.com"
        self.other.save()
        self.client.get(self.confirm_url())
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")

    def test_asking_again_replaces_the_previous_request(self):
        self.post_email("first@example.com")
        old_url = self.confirm_url()
        self.post_email("second@example.com")
        self.assertEqual(self.client.get(old_url).status_code, 404)
        self.client.get(self.confirm_url())
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "second@example.com")

    def test_unknown_token_is_404(self):
        r = self.client.get("/profile/confirm-email/00000000-0000-4000-8000-000000000000/")
        self.assertEqual(r.status_code, 404)

    def test_email_taken_by_another_user_is_refused(self):
        r = self.post_email("taken@example.com")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "already used by another account")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")

    def test_email_taken_check_ignores_case(self):
        r = self.post_email("Taken@Example.COM")
        self.assertContains(r, "already used by another account")

    def test_change_email_needs_the_current_password(self):
        r = self.post_email("new@example.com", password="wrong")
        self.assertContains(r, "entered incorrectly")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")

    def test_invalid_email_is_refused(self):
        r = self.post_email("not-an-email")
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")

    def test_change_password_keeps_the_session(self):
        r = self.post_password(PASSWORD, "brand-New-pw-42")
        self.assertRedirects(r, self.url)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("brand-New-pw-42"))
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_change_password_needs_the_old_one(self):
        r = self.post_password("wrong", "brand-New-pw-42")
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_new_passwords_must_match(self):
        r = self.post_password(PASSWORD, "brand-New-pw-42", "something-else-42")
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_password_post_does_not_touch_the_email(self):
        self.post_password(PASSWORD, "brand-New-pw-42")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "reader@example.com")
