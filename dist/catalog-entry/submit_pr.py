#!/usr/bin/env python3
"""向 awesome-dsh-plugin 提交 software-engineering-cognition catalog 条目 PR。

前置（已实证，R220）：
  - fork smallraccoons/awesome-dsh-plugin 已创建
  - PAT scopes gist/repo/workflow（git credential fill 可取）
  - 上游 main base = 260bdb73fde1
  - 仓库创建满 24h → 北京 15:42 达标

用法：
  python submit_pr.py --check     # 只校验前置 + 时间窗，不写
  python submit_pr.py --submit    # 建分支→写条目→开 PR（带时间窗守卫）
"""
import argparse
import base64
import datetime
import json
import subprocess
import sys
import urllib.error
import urllib.request

UPSTREAM = "awesome-dsh-plugin/awesome-dsh-plugin"
FORK = "smallraccoons/awesome-dsh-plugin"
ENTRY_REL = "data/plugins/smallraccoons__software-engineering-cognition--dist-npm-plugin-software-engineering-cognition.yml"
BRANCH = "add-software-engineering-cognition"
ELIGIBLE = datetime.datetime.fromisoformat("2026-12-10T07:42:33+00:00") + datetime.timedelta(days=1)


def token():
    """从 git credential 取 PAT（不落盘、不打印）。"""
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise RuntimeError("no credential token")


def api(method, path, tok, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("https://api.github.com" + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + tok,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "r220-catalog-submit"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            raw = r.read().decode()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        return e.code, json.loads(raw) if raw else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--submit", action="store_true")
    a = ap.parse_args()
    if not (a.check or a.submit):
        ap.error("need --check or --submit")

    tok = token()
    now = datetime.datetime.now(datetime.timezone.utc)
    remain = (ELIGIBLE - now).total_seconds()

    # 1. 认证身份
    st, user = api("GET", "/user", tok)
    print("[1] auth: HTTP %s login=%s" % (st, user.get("login")))
    assert st == 200 and user.get("login") == "smallraccoons"

    # 2. fork 状态
    st, fork = api("GET", "/repos/" + FORK, tok)
    print("[2] fork: HTTP %s full_name=%s fork=%s" % (st, fork.get("full_name"), fork.get("fork")))
    assert st == 200 and fork.get("fork") is True

    # 3. 时间窗守卫
    print("[3] time window: eligible=%s now=%s remain=%.0fs" %
          (ELIGIBLE.isoformat(), now.strftime("%Y-%m-%dT%H:%M:%SZ"), remain))
    if a.check:
        print("[check] all preconditions OK; window %s" % ("OPEN" if remain <= 0 else "NOT OPEN yet"))
        return
    if remain > 0:
        print("[abort] window not open, %.0fs remaining — no write performed" % remain)
        sys.exit(2)

    # 4. 取 fork 默认分支 HEAD sha
    st, repo = api("GET", "/repos/" + FORK, tok)
    default = repo.get("default_branch", "main")
    st, ref = api("GET", "/repos/%s/git/ref/heads/%s" % (FORK, default), tok)
    base_sha = ref["object"]["sha"]
    print("[4] fork HEAD: %s @ %s" % (base_sha[:12], default))

    # 5. 建分支（幂等：已存在则跳过）
    st, _ = api("POST", "/repos/%s/git/refs" % FORK, tok,
                {"ref": "refs/heads/" + BRANCH, "sha": base_sha})
    if st == 422:
        print("[5] branch exists → reuse")
    else:
        print("[5] branch created: HTTP %s" % st)
        assert st == 201

    # 6. 写条目文件（本地读取，base64）
    with open("dist/catalog-entry/" + ENTRY_REL.split("/")[-1], "r", encoding="utf-8") as f:
        content = f.read()
    payload = {"message": "Add software-engineering-cognition catalog entry (dev)",
               "content": base64.b64encode(content.encode()).decode(),
               "branch": BRANCH}
    st, res = api("PUT", "/repos/%s/contents/%s" % (FORK, ENTRY_REL), tok, payload)
    print("[6] entry file: HTTP %s path=%s" % (st, res.get("content", {}).get("path", ENTRY_REL)))
    assert st in (200, 201)

    # 7. 开 PR
    st, pr = api("POST", "/repos/%s/pulls" % UPSTREAM, tok,
                 {"title": "Add software-engineering-cognition (dev)",
                  "head": "smallraccoons:" + BRANCH,
                  "base": "main",
                  "body": "Adds `@coco_water/dsh-plugin` (software-engineering-cognition): a cognition-engineering plugin exposing 5 MCP tools (gate, gap probe, scope, write-points, landing-link).\n\n- Category: dev\n- Repo created: 2026-12-10 (>= 1 day)\n- dsh.bundle manifest: `dist/npm-plugin/software-engineering-cognition/package.json` → `cordis.patch.yml`\n- Install verified: `dsh plugin add @coco_water/dsh-plugin@0.1.7` EXIT=0, selftest 6/6 PASS\n- This is a monorepo subpackage entry (slug uses `--dist-npm-plugin-software-engineering-cognition`)."})
    print("[7] PR: HTTP %s" % st)
    if st == 201:
        print("    html_url=%s" % pr.get("html_url"))
        print("    number=%s base=%s head=%s" % (pr.get("number"), (pr.get("base") or {}).get("sha", "")[:12], pr.get("head", {}).get("ref")))
    else:
        print("    response=%s" % json.dumps(pr, ensure_ascii=False)[:400])
        sys.exit(3)


if __name__ == "__main__":
    main()
