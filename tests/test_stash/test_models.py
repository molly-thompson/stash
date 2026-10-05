"""Tests for stash items and user-defined categories."""

import pytest
from django.db import IntegrityError, transaction

from accounts.models import User
from stash.models import Category, StashItem


def make_user(email: str) -> User:
    """Create a user for a test."""
    return User.objects.create_user(
        username=email.split("@", maxsplit=1)[0],
        email=email,
        password="a-strong-test-password",
    )


@pytest.mark.django_db
def test_item_can_have_zero_or_multiple_categories() -> None:
    """Items may be uncategorized or associated with several owned categories."""
    owner = make_user("owner@example.com")
    first = Category.objects.create(owner=owner, name="Django")
    second = Category.objects.create(owner=owner, name="SQL")
    item = StashItem.objects.create(owner=owner, title="Query", content="SELECT 1;")
    item.categories.add(first, second)

    assert list(item.categories.all()) == [first, second]
    uncategorized = StashItem.objects.create(
        owner=owner,
        title="Command",
        content="git status",
    )
    assert not uncategorized.categories.exists()


@pytest.mark.django_db
def test_category_names_are_unique_per_user_only() -> None:
    """A user cannot repeat a category name, but another user can."""
    first_owner = make_user("first@example.com")
    second_owner = make_user("second@example.com")
    Category.objects.create(owner=first_owner, name="Commands")
    Category.objects.create(owner=second_owner, name="Commands")

    with pytest.raises(IntegrityError), transaction.atomic():
        Category.objects.create(owner=first_owner, name="Commands")


@pytest.mark.django_db
def test_category_filter_value_slug_tracks_current_name() -> None:
    """Filter values use the category id and generate a fresh readable slug."""
    owner = make_user("owner@example.com")
    category = Category.objects.create(owner=owner, name="Django Tips")
    initial_value = category.filter_value

    category.name = "SQL Notes"
    category.save()

    assert initial_value == f"{category.pk}-django-tips"
    assert category.filter_value == f"{category.pk}-sql-notes"


@pytest.mark.django_db
def test_item_timestamps_are_populated() -> None:
    """Items receive creation and update timestamps."""
    owner = make_user("owner@example.com")
    item = StashItem.objects.create(owner=owner, title="Tip", content="Useful")

    assert item.created_at is not None
    assert item.updated_at is not None
