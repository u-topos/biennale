#!/usr/bin/env python3
"""Receive exactly one approved generated WEB delivery. Never compile APP."""
import argparse, json, re, shutil, subprocess
from pathlib import Path
from merge_publii import hash_directory, forbid_links, fail
SHA=re.compile(r"[0-9a-f]{40}\Z")
KEYS={"schema","delivery_commit","source_sha","app_tree","files","bytes"}
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
def validate(delivery,approval):
    if set(approval)!=KEYS or approval["schema"]!=1:fail("invalid approval schema")
    for key in ("delivery_commit","source_sha","app_tree"):
        if not SHA.fullmatch(str(approval[key])):fail("invalid "+key)
    if git(delivery,"rev-parse","HEAD")!=approval["delivery_commit"]:fail("delivery commit mismatch")
    if git(delivery,"rev-parse","HEAD:app")!=approval["app_tree"]:fail("approved APP tree mismatch")
    roots=set(git(delivery,"ls-tree","--name-only","HEAD").splitlines())
    if roots!={"app",".web-delivery.json"}:fail("delivery contains non-artifact paths")
    if git(delivery,"status","--porcelain","--untracked-files=all"):fail("delivery working tree modified")
    manifest=json.loads((delivery/".web-delivery.json").read_text())
    for k in ("schema","source_sha","app_tree","files","bytes"):
        if manifest.get(k)!=approval[k]:fail("manifest mismatch "+k)
    app=delivery/"app"
    forbid_links(app)
    if not (app/"index.html").is_file() or not (app/"_expo").is_dir():fail("incomplete APP")
    files=[p for p in app.rglob("*") if p.is_file()]
    if not files or len(files)!=approval["files"] or sum(p.stat().st_size for p in files)!=approval["bytes"]:fail("APP count/byte mismatch")
    return hash_directory(app)
def receive(delivery,approval,output):
    expected=validate(delivery,approval)
    marker_path=output/".utopos-deploy.json"
    marker=json.loads(marker_path.read_text())
    if marker.get("status")!="PRODUCTION" or not SHA.fullmatch(str(marker.get("site_main",""))):fail("invalid assembled marker")
    current=output/"app"
    if not current.is_dir() or not (output/".nojekyll").is_file() or (output/"CNAME").read_text().strip()!="utopos-biennale.net":fail("invalid site output")
    if current.is_symlink():fail("APP path symlink")
    old_hash=hash_directory(current)
    if old_hash!=expected:
        shutil.rmtree(current)
        shutil.copytree(delivery/"app",current)
    if hash_directory(current)!=expected:fail("copied APP digest mismatch")
    marker.update(app_web_adaptation=approval["source_sha"],app_snapshot_sha256=expected,app_git_tree=approval["app_tree"],app_delivery_commit=approval["delivery_commit"],web_source="approved immutable WEB delivery in biennale",publisher="biennale/site-control")
    marker_path.write_text(json.dumps(marker,indent=2,ensure_ascii=False)+"\n")
    print("APP_DELIVERY_VERIFIED",json.dumps({"source":approval["source_sha"],"tree":approval["app_tree"],"commit":approval["delivery_commit"],"changed":old_hash!=expected,"sha256":expected}))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--delivery",type=Path,required=True)
    p.add_argument("--approval",type=Path,required=True)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    approval=json.loads(a.approval.read_text())
    if a.output:receive(a.delivery,approval,a.output)
    else:print("APP_DELIVERY_VALIDATED",validate(a.delivery,approval))
if __name__=="__main__":main()
