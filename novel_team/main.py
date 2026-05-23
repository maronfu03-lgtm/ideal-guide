import argparse
import os
import sys

from models import STATE_FILE, StoryBible
from pipeline import init_pipeline, write_pipeline


def cmd_init(args: argparse.Namespace) -> None:
    bible = StoryBible(
        genre=args.genre,
        premise=args.premise,
        num_chapters=args.chapters,
    )
    init_pipeline(bible)
    bible.save()
    print(f"\n初期化完了 → {STATE_FILE}")


def cmd_write(args: argparse.Namespace) -> None:
    bible = StoryBible.load()
    if bible is None:
        print(f"エラー: {STATE_FILE} が見つかりません。先に 'init' を実行してください。")
        sys.exit(1)

    chapter_nums = (
        [o.chapter for o in bible.outline] if args.all else [args.chapter]
    )
    write_pipeline(bible, chapter_nums)


def cmd_export(args: argparse.Namespace) -> None:
    bible = StoryBible.load()
    if bible is None:
        print(f"エラー: {STATE_FILE} が見つかりません。")
        sys.exit(1)

    lines = [
        f"# {bible.title}\n",
        f"**ジャンル**: {bible.genre}",
        f"**前提**: {bible.premise}\n",
        "## 登場人物\n",
    ]
    for c in bible.characters:
        lines.append(f"- **{c.name}** ({c.role}): {c.description}")
    lines.append("")

    if bible.foreshadows:
        lines.append("## 伏線一覧\n")
        for f in bible.foreshadows:
            lines.append(
                f"- {f.hint}"
                f"（第{f.planted_in_chapter}章 → 第{f.resolved_in_chapter}章）"
            )
        lines.append("")

    lines.append("## 本文\n")
    for item in bible.outline:
        key = str(item.chapter)
        if key in bible.chapters:
            ch = bible.chapters[key]
            lines += [f"### 第{key}章　{ch.title}\n", ch.content, ""]
        else:
            lines += [f"### 第{key}章　{item.title}\n", "*(未執筆)*\n"]

    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"出力完了 → {args.out}")


def main() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("エラー: ANTHROPIC_API_KEY 環境変数が設定されていません。")
        sys.exit(1)

    parser = argparse.ArgumentParser(description="マルチエージェント小説執筆システム")
    sub = parser.add_subparsers(dest="command")

    p_init = sub.add_parser("init", help="世界構築とアウトラインを生成する")
    p_init.add_argument("--genre", required=True, help="小説のジャンル")
    p_init.add_argument("--premise", required=True, help="前提・あらすじ")
    p_init.add_argument("--chapters", type=int, required=True, help="章数")

    p_write = sub.add_parser("write", help="章を執筆する")
    g = p_write.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="未執筆の全章を執筆する")
    g.add_argument("--chapter", type=int, help="指定した1章を執筆する")

    p_export = sub.add_parser("export", help="Markdownに出力する")
    p_export.add_argument("--out", required=True, help="出力ファイルパス")

    args = parser.parse_args()

    if args.command == "init":
        cmd_init(args)
    elif args.command == "write":
        cmd_write(args)
    elif args.command == "export":
        cmd_export(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
