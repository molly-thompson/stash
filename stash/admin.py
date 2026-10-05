"""Admin configuration for the stash app."""

from django.contrib import admin

from .models import Category, StashItem

admin.site.register(Category, StashItem)
