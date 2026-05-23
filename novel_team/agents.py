from __future__ import annotations

import json

import anthropic

from models import Chapter, Character, ChapterOutline, Foreshadow, StoryBible

MODEL = "claude-opus-4-7"


def _extract_text(content) -> str:
    return "".join(block.text for block in content if block.type == "text")


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if "```" in text:
            text = text[: text.rfind("```")]
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return json.loads(text[start:end])
        raise


class WorldBuilderAgent:
    """ジャンルと前提からタイトル・世界観・登場人物・伏線を生成する。"""

    _SYSTEM = (
        "あなたは優れた小説世界の設計者です。"
        "与えられたジャンルと前提から、魅力的な世界観、個性的なキャラクター、"
        "そして読者を引き込む伏線を設計してください。"
        "必ずJSON形式のみで応答し、余分なテキストは含めないでください。"
    )

    def run(self, bible: StoryBible, client: anthropic.Anthropic) -> None:
        prompt = (
            f"ジャンル: {bible.genre}\n"
            f"前提: {bible.premise}\n"
            f"章数: {bible.num_chapters}\n\n"
            "以下のJSON形式で出力してください:\n"
            "{\n"
            '  "title": "小説タイトル",\n'
            '  "world_notes": "世界観・設定の説明",\n'
            '  "characters": [\n'
            '    {"name": "名前", "description": "詳細説明", "role": "protagonist"}\n'
            "  ],\n"
            '  "foreshadows": [\n'
            '    {"hint": "伏線の内容", "planted_in_chapter": 1, "resolved_in_chapter": 8}\n'
            "  ]\n"
            "}\n"
            "roleはprotagonist/antagonist/supportingのいずれかを使用してください。"
            f"伏線は{bible.num_chapters}章の物語に合わせて3〜5本設計してください。"
        )

        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=[{"type": "text", "text": self._SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
        )

        data = _extract_json(_extract_text(response.content))
        bible.title = data["title"]
        bible.world_notes = data.get("world_notes", "")
        bible.characters = [Character(**c) for c in data.get("characters", [])]
        bible.foreshadows = [Foreshadow(**f) for f in data.get("foreshadows", [])]


class OutlineAgent:
    """世界観・キャラクターをもとに全章アウトラインを生成する。"""

    _SYSTEM = (
        "あなたは優れた小説の構成家です。"
        "確立された世界観とキャラクターをもとに、伏線の配置を意識しながら"
        "各章のあらすじを設計してください。"
        "必ずJSON形式のみで応答し、余分なテキストは含めないでください。"
    )

    def run(self, bible: StoryBible, client: anthropic.Anthropic) -> None:
        chars_text = "\n".join(
            f"- {c.name} ({c.role}): {c.description}" for c in bible.characters
        )
        fores_text = "\n".join(
            f"{i}. 「{f.hint}」"
            f"（第{f.planted_in_chapter}章で仕込み、第{f.resolved_in_chapter}章で回収）"
            for i, f in enumerate(bible.foreshadows)
        )

        prompt = (
            f"タイトル: {bible.title}\n"
            f"ジャンル: {bible.genre}\n"
            f"前提: {bible.premise}\n"
            f"世界観: {bible.world_notes}\n\n"
            f"登場人物:\n{chars_text}\n\n"
            f"伏線:\n{fores_text}\n\n"
            f"全{bible.num_chapters}章のアウトラインを以下のJSON形式で出力してください:\n"
            "{\n"
            '  "outline": [\n'
            '    {\n'
            '      "chapter": 1,\n'
            '      "title": "章タイトル",\n'
            '      "summary": "この章のあらすじ",\n'
            '      "foreshadow_indices": [0]\n'
            "    }\n"
            "  ]\n"
            "}\n"
            "foreshadow_indicesはその章で仕込む伏線のインデックスリストです（空リストも可）。"
        )

        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=[{"type": "text", "text": self._SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
        )

        data = _extract_json(_extract_text(response.content))
        bible.outline = [
            ChapterOutline(
                chapter=o["chapter"],
                title=o["title"],
                summary=o["summary"],
                foreshadow_indices=o.get("foreshadow_indices", []),
            )
            for o in data.get("outline", [])
        ]


class WriterAgent:
    """1章分の本文をストリーミングで執筆する。"""

    _SYSTEM_TEMPLATE = (
        "あなたは優れた小説家です。以下の世界観・キャラクター・構成に基づいて執筆してください。\n\n"
        "タイトル: {title}\n"
        "ジャンル: {genre}\n"
        "世界観・設定:\n{world_notes}\n\n"
        "登場人物:\n{characters}\n\n"
        "伏線一覧:\n{foreshadows}\n\n"
        "全体構成:\n{outline}"
    )

    def run(
        self,
        bible: StoryBible,
        chapter_outline: ChapterOutline,
        client: anthropic.Anthropic,
    ) -> str:
        chars_text = "\n".join(
            f"- {c.name} ({c.role}): {c.description}" for c in bible.characters
        )
        fores_text = "\n".join(
            f"{i}. {f.hint}" for i, f in enumerate(bible.foreshadows)
        )
        outline_text = "\n".join(
            f"第{o.chapter}章「{o.title}」: {o.summary}" for o in bible.outline
        )

        system_prompt = self._SYSTEM_TEMPLATE.format(
            title=bible.title,
            genre=bible.genre,
            world_notes=bible.world_notes,
            characters=chars_text,
            foreshadows=fores_text,
            outline=outline_text,
        )

        written = sorted(bible.chapters.keys(), key=int)
        prev_context = ""
        if written:
            parts = []
            for k in written[-3:]:
                ch = bible.chapters[k]
                preview = ch.content[:400] + "..." if len(ch.content) > 400 else ch.content
                parts.append(f"第{k}章「{ch.title}」冒頭:\n{preview}")
            prev_context = "\n\n前章までの内容（参考）:\n" + "\n\n".join(parts)

        plant_hints = ""
        if chapter_outline.foreshadow_indices:
            hints = [
                f"- {bible.foreshadows[i].hint}"
                for i in chapter_outline.foreshadow_indices
                if i < len(bible.foreshadows)
            ]
            if hints:
                plant_hints = "\n\nこの章で仕込む伏線:\n" + "\n".join(hints)

        user_prompt = (
            f"第{chapter_outline.chapter}章「{chapter_outline.title}」を執筆してください。\n"
            f"あらすじ: {chapter_outline.summary}"
            f"{plant_hints}"
            f"{prev_context}\n\n"
            "約2000〜3000文字で、情景描写・心理描写・セリフを含む魅力的な文章にしてください。"
        )

        content = ""
        with client.messages.stream(
            model=MODEL,
            max_tokens=4096,
            system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user_prompt}],
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
                content += text

        return content
