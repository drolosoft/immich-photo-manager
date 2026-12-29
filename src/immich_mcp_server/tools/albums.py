"""Albums: list, read (with assets and people), create, update, delete, share with a user,
add and remove assets.

Every `@mcp.tool()` here registers on the shared FastMCP app from `..app` when this
module is imported; `server.py` imports all tool modules and re-exports the functions.
"""

import json

import httpx
from mcp.server.mcpserver import Context

from ..app import mcp, _client
from ._common import ADDS_ONLY, CHANGES_OR_REMOVES, READ_ONLY, _album_assets, _api_error

# The roles Immich lets an album be shared with; the owner is never assigned here.
ALBUM_ROLES = ("editor", "viewer")

@mcp.tool(title="List albums", annotations=READ_ONLY)
async def list_albums(
    ctx: Context,
    shared: bool | None = None,
    name_contains: str = "",
    page: int = 1,
    size: int = 0,
    compact: bool = False,
) -> str:
    """List albums in the library with summary info. Use this to discover existing
    albums before creating new ones or to find an album ID. On a library with
    thousands of albums, filter with name_contains or page with size instead of
    listing everything: the full list can be too large for the context. Read-only.

    Args:
        shared: true = only shared albums, false = only non-shared, omit = all albums.
        name_contains: Only albums whose name contains this text (case-insensitive). Omit for all.
        page: Page number, starting from 1 (default 1). Only used when size is given.
        size: Albums per page (1-500). Omit or 0 = every album in one response (the default).
        compact: true = only id, albumName and assetCount per album (smaller response).

    Returns: JSON with total count (after the filter), the albums array (each with id, name,
    description, assetCount, shared status), and page/size/pages when paging.
    """
    result = await _client(ctx).list_albums(shared=shared)

    # The Immich endpoint returns the whole list and has no filter or paging of
    # its own (GET /albums only takes `shared` and `assetId`), so both are done
    # here. Immich's order is kept so that the default output does not change.
    needle = name_contains.strip().casefold()
    if needle:
        result = [album for album in result if needle in album.get("albumName", "").casefold()]
    total = len(result)

    paging: dict = {}
    if size > 0:
        size = min(size, 500)
        page = max(page, 1)
        pages = max(1, -(-total // size))
        result = result[(page - 1) * size : page * size]
        paging = {"page": page, "size": size, "pages": pages}

    albums = [_album_summary(album, compact) for album in result]
    return json.dumps({"total": total, **paging, "albums": albums}, default=str)


def _album_summary(album: dict, compact: bool) -> dict:
    """The fields of one album that list_albums sends to the model.

    The compact form is for clients that only need to pick an album by name;
    the full form is what the tool has always returned.
    """
    summary = {
        "id": album["id"],
        "albumName": album.get("albumName", ""),
        "assetCount": album.get("assetCount", 0),
    }
    if compact:
        return summary

    summary.update(
        {
            "description": album.get("description", ""),
            "shared": album.get("shared", False),
            "hasSharedLink": album.get("hasSharedLink", False),
            "createdAt": album.get("createdAt", ""),
        }
    )
    return summary


@mcp.tool(title="Get album", annotations=READ_ONLY)
async def get_album(ctx: Context, album_id: str) -> str:
    """Get full details for a specific album including all its asset IDs. Use this to
    inspect album contents or retrieve asset IDs for further operations (thumbnails,
    metadata, rotation). For listing all albums, use list_albums instead. Read-only.

    Args:
        album_id: The album's UUID (from list_albums or create_album).

    Returns: JSON with album metadata (albumThumbnailAssetId is the asset shown as the
    cover), a flat list of all asset_ids, and an assets array (id, filename, type, date,
    recognized people) so "who appears in this album / who repeats" can be answered
    without further calls.
    """
    client = _client(ctx)
    result = await client.get_album(album_id)
    assets = await _album_assets(client, album_id)
    return json.dumps(
        {
            "id": result["id"],
            "albumName": result.get("albumName", ""),
            "description": result.get("description", ""),
            "assetCount": result.get("assetCount", 0),
            "albumThumbnailAssetId": result.get("albumThumbnailAssetId"),
            "shared": result.get("shared", False),
            "hasSharedLink": result.get("hasSharedLink", False),
            "createdAt": result.get("createdAt", ""),
            "updatedAt": result.get("updatedAt", ""),
            "asset_ids": [asset["id"] for asset in assets],
            "assets": [
                {
                    "id": asset["id"],
                    "originalFileName": asset.get("originalFileName", ""),
                    "type": asset.get("type", ""),
                    "fileCreatedAt": asset.get("fileCreatedAt", ""),
                    "people": [
                        {"id": person.get("id"), "name": person.get("name") or ""}
                        for person in (asset.get("people") or [])
                    ],
                }
                for asset in assets
            ],
        },
        default=str,
    )


@mcp.tool(title="Create album", annotations=ADDS_ONLY)
async def create_album(
    ctx: Context, name: str, description: str = "", asset_ids: list[str] | None = None
) -> str:
    """Create a new album, optionally pre-populated with assets. Use this to organize
    photos into collections. Side effect: creates a new album in Immich.

    Args:
        name: Album display name (e.g. 'Roma, Italia', 'Birthday 2024').
        description: Optional album description text.
        asset_ids: Optional list of asset UUIDs to add immediately on creation.

    Returns: JSON with the new album's id, name, and asset count.
    """
    result = await _client(ctx).create_album(
        name=name, description=description, asset_ids=asset_ids
    )
    return json.dumps(
        {
            "id": result["id"],
            "albumName": result.get("albumName", ""),
            "assetCount": result.get("assetCount", 0),
        },
        default=str,
    )


@mcp.tool(title="Update album", annotations=CHANGES_OR_REMOVES)
async def update_album(
    ctx: Context,
    album_id: str,
    name: str = "",
    description: str = "",
    cover_asset_id: str = "",
) -> str:
    """Update an album's name, description or cover. Use this to rename or
    re-describe an existing album, or to choose the photo that represents it.
    Side effect: modifies album metadata in Immich.

    Args:
        album_id: The album's UUID.
        name: New album name. Leave empty to keep current name.
        description: New description. Leave empty to keep current description.
        cover_asset_id: UUID of the asset to show as the album's cover. It must
            be one of the album's own assets. Leave empty to keep current cover.

    Returns: JSON with the updated album object.
    """
    if not (name or description or cover_asset_id):
        return json.dumps({
            "error": "No fields to update. Provide name, description or cover_asset_id."
        })

    # Immich answers 400 when the cover is not an asset of this album; its own
    # message says so, which is what the caller needs to pick another one.
    try:
        result = await _client(ctx).update_album(
            album_id=album_id,
            name=name or None,
            description=description if description else None,
            cover_asset_id=cover_asset_id or None,
        )
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)

    return json.dumps(result, default=str)


@mcp.tool(title="Delete album", annotations=CHANGES_OR_REMOVES)
async def delete_album(ctx: Context, album_id: str) -> str:
    """Delete an album container. The photos inside are NOT deleted — they remain in
    the library. Use this to remove unwanted album groupings. Side effect: permanently
    deletes the album (cannot be undone).

    Args:
        album_id: The album's UUID to delete.

    Returns: JSON with success, the deleted album's id and album_id.
    """
    await _client(ctx).delete_album(album_id)
    # `deleted` carries the subject and `success` the boolean, the one shape every
    # delete tool answers with; album_id stays for callers that already read it.
    return json.dumps({"success": True, "deleted": album_id, "album_id": album_id})


@mcp.tool(title="Share album", annotations=ADDS_ONLY)
async def share_album(
    ctx: Context, album_id: str, user_id: str, role: str = "editor"
) -> str:
    """Share one album with another user on the same server. Use this for a common
    album; create_partner shares the whole library and create_shared_link makes a
    public URL instead. Find the id with list_users. The album's owner and its
    editors can share it. A user who already has the album keeps their role.
    Side effect: the user sees the album, and an editor can add photos.

    Args:
        album_id: The album's UUID.
        user_id: The user to share with.
        role: 'editor' (sees the album and adds photos, the default) or 'viewer' (only sees it).

    Returns: JSON with album_id, user_id and the role the user has now.
    """
    if role not in ALBUM_ROLES:
        return json.dumps({"error": f"role must be one of: {', '.join(ALBUM_ROLES)}."})

    # For a user who already has the album Immich 2.x answers 400 and 3.x or newer
    # answers 200 without changing the role, so the role is read from the answer.
    try:
        album = await _client(ctx).share_album(album_id, user_id, role=role)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)

    roles = {entry["user"]["id"]: entry["role"] for entry in album.get("albumUsers", [])}
    return json.dumps({"album_id": album_id, "user_id": user_id, "role": roles.get(user_id)})


@mcp.tool(title="Add assets to album", annotations=ADDS_ONLY)
async def add_assets_to_album(ctx: Context, album_id: str, asset_ids: list[str]) -> str:
    """Add existing assets to an album. Use this to curate albums from search results
    or other asset lists. Assets can belong to multiple albums simultaneously.
    Side effect: modifies album membership.

    Args:
        album_id: Target album UUID.
        asset_ids: List of asset UUIDs to add to the album.

    Returns: JSON with album_id, count added, and per-asset success/error details.
    """
    result = await _client(ctx).add_assets_to_album(album_id, asset_ids)
    return json.dumps({"album_id": album_id, "added": len(asset_ids), "result": result}, default=str)


@mcp.tool(title="Remove assets from album", annotations=CHANGES_OR_REMOVES)
async def remove_assets_from_album(ctx: Context, album_id: str, asset_ids: list[str]) -> str:
    """Remove assets from an album without deleting them. The photos remain in the
    library and other albums. Use this to un-curate mistakenly added assets.
    Side effect: modifies album membership.

    Args:
        album_id: Album UUID to remove assets from.
        asset_ids: List of asset UUIDs to remove from this album.

    Returns: JSON with album_id, count removed, and per-asset result details.
    """
    result = await _client(ctx).remove_assets_from_album(album_id, asset_ids)
    return json.dumps({"album_id": album_id, "removed": len(asset_ids), "result": result}, default=str)
