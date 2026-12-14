#!/usr/bin/env python3
"""Non-publishing integration tests using copies of real Publii and Pages snapshots."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def copy_snapshot(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".git"))


def digest(root):
    h = hashlib.sha256()
    for file in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(file.relative_to(root).as_posix().encode() + b"\0")
        with file.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
    return h.hexdigest()


def run_merge(script, site, published, output, sha, expect_success=True):
    output.mkdir()
    for entry in published.iterdir():
        if entry.name == ".git":
            continue
        target = output / entry.name
        if entry.is_dir():
            shutil.copytree(entry, target)
        else:
            shutil.copy2(entry, target)
    run = subprocess.run(
        [sys.executable, str(script), "--site", str(site),
         "--published", str(published), "--output", str(output),
         "--site-sha", sha],
        capture_output=True, text=True,
    )
    if (run.returncode == 0) != expect_success:
        raise AssertionError(
            f"merge status={run.returncode}, expected_success={expect_success}: "
            + run.stdout[-1000:] + run.stderr[-1000:]
        )
    return run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--published", type=Path, required=True)
    parser.add_argument("--script", type=Path, required=True)
    args = parser.parse_args()
    site = args.site.resolve()
    published = args.published.resolve()
    script = args.script.resolve()
    old_marker = json.loads((published / ".utopos-deploy.json").read_text())
    old_app_digest = digest(published / "app")
    fake_sha = "1" * 40
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        staged_site = root / "new-publii"
        copy_snapshot(site, staged_site)
        added = staged_site / "__site_publisher_synthetic_sync_test.txt"
        added.write_text("Publii only. The APP must not change.\n", encoding="utf-8")
        new_snapshot = root / "next-pages"
        run_merge(script, staged_site, published, new_snapshot, fake_sha)
        assert (new_snapshot / added.name).read_bytes() == added.read_bytes()
        assert digest(new_snapshot / "app") == old_app_digest
        assert (new_snapshot / ".nojekyll").is_file()
        assert (new_snapshot / "CNAME").read_bytes() == (published / "CNAME").read_bytes()
        assert json.loads((new_snapshot / ".utopos-deploy.json").read_text())["site_main"] == fake_sha
        assert json.loads((new_snapshot / ".utopos-deploy.json").read_text())["app_web_adaptation"] == old_marker["app_web_adaptation"]
        for name in ("web-preview", "webxr", "xr-preview"):
            if (published / name).exists():
                assert digest(new_snapshot / name) == digest(published / name)
        # Rollback: restore original site snapshot as a NEW forward snapshot.
        rollback = root / "rollback-pages"
        run_merge(script, site, new_snapshot, rollback, old_marker["site_main"])
        assert not (rollback / added.name).exists()
        assert digest(rollback / "app") == old_app_digest
        assert (rollback / "index.html").read_bytes() == (site / "index.html").read_bytes()
        assert (rollback / ".nojekyll").is_file()
        # A Publii source containing a reserved /app must be refused.
        (staged_site / "app").mkdir()
        (staged_site / "app" / "index.html").write_text("MALICIOUS", encoding="utf-8")
        forbidden = root / "forbidden-pages"
        run_merge(script, staged_site, published, forbidden, fake_sha, expect_success=False)
        # Missing CNAME must also fail.
        shutil.rmtree(staged_site / "app")
        (staged_site / "CNAME").unlink()
        bad_cname = root / "bad-cname-pages"
        run_merge(script, staged_site, published, bad_cname, fake_sha, expect_success=False)
    print("PASS: synthetic Publii Sync adds site file without touching /app/")
    print("PASS: forward rollback restores site without touching /app/")
    print("PASS: reserved /app/ injection and missing CNAME are rejected")
    print("APP snapshot sha256:", old_app_digest)


if __name__ == "__main__":
    main()
