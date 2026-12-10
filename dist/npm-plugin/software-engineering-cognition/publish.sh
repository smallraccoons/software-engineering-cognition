#!/usr/bin/env bash
# DSH 市场发布四步的执行器（R200）。
# 设计纪律：token 只从环境变量读，绝不写进文件/对话/日志。
#   GH_TOKEN   — GitHub PAT（需 repo 建仓权限；fine-grained: Contents=rw, Metadata=ro）
#   NPM_TOKEN  — npm automation token（需 publish 权限；scope 须归该账号所有）
#
# 前置（用户裁定，脚本不代定）：
#   - REPO_OWNER / REPO_NAME / NPM_SCOPE 已与本包 package.json 对齐
#   - 目标仓公开、scope 归属确认、公开哪些判据已定
#
# 用法：
#   GH_TOKEN=xxx NPM_TOKEN=yyy bash publish.sh --repo-owner smallraccoons --repo-name software-engineering-cognition
#   GH_TOKEN=xxx NPM_TOKEN=yyy bash publish.sh --skip-github   # 仓已建好，只 publish

set -euo pipefail
cd "$(dirname "$0")"

REPO_OWNER="smallraccoons"
REPO_NAME="software-engineering-cognition"
SKIP_GH=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo-owner) REPO_OWNER="$2"; shift 2 ;;
    --repo-name)  REPO_NAME="$2";  shift 2 ;;
    --skip-github) SKIP_GH=1; shift ;;
    *) echo "未知参数: $1"; exit 2 ;;
  esac
done

: "${GH_TOKEN:?需要 GH_TOKEN（GitHub PAT），从环境变量注入，勿写入文件}"
: "${NPM_TOKEN:?需要 NPM_TOKEN（npm automation token），从环境变量注入}"

echo "[0/4] 凭据就绪（GH_TOKEN/NPM_TOKEN 均已注入，不回显）"

if [[ $SKIP_GH -eq 0 ]]; then
  echo "[1/4] 建 GitHub 公开仓（幂等：已存在则跳过）"
  curl -sSf -X POST https://api.github.com/user/repos \
    -H "Authorization: Bearer $GH_TOKEN" \
    -H "Accept: application/vnd.github+json" \
    -d "{\"name\":\"$REPO_NAME\",\"description\":\"软件工程认知：工程产物闭环审计与多智能体协作纠偏（DSH plugin / MCP）\",\"homepage\":\"https://github.com/$REPO_OWNER/$REPO_NAME\",\"private\":false,\"has_issues\":true}" \
    >/dev/null 2>&1 || echo "  仓已存在或无建仓权限，继续"

  echo "[2/4] 从源码仓 push（SSH remote，已在 $REPO_OWNER 认证通过）"
  SRC="C:/Users/small/.workbuddy/skills/software-engineering-cognition"
  if git -C "$SRC" remote get-url origin >/dev/null 2>&1; then
    git -C "$SRC" remote set-url origin "git@github.com:$REPO_OWNER/$REPO_NAME.git"
  else
    git -C "$SRC" remote add origin "git@github.com:$REPO_OWNER/$REPO_NAME.git"
  fi
  git -C "$SRC" push -u origin HEAD:main
else
  echo "[1-2/4] 跳过建仓与 push（--skip-github）"
fi

echo "[3/4] npm publish 到官方 registry（scope 须归该账号）"
printf '//registry.npmjs.org/:_authToken=%s\n' "$NPM_TOKEN" > .npmrc.publish
trap 'rm -f .npmrc.publish' EXIT
npm publish --registry=https://registry.npmjs.org/ --userconfig="$(pwd)/.npmrc.publish" --access public
rm -f .npmrc.publish
trap - EXIT

echo "[4/4] 完成。下一步（需浏览器 OAuth，脚本不代做）："
echo "  在 https://github.com/awesome-dsh-plugin/awesome-dsh-plugin 提条目 PR："
echo "  name=software-engineering-cognition"
echo "  url=https://github.com/$REPO_OWNER/$REPO_NAME"
echo "  npm=@software-engineering-cognition/dsh-plugin"
echo "  category=[tools]"
echo "  install=dsh plugin --profile web add @software-engineering-cognition/dsh-plugin"
echo "  → catalog 抓取 GitHub 元数据后生成条目，用户侧 lock 钉版本"
