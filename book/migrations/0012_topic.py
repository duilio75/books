import uuid

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


def topics_to_rows(apps, schema_editor):
    """Move each BookTopic's topic string into Topic and point the link at it.

    Strings are matched case-insensitively (the first spelling seen is kept).
    A book that had the same topic twice in different spellings keeps one link.
    """
    Topic = apps.get_model("book", "Topic")
    BookTopic = apps.get_model("book", "BookTopic")

    topics = {}  # lowercased string -> Topic
    linked = set()  # (book_id, topic_id) already kept
    for link in BookTopic.objects.order_by("topic_text", "pk").iterator():
        text = link.topic_text.strip()
        if not text:
            link.delete()
            continue
        topic = topics.get(text.lower())
        if topic is None:
            topic = topics[text.lower()] = Topic.objects.create(topic=text)
        if (link.book_id, topic.pk) in linked:
            link.delete()
            continue
        linked.add((link.book_id, topic.pk))
        link.topic = topic
        link.save(update_fields=["topic"])


def rows_to_topics(apps, schema_editor):
    BookTopic = apps.get_model("book", "BookTopic")
    for link in BookTopic.objects.select_related("topic").iterator():
        link.topic_text = link.topic.topic
        link.save(update_fields=["topic_text"])


class Migration(migrations.Migration):

    dependencies = [
        ("book", "0011_bookreview_owner"),
    ]

    operations = [
        migrations.CreateModel(
            name="Topic",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("topic", models.CharField(max_length=255, unique=True)),
            ],
            options={
                "ordering": ["topic"],
                "constraints": [
                    models.UniqueConstraint(
                        django.db.models.functions.text.Lower("topic"),
                        name="book_topic_topic_ci_unique",
                    ),
                ],
            },
        ),
        # BookTopic.topic (string) -> BookTopic.topic (FK to Topic), keeping the data.
        migrations.AlterUniqueTogether(name="booktopic", unique_together=set()),
        migrations.RenameField(model_name="booktopic", old_name="topic", new_name="topic_text"),
        migrations.AlterField(
            model_name="booktopic",
            name="topic_text",
            field=models.CharField(max_length=255, default=""),
        ),
        migrations.AddField(
            model_name="booktopic",
            name="topic",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="book_topics",
                to="book.topic",
            ),
        ),
        migrations.RunPython(topics_to_rows, rows_to_topics),
        migrations.RemoveField(model_name="booktopic", name="topic_text"),
        migrations.AlterField(
            model_name="booktopic",
            name="topic",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="book_topics",
                to="book.topic",
            ),
        ),
        migrations.AlterUniqueTogether(name="booktopic", unique_together={("book", "topic")}),
    ]
