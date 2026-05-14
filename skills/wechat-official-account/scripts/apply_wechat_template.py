#!/usr/bin/env python3
"""Apply a captured WeChat layout template to formatted article HTML."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_TEMPLATE_DIR = SCRIPT_DIR.parent / "assets" / "templates"
VOID_TAGS = {"br", "hr", "img", "input", "meta", "link"}


def extract_body(source: str) -> str:
    match = re.search(r"(?is)<body\b[^>]*>(.*?)</body>", source)
    if match:
        return match.group(1).strip()
    source = re.sub(r"(?is)<!doctype[^>]*>", "", source)
    source = re.sub(r"(?is)<head\b[^>]*>.*?</head>", "", source)
    source = re.sub(r"(?is)</?html\b[^>]*>", "", source)
    return source.strip()


def resolve_template(value: str) -> Path:
    candidate = Path(value)
    if candidate.exists():
        return candidate
    candidate = DEFAULT_TEMPLATE_DIR / value / "template.json"
    if candidate.exists():
        return candidate
    index_path = DEFAULT_TEMPLATE_DIR / "index.json"
    if index_path.exists():
        try:
            records = json.loads(index_path.read_text(encoding="utf-8"))
            for record in records:
                if value in {record.get("id"), record.get("name")}:
                    path = Path(record.get("template_path", ""))
                    if path.exists():
                        return path
        except Exception:
            pass
    raise FileNotFoundError(f"Template not found: {value}")


def set_style_on_tag(opening_tag: str, style: str) -> str:
    if not style:
        return opening_tag
    tag = re.match(r"<\s*([a-zA-Z0-9]+)", opening_tag).group(1)
    cleaned = re.sub(r"\sstyle\s*=\s*(['\"]).*?\1", "", opening_tag, flags=re.I | re.S)
    if cleaned.endswith("/>"):
        return cleaned[:-2].rstrip() + f' style="{html.escape(style, quote=True)}"/>'
    return cleaned[:-1].rstrip() + f' style="{html.escape(style, quote=True)}">'


def apply_styles(fragment: str, styles: dict[str, str]) -> str:
    first_section_done = False

    def replace_start(match: re.Match[str]) -> str:
        nonlocal first_section_done
        tag = match.group(1).lower()
        opening = match.group(0)
        key = tag
        if tag in {"section", "article"} and not first_section_done:
            first_section_done = True
            key = "container"
        elif tag == "figcaption":
            key = "figcaption"
        elif tag in {"thead", "tbody", "tr"}:
            return opening
        elif tag == "div":
            key = "container" if not first_section_done else ""
            first_section_done = True
        if key and key in styles:
            return set_style_on_tag(opening, styles[key])
        return opening

    fragment = re.sub(r"<\s*([a-zA-Z0-9]+)\b[^>]*>", replace_start, fragment)

    list_style = styles.get("listp")
    if list_style:
        def replace_list_p(match: re.Match[str]) -> str:
            content = match.group(1)
            return f'<p style="{html.escape(list_style, quote=True)}">{content}</p>'

        fragment = re.sub(r'(?is)<p\b[^>]*>\s*((?:•|\d+\.)\s.*?)</p>', lambda m: replace_list_p(m), fragment)
    return fragment


def ensure_container(fragment: str, styles: dict[str, str]) -> str:
    if re.search(r"(?is)<section\b|<article\b", fragment):
        return fragment
    style = html.escape(styles.get("container", ""), quote=True)
    return f'<section style="{style}">\n{fragment}\n</section>'


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply a captured WeChat style template to article HTML.")
    parser.add_argument("--html", required=True, help="Input formatted HTML.")
    parser.add_argument("--template", required=True, help="Template id or path to template.json.")
    parser.add_argument("--output", required=True, help="Output HTML.")
    args = parser.parse_args()

    template_path = resolve_template(args.template)
    template = json.loads(template_path.read_text(encoding="utf-8"))
    styles = template.get("styles", {})
    source = Path(args.html).read_text(encoding="utf-8-sig")
    fragment = extract_body(source)
    fragment = apply_styles(fragment, styles)
    fragment = ensure_container(fragment, styles)
    Path(args.output).write_text(fragment, encoding="utf-8")
    print(f"Applied template: {template.get('name')} ({template.get('id')})")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
