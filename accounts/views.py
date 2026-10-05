"""Views for the accounts app."""

from typing import Any, cast

from django.views.generic import TemplateView

from accounts.models import User
from stash.selectors import get_dashboard_context


class DashboardView(TemplateView):
    """Account dashboard shell view."""

    template_name = "accounts/dashboard.html"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        """Add the Stash-owned dashboard component context."""
        context = super().get_context_data(**kwargs)
        context.update(
            get_dashboard_context(cast(User, self.request.user), self.request.GET)
        )
        return context
