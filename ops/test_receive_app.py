#!/usr/bin/env python3
"""Only new delivery acceptance/rollback tests; no repeat of prior Publii tests."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
from receive_app import validate, receive, git
def command(root,*args):subprocess.check_call(["git","-C",str(root),*args],stdout=subprocess.DEVNULL)
def snapshot(root):
    from merge_publii import hash_directory
    return hash_directory(root)
def reject(fn):
    try:fn()
    except SystemExit:return
    raise AssertionError("unapproved delivery accepted")
def main():
    delivery,approval_file,pages=map(Path,sys.argv[1:])
    approval=json.loads(approval_file.read_text())
    original_hash=validate(delivery,approval)
    assert snapshot(pages/"app")==original_hash
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        assembled=root/"pages";shutil.copytree(pages,assembled,ignore=shutil.ignore_patterns(".git"))
        before={p.relative_to(assembled).as_posix():p.read_bytes() for p in assembled.rglob("*") if p.is_file() and p.relative_to(assembled).parts[0]!="app" and p.name!=".utopos-deploy.json"}
        receive(delivery,approval,assembled)
        assert snapshot(assembled/"app")==original_hash
        fake=root/"delivery";shutil.copytree(delivery,fake,ignore=shutil.ignore_patterns(".git"))
        command(fake,"init","-q");command(fake,"config","user.email","test@example.invalid");command(fake,"config","user.name","Test")
        (fake/"app"/"delivery-synthetic-test.txt").write_text("synthetic delivery test only")
        command(fake,"add","app");tree=git(fake,"write-tree")
        app_tree=git(fake,"rev-parse",tree+":app")
        f=[p for p in (fake/"app").rglob("*") if p.is_file()]
        m={"schema":1,"source_sha":"1"*40,"app_tree":app_tree,"files":len(f),"bytes":sum(p.stat().st_size for p in f)}
        (fake/".web-delivery.json").write_text(json.dumps(m))
        command(fake,"add",".web-delivery.json");command(fake,"commit","-qm","synthetic delivery")
        candidate=dict(m,delivery_commit=git(fake,"rev-parse","HEAD"))
        reject(lambda:receive(fake,approval,assembled))
        reject(lambda:receive(fake,dict(candidate,app_tree="2"*40),assembled))
        receive(fake,candidate,assembled)
        assert (assembled/"app"/"delivery-synthetic-test.txt").is_file()
        assert json.loads((assembled/".utopos-deploy.json").read_text())["app_web_adaptation"]=="1"*40
        receive(delivery,approval,assembled)
        assert snapshot(assembled/"app")==original_hash
        assert not (assembled/"app"/"delivery-synthetic-test.txt").exists()
        after={p.relative_to(assembled).as_posix():p.read_bytes() for p in assembled.rglob("*") if p.is_file() and p.relative_to(assembled).parts[0]!="app" and p.name!=".utopos-deploy.json"}
        assert before==after
        assert json.loads((assembled/".utopos-deploy.json").read_text())["app_web_adaptation"]==approval["source_sha"]
    print("NEW_DELIVERY_AND_FORWARD_ROLLBACK_PASS",original_hash)
if __name__=="__main__":main()
