"""share_album: one album for another user on the same server, as editor or viewer."""

import json

import pytest
import respx
from httpx import Response

from immich_mcp_server import server
from immich_mcp_server.immich_client import ImmichClient

BASE = "https://immich.test"


@pytest.mark.asyncio
@respx.mock
async def test_share_album_puts_the_user_with_the_role():
    route = respx.put(f"{BASE}/api/albums/alb1/users").mock(
        return_value=Response(200, json={"id": "alb1", "albumUsers": []}))
    await ImmichClient(base_url=BASE, api_key="k").share_album("alb1", "u2", role="viewer")
    assert json.loads(route.calls[0].request.content) == {
        "albumUsers": [{"userId": "u2", "role": "viewer"}]}


class StubAlbumClient:
    def __init__(self):
        self.shared = None

    async def share_album(self, album_id, user_id, role):
        self.shared = (album_id, user_id, role)
        # As Immich 3.x and newer: u3 already is a viewer and stays one.
        return {"id": album_id, "albumUsers": [
            {"user": {"id": "u2"}, "role": role}, {"user": {"id": "u3"}, "role": "viewer"}]}


@pytest.mark.asyncio
async def test_share_album_tool_makes_the_user_an_editor_by_default(fake_ctx):
    stub = StubAlbumClient()
    raw = await server.share_album(fake_ctx(stub), album_id="alb1", user_id="u2")
    assert stub.shared == ("alb1", "u2", "editor")
    assert json.loads(raw) == {"album_id": "alb1", "user_id": "u2", "role": "editor"}


@pytest.mark.asyncio
async def test_share_album_tool_reports_the_role_an_existing_member_keeps(fake_ctx):
    raw = await server.share_album(fake_ctx(StubAlbumClient()), album_id="alb1", user_id="u3")
    assert json.loads(raw)["role"] == "viewer"


@pytest.mark.asyncio
async def test_share_album_tool_refuses_an_unknown_role_without_a_call(fake_ctx):
    stub = StubAlbumClient()
    raw = await server.share_album(fake_ctx(stub), album_id="alb1", user_id="u2", role="owner")
    assert "editor, viewer" in json.loads(raw)["error"]
    assert stub.shared is None
