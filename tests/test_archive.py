import gzip
import json
from datetime import UTC, datetime, timedelta

from nba_picks.collect import ARCHIVED, archive


def test_only_the_last_replies_are_kept(tmp_path):
    folder = tmp_path / "raw" / "odds" / "feed"
    (folder / "2026-12-27").mkdir(parents=True)  # how it used to be kept
    start = datetime(2026, 12, 27, 23, 50, tzinfo=UTC)
    for number in range(ARCHIVED + 5):
        archive(tmp_path, "feed", start + timedelta(minutes=3 * number), {"reply": number})
    kept = sorted(folder.iterdir())
    replies = [json.loads(gzip.decompress(path.read_bytes()))["reply"] for path in kept]
    assert replies == list(range(5, ARCHIVED + 5))
