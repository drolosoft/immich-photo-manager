"""Exercise every MCP tool of immich-photo-manager (PyPI install) over real stdio MCP against a live Immich."""

import sys
import os
import json
import asyncio
import base64
import shutil
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# The tool-name manifest lives in tests/ next to this kit; a standalone lab
# copy keeps tool_manifest.py alongside the harness instead.
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_here, os.path.dirname(_here)]
from tool_manifest import TOOL_NAMES  # noqa: E402

creds = json.load(open(sys.argv[1]))
TAG = sys.argv[2]
BIN = sys.argv[3]
MEDIA = sys.argv[4]
ALB = creds["album_id"]
IDS = creds["asset_ids"]
EXTRA = creds["extra"]
VIDEO = IDS[0]
PHOTO1, PHOTO2, PHOTO3, PHOTO4 = IDS[1:5]
cache = tempfile.mkdtemp(prefix=f"immich-cache-{TAG}-")
# update_credentials also writes the update-proof copy (~/.immich-photo-manager);
# point it at a throwaway dir so a lab run never leaves lab credentials in the
# real home directory.
config_home = tempfile.mkdtemp(prefix=f"immich-config-{TAG}-")
env = {
    **os.environ,
    "IMMICH_BASE_URL": creds["base"],
    "IMMICH_API_KEY": creds["key"],
    "IMMICH_CACHE_DIR": cache,
    "IMMICH_CONFIG_HOME": config_home,
    "MCP_TRANSPORT": "stdio",
}
results = []

# The first Immich (major, minor) where a tag rename holds; the same value as
# TAG_RENAME_SINCE in the plugin, repeated here because the harness only knows
# the plugin through MCP.
RENAME_SINCE = (3, 3)

# Every tag name the harness creates. A run that stops half way leaves some of
# them behind, and the next run removes them before it starts.
HARNESS_TAG_NAMES = ("harness-tag", "harness-tag-2", "harness-keep", "harness-kept", "harness-taken")


def rec(tool, ok, note=""):
    """Record one check and print its line; the summary at the end counts these."""
    results.append({"tool": tool, "ok": bool(ok), "note": str(note)[:220]})
    print(("✅" if ok else "❌"), f"{tool:26s}", str(note)[:160], flush=True)


class LiveHarness:
    """Drives every tool over one MCP session, one method per area, recording results with `rec`.

    Two things cross area boundaries and live on the instance: the library
    statistics read first (`stats`, later counts are checked against them) and
    the id of the album the harness creates (`new_album`, reused by the album,
    tag, upload and shared-link checks). Everything else is local to its method.
    """

    def __init__(self, session):
        self.session = session

    async def call(self, tool, **kwargs):
        """Call one tool; returns (parsed JSON or text, image blocks, failed?, raw text)."""
        res = await self.session.call_tool(tool, kwargs)
        txt = "".join(content.text for content in res.content if getattr(content, "type", "") == "text")
        imgs = [content for content in res.content if getattr(content, "type", "") == "image"]
        data = None
        try:
            data = json.loads(txt) if txt else None
        except Exception:
            data = txt
        # Direct attribute access on purpose: if the SDK renames is_error this
        # must crash, not report every call as clean.
        err = bool(res.is_error) or (isinstance(data, dict) and "error" in data)
        return data, imgs, err, txt

    @staticmethod
    def tags_in(answer):
        """The tag list inside a list_tags answer, whichever of its two shapes came."""
        if isinstance(answer, list):
            return answer
        return (answer or {}).get("tags", [])

    @staticmethod
    def okj(data, failed):
        """A successful call that returned something."""
        return (not failed) and data is not None

    async def check_health(self):
        """Health."""
        data, _, failed, _ = await self.call("ping")
        rec("ping", self.okj(data, failed), data)
        data, _, failed, _ = await self.call("get_server_version")
        rec("get_server_version", self.okj(data, failed), data)
        self.version = ((data or {}).get("major") or 0, (data or {}).get("minor") or 0)
        data, _, failed, _ = await self.call("get_statistics")
        self.stats = data or {}
        rec(
            "get_statistics",
            self.okj(data, failed) and self.stats.get("photos") is not None,
            {key: value for key, value in self.stats.items() if isinstance(value, (int, float))},
        )
        data, _, failed, _ = await self.call("get_connection_info")
        rec("get_connection_info", self.okj(data, failed), data)
        data, _, failed, _ = await self.call("get_capabilities")
        expected_major = 2 if TAG == "v2" else 3
        rec(
            "get_capabilities",
            self.okj(data, failed)
            and data.get("immich_major") == expected_major
            and "ocr" in data.get("features", {})
            and len(data.get("quirks", [])) > 0,
            f"version={data.get('server_version')} ocr={data.get('features', {}).get('ocr')} quirks={len(data.get('quirks', []))}",
        )

    async def check_assets_read(self):
        """Assets read."""
        data, _, failed, _ = await self.call("get_asset_info", asset_id=PHOTO2)
        city = ((data or {}).get("exifInfo") or {}).get("city") or (data or {}).get("city")
        rec(
            "get_asset_info",
            self.okj(data, failed) and data.get("id") == PHOTO2,
            f"file={data.get('originalFileName')} city={city}",
        )
        data, _, failed, _ = await self.call("list_assets", asset_type="VIDEO")
        total = data.get("total") if isinstance(data, dict) else None
        rec("list_assets(type=VIDEO)", self.okj(data, failed) and total == 1, f"total={total}")
        data, _, failed, _ = await self.call("list_assets", page=1, size=100)
        rec(
            "list_assets(all)",
            self.okj(data, failed) and data.get("total") == self.stats.get("photos", 0) + self.stats.get("videos", 0),
            f"total={data.get('total')} (statistics say {self.stats.get('photos', 0) + self.stats.get('videos', 0)})",
        )
        data, _, failed, _ = await self.call("search_metadata", make="LabCam")
        rec(
            "search_metadata(make)",
            self.okj(data, failed) and data.get("total") == 4,
            f"total={data.get('total')} (expected 4)",
        )
        data, _, failed, _ = await self.call("search_metadata", city="Lisbon")
        rec(
            "search_metadata(city)",
            self.okj(data, failed) and data.get("total") == 2,
            f"total={data.get('total')} (expected 2)",
        )
        data, _, failed, _ = await self.call(
            "search_metadata",
            taken_after="2026-03-02T00:00:00Z",
            taken_before="2026-03-03T23:59:59Z",
        )
        rec(
            "search_metadata(dates)",
            self.okj(data, failed) and data.get("total") == 2,
            f"total={data.get('total')} (expected 2: 03-02, 03-03)",
        )
        data, _, failed, _ = await self.call("get_map_markers")
        total = len(data) if isinstance(data, list) else (data or {}).get("count", data)
        rec("get_map_markers", self.okj(data, failed), f"{total}")

    async def check_metadata_write_verify(self):
        """Metadata write + verify."""
        data, _, failed, _ = await self.call(
            "update_asset_metadata",
            asset_id=PHOTO3,
            description="Tree in Sintra",
            is_favorite=True,
            rating=4,
            latitude=38.8,
            longitude=-9.39,
            date_time_original="2026-03-03T15:00:00.000Z",
        )
        asset, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO3)
        exif = asset.get("exifInfo") or {}
        rec(
            "update_asset_metadata",
            (not failed)
            and exif.get("description") == "Tree in Sintra"
            and asset.get("isFavorite") is True
            and exif.get("rating") == 4
            and abs((exif.get("latitude") or 0) - 38.8) < 0.01
            and str(exif.get("dateTimeOriginal", "")).startswith("2026-03-03T15:00"),
            f"desc={exif.get('description')!r} fav={asset.get('isFavorite')} rating={exif.get('rating')} lat={exif.get('latitude')} dto={exif.get('dateTimeOriginal')}",
        )
        data, _, failed, _ = await self.call("list_assets", is_favorite=True)
        rec(
            "list_assets(favorite)",
            self.okj(data, failed) and data.get("total") == 1,
            f"total={data.get('total')}",
        )

    async def check_albums(self):
        """Albums."""
        data, _, failed, _ = await self.call("list_albums")
        rec(
            "list_albums",
            self.okj(data, failed)
            and any(
                asset.get("albumName") == "Lab Album"
                for asset in (data if isinstance(data, list) else data.get("albums", []))
            ),
            f"{len(data) if isinstance(data, list) else data.get('count', data.get('total'))} albums",
        )
        data, _, failed, _ = await self.call("get_album", album_id=ALB)
        rec(
            "get_album",
            self.okj(data, failed) and sorted(data.get("asset_ids", [])) == sorted(IDS),
            f"{len(data.get('asset_ids', []))} asset_ids, assetCount={data.get('assetCount')}",
        )
        data, _, failed, _ = await self.call(
            "create_album", name="Harness Album", description="tmp", asset_ids=[PHOTO1]
        )
        self.new_album = (data or {}).get("id")
        rec("create_album", self.okj(data, failed) and self.new_album, f"id={self.new_album}")
        data, _, failed, _ = await self.call(
            "update_album", album_id=self.new_album, name="Harness Album 2", description="updated"
        )
        album, _, _, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "update_album",
            (not failed)
            and album.get("albumName") == "Harness Album 2"
            and album.get("description") == "updated",
            f"name={album.get('albumName')} desc={album.get('description')}",
        )
        data, _, failed, _ = await self.call("add_assets_to_album", album_id=self.new_album, asset_ids=[PHOTO2, PHOTO3])
        album, _, _, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "add_assets_to_album",
            (not failed) and sorted(album["asset_ids"]) == sorted([PHOTO1, PHOTO2, PHOTO3]),
            f"{len(album['asset_ids'])} assets",
        )
        data, _, failed, _ = await self.call("remove_assets_from_album", album_id=self.new_album, asset_ids=[PHOTO2])
        album, _, _, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "remove_assets_from_album",
            (not failed) and sorted(album["asset_ids"]) == sorted([PHOTO1, PHOTO3]),
            f"{len(album['asset_ids'])} assets",
        )
        cover_before = album.get("albumThumbnailAssetId")
        data, _, failed, _ = await self.call("update_album", album_id=self.new_album, cover_asset_id=PHOTO3)
        album, _, _, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "update_album(cover)",
            (not failed) and cover_before != PHOTO3 and album.get("albumThumbnailAssetId") == PHOTO3,
            f"cover was photo1={cover_before == PHOTO1}, now photo3={album.get('albumThumbnailAssetId') == PHOTO3}",
        )
        # PHOTO4 is not in this album; Immich refuses it and the cover stays.
        data, _, failed, _ = await self.call("update_album", album_id=self.new_album, cover_asset_id=PHOTO4)
        album, _, _, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "update_album(cover outside album -> clear error)",
            failed and "400" in str(data) and album.get("albumThumbnailAssetId") == PHOTO3,
            str(data)[:140],
        )

    async def check_archive(self):
        """Archive: out of the timeline, still in the album, and back again."""
        listed, _, _, _ = await self.call("list_assets", page=1, size=100)
        # 0 when the listing failed: the count check below then fails as a
        # recorded check, where None would stop the run on a subtraction.
        total_before = listed.get("total", 0) if isinstance(listed, dict) else 0

        data, _, failed, _ = await self.call("update_asset_metadata", asset_id=PHOTO4, is_archived=True)
        asset, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO4)
        rec(
            "update_asset_metadata(archive)",
            (not failed) and asset.get("visibility") == "archive",
            f"visibility={asset.get('visibility')}",
        )
        data, _, failed, _ = await self.call("list_assets", is_archived=True)
        archived_ids = [item.get("id") for item in (data or {}).get("assets", [])]
        rec(
            "list_assets(archived)",
            self.okj(data, failed) and archived_ids == [PHOTO4],
            f"total={data.get('total')} is photo4={archived_ids == [PHOTO4]}",
        )
        data, _, failed, _ = await self.call("list_assets", is_archived=False, page=1, size=100)
        timeline_ids = [item.get("id") for item in (data or {}).get("assets", [])]
        rec(
            "list_assets(not archived)",
            self.okj(data, failed) and PHOTO4 not in timeline_ids and data.get("total") == total_before - 1,
            f"total={data.get('total')} (library had {total_before}) photo4 listed={PHOTO4 in timeline_ids}",
        )
        # Immich keeps an archived asset in its albums; 2.x hides it from the
        # album search, so the plugin has to look for it.
        album, _, failed, _ = await self.call("get_album", album_id=ALB)
        rec(
            "get_album(keeps archived asset)",
            (not failed) and sorted(album.get("asset_ids", [])) == sorted(IDS),
            f"{len(album.get('asset_ids', []))} asset_ids, assetCount={album.get('assetCount')}",
        )
        data, _, failed, _ = await self.call("update_assets_metadata", asset_ids=[PHOTO4], is_archived=False)
        asset, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO4)
        still_archived, _, _, _ = await self.call("list_assets", is_archived=True)
        rec(
            "update_assets_metadata(unarchive)",
            self.okj(data, failed)
            and asset.get("visibility") == "timeline"
            and still_archived.get("total") == 0,
            f"visibility={asset.get('visibility')} archived left={still_archived.get('total')}",
        )

    async def check_thumbnails_json(self):
        """Thumbnails JSON."""
        data, _, failed, _ = await self.call("get_asset_thumbnail", asset_id=PHOTO1, size="thumbnail")
        thumb_b64 = data.get("data") or data.get("thumbnail", {}).get("data") if isinstance(data, dict) else None
        rec(
            "get_asset_thumbnail",
            self.okj(data, failed) and thumb_b64 and base64.b64decode(thumb_b64)[:4] == b"RIFF",
            f"type={data.get('type')} b64={len(thumb_b64 or '')}",
        )
        data, _, failed, _ = await self.call("get_asset_thumbnail", asset_id=VIDEO, size="preview")
        thumb_b64 = data.get("data") if isinstance(data, dict) else None
        rec(
            "get_asset_thumbnail(video,preview)",
            self.okj(data, failed) and thumb_b64 and base64.b64decode(thumb_b64)[:2] == b"\xff\xd8",
            f"type={data.get('type')} b64={len(thumb_b64 or '')}",
        )
        data, _, failed, _ = await self.call(
            "get_album_thumbnails", album_id=ALB, size="thumbnail", limit=50
        )
        rec(
            "get_album_thumbnails",
            self.okj(data, failed) and data.get("fetchedCount") == 5,
            f"fetched={data.get('fetchedCount')}/{data.get('totalAssets')}",
        )
        data, _, failed, _ = await self.call(
            "get_thumbnails_batch", asset_ids=[PHOTO1, VIDEO, EXTRA["einstein.jpg"]], size="thumbnail"
        )
        rec(
            "get_thumbnails_batch",
            self.okj(data, failed)
            and data.get("fetchedCount") == 3
            and data["thumbnails"][0].get("originalFileName"),
            f"fetched={data.get('fetchedCount')} names={[tag.get('originalFileName') for tag in data.get('thumbnails', [])]}",
        )

    async def check_image_blocks(self):
        """Image blocks."""
        data, imgs, failed, _ = await self.call("get_asset_image", asset_id=PHOTO1, size="thumbnail")
        rec(
            "get_asset_image",
            (not failed) and len(imgs) == 1 and imgs[0].mime_type.startswith("image/"),
            f"{len(imgs)} image block mime={imgs[0].mime_type if imgs else None} bytes={len(base64.b64decode(imgs[0].data)) if imgs else 0}",
        )
        data, imgs, failed, _ = await self.call("get_album_images", album_id=ALB, size="preview", limit=50)
        rec(
            "get_album_images",
            (not failed) and len(imgs) == 5,
            f"{len(imgs)} image blocks mimes={sorted(set(i.mime_type for i in imgs))}",
        )
        data, imgs, failed, _ = await self.call(
            "get_images_batch", asset_ids=[PHOTO1, PHOTO2, VIDEO], size="thumbnail"
        )
        rec("get_images_batch", (not failed) and len(imgs) == 3, f"{len(imgs)} image blocks")

    async def check_video_frames(self):
        """Video frames (clip.mp4 is 3 s; frames land at 0.5/1.5/2.5 s)."""
        data, imgs, failed, _ = await self.call("get_video_frames", asset_id=VIDEO, count=3)
        rec(
            "get_video_frames",
            (not failed) and len(imgs) == 3
            and all(base64.b64decode(i.data)[:2] == b"\xff\xd8" for i in imgs),
            f"{len(imgs)} jpeg frames bytes={[len(base64.b64decode(i.data)) for i in imgs]}",
        )
        data, imgs, failed, _ = await self.call("get_video_frames", asset_id=VIDEO, count=50, size="preview")
        rec(
            "get_video_frames(cap)",
            isinstance(data, dict) and data.get("confirm_required") and data.get("frames_planned") == 50,
            f"plan={data if isinstance(data, dict) else data}",
        )
        data, _, failed, _ = await self.call("get_video_frames_json", asset_id=VIDEO, count=4)
        timestamps = [face["timestamp"] for face in data.get("frames", [])] if isinstance(data, dict) else []
        rec(
            "get_video_frames_json",
            self.okj(data, failed) and data.get("count") == 4 and 2.5 <= data.get("duration", 0) <= 3.5
            and timestamps == sorted(timestamps) and all(face["type"] == "image/jpeg" for face in data["frames"]),
            f"duration={data.get('duration') if isinstance(data, dict) else data} backend={data.get('backend') if isinstance(data, dict) else None} ts={timestamps}",
        )

    async def check_video_granularity(self):
        """Video granularity."""
        data, imgs, failed, _ = await self.call("get_video_frames", asset_id=VIDEO, count=20)
        rec("get_video_frames(gate)", isinstance(data, dict) and data.get("confirm_required") and data.get("frames_planned") == 20,
            f"plan={data if isinstance(data, dict) else data}")
        data, imgs, failed, _ = await self.call("get_video_frames", asset_id=VIDEO, count=20, confirm=True)
        rec("get_video_frames(confirm)", (not failed) and len(imgs) == 20, f"{len(imgs)} frames")
        data, imgs, failed, _ = await self.call("get_video_frames", asset_id=VIDEO, interval=1.0)
        rec("get_video_frames(interval)", (not failed) and len(imgs) == 3, f"{len(imgs)} frames at 1 s")
        data, imgs, failed, _ = await self.call("get_video_frames", asset_id=VIDEO, count=2, start=1.0, end=2.0)
        rec("get_video_frames(segment)", (not failed) and len(imgs) == 2, f"{len(imgs)} frames in 1-2 s")

    async def check_pdf_export(self):
        """PDF export."""
        data, _, failed, _ = await self.call("get_export_preview", album_id=ALB)
        rec("get_export_preview", self.okj(data, failed) and data.get("count") == 5, f"count={data.get('count') if isinstance(data, dict) else data}")
        options = data.get("options") if isinstance(data, dict) else {}
        rec("get_export_preview(options)", isinstance(options, dict) and "layout" in options and "cover" in options,
            f"{len(options or {})} export choices listed")
        out = os.path.join(cache, f"lab-{TAG}.pdf")
        data, _, failed, _ = await self.call("export_pdf", album_id=ALB, output_path=out, frames_per_video=3,
                                captions={PHOTO1: "harness caption"})
        pages = 0
        if isinstance(data, dict) and data.get("path") and os.path.exists(data["path"]):
            import subprocess
            info = subprocess.run(["pdfinfo", data["path"]], capture_output=True, text=True).stdout if shutil.which("pdfinfo") else ""
            pages = int(next((line.split()[-1] for line in info.splitlines() if line.startswith("Pages:")), data.get("pages", 0)))
        rec("export_pdf", self.okj(data, failed) and pages >= 8 and data.get("assets_included") == 5,
            f"path={data.get('path') if isinstance(data, dict) else data} pages={pages} bytes={data.get('bytes') if isinstance(data, dict) else 0}")
        data, _, failed, _ = await self.call("export_pdf", asset_ids=[PHOTO1, VIDEO], output_path=out, layout="grid", return_base64=True)
        rec("export_pdf(ids,grid,b64)", self.okj(data, failed) and data["path"].endswith("-2.pdf") and base64.b64decode(data["pdf_base64"])[:4] == b"%PDF",
            f"path={data.get('path') if isinstance(data, dict) else data}")
        data, _, failed, _ = await self.call(
            "export_pdf", asset_ids=[PHOTO1, VIDEO], output_path=out,
            layout="photobook", frames_per_video=1,
        )
        rec(
            "export_pdf(photobook)",
            self.okj(data, failed) and data.get("assets_included") == 2 and not data.get("warnings"),
            f"path={data.get('path') if isinstance(data, dict) else data} pages={data.get('pages') if isinstance(data, dict) else 0}",
        )
        data, _, failed, _ = await self.call(
            "export_pdf", asset_ids=[PHOTO1], output_path=out, image_size="original",
        )
        rec(
            "export_pdf(original)",
            self.okj(data, failed) and data.get("assets_included") == 1 and not data.get("warnings"),
            f"bytes={data.get('bytes') if isinstance(data, dict) else 0} warnings={data.get('warnings') if isinstance(data, dict) else '?'}",
        )
        data, _, failed, _ = await self.call(
            "export_pdf", asset_ids=[VIDEO], output_path=out,
            layout="photobook", frame_times={VIDEO: [1.0]},
        )
        rec(
            "export_pdf(frame_times)",
            self.okj(data, failed) and data.get("assets_included") == 1 and not data.get("warnings"),
            f"pages={data.get('pages') if isinstance(data, dict) else 0} warnings={data.get('warnings') if isinstance(data, dict) else '?'}",
        )
        data, _, failed, _ = await self.call(
            "export_pdf", asset_ids=[VIDEO], output_path=out,
            layout="photobook", frame_times={VIDEO: [0.5, 1.5, 2.5]},
            frame_captions={VIDEO: ["one", "two", "three"]},
            cover=False, index=False, places=False,
        )
        rec(
            "export_pdf(frame pages, no front matter)",
            self.okj(data, failed) and data.get("pages") == 3 and not data.get("warnings"),
            f"pages={data.get('pages') if isinstance(data, dict) else 0} (3 chosen frames, front matter off)",
        )
        data, images, failed, _ = await self.call(
            "get_video_frames", asset_id=VIDEO, interval=1.0, sheet=True,
        )
        rec(
            "get_video_frames(sheet)",
            (not failed) and len(images) == 1,
            f"{len(images)} sheet(s) for a 3 s clip at 1 fps",
        )
        data, _, failed, _ = await self.call(
            "export_pdf", asset_ids=[PHOTO1], output_path=out, language="es",
        )
        rec(
            "export_pdf(language=es)",
            self.okj(data, failed) and data.get("assets_included") == 1 and not data.get("warnings"),
            f"pages={data.get('pages') if isinstance(data, dict) else 0}",
        )

    async def check_shared_links(self):
        """Shared links."""
        data, _, failed, _ = await self.call(
            "create_shared_link",
            album_id=ALB,
            allow_download=True,
            show_metadata=True,
            description="lab share",
        )
        LINK = (data or {}).get("id")
        KEY = (data or {}).get("key")
        URL = (data or {}).get("url")
        rec("create_shared_link", self.okj(data, failed) and LINK and KEY, f"url={URL}")
        import httpx

        try:
            pub = httpx.get(
                f"{creds['base']}/api/shared-links/me", params={"key": KEY}, timeout=30
            )
            rec(
                "  shared link public GET /shared-links/me?key",
                pub.status_code == 200
                and pub.json().get("album", {}).get("albumName") == "Lab Album",
                f"HTTP {pub.status_code} album={pub.json().get('album', {}).get('albumName') if pub.status_code == 200 else pub.text[:80]}",
            )
        except Exception as exif:
            rec("  shared link public GET", False, repr(exif)[:100])
        data, _, failed, _ = await self.call("list_shared_links")
        rec(
            "list_shared_links",
            self.okj(data, failed)
            and any(
                lnk.get("id") == LINK
                for lnk in (
                    data if isinstance(data, list) else data.get("links", data.get("shared_links", []))
                )
            ),
            f"{len(data) if isinstance(data, list) else data}",
        )
        data, _, failed, _ = await self.call("get_shared_link", link_id=LINK)
        rec(
            "get_shared_link", self.okj(data, failed) and data.get("id") == LINK, f"desc={data.get('description')}"
        )
        data, _, failed, _ = await self.call(
            "update_shared_link",
            link_id=LINK,
            allow_download=False,
            description="lab share 2",
            expiry_at="2027-01-01T00:00:00.000Z",
        )
        album, _, _, _ = await self.call("get_shared_link", link_id=LINK)
        rec(
            "update_shared_link",
            (not failed)
            and album.get("allowDownload") is False
            and album.get("description") == "lab share 2"
            and str(album.get("expiresAt", "")).startswith("2027"),
            f"allowDownload={album.get('allowDownload')} desc={album.get('description')} expires={album.get('expiresAt')}",
        )
        data, _, failed, _ = await self.call("delete_shared_link", link_id=LINK)
        album, _, failed_again, _ = await self.call("get_shared_link", link_id=LINK)
        rec("delete_shared_link", (not failed) and failed_again, f"after delete: get -> error={failed_again}")

    async def check_tags(self):
        """Tags (clean leftovers from earlier runs first)."""
        tag_list, _, _, _ = await self.call("list_tags")
        for tag in self.tags_in(tag_list):
            if tag.get("name") in HARNESS_TAG_NAMES:
                await self.call("delete_tag", tag_id=tag["id"])
        self.kept_tag = None
        if self.version >= RENAME_SINCE:
            kept, _, _, _ = await self.call("create_tag", name="harness-keep")
            self.kept_tag = (kept or {}).get("id")
            await self.call("tag_assets", tag_id=self.kept_tag, asset_ids=[PHOTO2])
        data, _, failed, _ = await self.call("create_tag", name="harness-tag", color="#ff0000")
        TID = (data or {}).get("id")
        rec("create_tag", self.okj(data, failed) and TID, f"id={TID} {str(data)[:100] if not TID else ''}")
        if not TID:
            tag_list, _, _, _ = await self.call("list_tags")
            TID = next(
                (
                    tag["id"]
                    for tag in (tag_list if isinstance(tag_list, list) else tag_list.get("tags", []))
                    if tag.get("name") == "harness-tag"
                ),
                None,
            )
        data, _, failed, _ = await self.call("list_tags")
        rec(
            "list_tags",
            self.okj(data, failed)
            and any(
                tag.get("name") == "harness-tag"
                for tag in (data if isinstance(data, list) else data.get("tags", []))
            ),
            f"{len(data) if isinstance(data, list) else data.get('count')} tags",
        )
        data, _, failed, _ = await self.call("get_tag", tag_id=TID)
        rec("get_tag", self.okj(data, failed) and data.get("name") == "harness-tag", f"color={data.get('color')}")
        # A rename holds from Immich 3.3. Before that the plugin must say so
        # and leave the tag alone.
        if self.version < RENAME_SINCE:
            data, _, failed, _ = await self.call("update_tag", tag_id=TID, name="harness-tag-2")
            unchanged, _, _, _ = await self.call("get_tag", tag_id=TID)
            rec(
                "update_tag(name -> clear error)",
                failed and "3.3" in str(data) and unchanged.get("name") == "harness-tag",
                str(data)[:120],
            )
        else:
            await self.check_tag_rename_round_trip(TID)
        data, _, failed, _ = await self.call("update_tag", tag_id=TID, color="#00ff00")
        album, _, _, _ = await self.call("get_tag", tag_id=TID)
        rec(
            "update_tag(color)",
            (not failed) and str(album.get("color", "")).lower() == "#00ff00",
            f"color={album.get('color')}",
        )
        data, _, failed, _ = await self.call("tag_assets", tag_id=TID, asset_ids=[PHOTO1, PHOTO2])
        asset, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO1)
        tag_names = [tag.get("name") for tag in asset.get("tags", [])]
        rec("tag_assets", (not failed) and "harness-tag" in tag_names, f"asset tags={tag_names}")
        # Immich puts a tag back when it is removed right after tag_assets (it
        # is still writing the tag into the photo). Two seconds were enough on
        # an idle server and three were not in the middle of a run; twenty
        # were enough in every probe.
        await asyncio.sleep(20)
        data, _, failed, _ = await self.call("untag_assets", tag_id=TID, asset_ids=[PHOTO1])
        # Immich applies untagging asynchronously: the DELETE answers 200 before
        # the asset stops listing the tag. Give it up to ten seconds to converge.
        tag_names = ["harness-tag"]
        for _attempt in range(10):
            asset, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO1)
            tag_names = [tag.get("name") for tag in asset.get("tags", [])]
            if "harness-tag" not in tag_names:
                break
            await asyncio.sleep(1)
        rec("untag_assets", (not failed) and "harness-tag" not in tag_names, f"asset tags={tag_names}")
        # PHOTO2 still carries the tag. Before Immich 3.3 a tag deleted like
        # that comes back at the next metadata read, so it is taken off first.
        await self.call("untag_assets", tag_id=TID, asset_ids=[PHOTO2])
        await asyncio.sleep(5)
        data, _, failed, _ = await self.call("delete_tag", tag_id=TID)
        album, _, failed_again, _ = await self.call("get_tag", tag_id=TID)
        rec(
            "delete_tag",
            (not failed) and failed_again
            and data.get("success") is True and data.get("deleted") == TID,
            f"payload={data} after delete: error={failed_again}",
        )

    async def check_tag_rename_round_trip(self, tag_id):
        """Rename a tag no photo carries yet, there and back (Immich 3.3 or newer)."""
        data, _, failed, _ = await self.call("update_tag", tag_id=tag_id, name="harness-tag-2")
        renamed, _, _, _ = await self.call("get_tag", tag_id=tag_id)
        rec(
            "update_tag(rename)",
            (not failed)
            and renamed.get("name") == "harness-tag-2"
            and str(renamed.get("color", "")).lower() == "#ff0000",
            f"name={renamed.get('name')} color={renamed.get('color')}",
        )
        # A second tag holds the name the first one asks for. Immich alone
        # answers that with a bare 500; the plugin has to name the tag in the way.
        other, _, _, _ = await self.call("create_tag", name="harness-taken")
        other_id = (other or {}).get("id")
        data, _, failed, _ = await self.call("update_tag", tag_id=tag_id, name="harness-taken")
        unchanged, _, _, _ = await self.call("get_tag", tag_id=tag_id)
        rec(
            "update_tag(name taken -> clear error)",
            failed
            and "already" in str(data)
            and str(other_id) in str(data)
            and unchanged.get("name") == "harness-tag-2",
            str(data)[:140],
        )
        await self.call("delete_tag", tag_id=other_id)
        # Back to the first name: the checks that follow look the tag up by it.
        data, _, failed, _ = await self.call("update_tag", tag_id=tag_id, name="harness-tag")
        renamed, _, _, _ = await self.call("get_tag", tag_id=tag_id)
        rec(
            "update_tag(rename back)",
            (not failed) and renamed.get("name") == "harness-tag",
            f"name={renamed.get('name')}",
        )

    async def check_tag_rename_keeps_assets(self):
        """A photo tagged minutes ago keeps its tag through a rename.

        Runs last on purpose. Immich undoes a rename made right after
        tag_assets (it is still writing the tag into the photo and reads the
        old name back), so the photo was tagged earlier, in check_tags.

        The rename also has to survive Immich reading the photo's metadata
        again: on 3.2.4 it does not, the old tag returns to the photo. The
        plugin has no tool for that job, so the harness asks the API for it.
        """
        if self.kept_tag is None:
            return

        import httpx

        data, _, failed, _ = await self.call("update_tag", tag_id=self.kept_tag, name="harness-kept")
        httpx.post(
            f"{creds['base']}/api/assets/jobs",
            headers={"x-api-key": creds["key"]},
            json={"assetIds": [PHOTO2], "name": "refresh-metadata"},
            timeout=30,
        )
        # On 3.2.4 the old tag was back well inside this wait.
        await asyncio.sleep(25)
        asset, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO2)
        tag_names = [tag.get("name") for tag in asset.get("tags", [])]
        every_tag, _, _, _ = await self.call("list_tags")
        listed = [tag.get("name") for tag in self.tags_in(every_tag)]
        rec(
            "update_tag(rename keeps assets)",
            (not failed)
            and "harness-kept" in tag_names
            and "harness-keep" not in tag_names
            and "harness-keep" not in listed,
            f"photo tags={tag_names} old name listed={'harness-keep' in listed}",
        )
        await self.call("untag_assets", tag_id=self.kept_tag, asset_ids=[PHOTO2])
        await asyncio.sleep(5)
        await self.call("delete_tag", tag_id=self.kept_tag)

    async def check_upload_trash_lifecycle(self):
        """Upload / trash lifecycle."""
        data, _, failed, _ = await self.call(
            "upload_asset", file_path=os.path.join(MEDIA, "upload_test.jpg"), album_id=self.new_album
        )
        UPLOADED = (data or {}).get("id") or (data or {}).get("asset_id")
        rec(
            "upload_asset",
            self.okj(data, failed) and UPLOADED and (data or {}).get("status") == "created",
            f"{ {key: value for key, value in (data or {}).items() if key != 'raw'} }",
        )
        album, _, _, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "  upload landed in album",
            UPLOADED in album.get("asset_ids", []),
            f"album has {len(album.get('asset_ids', []))}",
        )
        data, _, failed, _ = await self.call("delete_assets", asset_ids=[UPLOADED])
        tag, _, _, _ = await self.call("list_assets", is_trashed=True)
        trashed = (
            [asset.get("id") for asset in tag.get("assets", tag.get("items", []))]
            if isinstance(tag, dict)
            else []
        )
        rec(
            "delete_assets(soft) + list_assets(is_trashed)",
            (not failed) and UPLOADED in trashed and tag.get("total") == 1,
            f"trashed total={tag.get('total')} contains={UPLOADED in trashed}",
        )
        data, _, failed, _ = await self.call("restore_assets", asset_ids=[UPLOADED])
        asset, _, failed_again, _ = await self.call("get_asset_info", asset_id=UPLOADED)
        rec(
            "restore_assets",
            (not failed) and (not failed_again) and not asset.get("isTrashed"),
            f"isTrashed={asset.get('isTrashed')}",
        )
        data, _, failed, _ = await self.call("delete_assets", asset_ids=[UPLOADED])
        restored, _, failed_again, _ = await self.call("restore_trash")
        asset, _, _, _ = await self.call("get_asset_info", asset_id=UPLOADED)
        rec(
            "restore_trash",
            (not failed) and (not failed_again) and not asset.get("isTrashed"),
            f"isTrashed={asset.get('isTrashed')}",
        )
        data, _, failed, _ = await self.call("delete_assets", asset_ids=[UPLOADED])
        restored, _, failed_again, _ = await self.call("empty_trash")
        await asyncio.sleep(3)
        asset, _, failed_third, _ = await self.call("get_asset_info", asset_id=UPLOADED)
        rec(
            "empty_trash",
            (not failed) and (not failed_again) and (failed_third or asset.get("isTrashed") or not asset.get("id")),
            f"asset after empty_trash: error={failed_third} isTrashed={asset.get('isTrashed') if isinstance(asset, dict) else asset}",
        )
        upload_again, _, _, _ = await self.call(
            "upload_asset", file_path=os.path.join(MEDIA, "upload_test2.jpg")
        )
        UPLOADED_AGAIN = (upload_again or {}).get("id")
        data, _, failed, _ = await self.call("delete_assets", asset_ids=[UPLOADED_AGAIN], force=True)
        await asyncio.sleep(2)
        asset, _, failed_again, _ = await self.call("get_asset_info", asset_id=UPLOADED_AGAIN)
        rec(
            "delete_assets(force)",
            (not failed) and failed_again,
            f"uploaded {str(UPLOADED_AGAIN)[:8]} then force-deleted: get -> error={failed_again}",
        )
        data, _, failed, _ = await self.call("delete_album", album_id=self.new_album)
        album, _, failed_again, _ = await self.call("get_album", album_id=self.new_album)
        rec(
            "delete_album",
            (not failed) and failed_again
            and data.get("success") is True and data.get("deleted") == self.new_album,
            f"payload={data} after delete error={failed_again}",
        )

    async def check_edits(self):
        """Edits."""
        data, _, failed, _ = await self.call("rotate_assets", angle=90, asset_ids=[PHOTO1])
        rec("rotate_assets(ids)", self.okj(data, failed) and data.get("rotated") == 1, data)
        data, _, failed, _ = await self.call("rotate_assets", angle=90, album_id=ALB)
        rec(
            "rotate_assets(album)",
            self.okj(data, failed) and data.get("rotated") == 4 and data.get("failed") == 1,
            f"rotated={data.get('rotated')} failed={data.get('failed')} (video expected to fail: Immich 'Only images can be edited')",
        )
        data, _, failed, _ = await self.call("revert_asset_edits", asset_ids=[PHOTO1])
        rec("revert_asset_edits(ids)", self.okj(data, failed), data)
        data, _, failed, _ = await self.call("revert_asset_edits", album_id=ALB)
        rec("revert_asset_edits(album)", self.okj(data, failed), data)

    async def check_ml_smart_search_people(self):
        """ML: smart search, people, duplicates."""
        data, _, failed, _ = await self.call("search_smart", query="portrait of a man with a beard", size=5)
        items = data.get("assets", data.get("results", [])) if isinstance(data, dict) else []
        top = [asset.get("originalFileName") for asset in items[:3]]
        rec(
            "search_smart",
            self.okj(data, failed) and any("lincoln" in (total or "") or "einstein" in (total or "") for total in top),
            f"top3={top}",
        )
        data, _, failed, _ = await self.call("search_smart", query="boat", city="Senhora do Porto", size=5)
        rec(
            "search_smart(+city filter)",
            self.okj(data, failed),
            f"total={data.get('total') if isinstance(data, dict) else data}",
        )
        # The ocr filter must be accepted by the wire on both versions; whether the
        # lab has OCR results depends on the server's OCR job, so only the shape counts.
        data, _, failed, _ = await self.call("search_metadata", ocr="ticket")
        rec(
            "search_metadata(ocr)",
            self.okj(data, failed) and isinstance(data.get("total"), int),
            f"total={data.get('total') if isinstance(data, dict) else data}",
        )
        data, _, failed, _ = await self.call("list_folders")
        folders = data.get("folders", []) if isinstance(data, dict) else []
        rec(
            "list_folders",
            self.okj(data, failed) and len(folders) >= 1 and data.get("total") == len(folders),
            f"total={len(folders)}",
        )
        album, _, _, _ = await self.call("create_album", name="Harness Folders Album")
        folders_album = album.get("id")
        first, _, failed, _ = await self.call("add_folders_to_album", album_id=folders_album, folders=folders)
        again, _, failed_again, _ = await self.call("add_folders_to_album", album_id=folders_album, folders=folders)
        album, _, _, _ = await self.call("get_album", album_id=folders_album)
        rec(
            "add_folders_to_album",
            self.okj(first, failed)
            and self.okj(again, failed_again)
            and all(folder["assets"] >= 1 for folder in first["folders"])
            and first["added"] == first["found"] == len(album["asset_ids"])
            and again["already_in_album"] == first["found"]
            and again["added"] == 0,
            f"first={first} again={again}",
        )
        await self.call("delete_album", album_id=folders_album)
        # Immich only lists a city in explore once it holds minAssetsPerField=5
        # assets and the lab has 2 per city, so cities stay empty here. Immich 3.x
        # adds a recents field (createdAt) that always carries items, so only
        # there can populated items be demanded.
        data, _, failed, _ = await self.call("search_explore")
        fields = data.get("fields", []) if isinstance(data, dict) else []
        explored = {field.get("field"): len(field.get("items", [])) for field in fields}
        shape_ok = self.okj(data, failed) and "exifInfo.city" in explored
        populated_ok = TAG == "v2" or any(explored.values())
        rec(
            "search_explore",
            shape_ok and populated_ok and data.get("total") == len(fields),
            f"total={data.get('total')} fields={explored}",
        )
        data, _, failed, _ = await self.call("list_people", with_hidden=True)
        people = data.get("people", data) if isinstance(data, dict) else data
        ppl = people if isinstance(people, list) else []
        rec(
            "list_people",
            self.okj(data, failed) and len(ppl) >= 1,
            f"{len(ppl)} people total={data.get('total') if isinstance(data, dict) else ''}",
        )
        PID = ppl[0]["id"] if ppl else None
        if PID:
            data, _, failed, _ = await self.call("get_person", person_id=PID)
            rec("get_person", self.okj(data, failed) and data.get("id") == PID, f"name={data.get('name')!r}")
            data, _, failed, _ = await self.call(
                "update_person",
                person_id=PID,
                name="Abe",
                birth_date="1809-02-12",
                is_favorite=True,
            )
            album, _, _, _ = await self.call("get_person", person_id=PID)
            rec(
                "update_person",
                (not failed)
                and album.get("name") == "Abe"
                and str(album.get("birthDate", "")).startswith("1809-02-12"),
                f"name={album.get('name')} birth={album.get('birthDate')} fav={album.get('isFavorite')}",
            )
            data, _, failed, _ = await self.call("search_people", name="Abe")
            people_list = data if isinstance(data, list) else data.get("people", [])
            rec(
                "search_people",
                self.okj(data, failed) and any(pong.get("id") == PID for pong in people_list),
                f"{len(people_list)} hits",
            )
            data, _, failed, _ = await self.call("get_person_thumbnail", person_id=PID)
            thumb_b64 = data.get("data") if isinstance(data, dict) else None
            rec("get_person_thumbnail", self.okj(data, failed) and thumb_b64, f"b64={len(thumb_b64 or '')}")
            data, _, failed, _ = await self.call("get_asset_faces", asset_id=EXTRA["lincoln1.jpg"])
            faces = data if isinstance(data, list) else data.get("faces", [])
            rec(
                "get_asset_faces",
                self.okj(data, failed) and len(faces) >= 1,
                f"{len(faces)} faces on lincoln1, person={faces[0].get('person', {}).get('id') if faces and faces[0].get('person') else None}",
            )
            FID = faces[0].get("id") if faces else None
            others = [pong["id"] for pong in ppl if pong["id"] != PID]
            for filename in (
                "einstein.jpg",
                "roosevelt.jpg",
                "curie.jpg",
            ):  # Immich 3.x hides 1-face people from /people; find them via faces
                if filename not in EXTRA:
                    continue
                faces, _, _, _ = await self.call("get_asset_faces", asset_id=EXTRA[filename])
                faces = faces if isinstance(faces, list) else faces.get("faces", [])
                for face in faces:
                    pid2 = (face.get("person") or {}).get("id")
                    if pid2 and pid2 != PID and pid2 not in others:
                        others.append(pid2)
            if FID and others:
                data, _, failed, _ = await self.call("reassign_face", face_id=FID, person_id=others[0])
                faces_after, _, _, _ = await self.call("get_asset_faces", asset_id=EXTRA["lincoln1.jpg"])
                faces_after = faces_after if isinstance(faces_after, list) else faces_after.get("faces", [])
                now = (faces_after[0].get("person") or {}).get("id") if faces_after else None
                rec(
                    "reassign_face",
                    (not failed) and now == others[0],
                    f"face {FID[:8]} -> person {others[0][:8]}; now belongs to {str(now)[:8]}",
                )
                data, _, failed, _ = await self.call("reassign_face", face_id=FID, person_id=PID)
                rec("reassign_face(back)", self.okj(data, failed), "restored")
            else:
                rec(
                    "reassign_face",
                    False,
                    f"SKIPPED: faces={bool(FID)} other_people={len(others)}",
                )
            data, _, failed, _ = await self.call("search_metadata", person_ids=[PID])
            rec(
                "search_metadata(person_ids)",
                self.okj(data, failed) and data.get("total", 0) >= 1,
                f"total={data.get('total')} for person {PID[:8]}",
            )
            if len(others) >= 1:
                preview, _, preview_failed, _ = await self.call(
                    "merge_people", person_id=PID, merge_ids=[others[-1]]
                )
                still_there, _, still_failed, _ = await self.call("get_person", person_id=others[-1])
                rec(
                    "merge_people(preview, no confirm)",
                    (not preview_failed) and isinstance(preview, dict)
                    and preview.get("confirm_required") is True and not still_failed,
                    f"keep={preview.get('keep', {}).get('name') if isinstance(preview, dict) else preview} "
                    f"merge={[person.get('name') for person in preview.get('merge', [])] if isinstance(preview, dict) else '?'} "
                    f"untouched={not still_failed}",
                )
                data, _, failed, _ = await self.call(
                    "merge_people", person_id=PID, merge_ids=[others[-1]], confirm=True
                )
                album, _, failed_again, _ = await self.call("get_person", person_id=others[-1])
                rec(
                    "merge_people",
                    (not failed) and failed_again,
                    f"merged {others[-1][:8]} into {PID[:8]}; merged person gone={failed_again}",
                )
            else:
                rec("merge_people", False, "SKIPPED: only one person detected")
        else:
            for tag in (
                "get_person",
                "update_person",
                "search_people",
                "get_person_thumbnail",
                "get_asset_faces",
                "merge_people",
                "reassign_face",
            ):
                rec(tag, False, "SKIPPED: no people detected (ML)")
        data, _, failed, _ = await self.call("get_duplicates")
        groups = data if isinstance(data, list) else data.get("groups", data.get("duplicates", []))
        rec(
            "get_duplicates",
            self.okj(data, failed) and len(groups) >= 1,
            f"{len(groups)} groups: {[[asset.get('originalFileName') for asset in album.get('assets', [])] for album in groups][:2]}",
        )
        if groups:
            first_group = groups[0]
            aids = [asset["id"] for asset in first_group.get("assets", [])]
            data, _, failed, _ = await self.call(
                "resolve_duplicates",
                groups=[
                    {
                        "duplicateId": first_group.get("duplicateId"),
                        "assetIds": aids[:1],
                        "trashIds": aids[1:],
                    }
                ],
            )
            await asyncio.sleep(2)
            asset, _, _, _ = await self.call("get_asset_info", asset_id=aids[1])
            rec(
                "resolve_duplicates",
                (not failed) and asset.get("isTrashed") is True,
                f"kept {aids[0][:8]}, trashed {aids[1][:8]} isTrashed={asset.get('isTrashed')}",
            )
        else:
            rec("resolve_duplicates", False, "SKIPPED: no duplicate groups")

    async def check_timeline_and_discovery(self):
        """Timeline buckets, search extras, reverse geocode."""
        # Compare against list_assets at the same moment, not the start-of-run
        # statistics: an earlier check (resolve_duplicates) trashes an asset, and
        # the timeline excludes trash while /server/statistics does not.
        listed, _, _, _ = await self.call("list_assets", page=1, size=100)
        listed_total = listed.get("total", -1) if isinstance(listed, dict) else -1
        data, _, failed, _ = await self.call("get_timeline_buckets")
        buckets = data.get("buckets", []) if isinstance(data, dict) else []
        bucket_total = sum(bucket.get("count", 0) for bucket in buckets)
        keys = [bucket.get("timeBucket") for bucket in buckets]
        rec(
            "get_timeline_buckets",
            self.okj(data, failed) and bucket_total == listed_total
            and keys == sorted(keys, reverse=True),
            f"{len(buckets)} buckets, {bucket_total} assets "
            f"(list_assets says {listed_total}) newest_first={keys == sorted(keys, reverse=True)}",
        )
        first_bucket = buckets[0]["timeBucket"] if buckets else ""
        data, _, failed, _ = await self.call("get_timeline_bucket", time_bucket=first_bucket)
        rows = data.get("assets", []) if isinstance(data, dict) else []
        rec(
            "get_timeline_bucket",
            self.okj(data, failed) and len(rows) > 0 and rows[0].get("asset_id") and rows[0].get("date"),
            f"bucket={first_bucket} rows={len(rows)}",
        )
        data, _, failed, _ = await self.call("search_cities")
        cities = [entry.get("city") for entry in data.get("cities", [])] if isinstance(data, dict) else []
        rec(
            "search_cities",
            self.okj(data, failed) and "Lisbon" in cities,
            f"cities={cities}",
        )
        data, _, failed, _ = await self.call("search_places", name="Lisbon")
        places = data.get("places", []) if isinstance(data, dict) else []
        rec(
            "search_places",
            self.okj(data, failed) and len(places) > 0,
            f"total={data.get('total')} first={places[0].get('name') if places else None}",
        )
        data, _, failed, _ = await self.call("search_suggestions", suggestion_type="city")
        suggestions = data.get("suggestions", []) if isinstance(data, dict) else []
        rec(
            "search_suggestions",
            self.okj(data, failed) and "Lisbon" in suggestions
            and data.get("total") == len(suggestions),
            f"total={data.get('total')} suggestions={suggestions}",
        )
        data, _, failed, _ = await self.call("search_random", size=3)
        rec(
            "search_random",
            self.okj(data, failed) and data.get("total") == 3,
            f"total={data.get('total')} (asked 3)",
        )
        data, _, failed, _ = await self.call("search_statistics", make="LabCam")
        rec(
            "search_statistics",
            self.okj(data, failed) and data.get("total") == 4,
            f"total={data.get('total')} (expected 4, same as search_metadata make=LabCam)",
        )
        # Bare dates on purpose: Immich 3.x validates these bounds as full ISO
        # 8601 and 2.7.5 does not, so this is the check that the client widens
        # the documented value into one both majors accept.
        data, _, failed, _ = await self.call(
            "search_statistics", taken_after="2000-01-01", taken_before="2100-01-01"
        )
        rec(
            "search_statistics(taken range)",
            self.okj(data, failed) and data.get("total", 0) > 0,
            f"total={data.get('total') if isinstance(data, dict) else data} "
            "(bare-date capture bounds, takenAfter/takenBefore)",
        )
        data, _, failed, _ = await self.call("search_large_assets", size=5)
        sizes = [asset.get("size_mb") for asset in data.get("assets", [])] if isinstance(data, dict) else []
        rec(
            "search_large_assets",
            self.okj(data, failed) and len(sizes) > 0 and sizes == sorted(sizes, reverse=True),
            f"sizes_mb={sizes}",
        )
        data, _, failed, _ = await self.call("reverse_geocode", lat=38.7223, lon=-9.1393)
        places = data.get("places", []) if isinstance(data, dict) else []
        rec(
            "reverse_geocode",
            self.okj(data, failed) and any(place.get("country") == "Portugal" for place in places)
            and data.get("total") == len(places),
            f"total={data.get('total')} places={places}",
        )
        data, _, failed, _ = await self.call("search_metadata", album_ids=[ALB])
        rec(
            "search_metadata(album_ids)",
            self.okj(data, failed) and data.get("total") == 5,
            f"total={data.get('total')} (album has 5)",
        )
        data, _, failed, _ = await self.call(
            "update_assets_metadata", asset_ids=[PHOTO3, PHOTO4], rating=3
        )
        third, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO3)
        fourth, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO4)
        ratings = [((asset or {}).get("exifInfo") or {}).get("rating") for asset in (third, fourth)]
        rec(
            "update_assets_metadata",
            self.okj(data, failed) and data.get("updated") == 2 and ratings == [3, 3],
            f"updated={data.get('updated')} ratings_after={ratings}",
        )
        # Immich 3.x answers 400 for a rating of 0 while 2.7.5 accepts it. The
        # plugin refuses it itself, so both majors give the same clear answer
        # instead of a crash on one and a silent write on the other.
        data, _, failed, _ = await self.call(
            "update_assets_metadata", asset_ids=[PHOTO3], rating=0
        )
        rec(
            "update_assets_metadata(rating=0 refused)",
            failed and "-1" in str(data),
            str(data)[:140],
        )

        # Same-moment comparison as the buckets: trash is excluded on both
        # sides only when list_assets is read right here.
        data, _, failed, _ = await self.call(
            "get_calendar_heatmap", from_date="2026-01-01", to_date="2026-12-31"
        )
        heat_total = data.get("total") if isinstance(data, dict) else None
        rec(
            "get_calendar_heatmap",
            self.okj(data, failed) and data.get("source") in ("immich", "timeline")
            and heat_total == listed_total and len(data.get("series", [])) > 0,
            f"source={data.get('source') if isinstance(data, dict) else '?'} total={heat_total} "
            f"(list_assets says {listed_total}) days={len(data.get('series', [])) if isinstance(data, dict) else 0}",
        )

    async def check_memories(self):
        """Memories: create, list, update, delete on the real server."""
        data, _, failed, _ = await self.call(
            "create_memory",
            memory_at="2026-09-01",
            year=2020,
            asset_ids=[PHOTO2],
        )
        memory_id = data.get("id") if isinstance(data, dict) else None
        rec(
            "create_memory",
            self.okj(data, failed) and bool(memory_id) and data.get("asset_count") == 1,
            f"id={memory_id} assets={data.get('asset_count')}",
        )
        data, _, failed, _ = await self.call("list_memories")
        listed = [memory.get("id") for memory in data.get("memories", [])] if isinstance(data, dict) else []
        rec(
            "list_memories",
            self.okj(data, failed) and memory_id in listed,
            f"total={data.get('total')} contains_created={memory_id in listed}",
        )
        data, _, failed, _ = await self.call("update_memory", memory_id=memory_id, is_saved=True)
        rec(
            "update_memory",
            self.okj(data, failed) and data.get("is_saved") is True,
            f"is_saved={data.get('is_saved')}",
        )
        data, _, failed, _ = await self.call("delete_memory", memory_id=memory_id)
        listed_after, _, _, _ = await self.call("list_memories")
        remaining = [memory.get("id") for memory in listed_after.get("memories", [])] if isinstance(listed_after, dict) else []
        rec(
            "delete_memory",
            self.okj(data, failed) and data.get("success") is True and memory_id not in remaining,
            f"deleted={memory_id} still_listed={memory_id in remaining}",
        )

    async def check_stacks(self):
        """Stacks: create, list, get, re-cover, dissolve — assets must survive."""
        data, _, failed, _ = await self.call("create_stack", asset_ids=[PHOTO1, PHOTO2])
        stack_id = data.get("id") if isinstance(data, dict) else None
        rec(
            "create_stack",
            self.okj(data, failed) and bool(stack_id) and data.get("asset_count") == 2,
            f"id={stack_id} primary={data.get('primary_asset_id')}",
        )
        data, _, failed, _ = await self.call("list_stacks")
        listed = [stack.get("id") for stack in data.get("stacks", [])] if isinstance(data, dict) else []
        rec(
            "list_stacks",
            self.okj(data, failed) and stack_id in listed,
            f"total={data.get('total')} contains_created={stack_id in listed}",
        )
        data, _, failed, _ = await self.call("get_stack", stack_id=stack_id)
        rec(
            "get_stack",
            self.okj(data, failed) and data.get("id") == stack_id,
            f"assets={data.get('asset_count')}",
        )
        data, _, failed, _ = await self.call(
            "update_stack", stack_id=stack_id, primary_asset_id=PHOTO2
        )
        rec(
            "update_stack",
            self.okj(data, failed) and data.get("primary_asset_id") == PHOTO2,
            f"primary={data.get('primary_asset_id')}",
        )
        data, _, failed, _ = await self.call("delete_stack", stack_id=stack_id)
        survivor, _, _, _ = await self.call("get_asset_info", asset_id=PHOTO1)
        rec(
            "delete_stack",
            self.okj(data, failed) and data.get("success") is True
            and survivor.get("isTrashed") is False,
            f"deleted={stack_id} asset_survived={survivor.get('isTrashed') is False}",
        )

    async def check_partners(self):
        """Partners: needs a second user; the lab key is admin, so create one."""
        import httpx

        # The harness drives everything else over MCP; user creation is admin
        # territory the plugin deliberately does not cover, so it goes straight
        # to the API. Idempotent: a 400 means the partner user already exists.
        headers = {"x-api-key": creds["key"]}
        response = httpx.post(
            f"{creds['base']}/api/admin/users",
            headers=headers,
            json={"email": "partner@example.com", "name": "Lab Partner",
                  "password": "labpartner1"},
            timeout=30,
        )
        assert response.status_code in (200, 201, 400), response.text

        # update_partner (inTimeline) only applies to partners who share WITH
        # this account, so the reverse share partner->lab must exist too. Log
        # in as the partner and create it; 400 means it already does.
        login = httpx.post(
            f"{creds['base']}/api/auth/login",
            json={"email": "partner@example.com", "password": "labpartner1"},
            timeout=30,
        )
        assert login.status_code in (200, 201), login.text
        bearer = {"Authorization": f"Bearer {login.json()['accessToken']}"}
        me = httpx.get(f"{creds['base']}/api/users/me", headers=headers, timeout=30)
        lab_user_id = me.json()["id"]
        reverse = httpx.post(
            f"{creds['base']}/api/partners",
            headers=bearer,
            json={"sharedWithId": lab_user_id},
            timeout=30,
        )
        assert reverse.status_code in (200, 201, 400), reverse.text

        data, _, failed, _ = await self.call("list_users")
        users = data.get("users", []) if isinstance(data, dict) else []
        partner = next((user for user in users if user.get("email") == "partner@example.com"), None)
        rec(
            "list_users",
            self.okj(data, failed) and partner is not None and data.get("total") == len(users),
            f"total={data.get('total')} users, partner_found={partner is not None}",
        )
        partner_id = (partner or {}).get("id")

        # A crashed earlier run can leave the lab->partner share behind, which
        # would turn create_partner into a duplicate error. Clear it first.
        httpx.delete(f"{creds['base']}/api/partners/{partner_id}", headers=headers, timeout=30)

        data, _, failed, _ = await self.call("create_partner", user_id=partner_id)
        created_id = data.get("id") if isinstance(data, dict) else None
        rec(
            "create_partner",
            self.okj(data, failed) and created_id == partner_id,
            f"id={created_id}",
        )
        data, _, failed, _ = await self.call("list_partners")
        shared_by_me = [entry.get("id") for entry in data.get("shared_by_me", [])] if isinstance(data, dict) else []
        shared_with_me = [entry.get("id") for entry in data.get("shared_with_me", [])] if isinstance(data, dict) else []
        rec(
            "list_partners",
            self.okj(data, failed) and partner_id in shared_by_me and partner_id in shared_with_me,
            f"shared_by_me={len(shared_by_me)} shared_with_me={len(shared_with_me)}",
        )
        data, _, failed, _ = await self.call(
            "update_partner", user_id=partner_id, in_timeline=True
        )
        timeline_flag = data.get("in_timeline") if isinstance(data, dict) else None
        rec(
            "update_partner",
            self.okj(data, failed) and timeline_flag is True,
            f"in_timeline={timeline_flag}",
        )
        data, _, failed, _ = await self.call("remove_partner", user_id=partner_id)
        removed = data.get("success") if isinstance(data, dict) else None
        after, _, _, _ = await self.call("list_partners")
        still = [entry.get("id") for entry in after.get("shared_by_me", [])] if isinstance(after, dict) else []
        rec(
            "remove_partner",
            self.okj(data, failed) and removed is True and partner_id not in still,
            f"removed={partner_id} still_shared={partner_id in still}",
        )

    async def check_activities_download(self):
        """Activities on the lab album, then the album as a real zip."""
        data, _, failed, _ = await self.call(
            "create_activity", album_id=ALB, comment="Harness was here"
        )
        activity_id = data.get("id") if isinstance(data, dict) else None
        rec(
            "create_activity",
            self.okj(data, failed) and bool(activity_id) and data.get("type") == "comment",
            f"id={activity_id}",
        )
        data, _, failed, _ = await self.call("list_activities", album_id=ALB)
        listed = {activity.get("id"): activity for activity in data.get("activities", [])} if isinstance(data, dict) else {}
        found = listed.get(activity_id, {})
        rec(
            "list_activities",
            self.okj(data, failed) and found.get("comment") == "Harness was here" and found.get("user"),
            f"total={data.get('total')} user={found.get('user')}",
        )
        data, _, failed, _ = await self.call("delete_activity", activity_id=activity_id)
        after, _, _, _ = await self.call("list_activities", album_id=ALB)
        remaining = [activity.get("id") for activity in after.get("activities", [])] if isinstance(after, dict) else []
        rec(
            "delete_activity",
            self.okj(data, failed) and data.get("success") is True and activity_id not in remaining,
            f"deleted={activity_id} still_listed={activity_id in remaining}",
        )

        data, _, failed, _ = await self.call("get_download_info", album_id=ALB)
        rec(
            "get_download_info",
            self.okj(data, failed) and data.get("total_size_mb", 0) > 0 and data.get("asset_count") == 5,
            f"size_mb={data.get('total_size_mb')} assets={data.get('asset_count')} (album has 5)",
        )
        data, _, failed, _ = await self.call("get_download_info")
        rec(
            "get_download_info(no target refused)",
            failed and "album_id" in str(data),
            str(data)[:140],
        )
        import tempfile
        import zipfile
        zip_path = os.path.join(tempfile.mkdtemp(), "lab-album.zip")
        data, _, failed, _ = await self.call(
            "download_archive", album_id=ALB, output_path=zip_path
        )
        names = []
        if os.path.exists(zip_path):
            with zipfile.ZipFile(zip_path) as archive:
                names = archive.namelist()
        leftover = os.path.exists(zip_path + ".part")
        rec(
            "download_archive",
            self.okj(data, failed) and data.get("bytes", 0) > 0 and len(names) == 5
            and data.get("assets") == 5 and not leftover,
            f"bytes={data.get('bytes')} files_in_zip={len(names)} "
            f"assets={data.get('assets')} partial_left={leftover}",
        )
        data, _, failed, _ = await self.call(
            "download_archive", album_id=ALB, output_path=zip_path
        )
        rec(
            "  download_archive(no overwrite)",
            isinstance(data, dict) and "error" in data,
            f"second write refused={isinstance(data, dict) and 'error' in data}",
        )
        os.remove(zip_path)

    async def check_notes(self):
        """Asset notes: review, record, read one, read batch, with_notes, clear."""
        data, _, failed, _ = await self.call(
            "review_assets", asset_ids=[PHOTO3], verdict="delete_candidate",
            reason="harness: near-identical to photo 4",
        )
        rec(
            "review_assets",
            self.okj(data, failed) and data.get("reviewed") == 1,
            f"{data}",
        )
        data, _, failed, _ = await self.call(
            "record_action", asset_ids=[PHOTO3], action="harness_touch", detail="rating set to 3"
        )
        rec(
            "record_action",
            self.okj(data, failed) and data.get("recorded") == 1,
            f"{data}",
        )
        data, _, failed, _ = await self.call("get_asset_notes", asset_id=PHOTO3)
        reviews = data.get("reviews", []) if isinstance(data, dict) else []
        actions = data.get("actions", []) if isinstance(data, dict) else []
        rec(
            "get_asset_notes",
            self.okj(data, failed) and reviews and reviews[-1].get("verdict") == "delete_candidate"
            and actions and actions[-1].get("action") == "harness_touch",
            f"reviews={len(reviews)} last={reviews[-1].get('verdict') if reviews else None} actions={len(actions)}",
        )
        data, _, failed, _ = await self.call("get_assets_notes", asset_ids=[PHOTO3, PHOTO4])
        annotated = data.get("annotated", []) if isinstance(data, dict) else []
        rec(
            "get_assets_notes",
            self.okj(data, failed) and data.get("checked") == 2
            and [row.get("asset_id") for row in annotated] == [PHOTO3]
            and annotated[0].get("last_verdict") == "delete_candidate",
            f"checked={data.get('checked')} annotated={[row.get('asset_id', '')[:8] for row in annotated]}",
        )
        data, _, failed, _ = await self.call("get_asset_info", asset_id=PHOTO3, with_notes=True)
        notes = data.get("notes", {}) if isinstance(data, dict) else {}
        rec(
            "  get_asset_info(with_notes)",
            self.okj(data, failed) and len(notes.get("reviews", [])) >= 1,
            f"notes.reviews={len(notes.get('reviews', []))}",
        )
        data, _, failed, _ = await self.call("clear_asset_notes", asset_ids=[PHOTO3, PHOTO4])
        after, _, _, _ = await self.call("get_asset_notes", asset_id=PHOTO3)
        rec(
            "clear_asset_notes",
            self.okj(data, failed) and data.get("cleared") == 2
            and isinstance(after, dict) and after.get("reviews") == [] and after.get("actions") == [],
            f"cleared={data.get('cleared')} after={after.get('reviews') if isinstance(after, dict) else after}",
        )

    async def check_credentials(self):
        """Credentials (same creds, must keep working)."""
        data, _, failed, _ = await self.call(
            "update_credentials", base_url=creds["base"], api_key=creds["key"]
        )
        pong, _, failed_again, _ = await self.call("ping")
        rec("update_credentials", (not failed) and (not failed_again), f"{data} then ping={pong}")
        data, _, failed, _ = await self.call(
            "update_credentials", base_url=creds["base"], api_key="bogus-key"
        )
        rec("update_credentials(bad key rejected)", failed, f"bad key -> error={failed} {str(data)[:80]}")
        pong, _, failed_again, _ = await self.call("ping")
        rec("  ping still works after rejected creds", not failed_again, pong)


async def main():
    async with stdio_client(
        StdioServerParameters(command=BIN, args=["--transport", "stdio"], env=env)
    ) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(tool.name for tool in tools.tools)
            rec("list_tools", set(names) == set(TOOL_NAMES), f"{len(names)} tools, manifest match")
            harness = LiveHarness(session)
            await harness.check_health()
            await harness.check_assets_read()
            await harness.check_metadata_write_verify()
            await harness.check_albums()
            await harness.check_archive()
            await harness.check_thumbnails_json()
            await harness.check_image_blocks()
            await harness.check_video_frames()
            await harness.check_video_granularity()
            await harness.check_pdf_export()
            await harness.check_shared_links()
            await harness.check_tags()
            await harness.check_upload_trash_lifecycle()
            await harness.check_edits()
            await harness.check_ml_smart_search_people()
            await harness.check_timeline_and_discovery()
            await harness.check_memories()
            await harness.check_stacks()
            await harness.check_partners()
            await harness.check_activities_download()
            await harness.check_notes()
            await harness.check_tag_rename_keeps_assets()
            await harness.check_credentials()

    covered = {reader["tool"].split("(")[0].strip() for reader in results}
    missing = sorted(set(names) - covered)
    print(
        f"\nSUMMARY {TAG}: {sum(reader['ok'] for reader in results)}/{len(results)} checks passed; tools not covered: {missing}"
    )
    json.dump(
        {"tag": TAG, "results": results, "missing": missing},
        open(f"{os.path.dirname(sys.argv[1])}/harness_{TAG}.json", "w"),
        indent=1,
    )


asyncio.run(main())
