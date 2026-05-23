from __future__ import annotations

import anthropic

from agents import OutlineAgent, WorldBuilderAgent, WriterAgent
from models import Chapter, StoryBible


def init_pipeline(bible: StoryBible) -> None:
    """WorldBuilderAgent → OutlineAgent の順に実行して story_bible を構築する。"""
    client = anthropic.Anthropic()

    print("[ WorldBuilderAgent ] 世界・キャラクター・伏線を生成中...")
    WorldBuilderAgent().run(bible, client)
    print(f"  タイトル : {bible.title}")
    print(f"  登場人物 : {len(bible.characters)}人")
    print(f"  伏線     : {len(bible.foreshadows)}本\n")

    print("[ OutlineAgent ] 全章アウトラインを生成中...")
    OutlineAgent().run(bible, client)
    print(f"  {len(bible.outline)}章分のアウトラインを作成\n")


def write_pipeline(bible: StoryBible, chapter_nums: list[int]) -> None:
    """WriterAgent を使って指定章を順に執筆し、都度 story_bible へ保存する。"""
    client = anthropic.Anthropic()
    writer = WriterAgent()
    outline_map = {o.chapter: o for o in bible.outline}

    for num in chapter_nums:
        if str(num) in bible.chapters:
            print(f"第{num}章はすでに執筆済みです。スキップします。")
            continue

        outline = outline_map.get(num)
        if outline is None:
            print(f"第{num}章のアウトラインが見つかりません。スキップします。")
            continue

        print(f"\n[ WriterAgent ] 第{num}章「{outline.title}」を執筆中...\n")
        content = writer.run(bible, outline, client)
        print(f"\n\n  完了 — {len(content)}文字\n")

        bible.chapters[str(num)] = Chapter(number=num, title=outline.title, content=content)
        bible.save()
        print(f"  保存済み → story_bible.json")
