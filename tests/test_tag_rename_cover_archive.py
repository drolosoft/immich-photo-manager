"""Tag rename, album cover and the archive: what Immich does on each version.

- update_tag: TagUpdateDto gained `name` in Immich 3.2.0. Older servers drop the
  field, so a rename there answers 500 "Failed to update tag" (2.7.5 and 3.1.0)
  and the tool must keep explaining the workaround instead of asking.
- update_album: PATCH /albums/{id} takes `albumThumbnailAssetId` on every
  version the plugin supports.
- Archive: PUT /assets and PUT /assets/{id} take `visibility` ("archive" or
  "timeline"). The search filter is `visibility` too: `isArchived` is not in
  MetadataSearchDto, Immich dropped it silently and list_assets(is_archived=true)
  answered with the photos that were NOT archived.
"""

import json

import httpx
import pytest
import respx
from httpx import Response

from immich_mcp_server import server
from immich_mcp_server.immich_client import ImmichClient

BASE = "https://immich.test"
EMPTY = {"albums": {}, "assets": {"items": [], "nextPage": None, "total": 0}}


@pytest.fixture
def client():
    return ImmichClient(base_url=BASE, api_key="k")


def _sent_body(route) -> dict:
    return json.loads(route.calls.last.request.content)


# ── update_tag: rename from Immich 3.2 ───────────────────────────────────────


class StubTagClient:
    """A tag endpoint behind a server of the given version."""

    def __init__(self, major, minor, tags=None):
        self.version = {"major": major, "minor": minor, "patch": 0}
        self.version_requests = 0
        self.updates = []
        self.tags = tags or [{"id": "t1", "name": "old", "value": "old"}]

    async def get_server_version(self):
        self.version_requests += 1
        return self.version

    async def list_tags(self):
        return self.tags

    async def update_tag(self, tag_id, **fields):
        self.updates.append(fields)
        return {"id": tag_id, "name": "old", "color": None, **fields}


@pytest.mark.asyncio
async def test_update_tag_renames_on_immich_3_2(fake_ctx):
    stub = StubTagClient(3, 2)
    raw = await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays")
    assert stub.updates == [{"name": "Holidays"}]
    assert json.loads(raw)["name"] == "Holidays"


@pytest.mark.asyncio
async def test_update_tag_renames_and_recolors_in_one_call(fake_ctx):
    stub = StubTagClient(3, 4)
    await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays", color="#00ff00")
    assert stub.updates == [{"name": "Holidays", "color": "#00ff00"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("major, minor", [(2, 7), (3, 0), (3, 1)])
async def test_update_tag_explains_the_workaround_before_immich_3_2(fake_ctx, major, minor):
    stub = StubTagClient(major, minor)
    raw = await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays")
    error = json.loads(raw)["error"]
    assert "3.2" in error
    assert "create_tag" in error
    assert stub.updates == []


@pytest.mark.asyncio
async def test_update_tag_refused_rename_does_not_change_the_color_either(fake_ctx):
    stub = StubTagClient(3, 1)
    await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays", color="#00ff00")
    assert stub.updates == []


@pytest.mark.asyncio
async def test_update_tag_color_alone_does_not_ask_for_the_version(fake_ctx):
    stub = StubTagClient(2, 7)
    await server.update_tag(fake_ctx(stub), tag_id="t1", color="#00ff00")
    assert stub.updates == [{"color": "#00ff00"}]
    assert stub.version_requests == 0


# Immich 3.4.2 answers a rename to a name another tag has with a bare
# 500 "Failed to update tag". The tool looks first and says what is in the way.


@pytest.mark.asyncio
async def test_update_tag_refuses_a_name_another_tag_already_has(fake_ctx):
    tags = [
        {"id": "t1", "name": "old", "value": "old"},
        {"id": "t2", "name": "Holidays", "value": "Holidays"},
    ]
    stub = StubTagClient(3, 4, tags)
    raw = await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays")
    error = json.loads(raw)["error"]
    assert "already" in error
    assert "t2" in error
    assert stub.updates == []


@pytest.mark.asyncio
async def test_update_tag_compares_names_inside_the_same_parent(fake_ctx):
    tags = [
        {"id": "t1", "name": "old", "value": "trips/old"},
        {"id": "t2", "name": "Holidays", "value": "Holidays"},
    ]
    stub = StubTagClient(3, 4, tags)
    await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays")
    assert stub.updates == [{"name": "Holidays"}]


@pytest.mark.asyncio
async def test_update_tag_refuses_the_name_of_a_sibling_tag(fake_ctx):
    tags = [
        {"id": "t1", "name": "old", "value": "trips/old"},
        {"id": "t2", "name": "Holidays", "value": "trips/Holidays"},
    ]
    stub = StubTagClient(3, 4, tags)
    raw = await server.update_tag(fake_ctx(stub), tag_id="t1", name="Holidays")
    assert "t2" in json.loads(raw)["error"]
    assert stub.updates == []


@pytest.mark.asyncio
async def test_update_tag_accepts_the_name_the_tag_already_has(fake_ctx):
    stub = StubTagClient(3, 4)
    await server.update_tag(fake_ctx(stub), tag_id="t1", name="old", color="#00ff00")
    assert stub.updates == [{"name": "old", "color": "#00ff00"}]


class StubCapabilitiesClient:
    def __init__(self, major, minor):
        self.version = {"major": major, "minor": minor, "patch": 0}

    async def get_server_version(self):
        return self.version

    async def get_server_features(self):
        return {}


@pytest.mark.asyncio
async def test_get_capabilities_says_tags_can_be_renamed_from_immich_3_2(fake_ctx):
    raw = await server.get_capabilities(fake_ctx(StubCapabilitiesClient(3, 2)))
    tag_quirks = [quirk for quirk in json.loads(raw)["quirks"] if "tag" in quirk.lower()]
    assert len(tag_quirks) == 1
    assert "never" not in tag_quirks[0]
    assert "update_tag" in tag_quirks[0]


@pytest.mark.asyncio
@pytest.mark.parametrize("major, minor", [(2, 7), (3, 1)])
async def test_get_capabilities_says_tags_cannot_be_renamed_before_3_2(fake_ctx, major, minor):
    raw = await server.get_capabilities(fake_ctx(StubCapabilitiesClient(major, minor)))
    tag_quirks = [quirk for quirk in json.loads(raw)["quirks"] if "tag" in quirk.lower()]
    assert len(tag_quirks) == 1
    assert "3.2" in tag_quirks[0]


# ── update_album: the cover ──────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
async def test_update_album_sends_the_cover_as_album_thumbnail_asset_id(client):
    route = respx.patch(f"{BASE}/api/albums/alb1").mock(return_value=Response(200, json={}))
    await client.update_album("alb1", cover_asset_id="a7")
    assert _sent_body(route) == {"albumThumbnailAssetId": "a7"}


@pytest.mark.asyncio
@respx.mock
async def test_update_album_leaves_the_cover_alone_when_not_given(client):
    route = respx.patch(f"{BASE}/api/albums/alb1").mock(return_value=Response(200, json={}))
    await client.update_album("alb1", name="Trip")
    assert _sent_body(route) == {"albumName": "Trip"}


class StubAlbumClient:
    """Records the album update, or refuses it with the given status."""

    def __init__(self, status=None):
        self.status = status
        self.kwargs = None

    async def update_album(self, **kwargs):
        self.kwargs = kwargs
        if self.status:
            raise _http_error(self.status, "Invalid album thumbnail")
        return {"id": kwargs["album_id"], "albumThumbnailAssetId": kwargs.get("cover_asset_id")}


def _http_error(status, message):
    request = httpx.Request("PATCH", f"{BASE}/api/albums/alb1")
    response = httpx.Response(status, json={"message": message}, request=request)
    return httpx.HTTPStatusError(message, request=request, response=response)


@pytest.mark.asyncio
async def test_update_album_tool_passes_the_cover(fake_ctx):
    stub = StubAlbumClient()
    raw = await server.update_album(fake_ctx(stub), album_id="alb1", cover_asset_id="a7")
    assert stub.kwargs["cover_asset_id"] == "a7"
    assert json.loads(raw)["albumThumbnailAssetId"] == "a7"


@pytest.mark.asyncio
async def test_update_album_tool_keeps_the_cover_when_only_renaming(fake_ctx):
    stub = StubAlbumClient()
    await server.update_album(fake_ctx(stub), album_id="alb1", name="Trip")
    assert stub.kwargs["cover_asset_id"] is None


@pytest.mark.asyncio
async def test_update_album_tool_reports_a_cover_immich_refuses(fake_ctx):
    stub = StubAlbumClient(status=400)
    raw = await server.update_album(fake_ctx(stub), album_id="alb1", cover_asset_id="not-in-album")
    result = json.loads(raw)
    assert result["error"] == "Immich API error: 400"
    assert "thumbnail" in result["detail"]


@pytest.mark.asyncio
async def test_update_album_tool_refuses_a_call_that_changes_nothing(fake_ctx):
    stub = StubAlbumClient()
    raw = await server.update_album(fake_ctx(stub), album_id="alb1")
    assert "error" in json.loads(raw)
    assert stub.kwargs is None


class StubAlbumReader:
    """An album with one asset and a cover."""

    async def get_album(self, album_id):
        return {"id": album_id, "albumName": "Trip", "assetCount": 1, "albumThumbnailAssetId": "a7"}

    async def get_album_assets(self, album_id):
        return [{"id": "a7", "originalFileName": "cover.jpg", "type": "IMAGE"}]


@pytest.mark.asyncio
async def test_get_album_tells_which_asset_is_the_cover(fake_ctx):
    raw = await server.get_album(fake_ctx(StubAlbumReader()), album_id="alb1")
    assert json.loads(raw)["albumThumbnailAssetId"] == "a7"


# ── Archive: writing it ──────────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("is_archived, visibility", [(True, "archive"), (False, "timeline")])
async def test_bulk_update_sends_archive_as_visibility(client, is_archived, visibility):
    route = respx.put(f"{BASE}/api/assets").mock(return_value=Response(204))
    await client.update_assets_metadata(["a1", "a2"], is_archived=is_archived)
    assert _sent_body(route) == {"ids": ["a1", "a2"], "visibility": visibility}


class StubAssetClient:
    def __init__(self):
        self.single = None
        self.bulk = None

    async def update_asset(self, asset_id, **fields):
        self.single = fields
        return {"id": asset_id, **fields}

    async def update_assets_metadata(self, asset_ids, **kwargs):
        self.bulk = {"asset_ids": asset_ids, **kwargs}


@pytest.mark.asyncio
@pytest.mark.parametrize("is_archived, visibility", [(True, "archive"), (False, "timeline")])
async def test_update_asset_metadata_archives_one_asset(fake_ctx, is_archived, visibility):
    stub = StubAssetClient()
    await server.update_asset_metadata(fake_ctx(stub), asset_id="a1", is_archived=is_archived)
    assert stub.single == {"visibility": visibility}


@pytest.mark.asyncio
async def test_update_assets_metadata_archives_a_selection(fake_ctx):
    stub = StubAssetClient()
    raw = await server.update_assets_metadata(
        fake_ctx(stub), asset_ids=["a1", "a2"], is_archived=True)
    assert stub.bulk["is_archived"] is True
    assert json.loads(raw) == {"success": True, "updated": 2}


@pytest.mark.asyncio
async def test_update_assets_metadata_can_bring_assets_back_to_the_timeline(fake_ctx):
    stub = StubAssetClient()
    raw = await server.update_assets_metadata(fake_ctx(stub), asset_ids=["a1"], is_archived=False)
    assert stub.bulk["is_archived"] is False
    assert json.loads(raw) == {"success": True, "updated": 1}


# ── Archive: finding it ──────────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("is_archived, visibility", [(True, "archive"), (False, "timeline")])
async def test_list_assets_filters_the_archive_by_visibility(client, is_archived, visibility):
    route = respx.post(f"{BASE}/api/search/metadata").mock(return_value=Response(200, json=EMPTY))
    await client.list_assets(is_archived=is_archived)
    body = _sent_body(route)
    assert body["visibility"] == visibility
    assert "isArchived" not in body


@pytest.mark.asyncio
@respx.mock
async def test_list_assets_without_filters_sends_no_archive_filter(client):
    route = respx.post(f"{BASE}/api/search/metadata").mock(return_value=Response(200, json=EMPTY))
    await client.list_assets()
    assert _sent_body(route) == {"page": 1, "size": 100}


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("is_archived, visibility", [(True, "archive"), (False, "timeline")])
async def test_search_metadata_filters_the_archive_by_visibility(client, is_archived, visibility):
    route = respx.post(f"{BASE}/api/search/metadata").mock(return_value=Response(200, json=EMPTY))
    await client.search_metadata(is_archived=is_archived)
    body = _sent_body(route)
    assert body["visibility"] == visibility
    assert "isArchived" not in body


# ── Archive: an archived photo stays in its album ────────────────────────────
#
# Immich keeps an archived asset in its albums (assetCount and the web album
# still show it). The album-contents search disagrees between versions: 3.1.0
# returns it, 2.7.5 leaves it out unless `visibility` asks for the archive.


def _album_asset(asset_id: str, taken: str) -> dict:
    return {"id": asset_id, "fileCreatedAt": taken, "type": "IMAGE"}


def _album_page(items: list[dict]) -> Response:
    page = {"albums": {}, "assets": {"items": items, "nextPage": None, "total": len(items)}}
    return Response(200, json=page)


@pytest.mark.asyncio
@respx.mock
async def test_album_assets_include_the_archived_ones_immich_2_hides(client):
    newest = _album_asset("a3", "2026-03-03T10:00:00.000Z")
    archived = _album_asset("a2", "2026-03-02T10:00:00.000Z")
    oldest = _album_asset("a1", "2026-03-01T10:00:00.000Z")

    def immich_2_search(request):
        body = json.loads(request.content)
        if body.get("visibility") == "archive":
            return _album_page([archived])
        return _album_page([newest, oldest])

    respx.post(f"{BASE}/api/search/metadata").mock(side_effect=immich_2_search)
    assets = await client.get_album_assets("alb1")
    assert [asset["id"] for asset in assets] == ["a3", "a2", "a1"]


@pytest.mark.asyncio
@respx.mock
async def test_album_assets_do_not_repeat_what_immich_3_already_returned(client):
    newest = _album_asset("a3", "2026-03-03T10:00:00.000Z")
    archived = _album_asset("a2", "2026-03-02T10:00:00.000Z")

    def immich_3_search(request):
        body = json.loads(request.content)
        if body.get("visibility") == "archive":
            return _album_page([archived])
        return _album_page([newest, archived])

    respx.post(f"{BASE}/api/search/metadata").mock(side_effect=immich_3_search)
    assets = await client.get_album_assets("alb1")
    assert [asset["id"] for asset in assets] == ["a3", "a2"]


# ── Archive: what an unfiltered listing shows ────────────────────────────────
#
# With no archive filter, /search/metadata returns timeline and archive on
# Immich 3.1.0 and 3.4.2, and only the timeline on 2.7.5.


@pytest.mark.asyncio
async def test_get_capabilities_warns_that_immich_2_listings_skip_the_archive(fake_ctx):
    raw = await server.get_capabilities(fake_ctx(StubCapabilitiesClient(2, 7)))
    assert any("archived" in quirk for quirk in json.loads(raw)["quirks"])


@pytest.mark.asyncio
async def test_get_capabilities_has_no_archive_warning_on_immich_3(fake_ctx):
    raw = await server.get_capabilities(fake_ctx(StubCapabilitiesClient(3, 4)))
    assert not any("archived" in quirk for quirk in json.loads(raw)["quirks"])


# ── Tags need a moment to settle on Immich 3.4 ───────────────────────────────
#
# Immich 3.4.2 writes a new tag into the photo some seconds after tag_assets
# and reads it back. A rename or an untag made inside that time is undone:
# the old name, or the removed tag, is on the photo again three seconds later.
# 2.7.5 and 3.1.0 do not do it.


@pytest.mark.asyncio
async def test_get_capabilities_warns_that_fresh_tags_need_to_settle_on_3_4(fake_ctx):
    raw = await server.get_capabilities(fake_ctx(StubCapabilitiesClient(3, 4)))
    assert any("tag_assets" in quirk for quirk in json.loads(raw)["quirks"])


@pytest.mark.asyncio
@pytest.mark.parametrize("major, minor", [(2, 7), (3, 1)])
async def test_get_capabilities_has_no_settle_warning_where_tags_are_immediate(fake_ctx, major, minor):
    raw = await server.get_capabilities(fake_ctx(StubCapabilitiesClient(major, minor)))
    assert not any("tag_assets" in quirk for quirk in json.loads(raw)["quirks"])
