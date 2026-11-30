from django import forms

from .models import ContactMessage


class ContactForm(forms.ModelForm):
    # Honeypot: hidden from people, so only bots fill it in. The view drops
    # any submission where it is not empty.
    website = forms.CharField(required=False)
    message = forms.CharField(max_length=5000, widget=forms.Textarea)

    class Meta:
        model = ContactMessage
        fields = ("name", "email", "subject", "message")

    def _single_line(self, field):
        # Collapse line breaks and repeated spaces: these values end up in the
        # notification email, and a newline in its Subject header is rejected.
        value = " ".join(self.cleaned_data[field].split())
        if not value:
            raise forms.ValidationError(self.fields[field].error_messages["required"])
        return value

    def clean_name(self):
        return self._single_line("name")

    def clean_subject(self):
        return self._single_line("subject")

    @property
    def is_spam(self):
        return bool(self.cleaned_data.get("website"))
