from django.contrib import admin
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.contrib.admin.utils import quote
from django.http import HttpResponseRedirect
from django.urls import reverse


def _stay_on_change_page(fallback):
    """Build a replacement for ModelAdmin.response_post_save_{add,change}."""

    def response(self, request, obj):
        # Without access to the change page, keep Django's default redirect.
        if not self.has_view_or_change_permission(request, obj):
            return fallback(self, request, obj)
        opts = self.opts
        url = reverse(
            f"admin:{opts.app_label}_{opts.model_name}_change",
            args=(quote(obj.pk),),
            current_app=self.admin_site.name,
        )
        # Keep the changelist filters, so going back to the list restores them.
        url = add_preserved_filters(
            {"preserved_filters": self.get_preserved_filters(request), "opts": opts},
            url,
        )
        return HttpResponseRedirect(url)

    return response


def stay_on_change_page_after_save():
    """
    Make the admin "Save" button reload the object's change page instead of
    going back to the changelist, for every ModelAdmin (including the ones from
    Django and third-party apps). "Save and add another" is unaffected.
    """
    model_admin = admin.ModelAdmin
    if getattr(model_admin, "_stays_on_change_page", False):
        return
    model_admin.response_post_save_add = _stay_on_change_page(
        model_admin.response_post_save_add
    )
    model_admin.response_post_save_change = _stay_on_change_page(
        model_admin.response_post_save_change
    )
    model_admin._stays_on_change_page = True
