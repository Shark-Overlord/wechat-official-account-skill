#!/usr/bin/env python3
"""Capture a reusable WeChat article layout template from a URL or HTML file.

The script intentionally stores styles and sanitized placeholder snippets only.
It does not save the original article text.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_TEMPLATE_DIR = SCRIPT_DIR.parent / "assets" / "templates"

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK_TAGS = {"section", "article", "div", "h1", "h2", "h3", "p", "blockquote", "figure", "table", "pre"}
STYLE_TAGS = {
    "section",
    "article",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "p",
    "blockquote",
    "figure",
    "figcaption",
    "img",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "pre",
    "code",
    "hr",
    "a",
    "strong",
    "em",
    "span",
}
CSS_ALLOW = {
    "color",
    "background",
    "background-color",
    "font-size",
    "font-weight",
    "font-style",
    "font-family",
    "line-height",
    "text-align",
    "text-decoration",
    "text-indent",
    "letter-spacing",
    "margin",
    "margin-top",
    "margin-right",
    "margin-bottom",
    "margin-left",
    "padding",
    "padding-top",
    "padding-right",
    "padding-bottom",
    "padding-left",
    "border",
    "border-top",
    "border-right",
    "border-bottom",
    "border-left",
    "border-color",
    "border-style",
    "border-width",
    "border-radius",
    "display",
    "width",
    "max-width",
    "min-width",
    "height",
    "box-sizing",
    "overflow",
    "vertical-align",
    "white-space",
}


class ArticleContentExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.active = False
        self.done = False
        self.depth = 0
        self.parts: list[str] = []

    def _attrs_dict(self, attrs: list[tuple[str, str | None]]) -> dict[str, str]:
        return {k.lower(): v or "" for k, v in attrs}

    def _render_start(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        bits = [tag]
        for key, value in attrs:
            if value is None:
                bits.append(key)
            else:
                bits.append(f'{key}="{html.escape(value, quote=True)}"')
        return "<" + " ".join(bits) + ">"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = self._attrs_dict(attrs)
        cls = attr.get("class", "")
        should_start = (
            not self.active
            and not self.done
            and (attr.get("id") == "js_content" or "rich_media_content" in cls or "rich_media_area_primary" in cls)
        )
        if should_start:
            self.active = True
            self.depth = 0
        if self.active:
            self.parts.append(self._render_start(tag, attrs))
            if tag.lower() not in VOID_TAGS:
                self.depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.active:
            self.parts.append(self._render_start(tag, attrs)[:-1] + "/>")

    def handle_endtag(self, tag: str) -> None:
        if self.active:
            self.parts.append(f"</{tag}>")
            if tag.lower() not in VOID_TAGS:
                self.depth -= 1
            if self.depth <= 0:
                self.active = False
                self.done = True

    def handle_data(self, data: str) -> None:
        if self.active:
            self.parts.append(data)

    def handle_entityref(self, name: str) -> None:
        if self.active:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self.active:
            self.parts.append(f"&#{name};")


class StyleExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.styles: dict[str, Counter[str]] = defaultdict(Counter)
        self.tag_counts: Counter[str] = Counter()
        self.colors: Counter[str] = Counter()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        self.tag_counts[tag] += 1
        attr = {k.lower(): v or "" for k, v in attrs}
        style = normalize_style(attr.get("style", ""))
        if style and tag in STYLE_TAGS:
            self.styles[tag][style] += 1
            for color in extract_colors(style):
                self.colors[color] += 1


class SnippetSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[str] = []
        self.last_placeholder: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag not in STYLE_TAGS:
            return
        attr = {k.lower(): v or "" for k, v in attrs}
        style = normalize_style(attr.get("style", ""))
        bits = [tag]
        if style:
            bits.append(f'style="{html.escape(style, quote=True)}"')
        if tag == "img":
            bits.append('src="{{image_url}}"')
            bits.append('alt="{{image_alt}}"')
        self.parts.append("<" + " ".join(bits) + ("/>" if tag in VOID_TAGS else ">"))
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in STYLE_TAGS and tag not in VOID_TAGS and tag in self.stack:
            while self.stack:
                current = self.stack.pop()
                self.parts.append(f"</{current}>")
                if current == tag:
                    break

    def handle_data(self, data: str) -> None:
        if not data.strip():
            return
        current = self.stack[-1] if self.stack else "p"
        if current in {"h1", "h2", "h3", "h4"}:
            placeholder = "{{heading}}"
        elif current in {"blockquote"}:
            placeholder = "{{quote}}"
        elif current in {"th", "td"}:
            placeholder = "{{cell}}"
        elif current in {"code", "pre"}:
            placeholder = "{{code}}"
        else:
            placeholder = "{{text}}"
        if placeholder != self.last_placeholder:
            self.parts.append(placeholder)
            self.last_placeholder = placeholder


def slugify(value: str) -> str:
    raw = value
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    if value:
        return value[:64]
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def parse_list(value: str | None) -> list[str]:
    if not value:
        return []
    parts = re.split(r"[,，;；、\n]+", value)
    return [part.strip() for part in parts if part.strip()]


def infer_metadata(name: str, description: str, palette: list[str], tag_counts: dict[str, int]) -> dict:
    text = f"{name} {description}".lower()
    tags: set[str] = set()
    content_types: set[str] = set()

    keyword_map = [
        (("ai", "人工智能", "workflow", "工作流", "效率", "生产力"), ("AI", "效率", "工作流"), ("方法论", "教程", "清单")),
        (("清单", "步骤", "流程", "指南", "how", "教程"), ("清单", "步骤", "流程"), ("教程", "方法论", "工具指南")),
        (("商业", "商务", "咨询", "增长", "管理"), ("商务", "专业"), ("商业分析", "项目复盘", "观点评论")),
        (("科技", "代码", "技术", "极客", "开发"), ("科技", "技术"), ("技术文章", "工具评测", "教程")),
        (("手账", "治愈", "生活", "温暖"), ("生活方式", "轻松"), ("生活方式", "随笔")),
        (("测评", "对比", "评测"), ("测评", "对比"), ("产品测评", "工具评测")),
    ]
    for keywords, inferred_tags, inferred_types in keyword_map:
        if any(keyword in text for keyword in keywords):
            tags.update(inferred_tags)
            content_types.update(inferred_types)

    if tag_counts.get("table", 0) or tag_counts.get("th", 0):
        tags.add("表格")
        content_types.add("对比分析")
    if tag_counts.get("blockquote", 0):
        tags.add("引用块")
    if tag_counts.get("figure", 0) or tag_counts.get("img", 0):
        tags.add("图文搭配")
    if tag_counts.get("p", 0) > 30:
        tags.add("长文")

    palette_text = " ".join(palette).lower()
    if "#07c160" in palette_text or "#00" in palette_text:
        tone = "清爽、效率感、偏微信绿色"
        tags.add("清爽")
    elif "#111" in palette_text or "#000" in palette_text:
        tone = "克制、专业、黑白灰"
        tags.add("极简")
    else:
        tone = "通用、稳妥"
        tags.add("通用")

    if not content_types:
        content_types.update({"通用文章", "观点评论"})
    if not tags:
        tags.add("通用")

    best_for = "、".join(sorted(content_types)) + "；适合需要清晰层级和稳定移动端阅读的公众号草稿。"
    avoid_for = "强品牌视觉、复杂电商活动页、需要大量自定义组件的文章。"
    return {
        "tags": sorted(tags),
        "content_types": sorted(content_types),
        "tone": tone,
        "best_for": best_for,
        "avoid_for": avoid_for,
    }


def read_source(source: str) -> tuple[str, str]:
    if re.match(r"https?://", source, re.I):
        req = urllib.request.Request(
            source,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="replace"), source
    path = Path(source)
    return path.read_text(encoding="utf-8-sig"), str(path.resolve())


def extract_article_content(document: str) -> str:
    parser = ArticleContentExtractor()
    parser.feed(document)
    content = "".join(parser.parts).strip()
    if content:
        return content
    body = re.search(r"(?is)<body\b[^>]*>(.*?)</body>", document)
    if body:
        return body.group(1).strip()
    return document


def normalize_style(style: str) -> str:
    if not style:
        return ""
    declarations: list[str] = []
    for item in style.split(";"):
        if ":" not in item:
            continue
        key, value = item.split(":", 1)
        key = key.strip().lower()
        value = re.sub(r"\s+", " ", value.strip())
        if not key or not value or key not in CSS_ALLOW:
            continue
        if "url(" in value.lower() or "expression(" in value.lower() or "javascript:" in value.lower():
            continue
        declarations.append(f"{key}:{value}")
    return ";".join(declarations)


def extract_colors(style: str) -> list[str]:
    colors = re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]+\)", style)
    return [c.lower() for c in colors]


def dominant(counter: Counter[str]) -> str:
    return counter.most_common(1)[0][0] if counter else ""


def choose_styles(extractor: StyleExtractor) -> dict[str, str]:
    styles = {tag: dominant(extractor.styles.get(tag, Counter())) for tag in STYLE_TAGS}
    container = styles.get("section") or styles.get("article") or styles.get("div") or ""
    h2 = styles.get("h2") or styles.get("section") or styles.get("p") or ""
    h3 = styles.get("h3") or styles.get("p") or ""
    p = styles.get("p") or styles.get("span") or "margin:0 0 14px;line-height:1.8;color:#3f3f3f"
    listp = p
    if "text-indent" not in listp:
        listp = f"{listp};padding-left:1.25em;text-indent:-1.25em"
    result = {
        "container": container or "font-size:16px;line-height:1.8;color:#3f3f3f;margin:0 auto;max-width:677px",
        "h1": styles.get("h1") or h2 or "font-size:22px;font-weight:700;line-height:1.35;margin:0 0 18px;color:#111",
        "h2": h2 or "font-size:19px;font-weight:700;line-height:1.45;margin:28px 0 12px;color:#111",
        "h3": h3 or "font-size:17px;font-weight:700;line-height:1.5;margin:24px 0 10px;color:#111",
        "p": p,
        "listp": listp,
        "blockquote": styles.get("blockquote") or "margin:18px 0;padding:12px 14px;border-left:4px solid #07c160;background:#f6f8f7;color:#4b5563",
        "figure": styles.get("figure") or "margin:18px 0;text-align:center",
        "figcaption": styles.get("figcaption") or "font-size:13px;line-height:1.6;color:#7a7f85;margin-top:6px",
        "img": styles.get("img") or "max-width:100%;height:auto;display:block;margin:0 auto",
        "table": styles.get("table") or "width:100%;border-collapse:collapse;margin:16px 0;font-size:14px",
        "th": styles.get("th") or "border:1px solid #e5e7eb;background:#f6f8f7;padding:8px;text-align:left;font-weight:700",
        "td": styles.get("td") or "border:1px solid #e5e7eb;padding:8px;text-align:left",
        "pre": styles.get("pre") or "font-family:Consolas,monospace;font-size:13px;line-height:1.65;white-space:pre-wrap;background:#f7f7f7;padding:12px;margin:16px 0",
        "code": styles.get("code") or "font-family:Consolas,monospace;font-size:14px;background:#f5f5f5;padding:2px 5px",
        "hr": styles.get("hr") or "border:none;border-top:1px solid #e5e7eb;margin:24px 0",
        "a": styles.get("a") or "color:#1772d0;text-decoration:none",
        "strong": styles.get("strong") or styles.get("span") or "font-weight:700",
        "em": styles.get("em") or "font-style:italic",
    }
    return {k: v for k, v in result.items() if v}


def sanitize_snippet(snippet: str) -> str:
    parser = SnippetSanitizer()
    parser.feed(snippet)
    return "".join(parser.parts)


def extract_snippets(content: str, limit: int = 16) -> list[dict[str, str]]:
    snippets: list[dict[str, str]] = []
    pattern = re.compile(r"(?is)<(section|blockquote|h2|h3|p|figure|table)\b[^>]*>.*?</\1>")
    seen: set[str] = set()
    for match in pattern.finditer(content):
        raw = match.group(0)
        if "style=" not in raw and match.group(1).lower() not in {"blockquote", "table", "figure"}:
            continue
        clean = sanitize_snippet(raw)
        key = re.sub(r"\{\{[^}]+\}\}", "{}", clean)
        if clean and key not in seen:
            seen.add(key)
            snippets.append({"tag": match.group(1).lower(), "html": clean})
        if len(snippets) >= limit:
            break
    return snippets


def make_preview(template: dict) -> str:
    s = template["styles"]

    def st(key: str) -> str:
        return html.escape(s.get(key, ""), quote=True)

    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>{html.escape(template["name"])} - preview</title></head>
<body>
<section style="{st("container")}">
  <h1 style="{st("h1")}">模板预览标题</h1>
  <blockquote style="{st("blockquote")}"><p style="{st("p")}">这里是一段开头引语，用来观察引用块和正文的视觉关系。</p></blockquote>
  <p style="{st("p")}">这是一段正文示例。模板采集只保存样式，不保存原文内容。你可以用它快速统一公众号图文的字体、间距、颜色和结构。</p>
  <h2 style="{st("h2")}">一、二级标题示例</h2>
  <p style="{st("listp")}">• 项目符号列表示例，使用段落伪列表避免微信编辑器产生空符号。</p>
  <p style="{st("listp")}">1. 编号列表示例，适合步骤、清单和方法论文章。</p>
  <h3 style="{st("h3")}">三级标题示例</h3>
  <table style="{st("table")}"><thead><tr><th style="{st("th")}">模块</th><th style="{st("th")}">说明</th></tr></thead><tbody><tr><td style="{st("td")}">正文</td><td style="{st("td")}">观察行高和表格边框</td></tr></tbody></table>
  <p style="{st("p")}">结尾段落示例。选择这个模板后，可以把它套到新的文章 HTML，再上传为草稿。</p>
</section>
</body></html>
"""


def existing_default_id(template_dir: Path) -> str:
    for path in sorted(template_dir.glob("*/template.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("is_default"):
            return str(data.get("id") or "")
    return ""


def set_only_default(template_dir: Path, template_id: str) -> None:
    for path in sorted(template_dir.glob("*/template.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        data["is_default"] = data.get("id") == template_id
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_catalog(template_dir: Path, records: list[dict]) -> None:
    lines = [
        "# 微信公众号排版模板目录",
        "",
        "这个目录供 AI 和人工选择模板。模板只保存排版样式、标签、适用场景和占位结构，不保存参考文章正文。",
        "",
    ]
    for record in records:
        default_mark = "（默认）" if record.get("is_default") else ""
        lines.extend(
            [
                f"## {record.get('name') or record.get('id')} {default_mark}".rstrip(),
                "",
                f"- ID: `{record.get('id')}`",
                f"- 标签: {', '.join(record.get('tags') or []) or '未标注'}",
                f"- 适用内容: {', '.join(record.get('content_types') or []) or '未标注'}",
                f"- 语气/视觉: {record.get('tone') or '未标注'}",
                f"- 适合: {record.get('best_for') or record.get('description') or '未标注'}",
                f"- 不适合: {record.get('avoid_for') or '未标注'}",
                f"- 预览: `{record.get('preview_path')}`",
                f"- 模板: `{record.get('template_path')}`",
                "",
            ]
        )
    (template_dir / "catalog.md").write_text("\n".join(lines), encoding="utf-8")


def update_index(template_dir: Path) -> None:
    records = []
    for path in sorted(template_dir.glob("*/template.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        records.append(
            {
                "id": data.get("id"),
                "name": data.get("name"),
                "description": data.get("description"),
                "tags": data.get("tags", []),
                "content_types": data.get("content_types", []),
                "tone": data.get("tone", ""),
                "best_for": data.get("best_for", ""),
                "avoid_for": data.get("avoid_for", ""),
                "is_default": bool(data.get("is_default")),
                "source_url": data.get("source_url"),
                "captured_at": data.get("captured_at"),
                "template_path": str(path),
                "preview_path": str(path.with_name("preview.html")),
            }
        )
    (template_dir / "index.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    write_catalog(template_dir, records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture a WeChat article style template without saving original text.")
    parser.add_argument("--input", required=True, help="WeChat article URL or local HTML file.")
    parser.add_argument("--name", required=True, help="Template display name.")
    parser.add_argument("--description", default="", help="Short note about when to use this template.")
    parser.add_argument("--tags", default="", help="Comma-separated tags, e.g. AI,方法论,清单,科技.")
    parser.add_argument("--content-types", default="", help="Comma-separated applicable content types, e.g. 教程,观点评论,产品测评.")
    parser.add_argument("--tone", default="", help="Visual/voice note, e.g. 克制专业,清爽科技,暖色生活.")
    parser.add_argument("--best-for", default="", help="When this template should be used.")
    parser.add_argument("--avoid-for", default="", help="When this template should not be used.")
    parser.add_argument("--default", action="store_true", help="Set this template as the default template.")
    parser.add_argument("--template-dir", default=str(DEFAULT_TEMPLATE_DIR), help="Template library directory.")
    parser.add_argument("--source-url", help="Source URL to store when --input is a saved HTML file.")
    args = parser.parse_args()

    document, detected_source = read_source(args.input)
    source_url = args.source_url or detected_source
    content = extract_article_content(document)
    if len(content) < 200:
        print("Warning: extracted content is very short; the page may require browser-saved HTML.", file=sys.stderr)

    extractor = StyleExtractor()
    extractor.feed(content)
    palette = [color for color, _ in extractor.colors.most_common(12)]
    tag_counts = dict(extractor.tag_counts.most_common(40))
    inferred = infer_metadata(args.name, args.description, palette, tag_counts)
    tags = parse_list(args.tags) or inferred["tags"]
    content_types = parse_list(args.content_types) or inferred["content_types"]
    template_id = slugify(args.name) or hashlib.sha1(args.name.encode("utf-8")).hexdigest()[:12]
    template_dir = Path(args.template_dir)
    out_dir = template_dir / template_id
    out_dir.mkdir(parents=True, exist_ok=True)
    make_default = bool(args.default or not existing_default_id(template_dir))

    template = {
        "version": 2,
        "id": template_id,
        "name": args.name,
        "description": args.description,
        "tags": tags,
        "content_types": content_types,
        "tone": args.tone or inferred["tone"],
        "best_for": args.best_for or inferred["best_for"],
        "avoid_for": args.avoid_for or inferred["avoid_for"],
        "is_default": make_default,
        "source_url": source_url,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "copyright_note": "Only style declarations, colors, tag statistics, and sanitized placeholder snippets are stored. Original article text is not saved.",
        "styles": choose_styles(extractor),
        "palette": palette,
        "tag_counts": tag_counts,
        "snippets": extract_snippets(content),
    }
    (out_dir / "template.json").write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "preview.html").write_text(make_preview(template), encoding="utf-8")
    if args.default:
        set_only_default(template_dir, template_id)
    update_index(template_dir)
    print(f"Saved template: {out_dir / 'template.json'}")
    print(f"Preview: {out_dir / 'preview.html'}")
    print(f"Palette: {', '.join(template['palette'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
