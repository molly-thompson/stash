"""Tests for HTMX-aware Django message rendering."""

from typing import Any, cast

import pytest
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.urls import reverse
from django_htmx.middleware import HtmxDetails

from accounts.models import User
from core.middleware import HtmxMessageMiddleware


def test_htmx_message_only_204_becomes_oob_html() -> None:
    """A message-only 204 response becomes an OOB message response for HTMX."""
    request = cast(
        Any,
        RequestFactory().post("/", HTTP_HX_REQUEST="true"),
    )
    request.htmx = HtmxDetails(request)
    request.user = AnonymousUser()
    request.session = {}
    request._messages = FallbackStorage(request)
    messages.error(request, "The requested category is unavailable.")
    middleware = HtmxMessageMiddleware(lambda _: HttpResponse(status=204))

    response = middleware(request)

    assert response.status_code == 200
    assert "text/html" in response["Content-Type"]
    assert b"The requested category is unavailable." in response.content
    assert b'data-hx-swap-oob="beforeend"' in response.content


@pytest.mark.django_db
def test_htmx_fragment_appends_django_message(client: Client) -> None:
    """Pending messages are appended to ordinary HTMX HTML fragments."""
    user = User.objects.create_user(
        username="owner",
        email="owner@example.com",
        password="a-strong-test-password",
    )
    client.force_login(user)
    response = client.post(
        reverse("stash:item_create"),
        {"title": "An item", "content": "Saved"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert b'id="my_stash"' in response.content
    assert b"Item added to your stash." in response.content
    assert b'data-hx-swap-oob="beforeend"' in response.content
