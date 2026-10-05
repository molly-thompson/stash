"""Fragment views for the authenticated Stash dashboard."""

from typing import Any, cast

from django.contrib import messages
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views import View

from accounts.models import User
from stash.forms import (
    CategoryForm,
    DeleteCategoryForm,
    DeleteStashItemForm,
    StashItemForm,
    StashSearchForm,
)
from stash.models import Category, StashItem
from stash.selectors import get_dashboard_context, get_items_page


class StashFragmentView(View):
    """Base class for authenticated views that return HTML fragments only."""

    @property
    def stash_user(self) -> User:
        """Return the authenticated user for the current request."""
        return cast(User, self.request.user)


class StashListView(StashFragmentView):
    """Return the filtered item-list fragment."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Render a search/filter/page result without a full document."""
        form = StashSearchForm(request.GET, user=self.stash_user)
        query = ""
        category_id: int | None = None
        if form.is_valid():
            query = form.cleaned_data["q"]
            category_value = form.cleaned_data["category"]
            if category_value:
                category_id = int(category_value.split("-", maxsplit=1)[0])
        else:
            messages.error(request, "That category filter is no longer available.")

        page = get_items_page(
            self.stash_user,
            query=query,
            category_id=category_id,
            page_number=request.GET.get("page", "1"),
        )
        if request.headers.get("HX-Target") == "my_stash":
            response = render(
                request,
                "stash/partials/stash_area.html",
                get_dashboard_context(self.stash_user, request.GET),
            )
        else:
            response = render(
                request,
                "stash/partials/stash_items.html",
                {
                    "items_page": page,
                    "search_query": query,
                    "selected_category_value": form["category"].value() or "",
                },
            )
        response["HX-Push-Url"] = dashboard_url(
            query=query,
            category=form["category"].value() or "",
            page=page.number,
        )
        return response


class StashItemDetailView(StashFragmentView):
    """Return one owner-scoped item as a dashboard detail fragment."""

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Render a bookmarkable detail fragment, never a document."""
        item = get_object_or_404(
            StashItem.objects.filter(owner=self.stash_user).prefetch_related(
                "categories"
            ),
            pk=pk,
        )
        response = render(
            request,
            "stash/partials/stash_detail_fragment.html",
            {"detail_item": item},
        )
        response["HX-Push-Url"] = dashboard_url(item=item.pk)
        return response


class ItemMutationView(StashFragmentView):
    """Shared item-form and successful update response behavior."""

    form_class: type[StashItemForm] = StashItemForm

    def get_form(self, *args: Any, **kwargs: Any) -> StashItemForm:
        """Build the item form with categories limited to this user."""
        return self.form_class(*args, user=self.stash_user, **kwargs)

    def render_form(
        self,
        request: HttpRequest,
        form: StashItemForm,
        title: str,
    ) -> HttpResponse:
        """Render the modal body containing an item form."""
        return render(
            request,
            "stash/partials/item_form_modal.html",
            {
                "form": form,
                "modal_title": title,
                "object": getattr(self, "item", None),
            },
        )

    def render_stash(self, request: HttpRequest) -> HttpResponse:
        """Return the refreshed dashboard fragment after a mutation."""
        return render_stash_response(request, self.stash_user)


class CreateStashItemView(ItemMutationView):
    """Create an item from a dashboard modal."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Return the create-item modal body."""
        return self.render_form(request, self.get_form(), "Save something")

    def post(self, request: HttpRequest) -> HttpResponse:
        """Validate and create an item owned by the current user."""
        form = self.get_form(request.POST)
        if not form.is_valid():
            return self.render_form(request, form, "Save something")
        item = form.save(commit=False)
        item.owner = self.stash_user
        item.save()
        form.save_m2m()
        messages.success(request, "Item added to your stash.")
        return self.render_stash(request)


class UpdateStashItemView(ItemMutationView):
    """Edit an owner-scoped item from a dashboard modal."""

    def get_item(self, pk: int) -> StashItem:
        """Return the item only if it belongs to this user."""
        return get_object_or_404(StashItem, owner=self.stash_user, pk=pk)

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Return the edit-item modal body."""
        self.item = self.get_item(pk)
        return self.render_form(
            request,
            self.get_form(instance=self.item),
            "Edit item",
        )

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Validate and update an owner-scoped item."""
        self.item = self.get_item(pk)
        form = self.get_form(request.POST, instance=self.item)
        if not form.is_valid():
            return self.render_form(request, form, "Edit item")
        form.save()
        messages.success(request, "Your item was updated.")
        return self.render_stash(request)


class DeleteStashItemView(StashFragmentView):
    """Confirm and delete one owner-scoped item."""

    def get_item(self, pk: int) -> StashItem:
        """Return the item only if it belongs to this user."""
        return get_object_or_404(StashItem, owner=self.stash_user, pk=pk)

    def render_form(
        self,
        request: HttpRequest,
        item: StashItem,
        form: DeleteStashItemForm,
    ) -> HttpResponse:
        """Render the delete-item confirmation modal body."""
        return render(
            request,
            "stash/partials/delete_item_modal.html",
            {"item": item, "form": form},
        )

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Return a delete confirmation form without deleting the item."""
        return self.render_form(request, self.get_item(pk), DeleteStashItemForm())

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Delete the item only after a valid confirmation submission."""
        item = self.get_item(pk)
        form = DeleteStashItemForm(request.POST)
        if not form.is_valid():
            return self.render_form(request, item, form)
        item.delete()
        messages.success(request, "Item removed from your stash.")
        return render_stash_response(request, self.stash_user)


class CategoryMutationView(StashFragmentView):
    """Shared category-form and successful update response behavior."""

    def get_form(self, *args: Any, **kwargs: Any) -> CategoryForm:
        """Build a category form bound to the current user."""
        return CategoryForm(*args, user=self.stash_user, **kwargs)

    def render_form(
        self,
        request: HttpRequest,
        form: CategoryForm,
        title: str,
        category: Category | None = None,
    ) -> HttpResponse:
        """Render the modal body containing a category form."""
        return render(
            request,
            "stash/partials/category_form_modal.html",
            {"form": form, "modal_title": title, "category": category},
        )

    def render_stash(self, request: HttpRequest) -> HttpResponse:
        """Return the refreshed dashboard fragment after a category mutation."""
        return render_stash_response(request, self.stash_user)


class CreateCategoryView(CategoryMutationView):
    """Create a category from a dashboard modal."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Return the create-category modal body."""
        return self.render_form(request, self.get_form(), "New category")

    def post(self, request: HttpRequest) -> HttpResponse:
        """Validate and create a category owned by the current user."""
        form = self.get_form(request.POST)
        if not form.is_valid():
            return self.render_form(request, form, "New category")
        form.save()
        messages.success(request, "Category created.")
        return self.render_stash(request)


class UpdateCategoryView(CategoryMutationView):
    """Edit an owner-scoped category from a dashboard modal."""

    def get_category(self, pk: int) -> Category:
        """Return the category only if it belongs to this user."""
        return get_object_or_404(Category, owner=self.stash_user, pk=pk)

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Return the edit-category modal body."""
        category = self.get_category(pk)
        return self.render_form(
            request,
            self.get_form(instance=category),
            "Edit category",
            category,
        )

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Validate and update an owner-scoped category."""
        category = self.get_category(pk)
        form = self.get_form(request.POST, instance=category)
        if not form.is_valid():
            return self.render_form(request, form, "Edit category", category)
        form.save()
        messages.success(request, "Category updated.")
        return self.render_stash(request)


class DeleteCategoryView(StashFragmentView):
    """Confirm category deletion and optionally delete associated items."""

    def get_category(self, pk: int) -> Category:
        """Return the category only if it belongs to this user."""
        return get_object_or_404(Category, owner=self.stash_user, pk=pk)

    def render_form(
        self,
        request: HttpRequest,
        category: Category,
        form: DeleteCategoryForm,
    ) -> HttpResponse:
        """Render the delete-category modal body."""
        return render(
            request,
            "stash/partials/delete_category_modal.html",
            {
                "category": category,
                "form": form,
                "item_count": StashItem.objects.filter(
                    owner=self.stash_user,
                    categories=category,
                ).count(),
            },
        )

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Return a category deletion form without changing data."""
        category = self.get_category(pk)
        return self.render_form(request, category, DeleteCategoryForm())

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Delete a category and optionally all items currently in it."""
        category = self.get_category(pk)
        form = DeleteCategoryForm(request.POST)
        if not form.is_valid():
            return self.render_form(request, category, form)
        with transaction.atomic():
            if form.cleaned_data["delete_items"]:
                item_ids = StashItem.objects.filter(
                    owner=self.stash_user,
                    categories=category,
                ).values_list("pk", flat=True)
                StashItem.objects.filter(
                    owner=self.stash_user,
                    pk__in=item_ids,
                ).delete()
            category.delete()
        messages.success(
            request,
            "Category and its items deleted."
            if form.cleaned_data["delete_items"]
            else "Category deleted. Its items remain in your stash.",
        )
        return render_stash_response(request, self.stash_user)


def dashboard_url(
    query: str = "",
    category: str = "",
    page: int = 1,
    item: int | None = None,
) -> str:
    """Build a readable dashboard URL for browser history and bookmarks."""
    params: dict[str, str | int] = {}
    if item is not None:
        params["item"] = item
    else:
        if query:
            params["q"] = query
        if category:
            params["category"] = category
        if page > 1:
            params["page"] = page
    suffix = urlencode(params)
    return f"{reverse('accounts:dashboard')}{'?' + suffix if suffix else ''}"


def render_stash_response(request: HttpRequest, user: User) -> HttpResponse:
    """Render the replaced dashboard component after a successful mutation."""
    response = render(
        request,
        "stash/partials/stash_area.html",
        get_dashboard_context(user, {}),
    )
    response["HX-Retarget"] = "#my_stash"
    response["HX-Reswap"] = "outerHTML"
    response["HX-Trigger"] = "stashModalClose"
    return response
