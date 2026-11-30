from django.db import models


class ContactMessage(models.Model):
    """A message sent through the public contact form.

    Stored before the notification email goes out, so a failed SMTP send
    never loses the message; `email_sent` records whether it was delivered.
    """

    name = models.CharField(max_length=100)
    email = models.EmailField()
    subject = models.CharField(max_length=150)
    message = models.TextField()
    email_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.subject} ({self.email})"
