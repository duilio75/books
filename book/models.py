import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils.text import slugify
from tinymce.models import HTMLField


class Book(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    volume = models.CharField(max_length=255, unique=True)
    author = models.CharField(max_length=75)
    cover_url = models.CharField(max_length=255)
    description = HTMLField()
    published_year = models.CharField(max_length=12, blank=True, null=True)
    # ASCII slug derived from the title, e.g. "Café Society" -> "cafe-society".
    url_alias = models.SlugField(max_length=255, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        base = slugify(self.url_alias) if self.url_alias else slugify(self.title)
        alias = base
        counter = 1
        qs = Book.objects.exclude(pk=self.pk)
        while qs.filter(url_alias=alias).exists():
            counter += 1
            alias = f"{base}-{counter}"
        self.url_alias = alias
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class BookLabel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="labels")
    label = models.CharField(max_length=255)

    class Meta:
        unique_together = ("book", "label")

    def __str__(self):
        return self.label


class Topic(models.Model):
    """A topic string, stored once and shared by every book that has it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    topic = models.CharField(max_length=255, unique=True)

    class Meta:
        ordering = ["topic"]
        constraints = [
            # unique=True alone would still let "Deserts" and "deserts" coexist.
            models.UniqueConstraint(Lower("topic"), name="book_topic_topic_ci_unique"),
        ]

    def __str__(self):
        return self.topic


class BookTopic(models.Model):
    """Links a Book to one of its Topics (column: topic_id)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="topics")
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="book_topics")

    class Meta:
        unique_together = ("book", "topic")

    def __str__(self):
        return self.topic.topic


class BookReview(models.Model):
    # Reviews may be left without logging in, so `owner` is nullable. Callers that
    # need a plain number read `owner_ref`, which is 0 for an anonymous review.
    ANONYMOUS_OWNER_ID = 0

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="reviews")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="book_reviews",
    )
    volume_id = models.CharField(max_length=50)
    title = models.CharField(max_length=255)
    author = models.CharField(max_length=255, blank=True)
    cover_url = models.CharField(max_length=500, blank=True)
    rating = models.PositiveSmallIntegerField()  # 1-5
    review_text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def owner_ref(self):
        """The owner's user id, or 0 when the review was left anonymously."""
        return self.owner_id or self.ANONYMOUS_OWNER_ID

    def __str__(self):
        return f"{self.title} — {self.rating}/5"


class Edition(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="editions")
    isbn13 = models.CharField(max_length=13, blank=True)
    isbn10 = models.CharField(max_length=10, blank=True)
    publisher = models.CharField(max_length=255, blank=True)
    language = models.CharField(max_length=50, blank=True)
    format = models.CharField(max_length=100, blank=True)
    publication_date = models.DateField(blank=True, null=True)
    page_count = models.PositiveIntegerField(blank=True, null=True)
    cover_url = models.CharField(max_length=500, blank=True)

    def __str__(self):
        return f"{self.book.title} ({self.format or self.publisher or self.isbn13})"


class Source(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="sources")
    source_name = models.TextField(blank=True, null=True)
    url = models.CharField(max_length=255)
    type = models.CharField(max_length=255)
    verified = models.BooleanField(default=False)
    format = models.CharField(max_length=255)
    added_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.url
