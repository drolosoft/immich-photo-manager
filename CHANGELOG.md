# Changelog

All notable changes to immich-photo-manager are documented here.

---

## [Unreleased]

### Added

- **`list_folders`**: every distinct original folder path in one call, where the only way before was to page through every asset and read its `originalPath`. It covers folders holding your own timeline assets. A scoped API key needs `folder.read` (Immich 2.5 or newer; older versions need a key with all permissions).
- **`add_folders_to_album`**: puts everything in the given original folders into an existing album. The server looks the assets up itself, so no asset ids pass through the chat. It returns counts per folder and totals for added, already in the album and failed; running it again is safe. Subfolders are not included unless you pass them. A scoped API key needs `folder.read` and `albumAsset.create`. 96 tools.

## [v2.0.16] - 2026-12-15

### Fixed

- **`update_tag` renames from Immich 3.3, not from 3.2.** 2.0.15 allowed the rename on Immich 3.2. That version takes the new name but leaves the old one written in the photos, and the next time Immich reads their metadata the old tag is back on them and the renamed one is gone (measured on 3.2.4). The rename holds on 3.3.6 and 3.4.2. On 3.2 the tool now changes nothing and explains the workaround, as on older servers (#34).
- **The rename workaround no longer brings the old tag back.** It was: create the new tag, tag the assets, delete the old tag. Before Immich 3.3 a tag deleted while photos still carry it returns at the next metadata read. The tool now says to take the old tag off the photos before deleting it, with a pause of ten seconds before each of those two steps. `delete_tag` and `get_capabilities` say it too.
- **A fresh tag needs a few seconds on every Immich version.** 2.0.15 gave this warning for Immich 3.4 only. Removing a tag right after `tag_assets` is undone on part of the photos on 2.7.5 and 3.1.0 as well, and two seconds of wait were enough on an idle server. `get_capabilities` now says it on every version, and the tool descriptions ask for a few seconds, not for half a minute.
- **`update_tag` refuses an empty name and a name with `/`.** An empty name came back as a success with the tag unchanged. A name with `/` could be answered as "another tag is already named" when a nested tag had that path. A failure while reading the server version or the tag list now comes back as the usual JSON error.
- **An album read with a limit gives the same photos on Immich 2.x and 3.x.** On 2.x the newest archived photos could be left out when the timeline ones already filled the limit. On 3.x an album that has archived photos is now read with one search, not two.

### Changed

- **Two changes of 2.0.15 that its notes left out.** `update_album` called with nothing to change answers with an error, where it used to send an empty update. And on Immich 2.x every tool that works on the contents of an album now reaches its archived photos, `rotate_assets(album_id)` and `revert_asset_edits(album_id)` included.
- **Two more notes for assistants.** `is_archived=false` is for archived assets only: it also moves a hidden one, such as the video half of a live photo, into the timeline. And on Immich 2.x a photo that was archived and then trashed only shows in `list_assets(is_trashed=true)` with `is_archived=true` as well.

## [v2.0.15] - 2026-12-14

### Added

- **`update_album` sets the cover.** `cover_asset_id` chooses the photo that represents the album; it has to be one of the album's own assets, and Immich's refusal comes back as a readable error when it is not. `get_album` now returns `albumThumbnailAssetId`, so the current cover can be read before changing it (#33).
- **Archive and unarchive.** `update_asset_metadata` and `update_assets_metadata` take `is_archived`: `true` moves the assets out of the timeline without deleting them, `false` brings them back. They stay in their albums (#33).

### Changed

- **`update_tag` renames tags on Immich 3.2 or newer.** Immich added the name to its tag update in 3.2.0, and the photos keep the tag. On an older server the tool changes nothing and explains the way around it, as before. A name another tag already has is refused with the id of that tag, where Immich alone answers with a bare 500. `get_capabilities` says which of the two this server does (#34).
- **Tags on Immich 3.4 need a moment.** Immich 3.4.2 writes a new tag into the photo some seconds after `tag_assets`, and a rename or an `untag_assets` made inside that time is undone by the server. The descriptions of `update_tag` and `untag_assets` and the answer of `get_capabilities` say so, with the wait that avoids it.

### Fixed

- **`list_assets(is_archived=...)` filters again.** The filter was sent under a name Immich no longer reads, so `true` and `false` returned the same assets. It now selects the archive or the timeline on Immich 2.x and 3.x.
- **Archived photos stay in their album on Immich 2.x.** Immich keeps an archived photo in its albums, but the 2.x search that reads an album's contents left it out, so `get_album`, the reports and the exports showed fewer photos than the album has. The plugin now asks for them too. Immich 3.x was not affected.

## [v2.0.14] - 2026-11-05

### Added

- **`list_albums` filters and pages.** `name_contains` keeps only the albums whose name contains the text, ignoring case; `page` and `size` (up to 500) return one page and the response carries `total`, `page`, `size` and `pages`; `compact=true` trims each album to id, name and asset count. Immich's own endpoint returns the whole list with no filter or paging, so the server does both. Without arguments the answer is the same as before. On a library with about 3,300 albums the full list weighed some 816 KB of JSON and only the first few hundred albums reached the model (#31).

## [v2.0.13] - 2026-10-05

### Added

- **Tool titles and annotations.** Each of the 94 tools now declares a title and the `readOnlyHint` and `destructiveHint` annotations: 51 read-only, 17 that only add, 26 that change or remove. Clients use them to decide which calls to confirm with you, and the Claude directory policy asks for them. Tool names, parameters and results are unchanged.

### Changed

- **Images without embedded data.** The Claude Code screenshot carried an Apple display colour profile and an EXIF block from the macOS capture, which held 2.0.12 for a reviewer in the Claude directory. It is converted to sRGB and saved without them, and every other PNG and JPEG in the repository went through the same lossless pass. The images weigh about 550 KiB less.
- **Bundled images use Markdown image syntax** in the README and demo 12, in place of HTML `img` tags.
- **Galleries load nothing from outside.** The handwriting font of the polaroid labels (Caveat) is embedded in the gallery template, and the body text uses the system font; the two Google Fonts requests are gone.
- **Travel map pinned and served from localhost.** Leaflet, MarkerCluster and leaflet.heat come with a fixed version and an `integrity` hash each, the cluster stylesheet the template was missing is in, the retired `a/b/c` tile subdomains are gone, and the skill serves the page from a local address: OpenStreetMap answers a map opened from disk with "Access blocked" tiles.
- **The README lists everything the plugin runs, sends and fetches**: the local server process, the calls to your Immich, the map tiles of a PDF report, what the generated pages load in the browser (Google Fonts, Leaflet from `unpkg.com`, OpenStreetMap tiles), where credentials are kept, public share links and deletions. The older line that called the map tiles the only third-party call now says it is the only one the server itself makes.
- **The setup command offers the configuration dialog first**, so the API key can stay out of the conversation, and says where a key given in conversation is saved.
- **The manifest description and the README say the plugin is unofficial**, not affiliated with or endorsed by Immich or FUTO.
- **`scripts/inspector.sh` pins the MCP Inspector** to 2.9.0 instead of running whatever is newest.
- **Display name in the manifest is "Photo Manager for Immich"**, so the listing reads as a tool for Immich and not as a product of Immich. The plugin name, the commands and the tool names do not change.

### Removed

- **Demo tooling off the plugin folder.** `scripts/record-demo.js`, `scripts/capture-screenshots.js`, `scripts/make-gif.py`, `assets/demo-script.md`, `doc/DEMO-SYSTEM.md` and `doc/PROMPT-DROLOSOFT-DEMO.md` live on the `gh-pages` branch next to the demo page they produce.
- **Three scripts from before the MCP tools**: `scripts/discover_locations.py`, `scripts/create_geographic_albums.py` and `scripts/create_shared_links.py`. They read the API key from the environment and did by hand what `search_metadata`, `create_album` and `create_shared_link` do.
- **Images no page showed**: three screenshots (one a copy of another) and `assets/demo-latest.gif`. The plugin folder goes from 12.0 MiB to 6.7 MiB.

### Fixed

- **`get_statistics` works for accounts that are not administrators.** Immich only serves `/server/statistics` to an admin; any other key got a 403. The tool now answers with the user's own counts (`/search/statistics` per type, storage from `/users/me`) and marks them `scope: user`.
- **Commands name the tools with the plugin scope.** The four slash commands allowed `mcp__immich__*`, the name the server has on the script route; inside the plugin the tools are `mcp__plugin_immich-photo-manager_immich__*`, which is what the directory's validator pointed out.

## [v2.0.12] - 2026-10-03

### Changed

- **Directory listing fields in the manifest**: `icon`, `documentationUrl`, `supportUrl` and `privacyPolicyUrl` (the README section on what leaves your network), and a line in the README saying the project is independent from Immich.
- **`setup-mcp.sh` no longer edits Claude's permission settings.** The global install used to add `mcp__immich__*` to the Allow list in `~/.claude/settings.json`; that is the user's decision, made in `/permissions`, and the script now says so instead of doing it. The Cowork `.plugin` builder (`build-plugin.sh`) and the loose `test-mcp.py` are gone: both predate the plugin route and nothing used them.
- **Plugin manifest in the shape the Claude directory reads.** The server starts from a file inside the plugin (`src/plugin_entry.py`, which puts `src/` on the path itself) instead of `python3 -m` plus `PYTHONPATH`, and the credentials are asked through `userConfig` (`immich_base_url`, `immich_api_key` marked sensitive) and reach the server as `${user_config.*}` in place of the old placeholder values. Both options default to empty, so Cowork still starts the server and `/setup-immich-photo-manager` or `update_credentials` keep working as before; a literal `${user_config.*}` that a client leaves unsubstituted is read as "not configured". `tests/test_plugin_manifest.py` pins the manifest and drives the launcher over stdio with no PYTHONPATH and no credentials.
- **Demo media off the plugin folder.** The animated demo page and the video and PDFs behind demo 12 live on the `gh-pages` branch, served by GitHub Pages; demo 12 links there. Every file the plugin ships is now text or an image under 256 KiB.

## [v2.0.11] - 2026-09-04

### Added

- **`server.json` for the official MCP registry** (registry.modelcontextprotocol.io): the PyPI package (`uvx`, stdio) and the Docker image (Streamable HTTP on 8626) under the name `io.github.drolosoft/immich-photo-manager`. The two ownership proofs the registry checks are in place: the `mcp-name` token in the README (what PyPI renders) and the `io.modelcontextprotocol.server.name` label on the image. `tests/test_registry_metadata.py` keeps the name and every version in `server.json` equal to `pyproject.toml`, and pins the plugin manifest and package `__init__` to the same version on the way. This release is the first one the registry can verify.
- **Tools section in the README**: the 94 tools by area, one line each, in front of the comparison table. Directories that extract the tool list from the README (mcp.so) showed none.

### Fixed

- **ghcr package page without description.** `docker/metadata-action` writes the repository description as a label, but GitHub reads the description of a multi-arch image from the index annotations, which the workflow did not set. `docker.yml` now emits annotations at manifest and index level. Effective from the next tagged image.

## [v2.0.10] - 2026-09-03

### Fixed

- **Bare dates in memories on Immich 3.x.** A real Claude Code session hit it: `create_memory(memory_at="2026-09-03")` was refused by 3.1.0 and worked on retry with a full timestamp. `memory_at`, `seen_at` and the `for_date` filter now get the same widening the search filters got in 2.0.9. The live harness creates its memory with a bare date on both majors.

### Documentation

- Six new demo pages from real sessions of the published package against Immich 2.7.5 and 3.1.0, driven both as raw calls and from natural-language prompts in Claude Code: [13 Know a library before searching it](doc/demos/13-know-your-library.md), [14 Search that finds](doc/demos/14-search-that-finds.md), [15 Memories and stacks](doc/demos/15-memories-and-stacks.md), [16 Partners, comments and the album as a zip](doc/demos/16-family-and-sharing.md), [17 The plugin remembers](doc/demos/17-the-plugin-remembers.md), [18 Run it as a container](doc/demos/18-docker.md). The demos index lists 12 to 18.
- `tests/live/stories.py` joins the live kit: it drives the published package through six realistic stories and writes the transcripts those pages are built from (41/41 calls on both labs with 2.0.9).

## [v2.0.9] - 2026-09-03

A consistency pass over the 41 tools added since 2.0.2, done before documenting them publicly. Two real dual-era bugs came out of it.

### Fixed

- **Bare dates now work on Immich 3.x.** `2019-07-14` in `taken_after`, `created_after`, `file_created_after` and friends was accepted by 2.7.5 and refused with 400 by 3.1.0, which validates full ISO 8601. The client widens a bare date to midnight UTC (exactly how 2.x read it), so the same call now works on both majors.
- **Credentials survive a plugin update.** `update_credentials` saved only into the plugin version's cache directory, so a plugin update forgot them (the README promised otherwise). They are now also kept in `~/.immich-photo-manager/config.json`; precedence is explicit arguments, the cache dir, real environment values, then that copy, the plugin's placeholder environment values never count as credentials.
- `update_asset_metadata` / `update_assets_metadata` refuse `rating=0` up front (Immich 3.x rejects it: -1 rejected, 1 to 5 starred) and return a clean error on a server 400 instead of a traceback.
- `download_archive` streams to a `.part` file and renames on success; a failed download no longer leaves a corrupt zip that blocks the retry.
- `get_calendar_heatmap` on Immich 2.x with no range defaults to the last 365 days instead of walking every month in the library.
- Immich 4xx answers on the new tools (`search_suggestions`, `create_stack`, `create_partner`, `update_partner`, `create_activity`, `list_activities`, `get_timeline_bucket`, id filters on both searches, `get_capabilities` with a scoped key) come back as `{"error": ...}` with the server's message instead of a bare "Error executing tool".

### Changed

- Parameter names: `search_suggestions(suggestion_type=...)`, `get_calendar_heatmap(heatmap_type=...)`, `list_activities(activity_type=...)` (were `type`).
- Every delete tool answers `{"success": true, "deleted": "<id>"}` (`delete_album` and `delete_tag` joined the newer shape).
- `reverse_geocode`, `list_users`, `search_suggestions` and `search_explore` carry a `total`; `get_timeline_buckets` takes `order` ("desc" by default); `search_large_assets` caps `size` at 200; `list_memories` defaults to 50; `search_statistics` accepts `taken_after` / `taken_before`.
- Bulk tools refuse an empty `asset_ids`; the notes tools and the `merge_people` preview continue past a failing asset and report it in `failed[]`.
- `get_download_info` needs an album or ids, like `download_archive`; `download_archive` no longer fetches the album object it did not use.

### Documentation

- `doc/SKILLS.md` no longer claims that five skills require PostgreSQL (the plugin never asked for database access). The 13 skills now name the tools added since 2.0.2 where they apply, with the SQL kept only as an optional fallback. `people-report` no longer says person search and first/last appearance are impossible. Tool Details sections for every new area in `doc/MCP-TOOLS.md`; README highlights caught up.

## [v2.0.8] - 2026-09-03

### Added

- **Asset notes, the plugin's memory on each asset.** Five tools over Immich's per-asset metadata (same endpoints on 2.x and 3.x), under one key, `immich-photo-manager`: `review_assets` remembers a verdict (`keep`, `delete_candidate`, `duplicate_of`, `needs_check`) with its reason; `record_action` remembers what the plugin did and why; `get_asset_notes` reads one asset; `get_assets_notes` tells which of many assets already carry notes and their last verdict, the call that lets a cleanup pass skip what an earlier session reviewed; `clear_asset_notes` forgets only the plugin's key. Each list keeps its last 10 entries. `get_asset_info(with_notes=true)` includes them inline.
- The `photo-cleanup` and `duplicate-report` skills now check notes before analysing and leave verdicts after deciding. Tags remain the visible state in Immich; notes carry the why.

## [v2.0.7] - 2026-09-03

### Added

- **Search by person, tag or album**: `search_metadata` and `search_smart` accept `person_ids`, `tag_ids` and `album_ids` (all three in both Immich majors). "Photos of Marie in the Lisbon album" is one call now.
- **`update_assets_metadata`**: the same metadata fields on many assets in one `PUT /assets`: a scanned roll gets its real date, a trip its GPS, a selection becomes favorites.
- **`get_calendar_heatmap`**: photos per day over a range, the data behind a calendar heatmap. Immich 3.x answers natively; on 2.x the same shape is built from the timeline buckets (taken dates), so both versions get it.
- **Docker Compose example** in the README, next to the `docker run`.

### Changed

- **`merge_people` asks first.** An irreversible merge now returns a preview (who is kept, who disappears, by name) unless `confirm=true`, the same gate `empty_trash` already had. The `people-report` skill says so.

## [v2.0.6] - 2026-09-02

### Fixed

- **The server now starts without credentials.** A fresh container (or a first run before setup) used to die in the lifespan with a ValueError; now it serves, `/health` answers, and every tool returns "No Immich credentials configured" naming the fix. One `update_credentials` call connects it, no restart. Caught by the Docker publish smoke on v2.0.5.
- **Credentials persist inside the container.** The config used to be written next to the installed package (read-only for the image's non-root user); it now lives under `/data`, so a mounted volume keeps it across restarts and re-creations.

## [v2.0.5] - 2026-09-02

### Added

- **Official Docker image**: `ghcr.io/drolosoft/immich-photo-manager`, multi-arch (amd64 + arm64), published on every release tag. Serves MCP over Streamable HTTP on port 8626, both protocol eras, all 87 tools; PDFs and zips land in `/data` for volume mounting. Verified live: the container was run against a real Immich and driven through both eras before shipping.
- **`/health` endpoint** on the HTTP app, liveness for Docker HEALTHCHECK and orchestrators. Answers without credentials and without touching Immich, so a missing API key never flaps the container.

## [v2.0.4] - 2026-09-02

### Added

- **Stacks**: `create_stack`, `list_stacks`, `get_stack`, `update_stack`, `delete_stack`: group near-identical shots (bursts, retries) under one cover asset. A gentler cleanup than deleting: every shot stays, the clutter goes. Dissolving a stack never touches the assets.
- **Partners**: `list_partners`, `create_partner`, `update_partner`, `remove_partner`, plus `list_users` to find the id: Immich's family sharing, managed from the model. `update_partner` controls whether a partner's photos mix into the timeline.
- **Activities**: `list_activities`, `create_activity`, `delete_activity`: comments and likes on shared albums, on the album or on a single asset.
- **Download archive**: `download_archive` writes an album or a selection as one zip, streamed to disk (safe for big albums, never overwrites); `get_download_info` tells the size before building it.

All 15 tools exist identically on Immich 2.x and 3.x.

## [v2.0.3] - 2026-09-01

### Added

- **Memories**: `list_memories`, `create_memory`, `update_memory`, `delete_memory`: Immich's "on this day" collections, ready to feed a 'tal día como hoy' album or PDF. The full lifecycle is exercised live against both Immich majors.
- **Timeline**: `get_timeline_buckets` (one bucket per month with its asset count, the cheap way to map a library) and `get_timeline_bucket` (that month's assets). Immich answers the bucket columnar; the tool hands rows to the model.
- **Search extras**: `search_cities` (every city, one representative asset, no threshold), `search_places` (Immich's offline gazetteer), `search_suggestions` (the exact spellings search_metadata expects), `search_random` (sampling with filters), `search_statistics` (count without fetching, one integer instead of pages), `search_large_assets` (biggest files first, sizes in MB).
- **`reverse_geocode`**: coordinates to city/state/country using Immich's own geodata, no external service.

All 13 tools exist identically on Immich 2.x and 3.x.

## [v2.0.2] - 2026-09-01

### Added

- **`ocr` filter on both searches**: `search_metadata` and `search_smart` accept an `ocr` parameter that matches text recognized inside the images (tickets, signs, documents). The filter exists identically on Immich 2.x and 3.x; verified live with a real OCR hit on both lab servers.
- **`search_explore`**: one call answers "what is in this library?": one representative asset per city (and, on Immich 3.x, the most recent additions), trimmed to value + asset id. A city appears once it holds at least 5 assets (Immich's own threshold).
- **`get_capabilities`**: reports the server version, its feature flags (OCR, smart search, facial recognition, map...) and the known 2.x/3.x quirks in plain sentences, so a model can learn what this particular server can do before offering it.

## [v2.0.1] - 2026-09-01

### Added

- **The dual-era guarantee, made permanent**: a raw-wire test suite (`tests/test_raw_wire_eras.py`) drives the server with hand-written JSON-RPC and no SDK on the client side: all four legacy handshake revisions (2024-11-05 through 2025-11-25) with exact version echo, the unknown-version counter-offer, and the stateless 2026-07-28 era (`server/discover`, the `_meta` envelope, the required-key error), plus full tool-definition equality across eras. These tests are the arbiter for any future SDK migration: they must pass unchanged.
- **Tool manifest** (`tests/tool_manifest.py`), every era check now asserts the exact tool-name set instead of a count, so swapping one tool for another can no longer pass unnoticed.
- **CI: floor, plugin route, weekly schedule**: a job pins `mcp==2.0.0` so the declared minimum is actually exercised; another installs from `src/requirements.txt` with `PYTHONPATH=src` exactly like the Claude plugin route; a weekly scheduled run catches new SDK releases early, and a non-blocking radar job tries `mcp>=3` for advance warning.
- **Startup preflight**: when the running python has an incompatible `mcp` package (a shared environment changed by another install), the server now prints one clear line naming the fix instead of a deep import traceback.

### Fixed

- `serverInfo.version` was empty on both eras; it now reports the package version.
- The TypeScript cross-check (`scripts/crosscheck-ts-client`) now exits non-zero on failure.
- `scripts/setup-mcp.sh` no longer discards pip's error output, and its fallback install is bounded to `mcp>=2.0.0,<3.0`.
- `.mcp.http.json.example` named a wrong package (`immich-mcp`).

## [v2.0.0] - 2026-09-01

### Changed

- **MCP 2026-07-28 support (dual-era)**: the server now speaks the new stateless protocol revision (no `initialize` handshake, per-request `_meta`) **and** keeps answering the legacy handshake from the same process and endpoint. Claude Desktop, Cowork, and Claude Code (still on the legacy handshake today) connect exactly as before; new stateless clients negotiate `2026-07-28`. Verified over stdio and Streamable HTTP with both eras; a contract test (`tests/test_dual_era.py`) pins the same 57-tool surface on both. Built on the MCP Python SDK v2 (`FastMCP` → `MCPServer`).
- **Requires `mcp>=2,<3`** (MCP Python SDK v2). No configuration or tool-contract changes for users; `MCP_ALLOWED_HOSTS` keeps working (the setting now attaches to the HTTP app instead of the server constructor, as v2 requires).
- **Startup logs**: the pydantic-settings `IncompleteFieldDefinitionWarning` silencer is gone for good (SDK v2 dropped pydantic-settings).

## [v1.12.8] - 2026-09-01

### Changed
- **Spaced frames dodge dead spots.** Evenly spaced and interval frames treat each timestamp as a bin centre, not an exact order: the centre and one step to each side (a quarter of the spacing) are decoded, and the frame with the most to show goes in. A time-lapse that is pitch black at a bin's centre and full of sky a quarter-bin away no longer wastes the slot on the black frame; footage with detail everywhere keeps its exact centres. Explicit `frame_times` are never moved, an exact second asked for is an exact second delivered. Both PyAV and ffmpeg backends.

## [v1.12.7] - 2026-09-01

### Changed
- **Maximum quality by default in the PDF.** Quality inside the PDF is free (frames there never enter the conversation), so the old rule that dropped video frames to 250px thumbnails above 4 frames per video is gone: `frame_size="auto"` now always means preview (1440px). Photos default to `image_size="original"` (the stored file, up to 3000px) instead of the 1440px preview. `"thumbnail"` and `"preview"` remain as explicit choices for smaller files. This was #15's first complaint ("blown up thumbnails") finally applied everywhere.

## [v1.12.6] - 2026-09-01

### Changed
- **The mixed-stories gate no longer stops whole albums.** Exporting an album is the user's own request, whatever it holds, so `album_id` exports skip the gate introduced in 1.12.5; only hand-picked `asset_ids` selections with videos more than 90 days apart ask for confirmation, and `confirm=true` is meant to be passed only when the user asked for the mix.

## [v1.12.5] - 2026-09-01

### Changed
- **Albums export oldest to newest.** Immich returns albums newest first, and the PDF used to keep that: frame strips told the story forward while the photos ran backward. Album exports now read chronologically, like the frames; `order` ('oldest', 'newest', 'given') overrides, and explicit `asset_ids` keep the order you passed.

### Added
- **Unrelated videos never mix silently.** Two or more videos further apart than 90 days look like different stories, and one PDF tells one story: `export_pdf` answers with `confirm_required` (reason, the videos and their dates) instead of exporting. The model must ask the user and either split into one export per story or call again with `confirm=true`. Same pattern as the video-frames token gate.

## [v1.12.4] - 2026-09-01

### Changed
- **The Places map comes out by default when the assets carry GPS.** A Places page with a bare table and no map served nobody; if there is GPS, everything shows. `map=false` skips the tile fetch (tile.openstreetmap.org stays the only third-party call) for anyone who wants the export fully local, and assets without GPS simply keep the table, with no warning noise.

## [v1.12.3] - 2026-09-01

### Added
- **`videos_position` in `export_pdf`**: where the video pages (the frame strip in `detail`, the frame pages in `photobook`) go, `"mixed"` with the photos in the general order (default, the previous behaviour), `"first"` or `"last"`. Offered in `get_export_preview`'s options, so the model asks instead of always dropping the video at the end.

## [v1.12.2] - 2026-09-01

### Added
- **`footer` in `export_pdf`**: `"full"` (plugin name, server and page number, the previous behaviour and still the default), `"pages"` (just the page number) or `"none"`, a print-ready photobook can now have a clean bottom edge.
- **`header` in `export_pdf`**: repeats the title at the top of every page except the cover; off by default. Both switches appear in `get_export_preview`'s options, so the model offers them when asking how you want your PDF.

### Fixed
- **The Places map centres on the photos now.** A single location used to land wherever it fell inside its map tile, corners included; the map is stitched with a tile of margin and cropped so the points sit in the middle of the image.

## [v1.12.1] - 2026-08-31

### Fixed
- **Fresh installs via `scripts/setup-mcp.sh` crashed on import** (#16): `src/requirements.txt` allowed the new mcp 2.x SDK, where `FastMCP` was renamed and the 1.x import fails. The file now carries the same `mcp>=1.9.0,<2.0` bound `pyproject.toml` always had (the pip/uvx route was never affected), and a test keeps both dependency lists identical from now on.

## [v1.12.0] - 2026-08-31

### Added
- **Photobook: one full page per chosen video frame**: with `layout="photobook"`, a video with several extracted frames unfolds into one full page per frame, each with its timestamp in the metadata line, instead of a single page with a thumbnail strip. Photos and single-frame videos keep the one-page look. Asked for in #15 ("full frames like photos"). The `detail` layout keeps the compact frame strip with timestamps.
- **`frame_captions` in `export_pdf`**: `{asset_id: [text, ...]}`, one caption per chosen frame in `frame_times` order; the photobook prints each caption on its frame's page. Without it, the asset caption opens the sequence on the first frame page.
- **Optional front matter**: `cover`, `index` and `places` booleans in `export_pdf` (all default true) turn each opening page off, a print-ready photobook can now be bare pages only.
- **`options` in `get_export_preview`**: the preview now lists every `export_pdf` choice with its default, so the model can ask the user how they want their PDF (layout, cover pages, video moments, captions) before building it, or skip straight to defaults when the user already said.

## [v1.11.0] - 2026-08-31

### Added
- **Contact sheets**: `get_video_frames(..., sheet=true)` packs the frames into grid images (30 per sheet, the timestamp burned under each), so skimming a long video costs one or two images instead of dozens, and needs no confirmation.
- **`language` in `export_pdf`**: `"es"` prints the fixed page labels (Índice, Lugares, Cámara, página n/n) in Spanish; captions stay as written. English remains the default.
- **`--version`**: `immich-photo-manager --version` prints the installed version, which a uvx environment could not answer before.

### Fixed
- Photobook pages centre a landscape image vertically instead of leaving the bottom half of the page empty.

## [v1.10.0] - 2026-08-31

### Added
- **`frame_times` in `export_pdf`**: `{asset_id: [seconds]}` cuts a video's PDF frames at exact moments instead of an even spread, so the page carries the representative frame the model chose after watching, not the blind middle of the clip. Wins over `frames_per_video`/`frame_interval` for the listed videos. Asked for in #15 ("extract a representative frame").

## [v1.9.0] - 2026-08-31

### Added
- **`image_size="original"` in `export_pdf`**: photos go in at the stored file's quality, re-encoded to at most 3000px on the long side (A4 print territory) with EXIF rotation applied. A format the server cannot decode (some HEIC, RAW) falls back to the preview with a note in `warnings`. Asked for in #15 ("the actual photos, not blown up thumbnails").
- **Live Photos count once**: the motion clip a still points at through `livePhotoVideoId` is folded into its photo in `get_export_preview` and `export_pdf`, with a note. Asked for in #15.

## [v1.8.0] - 2026-08-31

### Added
- **`layout="photobook"` in `export_pdf`**: one asset per page, the image as large as the page allows, fitted without cropping (letterbox, never a crop that cuts off edges), one metadata line and the caption under it. With `frames_per_video=1` a video reads like a photo. Asked for in #15 for a car-spotting photobook.
- **`frame_size` in `export_pdf`**: size of the video frames inside the PDF. `"auto"` (default) uses preview quality (1440px) up to 4 frames per video and thumbnail (250px) above; `"preview"` and `"thumbnail"` force it. Before, frames in the PDF were always 250px.

### Fixed
- **Vertical phone videos came out sideways** in the PyAV frames (`get_video_frames` and the PDF): phones store the video rotated with a display-rotation flag, which PyAV decodes but does not apply. Frames now honour the flag, matching ffmpeg's behavior; verified against ffmpeg's auto-rotation on both Immich versions. Reported in #15.

## [v1.7.1] - 2026-08-28

### Changed
- **PyAV and fpdf2 are dependencies of the package.** `pip install immich-photo-manager` (or `uvx immich-photo-manager`) now brings video frames and PDF export with it; nothing extra to install, one line in the client config. The `[video]`, `[pdf]` and `[all]` extras still exist, empty, so commands copied from the 1.6.0 and 1.7.0 docs keep working. Plugin route: `pip3 install -r src/requirements.txt` after pulling.

## [v1.7.0] - 2026-08-28

### Added
- **`export_pdf(album_id / asset_ids, captions, layout, frames_per_video, frame_interval, image_size, map, ...)`** builds a PDF (cover, index with links, places table with an optional OpenStreetMap map, one detail page per asset or a six-per-page grid, video frames laid out four per row with timestamps, footer on every page) from an album or a list of assets, on the machine running the server. Immich metadata (date, place, camera, people, tags) is always included; `captions` add the model's own description of each asset. The file is never sent anywhere unless `return_base64=true`. Needs `pip install immich-photo-manager[pdf]`.
- **`get_export_preview(album_id / asset_ids, limit)`**, the read-only look-before-you-leap step: lists what `export_pdf` would include (id, type, filename, date, place, people, video duration) without looking at a single image.
- **`album-report` skill**: a report workflow that previews an album or selection, looks at the photos and video frames, writes one caption per asset, and calls `export_pdf` to produce the PDF.
- **`start` / `end` / `interval` / `confirm` on `get_video_frames` / `get_video_frames_json`**: a video can now be watched by segment (`start`/`end` in seconds) or at a fixed cadence (`interval`, down to one frame per second) instead of only evenly spaced over the whole clip.
- **Extras `[pdf]` and `[all]`** in `pyproject.toml` (`fpdf2` for PDF export; `[all]` installs both `[video]` and `[pdf]`).
- **Immich 2.7.5 compatibility**: `POST /search/metadata` silently ignores the `ids` filter on that version and returns unrelated assets instead. Assets requested by id now fall back to `GET /assets/{id}` per id for anything not found in the `/search/metadata` response, so `export_pdf`/`get_export_preview` with `asset_ids` work the same on 2.7.5 and 3.x.

### Changed
- **Video frame cap raised from 12 to 120 per call.** Above 12 frames, `get_video_frames`/`get_video_frames_json` no longer extract automatically: they return `{confirm_required: true, frames_planned, estimated_tokens, ...}` and wait for a call with `confirm=true`, so a large request is never made without the user seeing its cost first.
- **Numeric video durations are read as milliseconds** (Immich's `duration` field), rather than assumed to already be seconds.

## [v1.6.0] - 2026-08-26

### Added
- **`get_video_frames(asset_id, count=6, size)`** returns evenly spaced frames of a video as image blocks, so a model can look at a clip frame by frame (issue #15). Immich only keeps one poster thumbnail per video; the plugin downloads the file through `GET /assets/{id}/video/playback` and decodes the frames locally with PyAV (optional extra `pip install immich-photo-manager[video]`) or `ffmpeg` on PATH, and says which to install when neither is present. `count` is capped at 12; every frame is one image for the model.
- **`get_video_frames_json`**, the base64 + timestamps twin for HTML galleries and skills.
- Live harness checks for both tools against `clip.mp4` on Immich 2.7.5 and 3.1.0. 55 tools.

## [v1.5.3] - 2026-08-25

### Added
- **`get_album` returns an `assets` array** (id, filename, type, date, recognized people) so "who appears in this album / which photos show the same person" is answered in one call, on Immich 2.x and 3.x alike (album contents are now always read through `POST /search/metadata` with `withPeople`, since the 2.x inline list carries no people and 3.x has no inline list).
- **`get_duplicates(album_id=...)`** scopes ML duplicate groups to an album and reports which assets of each group are inside/outside it. The tool now states explicitly that "duplicates" means the same picture, not the same person.

## [v1.5.2] - 2026-08-25

Every tool was exercised over the MCP protocol against live Immich 2.7.5 and 3.1.0 instances. Five defects surfaced; all are fixed and covered by tests.

### Fixed
- **`list_assets(is_trashed=true)`** returned the *active* library, Immich's search has no `isTrashed` filter, so it was silently ignored. Trashed assets are now selected with `withDeleted` + `trashedAfter`.
- **`resolve_duplicates`** sent the wrong body (bare list, `assetIds`/`trashIds`) so nothing was trashed. Now sends `{"groups": [{duplicateId, keepAssetIds, trashAssetIds}]}` as `POST /duplicates/resolve` expects (Immich ≥ 2.6), still accepts the legacy keys, and falls back to trash + un-flag on older servers.
- **`reassign_face`** had the person and face ids swapped (`PUT /faces/{personId}` with `{"id": faceId}`), so the reassignment never happened.
- **`update_credentials`** validated the new key against `/server/ping`, which needs no auth, so a wrong key was accepted and persisted. It now validates with `/users/me` (a 403 from a scoped key still counts as valid).
- **`update_tag`** claimed to rename tags; Immich's API only updates the color. Passing `name` now returns a clear error with the create/retag/delete workaround.

## [v1.5.1] - 2026-08-25

### Fixed
- **Album contents on Immich 3.x**: Immich 3.0 removed the `assets` list from `GET /albums/{id}`, so `get_album`, `get_album_thumbnails`, `get_album_images` and `rotate_assets(album_id=...)` returned an empty album on 3.x servers. They now fall back to `POST /search/metadata` (`albumIds`, paginated), which works on 2.x and 3.x. New client method `get_album_assets`. 6 regression tests.

## [v1.5.0] - 2026-08-25

### Added
- **Image-block thumbnail tools**: `get_asset_image`, `get_album_images`, `get_images_batch` return MCP `ImageContent` for clients that render images inline (Open WebUI, Claude Desktop). Additive: the existing `get_*_thumbnail(s)` tools keep returning base64 JSON (the default the skills embed into HTML galleries). Tool count 50 → 53 ([#13](https://github.com/drolosoft/immich-photo-manager/pull/13), idea from @developersorli).
- **Docker deployment**: `Dockerfile`, `docker-compose.yml`, `.dockerignore` for a local build (no registry), plus TrueNAS SCALE / Open WebUI docs in `GETTING-STARTED.md` ([#12](https://github.com/drolosoft/immich-photo-manager/pull/12), thanks @developersorli).
- **`--transport` CLI flag** (`stdio`/`http`) with precedence CLI > `MCP_TRANSPORT` env > default.
- **`start-mcp.sh.example`** launch template; `start-mcp.sh` is git-ignored (holds real credentials).

### Changed
- **`MCP_ALLOWED_HOSTS`** accepts a bare host/IP, a `:*` wildcard is appended for portless entries, since the `Host` header always carries a port.

### Fixed
- **Preview thumbnails** use `thumbnail?size=preview` (Immich 3.x removed the dedicated `/preview` route). Return shape unchanged.
- **Startup logs**: silence the harmless pydantic-settings `IncompleteFieldDefinitionWarning`.

## [v1.4.0] - 2026-07-27

### Fixed
- **`update_credentials`** now validates and hot-swaps exactly the credentials it was given. Previously, once a `config.json` existed (any prior rotation), the on-disk credentials silently took precedence and the tool "successfully" re-applied the old key.
- **`rotate_assets`** preserves non-rotation edits (crop, mirror). Previously a cumulative 360° deleted *all* edits and every rotation replaced the full edit list. A failure reading current edits now fails that asset instead of silently resetting the angle (404 still means "no edits yet").
- **Startup diagnostics go to stderr**: the stdio transport's stdout stays pure JSON-RPC even when Immich is unreachable.
- **`scripts/setup-mcp.sh`** passes the server URL and API key to Python via environment variables instead of interpolating them into code and JSON (a quote in the key could execute arbitrary code); the key is read without terminal echo and the final connection test can no longer abort the setup.
- **Install instructions**: `claude plugin marketplace add ./` (the bare `.` was rejected as an invalid marketplace source) and the `setup-mcp.sh` step is now documented ([#5](https://github.com/drolosoft/immich-photo-manager/pull/5), thanks @tclancy).

### Added
- **`MCP_ALLOWED_HOSTS`**: comma-separated extra `Host` values accepted in HTTP mode, so the server works behind a reverse proxy that forwards a public domain (previously `421 Misdirected Request`). Additive and opt-in: DNS-rebinding protection stays on, localhost stays allowed, and unset means unchanged behavior ([#4](https://github.com/drolosoft/immich-photo-manager/pull/4), thanks @bradhgq).
- **Offline test suite** (`pytest`, 13 tests) covering credential rotation, edit-preserving rotation, transport hygiene, and setup-script safety, runs without an Immich instance.
- **CI**: lint + tests on every push/PR (Python 3.10 & 3.13), and a tag-triggered release workflow that gates on tests, guards the sdist contents, publishes to PyPI (trusted publishing), and attaches artifacts to the GitHub release.

### Changed
- **`mcp` minimum raised to `1.9`**: the `MCP_ALLOWED_HOSTS` feature passes `transport_security` to `FastMCP`, an argument only present since mcp 1.9; the old `>=1.0.0` floor could resolve a version that crashes at startup ([#6](https://github.com/drolosoft/immich-photo-manager/pull/6)).

## [v1.3.1] - 2026-07-12

### Security
- **PyPI sdist** now ships only the package sources (`src/immich_mcp_server`, README, LICENSE, SECURITY.md) instead of the full working tree.
- **HTTP transport** binds to `127.0.0.1` by default (`MCP_HOST` to override), first tagged release carrying this hardening.
- **Dependencies** are version-capped (`httpx<1.0`, `mcp<2.0`, `uvicorn<1.0`).

### Added
- **uvx entry point**: `uvx immich-photo-manager` runs the server directly ([#3](https://github.com/drolosoft/immich-photo-manager/pull/3), thanks @kirel).
- **`__version__`** in `immich_mcp_server` and this CHANGELOG.

### Changed
- **Version and counts synced** across plugin.json, marketplace.json, SECURITY.md, and docs, 50 MCP tools, 12 skills, one version everywhere.

### Removed
- **Internal maintenance files** (`_commit-and-rebuild.sh`, `WORKFLOW.md`, `.claude/context/`) no longer tracked in the repo.

## [v1.3.0] - 2026-05-18

### Added
- **Tags (7 tools)**: `list_tags`, `get_tag`, `create_tag`, `update_tag`, `delete_tag`, `tag_assets`, `untag_assets`.
- **Upload**: `upload_asset` (25 MB limit, extension filter, optional album).
- **Asset listing**: `list_assets` with favorite/archived/trashed/type filters.
- **Shared links CRUD**: `get_shared_link`, `update_shared_link`, `delete_shared_link`.
- **Bulk rotation**: `rotate_assets` / `revert_asset_edits` (non-destructive, accumulates, revertible).

Total: **50 MCP tools**.

### Fixed
- `list_assets` uses `POST /search/metadata` (GET `/assets` returns 404 on Immich v2.7).
- QA audit fixes, Linux compatibility, symlink checks, empty-input validation, dedup collision handling.

## [v1.2.0] - 2026-04-26

### Added
- **People & Faces (8 tools)**: list, get, update, merge, search, thumbnails, asset faces, face reassignment.
- **Trash & deletion (4 tools)**: trash, empty, restore.
- **Duplicates (2 tools)**: `get_duplicates`, `resolve_duplicates` via Immich's built-in detection.

Total: 36 MCP tools.

## [v1.1.0] - 2026-04-16

### Added
- **`update_asset_metadata`**: native metadata repair: timestamps, GPS inference from neighbors, timezone correction, descriptions, ratings.

Total: 22 MCP tools.

## [v1.0.0] - 2026-04-14

First stable release: 21 MCP tools, 11 skills, 5 slash commands, interactive HTML galleries with base64-embedded thumbnails, Claude Code plugin + any-MCP-client support.

---

[v2.0.16]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.16
[v2.0.15]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.15
[v2.0.14]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.14
[v2.0.13]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.13
[v2.0.12]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.12
[v2.0.11]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.11
[v2.0.10]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.10
[v2.0.9]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.9
[v2.0.8]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.8
[v2.0.7]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.7
[v2.0.6]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.6
[v2.0.5]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.5
[v2.0.4]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.4
[v2.0.3]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.3
[v2.0.2]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.2
[v2.0.1]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.1
[v2.0.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v2.0.0
[v1.12.8]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.8
[v1.12.7]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.7
[v1.12.6]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.6
[v1.12.5]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.5
[v1.12.4]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.4
[v1.12.3]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.3
[v1.12.2]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.2
[v1.12.1]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.1
[v1.12.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.12.0
[v1.11.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.11.0
[v1.10.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.10.0
[v1.9.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.9.0
[v1.8.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.8.0
[v1.7.1]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.7.1
[v1.7.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.7.0
[v1.6.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.6.0
[v1.5.3]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.5.3
[v1.5.2]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.5.2
[v1.5.1]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.5.1
[v1.5.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.5.0
[v1.4.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.4.0
[v1.3.1]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.3.1
[v1.3.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.3.0
[v1.2.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.2.0
[v1.1.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.1.0
[v1.0.0]: https://github.com/drolosoft/immich-photo-manager/releases/tag/v1.0.0
