import argparse
import json
import os
import sys

import anthropic

STATE_FILE = "novel_project.json"
MODEL = "claude-opus-4-7"


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def extract_text(content):
    return "".join(block.text for block in content if block.type == "text")


def extract_json(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if text.endswith("```"):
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


def cmd_init(args):
    client = anthropic.Anthropic()

    system_prompt = (
        "あなたは優れた小説家です。与えられたジャンルと前提から、"
        "魅力的な小説の構成を作成してください。"
        "必ずJSON形式のみで応答し、余分なテキストは含めないでください。"
    )

    user_prompt = (
        f"ジャンル: {args.genre}\n"
        f"前提: {args.premise}\n"
        f"章数: {args.chapters}\n\n"
        "以下のJSON形式で小説の構成を作成してください:\n"
        "{\n"
        '  "title": "小説のタイトル",\n'
        '  "characters": [\n'
        '    {"name": "キャラクター名", "description": "説明"}\n'
        "  ],\n"
        '  "outline": [\n'
        '    {"chapter": 1, "title": "章タイトル", "summary": "あらすじ"}\n'
        "  ]\n"
        "}"
    )

    print("小説の構成を生成中...")

    response = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=[
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[{"role": "user", "content": user_prompt}],
    )

    text = extract_text(response.content)
    data = extract_json(text)

    state = {
        "genre": args.genre,
        "premise": args.premise,
        "num_chapters": args.chapters,
        "title": data["title"],
        "characters": data["characters"],
        "outline": data["outline"],
        "chapters": {},
    }
    save_state(state)

    print(f"\nタイトル: {state['title']}")
    print(f"登場人物: {len(state['characters'])}人")
    print(f"章数: {len(state['outline'])}")
    print(f"\n構成を {STATE_FILE} に保存しました。")


def cmd_write(args):
    state = load_state()
    if not state:
        print("エラー: プロジェクトが初期化されていません。先に 'init' を実行してください。")
        sys.exit(1)

    client = anthropic.Anthropic()

    characters_text = "\n".join(
        f"- {c['name']}: {c['description']}" for c in state["characters"]
    )
    outline_text = "\n".join(
        f"第{o['chapter']}章「{o['title']}」: {o['summary']}"
        for o in state["outline"]
    )

    system_prompt = (
        f"あなたは優れた小説家です。以下の情報に基づいて小説を執筆してください。\n\n"
        f"タイトル: {state['title']}\n"
        f"ジャンル: {state['genre']}\n"
        f"前提: {state['premise']}\n\n"
        f"登場人物:\n{characters_text}\n\n"
        f"全体の構成:\n{outline_text}"
    )

    chapters_to_write = []
    if args.all:
        for item in state["outline"]:
            ch_num = str(item["chapter"])
            if ch_num not in state["chapters"]:
                chapters_to_write.append(item)
    elif args.chapter is not None:
        ch_num = str(args.chapter)
        outline_item = next(
            (o for o in state["outline"] if o["chapter"] == args.chapter), None
        )
        if outline_item is None:
            print(f"エラー: 第{args.chapter}章が見つかりません。")
            sys.exit(1)
        if ch_num in state["chapters"]:
            print(f"第{args.chapter}章はすでに執筆済みです。")
            return
        chapters_to_write.append(outline_item)
    else:
        print("エラー: --all または --chapter を指定してください。")
        sys.exit(1)

    if not chapters_to_write:
        print("すべての章がすでに執筆済みです。")
        return

    for item in chapters_to_write:
        ch_num = item["chapter"]
        ch_title = item["title"]
        ch_summary = item["summary"]

        prev_context = ""
        written_chapters = sorted(state["chapters"].keys(), key=lambda x: int(x))
        recent = written_chapters[-3:] if len(written_chapters) >= 3 else written_chapters
        if recent:
            prev_parts = []
            for prev_ch in recent:
                content = state["chapters"][prev_ch]["content"]
                preview = content[:400] + "..." if len(content) > 400 else content
                prev_parts.append(f"第{prev_ch}章冒頭:\n{preview}")
            prev_context = "\n\n前章までの内容（参考）:\n" + "\n\n".join(prev_parts)

        user_prompt = (
            f"第{ch_num}章「{ch_title}」を執筆してください。\n"
            f"あらすじ: {ch_summary}\n"
            f"{prev_context}\n\n"
            "この章を完全に執筆してください。約2000〜3000文字程度で、"
            "情景描写、心理描写、セリフを含む魅力的な文章にしてください。"
        )

        print(f"\n--- 第{ch_num}章「{ch_title}」を執筆中 ---\n")

        chapter_content = ""
        with client.messages.stream(
            model=MODEL,
            max_tokens=4096,
            system=[
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_prompt}],
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
                chapter_content += text

        print("\n")

        state["chapters"][str(ch_num)] = {
            "title": ch_title,
            "content": chapter_content,
        }
        save_state(state)
        print(f"第{ch_num}章を保存しました。")


def cmd_export(args):
    state = load_state()
    if not state:
        print("エラー: プロジェクトが初期化されていません。")
        sys.exit(1)

    lines = []
    lines.append(f"# {state['title']}\n")
    lines.append(f"**ジャンル**: {state['genre']}")
    lines.append(f"**前提**: {state['premise']}\n")

    lines.append("## 登場人物\n")
    for c in state["characters"]:
        lines.append(f"- **{c['name']}**: {c['description']}")
    lines.append("")

    lines.append("## 本文\n")
    for item in state["outline"]:
        ch_num = str(item["chapter"])
        if ch_num in state["chapters"]:
            ch = state["chapters"][ch_num]
            lines.append(f"### 第{ch_num}章　{ch['title']}\n")
            lines.append(ch["content"])
            lines.append("")
        else:
            lines.append(f"### 第{ch_num}章　{item['title']}\n")
            lines.append("*(未執筆)*\n")

    output = "\n".join(lines)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(output)

    print(f"小説を {args.out} に出力しました。")


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("エラー: ANTHROPIC_API_KEY 環境変数が設定されていません。")
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Claude APIを使った小説執筆ツール")
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser("init", help="小説プロジェクトを初期化する")
    init_parser.add_argument("--genre", required=True, help="小説のジャンル")
    init_parser.add_argument("--premise", required=True, help="小説の前提・あらすじ")
    init_parser.add_argument("--chapters", type=int, required=True, help="章数")

    write_parser = subparsers.add_parser("write", help="章を執筆する")
    write_group = write_parser.add_mutually_exclusive_group(required=True)
    write_group.add_argument("--all", action="store_true", help="すべての未執筆章を執筆する")
    write_group.add_argument("--chapter", type=int, help="指定した章を執筆する")

    export_parser = subparsers.add_parser("export", help="小説をMarkdownに出力する")
    export_parser.add_argument("--out", required=True, help="出力ファイルパス")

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
