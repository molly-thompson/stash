"""Models for saved Stash items and user-defined categories."""

from django.conf import settings
from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    """A user-owned label for grouping stash items."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stash_categories",
    )
    name = models.CharField(max_length=50)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Configure category uniqueness and ordering."""

        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                name="unique_category_name_per_owner",
            )
        ]

    def __str__(self) -> str:
        """Return the category name."""
        return self.name

    @property
    def filter_value(self) -> str:
        """Return a dynamic id/name slug for human-readable filter URLs."""
        return f"{self.pk}-{slugify(self.name) or 'category'}"


class StashItem(models.Model):
    """A saved piece of technical knowledge owned by one user."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stash_items",
    )
    title = models.CharField(max_length=200)
    content = models.TextField()
    categories = models.ManyToManyField(
        Category,
        blank=True,
        related_name="items",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        """Configure item ordering."""

        ordering = ["-updated_at", "-pk"]

    def __str__(self) -> str:
        """Return the item title."""
        return self.title
