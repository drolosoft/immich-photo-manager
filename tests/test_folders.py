"""list_folders: Immich's distinct original folder paths, and the 403 a key
without folder.read gets."""

import json

import pytest
import respx
from httpx import Response

from immich_mcp_server import server
from immich_mcp_server.immich_client import ImmichClient

BASE = "https://immich.test"


@pytest.fixture
def client():
    return ImmichClient(base_url=BASE, api_key="k")


@pytest.mark.asyncio
@respx.mock
async def test_list_folders_returns_every_path_with_a_total(fake_ctx, client):
    paths = ["/library/2024/Lisbon", "/library/2024/Málaga"]
    respx.get(f"{BASE}/api/view/folder/unique-paths").mock(
        return_value=Response(200, json=paths))
    result = json.loads(await server.list_folders(fake_ctx(client)))
    assert result == {"total": 2, "folders": paths}


@pytest.mark.asyncio
@respx.mock
async def test_list_folders_names_the_permission_a_scoped_key_lacks(fake_ctx, client):
    respx.get(f"{BASE}/api/view/folder/unique-paths").mock(
        return_value=Response(403, json={"message": "Missing required permission: folder.read"}))
    result = json.loads(await server.list_folders(fake_ctx(client)))
    assert result["error"] == "Immich API error: 403"
    assert "folder.read" in result["detail"]
