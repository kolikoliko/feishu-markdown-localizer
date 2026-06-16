#!/usr/bin/env python3
"""Localize images from Feishu/Lark Markdown exports."""

from __future__ import annotations

import argparse
import mimetypes
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


IMAGE_RE = re.compile(r"!\[([^\]]*)\]\((https?://[^)]+)\)")
FEISHU_HOST_MARKERS = (
    "internal-api-drive-stream.feishu.cn",
    "internal-api-drive-stream.larksuite.com",
    "feishu.cn/space/api/box/stream/download",
    "larksuite.com/space/api/box/stream/download",
)


@dataclass
class DownloadResult:
    md_path: Path
    total_feishu_refs: int = 0
    downloaded: int = 0
    rewritten: int = 0
    failed: int = 0
    missing_local_refs: int = 0
    asset_dir: Path | None = None


def is_feishu_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    haystack = f"{parsed.netloc}{parsed.path}"
    return any(marker in haystack for marker in FEISHU_HOST_MARKERS)


def extension_from_bytes(data: bytes, content_type: str | None) -> str:
    if content_type:
        content_type = content_type.split(";", 1)[0].strip().lower()
        guessed = mimetypes.guess_extension(content_type)
        if guessed == ".jpe":
            guessed = ".jpg"
        if guessed:
            return guessed

    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return ".gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.lstrip().startswith(b"<svg"):
        return ".svg"
    return ".bin"


def unique_path(asset_dir: Path, stem: str, ext: str, overwrite: bool) -> Path:
    candidate = asset_dir / f"{stem}{ext}"
    if overwrite or not candidate.exists():
        return candidate
    n = 2
    while True:
        candidate = asset_dir / f"{stem}-{n}{ext}"
        if not candidate.exists():
            return candidate
        n += 1


def markdown_ref(md_parent: Path, file_path: Path, url_encode: bool) -> str:
    rel = file_path.relative_to(md_parent).as_posix()
    if not url_encode:
        return rel
    parts = rel.split("/")
    return "/".join(urllib.parse.quote(part) for part in parts)


def download(url: str, timeout: int) -> tuple[bytes, str | None]:
    req = urllib.request.Request(url, headers={"User-Agent": "Codex Feishu Markdown Localizer"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read(), response.headers.get("Content-Type")


def local_image_refs(markdown: str) -> list[str]:
    refs: list[str] = []
    for match in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", markdown):
        target = match.group(1)
        if not urllib.parse.urlparse(target).scheme:
            refs.append(target)
    return refs


def unresolved_local_refs(md_path: Path, markdown: str) -> list[str]:
    missing: list[str] = []
    for ref in local_image_refs(markdown):
        decoded = urllib.parse.unquote(ref)
        candidate = (md_path.parent / decoded).resolve()
        if not candidate.exists():
            missing.append(ref)
    return missing


def process_file(md_path: Path, args: argparse.Namespace) -> DownloadResult:
    md_path = md_path.resolve()
    result = DownloadResult(md_path=md_path)
    text = md_path.read_text(encoding="utf-8")
    matches = [m for m in IMAGE_RE.finditer(text) if is_feishu_url(m.group(2))]
    result.total_feishu_refs = len(matches)

    if not matches:
        result.missing_local_refs = len(unresolved_local_refs(md_path, text))
        return result

    asset_dir = md_path.parent / args.assets_root / f"{md_path.stem}.assets"
    result.asset_dir = asset_dir
    new_text = text

    if not args.dry_run:
        asset_dir.mkdir(parents=True, exist_ok=True)

    for index, match in enumerate(matches, start=1):
        alt, url = match.group(1), match.group(2)
        stem = f"image-{index:02d}"

        if args.dry_run:
            result.downloaded += 1
            result.rewritten += 1
            continue

        try:
            data, content_type = download(url, args.timeout)
            ext = extension_from_bytes(data, content_type)
            output_path = unique_path(asset_dir, stem, ext, args.overwrite)
            output_path.write_bytes(data)
            ref = markdown_ref(md_path.parent, output_path, args.url_encode)
            replacement = f"![{alt}]({ref})"
            new_text = new_text.replace(match.group(0), replacement, 1)
            result.downloaded += 1
            result.rewritten += 1
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            result.failed += 1
            print(f"[FAIL] {md_path.name} image-{index:02d}: {exc}", file=sys.stderr)

    if not args.dry_run and new_text != text:
        md_path.write_text(new_text, encoding="utf-8", newline="")

    result.missing_local_refs = len(unresolved_local_refs(md_path, new_text))
    return result


def collect_markdown(paths: list[Path], recursive: bool) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            pattern = "**/*.md" if recursive else "*.md"
            files.extend(sorted(path.glob(pattern)))
        elif path.suffix.lower() == ".md":
            files.append(path)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="Markdown files or directories")
    parser.add_argument("--recursive", action="store_true", help="Recurse into directories")
    parser.add_argument("--assets-root", default="images", help="Assets root relative to each Markdown file")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite generated image names")
    parser.add_argument("--dry-run", action="store_true", help="Plan changes without writing files")
    parser.add_argument("--timeout", type=int, default=45, help="Download timeout in seconds")
    parser.add_argument("--no-url-encode", dest="url_encode", action="store_false", help="Write raw local paths")
    parser.set_defaults(url_encode=True)
    args = parser.parse_args()

    md_files = collect_markdown(args.paths, args.recursive)
    if not md_files:
        print("No Markdown files found.", file=sys.stderr)
        return 2

    totals = DownloadResult(md_path=Path("<total>"))
    for md_path in md_files:
        result = process_file(md_path, args)
        totals.total_feishu_refs += result.total_feishu_refs
        totals.downloaded += result.downloaded
        totals.rewritten += result.rewritten
        totals.failed += result.failed
        totals.missing_local_refs += result.missing_local_refs
        asset_dir = str(result.asset_dir) if result.asset_dir else ""
        print(
            f"{result.md_path}: feishu_refs={result.total_feishu_refs} "
            f"downloaded={result.downloaded} rewritten={result.rewritten} "
            f"failed={result.failed} missing_local_refs={result.missing_local_refs} "
            f"asset_dir={asset_dir}"
        )

    print(
        f"TOTAL: feishu_refs={totals.total_feishu_refs} downloaded={totals.downloaded} "
        f"rewritten={totals.rewritten} failed={totals.failed} "
        f"missing_local_refs={totals.missing_local_refs}"
    )
    return 1 if totals.failed or totals.missing_local_refs else 0


if __name__ == "__main__":
    raise SystemExit(main())
