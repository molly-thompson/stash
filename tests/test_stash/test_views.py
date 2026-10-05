"""Tests for dashboard Stash fragments and CRUD endpoints."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from stash.models import Category, StashItem


def create_user(email: str) -> User:
    """Create a user for a test."""
    return User.objects.create_user(
        username=email.split("@", maxsplit=1)[0],
        email=email,
        password="a-strong-test-password",
    )


@pytest.mark.django_db
def test_dashboard_renders_stash_collection_for_authenticated_user(
    client: Client,
) -> None:
    """The account dashboard composes the user's Stash collection."""
    user = create_user("owner@example.com")
    item = StashItem.objects.create(
        owner=user, title="Git status", content="git status"
    )
    client.force_login(user)

    response = client.get(reverse("accounts:dashboard"))

    assert response.status_code == 200
    assert "accounts/dashboard.html" in [
        template.name for template in response.templates
    ]
    assert b"Git status" in response.content
    assert b'id="stash-controls"' in response.content
    assert b'id="stash-items"' in response.content
    assert item.owner == user


@pytest.mark.django_db
def test_bookmarked_dashboard_detail_composes_full_page(client: Client) -> None:
    """A detail bookmark loads the account shell around the Stash detail."""
    user = create_user("owner@example.com")
    item = StashItem.objects.create(
        owner=user, title="Git status", content="git status"
    )
    client.force_login(user)

    response = client.get(reverse("accounts:dashboard"), {"item": item.pk})

    assert response.status_code == 200
    assert "accounts/dashboard.html" in [
        template.name for template in response.templates
    ]
    assert b"<!DOCTYPE html>" in response.content
    assert b"Git status" in response.content


@pytest.mark.django_db
def test_detail_endpoint_returns_only_owner_scoped_fragment(client: Client) -> None:
    """Detail endpoints render fragments and hide items belonging to others."""
    owner = create_user("owner@example.com")
    other = create_user("other@example.com")
    item = StashItem.objects.create(owner=owner, title="Private", content="secret")
    client.force_login(owner)

    response = client.get(reverse("stash:item_detail", args=[item.pk]))
    assert response.status_code == 200
    assert b"<!DOCTYPE html>" not in response.content
    assert b'id="my_stash"' in response.content
    assert response["HX-Push-Url"] == f"/account/?item={item.pk}"

    client.force_login(other)
    denied = client.get(reverse("stash:item_detail", args=[item.pk]))
    assert denied.status_code == 404
    assert b"secret" not in denied.content


@pytest.mark.django_db
def test_dashboard_does_not_expose_other_users_bookmarked_items(
    client: Client,
) -> None:
    """A foreign item id in the dashboard URL does not disclose its contents."""
    owner = create_user("owner@example.com")
    other = create_user("other@example.com")
    item = StashItem.objects.create(
        owner=other,
        title="Private",
        content="private-data",
    )
    client.force_login(owner)

    response = client.get(
        reverse("accounts:dashboard"),
        {"item": item.pk},
    )

    assert response.status_code == 200
    assert b"private-data" not in response.content
    assert b"Private" not in response.content


@pytest.mark.django_db
def test_collection_target_can_replace_entire_stash_component(
    client: Client,
) -> None:
    """Category filtering from detail fragments can refresh the whole component."""
    user = create_user("owner@example.com")
    category = Category.objects.create(owner=user, name="Django")
    item = StashItem.objects.create(owner=user, title="Migrations", content="manage.py")
    item.categories.add(category)
    client.force_login(user)

    response = client.get(
        reverse("stash:list"),
        {"category": category.filter_value},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="my_stash",
    )

    assert response.status_code == 200
    assert b'id="my_stash"' in response.content
    assert b'id="stash-controls"' in response.content
    assert b"Migrations" in response.content


@pytest.mark.django_db
def test_filtering_from_item_category_refreshes_filter_controls(
    client: Client,
) -> None:
    """A category click refreshes the stash root so the filter select stays in sync."""
    user = create_user("owner@example.com")
    category = Category.objects.create(owner=user, name="Django")
    item = StashItem.objects.create(owner=user, title="Migrations", content="manage.py")
    item.categories.add(category)
    client.force_login(user)

    response = client.get(
        reverse("stash:list"),
        {"category": category.filter_value},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="my_stash",
    )

    assert response.status_code == 200
    assert b'id="stash-controls"' in response.content
    assert f'value="{category.filter_value}" selected'.encode() in response.content


@pytest.mark.django_db
def test_collection_search_filters_only_the_current_users_items(
    client: Client,
) -> None:
    """Search matches title/content without leaking other users' items."""
    owner = create_user("owner@example.com")
    other = create_user("other@example.com")
    StashItem.objects.create(owner=owner, title="Django key", content="secret key")
    StashItem.objects.create(owner=owner, title="SQL", content="SELECT 1")
    StashItem.objects.create(owner=other, title="Django key", content="not yours")
    client.force_login(owner)

    response = client.get(
        reverse("stash:list"),
        {"q": "Django"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert b"Django key" in response.content
    assert b"SQL" not in response.content
    assert b"not yours" not in response.content
    assert response["HX-Push-Url"] == "/account/?q=Django"


@pytest.mark.django_db
def test_category_filter_uses_id_and_accepts_old_dynamic_slug(client: Client) -> None:
    """Category ids identify filters even if their readable name slug is stale."""
    owner = create_user("owner@example.com")
    category = Category.objects.create(owner=owner, name="Django")
    item = StashItem.objects.create(
        owner=owner, title="Migrations", content="makemigrations"
    )
    item.categories.add(category)
    StashItem.objects.create(owner=owner, title="Other", content="unrelated")
    category_value = f"{category.pk}-old-category-name"
    client.force_login(owner)

    response = client.get(
        reverse("stash:list"),
        {"category": category_value},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert b"Migrations" in response.content
    assert b"unrelated" not in response.content
    assert response["HX-Push-Url"] == f"/account/?category={category_value}"


@pytest.mark.django_db
def test_collection_paginates_filtered_items(client: Client) -> None:
    """The collection endpoint returns the requested page and links to the next."""
    user = create_user("owner@example.com")
    for index in range(21):
        StashItem.objects.create(
            owner=user,
            title=f"Item {index:02}",
            content=f"content {index}",
        )
    client.force_login(user)

    first_page = client.get(reverse("stash:list"), HTTP_HX_REQUEST="true")
    second_page = client.get(
        reverse("stash:list"),
        {"page": "2"},
        HTTP_HX_REQUEST="true",
    )

    assert first_page.status_code == 200
    assert b"Item 20" in first_page.content
    assert b"Item 00" not in first_page.content
    assert b"Next" in first_page.content
    assert second_page.status_code == 200
    assert b"Item 00" in second_page.content
    assert b"Page 2 of 2" in second_page.content
    assert second_page["HX-Push-Url"] == "/account/?page=2"


@pytest.mark.django_db
def test_item_create_returns_fragment_and_message(client: Client) -> None:
    """Successful create returns the refreshed dashboard component and message."""
    user = create_user("owner@example.com")
    client.force_login(user)

    response = client.post(
        reverse("stash:item_create"),
        {"title": "Django command", "content": "manage.py check"},
        HTTP_HX_REQUEST="true",
    )

    item = StashItem.objects.get(owner=user, title="Django command")
    assert response.status_code == 200
    assert response["HX-Retarget"] == "#my_stash"
    assert response["HX-Reswap"] == "outerHTML"
    assert response["HX-Trigger"] == "stashModalClose"
    assert b'id="my_stash"' in response.content
    assert b"Item added to your stash." in response.content
    assert item.content == "manage.py check"


@pytest.mark.django_db
def test_item_create_validation_errors_remain_in_modal(client: Client) -> None:
    """Invalid form submissions return modal content and do not create items."""
    user = create_user("owner@example.com")
    client.force_login(user)

    response = client.post(
        reverse("stash:item_create"),
        {"title": "", "content": ""},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert b"modal-header" in response.content
    assert b"This field is required." in response.content
    assert not StashItem.objects.filter(owner=user).exists()


@pytest.mark.django_db
def test_item_form_rejects_another_users_category(client: Client) -> None:
    """An item cannot be assigned to a category owned by another user."""
    user = create_user("owner@example.com")
    other = create_user("other@example.com")
    category = Category.objects.create(owner=other, name="Private category")
    client.force_login(user)

    response = client.post(
        reverse("stash:item_create"),
        {
            "title": "Attempt",
            "content": "not allowed",
            "categories": [category.pk],
        },
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert not StashItem.objects.filter(owner=user).exists()


@pytest.mark.django_db
def test_item_edit_and_delete_are_owner_scoped(client: Client) -> None:
    """A user can edit/delete their own item but cannot mutate another's."""
    owner = create_user("owner@example.com")
    other = create_user("other@example.com")
    item = StashItem.objects.create(owner=owner, title="Before", content="content")
    other_item = StashItem.objects.create(
        owner=other,
        title="Other",
        content="private",
    )
    client.force_login(owner)

    denied = client.post(
        reverse("stash:item_update", args=[other_item.pk]),
        {"title": "Taken", "content": "no"},
        HTTP_HX_REQUEST="true",
    )
    assert denied.status_code == 404
    item_response = client.post(
        reverse("stash:item_update", args=[item.pk]),
        {"title": "After", "content": "updated"},
        HTTP_HX_REQUEST="true",
    )
    assert item_response.status_code == 200
    item.refresh_from_db()
    assert item.title == "After"

    confirmation = client.get(reverse("stash:item_delete", args=[item.pk]))
    assert confirmation.status_code == 200
    assert item_response.status_code == 200
    delete_response = client.post(
        reverse("stash:item_delete", args=[item.pk]),
        {},
        HTTP_HX_REQUEST="true",
    )
    assert delete_response.status_code == 200
    assert not StashItem.objects.filter(pk=item.pk).exists()
    assert StashItem.objects.filter(pk=other_item.pk).exists()
    forbidden_delete = client.post(
        reverse("stash:item_delete", args=[other_item.pk]),
        {},
        HTTP_HX_REQUEST="true",
    )
    assert forbidden_delete.status_code == 404


@pytest.mark.django_db
def test_category_create_rejects_duplicates_and_updates_dashboard(
    client: Client,
) -> None:
    """Category names are unique per user and success refreshes the dashboard."""
    user = create_user("owner@example.com")
    Category.objects.create(owner=user, name="Django")
    client.force_login(user)

    invalid = client.post(
        reverse("stash:category_create"),
        {"name": "Django"},
        HTTP_HX_REQUEST="true",
    )
    assert invalid.status_code == 200
    assert b"already have a category" in invalid.content
    assert Category.objects.filter(owner=user).count() == 1

    valid = client.post(
        reverse("stash:category_create"),
        {"name": "SQL"},
        HTTP_HX_REQUEST="true",
    )
    assert valid.status_code == 200
    assert b"SQL" in valid.content
    assert valid["HX-Retarget"] == "#my_stash"


@pytest.mark.django_db
def test_category_edit_updates_dynamic_filter_slug(client: Client) -> None:
    """Renaming a category preserves its id and changes its generated slug."""
    user = create_user("owner@example.com")
    category = Category.objects.create(owner=user, name="Old name")
    old_filter = category.filter_value
    client.force_login(user)

    response = client.post(
        reverse("stash:category_update", args=[category.pk]),
        {"name": "New name"},
        HTTP_HX_REQUEST="true",
    )

    category.refresh_from_db()
    assert response.status_code == 200
    assert category.filter_value == f"{category.pk}-new-name"
    assert old_filter != category.filter_value


@pytest.mark.django_db
def test_category_delete_can_preserve_or_delete_its_items(client: Client) -> None:
    """Category deletion preserves items by default and can optionally remove them."""
    user = create_user("owner@example.com")
    category = Category.objects.create(owner=user, name="Commands")
    second_category = Category.objects.create(owner=user, name="Shell")
    keep_item = StashItem.objects.create(owner=user, title="Keep", content="keep")
    keep_item.categories.add(category, second_category)
    client.force_login(user)

    response = client.post(
        reverse("stash:category_delete", args=[category.pk]),
        {"delete_items": ""},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert not Category.objects.filter(pk=category.pk).exists()
    assert StashItem.objects.filter(pk=keep_item.pk).exists()
    assert list(keep_item.categories.all()) == [second_category]
    assert b"items remain" in response.content

    delete_category = Category.objects.create(owner=user, name="Temporary")
    delete_item = StashItem.objects.create(owner=user, title="Remove", content="remove")
    delete_item.categories.add(delete_category)
    response = client.post(
        reverse("stash:category_delete", args=[delete_category.pk]),
        {"delete_items": "on"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert not Category.objects.filter(pk=delete_category.pk).exists()
    assert not StashItem.objects.filter(pk=delete_item.pk).exists()
