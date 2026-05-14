# WeChat Official Account API Notes

Official docs checked on 2026-05-14:

- Stable access token: https://developers.weixin.qq.com/doc/service/api/base/api_getstableaccesstoken.html
- Normal access token: https://developers.weixin.qq.com/doc/service/api/base/api_getaccesstoken.html
- Add draft: https://developers.weixin.qq.com/doc/service/api/draftbox/draftmanage/api_draft_add
- Upload article body image: https://developers.weixin.qq.com/doc/service/api/material/permanent/api_uploadimage
- Add permanent material: https://developers.weixin.qq.com/doc/service/api/material/permanent/api_addmaterial

## Endpoints

`POST https://api.weixin.qq.com/cgi-bin/stable_token`

Body:

```json
{
  "grant_type": "client_credential",
  "appid": "APPID",
  "secret": "APPSECRET",
  "force_refresh": false
}
```

Returns `access_token` and `expires_in`. Do not force refresh by default; the official docs note that forced refresh invalidates the previous token and is rate-limited.

`POST https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token=ACCESS_TOKEN`

Multipart form field: `media=@image.jpg`. This is for images embedded inside article content. The returned `url` is safe to use in `<img src="...">`. The official notes say body images must come from this endpoint; external image URLs can be filtered. The endpoint accepts JPG/PNG under 1 MB.

`POST https://api.weixin.qq.com/cgi-bin/material/add_material?access_token=ACCESS_TOKEN&type=image`

Multipart form field: `media=@cover.jpg`. Use this for a cover image when the user does not already provide `thumb_media_id`. The returned `media_id` can be used as `thumb_media_id` for a news draft. The endpoint also supports `type=thumb`, but article covers usually use permanent image material.

`POST https://api.weixin.qq.com/cgi-bin/draft/add?access_token=ACCESS_TOKEN`

Body:

```json
{
  "articles": [
    {
      "article_type": "news",
      "title": "TITLE",
      "author": "AUTHOR",
      "digest": "DIGEST",
      "content": "HTML",
      "content_source_url": "https://example.com",
      "thumb_media_id": "PERMANENT_MEDIA_ID",
      "need_open_comment": 0,
      "only_fans_can_comment": 0
    }
  ]
}
```

Successful response returns `media_id`.

## Practical Limits

- `title`: 32 Chinese characters or fewer.
- `author`: 16 Chinese characters or fewer.
- `digest`: 128 Chinese characters or fewer.
- `content_source_url`: under 1 KB.
- `content`: WeChat currently describes several content limits together; enforce fewer than 20,000 characters and under 1 MB UTF-8, and warn for unusually large inline HTML. The API response is authoritative.
- `thumb_media_id`: required for `article_type=news`; it must be a permanent media ID.

## Common Failures

- `40164 invalid ip not in whitelist`: add the current server IP to the Official Account IP whitelist.
- `40007 invalid media_id`: cover `thumb_media_id` is wrong, expired, from another account, or not permanent.
- `40005 invalid file type`: image format is unsupported; use JPG or PNG.
- `40009 invalid image size`: image is too large; compress to under the endpoint limit.
- Permission errors: check that the account type and API permission set support draft/material APIs.

## Security

- Treat `AppSecret` and access tokens as secrets.
- Never store credentials in article files, skill files, screenshots, example files, or git history.
- Prefer command-line secret injection, environment variables, a local untracked `wechat.config.json`, or the user's secret manager.
- Do not print access tokens in command output.
