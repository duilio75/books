"""Admin page that sends a test email, to check the outgoing mail settings."""

import logging

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage, get_connection
from django.shortcuts import redirect, render
from django.utils import timezone

logger = logging.getLogger(__name__)

# Give up before gunicorn's 30 second worker timeout kills the request, so an
# unreachable server shows up as an error on the page instead of a 502.
SMTP_TIMEOUT = 15


class SmtpTestForm(forms.Form):
    recipient = forms.EmailField(label="Send to")
    subject = forms.CharField(max_length=200, initial="SMTP test")
    message = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 6, "cols": 60}),
        initial="This is a test email sent from the site admin.",
    )

    def clean_subject(self):
        # A line break in the Subject header is rejected when sending.
        return " ".join(self.cleaned_data["subject"].split())


def _mail_settings():
    """The settings in use, shown next to the form. Never the password."""
    return [
        ("Backend", settings.EMAIL_BACKEND),
        ("Host", settings.EMAIL_HOST or "(not set)"),
        ("Port", settings.EMAIL_PORT),
        ("TLS", "yes" if settings.EMAIL_USE_TLS else "no"),
        ("User", settings.EMAIL_HOST_USER or "(not set)"),
        ("Password", "set" if settings.EMAIL_HOST_PASSWORD else "(not set)"),
        ("From", settings.DEFAULT_FROM_EMAIL),
    ]


def smtp_test_view(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    if request.method == "POST":
        form = SmtpTestForm(request.POST)
        if form.is_valid():
            recipient = form.cleaned_data["recipient"]
            email = EmailMessage(
                subject=form.cleaned_data["subject"],
                body=(
                    f"{form.cleaned_data['message']}\n\n"
                    f"-- \nSent by {request.user.get_username()} "
                    f"on {timezone.now():%Y-%m-%d %H:%M:%S %Z}"
                ),
                to=[recipient],
                connection=get_connection(timeout=SMTP_TIMEOUT),
            )
            try:
                email.send()
            except Exception as exc:
                logger.exception("SMTP test to %s failed", recipient)
                # The error is the point of this page: show it as it is.
                messages.error(
                    request,
                    f"Could not send to {recipient}: {type(exc).__name__}: {exc}",
                )
            else:
                messages.success(
                    request, f"The mail server accepted the message for {recipient}."
                )
                return redirect("admin-smtp-test")
    else:
        form = SmtpTestForm(initial={"recipient": request.user.email})

    return render(
        request,
        "admin/smtp_test.html",
        {
            **admin.site.each_context(request),
            "title": "SMTP test",
            "form": form,
            "mail_settings": _mail_settings(),
        },
    )
