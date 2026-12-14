"""Helpers shared by several tool modules: album contents across Immich versions,
base64 thumbnail entries to MCP image blocks, the JSON shape of an Immich API error."""

import base64
import json

import httpx
from mcp.server.mcpserver import Image
from mcp.types import ToolAnnotations


# What each tool tells the client about itself. Clients read these hints to
# decide which calls to run freely and which to confirm with the user, and the
# Claude directory asks every tool to carry them. The MCP specification counts
# a call as destructive when it overwrites or removes something; a call that
# only adds (a new album, a tag on an asset, a file that did not exist) is not.
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False)
ADDS_ONLY = ToolAnnotations(read_only_hint=False, destructive_hint=False)
CHANGES_OR_REMOVES = ToolAnnotations(read_only_hint=False, destructive_hint=True)


def _api_error(exc: httpx.HTTPStatusError) -> str:
    """The JSON a tool returns when Immich answers with an HTTP error status.

    The status code tells the model what happened (404 unknown id, 403 a key
    without that permission); the first 200 characters of the body carry
    Immich's own message without flooding the context.
    """
    return json.dumps({
        "error": f"Immich API error: {exc.response.status_code}",
        "detail": exc.response.text[:200],
    })


# TagUpdateDto carries `name` from Immich 3.2.0; before that it only had `color`.
TAG_RENAME_SINCE = (3, 2)

# Seen on Immich 3.4.2 and not on 3.1.0: the server writes a new tag into the
# photo some seconds after tag_assets and reads it back, which undoes a rename
# or an untag made in between. Nothing in between was tested, so the warning
# starts at the version that showed it.
TAGS_SETTLE_SINCE = (3, 4)


async def _server_version(client) -> tuple[int, int, int]:
    """The Immich version as (major, minor, patch), for tools whose answer
    depends on it.

    A tuple compares in version order, so a tool that needs Immich 3.2 writes
    `await _server_version(client) >= (3, 2)`. A field the server leaves out
    counts as 0, which sends the caller down the path of the older server.
    """
    version = await client.get_server_version()
    return (
        version.get("major") or 0,
        version.get("minor") or 0,
        version.get("patch") or 0,
    )


async def _album_assets(client, album_id: str) -> list[dict]:
    """Album assets across Immich versions, always via POST /search/metadata
    (albumIds, withPeople). Immich >= 3.0 no longer inlines `assets` in the album,
    and the inline list on 2.x lacks recognized people, so the search path is the
    only one that is both version-independent and complete."""
    return await client.get_album_assets(album_id)


#
# These tools return MCP image blocks (ImageContent) for clients that render
# images inline — e.g. Open WebUI, Claude Desktop. They are an alternative view
# of the same thumbnails; the get_*_thumbnail(s) tools in `thumbnails.py` remain the default
# and return base64 JSON, which the skills embed as data: URIs into HTML
# galleries (the Cowork sandbox blocks external requests). Do not change those.


def _image_format_from_mime(mime: str) -> str:
    """Map an image MIME type to an Image format label."""
    mapping = {
        "image/jpeg": "jpeg",
        "image/jpg": "jpeg",
        "image/png": "png",
        "image/webp": "webp",
        "image/gif": "gif",
        "image/heic": "heic",
        "image/heif": "heic",
        "image/avif": "avif",
        "image/tiff": "tiff",
    }
    return mapping.get((mime or "image/jpeg").split(";")[0].strip().lower(), "jpeg")


def _entry_to_image(entry: dict) -> Image:
    """Convert a thumbnail entry dict (base64 data + MIME type) to an Image."""
    data = entry.get("data", "")
    raw = base64.b64decode(data) if data else b""
    return Image(data=raw, format=_image_format_from_mime(entry.get("type", "image/jpeg")))
