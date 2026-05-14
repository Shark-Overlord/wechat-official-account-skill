# WeChat Official Account Draft Skill

This repository contains a Codex skill for WeChat Official Account article formatting and draft-box upload.

The skill is intentionally **draft-only**. It can create local article HTML, upload article images, upload cover images, and create WeChat drafts. It does **not** publish, mass-send, schedule-send, or submit articles for final release.

## Contents

```text
skills/wechat-official-account/
  SKILL.md
  agents/openai.yaml
  scripts/
    format_wechat_article.py
    upload_wechat_draft.py
    capture_wechat_template.py
    apply_wechat_template.py
    select_wechat_template.py
  assets/templates/
    catalog.md
    index.json
  references/wechat-api.md
```

## Install

Copy the skill folder into your Codex skills directory:

```powershell
Copy-Item -Recurse .\skills\wechat-official-account "$env:USERPROFILE\.codex\skills\wechat-official-account"
```

Restart Codex after installing or updating the skill.

## Credentials

Use environment variables. Do not commit credentials.

```powershell
$env:WECHAT_APPID="your-appid"
$env:WECHAT_APPSECRET="your-appsecret"
```

Or provide a temporary access token:

```powershell
$env:WECHAT_ACCESS_TOKEN="your-access-token"
```

## Format an Article

```powershell
python .\skills\wechat-official-account\scripts\format_wechat_article.py `
  --input article.md `
  --output article.wechat.html `
  --title "文章标题"
```

The formatter outputs WeChat-compatible inline HTML and uses paragraph-based list markers to avoid blank bullets or blank numbers in the WeChat editor.

## Upload a Draft

With an existing permanent cover media ID:

```powershell
python .\skills\wechat-official-account\scripts\upload_wechat_draft.py `
  --html article.wechat.html `
  --title "文章标题" `
  --thumb-media-id "MEDIA_ID" `
  --output draft-response.json
```

Or upload a local cover image first:

```powershell
python .\skills\wechat-official-account\scripts\upload_wechat_draft.py `
  --html article.wechat.html `
  --title "文章标题" `
  --cover-image cover.png `
  --output draft-response.json
```

Run `--dry-run` before live upload when checking payload shape:

```powershell
python .\skills\wechat-official-account\scripts\upload_wechat_draft.py `
  --html article.wechat.html `
  --title "文章标题" `
  --thumb-media-id "MEDIA_ID" `
  --dry-run `
  --payload-output draft-payload.json
```

## Template Library

The skill can capture a reusable layout template from a WeChat article reference without saving the original article text.

```powershell
python .\skills\wechat-official-account\scripts\capture_wechat_template.py `
  --input "https://mp.weixin.qq.com/s/..." `
  --name "模板名称" `
  --description "适合什么文章" `
  --tags "AI,方法论,清单" `
  --content-types "教程,观点评论"
```

Templates are stored in:

```text
skills/wechat-official-account/assets/templates/
```

Important files:

- `catalog.md`: human-readable template catalog.
- `index.json`: machine-readable template index.
- `<template-id>/template.json`: style and metadata.
- `<template-id>/preview.html`: local preview.

## Select a Template

Default template:

```powershell
python .\skills\wechat-official-account\scripts\select_wechat_template.py --default
```

Choose by article metadata:

```powershell
python .\skills\wechat-official-account\scripts\select_wechat_template.py `
  --title "用AI提高工作效率的五步法" `
  --summary "流程拆解、提示词模板和发布前检查清单" `
  --content-type "教程" `
  --tags "AI,清单"
```

## Apply a Template

```powershell
python .\skills\wechat-official-account\scripts\apply_wechat_template.py `
  --html article.wechat.html `
  --template "模板名称或模板ID" `
  --output article.templated.html
```

Then upload `article.templated.html` as a draft.

## Safety Notes

- Never commit `AppSecret`, access tokens, cookies, or uploaded payloads containing secrets.
- The skill only creates drafts. It does not publish or mass-send.
- Reference template capture stores style declarations, tag statistics, palette, and placeholder snippets only. It should not store the original article text, paid content, private content, images, or brand assets unless you own them.
- If the WeChat API returns `40164 invalid ip not in whitelist`, add the current server IP to the Official Account IP whitelist.

