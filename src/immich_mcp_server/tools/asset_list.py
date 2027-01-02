"""Browse assets by status and type without a query.

Every `@mcp.tool()` here registers on the shared FastMCP app from `..app` when this
module is imported; `server.py` imports all tool modules and re-exports the functions.
"""

import httpx
from mcp.server.mcpserver import Context

from ..app import mcp, _client
from ._common import READ_ONLY, _api_error, _format_asset_page

@mcp.tool(title="List assets", annotations=READ_ONLY)
async def list_assets(
    ctx: Context,
    is_favorite: bool | None = None,
    is_archived: bool | None = None,
    is_trashed: bool | None = None,
    asset_type: str = "",
    page: int = 1,
    size: int = 50,
    next_cursor: str = "",
) -> str:
    """List assets with simple filters (no search query needed). Use this to browse
    the library by status (favorites, archived, trashed) or type. For finding specific
    content, use search_metadata (structured) or search_smart (visual AI). Read-only.

    Args:
        is_favorite: true = only favorites, false = only non-favorites, omit = all.
        is_archived: true = only archived, false = only the timeline. Omit for no
            filter: Immich 3.x then returns both, Immich 2.x leaves the archive out.
        is_trashed: true = only trashed items; false/omit = active library (Immich never mixes both).
            On Immich 2.x a trashed item that was archived shows only with is_archived=true as well.
        asset_type: 'IMAGE' or 'VIDEO'. Omit for both.
        page: Page number, starting from 1 (default 1). Not sent when next_cursor is set.
        size: Results per page (1-200, default 50).
        next_cursor: Token from the previous response. Reuse the same filters.
            Omit for page-number pagination on older Immich servers.

    Returns: JSON with the requested page number (not the cursor position) and
    assets. Includes the match total if Immich provides it; otherwise page_count
    counts only this page's assets. Pagination fields, when supplied by Immich,
    are next_cursor (opaque cursor) and next_page (legacy page number).
    """
    try:
        result = await _client(ctx).list_assets(
            is_favorite=is_favorite,
            is_archived=is_archived,
            is_trashed=is_trashed,
            asset_type=asset_type or None,
            page=page,
            size=min(size, 200),
            cursor=next_cursor or None,
        )
        return _format_asset_page(result, page)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)
