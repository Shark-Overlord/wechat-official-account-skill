#!/usr/bin/env python3
"""Select a saved WeChat article template from the local template catalog."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_TEMPLATE_DIR = SCRIPT_DIR.parent / "assets" / "templates"


def tokenize(text: str) -> set[str]:
    text = (text or "").lower()
    chunks = re.split(r"[\s,，;；、。.!?？!：:|/\\()\[\]{}<>\"'`]+", text)
    tokens = {chunk for chunk in chunks if chunk}
    for keyword in [
        "ai",
        "人工智能",
        "工作流",
        "效率",
        "教程",
        "指南",
        "清单",
        "方法论",
        "观点",
        "商业",
        "科技",
        "技术",
        "测评",
        "复盘",
        "生活",
        "工具",
        "产品",
    ]:
        if keyword in text:
            tokens.add(keyword)
    return tokens


def load_records(template_dir: Path) -> list[dict]:
    index = template_dir / "index.json"
    if not index.exists():
        raise FileNotFoundError(f"Template index not found: {index}")
    data = json.loads(index.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return [data]
    return data


def score_record(record: dict, query_tokens: set[str], content_type: str, tags: set[str]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    record_tags = set(record.get("tags") or [])
    record_types = set(record.get("content_types") or [])
    searchable = tokenize(
        " ".join(
            [
                str(record.get("name") or ""),
                str(record.get("description") or ""),
                str(record.get("tone") or ""),
                str(record.get("best_for") or ""),
                " ".join(record_tags),
                " ".join(record_types),
            ]
        )
    )

    tag_hits = tags & record_tags
    if tag_hits:
        score += 12 * len(tag_hits)
        reasons.append("tag:" + ",".join(sorted(tag_hits)))

    if content_type and content_type in record_types:
        score += 25
        reasons.append("content_type:" + content_type)
    elif content_type and content_type in searchable:
        score += 10
        reasons.append("content_keyword:" + content_type)

    query_hits = query_tokens & searchable
    if query_hits:
        score += 4 * len(query_hits)
        reasons.append("query:" + ",".join(sorted(query_hits)[:8]))

    if record.get("is_default"):
        score += 2
        reasons.append("default")
    return score, reasons


def main() -> int:
    parser = argparse.ArgumentParser(description="Select a WeChat template by title, summary, content type, and tags.")
    parser.add_argument("--title", default="", help="Article title.")
    parser.add_argument("--summary", default="", help="Article summary or short brief.")
    parser.add_argument("--content-type", default="", help="Expected content type, e.g. 教程,观点评论,产品测评.")
    parser.add_argument("--tags", default="", help="Comma-separated desired tags.")
    parser.add_argument("--default", action="store_true", help="Return the default template directly.")
    parser.add_argument("--template-dir", default=str(DEFAULT_TEMPLATE_DIR))
    parser.add_argument("--json", action="store_true", help="Print JSON result.")
    args = parser.parse_args()

    template_dir = Path(args.template_dir)
    records = load_records(template_dir)
    if not records:
        raise SystemExit("No templates found.")

    if args.default:
        chosen = next((record for record in records if record.get("is_default")), records[0])
        result = {"selected": chosen, "score": 0, "reasons": ["default requested"]}
    else:
        query_tokens = tokenize(args.title + " " + args.summary + " " + args.content_type)
        tags = {part.strip() for part in re.split(r"[,，;；、]+", args.tags) if part.strip()}
        ranked = []
        for record in records:
            score, reasons = score_record(record, query_tokens, args.content_type, tags)
            ranked.append((score, reasons, record))
        ranked.sort(key=lambda item: (item[0], bool(item[2].get("is_default"))), reverse=True)
        score, reasons, chosen = ranked[0]
        result = {"selected": chosen, "score": score, "reasons": reasons}

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        selected = result["selected"]
        print(f"Selected: {selected.get('name')} ({selected.get('id')})")
        print(f"Score: {result['score']}")
        print(f"Reasons: {', '.join(result['reasons'])}")
        print(f"Template: {selected.get('template_path')}")
        print(f"Preview: {selected.get('preview_path')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
