from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Optional

STATE_FILE = "story_bible.json"


@dataclass
class Character:
    name: str
    description: str
    role: str  # protagonist | antagonist | supporting
    visual: str = ""  # 漫画用の外見設定（英語。画像生成プロンプトに使用）


@dataclass
class Foreshadow:
    hint: str
    planted_in_chapter: int
    resolved_in_chapter: int


@dataclass
class ChapterOutline:
    chapter: int
    title: str
    summary: str
    foreshadow_indices: list[int] = field(default_factory=list)


@dataclass
class Chapter:
    number: int
    title: str
    content: str


@dataclass
class Dialogue:
    speaker: str
    text: str


@dataclass
class Panel:
    scene: str  # 画像生成用の場面描写（英語）
    shot: str = "medium shot"
    characters: list[str] = field(default_factory=list)
    dialogues: list[Dialogue] = field(default_factory=list)
    narration: str = ""
    image_path: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> Panel:
        return cls(
            scene=d["scene"],
            shot=d.get("shot", "medium shot"),
            characters=d.get("characters", []),
            dialogues=[Dialogue(**x) for x in d.get("dialogues", [])],
            narration=d.get("narration", ""),
            image_path=d.get("image_path", ""),
        )


@dataclass
class MangaPage:
    number: int
    panels: list[Panel] = field(default_factory=list)
    image_path: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> MangaPage:
        return cls(
            number=d["number"],
            panels=[Panel.from_dict(p) for p in d.get("panels", [])],
            image_path=d.get("image_path", ""),
        )


@dataclass
class StoryBible:
    genre: str
    premise: str
    num_chapters: int
    title: str = ""
    world_notes: str = ""
    characters: list[Character] = field(default_factory=list)
    foreshadows: list[Foreshadow] = field(default_factory=list)
    outline: list[ChapterOutline] = field(default_factory=list)
    chapters: dict[str, Chapter] = field(default_factory=dict)
    art_style: str = ""
    manga: dict[str, list[MangaPage]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "genre": self.genre,
            "premise": self.premise,
            "num_chapters": self.num_chapters,
            "title": self.title,
            "world_notes": self.world_notes,
            "characters": [asdict(c) for c in self.characters],
            "foreshadows": [asdict(f) for f in self.foreshadows],
            "outline": [asdict(o) for o in self.outline],
            "chapters": {k: asdict(v) for k, v in self.chapters.items()},
            "art_style": self.art_style,
            "manga": {k: [asdict(p) for p in v] for k, v in self.manga.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> StoryBible:
        bible = cls(
            genre=data["genre"],
            premise=data["premise"],
            num_chapters=data["num_chapters"],
            title=data.get("title", ""),
            world_notes=data.get("world_notes", ""),
        )
        bible.characters = [Character(**c) for c in data.get("characters", [])]
        bible.foreshadows = [Foreshadow(**f) for f in data.get("foreshadows", [])]
        bible.outline = [
            ChapterOutline(
                chapter=o["chapter"],
                title=o["title"],
                summary=o["summary"],
                foreshadow_indices=o.get("foreshadow_indices", []),
            )
            for o in data.get("outline", [])
        ]
        bible.chapters = {k: Chapter(**v) for k, v in data.get("chapters", {}).items()}
        bible.art_style = data.get("art_style", "")
        bible.manga = {
            k: [MangaPage.from_dict(p) for p in v] for k, v in data.get("manga", {}).items()
        }
        return bible

    def save(self, path: str = STATE_FILE) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str = STATE_FILE) -> Optional[StoryBible]:
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return cls.from_dict(json.load(f))
