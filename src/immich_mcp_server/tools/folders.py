"""Folders: the distinct original folder paths of the library.

Every `@mcp.tool()` here registers on the shared FastMCP app from `..app` when this
module is imported; `server.py` imports all tool modules and re-exports the functions.
"""

import json

import httpx
from mcp.server.mcpserver import Context

from ..app import mcp, _client
from ._common import READ_ONLY, _api_error


@mcp.tool(title="List folders", annotations=READ_ONLY)
async def list_folders(ctx: Context) -> str:
    """Every distinct original folder path in the library, in one call. Use this to
    see how the files are organized on disk instead of paging through list_assets
    and reading each originalPath. Covers folders that directly hold at least one of
    the user's own timeline assets: folders with only archived, hidden, locked or
    trashed assets, and partners' folders, are left out. A scoped API key needs the
    folder.read permission (Immich 2.5 or newer; older versions need a key with all
    permissions). Read-only.

    Returns: JSON with total and a folders array of path strings.
    """
    try:
        result = await _client(ctx).list_folders()
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)

    return json.dumps({"total": len(result), "folders": result})
