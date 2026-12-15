#!/usr/bin/env node
// npm plugin 包自证（R194）：结构 + 协议链 + 工具名口径，三项全过才算可打包。
import { McpBridge } from '../src/bridge.js'
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const HERE = dirname(fileURLToPath(import.meta.url))
const ROOT = join(HERE, '..')
const SCRIPT = join(ROOT, 'python', 'scripts', 'mcp_server.py')

const results = []
const chk = (tag, cond, why) => results.push({ tag, ok: !!cond, why })

// C1 结构：package.json 的 dsh.bundle.patch / files / peer 声明齐全
const pkg = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf-8'))
chk('C1', pkg.dsh?.bundle?.patch === './cordis.patch.yml'
    && Array.isArray(pkg.files) && !!pkg.peerDependencies,
    'package.json dsh bundle / files / peers 齐全')

// C2 引擎自足：python/ 子目录有 mcp_server.py 且 manifest 在场
chk('C2', existsSync(SCRIPT) && existsSync(join(ROOT, 'python', '.engine-manifest.json')),
    'python 引擎子目录自足（含 manifest）')

// C3 私存零泄漏
chk('C3', !existsSync(join(ROOT, 'python', 'archive', '.project-alias.json'))
    && !existsSync(join(ROOT, 'python', 'archive', '.game-migration-map.json')),
    '私存别名表 / 迁移表未进包')

const b = new McpBridge({ python: process.env.SEC_PYTHON || 'python', script: SCRIPT, root: ROOT })
try {
  await b.start()
  const tools = await b.listTools()
  const names = tools.map((t) => t.name)
  // C4/C5：工具数/名字从引擎源码的 TOOL_NAME_POLICY["canonical"] 派生。
  // R249：旧断言写死 5 个工具，而服务端已扩到 8 个读态工具，npm 自证从此必红；
  // 写死数字是双源，解析同一份源码才是同源。解析不到就判 FAIL（fail-closed）。
  const engineSrc = readFileSync(SCRIPT, 'utf-8')
  const cm = engineSrc.match(/"canonical"\s*:\s*\(([^)]*)\)/)
  const canonical = cm ? [...cm[1].matchAll(/["']([a-z_]+)["']/g)].map((x) => x[1]) : []
  chk('C4', canonical.length > 0 && tools.length === canonical.length,
      `bridge→mcp_server 发现 ${tools.length} 个工具，引擎声明 ${canonical.length} 个`)
  chk('C5', canonical.length > 0 && canonical.every((n) => names.includes(n))
      && names.length === canonical.length
      && !names.some((n) => /^(lingshu_|mdcg_|sec_|software-engineering-cognition_)/.test(n)),
      `工具名逐字同源且无宿主前缀（${canonical.join(' / ')}）`)
  // C6 真实只读调用
  const r = await b.callTool('criteria_list', { limit: 1 })
  const txt = r?.content?.map((c) => c.text || '').join('') || ''
  chk('C6', JSON.parse(txt).total > 0, 'criteria_list 真实调用返回判据')
} catch (e) {
  chk('C4', false, 'bridge 协议链异常：' + String(e))
} finally {
  await b.stop()
}

let ok = true
for (const r of results) {
  console.log(`  ${r.ok ? 'PASS' : 'FAIL'} ${r.tag} ${r.why}`)
  ok = ok && r.ok
}
console.log(`npm plugin 自证：${ok ? `PASS（${results.length}/${results.length}）` : 'FAIL'}`)
process.exit(ok ? 0 : 1)
