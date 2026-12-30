"""A small local index of successful jobs. Deleting the index never touches media."""

import json
from dataclasses import asdict, dataclass, fields
from datetime import datetime

from .config import default_config_dir
from .pipeline import JobResult


@dataclass(frozen=True)
class Entry:
    title: str
    folder: str
    kind: str
    finished: str

    @classmethod
    def from_result(cls, result: JobResult) -> "Entry":
        title = result.directory.name
        metadata = result.audio.with_name(
            result.audio.stem.removesuffix("_audio") + "_metadata.json"
        )
        try:
            record = json.loads(metadata.read_text(encoding="utf-8"))
            title = str(record["source"]["title"] or title)
        except (OSError, KeyError, TypeError, ValueError):
            pass
        kind = "MP4 + MP3" if result.video else "MP3"
        if result.transcript:
            kind += " + TXT"
        return cls(
            title,
            str(result.directory),
            kind,
            datetime.now().strftime("%d %b %Y, %H:%M"),
        )


class History:
    def __init__(self) -> None:
        self.path = default_config_dir() / "history.json"
        self.items: list[Entry] = []
        try:
            records = json.loads(self.path.read_text(encoding="utf-8"))
            keys = {field.name for field in fields(Entry)}
            self.items = [
                Entry(**row)
                for row in records[:200]
                if isinstance(row, dict)
                and row.keys() == keys
                and all(isinstance(value, str) for value in row.values())
            ]
        except (OSError, ValueError, TypeError):
            pass

    def record(self, item: Entry) -> None:
        self.items = [item] + [old for old in self.items if old.folder != item.folder][:199]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps([asdict(e) for e in self.items]), encoding="utf-8")
        temporary.replace(self.path)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
        self.items.clear()
