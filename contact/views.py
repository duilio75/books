import logging

from django.conf import settings
from django.contrib import messages
from django.core.mail import EmailMessage
from django.shortcuts import redirect, render

from users.recaptcha import verify_recaptcha

from .forms import ContactForm

logger = logging.getLogger(__name__)


def _notify(contact_message):
    """Email the message to the site's contact address; True if it was sent."""
    recipient = settings.CONTACT_RECIPIENT_EMAIL
    if not recipient:
        logger.warning(
            "CONTACT_RECIPIENT_EMAIL is not set: contact message %s was saved "
            "but not emailed.", contact_message.pk,
        )
        return False

    email = EmailMessage(
        subject=f"[Contact] {contact_message.subject}",
        body=(
            f"From: {contact_message.name} <{contact_message.email}>\n\n"
            f"{contact_message.message}"
        ),
        to=[recipient],
        # Replying in the mail client answers the visitor, not the site.
        reply_to=[contact_message.email],
    )
    try:
        email.send()
    except Exception:
        # The message is already in the database (see the admin), so the
        # visitor still gets a confirmation.
        logger.exception("Could not email contact message %s", contact_message.pk)
        return False
    return True


def contact_view(request):
    if request.method == "POST":
        form = ContactForm(request.POST)
        # Honeypot hits skip the check: they are dropped below anyway.
        if (
            form.is_valid()
            and not form.is_spam
            and not verify_recaptcha(request, "CONTACT")
        ):
            form.add_error(
                None, "We could not verify that you are human. Please try again."
            )

        if form.is_valid():
            # Bots that filled the honeypot get the same confirmation, so
            # they can't tell the message was dropped.
            if not form.is_spam:
                contact_message = form.save()
                if _notify(contact_message):
                    contact_message.email_sent = True
                    contact_message.save(update_fields=["email_sent"])
            messages.success(request, "Thanks for your message. We'll get back to you soon.")
            return redirect("contact")
    else:
        initial = {}
        if request.user.is_authenticated:
            initial["email"] = request.user.email
        form = ContactForm(initial=initial)

    return render(request, "partials/contact.html", {"form": form})
