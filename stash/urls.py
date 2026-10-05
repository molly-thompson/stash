"""URL configuration for dashboard Stash fragments."""

from django.urls import path

from stash.views import (
    CreateCategoryView,
    CreateStashItemView,
    DeleteCategoryView,
    DeleteStashItemView,
    StashItemDetailView,
    StashListView,
    UpdateCategoryView,
    UpdateStashItemView,
)

app_name = "stash"

urlpatterns = [
    path("items/", StashListView.as_view(), name="list"),
    path("items/create/", CreateStashItemView.as_view(), name="item_create"),
    path(
        "items/<int:pk>/",
        StashItemDetailView.as_view(),
        name="item_detail",
    ),
    path(
        "items/<int:pk>/edit/",
        UpdateStashItemView.as_view(),
        name="item_update",
    ),
    path(
        "items/<int:pk>/delete/",
        DeleteStashItemView.as_view(),
        name="item_delete",
    ),
    path(
        "categories/create/",
        CreateCategoryView.as_view(),
        name="category_create",
    ),
    path(
        "categories/<int:pk>/edit/",
        UpdateCategoryView.as_view(),
        name="category_update",
    ),
    path(
        "categories/<int:pk>/delete/",
        DeleteCategoryView.as_view(),
        name="category_delete",
    ),
]
