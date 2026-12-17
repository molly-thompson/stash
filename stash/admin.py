"""Admin configuration for the stash app."""

from django.contrib import admin

from .models import Category, StashItem


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name"]


@admin.register(StashItem)
class StashItemAdmin(admin.ModelAdmin):
    list_display = ["title"]
