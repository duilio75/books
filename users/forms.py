import uuid

from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserCreationForm,
)
from django.contrib.auth.models import User
from django.utils import timezone

from .models import EmailChangeRequest


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    terms_accepted = forms.BooleanField(
        required=True,
        initial=False,
        label=(
            "I confirm that I am at least 18 years old and that I have read "
            "and accept the Terms and Conditions."
        ),
        error_messages={
            "required": (
                "You must confirm that you are at least 18 years old and accept "
                "the Terms and Conditions."
            )
        },
    )
    privacy_accepted = forms.BooleanField(
        required=True,
        initial=False,
        label="I have read and accept the Privacy Policy.",
        error_messages={
            "required": "You must accept the Privacy Policy."
        },
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    pass


_INPUT_CLASS = (
    "form-input w-full rounded-lg border border-gray-200 px-4 py-2.5 text-sm "
    "text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none "
    "focus:ring-2 focus:ring-blue-500/20"
)


def _style_fields(form):
    """Give every widget the site's input look (see users/_field.html)."""
    for field in form.fields.values():
        css = _INPUT_CLASS
        if isinstance(field.widget, forms.PasswordInput):
            css += " pr-10"  # room for the show/hide toggle
        field.widget.attrs["class"] = css


class EmailChangeForm(forms.Form):
    """Ask to change the signed-in user's email address.

    Asks for the current password, since the email address is where account
    mail goes, and refuses an address another account already uses. Saving
    does not touch ``user.email``: it records an ``EmailChangeRequest`` that
    takes effect once the new address has been confirmed.
    """

    email = forms.EmailField(
        label="Change Email address",
        max_length=User._meta.get_field("email").max_length,
        widget=forms.EmailInput(
            attrs={
                # "off", not "email": the browser must not offer the saved
                # login here, the user is typing an address it has never seen.
                "autocomplete": "off",
                "placeholder": "Insert your new email address",
            }
        ),
    )
    current_password = forms.CharField(
        label="Current password",
        strip=False,
        # "new-password" is the one value browsers honour to keep the saved
        # login out of a password field; with "current-password" they prefill
        # it and put the saved username in the email field above.
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        _style_fields(self)

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"])
        if email.lower() == self.user.email.lower():
            raise forms.ValidationError("This is already your email address.")
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError(
                "This email address is already used by another account."
            )
        return email

    def clean_current_password(self):
        password = self.cleaned_data["current_password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("Your password was entered incorrectly.")
        return password

    def save(self):
        change, _ = EmailChangeRequest.objects.update_or_create(
            user=self.user,
            defaults={
                "new_email": self.cleaned_data["email"],
                "token": uuid.uuid4(),
                "created_at": timezone.now(),
            },
        )
        return change


class ProfilePasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Current password"
        # Django's form autofocuses this field; on a page with two forms that
        # would drop the cursor in the second one on every load.
        self.fields["old_password"].widget.attrs.pop("autofocus", None)
        # Same reason as EmailChangeForm.current_password: keep the browser
        # from prefilling the saved password.
        self.fields["old_password"].widget.attrs["autocomplete"] = "new-password"
        _style_fields(self)
