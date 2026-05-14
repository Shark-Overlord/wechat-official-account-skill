---
name: wechat-official-account
description: Format articles for WeChat Official Account / 微信公众号图文消息, generate or attach article visuals through the imagegen skill, capture reusable layout templates from reference WeChat article links or saved HTML, and upload formatted articles only to the WeChat public platform draft box through official draft APIs. This skill has no publishing, freepublish, mass-send, scheduled-send, or final release capability. Use when Codex needs to turn Markdown or HTML article text into WeChat-compatible inline HTML, prepare article metadata, create AI-generated cover/body images with imagegen, upload body images, upload or reuse a cover media_id, create a draft with /cgi-bin/draft/add, save a reference article's layout style as a tagged local template, select a template from the local template catalog, or apply a saved template. Trigger for requests mentioning 微信公众号, 微信公众平台, 公众号排版, 图文 HTML, 上传草稿箱, draft/add, thumb_media_id, 配图, 封面图, 模板库, 保存模板, 参考链接, 复刻排版, or WeChat Official Account draft workflows.
---

# WeChat Official Account

## Workflow

This skill is draft-only. It must create or update local article files and upload new WeChat drafts only. It must not publish, mass-send, schedule-send, submit for publish, or call any endpoint outside credential, media/material upload, and draft creation/update flows.

1. Collect the article source: Markdown, HTML, or pasted text. If it is a file, keep outputs next to the source unless the user specifies another location.
2. Collect draft metadata: `title` is required; `author`, `digest`, and `content_source_url` are optional.
3. Collect cover information before a live upload: either a valid permanent `thumb_media_id` or a local cover image path that can be uploaded as permanent material.
4. Confirm credentials are available without exposing them in committed files: prefer explicit CLI flags, then `WECHAT_ACCESS_TOKEN` or `WECHAT_APPID` plus `WECHAT_APPSECRET`, then a local `wechat.config.json` file.
5. Format the article with `scripts/format_wechat_article.py`.
6. Upload to the draft box with `scripts/upload_wechat_draft.py`.

If the user asks to publish, mass-send, schedule, or release the draft, stop and explain that this skill intentionally does not support that operation.

## Runtime Requirements

Run bundled scripts with Python 3.10 or newer. The scripts use only the Python standard library and do not require third-party pip packages. If `python` is unavailable, try `python3` on macOS/Linux or `py -3` on Windows.

## Formatting

Use:

```bash
python scripts/format_wechat_article.py --input article.md --output article.wechat.html --title "文章标题"
```

The formatter accepts Markdown or HTML and emits WeChat-compatible HTML with inline styles. It removes script-like content, avoids external CSS, and keeps the output as an inner HTML fragment suitable for `content`.

Prefer concise, readable layouts:

- Use headings, paragraphs, blockquotes, lists, tables, code blocks, and images.
- Keep styles inline and conservative; WeChat may strip unsupported CSS.
- Prefer paragraph-based list markers over native `<ul>`, `<ol>`, and `<li>` because the WeChat draft editor can insert blank bullets or blank numbers after import.
- Avoid JavaScript, forms, iframes, embedded objects, remote CSS, and data URI images.
- If the article contains local images, let the upload script replace them with WeChat-hosted URLs.

## Article Readiness

Before a live draft upload, check whether a formal WeChat article has these elements:

- Required API fields: title, body HTML, and cover `thumb_media_id` or cover image.
- Discovery fields: digest, author, optional `content_source_url`, and comment settings.
- Visual pairing: cover image plus body images, diagrams, screenshots, charts, or section dividers when the article depends on visual explanation.
- First screen: a clear opening quote, lead paragraph, or body hero image that matches the title and cover.
- Structure: scannable H2 sections, short paragraphs, callout blocks, stable paragraph-based lists, and tables only when they fit mobile width.
- Trust signals: concrete examples, source notes, data provenance, and explicit disclaimers when discussing high-stakes topics.
- Ending: summary, next action, follow/留言/阅读原文 prompt, or a reusable checklist for the reader.
- Final QA: preview in the WeChat draft editor, verify mobile spacing, confirm no blank bullets/numbers, and ensure no secrets or private data remain.

## Visual Assets

When the article needs a new cover image or body illustration and the user wants Codex to create the visual, use the `imagegen` skill and the built-in image generation tool by default. Do not create WeChat article visuals with local drawing scripts such as PowerShell `System.Drawing`, ad hoc PIL scripts, SVG screenshots, canvas screenshots, or other code-drawn bitmap substitutes unless the user explicitly asks for deterministic/code-native diagrams or approves a fallback because `imagegen` is unavailable.

Use `imagegen` for:

- article cover images;
- editorial illustrations;
- conceptual workflow visuals;
- product or tool mockup visuals;
- clean body illustrations that support the article.

For WeChat article visuals:

- Keep explanatory text in the article HTML instead of embedding lots of text inside images.
- Avoid tiny labels, dense diagrams, watermarks, logos, and unreadable UI text in generated images.
- Prompt for clean composition, strong subject clarity, and mobile-friendly readability.
- Prefer wide cover-friendly compositions for cover images and simpler supporting illustrations for body images.
- After generation, copy the selected generated asset from the default generated image location into the article workspace before referencing it in Markdown or HTML. Leave the original generated file in place unless the user explicitly asks to delete it.
- Reference copied local image paths in the article source; `scripts/upload_wechat_draft.py` will upload local `<img>` images through WeChat `media/uploadimg` during draft creation.

## Template Library

When the user shares a WeChat Official Account article link as a style reference, capture its layout as a reusable local template instead of copying the article content.

Use:

```bash
python scripts/capture_wechat_template.py --input "https://mp.weixin.qq.com/s/..." --name "模板名称" --description "适合什么文章" --tags "AI,方法论,清单" --content-types "教程,观点评论"
```

If direct fetching fails or the extracted content is too short, ask the user to open the reference article in the browser and save the page HTML, then run the same script with `--input saved-page.html --source-url "original-url"`.

The capture script stores templates in `assets/templates/<template-id>/` and writes:

- `template.json`: style map, palette, tag statistics, source URL, and sanitized placeholder snippets.
- `preview.html`: a local preview with placeholder text.
- `assets/templates/index.json`: the machine-readable selectable template index.
- `assets/templates/catalog.md`: the human-readable template catalog with tags, applicable content types, tone, best-fit, avoid-fit, preview path, and default marker.

Do not store or reuse the referenced article's full text, paid content, private content, images, or brand assets unless the user owns them or explicitly has permission. The reusable template should contain style and structure only.

If the user asks to use the default template, select the entry with `is_default: true` from `assets/templates/index.json`. If the user asks Codex to choose, use `scripts/select_wechat_template.py` with the article title, summary, content type, and tags:

```bash
python scripts/select_wechat_template.py --title "文章标题" --summary "文章摘要" --content-type "教程" --tags "AI,清单"
```

When choosing manually, read `assets/templates/catalog.md` first and pick the closest template based on content type, reader expectation, tone, and whether the article is image-heavy, table-heavy, tutorial-like, opinion-like, or brand/story-like.

To apply a saved template:

```bash
python scripts/apply_wechat_template.py --html article.wechat.html --template TEMPLATE_ID --output article.templated.html
```

Then upload `article.templated.html` with `scripts/upload_wechat_draft.py`. Keep the draft-only rule unchanged.

## Draft Upload

Use:

```bash
python scripts/upload_wechat_draft.py --html article.wechat.html --title "文章标题" --thumb-media-id MEDIA_ID --output draft-response.json
```

Or upload a local cover image first:

```bash
python scripts/upload_wechat_draft.py --html article.wechat.html --title "文章标题" --cover-image cover.jpg --output draft-response.json
```

Credentials can be supplied with flags or environment variables:

- `WECHAT_ACCESS_TOKEN`: existing access token.
- `WECHAT_APPID` and `WECHAT_APPSECRET`: used to call the stable token endpoint.
- `WECHAT_FORCE_REFRESH=true`: force-refresh the stable token only when necessary.

Credentials can also be supplied through a project-level JSON config file. Use `--config path/to/wechat.config.json`, set `WECHAT_CONFIG_FILE`, or place `wechat.config.json` in the current working directory or next to the HTML file. The upload script reads credentials and reusable draft defaults from this file after checking explicit command-line flags and environment variables.

Expected shape:

```json
{
  "wechat": {
    "appid": "your-appid",
    "appsecret": "your-appsecret",
    "access_token": "",
    "force_refresh": false
  },
  "draft": {
    "author": "",
    "digest": "",
    "source_url": "",
    "thumb_media_id": "",
    "cover_image": "",
    "cover_type": "image",
    "open_comment": false,
    "fans_only_comment": false,
    "upload_remote_images": false
  }
}
```

Do not commit the real `wechat.config.json`. Commit only an example file with empty placeholders.

The upload script:

- extracts body HTML if a full HTML document is supplied;
- uploads local `<img src="...">` body images through `media/uploadimg`;
- uploads `--cover-image` through `material/add_material`;
- validates key WeChat limits before the API call;
- posts `articles[0]` to `draft/add`;
- writes the API response JSON without printing secrets.

Run with `--dry-run` first when checking metadata or payload shape without touching the live account.

## References

Read `references/wechat-api.md` when implementing or debugging API calls, credentials, image behavior, field limits, or WeChat error responses. If an API call fails with a schema or permission error, re-check the official pages linked there because WeChat API descriptions can change.
