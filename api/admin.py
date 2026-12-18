from django.contrib import admin
from .models import BasicPage, BasicPageContentBlock, ContentBlock, Faq, Gallery



# Register your models here.

class FullWidthFieldsMixin:
    """Let the inputs of the fields named in full_width_fields span the whole row."""

    full_width_fields = ()

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name in self.full_width_fields and formfield is not None:
            formfield.widget.attrs["style"] = "width: 100%;"
        return formfield


class BasicPageContentBlockInline(admin.TabularInline):
    model = BasicPageContentBlock
    extra = 1


@admin.register(BasicPage)
class BasicPageAdmin(FullWidthFieldsMixin, admin.ModelAdmin):
    full_width_fields = ("title", "subtitle")
    list_display = ("title", "url_alias", "created_at")
    # url_alias auto-fills from the title if left blank, but can be edited.
    readonly_fields = ("created_at", "updated_at")
    search_fields = ("title", "subtitle", "body")
    filter_horizontal = ("content_faqs",)
    inlines = [BasicPageContentBlockInline]


@admin.register(ContentBlock)
class ContentBlockAdmin(FullWidthFieldsMixin, admin.ModelAdmin):
    full_width_fields = ("title", "sub_title")
    list_display = ("title", "sub_title")
    search_fields = ("title", "sub_title", "body")


@admin.register(Gallery)
class GalleryAdmin(admin.ModelAdmin):
    list_display = ("title", "alt")
    search_fields = ("title", "alt")


@admin.register(Faq)
class FaqAdmin(admin.ModelAdmin):
    list_display = ("title", "description")
    search_fields = ("title", "description", "answer")
