"""Models for testimonials."""

from django.db import models
from imagekit.models import ImageSpecField, ProcessedImageField
from imagekit.processors import ResizeToFit

from learning_resources.constants import LearningResourceType
from main.models import TimestampedModel
from testimonials.utils import avatar_uri, cover_uri

AVATAR_SMALL_MAX_DIMENSION = 22
AVATAR_MEDIUM_MAX_DIMENSION = 90


class Attestation(TimestampedModel):
    """Stores testimonial attestations."""

    attestant_name = models.CharField(
        max_length=200, help_text="The name of the attestant"
    )
    title = models.CharField(max_length=255, help_text="The attestant's title")
    quote = models.TextField(help_text="The testimonial attestation")
    position = models.IntegerField(
        help_text="The position the attestation should occupy", default=1
    )
    channels = models.ManyToManyField(
        "channels.Channel",
        related_name="+",
        help_text="Channels that the testimonial belongs to",
        blank=True,
    )
    offerors = models.ManyToManyField(
        "learning_resources.LearningResourceOfferor",
        related_name="+",
        help_text="The offerors that this attestation can appear on",
        blank=True,
    )
    publish_date = models.DateTimeField(
        null=True, blank=True, help_text="The datetime to show the testimonial"
    )

    avatar = ProcessedImageField(
        max_length=2083,
        upload_to=avatar_uri,
        help_text="The attestant's avatar",
        null=True,
        blank=True,
    )
    avatar_small = ImageSpecField(
        source="avatar",
        processors=[
            ResizeToFit(
                height=AVATAR_SMALL_MAX_DIMENSION,
                width=AVATAR_SMALL_MAX_DIMENSION,
                upscale=False,
            )
        ],
    )
    avatar_medium = ImageSpecField(
        source="avatar",
        processors=[
            ResizeToFit(
                height=AVATAR_MEDIUM_MAX_DIMENSION,
                width=AVATAR_MEDIUM_MAX_DIMENSION,
                upscale=False,
            )
        ],
    )

    cover = ProcessedImageField(
        null=True,
        blank=True,
        max_length=2083,
        upload_to=cover_uri,
        help_text="Optional cover image, only used on certain views (homepage)",
    )
    location = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_default="",
        help_text="Where the attestant is from, shown after their name",
    )
    summary = models.TextField(
        blank=True,
        default="",
        db_default="",
        help_text="A short summary of the attestant's story",
    )
    story_url = models.URLField(
        max_length=2048,
        blank=True,
        default="",
        db_default="",
        help_text="The attestant's full story. Leave blank to hide the link.",
    )
    resource = models.ForeignKey(
        "learning_resources.LearningResource",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        limit_choices_to=~models.Q(
            resource_type=LearningResourceType.learning_path.name
        ),
        help_text="A resource from the story. Leave blank to hide the link.",
    )
