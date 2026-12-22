from django.contrib import admin
from django.urls import path, include
from api.views import CreateUserView, basic_page_detail
from contact.smtp_test import smtp_test_view
from contact.views import contact_view
from book.views import book_page_detail, books_page, home_page_detail, search_page
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView


urlpatterns = [
    path("", home_page_detail, name="home"),
    path(
        "robots.txt",
        TemplateView.as_view(template_name="robots.txt", content_type="text/plain"),
        name="robots",
    ),
    # Before admin.site.urls, whose catch-all would answer it with a 404.
    path(
        "admin/smtp-test/",
        admin.site.admin_view(smtp_test_view),
        name="admin-smtp-test",
    ),
    path("admin/", admin.site.urls),
    path("", include("users.urls")),
    path("api/user/register/", CreateUserView.as_view(), name="register"),
    path("api/token/", TokenObtainPairView.as_view(), name="get_token"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="refresh"),
    path("api-auth/", include("rest_framework.urls")),
    path("api/", include("api.urls")),
    path("api/", include("book.urls")),
    path("tinymce/", include("tinymce.urls")),
    path("book/<slug:url_alias>/", book_page_detail, name="book-page-detail"),
    path("books/", books_page, name="books"),
    path("search/", search_page, name="search"),
    path("contact/", contact_view, name="contact"),
    # Catch-all: render a BasicPage by its url_alias, e.g. /prima-pagina-test/
    # Must stay LAST so it doesn't shadow admin/, api/, tinymce/, etc.
    path("<slug:url_alias>/", basic_page_detail, name="basic-page-detail"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)