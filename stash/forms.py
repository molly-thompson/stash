"""Forms for creating, filtering, and deleting Stash data."""

from typing import Any, cast

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import QuerySet
from django.forms import ModelMultipleChoiceField

from accounts.models import User
from stash.models import Category, StashItem


class StashItemForm(forms.ModelForm):  # type: ignore[type-arg]
    """Create or update an item using only the current user's categories."""

    class Meta:
        """Declare editable item fields."""

        model = StashItem
        fields = ["title", "content", "categories"]
        widgets = {
            "content": forms.Textarea(attrs={"rows": 8}),
            "categories": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args: Any, user: User, **kwargs: Any) -> None:
        """Restrict category choices to categories owned by the user."""
        super().__init__(*args, **kwargs)
        self.fields["title"].widget.attrs["class"] = "form-control"
        self.fields["content"].widget.attrs["class"] = "form-control"
        category_field = self.fields["categories"]
        if isinstance(category_field, ModelMultipleChoiceField):
            category_field.queryset = Category.objects.filter(owner=user)


class CategoryForm(forms.ModelForm):  # type: ignore[type-arg]
    """Create or update a category for the current user."""

    class Meta:
        """Declare editable category fields."""

        model = Category
        fields = ["name"]

    def __init__(
        self,
        *args: Any,
        user: User,
        **kwargs: Any,
    ) -> None:
        """Remember the owner for duplicate-name validation."""
        super().__init__(*args, **kwargs)
        self.user: User = user
        self.fields["name"].widget.attrs["class"] = "form-control"

    def clean_name(self) -> str:
        """Reject duplicate category names for this user."""
        name = cast(str, self.cleaned_data["name"]).strip()
        duplicates: QuerySet[Category] = Category.objects.filter(
            owner=self.user,
            name=name,
        )
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise ValidationError("You already have a category with this name.")
        return name

    def save(self, commit: bool = True) -> Category:
        """Persist the category with its owner."""
        category = cast(Category, super().save(commit=False))
        category.owner = self.user
        if commit:
            category.save()
            self.save_m2m()
        return category


class DeleteStashItemForm(forms.Form):
    """Confirm deletion of one item."""

    pass


class DeleteCategoryForm(forms.Form):
    """Choose whether deleting a category also deletes its items."""

    delete_items = forms.BooleanField(
        required=False,
        label="Also delete all items in this category",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )


class StashSearchForm(forms.Form):
    """Search and filter the current user's items."""

    q = forms.CharField(
        required=False,
        label="Search your stash",
        widget=forms.SearchInput(
            attrs={
                "placeholder": "Search titles and content",
                "autocomplete": "off",
            }
        ),
    )
    category = forms.CharField(required=False, label="Category")

    def __init__(self, *args: Any, user: User, **kwargs: Any) -> None:
        """Use dynamic category slugs while keeping category ids authoritative."""
        super().__init__(*args, **kwargs)
        self.fields["q"].widget.attrs["class"] = "form-control"
        category_field = self.fields["category"]
        category_field.widget = forms.Select()
        category_field.widget.attrs["class"] = "form-select"
        category_field.widget.choices = [("", "All categories")] + [
            (category.filter_value, category.name)
            for category in Category.objects.filter(owner=user)
        ]
        self.user: User = user

    def clean_category(self) -> str:
        """Validate the category id while accepting an outdated display slug."""
        value = cast(str, self.cleaned_data["category"])
        if not value:
            return ""
        category_id, separator, _slug = value.partition("-")
        if not separator or not category_id.isdecimal():
            raise ValidationError("Choose a valid category.")
        if not Category.objects.filter(owner=self.user, pk=category_id).exists():
            raise ValidationError("Choose a valid category.")
        return value
