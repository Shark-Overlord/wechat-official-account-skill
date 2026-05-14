# 微信公众号草稿排版 Skill

这个仓库提供一个用于微信公众号图文排版和草稿箱上传的 Codex Skill，也可以不依赖 Codex，直接在普通工程里调用 Python 脚本使用。

它只负责本地排版、图片上传、封面素材上传和创建微信公众号草稿。它没有发布、群发、定时发布、提交发布或最终发布功能。

## 核心功能

这个 skill 主要包含四类能力：

- 文章排版：把 Markdown 或 HTML 转成微信公众号兼容的内联 HTML。
- 草稿上传：把排版后的文章、正文图片和封面图上传到微信公众号草稿箱。
- 模板套用：从本地模板库中选择默认模板，或根据文章标题、摘要、内容类型和标签自动选择模板。
- 模板沉淀：当你看到一篇排版不错的公众号文章时，可以把它的链接或保存下来的 HTML 交给脚本，提取其中的样式、结构、颜色和版式特征，保存成自己的本地模板。之后每次写新文章，都可以复用这些模板，逐步建立自己的微信公众号排版库。

模板沉淀不是复制别人的文章内容。脚本保存的是可复用的排版结构和样式信息，例如标题层级、卡片样式、引用块样式、配色、段落间距、分割线风格和适用标签；不应保存原文全文、付费内容、私密内容、图片或品牌资产，除非你拥有相应使用权。

## 目录结构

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
wechat.config.example.json
requirements.txt
```

## 安装到 Codex

把 skill 文件夹复制到 Codex 的 skills 目录：

```powershell
Copy-Item -Recurse .\skills\wechat-official-account "$env:USERPROFILE\.codex\skills\wechat-official-account"
```

然后重启 Codex。之后你可以直接说“帮我把这篇文章排版并上传到微信公众号草稿箱”，Codex 会按这个 skill 的规则执行。

## Python 环境要求

这个 skill 的核心功能是通过 `scripts/` 里的 Python 脚本完成的。无论是在 Codex 里调用，还是不使用 Codex 直接在自己的工程里运行，都需要电脑上有可用的 Python 环境。

最低要求：

- Python 3.10 或更高版本。
- 不需要安装第三方 pip 包。
- 脚本只使用 Python 标准库，例如 `argparse`、`json`、`urllib`、`html.parser`、`pathlib`。

检查本机是否已有 Python：

```powershell
python --version
```

Windows 也可以检查 Python Launcher：

```powershell
py -3 --version
```

如果提示找不到 `python` 或 `py`，需要先安装 Python。

Windows 安装方式：

```powershell
winget install Python.Python.3.12
```

也可以从 Python 官网下载安装包。安装时勾选 `Add python.exe to PATH`，否则命令行可能找不到 `python`。

macOS 安装方式：

```bash
brew install python
```

Linux Ubuntu/Debian 安装方式：

```bash
sudo apt update
sudo apt install python3 python3-venv
```

安装后重新打开终端，再运行：

```powershell
python --version
```

如果你的系统里命令是 `python3`，后面的示例命令可以把 `python` 替换成 `python3`。Windows 用户也可以把 `python` 替换成 `py -3`。

## 不使用 Codex 时安装到自己的工程

方式一：把整个仓库放到你的项目工具目录里，例如：

```text
my-project/
  articles/
    article.md
    cover.png
  tools/
    wechat-official-account-skill/
      skills/wechat-official-account/
      wechat.config.example.json
  wechat.config.json
```

方式二：只复制 skill 目录到你的项目：

```text
my-project/
  skills/wechat-official-account/
  wechat.config.json
  article.md
  cover.png
```

脚本只依赖 Python 标准库，所以不需要 `npm install`，也不需要 `pip install`。如果你希望保留标准工程习惯，可以运行下面的命令；当前 `requirements.txt` 不包含第三方包：

```powershell
python -m pip install -r requirements.txt
```

## 配置 AppID 和 AppSecret

复制示例配置文件：

```powershell
Copy-Item .\wechat.config.example.json .\wechat.config.json
```

在 `wechat.config.json` 里填写你的公众号配置：

```json
{
  "wechat": {
    "appid": "你的公众号 AppID",
    "appsecret": "你的公众号 AppSecret",
    "access_token": "",
    "force_refresh": false
  },
  "draft": {
    "author": "作者名",
    "digest": "",
    "source_url": "",
    "thumb_media_id": "",
    "cover_image": "cover.png",
    "cover_type": "image",
    "open_comment": false,
    "fans_only_comment": false,
    "upload_remote_images": false
  }
}
```

`wechat.config.json` 是本地私密文件，不要提交到 Git。仓库里的 `.gitignore` 已经默认忽略它。

配置读取优先级：

1. 命令行参数，例如 `--appid`、`--appsecret`、`--config`
2. 环境变量，例如 `WECHAT_APPID`、`WECHAT_APPSECRET`、`WECHAT_ACCESS_TOKEN`
3. 配置文件 `wechat.config.json`

配置文件查找顺序：

1. `--config path\to\wechat.config.json`
2. 环境变量 `WECHAT_CONFIG_FILE`
3. 当前命令运行目录下的 `wechat.config.json`
4. HTML 文件所在目录下的 `wechat.config.json`

如果你已经有临时 `access_token`，也可以只填写 `wechat.access_token`，不填写 `appid/appsecret`。

## 基础使用流程

先把 Markdown 或 HTML 转成微信公众号兼容 HTML：

```powershell
python .\skills\wechat-official-account\scripts\format_wechat_article.py `
  --input article.md `
  --output article.wechat.html `
  --title "文章标题"
```

如果 skill 放在 `tools/wechat-official-account-skill/` 下，则路径改成：

```powershell
python .\tools\wechat-official-account-skill\skills\wechat-official-account\scripts\format_wechat_article.py `
  --input .\articles\article.md `
  --output .\articles\article.wechat.html `
  --title "文章标题"
```

格式化脚本会生成适合微信公众号编辑器的内联 HTML，并使用段落式列表标记，避免上传后出现空白圆点或空白序号。

## 上传到微信公众号草稿箱

建议先 dry-run 检查请求结构，不真正调用草稿接口：

```powershell
python .\skills\wechat-official-account\scripts\upload_wechat_draft.py `
  --html article.wechat.html `
  --title "文章标题" `
  --config .\wechat.config.json `
  --dry-run `
  --payload-output draft-payload.json
```

确认无误后创建草稿：

```powershell
python .\skills\wechat-official-account\scripts\upload_wechat_draft.py `
  --html article.wechat.html `
  --title "文章标题" `
  --config .\wechat.config.json `
  --output draft-response.json
```

如果配置文件里已经写了 `draft.cover_image`，脚本会先把封面图上传为永久素材，再把得到的 `media_id` 作为草稿封面。你也可以直接传已有永久素材 ID：

```powershell
python .\skills\wechat-official-account\scripts\upload_wechat_draft.py `
  --html article.wechat.html `
  --title "文章标题" `
  --thumb-media-id "已有的永久素材 media_id" `
  --config .\wechat.config.json
```

## 模板库

查看默认模板：

```powershell
python .\skills\wechat-official-account\scripts\select_wechat_template.py --default
```

按文章内容选择模板：

```powershell
python .\skills\wechat-official-account\scripts\select_wechat_template.py `
  --title "用 AI 提高工作效率的五步法" `
  --summary "流程拆解、提示词模板和发布前检查清单" `
  --content-type "教程" `
  --tags "AI,清单"
```

套用模板：

```powershell
python .\skills\wechat-official-account\scripts\apply_wechat_template.py `
  --html article.wechat.html `
  --template "模板名称或模板ID" `
  --output article.templated.html
```

之后把 `article.templated.html` 上传到草稿箱。

## 从参考公众号文章保存模板

这是这个 skill 的另一部分重要功能：你可以把平时看到的优秀公众号排版沉淀为自己的模板库。后续写新文章时，既可以手动指定某个模板，也可以让脚本根据文章内容自动挑选更合适的模板。

典型流程：

1. 看到一篇排版适合借鉴的公众号文章。
2. 把公众号文章链接传给 `capture_wechat_template.py`，或把网页保存成 HTML 后传给脚本。
3. 给模板填写名称、标签、适用内容类型和说明。
4. 脚本把模板保存到本地模板库，并更新 `catalog.md` 和 `index.json`。
5. 下次排版文章时，使用 `select_wechat_template.py` 选择模板，再用 `apply_wechat_template.py` 套用模板。

用公众号文章链接保存模板：

```powershell
python .\skills\wechat-official-account\scripts\capture_wechat_template.py `
  --input "https://mp.weixin.qq.com/s/..." `
  --name "模板名称" `
  --description "适合什么文章" `
  --tags "AI,方法论,清单" `
  --content-types "教程,观点评论"
```

如果直接读取链接失败，或者微信页面限制了抓取，可以在浏览器打开该公众号文章，把网页保存为 HTML 文件，然后这样运行：

```powershell
python .\skills\wechat-official-account\scripts\capture_wechat_template.py `
  --input .\reference-article.html `
  --source-url "https://mp.weixin.qq.com/s/..." `
  --name "模板名称" `
  --description "适合什么文章" `
  --tags "AI,方法论,清单" `
  --content-types "教程,观点评论"
```

模板会保存到：

```text
skills/wechat-official-account/assets/templates/
```

重要文件：

- `catalog.md`：给人看的模板目录，包含标签、适用内容、风格说明。
- `index.json`：给脚本读取的模板索引。
- `<template-id>/template.json`：模板样式和元数据。
- `<template-id>/preview.html`：本地预览页面。

保存模板时建议认真填写标签，例如：

```text
AI,方法论,清单,产品复盘,观点评论,品牌故事,活动推广,教程,知识科普
```

后续自动选择模板时，脚本会参考文章标题、摘要、内容类型和标签，与模板目录里的标签和适用范围做匹配。

模板捕获只保存样式、结构、颜色、标签和占位片段，不应保存原文全文、付费内容、私密内容、图片或品牌资产，除非你拥有这些内容的使用权。

## 安全说明

- 不要把真实 `wechat.config.json`、`AppSecret`、`access_token`、草稿响应文件提交到 Git。
- 如果微信接口返回 `40164 invalid ip not in whitelist`，需要到微信公众平台把当前机器公网 IP 加入接口 IP 白名单。
- 如果返回 `40007 invalid media_id`，通常是封面 `thumb_media_id` 不存在、不是永久素材、来自其他公众号或已失效。
- 这个项目只创建草稿，不会发布文章。发布仍需你在微信公众平台后台人工确认。
