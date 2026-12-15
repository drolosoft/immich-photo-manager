"""Tags: list, read, create, update (name and color), delete, tag and untag assets.

Every `@mcp.tool()` here registers on the shared FastMCP app from `..app` when this
module is imported; `server.py` imports all tool modules and re-exports the functions.
"""

import json

import httpx
from mcp.server.mcpserver import Context

from ..app import mcp, _client
from ._common import (
    ADDS_ONLY,
    CHANGES_OR_REMOVES,
    READ_ONLY,
    TAG_RENAME_SINCE,
    _api_error,
    _server_version,
)

# What update_tag answers below TAG_RENAME_SINCE. The old tag is taken off the
# photos before it is deleted because a tag deleted while photos still carry
# it comes back: its name stays written in them and the next metadata read
# creates the tag again (2.7.5, 3.1.0 and 3.2.4). The steps need a pause
# between them for the same reason; ten seconds each were enough on 3.2.4,
# and with no pause the old tag returned on one of two photos.
RENAME_NEEDS_NEWER_IMMICH = (
    "This Immich server cannot rename a tag: that needs Immich 3.3 or newer. "
    "Nothing was changed. To rename here: create_tag with the new name and "
    "tag_assets the same assets. Wait ten seconds, untag_assets the old tag "
    "from them, wait ten seconds more and delete_tag the old tag.")

# Immich reads an empty `name` as "no rename" and answers 200 with the tag
# unchanged, which would look like a rename that worked.
EMPTY_NAME = "The new name cannot be empty. Nothing was changed."

# Immich refuses the slash with a 400 of its own, but the check for a name
# already in use runs first and would compare the whole path, so a nested
# tag with that path got the wrong answer.
SLASH_IN_NAME = (
    "A tag name cannot contain '/'. update_tag renames the last part of a "
    "nested tag and keeps its parents. Nothing was changed.")


def _renamed_value(current_value: str, new_name: str) -> str:
    """The full path a tag would have after a rename.

    Immich keeps a nested tag as `parent/child` in `value` and only the last
    part in `name`. A rename changes that last part and keeps the parents.
    """
    parents, separator, _ = current_value.rpartition("/")
    return parents + separator + new_name


async def _tag_in_the_way(client, tag_id: str, new_name: str) -> dict | None:
    """The other tag that already has the name a rename asks for, or None.

    Immich answers that rename with a bare 500 "Failed to update tag" (3.4.2),
    which tells the caller nothing, so the tool checks the list first. A tag
    id Immich does not list returns None: the update itself will then say so.
    """
    tags = await client.list_tags()

    current_value = None
    for tag in tags:
        if tag.get("id") == tag_id:
            current_value = tag.get("value") or tag.get("name") or ""
    if current_value is None:
        return None

    wanted_value = _renamed_value(current_value, new_name)
    for tag in tags:
        if tag.get("id") != tag_id and tag.get("value") == wanted_value:
            return tag
    return None


async def _why_not_rename(client, tag_id: str, new_name: str) -> str | None:
    """The reason a rename cannot go ahead, as the tool's error text, or None.

    The checks run from the cheapest to the one that needs two requests, and
    the first that fails ends the call before anything is sent to Immich.
    """
    if not new_name.strip():
        return EMPTY_NAME

    if "/" in new_name:
        return SLASH_IN_NAME

    # A server older than 3.2 drops `name` from the request: alone it answers
    # 500, and next to a color it changes the color and keeps the old name.
    # 3.2 takes the name and loses it again (see TAG_RENAME_SINCE). Asking for
    # the version first is the only way to refuse the whole call.
    if await _server_version(client) < TAG_RENAME_SINCE:
        return RENAME_NEEDS_NEWER_IMMICH

    other_tag = await _tag_in_the_way(client, tag_id, new_name)
    if other_tag is None:
        return None

    return (
        f"Another tag is already named '{other_tag.get('value')}' "
        f"(id {other_tag.get('id')}), and Immich does not allow two. "
        "Nothing was changed. To merge both, put that tag on this "
        "tag's assets with tag_assets, then delete_tag this one.")


@mcp.tool(title="List tags", annotations=READ_ONLY)
async def list_tags(ctx: Context) -> str:
    """List all tags in the library. Use this to discover existing tags before creating
    new ones or to find a tag ID for tagging operations. Read-only.

    Returns: JSON with total count and tags array (each with id, name, color).
    """
    try:
        result = await _client(ctx).list_tags()
        return json.dumps({"total": len(result), "tags": result}, default=str)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)


@mcp.tool(title="Get tag", annotations=READ_ONLY)
async def get_tag(ctx: Context, tag_id: str) -> str:
    """Get details for a specific tag. Use this to inspect a tag's properties. Read-only.

    Args:
        tag_id: The tag's UUID (from list_tags).

    Returns: JSON with tag id, name, color, and usage count.
    """
    try:
        result = await _client(ctx).get_tag(tag_id)
        return json.dumps(result, default=str)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)


@mcp.tool(title="Create tag", annotations=ADDS_ONLY)
async def create_tag(ctx: Context, name: str, color: str = "") -> str:
    """Create a new tag for categorizing assets. Use list_tags first to avoid duplicates.
    Side effect: creates a new tag in Immich.

    Args:
        name: Tag display name (e.g. 'Vacation', 'Family', 'Work'). Must be unique.
        color: Optional hex color for the tag (e.g. '#FF5733').

    Returns: JSON with the new tag's id, name, and color.
    """
    try:
        result = await _client(ctx).create_tag(name, color=color or None)
        return json.dumps(result, default=str)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)


@mcp.tool(title="Update tag", annotations=CHANGES_OR_REMOVES)
async def update_tag(ctx: Context, tag_id: str, name: str | None = None, color: str | None = None) -> str:
    """Rename a tag or change its color. The assets keep the tag.
    Side effect: the change applies to every asset that carries this tag.

    Renaming needs Immich 3.3 or newer. On an older server the tool changes
    nothing and answers with the workaround: create_tag with the new name,
    tag_assets, then untag_assets the old tag and delete_tag it, with a pause
    of ten seconds before each of the last two.

    Do not rename a tag right after tagging assets with it. Immich writes a
    new tag into the photos a moment later, and a rename made before that is
    undone on some of them: they get the old name back as a new tag. Rename
    first and tag afterwards, or wait a few seconds (longer when the server is
    busy with other jobs).

    Args:
        tag_id: The tag's UUID.
        name: New name for the tag, without '/' (Immich 3.3 or newer). Omit to keep current.
        color: New hex color (e.g. '#FF5733'). Omit to keep current.

    Returns: JSON with the updated tag object.
    """
    fields: dict = {}
    if name is not None:
        fields["name"] = name
    if color is not None:
        fields["color"] = color
    if not fields:
        return json.dumps({"error": "No fields to update. Provide name or color."})

    client = _client(ctx)
    try:
        if name is not None:
            refusal = await _why_not_rename(client, tag_id, name)
            if refusal is not None:
                return json.dumps({"error": refusal})

        result = await client.update_tag(tag_id, **fields)
        return json.dumps(result, default=str)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)


@mcp.tool(title="Delete tag", annotations=CHANGES_OR_REMOVES)
async def delete_tag(ctx: Context, tag_id: str) -> str:
    """Delete a tag and remove it from all assets. The assets themselves are unaffected.
    Side effect: permanently deletes the tag (cannot be undone).

    Before Immich 3.3, a tag deleted while assets still carry it can come back:
    its name stays written in the photos and Immich creates the tag again the
    next time it reads their metadata. There, untag_assets first and delete
    the tag a few seconds later.

    Args:
        tag_id: The tag's UUID to delete.

    Returns: JSON with success, the deleted tag's id and tag_id.
    """
    try:
        await _client(ctx).delete_tag(tag_id)
        # `deleted` carries the subject and `success` the boolean, the one shape
        # every delete tool answers with; tag_id stays for callers that read it.
        return json.dumps({"success": True, "deleted": tag_id, "tag_id": tag_id})
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)


@mcp.tool(title="Tag assets", annotations=ADDS_ONLY)
async def tag_assets(ctx: Context, tag_id: str, asset_ids: list[str]) -> str:
    """Apply a tag to multiple assets at once. Use this to bulk-categorize photos
    (e.g. tag all vacation photos). Side effect: adds tag association to assets.

    Args:
        tag_id: The tag UUID to apply (from list_tags or create_tag).
        asset_ids: List of asset UUIDs to tag. Must not be empty.

    Returns: JSON with tag_id, count tagged, and per-asset results.
    """
    if not asset_ids:
        return json.dumps({"error": "asset_ids cannot be empty."})
    try:
        result = await _client(ctx).tag_assets(tag_id, asset_ids)
        return json.dumps({"tag_id": tag_id, "tagged": len(asset_ids), "result": result}, default=str)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)


@mcp.tool(title="Untag assets", annotations=CHANGES_OR_REMOVES)
async def untag_assets(ctx: Context, tag_id: str, asset_ids: list[str]) -> str:
    """Remove a tag from multiple assets. The tag itself remains; only the association is
    removed. Side effect: removes tag-to-asset links.

    Do not untag assets right after tagging them. Immich writes a new tag
    into the photos a moment later, and a tag removed before that comes back on
    some of them. Wait a few seconds between tag_assets and untag_assets
    (longer when the server is busy with other jobs).

    Args:
        tag_id: The tag UUID to remove from assets.
        asset_ids: List of asset UUIDs to untag. Must not be empty.

    Returns: JSON with tag_id, count untagged, and per-asset results.
    """
    if not asset_ids:
        return json.dumps({"error": "asset_ids cannot be empty."})
    try:
        result = await _client(ctx).untag_assets(tag_id, asset_ids)
        return json.dumps({"tag_id": tag_id, "untagged": len(asset_ids), "result": result}, default=str)
    except httpx.HTTPStatusError as exc:
        return _api_error(exc)
