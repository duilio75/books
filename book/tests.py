from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Book, BookTopic, Topic


class SearchSubjectsTests(TestCase):
    def test_subjects_are_passed_on_as_categories(self):
        response = mock.Mock(ok=True, status_code=200)
        response.json.return_value = {
            "results": [
                {"id": "OL1W", "title": "Dune", "subjects": ["Science fiction", " ", "science fiction", "Deserts"]},
                {"id": "OL2W", "title": "No subjects"},
            ]
        }
        with mock.patch("book.views.session_with_retries") as session:
            session.return_value.get.return_value = response
            data = self.client.get(reverse("google-books-search"), {"q": "dune"}).json()

        self.assertEqual(data["items"][0]["volumeInfo"]["categories"], ["Science fiction", "Deserts"])
        self.assertEqual(data["items"][1]["volumeInfo"]["categories"], [])


class ReviewSubjectsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.url = reverse("book-review-create")

    def post(self, **extra):
        payload = {
            "volume_id": "OL1W",
            "title": "Dune",
            "author": "Frank Herbert",
            "rating": 5,
            "review_text": "Great.",
            **extra,
        }
        return self.client.post(self.url, payload, format="json")

    def test_each_subject_gets_a_row(self):
        response = self.post(subjects=["Science fiction", "Deserts", "Science fiction", ""])
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotIn("subjects", response.json())
        book = Book.objects.get(volume="OL1W")
        self.assertCountEqual(
            book.topics.values_list("topic__topic", flat=True), ["Science fiction", "Deserts"]
        )

    def test_later_review_only_adds_missing_topics(self):
        self.post(subjects=["Science fiction"])
        self.post(subjects=["science fiction", "Deserts"])
        self.assertCountEqual(
            BookTopic.objects.values_list("topic__topic", flat=True), ["Science fiction", "Deserts"]
        )

    def test_topic_string_is_stored_once_across_books(self):
        self.post(subjects=["Science fiction", "Deserts"])
        self.post(volume_id="OL2W", title="Foundation", subjects=["science fiction", "Empires"])

        self.assertCountEqual(
            Topic.objects.values_list("topic", flat=True),
            ["Science fiction", "Deserts", "Empires"],
        )
        self.assertEqual(BookTopic.objects.count(), 4)
        shared = Topic.objects.get(topic="Science fiction")
        self.assertEqual(shared.book_topics.count(), 2)

    def test_duplicate_topics_are_rejected(self):
        from django.db import IntegrityError, transaction

        Topic.objects.create(topic="Deserts")
        for duplicate in ("Deserts", "deserts"):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Topic.objects.create(topic=duplicate)

    def test_book_api_lists_topic_text(self):
        self.post(subjects=["Deserts"])
        book = Book.objects.get(volume="OL1W")
        # The book API requires a logged-in user.
        self.client.force_authenticate(get_user_model().objects.create_user("reader"))
        data = self.client.get(reverse("book-detail", args=[book.pk])).json()
        self.assertEqual([t["topic"] for t in data["topics"]], ["Deserts"])

    def test_review_without_subjects_still_works(self):
        self.assertEqual(self.post().status_code, 201)
        self.assertEqual(BookTopic.objects.count(), 0)


# Rendering a full page resolves {% static %} URLs; the production manifest
# storage needs collectstatic first, so use the plain storage here.
@override_settings(
    STORAGES={
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class BookPageTopicsTests(TestCase):
    def test_topics_are_listed_on_the_book_page(self):
        book = Book.objects.create(title="Dune", volume="OL1W", author="Frank Herbert")
        BookTopic.objects.create(book=book, topic=Topic.objects.create(topic="Science fiction"))
        BookTopic.objects.create(book=book, topic=Topic.objects.create(topic="Deserts & dunes"))

        response = self.client.get(f"/book/{book.url_alias}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [t.topic for t in response.context["topics"]], ["Deserts & dunes", "Science fiction"]
        )
        self.assertContains(response, "Science fiction")
        self.assertContains(response, "Deserts &amp; dunes")

    def test_review_button_carries_the_topics(self):
        import html, json, re

        book = Book.objects.create(title="Dune", volume="OL1W", author="Frank Herbert")
        BookTopic.objects.create(book=book, topic=Topic.objects.create(topic='Sand "worms" & it\'s <b>'))
        BookTopic.objects.create(book=book, topic=Topic.objects.create(topic="Deserts"))

        content = self.client.get(f"/book/{book.url_alias}/").content.decode()

        attr = re.search(r"data-book='([^']*)'", content).group(1)
        self.assertEqual(
            json.loads(html.unescape(attr))["subjects"], ["Deserts", 'Sand "worms" & it\'s <b>']
        )

    def page(self, topic_count):
        book = Book.objects.create(title="Dune", volume="OL1W", author="Frank Herbert", cover_url="")
        for i in range(topic_count):
            topic = Topic.objects.create(topic=f"Topic {i:02d}")
            BookTopic.objects.create(book=book, topic=topic)
        return self.client.get(reverse("book-page-detail", args=[book.url_alias]))

    # The page has other <details> elements (the cookie banner), so the topic
    # accordion is identified by the label of its list.
    ACCORDION = 'aria-label="More topics"'

    def test_up_to_seven_topics_are_all_shown_without_an_accordion(self):
        r = self.page(7)
        self.assertContains(r, "Topic 06</li>")
        self.assertNotContains(r, self.ACCORDION)

    def test_topics_beyond_seven_go_in_an_accordion(self):
        r = self.page(9)
        self.assertContains(r, "Show 2 more")
        visible, _, collapsed = r.content.decode().partition(self.ACCORDION)
        self.assertIn("Topic 06</li>", visible)
        self.assertNotIn("Topic 07</li>", visible)
        self.assertIn("Topic 07</li>", collapsed)
        self.assertIn("Topic 08</li>", collapsed)
