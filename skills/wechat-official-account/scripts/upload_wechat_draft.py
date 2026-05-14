#!/usr/bin/env python3
"""Upload a formatted WeChat Official Account article to the draft box."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


API_BASE = "https://api.weixin.qq.com"


class WeChatError(RuntimeError):
    pass


def bool_env(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise WeChatError(f"HTTP {exc.code}: {body}") from exc
    return json.loads(body)


def check_response(response: dict, context: str) -> dict:
    errcode = response.get("errcode")
    if errcode not in (None, 0, "0"):
        errmsg = response.get("errmsg", "")
        raise WeChatError(f"{context} failed: errcode={errcode}, errmsg={errmsg}")
    return response


def get_access_token(args: argparse.Namespace) -> str:
    token = args.access_token or os.environ.get("WECHAT_ACCESS_TOKEN")
    if token:
        return token

    appid = args.appid or os.environ.get("WECHAT_APPID")
    secret = args.appsecret or os.environ.get("WECHAT_APPSECRET")
    if not appid or not secret:
        raise WeChatError("Missing credentials. Set WECHAT_ACCESS_TOKEN, or set WECHAT_APPID and WECHAT_APPSECRET.")

    response = post_json(
        f"{API_BASE}/cgi-bin/stable_token",
        {
            "grant_type": "client_credential",
            "appid": appid,
            "secret": secret,
            "force_refresh": args.force_refresh,
        },
    )
    check_response(response, "stable_token")
    token = response.get("access_token")
    if not token:
        raise WeChatError("stable_token response did not include access_token.")
    return token


def post_multipart_file(url: str, field_name: str, file_path: Path) -> dict:
    boundary = f"----codexwechat{uuid.uuid4().hex}"
    filename = file_path.name
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()
    body = b"".join(
        [
            f"--{boundary}\r\n".encode("utf-8"),
            f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8"),
            f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
            file_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode("utf-8"),
        ]
    )
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Content-Length": str(len(body))},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            text = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        raise WeChatError(f"HTTP {exc.code}: {text}") from exc
    return json.loads(text)


def extract_body(html: str) -> str:
    match = re.search(r"(?is)<body\b[^>]*>(.*?)</body>", html)
    if match:
        return match.group(1).strip()
    html = re.sub(r"(?is)<!doctype[^>]*>", "", html)
    html = re.sub(r"(?is)</?html\b[^>]*>", "", html)
    html = re.sub(r"(?is)<head\b[^>]*>.*?</head>", "", html)
    return html.strip()


def validate_article(article: dict) -> list[str]:
    warnings: list[str] = []
    title = article.get("title", "")
    author = article.get("author", "")
    digest = article.get("digest", "")
    source_url = article.get("content_source_url", "")
    content = article.get("content", "")
    if len(title) > 32:
        raise WeChatError("title exceeds 32 characters.")
    if author and len(author) > 16:
        raise WeChatError("author exceeds 16 characters.")
    if digest and len(digest) > 128:
        raise WeChatError("digest exceeds 128 characters.")
    if source_url and len(source_url.encode("utf-8")) > 1024:
        raise WeChatError("content_source_url exceeds 1 KB.")
    if len(content) >= 20000:
        raise WeChatError("content must be fewer than 20,000 characters.")
    if len(content.encode("utf-8")) >= 1024 * 1024:
        raise WeChatError("content must be under 1 MB UTF-8.")
    if len(content.encode("utf-8")) > 2048:
        warnings.append("content is over 2 KB; WeChat docs mention this limit alongside larger limits, so the API response is authoritative.")
    return warnings


def is_http_url(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def is_data_url(value: str) -> bool:
    return value.lower().startswith("data:")


def download_remote_image(url: str) -> Path:
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png"}:
        suffix = ".jpg"
    handle = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    handle.close()
    try:
        urllib.request.urlretrieve(url, handle.name)
    except Exception:
        Path(handle.name).unlink(missing_ok=True)
        raise
    return Path(handle.name)


def upload_body_image(file_path: Path, access_token: str) -> str:
    url = f"{API_BASE}/cgi-bin/media/uploadimg?access_token={urllib.parse.quote(access_token)}"
    response = check_response(post_multipart_file(url, "media", file_path), f"uploadimg {file_path}")
    image_url = response.get("url")
    if not image_url:
        raise WeChatError(f"uploadimg response did not include url for {file_path}.")
    return image_url


def replace_images(content: str, html_path: Path, access_token: str | None, dry_run: bool, upload_remote: bool) -> tuple[str, list[str]]:
    warnings: list[str] = []
    base_dir = html_path.parent

    def replace(match: re.Match[str]) -> str:
        prefix, src, suffix = match.group(1), match.group(2), match.group(3)
        if not src or src.startswith("//"):
            warnings.append(f"Skipped protocol-relative image URL: {src}")
            return match.group(0)
        if is_data_url(src):
            warnings.append("Data URI image found; WeChat draft content should use uploaded JPG/PNG URLs.")
            return match.group(0)
        if is_http_url(src) and not upload_remote:
            warnings.append(f"External image left unchanged and may be filtered by WeChat: {src}")
            return match.group(0)

        temp_path: Path | None = None
        try:
            if is_http_url(src):
                temp_path = download_remote_image(src)
                image_path = temp_path
            else:
                parsed_path = urllib.parse.unquote(src.split("#", 1)[0].split("?", 1)[0])
                image_path = Path(parsed_path)
                if not image_path.is_absolute():
                    image_path = (base_dir / image_path).resolve()
                if not image_path.exists():
                    warnings.append(f"Local image not found: {src}")
                    return match.group(0)

            if dry_run:
                warnings.append(f"Dry run: image would be uploaded through media/uploadimg: {src}")
                return match.group(0)
            if not access_token:
                warnings.append(f"No access token available to upload image: {src}")
                return match.group(0)
            uploaded_url = upload_body_image(image_path, access_token)
            return f'{prefix}{uploaded_url}{suffix}'
        finally:
            if temp_path:
                temp_path.unlink(missing_ok=True)

    pattern = re.compile(r'(<img\b[^>]*?\bsrc\s*=\s*["\'])(.*?)(["\'][^>]*>)', re.I | re.S)
    return pattern.sub(replace, content), warnings


def upload_cover(file_path: Path, access_token: str, material_type: str) -> str:
    url = f"{API_BASE}/cgi-bin/material/add_material?access_token={urllib.parse.quote(access_token)}&type={urllib.parse.quote(material_type)}"
    response = check_response(post_multipart_file(url, "media", file_path), f"add_material {file_path}")
    media_id = response.get("media_id")
    if not media_id:
        raise WeChatError(f"add_material response did not include media_id for {file_path}.")
    return media_id


def build_article(args: argparse.Namespace, content: str, thumb_media_id: str) -> dict:
    article: dict[str, object] = {
        "article_type": "news",
        "title": args.title,
        "content": content,
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 1 if args.open_comment else 0,
        "only_fans_can_comment": 1 if args.fans_only_comment else 0,
    }
    for key, value in {
        "author": args.author,
        "digest": args.digest,
        "content_source_url": args.source_url,
    }.items():
        if value:
            article[key] = value
    return article


def write_json(path: str | None, payload: dict) -> None:
    if not path:
        return
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload a WeChat Official Account article to the draft box.")
    parser.add_argument("--html", required=True, help="Formatted HTML fragment or full HTML document.")
    parser.add_argument("--title", required=True, help="Article title, 32 characters or fewer.")
    parser.add_argument("--author", help="Author, 16 characters or fewer.")
    parser.add_argument("--digest", help="Digest, 128 characters or fewer.")
    parser.add_argument("--source-url", help="Original article URL shown by 阅读原文.")
    parser.add_argument("--thumb-media-id", help="Existing permanent media_id for the cover image.")
    parser.add_argument("--cover-image", help="Local cover image to upload as permanent material.")
    parser.add_argument("--cover-type", choices=["image", "thumb"], default="image", help="Permanent material type for --cover-image.")
    parser.add_argument("--open-comment", action="store_true", help="Enable comments.")
    parser.add_argument("--fans-only-comment", action="store_true", help="Only fans can comment.")
    parser.add_argument("--upload-remote-images", action="store_true", help="Download and upload remote body images before draft creation.")
    parser.add_argument("--access-token", help="Access token. Prefer env var WECHAT_ACCESS_TOKEN.")
    parser.add_argument("--appid", help="WeChat AppID. Prefer env var WECHAT_APPID.")
    parser.add_argument("--appsecret", help="WeChat AppSecret. Prefer env var WECHAT_APPSECRET.")
    parser.add_argument("--force-refresh", action="store_true", default=bool_env("WECHAT_FORCE_REFRESH"), help="Force refresh stable token. Use sparingly.")
    parser.add_argument("--output", help="Write response JSON to this path.")
    parser.add_argument("--payload-output", help="Write request payload JSON to this path.")
    parser.add_argument("--dry-run", action="store_true", help="Validate and write payload without calling draft/add.")
    args = parser.parse_args()

    html_path = Path(args.html)
    content = extract_body(html_path.read_text(encoding="utf-8-sig"))

    access_token = None if args.dry_run else get_access_token(args)
    content, image_warnings = replace_images(content, html_path, access_token, args.dry_run, args.upload_remote_images)

    thumb_media_id = args.thumb_media_id
    if not thumb_media_id and args.cover_image:
        if args.dry_run:
            thumb_media_id = "DRY_RUN_THUMB_MEDIA_ID"
        else:
            thumb_media_id = upload_cover(Path(args.cover_image), access_token or "", args.cover_type)
    if not thumb_media_id:
        raise WeChatError("A news draft requires --thumb-media-id or --cover-image.")

    article = build_article(args, content, thumb_media_id)
    warnings = validate_article(article) + image_warnings
    payload = {"articles": [article]}
    write_json(args.payload_output, payload)

    if args.dry_run:
        result = {"dry_run": True, "warnings": warnings, "payload": payload}
        write_json(args.output, result)
        print("Dry run complete. No WeChat API draft was created.")
        for warning in warnings:
            print(f"Warning: {warning}", file=sys.stderr)
        return 0

    response = check_response(
        post_json(f"{API_BASE}/cgi-bin/draft/add?access_token={urllib.parse.quote(access_token or '')}", payload),
        "draft/add",
    )
    result = {"response": response, "warnings": warnings}
    write_json(args.output, result)
    media_id = response.get("media_id", "")
    print(f"Draft created. media_id={media_id}")
    for warning in warnings:
        print(f"Warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except WeChatError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
