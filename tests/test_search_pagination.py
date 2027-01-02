"""Search page formatting and cursor pagination across the three asset search tools."""

import json

import pytest
import respx
from httpx import Response

from immich_mcp_server import server
from immich_mcp_server.immich_client import ImmichClient
from immich_mcp_server.tools._common import _format_asset_page

BASE = "https://immich.test"


@pytest.mark.parametrize(
    ("items", "fields", "expected"),
    [
        pytest.param(
            [{"id": "a1"}],
            {"count": 1, "nextCursor": "opaque-token", "nextPage": "3"},
            {"page_count": 1, "next_cursor": "opaque-token", "next_page": "3"},
            id="v4-with-both-pagination-fields",
        ),
        pytest.param(
            [{"id": "a1"}], {"count": 2}, {"page_count": 2}, id="uses-server-count",
        ),
        pytest.param(
            [], {"count": 0, "nextCursor": None, "nextPage": None}, {"page_count": 0},
            id="v4-empty",
        ),
        pytest.param(
            [{"id": "a1"}], {"nextCursor": "opaque-token"},
            {"page_count": 1, "next_cursor": "opaque-token"}, id="missing-count",
        ),
        pytest.param(
            [{"id": "a1"}], {"total": 98, "count": 1, "nextPage": "3"},
            {"total": 98, "next_page": "3"}, id="legacy-with-next-page",
        ),
        pytest.param([], {"total": 0, "count": 0}, {"total": 0}, id="legacy-explicit-zero"),
    ],
)
def test_format_asset_page(items, fields, expected):
    result = _format_asset_page({"assets": {"items": items, **fields}}, page=2)
    assert json.loads(result) == {"page": 2, "assets": items, **expected}


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(
    ("tool", "endpoint", "query", "kwargs", "flat", "nested"),
    [
        (
            server.search_metadata, "metadata", {},
            {"city": "Rome", "state": "Lazio", "country": "Italy", "make": "Canon",
             "model": "EOS R5", "is_favorite": False, "asset_type": "IMAGE",
             "taken_after": "2020-01-01", "taken_before": "2021-01-01", "ocr": "ticket",
             "person_ids": ["p1", "p2"], "tag_ids": ["t1"], "album_ids": ["b1"]},
            {"city": "Rome", "state": "Lazio", "country": "Italy", "make": "Canon",
             "model": "EOS R5", "isFavorite": False, "type": "IMAGE",
             "takenAfter": "2020-01-01T00:00:00.000Z", "takenBefore": "2021-01-01T00:00:00.000Z",
             "ocr": "ticket", "personIds": ["p1", "p2"], "tagIds": ["t1"], "albumIds": ["b1"]},
            {"city": {"eq": "Rome"}, "state": {"eq": "Lazio"}, "country": {"eq": "Italy"},
             "make": {"eq": "Canon"}, "model": {"eq": "EOS R5"}, "isFavorite": {"eq": False},
             "type": {"eq": "IMAGE"}, "takenAt": {"gte": "2020-01-01T00:00:00.000Z",
                                                    "lte": "2021-01-01T00:00:00.000Z"},
             "ocr": {"matches": "ticket"}, "personIds": {"all": ["p1", "p2"]},
             "tagIds": {"all": ["t1"]}, "albumIds": {"all": ["b1"]}},
        ),
        (
            server.search_smart, "smart", {"query": "beach"},
            {"city": "Rome", "taken_before": "2021-01-01", "tag_ids": ["t1"]},
            {"city": "Rome", "takenBefore": "2021-01-01T00:00:00.000Z", "tagIds": ["t1"]},
            {"city": {"eq": "Rome"}, "takenAt": {"lte": "2021-01-01T00:00:00.000Z"},
             "tagIds": {"all": ["t1"]}},
        ),
        (
            server.list_assets, "metadata", {},
            {"is_favorite": False, "is_archived": True, "is_trashed": True, "asset_type": "VIDEO"},
            {"isFavorite": False, "visibility": "archive", "type": "VIDEO", "withDeleted": True,
             "trashedAfter": "1970-01-01T00:00:00.000Z"},
            {"isFavorite": {"eq": False}, "visibility": {"eq": "archive"}, "type": {"eq": "VIDEO"},
             "trashedAt": {"gte": "1970-01-01T00:00:00.000Z"}},
        ),
    ],
    ids=["metadata", "smart", "list"],
)
@pytest.mark.parametrize("filtered", [True, False], ids=["combined-filters", "unfiltered"])
async def test_asset_page_follows_next_cursor(fake_ctx, tool, endpoint, query, kwargs, flat, nested, filtered):
    token = "opaque+token/with=padding"
    route = respx.post(f"{BASE}/api/search/{endpoint}").mock(side_effect=[
        Response(200, json={"assets": {"items": [{"id": "a1"}], "total": 98, "nextPage": "3"}}),
        Response(200, json={"assets": {"items": [{"id": "a1"}], "count": 1, "nextCursor": token}}),
        Response(200, json={"assets": {"items": [{"id": "a2"}], "count": 1, "nextCursor": None}}),
    ])
    ctx = fake_ctx(ImmichClient(base_url=BASE, api_key="k"))

    args = {**query, **(kwargs if filtered else {})}
    legacy = json.loads(await tool(ctx, size=1, page=2, **args))
    first = json.loads(await tool(ctx, size=1, **args))
    second = json.loads(await tool(ctx, size=1, page=2, next_cursor=first["next_cursor"], **args))

    flat_body = {"size": 1, **query, **(flat if filtered else {})}
    cursor_body = {"cursor": token, "size": 1, **query}
    if filtered:
        cursor_body["filter"] = nested
    assert [json.loads(call.request.content) for call in route.calls] == [
        {"page": 2, **flat_body}, {"page": 1, **flat_body}, cursor_body,
    ]
    assert legacy == {"page": 2, "total": 98, "next_page": "3", "assets": [{"id": "a1"}]}
    assert second == {"page": 2, "page_count": 1, "assets": [{"id": "a2"}]}


@pytest.mark.asyncio
async def test_asset_page_tools_publish_optional_next_cursor():
    tools = {tool.name: tool for tool in await server.mcp.list_tools()}
    for name in ("search_metadata", "search_smart", "list_assets"):
        schema = tools[name].input_schema
        assert schema["properties"]["next_cursor"]["type"] == "string", name
        assert "next_cursor" not in schema.get("required", []), name
