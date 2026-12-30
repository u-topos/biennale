#!/usr/bin/env python3
"""Merge the current Publii output into the last published Pages snapshot.

This program never builds or changes /app/. It refuses to modify reserved
directories and fails closed on unexpected site shrinkage or missing markers.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import subprocess
from pathlib import Path

DOMAIN = "utopos-biennale.net"
RESERVED = {
    ".git", ".github", ".nojekyll", ".utopos-deploy.json",
    "app", "web-preview", "xr-preview", "webxr",
}
# Exact accidentally published duplicate from 30 Dec 2026; no general shrink exception.
LEGACY_DUPLICATE_SITE_TREE = "f6316b577a0243c9142db60d0ee324f390e17952"
SHA = re.compile(r"[0-9a-f]{40}\Z")


def fail(message):
    raise SystemExit("REFUSED: " + message)


def require_file(path):
    if not path.is_file():
        fail("missing file: " + str(path))


def forbid_links(root, skip_git=False):
    for path in root.rglob("*"):
        if skip_git and ".git" in path.relative_to(root).parts:
            continue
        if path.is_symlink():
            fail("symbolic link not allowed: " + str(path))


def hash_directory(root):
    if not root.is_dir():
        fail("missing directory: " + str(root))
    sha = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        relative = path.relative_to(root).as_posix()
        sha.update(relative.encode("utf-8") + b"\0")
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(chunk)
    return sha.hexdigest()


def count_files(root, ignore_reserved=False):
    return sum(
        1 for p in root.rglob("*")
        if p.is_file()
        and ".git" not in p.relative_to(root).parts
        and (not ignore_reserved or p.relative_to(root).parts[0] not in RESERVED)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", required=True, type=Path)
    parser.add_argument("--published", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--site-sha", required=True)
    args = parser.parse_args()
    site, published, output = args.site, args.published, args.output
    if not SHA.fullmatch(args.site_sha):
        fail("invalid site SHA")
    for path in (site, published, output):
        if not path.is_dir():
            fail("missing directory: " + str(path))
    if output.resolve() in (site.resolve(), published.resolve()):
        fail("output must be an isolated snapshot")
    require_file(site / "index.html")
    require_file(site / "CNAME")
    require_file(published / "index.html")
    require_file(published / "CNAME")
    require_file(published / ".nojekyll")
    require_file(published / ".utopos-deploy.json")
    require_file(published / "app" / "index.html")
    if not (published / "app" / "_expo").is_dir():
        fail("existing /app/_expo missing")
    if (site / "CNAME").read_text(encoding="utf-8").strip() != DOMAIN:
        fail("Publii CNAME is not " + DOMAIN)
    if (published / "CNAME").read_text(encoding="utf-8").strip() != DOMAIN:
        fail("published CNAME is not " + DOMAIN)
    if not (site / "media" / "website" / "favicon-2.png").is_file():
        fail("Publii favicon missing")
    for name in RESERVED - {".git"}:
        if (site / name).exists() or (site / name).is_symlink():
            fail("Publii attempted to supply reserved path: " + name)
    forbid_links(site, skip_git=True)
    forbid_links(published, skip_git=True)
    marker = json.loads((published / ".utopos-deploy.json").read_text(encoding="utf-8"))
    if marker.get("status") != "PRODUCTION":
        fail("invalid previous deployment marker")
    if not SHA.fullmatch(str(marker.get("site_main", ""))):
        fail("invalid previous site SHA")
    app_sha = marker.get("app_web_adaptation")
    if not SHA.fullmatch(str(app_sha)):
        fail("invalid approved APP SHA in marker")
    # Publii must generate directly into main root. Never publish a duplicate site/.
    if (site / "site").exists():
        fail("Publii sync must target repository root, not site/")
    old_site_count = count_files(published, ignore_reserved=True)
    if (published / "site").exists():
        # One-time recovery only: the exact known duplicate is not real site content.
        tree = subprocess.run(
            ["git", "-C", str(published), "rev-parse", "HEAD:site"],
            capture_output=True, text=True, check=False,
        )
        if tree.returncode or tree.stdout.strip() != LEGACY_DUPLICATE_SITE_TREE:
            fail("unexpected nested site/ in previous publication")
        old_site_count -= count_files(published / "site")
    new_site_count = count_files(site, ignore_reserved=True)
    if old_site_count < 1 or new_site_count < old_site_count * 0.8:
        fail(f"unexpected Publii file shrinkage: {old_site_count} -> {new_site_count}")
    if (output / ".git").exists():
        fail("output must not contain Git metadata")
    # The caller seeded output by copying the deployed snapshot, excluding .git.
    # Only replace Publii-owned paths; all reserved paths stay byte-identical.
    original_app_hash = hash_directory(published / "app")
    if hash_directory(output / "app") != original_app_hash:
        fail("output was not seeded from the published APP")
    for entry in output.iterdir():
        if entry.name in RESERVED:
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    for entry in site.iterdir():
        if entry.name == ".git":
            continue
        target = output / entry.name
        if entry.is_dir():
            shutil.copytree(entry, target)
        else:
            shutil.copy2(entry, target)
    marker["site_main"] = args.site_sha
    # Retain exact APP source SHA and all other APP metadata.
    marker["app_web_adaptation"] = app_sha
    marker["app_snapshot_sha256"] = original_app_hash
    marker["publisher"] = "biennale/site-control"
    (output / ".utopos-deploy.json").write_text(
        json.dumps(marker, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    require_file(output / ".nojekyll")
    require_file(output / "index.html")
    require_file(output / "CNAME")
    require_file(output / "app" / "index.html")
    if (output / "CNAME").read_text(encoding="utf-8").strip() != DOMAIN:
        fail("assembled CNAME drift")
    if hash_directory(output / "app") != original_app_hash:
        fail("APP bytes changed during Publii merge")
    for name in ("web-preview", "xr-preview", "webxr", ".github"):
        if (published / name).exists() and hash_directory(output / name) != hash_directory(published / name):
            fail("reserved directory changed: " + name)
    print(json.dumps({
        "result": "VALIDATED",
        "site_main_before": marker.get("previous_site_main", ""),
        "site_main_after": args.site_sha,
        "app_web_adaptation": app_sha,
        "app_tree_sha256": original_app_hash,
        "publii_files_before": old_site_count,
        "publii_files_after": new_site_count,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
