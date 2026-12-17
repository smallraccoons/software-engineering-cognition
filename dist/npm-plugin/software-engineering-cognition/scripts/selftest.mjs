#!/usr/bin/env node
// npm plugin 包自证（R194）：结构 + 协议链 + 工具名口径，三项全过才算可打包。
import { McpBridge } from '../src/bridge.js'
import { readFileSync, existsSync } from 'node:fs'
import { spawnSync } from 'node:child_process'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, join } from 'node:path'
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
const PYTHON = process.env.SEC_PYTHON
  || (process.platform === 'win32' ? 'python' : 'python3')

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

const b = new McpBridge({ python: PYTHON, script: SCRIPT, root: ROOT })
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
  // C8（DSH 0.3 接入修复）：服务端协议自证 S1–S10。重点 S10：gate 的 root 必须
  // 落到 --state、json=true 必须落到 --json；旧实现两者都不传，安装态 gate 恒 exit=2。
  const sp = spawnSync(PYTHON, [SCRIPT, '--selftest'], {
    cwd: ROOT, encoding: 'utf-8', timeout: 180000,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
  })
  const sout = (sp.stdout || '') + (sp.stderr || '')
  chk('C8', sp.status === 0 && /PASS/.test(sout) && /S10/.test(sout),
      'mcp_server 协议自证 S1–S10（含 gate root 接线）')
  // C7（R47）：DSH rc.7 适配两契约——
  //   ① Config 必须带 ~standard（cordis resolveConfig 强读；无 schemastery 的
  //     干净安装也要有兜底，否则 resolveConfig 报 TypeError）；
  //   ② defineTool 必须能接受 options 形（rc.7 起单 options 对象，含
  //      parameters=参数名→字段映射、output {schema,render}、execute；旧两参形必抛）。
  try {
    const mod = await import(pathToFileURL(join(ROOT, 'src', 'index.js')).href)
    const std = mod?.Config?.['~standard']
    const cfgOk = typeof std === 'object' && std !== null && typeof std.validate === 'function'
    let dtOk = false, dtWhy = 'dsh-tools 不可解析（干净安装无 peer）', peerResolvable = false
    try { peerResolvable = !!require.resolve('@deepseek-ai/dsh-tools') } catch {}
    try {
      const T = peerResolvable ? require('@deepseek-ai/dsh-tools') : null
      if (T?.defineTool) {
        const probe = T.defineTool({
          name: 'selftest_probe', description: 'probe',
          parameters: { root: { type: 'string' } },
          output: { schema: { type: 'string' }, render: () => [{ type: 'text', text: 'x' }] },
          execute: async () => 'ok',
        })
        dtOk = !!probe && probe.name === 'selftest_probe'
        dtWhy = dtOk ? 'defineTool options 形（rc.7）已被真实 dsh-tools 接受' : 'defineTool 返回异常'
      }
    } catch (e) { dtWhy = 'defineTool options 形拒绝：' + String(e).slice(0, 80) }
    chk('C7', cfgOk && (!peerResolvable || dtOk),
        `Config ~standard=${cfgOk}；${dtWhy}`)
    // C9（DSH 0.3 会话根接线）：用最小 dsh-tools 桩真正跑 apply()，断言工具
    // execute 把 workingDirectory.ensure 返回的会话 cwd 注入为 root。只测静态
    // 字符串会放过「读 exec 但传错对象」这类缺陷，故必须跑真实调用。
    try {
      const nm = await import('node:module')
      const fs2 = await import('node:fs')
      const os = await import('node:os')
      if (typeof nm.registerHooks !== 'function') throw new Error('Node 无 module.registerHooks')
      const tmpRoot = fs2.mkdtempSync(join(os.tmpdir(), 'sec-selftest-'))
      const stub = join(tmpRoot, 'dsh-tools-stub.mjs')
      fs2.writeFileSync(stub, [
        'export function defineTool(o) {',
        '  return { ...o, async execute(args, exec) { return o.execute(args, exec) } }',
        '}',
      ].join('\n'))
      nm.registerHooks({
        resolve(specifier, context, nextResolve) {
          if (specifier === '@deepseek-ai/dsh-tools') {
            return { url: pathToFileURL(stub).href, shortCircuit: true }
          }
          return nextResolve(specifier, context)
        },
      })
      const defs = []
      let ensureCalls = 0
      const fakeCtx = {
        tools: { register(def) { defs.push(def); return () => {} } },
        get(name) {
          if (name === 'workingDirectory') {
            return {
              ensure: async (agent, signal) => {
                ensureCalls += 1
                return agent.session.header.cwd
              },
            }
          }
          return undefined
        },
        logger: { info() {}, warn() {} },
      }
      let dispose
      try {
        dispose = await mod.apply(fakeCtx, {
          python: PYTHON, script: '', moduleArgs: [], root: '',
          tools: 'all', enabled: true,
        })
        const criteria = defs.find((d) => d.name === 'criteria_list')
        const execCtx = {
          agent: { session: { header: { cwd: tmpRoot } } },
          signal: new AbortController().signal,
        }
        if (!criteria) throw new Error('apply 未注册 criteria_list')
        await criteria.execute({ limit: 3 }, execCtx)
        const logPath = join(tmpRoot, '.workbuddy', 'mcp-calls.jsonl')
        chk('C9', ensureCalls === 1 && fs2.existsSync(logPath),
            'DSH 会话 cwd 经 workingDirectory.ensure 注入为 root（调用留痕落在会话根）')
      } finally {
        if (dispose) await dispose()
      }
    } catch (e) {
      chk('C9', false, 'DSH 会话根接线测试异常：' + String(e).slice(0, 100))
    }
  } catch (e) {
    chk('C7', false, 'src/index.js 不可导入：' + String(e).slice(0, 80))
  }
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
