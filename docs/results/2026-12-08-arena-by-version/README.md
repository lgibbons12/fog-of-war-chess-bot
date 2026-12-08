# NeuMan arena record by version (public API, Dec 8)

These are the public arena games for team NeuMan, counted per submitted version. Used by [`docs/uploads.md`](../../uploads.md) and ADR [0060](../../adr/0060-upload-msf-cd-bc-arena-v12.md).

## Command

The data was fetched from the AJ laptop at about 19:30 UTC on Dec 8. The fetch uses no token:

```
python -I fetch.py games.json
```

`fetch.py` pages through `https://6s890.lids.mit.edu/api/games?white=NeuMan&colors=any` by `nextCursor`. It fetched 976 games, all involving NeuMan. The raw records are in `games.jsonl`, and `by_version.json` holds the per-version counts.

## Findings (verified)

The records count every game the API lists for each version (`whiteVersion` / `blackVersion` of NeuMan), including games against staff and external bots. The API has no rated flag and no Elo.

| Version | W-D-L | Score | Score as White | Score as Black | First game | Last game |
|---|---|---:|---:|---:|---|---|
| v1 | 178-10-636 | 0.222 | 94.5/412 | 88.5/412 | Nov 29 21:43 | Dec 7 04:21 |
| v3 | 13-2-43 | 0.241 | 7.5/29 | 6.5/29 | Dec 7 04:29 | Dec 7 18:04 |
| v6 | 2-0-6 | 0.250 | 1/4 | 1/4 | Dec 7 20:04 | Dec 7 21:18 |
| v7 | 9-0-15 | 0.375 | 4/12 | 5/12 | Dec 7 22:30 | Dec 8 03:32 |
| v9 | 3-0-3 | 0.500 | 2/3 | 1/3 | Dec 8 04:21 | Dec 8 04:27 |
| v10 | 11-1-2 | 0.821 | 5.5/7 | 6/7 | Dec 8 04:45 | Dec 8 07:42 |
| v11 | 30-0-12 | 0.714 | 17/21 | 13/21 | Dec 8 08:17 | Dec 8 17:54 |

- Versions 2, 4, 5 and 8 have no listed games.
- v11 by opponent type:
  - vs students: 24-0-10
  - vs staff: 6-0-0
  - vs external bots: 0-0-2
