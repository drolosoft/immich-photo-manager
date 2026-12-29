"""list_folders: Immich's distinct original folder paths, and the 403 a key
without folder.read gets. add_folders_to_album: folders to album membership,
reported as counts."""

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


def _mock_folders(contents):
    """Answer GET /view/folder from {path: [(id, originalPath)]}; other paths are empty."""
    def answer(request):
        found = contents.get(request.url.params["path"], [])
        return Response(200, json=[{"id": id_, "originalPath": path} for id_, path in found])
    return respx.get(f"{BASE}/api/view/folder").mock(side_effect=answer)


@pytest.mark.asyncio
@respx.mock
async def test_add_folders_reports_counts_and_sends_each_asset_once(fake_ctx, client):
    odd = "/library/Tom & Ann's #1 100% + Málaga!\uf022"
    lookups = _mock_folders({
        odd: [("a", f"{odd}/1.jpg"), ("b", f"{odd}/2.jpg")],
        f"{odd}/": [("a", f"{odd}/1.jpg"), ("b", f"{odd}/2.jpg")],
        "/library/x": [("c", "/library/x/3.jpg"), ("d", "/library/x/4.jpg")],
    })
    add = respx.put(f"{BASE}/api/albums/alb/assets").mock(return_value=Response(200, json=[
        {"id": "a", "success": True},
        {"id": "b", "success": False, "error": "duplicate"},
        {"id": "c", "success": False, "error": "no_permission"},
        {"id": "d", "success": True},
    ]))
    result = json.loads(await server.add_folders_to_album(
        fake_ctx(client), "alb", [odd, f"{odd}/", "/library/x", "/library/typo"]))
    assert lookups.calls[0].request.url.params["path"] == odd
    assert json.loads(add.calls.last.request.content) == {"ids": ["a", "b", "c", "d"]}
    assert result == {
        "album_id": "alb",
        "folders": [
            {"path": odd, "assets": 2},
            {"path": f"{odd}/", "assets": 2},
            {"path": "/library/x", "assets": 2},
            {"path": "/library/typo", "assets": 0},
        ],
        "found": 4,
        "added": 2,
        "already_in_album": 1,
        "failed": 1,
        "failure_reasons": {"no_permission": 1},
    }


@pytest.mark.asyncio
@respx.mock
async def test_add_folders_ignores_other_folders_older_immich_returns(fake_ctx, client):
    _mock_folders({"/lib/trip_1": [
        ("yes", "/lib/trip_1/1.jpg"),
        ("wildcard", "/lib/tripX1/1.jpg"),
        ("suffix", "/backup/lib/trip_1/1.jpg"),
    ]})
    add = respx.put(f"{BASE}/api/albums/alb/assets").mock(
        return_value=Response(200, json=[{"id": "yes", "success": True}]))
    result = json.loads(await server.add_folders_to_album(fake_ctx(client), "alb", ["/lib/trip_1"]))
    assert json.loads(add.calls.last.request.content) == {"ids": ["yes"]}
    assert result["folders"] == [{"path": "/lib/trip_1", "assets": 1}]


@pytest.mark.asyncio
@respx.mock
async def test_add_folders_leaves_the_album_alone_when_a_lookup_fails(fake_ctx, client):
    respx.get(f"{BASE}/api/view/folder").mock(side_effect=[
        Response(200, json=[{"id": "a", "originalPath": "/lib/one/1.jpg"}]),
        Response(500, text="boom"),
    ])
    add = respx.put(f"{BASE}/api/albums/alb/assets")
    result = json.loads(await server.add_folders_to_album(fake_ctx(client), "alb", ["/lib/one", "/lib/two"]))
    assert result["error"] == "Immich API error: 500"
    assert not add.called


@pytest.mark.asyncio
@respx.mock
async def test_add_folders_with_nothing_found_skips_the_album_call(fake_ctx, client):
    _mock_folders({})
    add = respx.put(f"{BASE}/api/albums/alb/assets")
    result = json.loads(await server.add_folders_to_album(fake_ctx(client), "alb", ["/typo"]))
    assert result["folders"] == [{"path": "/typo", "assets": 0}]
    assert (result["found"], result["added"], result["failed"]) == (0, 0, 0)
    assert not add.called


@pytest.mark.asyncio
@respx.mock
async def test_add_folders_reports_a_rejected_album_add(fake_ctx, client):
    _mock_folders({"/lib/one": [("a", "/lib/one/1.jpg")]})
    respx.put(f"{BASE}/api/albums/alb/assets").mock(return_value=Response(
        403, json={"message": "Missing required permission: albumAsset.create"}))
    result = json.loads(await server.add_folders_to_album(fake_ctx(client), "alb", ["/lib/one"]))
    assert result["error"] == "Immich API error: 403"
    assert "albumAsset.create" in result["detail"]
