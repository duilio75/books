from django.core.exceptions import ValidationError
from django.db import models
from django.urls import NoReverseMatch, reverse

# Create your models here.


class Menu(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class MenuItem(models.Model):
    menu = models.ForeignKey(Menu, related_name="items", on_delete=models.CASCADE)
    title = models.CharField(max_length=100)
    url = models.CharField(
        max_length=255,
        blank=True,
        help_text=(
            "The literal address, used exactly as typed. Use it for pages "
            "created in admin (e.g. /my-about-page/), a single book "
            "(/book/its-alias/) or an external site (https://example.com). "
            "Ignored when Named url is filled in and valid."
        ),
    )
    named_url = models.CharField(
        max_length=100,
        blank=True,
        help_text=(
            "The name of a page built into the site, e.g. home, books, "
            "search, contact, signin, signup, dashboard. The address is "
            "looked up for you and takes priority over Url. Names are "
            "case-sensitive: contact, not Contact. Leave empty to use Url."
        ),
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        related_name="children",
        on_delete=models.CASCADE
    )
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.title

    def clean(self):
        # Catch a mistyped URL name in the admin form, where it can be fixed.
        if self.named_url:
            try:
                reverse(self.named_url)
            except NoReverseMatch:
                raise ValidationError({
                    "named_url": (
                        f"No URL is named '{self.named_url}'. Names are "
                        "case-sensitive (e.g. 'contact', not 'Contact') and "
                        "must not need arguments."
                    )
                })

    def get_url(self):
        if self.named_url:
            try:
                return reverse(self.named_url)
            except NoReverseMatch:
                # The menu is on every page: a bad name must not take the
                # whole site down, so fall back to the plain URL.
                pass
        return self.url or "#"
