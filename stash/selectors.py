"""Owner-scoped query and dashboard composition helpers."""

from collections.abc import Mapping
from typing import Any

from django.core.paginator import Page, Paginator
from django.db.models import Q, QuerySet
from django.http import QueryDict

from accounts.models import User
from stash.forms import StashSearchForm
from stash.models import Category, StashItem

ITEMS_PER_PAGE = 20


def get_stash_items(
    user: User,
    query: str = "",
    category_id: int | None = None,
) -> QuerySet[StashItem]:
    """Return the user's items matching the optional query and category."""
    items = StashItem.objects.filter(owner=user).prefetch_related("categories")
    if query:
        items = items.filter(Q(title__icontains=query) | Q(content__icontains=query))
    if category_id is not None:
        items = items.filter(categories__owner=user, categories__pk=category_id)
    return items.distinct()


def get_dashboard_context(
    user: User,
    params: QueryDict | Mapping[str, str],
) -> dict[str, Any]:
    """Build Stash-owned context for the Accounts dashboard shell."""
    search_form = StashSearchForm(params, user=user)
    category_id: int | None = None
    query = ""
    selected_category: Category | None = None
    if search_form.is_valid():
        query = search_form.cleaned_data["q"]
        category_value = search_form.cleaned_data["category"]
        if category_value:
            category_id = int(category_value.split("-", maxsplit=1)[0])
            selected_category = Category.objects.get(owner=user, pk=category_id)

    item_id = params.get("item", "")
    detail_item = (
        StashItem.objects.filter(owner=user)
        .prefetch_related("categories")
        .filter(pk=item_id)
        .first()
        if item_id.isdecimal()
        else None
    )
    items = get_stash_items(user, query, category_id)
    paginator = Paginator(items, ITEMS_PER_PAGE)
    page = paginator.get_page(params.get("page", "1"))

    return {
        "categories": Category.objects.filter(owner=user),
        "detail_item": detail_item,
        "items_page": page,
        "search_form": search_form,
        "selected_category": selected_category,
        "search_query": query,
    }


def get_items_page(
    user: User,
    query: str = "",
    category_id: int | None = None,
    page_number: str | int = 1,
) -> Page[StashItem]:
    """Return one paginated page of the user's filtered items."""
    return Paginator(
        get_stash_items(user, query, category_id),
        ITEMS_PER_PAGE,
    ).get_page(page_number)
