# Live music catalog and queue contract

Placement: `/weiqi/live/`, directly below existing video/footer. APlayer 1.10.1 is vendored in `vendor/` under MIT; no CDN. Only one media element. No relay/publisher/services changes. The root homepage and deleted `/players/` stay unchanged.

## Authorized production content
- `最忧郁且消肿点的歌 → 单曲 → INTERNET ANGEL`, supplied 60.032-second AAC file (`internet-angel.m4a`). “单曲” is the explicitly disclosed default station for one supplied file.
- `其他 → 原背景音乐 → 原背景音乐`, previously supplied 142.976-second background audio, unchanged.
- TFR: empty `stations: []`, status `待导入`. No TFR files have been supplied. This is NOT a complete TFR catalog.

## Import manifest
Edit `music-catalog.json` only with authorized actual content. Structure: `{version:1, tracks:[{id,name,artist,url,duration}], groups:[{id,name,stations:[{id,name,tracks:[canonicalTrackId]}]}], defaultStations:[stationId]}`. IDs are stable and globally unique. Reuse the SAME canonical track ID across stations to deduplicate. URLs must be sanitized relative same-origin audio assets; never publish local source paths, credentials, private archives, original videos or synthetic test content. See `music-import.template.json` (empty, non-production template).

## Queue semantics
- Default selected station: angel; volume 80%; sound OFF. Refresh restores station selection, mode, current track identity, pending order, explicit removals and volume, never autoplay or current position.
- Cross-group selection immediately filters pending tracks and appends newly eligible, globally deduplicated tracks. Surviving manual order is retained. Current track is not interrupted by deselection, and is ineligible for repeating after it ends.
- Removed pending tracks remain excluded through station uncheck/recheck until explicit rebuild. Rebuild resets removals/history and restores all selected pending tracks except current.
- Queue rows support play now, play next, remove, ↑/↓ and desktop drag/drop. Removal never deletes media. Play-now replaces current; play-next places first in visible pending queue and overrides one natural single-repeat. Later manual movement can change that visible priority.
- Sequential: visible queue in order, stop at end. Random: materialize a shuffled visible pending queue, consume without repeat within cycle, new cycle shuffled at exhaustion (avoid immediate repeat when possible). List loop: regenerate selected eligible nonremoved tracks at exhaustion. Single loop: repeat current on natural end only; explicit Next always consumes visible pending queue, stopping if none.
- Errors skip only to remaining visible tracks, bounded by a failure set; exhaustion stops rather than restarting an infinite failing cycle. Rebuild/play gesture permits retry. Autoplay rejection is visible.
- Video resets/reconnects never control music. Existing 30-second image hold, arrival-order decoder, PCM rejection and 15-second viewer polling remain untouched.

## Verification
Queue tests: `/opt/emulator-live/test-music-queue.cjs` via `node --test`.
Browser regression: `/opt/emulator-live/test_music_browser.py` via Python with Playwright; stubs WebSocket before scripts (no production frames or publisher takeover). Checks gesture playback, one audio, selection/reset continuity, remove/rebuild, storage/no autoplay, source correctness through APlayer controls, single/end/manual-next, bounded error, mobile layout, nonzero test-only analyser RMS. Production does not use AudioContext.
