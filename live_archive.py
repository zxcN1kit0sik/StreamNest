"""Locate the click within Twitch's currently growing HLS archive."""
from __future__ import annotations

from datetime import datetime
import math


def archive_position(text: str, clicked_at: float) -> tuple[int, float | None]:
    """Return an HLS index and its wall-clock time, keeping the entire first GOP.

    An EVENT playlist grows at the end. Only in this case are positions stable
    between this initial request and FFmpeg's request.
    """
    if not text.lstrip("\ufeff").startswith("#EXTM3U") or "#EXT-X-STREAM-INF:" in text:
        raise ValueError("Не удалось прочитать архив текущего эфира.")
    if "#EXT-X-ENDLIST" in text:
        raise ValueError("Эфир завершён. Скачайте запись по ссылке на видео.")

    event = "#EXT-X-PLAYLIST-TYPE:EVENT" in text
    start = None
    duration = None
    segments = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
            try:
                dt = datetime.fromisoformat(line.partition(":")[2].replace("Z", "+00:00"))
                start = dt.timestamp() if dt.tzinfo else None
            except (OverflowError, OSError, ValueError):
                start = None
        elif line.startswith("#EXTINF:"):
            try:
                duration = float(line.partition(":")[2].split(",")[0])
            except ValueError:
                raise ValueError("Ошибка формата архива Twitch.") from None
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError("В архиве некорректная длительность фрагмента.")
        elif line and not line.startswith("#") and duration is not None:
            segments.append((start, duration))
            if start is not None:
                start += duration
            duration = None

    if not segments:
        raise ValueError("Архив эфира ещё пуст. Попробуйте снова чуть позже.")
    if not event:
        return -1, None
    # Keep the newest published segment if the archive is a few seconds behind.
    # Do not let a wrong local clock start a multi-hour download.
    index = len(segments) - 1
    stamp, length = segments[index]
    if stamp is None or abs(stamp + length - clicked_at) > 90:
        return index, None
    while index and segments[index][0] is not None and segments[index][0] > clicked_at:
        index -= 1
    return index, segments[index][0]
