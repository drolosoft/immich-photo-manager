"""Folders: the distinct original folder paths of the library, and albums filled from them.

Every `@mcp.tool()` here registers on the shared FastMCP app from `..app` when this
module is imported; `server.py` imports all tool modules and re-exports the functions.
"""

import json
from collections import Counter

import httpx
from mcp.server.mcpserver import Context

from ..app import mcp, _client
from ._common import ADDS_ONLY, READ_ONLY, _api_error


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


@mcp.tool(title="Add folders to album", annotations=ADDS_ONLY)
async def add_folders_to_album(ctx: Context, album_id: str, folders: list[str]) -> str:
    """Add every asset in the given original folders to an existing album, without
    listing asset ids. Use this to turn folders from list_folders into an album. Only
    assets directly in each folder are added: pass every subfolder explicitly. Covers
    the user's own timeline assets, so archived, hidden, locked and trashed ones are
    left out. All folders are read before anything is added, and running it again is
    safe. A scoped API key needs folder.read and albumAsset.create
    (Immich older than 2.5 needs a key with all permissions).
    Side effect: modifies album membership.

    Args:
        album_id: Target album UUID.
        folders: Folder paths exactly as list_folders returns them.

    Returns: JSON with album_id, folders (path and asset count each; 0 means nothing
    was found there, so check the path), found, added, already_in_album, failed and
    failure_reasons (count per reason).
    """
    client = _client(ctx)
    counts: dict[str, int] = {}
    asset_ids: dict[str, None] = {}
    try:
        for folder in dict.fromkeys(folders):
            assets = await client.get_folder_assets(folder)
            counts[folder] = len(assets)
            asset_ids.update(dict.fromkeys(asset["id"] for asset in assets))
        results = await client.add_assets_to_album(album_id, list(asset_ids)) if asset_ids else []
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)

    errors = Counter(item.get("error") or "unknown" for item in results if not item["success"])
    already_in_album = errors.pop("duplicate", 0)
    return json.dumps({
        "album_id": album_id,
        "folders": [{"path": path, "assets": count} for path, count in counts.items()],
        "found": len(asset_ids),
        "added": sum(item["success"] for item in results),
        "already_in_album": already_in_album,
        "failed": sum(errors.values()),
        "failure_reasons": errors,
    })
