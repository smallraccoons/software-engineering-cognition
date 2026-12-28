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

// C10（R498 Windows 开箱即用·非实例修复）：Python 解释器解析链——
// ① 候选链契约：config > DSH 自带运行时 > 平台默认，去重；POSIX 无 py-launcher；
// ② 活体探测：真实解释器 → ok（带版本）；不存在路径 → 不 ok（ENOENT 如实记录）；
// ③ 诊断文本含尝试原因与修复指引（商店占位符标注）。纯函数确定；probe 唯一 IO。
try {
  const pr = await import(pathToFileURL(join(ROOT, 'src', 'python-resolve.js')).href)
  const fs3 = await import('node:fs')
  const os2 = await import('node:os')
  const tmpDsh = fs3.mkdtempSync(join(os2.tmpdir(), 'sec-c10-'))
  const fakeBase = join(tmpDsh, 'dsh-runtimes', 'fake-runtime', 'dependencies', 'python')
  fs3.mkdirSync(join(fakeBase, 'bin'), { recursive: true })
  fs3.writeFileSync(join(fakeBase, 'python.exe'), '')      // win 形状
  fs3.writeFileSync(join(fakeBase, 'bin', 'python3'), '')  // POSIX 形状
  const winCands = pr.buildPythonCandidates({ configured: 'X:\\explicit\\python.exe', platform: 'win32', dshHome: tmpDsh })
  const winSrc = winCands.map((c) => c.source)
  const winKeys = winCands.map((c) => c.command + '\u0000' + c.prefixArgs.join('\u0000'))
  const orderOk = winSrc[0] === 'config' && winSrc[1] === 'dsh-runtime'
    && winSrc.includes('py-launcher') && winSrc[winSrc.length - 1] === 'PATH'
    && new Set(winKeys).size === winKeys.length
  const posixCands = pr.buildPythonCandidates({ configured: '', platform: 'linux', dshHome: tmpDsh })
  const posixOk = posixCands[0].source === 'dsh-runtime' && posixCands[1].source === 'PATH'
    && posixCands[1].command === 'python3' && !posixCands.some((c) => c.source === 'py-launcher')
  const okP = await pr.probePython({ command: PYTHON, prefixArgs: [], source: 'test', label: 'real' })
  const badP = await pr.probePython({ command: join(os2.tmpdir(), 'sec-c10-not-a-python-xyz.exe'), prefixArgs: [], source: 'test', label: 'bad' })
  const hint = pr.formatInterpreterFixHint([
    { candidate: { command: 'python', prefixArgs: [], source: 'PATH', label: 'python（PATH）' }, ok: false, reason: 'exit 9009: Python was not found' },
  ])
  const hintOk = /exit 9009/.test(hint) && /config\.python/.test(hint)
    && /Microsoft Store/i.test(hint) && /Add Python to PATH/i.test(hint)
  chk('C10', orderOk && posixOk && okP.ok && !badP.ok && hintOk,
      `解析链契约（config>dsh-runtime>平台默认·去重；POSIX 无 py）＋活体探测（real=${okP.ok ? 'Python ' + (okP.version || '?') : 'FAIL'}，bad=${!badP.ok ? '正确拒绝' : 'FAIL'}）＋诊断含修复指引`)
} catch (e) {
  chk('C10', false, 'Python 解析链自证异常：' + String(e).slice(0, 120))
}

// C11（R498）：工作台端点降级路径——bridge 失败时端点仍注册，且返回诚实诊断
// （HTTP 200 + ok:false + 根因 + 解释器尝试链），面板呈现根因而非不透明 404。
// 用 moduleArgs（-c sys.exit(3)）强制 bridge 启动失败：解释器解析成功但启动即退。
try {
  const mod2 = await import(pathToFileURL(join(ROOT, 'src', 'index.js')).href)
  const routes = []
  const fakeCtx2 = {
    tools: { register() { return () => {} } },
    get(name) {
      if (name === 'webServer') return { register(route) { routes.push(route); return () => {} } }
      return undefined
    },
    logger: { info() {}, warn() {} },
  }
  let dispose2
  try {
    dispose2 = await mod2.apply(fakeCtx2, {
      python: PYTHON, script: '', moduleArgs: ['-c', 'import sys; sys.exit(3)'], root: '',
      tools: 'all', enabled: true,
    })
    chk('C11a', routes.length === 1 && routes[0].path === '/plugins/sec-cognition/status',
        'bridge 失败时端点仍注册（/plugins/sec-cognition/status）')
    let status = 0, body = ''
    const fakeRes = {
      writeHead(s) { status = s; return this },
      end(chunk) { body = String(chunk || ''); return this },
    }
    await routes[0].handler({}, fakeRes)
    let j = null
    try { j = JSON.parse(body) } catch { /* 非 JSON → 判 FAIL */ }
    chk('C11', status === 200 && j && j.ok === false && j.bridgeReady === false
        && /code=3/.test(String(j.error || ''))
        && j.diagnostics && Array.isArray(j.diagnostics.attempts) && j.diagnostics.attempts.length > 0,
        '降级响应：200＋ok:false＋根因（code=3）＋解释器尝试链（面板显根因不显 404）')
  } finally {
    if (dispose2) await dispose2()
  }
} catch (e) {
  chk('C11', false, '降级端点自证异常：' + String(e).slice(0, 120))
}

// C12（R498 第三层非实例修复）：收据落点错位——gate 收据恒写引擎根
// （verdict.write 不传 root），安装态状态根永空 → 端点须回落引擎根并诚实标注来源。
// gate 决策表：①状态根命中（单体不变）②运行引擎回落（pkgEngineRoot 注入）
// ③init 标记引擎回落（.cognition-init.json 的 engine_root——.126 现场实证的路径）
// ④全缺→诚实缺席（不假绿）。
// brief 纪律相反（R498 用户裁定）：brief 收据从状态根语料派生，归属＝状态根，
// 不打引擎回落——引擎 brief 是「引擎自述」，冒充项目简报＝归属混淆假绿。
// 纯文件系统临时树，不触碰真实包/仓。
try {
  const ix = await import(pathToFileURL(join(ROOT, 'src', 'index.js')).href)
  const fs4 = await import('node:fs')
  const os4 = await import('node:os')
  const tmp = fs4.mkdtempSync(join(os4.tmpdir(), 'sec-c12-'))
  const state = join(tmp, 'state')
  const eng = join(tmp, 'engine')     // 运行引擎根（② 注入对象）
  const eng2 = join(tmp, 'engine2')   // init 标记引擎根（③）
  for (const d of [state, eng, eng2]) fs4.mkdirSync(join(d, 'archive'), { recursive: true })
  const GREC = { status: 'FAIL', exit_code: 1, n_err: 8, n_warn: 102, at: '2026-12-28 17:15:00',
                 errs: [{ m: '派生件未生成，须 --write' }], warns: [] }
  const BREC = { available: true, primary_bet: 't', version: 'v', src_hash: 'h', horizon: null,
                 judgments: {}, assessment: {}, attention: {}, outcomes: [], calibration: {},
                 maintenance_signals: [] }
  fs4.writeFileSync(join(state, 'archive', '.gate-verdict.json'), JSON.stringify(GREC))
  fs4.writeFileSync(join(eng, 'archive', '.gate-verdict.json'), JSON.stringify({ ...GREC, n_err: 3 }))
  // eng2 同时放 brief 与 gate 收据：brief 用于证明「不打回落」，gate 用于 ③级回落。
  fs4.writeFileSync(join(eng2, 'archive', '.executive-brief.json'), JSON.stringify(BREC))
  fs4.writeFileSync(join(eng2, 'archive', '.gate-verdict.json'), JSON.stringify({ ...GREC, n_err: 5 }))
  fs4.writeFileSync(join(state, '.cognition-init.json'), JSON.stringify({ engine_root: eng2, by: 'bootstrap.py' }))
  // ① 状态根优先（单体语义不变）
  const g1 = ix.readGateSnapshot(state, eng)
  chk('C12a', g1.data && g1.data.n_err === 8 && g1.data.receipt_from === 'state',
      '收据回落①：状态根优先（单体语义不变）')
  // ② 运行引擎回落
  const state2 = join(tmp, 'state2')
  fs4.mkdirSync(join(state2, 'archive'), { recursive: true })
  const g2 = ix.readGateSnapshot(state2, eng)
  chk('C12b', g2.data && g2.data.n_err === 3 && g2.data.receipt_from === 'engine'
      && g2.data.verdict_at === '2026-12-28 17:15:00',
      '收据回落②：运行引擎根（收据是引擎属性，字段完整）')
  // ②g ③级：init 标记引擎回落（gate）——state3 无直接收据，init 标记指向 eng2；
  //    ②级用不存在的引擎根显式中和，单测③级本身（真实顺序②先于③是设计选择）。
  const state3 = join(tmp, 'state3')
  fs4.mkdirSync(join(state3, 'archive'), { recursive: true })
  fs4.writeFileSync(join(state3, '.cognition-init.json'), JSON.stringify({ engine_root: eng2, by: 'bootstrap.py' }))
  const g2g = ix.readGateSnapshot(state3, join(tmp, 'no-eng-g'))
  chk('C12g', g2g.data && g2g.data.n_err === 5 && g2g.data.receipt_from === 'init-engine',
      '收据回落③：init 标记引擎根（.cognition-init.json 的 engine_root，.126 实证路径）')
  // ③ brief 归属纪律：不打引擎回落——eng2 有 brief 而状态根没有 → 必须 available=false，
  //    且引导＝形态①（方向契约缺：人工闸门在前＋--root 落点警示）。
  const b3 = ix.readBriefSnapshot(state)
  chk('C12c', b3.data && b3.data.available === false && /方向契约/.test(b3.data.reason || '')
      && /--root/.test(b3.data.reason || ''),
      'brief 不打引擎回落（归属＝状态根）＋引导含方向契约前置与 --root 警示')
  // ③f 契约在而收据缺 → 引导切形态②（--write --root，不再提人工闸门）。
  fs4.writeFileSync(join(state, 'archive', '.direction.json'), JSON.stringify({ status: 'active' }))
  const b3f = ix.readBriefSnapshot(state)
  chk('C12f', b3f.data && b3f.data.available === false && /--write --root/.test(b3f.data.reason || '')
      && !/人工闸门/.test(b3f.data.reason || ''),
      '契约在而收据缺 → 引导切 --write --root 形态（两形态诚实区分，前置不吞）')
  // ④ 全缺 → 诚实缺席（不假绿、不挂死）
  const empty = join(tmp, 'empty')
  fs4.mkdirSync(empty, { recursive: true })
  const noEng = join(tmp, 'no-eng')
  const g4 = ix.readGateSnapshot(empty, noEng)
  chk('C12d', g4.data == null && !!g4.error && /请先运行门禁/.test(g4.error),
      '收据全缺 → 诚实报错（含可行动指引，不假绿）')
  const b4 = ix.readBriefSnapshot(empty)
  chk('C12e', b4.data && b4.data.available === false && !!b4.data.reason
      && /方向契约/.test(b4.data.reason || ''),
      '简报缺失 → available=false＋形态①引导（不挂死、不造数据）')
} catch (e) {
  chk('C12', false, '收据回落自证异常：' + String(e).slice(0, 120))
}

// C13（R499 首装自愈）：收据是运行时产物、更新即丢——生命周期层单飞自举产生首张收据，
// 读侧只读锁标注「自举运行中」。决策表自证 6 案＋锁标签向后兼容（锁 absent → 旧文案
// 「请先运行门禁」不变，与 C12d 同语义）。纯文件系统临时树，不触碰真实包/仓。
try {
  const ix2 = await import(pathToFileURL(join(ROOT, 'src', 'index.js')).href)
  const fs5 = await import('node:fs')
  const os5 = await import('node:os')
  const tmp5 = fs5.mkdtempSync(join(os5.tmpdir(), 'sec-c13-'))
  const eng5 = join(tmp5, 'engine')
  fs5.mkdirSync(join(eng5, 'archive'), { recursive: true })
  const D = (o) => ix2.selfHealDecision(o)
  chk('C13a', D({ receiptExists: true, rootResolved: true, interpreterResolved: true, lockExists: false, lockAgeMs: null }) === 'skip-receipt',
      '决策表①：收据在→不动')
  chk('C13b', D({ receiptExists: false, rootResolved: false, interpreterResolved: true, lockExists: false, lockAgeMs: null }) === 'skip-no-root',
      '决策表②：root 缺→诚实跳过（不造 root）')
  chk('C13c', D({ receiptExists: false, rootResolved: true, interpreterResolved: false, lockExists: false, lockAgeMs: null }) === 'skip-no-interpreter',
      '决策表③：解释器缺→诚实跳过')
  chk('C13d', D({ receiptExists: false, rootResolved: true, interpreterResolved: true, lockExists: false, lockAgeMs: null }) === 'run',
      '决策表④：无锁→跑')
  chk('C13e', D({ receiptExists: false, rootResolved: true, interpreterResolved: true, lockExists: true, lockAgeMs: 60_000 }) === 'skip-lock-fresh',
      '决策表⑤：锁新鲜→跳过（并发单飞）')
  chk('C13f', D({ receiptExists: false, rootResolved: true, interpreterResolved: true, lockExists: true, lockAgeMs: 31 * 60_000 }) === 'retry-stale-lock',
      '决策表⑥：锁陈旧→接管重试（门禁挂死不得永久死锁）')
  // ⑦ 读侧过渡态：锁在＋收据缺 → 「自举运行中」（不是「请先运行门禁」）。
  const st5 = join(tmp5, 'state')
  fs5.mkdirSync(join(st5, 'archive'), { recursive: true })
  fs5.writeFileSync(join(eng5, 'archive', '.gate-selfheal.lock'), JSON.stringify({ pid: 1, at: new Date().toISOString() }))
  const g5 = ix2.readGateSnapshot(st5, eng5)
  chk('C13g', g5.data == null && !!g5.error && /自举运行中/.test(g5.error),
      '锁在＋收据缺 → 自举运行中标签（诚实过渡态）')
  // ⑧ 锁 absent → 旧文案不变（向后兼容，C12d 同语义）。
  fs5.unlinkSync(join(eng5, 'archive', '.gate-selfheal.lock'))
  const g6 = ix2.readGateSnapshot(st5, eng5)
  chk('C13h', g6.data == null && !!g6.error && /请先运行门禁/.test(g6.error) && !/自举/.test(g6.error),
      '锁 absent → 旧文案不变（向后兼容）')
} catch (e) {
  chk('C13', false, '首装自愈自证异常：' + String(e).slice(0, 120))
}

// C14（R499）：attemptSelfHeal 端到端——假 cognition_gate.py（即写收据即退）＋真解释器，
// 自证单飞锁/spawn/exit 清理/收据落点全链（真门禁 ~90s，自证只测 wiring 不测裁定）。
try {
  const ix3 = await import(pathToFileURL(join(ROOT, 'src', 'index.js')).href)
  const fs6 = await import('node:fs')
  const os6 = await import('node:os')
  const tmp6 = fs6.mkdtempSync(join(os6.tmpdir(), 'sec-c14-'))
  const eng6 = join(tmp6, 'engine')
  const st6 = join(tmp6, 'state')
  fs6.mkdirSync(join(eng6, 'scripts'), { recursive: true })
  fs6.mkdirSync(join(eng6, 'archive'), { recursive: true })
  fs6.mkdirSync(join(st6, 'archive'), { recursive: true })
  fs6.writeFileSync(join(eng6, 'scripts', 'cognition_gate.py'), [
    'import json, os, sys',
    'here = os.path.dirname(os.path.abspath(__file__))',
    'eng = os.path.dirname(here)',
    'rec = {"status": "PASS", "exit_code": 0, "n_err": 0, "n_warn": 0, "at": "fake", "errs": [], "warns": []}',
    'p = os.path.join(eng, "archive", ".gate-verdict.json")',
    'open(p, "w", encoding="utf-8").write(json.dumps(rec))',
    'sys.exit(0)',
  ].join('\n'))
  const fakeRes = { resolved: { label: 'test', command: PYTHON, prefixArgs: [], source: 'test', version: null }, attempts: [] }
  const r1 = ix3.attemptSelfHeal({ resolution: fakeRes, root: st6, pkgEngineRoot: eng6 })
  chk('C14a', r1.acted === true && r1.action === 'run', '收据缺 → 自举启动')
  // 单飞：第二次调用立即（锁未释放）→ 必须 skip-lock-fresh，不得双开。
  const r2 = ix3.attemptSelfHeal({ resolution: fakeRes, root: st6, pkgEngineRoot: eng6 })
  chk('C14b', r2.acted === false && r2.action === 'skip-lock-fresh', '并发第二次调用 → 锁单飞')
  // 等假门禁跑完（轮询收据，上限 15s）：收据落点＋锁释放。
  const recPath = join(eng6, 'archive', '.gate-verdict.json')
  const lockPath = join(eng6, 'archive', '.gate-selfheal.lock')
  let waited = 0
  while (waited < 15000 && !fs6.existsSync(recPath)) { await new Promise((r) => setTimeout(r, 250)); waited += 250 }
  chk('C14c', fs6.existsSync(recPath), '自举收据落引擎根（等待 ' + waited + 'ms）')
  let waited2 = 0
  while (waited2 < 5000 && fs6.existsSync(lockPath)) { await new Promise((r) => setTimeout(r, 250)); waited2 += 250 }
  chk('C14d', !fs6.existsSync(lockPath), '门禁退出后锁释放')
  // 收据在 → 第三次调用 skip-receipt（幂等：自举完成不重跑）。
  const r3 = ix3.attemptSelfHeal({ resolution: fakeRes, root: st6, pkgEngineRoot: eng6 })
  chk('C14e', r3.acted === false && r3.action === 'skip-receipt', '收据在 → 幂等跳过')
} catch (e) {
  chk('C14', false, '首装自愈端到端自证异常：' + String(e).slice(0, 120))
}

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
