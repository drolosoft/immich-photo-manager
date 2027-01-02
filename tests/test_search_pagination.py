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
    ("tool", "endpoint", "kwargs", "filters"),
    [
        (server.search_metadata, "metadata", {"city": "Rome"}, {"city": "Rome"}),
        (server.search_smart, "smart", {"query": "beach"}, {"query": "beach"}),
        (server.list_assets, "metadata", {"is_favorite": True}, {"isFavorite": True}),
    ],
    ids=["metadata", "smart", "list"],
)
async def test_asset_page_follows_next_cursor(fake_ctx, tool, endpoint, kwargs, filters):
    token = "opaque+token/with=padding"
    route = respx.post(f"{BASE}/api/search/{endpoint}").mock(side_effect=[
        Response(200, json={"assets": {"items": [{"id": "a1"}], "count": 1, "nextCursor": token}}),
        Response(200, json={"assets": {"items": [{"id": "a2"}], "count": 1, "nextCursor": None}}),
    ])
    ctx = fake_ctx(ImmichClient(base_url=BASE, api_key="k"))

    first = json.loads(await tool(ctx, size=1, **kwargs))
    second = json.loads(await tool(ctx, size=1, page=2, next_cursor=first["next_cursor"], **kwargs))

    assert json.loads(route.calls[0].request.content) == {"page": 1, "size": 1, **filters}
    assert json.loads(route.calls[1].request.content) == {"cursor": token, "size": 1, **filters}
    assert second == {"page": 2, "page_count": 1, "assets": [{"id": "a2"}]}


@pytest.mark.asyncio
async def test_asset_page_tools_publish_optional_next_cursor():
    tools = {tool.name: tool for tool in await server.mcp.list_tools()}
    for name in ("search_metadata", "search_smart", "list_assets"):
        schema = tools[name].input_schema
        assert schema["properties"]["next_cursor"]["type"] == "string", name
        assert "next_cursor" not in schema.get("required", []), name
