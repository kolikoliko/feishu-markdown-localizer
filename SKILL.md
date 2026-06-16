---
name: feishu-markdown-localizer
description: Download and localize images from Feishu/Lark Markdown exports. Use when Codex needs to process Markdown files exported from Feishu/Lark docs, replace expiring internal-api-drive-stream.feishu.cn image links with local relative links, preserve images under images/<markdown base name>.assets/, validate missing image references, or batch clean up exported .md files for Obsidian/Typora/local vault use.
---

# Feishu Markdown Localizer

## Purpose

Use this skill to turn Feishu/Lark Markdown exports into durable local Markdown notes. Feishu exports often keep images as expiring `internal-api-drive-stream.feishu.cn` authcode URLs; download them immediately and rewrite the note to local assets.

## Workflow

1. Identify the target `.md` file or directory. If the user asks for "one first", process only one file and report the result before batch work.
2. Preserve the vault convention: each note stores images in `images/<markdown base name>.assets/` relative to the vault root or current working directory.
3. Run `scripts/localize_feishu_markdown.py` from this skill rather than retyping download logic.
4. Verify that:
   - no Feishu image URLs remain unless downloads failed,
   - every rewritten local image reference resolves to a real file,
   - the number of downloaded files matches the number of rewritten references.
5. Report the processed file(s), downloaded count, failed count, asset folder, and any unresolved URLs.

## Script

Run from the Markdown vault root when possible:

```powershell
python C:\Users\kolik\.codex\skills\feishu-markdown-localizer\scripts\localize_feishu_markdown.py "MATLAB机械臂入门.md"
```

Batch process several files:

```powershell
python C:\Users\kolik\.codex\skills\feishu-markdown-localizer\scripts\localize_feishu_markdown.py "MATLAB机械臂入门.md" "Moveit &&  gazebo.md"
```

Process every Markdown file under the current directory:

```powershell
python C:\Users\kolik\.codex\skills\feishu-markdown-localizer\scripts\localize_feishu_markdown.py . --recursive
```

Useful options:

- `--dry-run`: show what would be changed without downloading or editing.
- `--assets-root images`: choose the shared assets root; default is `images`.
- `--overwrite`: replace existing downloaded files with the same generated names.
- `--no-url-encode`: write Chinese paths directly instead of percent-encoding folder names.

## Notes

- Feishu authcode URLs can expire quickly. If downloads fail with HTTP 400/403, ask the user to re-export or re-open the Feishu document and retry while links are fresh.
- Keep unrelated Markdown content unchanged. Only rewrite image references whose URL host is a Feishu/Lark download host.
- Use percent-encoded Markdown paths by default for spaces and non-ASCII names, for example `images/MATLAB%E6%9C%BA%E6%A2%B0%E8%87%82%E5%85%A5%E9%97%A8.assets/image-01.png`.
- Do not invent local paths for placeholder text, old absolute paths, or non-Feishu URLs. Report them separately if they block rendering.
