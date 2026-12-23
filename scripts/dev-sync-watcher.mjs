#!/usr/bin/env node
// R440 dev 同步 watcher——监听 dist 客户端文件，变更自动同步到 profile node_modules。
//
// 背景：client.js 是 web 插件（package.json dsh.client.platform=web, immediately=true），
// 改动只需在 GUI 按 Ctrl+Shift+R 即生效，无需重启宿主（历史重启全由服务端 src/index.js
// ＋MCP 子进程驱动，与客户端改动无关）。但 profile 的 node_modules 是 dist 的拷贝而非
// 链接，改动后须手动 cp。本 watcher 把「手动 cp」这一步自动化。
//
// 用法：
//   node scripts/dev-sync-watcher.mjs
//   node scripts/dev-sync-watcher.mjs <srcDir> <destFile>   # 可选：覆盖默认路径
//
// 迭代循环：编辑 dist/.../client.js → watcher 自动同步 → GUI 按 Ctrl+Shift+R 看效果。
//
// 纪律：只监听 dist（源）、只写 profile（目的）；不监听 profile——无循环触发。
// 启动即记录基线（不覆盖），仅在源文件 mtime/size 变化时同步——避免启动即全量重写。
// 轮询而非 fs.watch：Windows 下 fs.watch 对替换式写入易漏报，轮询更稳（600ms 足够开发迭代）。

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// 默认源＝本脚本所在仓库的 dist 插件目录（相对脚本定位，仓库内可移植）。
const DEFAULT_SRC = path.resolve(__dirname, '../dist/npm-plugin/software-engineering-cognition');
// 默认目的＝desktop profile 的插件拷贝（机器特定；可用第 2 个参数覆盖）。
const DEFAULT_DEST = 'C:/Users/small/.dsh/profiles/desktop/node_modules/@coco_water/dsh-plugin/client.js';

// 同步的客户端文件。client.js 是唯一 UI 迭代对象；locale/icon 随包发布、不进迭代环。
const SYNC_FILES = ['client.js'];
const POLL_MS = 600;

const srcDir = process.argv[2] ? path.resolve(process.argv[2]) : DEFAULT_SRC;
const destFile = process.argv[3] || DEFAULT_DEST;

const state = Object.create(null);

function stamp() {
  return new Date().toISOString().slice(11, 19);
}

function syncOne(name) {
  const src = path.join(srcDir, name);
  let st;
  try { st = fs.statSync(src); } catch (e) { return; } // 源未就绪，跳过本轮
  const prev = state[name];
  if (prev && prev.mtimeMs === st.mtimeMs && prev.size === st.size) return; // 无变化
  state[name] = { mtimeMs: st.mtimeMs, size: st.size };
  if (!prev) return; // 首轮仅记基线，不覆盖目的端
  try {
    fs.copyFileSync(src, destFile);
    console.log('[' + stamp() + '] sync ' + name + ' (' + st.size + 'B) -> profile');
  } catch (e) {
    console.error('[' + stamp() + '] sync FAILED ' + name + ': ' + (e && e.message ? e.message : e));
  }
}

function tick() {
  for (let i = 0; i < SYNC_FILES.length; i++) syncOne(SYNC_FILES[i]);
}

console.log('dev-sync-watcher 启动');
console.log('  源:   ' + srcDir);
console.log('  目的: ' + destFile);
console.log('  文件: ' + SYNC_FILES.join(', '));
console.log('  轮询: ' + POLL_MS + 'ms（Ctrl+C 停止；编辑 dist 后在 GUI 按 Ctrl+Shift+R）');
tick();
setInterval(tick, POLL_MS);
