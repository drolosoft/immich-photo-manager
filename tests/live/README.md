# Live tests: every tool against real Immich servers

The unit suite (`pytest`, runs in CI) mocks HTTP. This kit does the opposite: it starts real Immich servers in Docker, fills them with a small library, and drives **every MCP tool over the real MCP protocol**, re-reading state after each write to confirm the effect. It is how v1.5.1 to v1.5.3 were verified against Immich **2.7.5** and **3.1.0** (2026-08-25). Immich **3.4.2** joined on 2026-12-14.

Requirements: Docker, `magick` (ImageMagick), `ffmpeg`, `exiftool`, `uv` or a venv with the package installed.

```sh
cd tests/live
./make-media.sh                                     # synthetic photos + video + 3 public-domain portraits

docker compose -p immich275 -f docker-compose.immich-2.7.5.yml up -d
docker compose -p immich310 -f docker-compose.immich-3.1.0.yml up -d
docker compose -p immich342 -f docker-compose.immich-3.4.2.yml up -d
# wait until http://127.0.0.1:12283/api/server/ping, :13283 and :14283 answer

python bootstrap.py http://127.0.0.1:12283 ./media > creds-2.7.5.json
python bootstrap.py http://127.0.0.1:13283 ./media > creds-3.1.0.json
python bootstrap.py http://127.0.0.1:14283 ./media > creds-3.4.2.json
# give the ML jobs a minute (smart search, faces, duplicates)

python mcp_harness.py creds-2.7.5.json v2 "$(which immich-photo-manager)" ./media
python mcp_harness.py creds-3.1.0.json v3 "$(which immich-photo-manager)" ./media
python mcp_harness.py creds-3.4.2.json v34 "$(which immich-photo-manager)" ./media
```

`stories.py` is the second half of the kit: it drives the PUBLISHED package (any venv's `immich-photo-manager` binary) through realistic stories — know your library, search that finds, memories and stacks, family and sharing, the plugin remembers, bulk and gates — and writes one Markdown transcript per story (tool, arguments, real result, elapsed ms) plus a `summary.json`. The demo pages under `doc/demos/` are written from those transcripts. Usage: `python3 tests/live/stories.py <creds.json> <v2|v3> <binary> <output dir>`; it leaves the lab as it found it.

Each run prints one line per check and a summary such as `SUMMARY v3: 139/139 checks passed; tools not covered: []` (last full run 2026-12-15: 139/139 on 2.7.5 and 3.1.0, 142/142 on 3.4.2, which adds the tag rename checks). The tag rename was also tried on Immich 3.2.4 and 3.3.6 that day, on two servers with only the Lab Album and no machine learning, so not with the whole harness: it is undone by 3.2.4 at the next metadata read and holds on 3.3.6. The second argument is only a label, except that `v2` tells the harness to expect Immich 2.x. Anything the harness could not exercise is listed, never silently skipped. Faces need at least two recognized people; if a run reports `SKIPPED` for `merge_people`/`reassign_face`, trigger facial recognition in Immich (Administration → Jobs) and rerun. The servers of these runs have the minimum of recognized faces set to 1 (Administration, Machine Learning settings, Facial Recognition), so one photo is enough to create a person.

Tear down with `docker compose -p immich275 -f docker-compose.immich-2.7.5.yml down -v` (same for 3.1.0 and 3.4.2).
