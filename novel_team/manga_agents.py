from __future__ import annotations

import anthropic

from agents import MODEL, _extract_json, _extract_text
from models import Chapter, MangaPage, Panel, StoryBible


class CharacterDesignAgent:
    """登場人物の外見設定（画像生成用・英語）と全体の画風を決める。

    すべてのコマで同じ外見記述を使い回すことで、キャラクターの見た目を揃える。
    """

    _SYSTEM = (
        "あなたは漫画のキャラクターデザイナーです。"
        "小説の設定から、画像生成AIに渡すための具体的で一貫した外見設定を英語で作成します。"
        "必ずJSON形式のみで応答し、余分なテキストは含めないでください。"
    )

    def run(self, bible: StoryBible, client: anthropic.Anthropic, style_hint: str = "") -> None:
        chars_text = "\n".join(
            f"- {c.name} ({c.role}): {c.description}" for c in bible.characters
        )
        prompt = (
            f"タイトル: {bible.title}\n"
            f"ジャンル: {bible.genre}\n"
            f"世界観: {bible.world_notes}\n\n"
            f"登場人物:\n{chars_text}\n\n"
            f"希望する画風: {style_hint or '（おまかせ。ジャンルに合う日本の漫画らしい画風）'}\n\n"
            "以下のJSON形式で出力してください:\n"
            "{\n"
            '  "art_style": "English description of the overall manga art style",\n'
            '  "characters": [\n'
            '    {"name": "登場人物名（入力と完全に同じ表記）", '
            '"visual": "English: age, build, hair color & style, eye color, '
            'face features, signature outfit, accessories"}\n'
            "  ]\n"
            "}\n"
            "visualは毎回同じ人物として描けるよう、髪型・髪色・服装など固定の特徴を具体的に書いてください。"
        )
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            thinking={"type": "adaptive"},
            system=[{"type": "text", "text": self._SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
        )
        data = _extract_json(_extract_text(response.content))
        bible.art_style = data.get("art_style", "") or style_hint
        visuals = {c["name"]: c.get("visual", "") for c in data.get("characters", [])}
        for c in bible.characters:
            if c.name in visuals:
                c.visual = visuals[c.name]


class StoryboardAgent:
    """1章分の本文を漫画のネーム（ページ・コマ割り・セリフ）に変換する。"""

    _SYSTEM = (
        "あなたは経験豊富な漫画のネーム作家です。"
        "小説の章を、読みやすくテンポの良い漫画のコマ割りに再構成します。"
        "必ずJSON形式のみで応答し、余分なテキストは含めないでください。"
    )

    def run(
        self,
        bible: StoryBible,
        chapter: Chapter,
        client: anthropic.Anthropic,
        max_pages: int = 4,
    ) -> list[MangaPage]:
        names = ", ".join(c.name for c in bible.characters)
        prompt = (
            f"タイトル: {bible.title}\n"
            f"登場人物: {names}\n\n"
            f"第{chapter.number}章「{chapter.title}」本文:\n{chapter.content}\n\n"
            f"この章を最大{max_pages}ページの漫画にしてください。1ページは3〜5コマ。\n"
            "以下のJSON形式で出力してください:\n"
            "{\n"
            '  "pages": [\n'
            "    {\n"
            '      "number": 1,\n'
            '      "panels": [\n'
            "        {\n"
            '          "scene": "English visual description of this panel: setting, '
            'action, expressions, lighting. No text or speech bubbles.",\n'
            '          "shot": "close-up | medium shot | wide shot | extreme close-up など",\n'
            '          "characters": ["このコマに登場する人物名（上の表記どおり）"],\n'
            '          "dialogues": [{"speaker": "人物名", "text": "日本語のセリフ（短く）"}],\n'
            '          "narration": "必要ならナレーション（日本語・短く）。不要なら空文字"\n'
            "        }\n"
            "      ]\n"
            "    }\n"
            "  ]\n"
            "}\n"
            "セリフは1コマ最大2つ、各40文字以内に抑えてください。"
        )
        response = client.messages.create(
            model=MODEL,
            max_tokens=8192,
            thinking={"type": "adaptive"},
            system=[{"type": "text", "text": self._SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
        )
        data = _extract_json(_extract_text(response.content))
        pages = []
        for i, p in enumerate(data.get("pages", [])[:max_pages], start=1):
            pages.append(
                MangaPage(number=i, panels=[Panel.from_dict(x) for x in p.get("panels", [])])
            )
        return pages
