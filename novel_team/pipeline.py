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


def manga_pipeline(
    bible: StoryBible,
    chapter_nums: list[int],
    max_pages: int = 4,
    quality: str = "medium",
    style: str = "",
    font_path: str | None = None,
    out_root: str = "manga",
    redo_storyboard: bool = False,
) -> None:
    """執筆済みの章を漫画化する。

    CharacterDesignAgent(Claude) → StoryboardAgent(Claude) → 画像生成(OpenAI) → 組版(Pillow)
    """
    import openai

    from manga_agents import CharacterDesignAgent, StoryboardAgent
    from manga_render import IMAGE_MODEL, render_page

    client = anthropic.Anthropic()
    oai = openai.OpenAI()

    if not bible.art_style or any(not c.visual for c in bible.characters) or style:
        print("[ CharacterDesignAgent ] 画風とキャラクターデザインを決定中...")
        CharacterDesignAgent().run(bible, client, style_hint=style)
        print(f"  画風: {bible.art_style}\n")
        bible.save()

    storyboarder = StoryboardAgent()
    for num in chapter_nums:
        chapter = bible.chapters.get(str(num))
        if chapter is None:
            print(f"第{num}章は未執筆です。先に 'write' を実行してください。スキップします。")
            continue

        key = str(num)
        if redo_storyboard or key not in bible.manga:
            print(f"[ StoryboardAgent ] 第{num}章「{chapter.title}」のネームを作成中...")
            bible.manga[key] = storyboarder.run(bible, chapter, client, max_pages=max_pages)
            bible.save()
        pages = bible.manga[key]
        print(f"  {len(pages)}ページ / {sum(len(p.panels) for p in pages)}コマ\n")

        out_dir = f"{out_root}/chapter{num:02d}"
        for page in pages:
            print(f"[ 画像生成: {IMAGE_MODEL} ] 第{num}章 {page.number}ページ目")
            path = render_page(bible, page, out_dir, oai, quality=quality, font_path=font_path)
            bible.save()
            print(f"  保存 → {path}\n")
