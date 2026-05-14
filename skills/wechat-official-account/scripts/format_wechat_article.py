#!/usr/bin/env python3
"""Format Markdown/HTML as WeChat Official Account article HTML."""

from __future__ import annotations

import argparse
import html
import os
import re
import sys
from pathlib import Path


THEME = {
    "root": "font-size:16px;line-height:1.78;color:#2f3437;margin:0 auto;max-width:677px;",
    "h1": "font-size:22px;line-height:1.35;font-weight:700;color:#111;margin:0 0 18px;",
    "h2": "font-size:19px;line-height:1.45;font-weight:700;color:#111;margin:28px 0 12px;padding-left:12px;border-left:4px solid #07c160;",
    "h3": "font-size:17px;line-height:1.5;font-weight:700;color:#111;margin:24px 0 10px;",
    "p": "margin:0 0 14px;",
    "quote": "margin:18px 0;padding:12px 14px;border-left:4px solid #07c160;background:#f6f8f7;color:#4b5563;",
    "ul": "margin:0 0 16px;padding-left:22px;",
    "ol": "margin:0 0 16px;padding-left:22px;",
    "li": "margin:5px 0;",
    "listp": "margin:0 0 10px;padding-left:1.25em;text-indent:-1.25em;",
    "code": "font-family:Consolas,Menlo,monospace;font-size:14px;background:#f5f5f5;border-radius:4px;padding:2px 5px;",
    "pre": "font-family:Consolas,Menlo,monospace;font-size:13px;line-height:1.65;white-space:pre-wrap;background:#f7f7f7;border-radius:6px;padding:12px;margin:16px 0;overflow:auto;",
    "a": "color:#1772d0;text-decoration:none;",
    "figure": "margin:18px 0;text-align:center;",
    "img": "max-width:100%;height:auto;display:block;margin:0 auto;border-radius:6px;",
    "caption": "font-size:13px;line-height:1.6;color:#7a7f85;margin-top:6px;",
    "hr": "border:none;border-top:1px solid #e5e7eb;margin:24px 0;",
    "table": "width:100%;border-collapse:collapse;margin:16px 0;font-size:14px;",
    "th": "border:1px solid #e5e7eb;background:#f6f8f7;padding:8px;text-align:left;font-weight:700;",
    "td": "border:1px solid #e5e7eb;padding:8px;text-align:left;",
}


BLOCK_TAGS = {"p", "blockquote", "ul", "ol", "li", "h1", "h2", "h3", "h4", "pre", "table", "tr", "td", "th", "section", "figure", "figcaption"}
ALLOWED_TAGS = BLOCK_TAGS | {"br", "hr", "img", "a", "strong", "b", "em", "i", "code", "span"}
SELF_CLOSING = {"br", "hr", "img"}


def decode_entities(value: str) -> str:
    return html.unescape(value)


def inline(text: str) -> str:
    placeholders: list[str] = []

    def stash(value: str) -> str:
        placeholders.append(value)
        return f"\x00{len(placeholders) - 1}\x00"

    text = re.sub(r"`([^`\n]+)`", lambda m: stash(f'<code style="{THEME["code"]}">{html.escape(m.group(1))}</code>'), text)
    text = html.escape(text)
    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", lambda m: image_html(decode_entities(m.group(2)), decode_entities(m.group(1))), text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", lambda m: f'<a href="{html.escape(decode_entities(m.group(2)), quote=True)}" style="{THEME["a"]}">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)
    for i, value in enumerate(placeholders):
        text = text.replace(f"\x00{i}\x00", value)
    return text


def image_html(src: str, alt: str = "") -> str:
    safe_src = html.escape(src, quote=True)
    safe_alt = html.escape(alt, quote=True)
    caption = f'<figcaption style="{THEME["caption"]}">{safe_alt}</figcaption>' if safe_alt else ""
    return f'<figure style="{THEME["figure"]}"><img src="{safe_src}" alt="{safe_alt}" style="{THEME["img"]}"/>{caption}</figure>'


def split_table_row(line: str) -> list[str]:
    stripped = line.strip().strip("|")
    return [cell.strip() for cell in stripped.split("|")]


def is_table_separator(line: str) -> bool:
    cells = split_table_row(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells)


def render_table(lines: list[str], start: int) -> tuple[str, int] | None:
    if start + 1 >= len(lines) or "|" not in lines[start] or not is_table_separator(lines[start + 1]):
        return None
    headers = split_table_row(lines[start])
    rows: list[list[str]] = []
    i = start + 2
    while i < len(lines) and "|" in lines[i] and lines[i].strip():
        rows.append(split_table_row(lines[i]))
        i += 1
    header_html = "".join(f'<th style="{THEME["th"]}">{inline(cell)}</th>' for cell in headers)
    body_rows = []
    for row in rows:
        padded = row + [""] * max(0, len(headers) - len(row))
        body_rows.append("<tr>" + "".join(f'<td style="{THEME["td"]}">{inline(cell)}</td>' for cell in padded[: len(headers)]) + "</tr>")
    return f'<table style="{THEME["table"]}"><thead><tr>{header_html}</tr></thead><tbody>{"".join(body_rows)}</tbody></table>', i


def render_markdown(source: str) -> str:
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    paragraph: list[str] = []
    list_type: str | None = None
    in_code = False
    code_lines: list[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            out.append(f'<p style="{THEME["p"]}">{inline(" ".join(paragraph).strip())}</p>')
            paragraph = []

    def close_list() -> None:
        nonlocal list_type
        if list_type:
            out.append(f"</{list_type}>")
            list_type = None

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                code_text = html.escape("\n".join(code_lines))
                out.append(f'<pre style="{THEME["pre"]}"><code>{code_text}</code></pre>')
                in_code = False
                code_lines = []
            else:
                flush_paragraph()
                close_list()
                in_code = True
            i += 1
            continue

        if in_code:
            code_lines.append(line)
            i += 1
            continue

        table = render_table(lines, i)
        if table:
            flush_paragraph()
            close_list()
            out.append(table[0])
            i = table[1]
            continue

        if not stripped:
            flush_paragraph()
            close_list()
            i += 1
            continue

        if re.fullmatch(r"[-*_]{3,}", stripped):
            flush_paragraph()
            close_list()
            out.append(f'<hr style="{THEME["hr"]}"/>')
            i += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            close_list()
            level = min(len(heading.group(1)), 3)
            out.append(f'<h{level} style="{THEME[f"h{level}"]}">{inline(heading.group(2))}</h{level}>')
            i += 1
            continue

        if stripped.startswith(">"):
            flush_paragraph()
            close_list()
            quote_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f'<blockquote style="{THEME["quote"]}"><p style="margin:0;">{inline(" ".join(quote_lines))}</p></blockquote>')
            continue

        bullet = re.match(r"^[-*+]\s+(.+)$", stripped)
        ordered = re.match(r"^\d+[.)]\s+(.+)$", stripped)
        if bullet or ordered:
            flush_paragraph()
            current = "ul" if bullet else "ol"
            close_list()
            item_text = (bullet or ordered).group(1)
            marker = "•" if bullet else re.match(r"^(\d+)[.)]", stripped).group(1) + "."
            out.append(f'<p style="{THEME["listp"]}">{marker} {inline(item_text)}</p>')
            i += 1
            continue

        if re.fullmatch(r"!\[[^\]]*\]\([^)]+\)", stripped):
            flush_paragraph()
            close_list()
            out.append(inline(stripped))
            i += 1
            continue

        paragraph.append(stripped)
        i += 1

    if in_code:
        code_text = html.escape("\n".join(code_lines))
        out.append(f'<pre style="{THEME["pre"]}"><code>{code_text}</code></pre>')
    flush_paragraph()
    close_list()
    return "\n".join(out)


def clean_html_fragment(source: str) -> str:
    source = re.sub(r"(?is)<!doctype[^>]*>", "", source)
    source = re.sub(r"(?is)<(script|style|iframe|object|embed|form|input|button|textarea|select|link|meta)\b[^>]*>.*?</\1>", "", source)
    source = re.sub(r"(?is)<(script|style|iframe|object|embed|form|input|button|textarea|select|link|meta)\b[^>]*/?>", "", source)
    body = re.search(r"(?is)<body\b[^>]*>(.*?)</body>", source)
    if body:
        source = body.group(1)

    def attrs(raw: str) -> dict[str, str]:
        found: dict[str, str] = {}
        for match in re.finditer(r"([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(['\"])(.*?)\2", raw):
            key = match.group(1).lower()
            if key.startswith("on"):
                continue
            found[key] = html.unescape(match.group(3))
        return found

    def tag_repl(match: re.Match[str]) -> str:
        slash, tag, raw_attrs = match.group(1), match.group(2).lower(), match.group(3) or ""
        if tag not in ALLOWED_TAGS:
            return ""
        if slash:
            return "" if tag in SELF_CLOSING else f"</{tag}>"
        parsed = attrs(raw_attrs)
        if tag == "a":
            href = parsed.get("href", "#")
            if href.lower().startswith(("javascript:", "data:")):
                href = "#"
            return f'<a href="{html.escape(href, quote=True)}" style="{THEME["a"]}">'
        if tag == "img":
            src = parsed.get("src", "")
            alt = parsed.get("alt", "")
            if src.lower().startswith("javascript:"):
                src = ""
            return f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}" style="{THEME["img"]}"/>'
        style = ""
        if tag in {"p", "ul", "ol", "li", "pre", "table", "th", "td", "hr"}:
            style = THEME[tag]
        elif tag in {"h1", "h2", "h3"}:
            style = THEME[tag]
        elif tag == "blockquote":
            style = THEME["quote"]
        elif tag == "figure":
            style = THEME["figure"]
        elif tag == "figcaption":
            style = THEME["caption"]
        elif tag == "code":
            style = THEME["code"]
        return f'<{tag} style="{style}">' if style else f"<{tag}>"

    return re.sub(r"<\s*(/?)\s*([a-zA-Z0-9]+)([^>]*)>", tag_repl, source).strip()


def flatten_html_lists(fragment: str) -> str:
    """Replace semantic lists with paragraph markers for WeChat editor stability."""

    def replace_list(match: re.Match[str]) -> str:
        tag = match.group(1).lower()
        inner = match.group(2)
        items = re.findall(r"(?is)<li\b[^>]*>(.*?)</li>", inner)
        if not items:
            return match.group(0)
        parts = []
        for index, item in enumerate(items, 1):
            marker = "•" if tag == "ul" else f"{index}."
            parts.append(f'<p style="{THEME["listp"]}">{marker} {item.strip()}</p>')
        return "\n".join(parts)

    previous = None
    while previous != fragment:
        previous = fragment
        fragment = re.sub(r"(?is)<(ul|ol)\b[^>]*>(.*?)</\1>", replace_list, fragment)
    return fragment


def detect_source(path: Path, text: str, forced: str) -> str:
    if forced != "auto":
        return forced
    if path.suffix.lower() in {".html", ".htm"}:
        return "html"
    return "html" if re.search(r"</?(section|p|h1|h2|div|article|body|html)\b", text, re.I) else "markdown"


def wrap(content: str, title: str | None) -> str:
    parts = [f'<section style="{THEME["root"]}">']
    if title:
        parts.append(f'<h1 style="{THEME["h1"]}">{html.escape(title)}</h1>')
    parts.append(content)
    parts.append("</section>")
    return "\n".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Format Markdown or HTML as WeChat-compatible inline HTML.")
    parser.add_argument("--input", required=True, help="Source Markdown/HTML file.")
    parser.add_argument("--output", help="Output HTML fragment path. Defaults to <input>.wechat.html.")
    parser.add_argument("--title", help="Optional visible title inserted as H1.")
    parser.add_argument("--source", choices=["auto", "markdown", "html"], default="auto")
    args = parser.parse_args()

    source_path = Path(args.input)
    text = source_path.read_text(encoding="utf-8-sig")
    source_type = detect_source(source_path, text, args.source)
    content = render_markdown(text) if source_type == "markdown" else flatten_html_lists(clean_html_fragment(text))
    output = Path(args.output) if args.output else source_path.with_suffix(".wechat.html")
    output.write_text(wrap(content, args.title), encoding="utf-8")
    rendered = output.read_text(encoding="utf-8")
    print(f"Wrote {output}")
    print(f"Source type: {source_type}")
    print(f"Characters: {len(rendered)}")
    print(f"UTF-8 bytes: {len(rendered.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
