// DSH cordis 插件入口（R194）— 【真源】编译到 src/index.js
// 职责：注入 tools 服务 → spawn bridge → 把 mcp_server.py 的工具注册进 ctx.tools。
//
// 三条纪律（对齐灵枢）：
//   1. 工具名禁前缀：serverName 只作内部标识，注册名逐字用 MCP 返回的 name。
//   2. optional peer 惰性导入（灵枢 #222）：静态 import 会让干净安装整包不可加载。
//   3. fail-closed：bridge 未就绪时显错，不注册空工具冒充成功。
//   4. R498（非实例修复·分发态开箱即用）：解释器解析链＋端点与 bridge 解耦——
//      bridge 失败时端点仍注册，返回诚实诊断（根因＋候选尝试链＋修复建议），
//      面板不再得到不透明 HTTP 404（Windows 商店占位符现场教训）。
//      第三层（收据落点）：gate/brief 收据恒写引擎根（verdict.write 不传 root），
//      安装态状态根永空——端点三级回落解析（状态根→运行引擎根→init 标记引擎根），
//      数据诚实标注收据来源；「状态根未定」文案升级为可行动指引（config/bootstrap）。
//      第四层（R499 首装自愈）：收据是运行时产物、更新即丢——boot 与工作台请求触点在
//      收据缺而 root/解释器可用时单飞后台跑门禁产生首张收据；读侧只读锁标注「自举运行中」，
//      读写分离纪律不变（详见 attemptSelfHeal 注）。

import { fileURLToPath } from 'node:url'
import { dirname, join, isAbsolute, resolve } from 'node:path'
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync, existsSync, openSync, closeSync, statSync, unlinkSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { McpBridge } from './bridge.js'
import { resolvePythonInterpreter, formatInterpreterFixHint, type ResolutionResult } from './python-resolve.js'

const HERE = dirname(fileURLToPath(import.meta.url))
const PACKAGE_ROOT = join(HERE, '..')

// R491 工作台韧性（修「重启后很多东西没获取到」）：
// 根因：宿主重启后 config.root 未配且 lastRoot 尚未被工具调用填充 → root=null →
// gate/brief/consumption 报「状态根未定」、八实时段冷桥失败 → 工作台大面积显缺。
// 两层修复（stale-while-revalidate；缓存是补呈现、非造假数据）：
//   ① 状态根提示：root 一旦解析成功即落盘 .workbench-root.json（跨重启、不依赖 GUI 端口/origin），
//      端点 root 解析链加此层兜底；
//   ② 载荷磁盘缓存：端点计算完整时写 archive/.workbench-cache.json；不完整时回落缓存
//      并诚实标注（cached＋生成时刻＋原因）。无缓存时仍诚实显缺，绝不造假。
const ROOT_HINT_FILE = join(PACKAGE_ROOT, '.workbench-root.json')

function readRootHint(): string | undefined {
  try {
    const d = JSON.parse(readFileSync(ROOT_HINT_FILE, 'utf-8')) as { root?: unknown }
    return typeof d?.root === 'string' && d.root.trim() ? d.root.trim() : undefined
  } catch { return undefined }
}

function writeRootHint(root: string): void {
  try { writeFileSync(ROOT_HINT_FILE, JSON.stringify({ root, at: new Date().toISOString() }), 'utf-8') } catch { /* fail-safe：提示写失败不影响主流程 */ }
}

function readWorkbenchCache(root: string): Record<string, unknown> | null {
  try {
    const d = JSON.parse(readFileSync(join(root, 'archive', '.workbench-cache.json'), 'utf-8')) as Record<string, unknown>
    return d && typeof d === 'object' && d.sections ? d : null
  } catch { return null }
}

function writeWorkbenchCache(root: string, payload: Record<string, unknown>): void {
  try { writeFileSync(join(root, 'archive', '.workbench-cache.json'), JSON.stringify(payload), 'utf-8') } catch { /* fail-safe */ }
}
const DEFAULT_SCRIPT = join(PACKAGE_ROOT, 'python', 'scripts', 'mcp_server.py')
// R498：解释器解析移交 python-resolve.ts（解析链＋健康探测）。
// DEFAULT_PYTHON 退役——不再假设「OS 默认 python 即真解释器」
// （Windows 商店占位符教训：新装机器 bridge 必败、工作台裸 404）。

export const name = '@coco_water/dsh-plugin'
export const inject = ['tools']

// 最小 Context 形状：不依赖 peer 包类型（本机无 cordis 源码），用结构类型对齐。
interface Disposer { (): void }
interface ToolDef { name: string; description: string; parameters: unknown }
// DSH 0.3+ 的工具执行上下文（只用到 cwd 解析所需的最小子集）。
interface ExecContext {
  agent?: { session?: { header?: { cwd?: string } } }
  signal?: AbortSignal
}
// DSH 0.3+ 的 workingDirectory 服务：会话当前目录的唯一权威（会校验并修复被删目录）。
interface WorkingDirectoryLike {
  ensure?(agent: unknown, signal?: AbortSignal): Promise<string>
}
interface PluginContext {
  tools?: { register(def: ToolDef): Disposer }
  // cordis 的 ctx.get(name) 可不经 inject 读取可选服务（0.3+ 的 workingDirectory 走这里）。
  get?(name: string): unknown
  workingDirectory?: WorkingDirectoryLike
  logger?: {
    info?(msg: string): void
    warn?(msg: string): void
  }
}

// —— 工作台与知识面最小形状（R425）。只声明实际消费的字段，不依赖 peer 包类型
// （与上方 PluginContext 同纪律）。webServer 的 WebRoute 形状对照
// @deepseek-ai/dsh-host-webserver src/index.ts（kind/path/handler/auth）。
interface WebResponseLike {
  writeHead(status: number, headers: Record<string, string>): unknown
  end(chunk?: string): unknown
}
interface WebRouteLike {
  kind: 'exact' | 'prefix'
  path: string
  handler: (req: unknown, res: WebResponseLike, peer?: unknown) => void | Promise<void>
}
interface WebServerLike { register?(route: WebRouteLike): (() => void) }
// skills 的运行时注册形状对照 dsh-skill-registry SkillRegistration
// （name/description/content/source/path/resourceBase/invocation）。
interface SkillsLike { register?(skill: Record<string, unknown>): (() => void) }

export interface Config {
  // 解释器路径或名字；空＝自动解析（python-resolve.ts 解析链：
  // config.python > DSH 自带运行时 > 平台默认，逐候选健康探测）。
  python: string
  moduleArgs: string[]
  script?: string
  root: string
  tools: 'all' | string[]
  enabled: boolean
}

// cordis 4.1.0 resolveConfig() 对「导出了 Config 的插件」强制读
//   runtime.Config["~standard"].validate(config)
// （cordis/lib/index.js:246）。普通对象字面量没有 ~standard → undefined.validate
// TypeError（用户 desktop 档实测）。故 Config 必须是 schemastery schema：
// schema 原型带字符串键 ~standard（object，含 validate fn），cordis 才能校验。
// peer 由宿主提供（本机与 npx 缓存均为 schemastery 3.19.0），用 createRequire
// 同步解析——Config 须在模块顶层求值，不能像 dsh-tools 那样惰性 await import。
const require = createRequire(import.meta.url)
// 运行期由宿主提供 schemastery（本机/npx 缓存均 3.19.0）；用 any 形状避免
// 本地无该 peer 时的编译期类型解析，行为由 selftest 与 cordis resolveConfig 判据保证。
// R47（DSH rc.7 适配）：profile 顶层不带该 peer 的干净安装（r217-isolated 实测）里
// 顶层 require 会抛 MODULE_NOT_FOUND，整个插件 import 即失败。改为 try/catch 兜底：
//   - 有 peer（desktop/web，profiles/node_modules 顶层提供）→ schemastery schema
//     （带 ~standard，cordis resolveConfig 校验通过）；
//   - 无 peer → 退回带 ~standard 的最小手写校验器（纯 JS，无依赖），cordis 同样可校验；
//     这是配置面兜底，不是功能降级：插件其余逻辑不变。
let Schema: any = null
try {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  Schema = require('@deepseek-ai/schemastery')
} catch { /* 干净安装可能没有 optional peer（r217-isolated 实测） */ }

const FALLBACK_DEFAULTS: Config = {
  python: '', script: '', moduleArgs: [], root: '', tools: 'all', enabled: true,
}
const ConfigSchema: any = Schema
  ? Schema.object({
      // 空＝自动解析（R498）：解析链 config.python > DSH 自带运行时 > 平台默认。
      python: Schema.string().default(''),
      // 入口脚本（相对包根或绝对路径）；空＝包内默认 python/scripts/mcp_server.py。
      script: Schema.string().default(''),
      moduleArgs: Schema.array(Schema.string()).default([]),
      root: Schema.string().default(''),
      tools: Schema.any().default('all'),
      enabled: Schema.boolean().default(true),
    }).loose()
  : {
      '~standard': {
        version: 1, vendor: 'sec-cognition-fallback',
        validate(input: unknown) {
          const o = (input && typeof input === 'object') ? input as Record<string, unknown> : {}
          return { value: { ...FALLBACK_DEFAULTS, ...o } }
        },
      },
    }

export const Config: Config = ConfigSchema as Config

function resolveScriptSpec(spec: string | undefined): string {
  const s = (spec || '').trim()
  if (!s) return DEFAULT_SCRIPT
  // 注释承诺「入口脚本相对本包根」——旧实现把相对路径交给 spawn cwd（DSH 宿主
  // 进程的 cwd 是 profile 目录），结果找不到脚本。这里按包根解析。
  return isAbsolute(s) ? s : resolve(PACKAGE_ROOT, s)
}

function getWorkingDirectory(ctx: PluginContext): WorkingDirectoryLike | undefined {
  try {
    if (typeof ctx.get === 'function') {
      const svc = ctx.get('workingDirectory')
      if (svc) return svc as WorkingDirectoryLike
    }
  } catch { /* 可选服务：旧宿主没有 workingDirectory 时回退到会话 header */ }
  return ctx.workingDirectory
}

async function resolveCallRoot(
  baseArgs: Record<string, unknown>,
  configuredRoot: string,
  ctx: PluginContext,
  exec?: ExecContext,
): Promise<Record<string, unknown>> {
  // 显式参数 > 插件配置 root > 会话当前目录。前两者非空时不动参数。
  if (baseArgs.root) return baseArgs
  if (configuredRoot) return baseArgs
  const agent = exec?.agent
  if (!agent) return baseArgs
  let cwd: string | undefined
  const wd = getWorkingDirectory(ctx)
  if (wd?.ensure) {
    // DSH 0.3+：workingDirectory 是会话 cwd 的唯一权威。ensure 失败按 fail-closed
    // 抛出（不静默回退到可能已过期的 header cwd），错误由工具执行层呈现。
    cwd = await wd.ensure(agent, exec?.signal)
  }
  if (!cwd) cwd = agent.session?.header?.cwd
  if (!cwd) return baseArgs
  return { ...baseArgs, root: cwd }
}

// 可选服务读取：宿主没有该服务（旧版本/非 web 宿主）时不抛，交由调用方降级。
function getOptional<T>(ctx: PluginContext, svcName: string): T | undefined {
  try {
    if (typeof ctx.get === 'function') return ctx.get(svcName) as T | undefined
  } catch { /* 可选服务：宿主没有时不抛 */ }
  return undefined
}

// 最小 frontmatter 解析（只取 name/description 与正文；不引 YAML 依赖）。
// 不齐即由调用方 fail-closed（不注册残缺技能）。
function parseSkillFrontmatter(raw: string): { name?: string; description?: string; body: string } {
  const m = /^---\r?\n([\s\S]*?)\r?\n---/.exec(raw)
  if (!m) return { body: raw }
  const fields: Record<string, string> = {}
  for (const line of m[1].split(/\r?\n/)) {
    const i = line.indexOf(':')
    if (i > 0) fields[line.slice(0, i).trim()] = line.slice(i + 1).trim()
  }
  return { name: fields.name, description: fields.description, body: raw.slice(m[0].length).replace(/^\r?\n/, '') }
}

// 【R425】schema 规范化：当前 dsh-tools 的 schema 编译器要求 additionalProperties
// 显式为 true/false；引擎侧可能产出 {}（宽松对象 schema，语义＝放行）。等价转
// true，避免单字段把整个工具打入降级注册。递归处理 properties/items 嵌套。
function normalizeAdditionalProperties(node: unknown): unknown {
  if (!node || typeof node !== 'object' || Array.isArray(node)) return node
  const out: Record<string, unknown> = { ...(node as Record<string, unknown>) }
  const ap = out.additionalProperties
  if (ap && typeof ap === 'object') out.additionalProperties = true
  else if (!('additionalProperties' in out) && out.type === 'object') {
    // 开放对象（如 route_task.signals：{type:'object', description}）——标准
    // JSON Schema 缺省即放行，但 dsh-tools 编译器要求显式；补 true 语义等价。
    out.additionalProperties = true
  }
  if (out.properties && typeof out.properties === 'object' && !Array.isArray(out.properties)) {
    out.properties = normalizePropertyMap(out.properties)
  }
  if (out.items) out.items = normalizeAdditionalProperties(out.items)
  return out
}

// 参数映射层（参数名→字段 schema）：逐值规范化（映射的键不是 schema 关键字，
// 不能按节点处理——现场教训：按节点处理会漏掉全部字段级 additionalProperties）。
function normalizePropertyMap(map: unknown): unknown {
  if (!map || typeof map !== 'object' || Array.isArray(map)) return map
  const out: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(map as Record<string, unknown>)) {
    out[k] = normalizeAdditionalProperties(v)
  }
  return out
}

// R435 端点扩段·lessons 变换：practice list 全量回包超 16KB（服务端 _bound_response 截尾
// 保统计、budget_truncated=true）——端点只保统计＋前几条 decision 记录：lesson 截 400 字符、
// items 至多 6 条、counts 取顶层统计（accepted/external_acceptance/reused_decisions）、
// truncated 如实透传。序列化结果控在 6000 字符内（嵌套 events 不透传，避开回落裸 JSON）。
function transformLessons(parsed: Record<string, unknown>): Record<string, unknown> {
  const rawItems = Array.isArray(parsed.items) ? parsed.items : []
  const items: Array<Record<string, unknown>> = []
  for (const it of rawItems) {
    if (items.length >= 6) break
    if (!it || typeof it !== 'object') continue
    const row = it as Record<string, unknown>
    const dec = (row.decision && typeof row.decision === 'object')
      ? (row.decision as Record<string, unknown>) : null
    if (!dec) continue // 只取 decision 记录（未验收任务无 lesson 可提，不硬凑）。
    items.push({
      id: row.id ?? null,
      title: typeof row.title === 'string' ? row.title.slice(0, 80) : null,
      lesson: typeof dec.lesson === 'string' ? dec.lesson.slice(0, 400) : null,
      cognition_ref: dec.cognition_ref ?? null,
      reuse_refs: Array.isArray(dec.reuse_refs) ? dec.reuse_refs : null,
      outcome: typeof dec.outcome === 'string' ? dec.outcome.slice(0, 200) : null,
      at: row.at ?? dec.at ?? null,
    })
  }
  const counts = (parsed.counts && typeof parsed.counts === 'object')
    ? (parsed.counts as Record<string, unknown>) : {}
  return {
    items,
    counts: {
      accepted: typeof counts.accepted === 'number' ? counts.accepted
        : (typeof parsed.n === 'number' ? parsed.n : null),
      external_acceptance: typeof parsed.external_acceptance === 'number' ? parsed.external_acceptance : null,
      reused_decisions: typeof parsed.reused_decisions === 'number' ? parsed.reused_decisions : null,
    },
    truncated: parsed.budget_truncated === true,
  }
}

// —— 第一性修复：gate/brief 快照读取器（工作台「内容5秒才出」根因修复）。
// 仪表盘＝读视图，必须读预计算收据，而非每次渲染触发批量重计算。gate 收据由门禁机制
// 写入（archive/.gate-verdict.json），brief 收据由 executive_brief.py --write 批量生成
// （archive/.executive-brief.json）；端点只读取＋忠实投影成客户端期望形状＋诚实标注
// 裁定/生成时刻。收据缺失如实报（不假绿、不挂死）。批量计算与读路径彻底解耦。
//
// R498 第三层非实例修复（安装态收据落点错位）：收据是引擎的属性——verdict.write()
// 不传 root，收据恒落引擎根（paths.eng()；cognition_gate.py 注释「收据是引擎的属性」）。
// 单体布局（引擎==状态）下两路径重合故从未暴露；DSH 安装态引擎在 node_modules、
// 状态在项目，必然分离 → 端点从状态根读恒空（「请先运行门禁」实为落点错位，
// 不是没跑门禁）。修法＝三级解析＋直读（不复制、永远与门禁最近一次运行同步），
// 数据诚实标注收据来源（receipt_from/receipt_path）：
//   ① 状态根（单体布局语义不变）；
//   ② 运行引擎根（PACKAGE_ROOT/python——bridge spawn 的同一引擎，收据落此处）；
//   ③ init 标记引擎根（.cognition-init.json 的 engine_root，bootstrap.py 写入——
//      兼容 WorkBuddy skill 安装位等非 npm 布局；.126 现场实证的路径，彼处②③同路径）。
// （三级回落仅适用 gate 收据；brief 收据归属＝状态根、不打引擎回落——见 readBriefSnapshot。）
export interface ReceiptSource { path: string; from: 'state' | 'engine' | 'init-engine' }

export function resolveReceiptPath(
  root: string, relFile: string, pkgEngineRoot?: string,
): ReceiptSource | null {
  const stateP = join(root, 'archive', relFile)
  if (existsSync(stateP)) return { path: stateP, from: 'state' }
  const engP = join(pkgEngineRoot || join(PACKAGE_ROOT, 'python'), 'archive', relFile)
  if (existsSync(engP)) return { path: engP, from: 'engine' }
  try {
    const mark = JSON.parse(readFileSync(join(root, '.cognition-init.json'), 'utf-8')) as { engine_root?: unknown }
    const er = mark && typeof mark.engine_root === 'string' ? mark.engine_root.trim() : ''
    if (er) {
      const p = join(er, 'archive', relFile)
      if (existsSync(p)) return { path: p, from: 'init-engine' }
    }
  } catch { /* init 标记缺失/损坏：fail-closed，无收据就是无收据 */ }
  return null
}

const RECEIPT_ABSENT_HINT = '状态根/运行引擎/init 标记引擎三处均无 archive/'

// R499 首装自愈（非实例修复）：收据是运行时产物、恒落引擎根（verdict.write 不传 root），
// 而插件更新整体替换 node_modules → 首装/更新后收据必 MISSING（.126 现场实证：三级解析
// 全空，工作台只报「收据缺失」，用户须带外手动跑门禁才见数据）。
// 工作台是纯读视图、按纪律不触发计算（见 readGateSnapshot 头注「批量计算与读路径彻底解耦」）
// → 首张收据只能由生命周期层产生：boot 与工作台首次解析出 root 时，若收据缺而状态根＋
// 解释器可用，后台跑一次门禁（单飞：引擎根锁文件 O_EXCL；>30min 陈旧锁自动接管——门禁
// 挂死/进程被杀不得永久死锁）。读侧只读锁并诚实标注「自举运行中」，仍不触发任何计算——
// 读写分离纪律不变。
// 落点辨析（修正「收据移状态根」候选方向）：收据 source_hash 描述引擎源态，且全部读取方
// （journey_review DEFAULT_ROOT=HERE.parent／recurrence_sop／port_audit／_gate_cached）
// 都从引擎根解析；移落点会断所有读取方，且引擎更新后状态根的旧收据会被误读为现行——
// 落点不动，缺的是生命周期层的产生者。
const SELFHEAL_LOCK_REL = join('archive', '.gate-selfheal.lock')
const SELFHEAL_LOG_REL = join('archive', '.gate-selfheal.log')
const SELFHEAL_LOCK_STALE_MS = 30 * 60 * 1000

export type SelfHealAction =
  | 'skip-receipt' | 'skip-no-root' | 'skip-no-interpreter'
  | 'skip-lock-fresh' | 'retry-stale-lock' | 'run'

// 纯决策函数（C13 自证决策表）：收据在→不动；root/解释器缺→诚实跳过（不造）；
// 锁在且新鲜→另有实例在跑，跳过；锁在但陈旧→接管重试。
export function selfHealDecision(o: {
  receiptExists: boolean; rootResolved: boolean; interpreterResolved: boolean;
  lockExists: boolean; lockAgeMs: number | null;
}): SelfHealAction {
  if (o.receiptExists) return 'skip-receipt'
  if (!o.rootResolved) return 'skip-no-root'
  if (!o.interpreterResolved) return 'skip-no-interpreter'
  if (!o.lockExists) return 'run'
  if (o.lockAgeMs !== null && o.lockAgeMs < SELFHEAL_LOCK_STALE_MS) return 'skip-lock-fresh'
  return 'retry-stale-lock'
}

// 自愈入口（export 供 C14 端到端自证）：收据缺＋root/解释器可用 → 单飞锁 → 后台 spawn 门禁。
// 返回决策与是否行动；任何失败路径（锁竞争/spawn 失败）如实报告、绝不抛
// （不得影响宿主主流程——boot 与工作台请求都包着它）。
export function attemptSelfHeal(o: {
  logger?: { info?: (m: string) => void; warn?: (m: string) => void };
  resolution: ResolutionResult | null;
  root: string | null | undefined;
  pkgEngineRoot?: string;
}): { acted: boolean; action: SelfHealAction; note: string } {
  const engRoot = o.pkgEngineRoot || join(PACKAGE_ROOT, 'python')
  const receipt = o.root ? resolveReceiptPath(o.root, '.gate-verdict.json', engRoot) : null
  const lockPath = join(engRoot, SELFHEAL_LOCK_REL)
  let lockExists = false
  let age: number | null = null
  try {
    lockExists = existsSync(lockPath)
    if (lockExists) age = Date.now() - statSync(lockPath).mtimeMs
  } catch { /* fail-closed：按无锁处理，决策走 run 后由 O_EXCL 兜住 */ }
  const interp = o.resolution?.resolved ?? null
  const action = selfHealDecision({
    receiptExists: !!receipt, rootResolved: !!o.root,
    interpreterResolved: !!interp, lockExists, lockAgeMs: age,
  })
  if (action !== 'run' && action !== 'retry-stale-lock') {
    return { acted: false, action, note: action }
  }
  // 单飞：O_EXCL 建锁；retry-stale-lock 先接管陈旧锁。锁竞争＝另有实例在跑，跳过。
  try {
    if (action === 'retry-stale-lock') { try { unlinkSync(lockPath) } catch { /* 并发已接管删除 */ } }
    const fd = openSync(lockPath, 'wx')
    try { writeFileSync(fd, JSON.stringify({ pid: process.pid, at: new Date().toISOString() })) } finally { closeSync(fd) }
  } catch (e) {
    const code = (e as NodeJS.ErrnoException)?.code
    if (code === 'EEXIST') return { acted: false, action: 'skip-lock-fresh', note: '并发自愈已在进行' }
    return { acted: false, action, note: '锁创建失败：' + String(code || e) }
  }
  const gateScript = join(engRoot, 'scripts', 'cognition_gate.py')
  const logPath = join(engRoot, SELFHEAL_LOG_REL)
  try {
    // 直接 fd 重定向（不经管道）：子进程 detached（宿主重启后仍存活跑完），stdout/stderr
    // 直落日志文件，不依赖宿主进程活着中转（管道中转在宿主退出时会断）。
    const logFd = openSync(logPath, 'w')
    const child = spawn(
      interp!.command,
      [...(interp!.prefixArgs || []), '-X', 'utf8', gateScript, '--state', String(o.root)],
      { cwd: String(o.root), stdio: ['ignore', logFd, logFd], detached: true, windowsHide: true },
    )
    const cleanup = (): void => {
      try { closeSync(logFd) } catch { /* 已关 */ }
      try { unlinkSync(lockPath) } catch { /* 锁已无 */ }
    }
    child.on('exit', (code) => {
      cleanup()
      o.logger?.info?.(`sec-cognition: 自举门禁完成（exit=${code}）；收据已写引擎根 archive/.gate-verdict.json，工作台刷即渲染`)
    })
    child.on('error', (err) => {
      cleanup()
      o.logger?.warn?.(`sec-cognition: 自举门禁启动失败（收据仍缺，可用 gate 工具重跑）：${String(err).slice(0, 200)}`)
    })
    child.unref()
    o.logger?.info?.(`sec-cognition: 首装自愈——收据缺失，后台运行门禁（state=${o.root}；日志=${logPath}）`)
    return { acted: true, action, note: 'started' }
  } catch (e) {
    try { unlinkSync(lockPath) } catch { /* 清理 */ }
    return { acted: false, action, note: 'spawn 失败：' + String(e).slice(0, 120) }
  }
}

function readGateSnapshot(root: string, pkgEngineRoot?: string): Record<string, unknown> {
  try {
    const src = resolveReceiptPath(root, '.gate-verdict.json', pkgEngineRoot)
    if (!src) {
      // R499：自举锁在→收据正由后台生成（首装/更新后自动产生），诚实过渡态而非
      // 「请先运行门禁」——读侧只读锁标注，不触发计算（读写分离不变）。
      const engRoot = pkgEngineRoot || join(PACKAGE_ROOT, 'python')
      let healing = false
      try { healing = existsSync(join(engRoot, SELFHEAL_LOCK_REL)) } catch { /* fail-closed：按未在跑 */ }
      return {
        text: '',
        data: null,
        error: healing
          ? '门禁自举运行中（首装/更新后后台自动生成收据，通常 1-2 分钟）：稍后刷新工作台即见裁定；久无反应查引擎 archive/.gate-selfheal.log 后用 gate 工具重跑'
          : `门禁收据缺失或不可读（${RECEIPT_ABSENT_HINT}.gate-verdict.json）；请先运行门禁（gate 工具）再开工作台`,
      }
    }
    const rec = JSON.parse(readFileSync(src.path, 'utf-8')) as Record<string, unknown>
    const itemText = (x: unknown): string => {
      if (x && typeof x === 'object') {
        const o = x as Record<string, unknown>
        return String(o.m ?? o.msg ?? o.k ?? '')
      }
      return String(x ?? '')
    }
    const errs = Array.isArray(rec.errs) ? rec.errs : []
    const warns = Array.isArray(rec.warns) ? rec.warns : []
    const lim = 5
    const data: Record<string, unknown> = {
      exit_code: rec.exit_code,
      ok: rec.status === 'PASS',
      n_err: typeof rec.n_err === 'number' ? rec.n_err : errs.length,
      n_warn: typeof rec.n_warn === 'number' ? rec.n_warn : warns.length,
      errors_top: errs.slice(0, lim).map(itemText),
      warns_top: warns.slice(0, lim).map(itemText),
      truncated: errs.length > lim || warns.length > lim,
      verdict_at: rec.at,
      cached: true,
      receipt_from: src.from,
      receipt_path: src.path,
      hint: `快照读数：最近一次门禁收据（来源：${src.from}）；强制重跑用 gate 工具 refresh=true`,
    }
    return { text: JSON.stringify(data).slice(0, 6000), data }
  } catch {
    return { text: '', data: null, error: '门禁收据不可读（解析失败）；请检查 archive/.gate-verdict.json 完整性或重跑门禁' }
  }
}

// R498 brief 归属纪律（与 gate 相反，不可照搬回落）：brief 收据从状态根语料派生
// （方向契约/判断案卷/成长状态），归属＝状态根（state_rel）。引擎里的 brief 是
// 「引擎自述」——拿它冒充项目简报＝归属混淆的假绿，故只读状态根、不打引擎回落。
// 引导不得吞前置条件与落点陷阱（.126 两条报错的教训）：
//   ①方向契约缺 → 人工闸门在前（direction/授权不可由脚本代填）→ 再 --write --root；
//   ②契约在而收据缺 → 直接 --write --root。
// 两形态都必须带 --root <状态根>：裸 --write 收据落引擎根（default_root=HERE.parent），
// 面板读状态根，永远看不见。
function readBriefSnapshot(root: string): Record<string, unknown> {
  try {
    const p = join(root, 'archive', '.executive-brief.json')
    if (!existsSync(p)) {
      // brief 缺失≠错误：如实 available=false（客户端呈现「未生成」引导），不挂死、不假数据。
      const hasDir = existsSync(join(root, 'archive', '.direction.json'))
      const reason = hasDir
        ? '总情简报尚未生成（状态根 archive/.executive-brief.json 缺）；运行 executive_brief.py --write --root <状态根> 生成（不带 --root 收据落引擎根，面板读状态根看不见）'
        : '当下无在押方向：方向契约 archive/.direction.json 缺失（人工闸门，方向/授权不可由脚本代填）——由用户批准方向契约后运行 executive_brief.py --write --root <状态根>（不带 --root 收据落引擎根，面板读状态根看不见）'
      return { text: '', data: { available: false, reason } }
    }
    const d = JSON.parse(readFileSync(p, 'utf-8')) as Record<string, unknown>
    const judgments = (d.judgments && typeof d.judgments === 'object' ? d.judgments : {}) as Record<string, unknown>
    const assessment = (d.assessment && typeof d.assessment === 'object' ? d.assessment : {}) as Record<string, unknown>
    const attention = (d.attention && typeof d.attention === 'object' ? d.attention : {}) as Record<string, unknown>
    const outcomes = Array.isArray(d.outcomes) ? d.outcomes : []
    const data: Record<string, unknown> = {
      available: true,
      src_hash: d.src_hash,
      version: d.version,
      primary_bet: d.primary_bet,
      horizon: d.horizon,
      outcomes: outcomes.map((x) => {
        const o = (x && typeof x === 'object' ? x : {}) as Record<string, unknown>
        return { id: o.id, name: o.name }
      }),
      current_constraint: assessment.current_constraint,
      judgments: { summary: judgments.summary, cases: judgments.cases },
      attention: { planned: attention.planned, actual: attention.actual },
      calibration: d.calibration,
      maintenance_signals: d.maintenance_signals,
      note: '快照读数：批量生成的总情简报（状态根 archive/.executive-brief.json）；重生成用 executive_brief.py --write --root <状态根>',
    }
    return { text: JSON.stringify(data).slice(0, 6000), data }
  } catch {
    // 解析失败≠未生成：两种缺失形态如实区分，不混报。
    return { text: '', data: { available: false, reason: '总情简报不可读（解析失败）；重生成用 executive_brief.py --write --root <状态根>' } }
  }
}

// —— R482 消费捕获快照读取器（工作台「当下」层·真实消费落地 surfacing）。
// 消费捕获＝「surfacing→真应用→record→rotate」常设控制点（SOP-125 捕获复盘控制点）。
// 工作台只读 append-only 登记流（archive/governance/reuse-engagement.jsonl），忠实投影
// 捕获状态——让「消费落地」成为可见日常，不靠记性。收据缺失如实报（不假绿、不挂死）；
// 与 gate/brief 快照同纪律：批量计算与读路径彻底解耦，端点只读取＋投影。
function readConsumptionSnapshot(root: string): Record<string, unknown> {
  try {
    const raw = readFileSync(join(root, 'archive', 'governance', 'reuse-engagement.jsonl'), 'utf-8')
    const NL = String.fromCharCode(10)
    const records: Array<Record<string, unknown>> = []
    for (const line of raw.split(NL)) {
      const t = line.trim()
      if (!t) continue
      try { records.push(JSON.parse(t) as Record<string, unknown>) } catch { /* 坏行跳过，不冒充完整 */ }
    }
    const byCognition: Record<string, number> = {}
    for (const r of records) {
      const c = typeof r.cognition === 'string' ? r.cognition : '?'
      byCognition[c] = (byCognition[c] || 0) + 1
    }
    const latest = records.slice(-5).reverse().map((r) => ({
      cognition: r.cognition ?? null,
      round: r.round ?? null,
      at: r.at ?? null,
      decision: typeof r.decision === 'string' ? r.decision.slice(0, 160) : null,
    }))
    const data: Record<string, unknown> = {
      available: true,
      total: records.length,
      distinct_cognitions: Object.keys(byCognition).length,
      by_cognition: byCognition,
      latest,
      note: '本卡计 reuse_engagement --record 正门登记流（append-only·仅此流）；完整复用计数并 PIL reuse_refs 去重，见 reuse_engagement --candidates；未捕获候选由 capture_review.py 挖掘',
    }
    return { text: JSON.stringify(data).slice(0, 6000), data }
  } catch {
    return { text: '', data: { available: false, reason: '消费登记流缺失（archive/governance/reuse-engagement.jsonl 缺）；尚未登记真实消费' } }
  }
}

// —— 工作台数据端点（R425）：webServer 命名路由，复用同一 McpBridge。
// 「一个操作，两个调用者」（dsh-doc user-actions）：agent 工具与面板共享同一
// 工具实现，不另立逻辑。每段独立 try/catch（一段失败不拖垮整板）。
// root 解析：配置 root > 最近一次工具调用的 root > null（面板如实标注）。
// R498：bridge 可能缺失/失败——端点注册与 bridge 成败解耦：getBridge() 请求时
// 现查（readyState 为准）；未就绪时 handler 返回诚实诊断（ok:false＋根因＋
// 候选尝试链＋修复建议），面板不再得到不透明 HTTP 404。
interface BridgeStateLike {
  failure: () => string | null
  resolution: () => ResolutionResult | null
}
function registerWorkbenchEndpoint(
  ctx: PluginContext,
  getBridge: () => McpBridge | null,
  tools: Array<{ name: string; inputSchema?: unknown }>,
  configuredRoot: string,
  getLastRoot: () => string | undefined,
  disposers: Disposer[],
  bridgeState?: BridgeStateLike,
): string {
  const webServer = getOptional<WebServerLike>(ctx, 'webServer')
  if (!webServer || typeof webServer.register !== 'function') {
    ctx.logger?.info?.('sec-cognition: webServer 服务不可用，工作台数据端点未注册（面板降级为引导）')
    return 'skipped(no-webServer)'
  }
  // 仅当工具 inputSchema 声明 root 参数时才传 root（避免未知参数被工具拒收）。
  const takesRoot = new Map<string, boolean>()
  for (const t of tools) {
    const raw = (t.inputSchema || {}) as Record<string, unknown>
    const props = (raw.properties || {}) as Record<string, unknown>
    takesRoot.set(t.name, Object.prototype.hasOwnProperty.call(props, 'root'))
  }
  // R434 端点扩段：extraArgs 透传工具窄参（如 disposition_list{limit:8}），把回包压进 6000 字符切片内，避免截断致 data=null。
  // R435：可选 transform——先解析全量 JSON 再变换为契约形状（截字段压 6000 字符内）后序列化，
  // 切片仅兜底；避免「切片截断 JSON → data=null 回落裸文本」（R434 tasks 暂缓同根因）。不传时行为不变。
  const callSection = async (
    b: McpBridge,
    toolName: string,
    extraArgs?: Record<string, unknown>,
    transform?: (data: Record<string, unknown>) => Record<string, unknown>,
  ): Promise<Record<string, unknown>> => {
    try {
      const root = configuredRoot || getLastRoot()
      const args: Record<string, unknown> = { ...(extraArgs || {}) }
      if (root && takesRoot.get(toolName)) args.root = root
      const r = await b.callTool(toolName, args) as {
        content?: Array<{ text?: string }>
        isError?: boolean
      }
      const text = r?.content?.map((c) => c.text || '').join('\n') || ''
      if (r?.isError) return { error: (text || 'tool error').slice(0, 400) }
      if (transform) {
        let parsed: unknown = null
        try { parsed = JSON.parse(text) } catch { /* 非 JSON → 回落切片呈现 */ }
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
          return { text: text.slice(0, 6000), data: null }
        }
        let out: Record<string, unknown>
        try {
          out = transform(parsed as Record<string, unknown>)
        } catch {
          return { text: text.slice(0, 6000), data: null }
        }
        const serialized = JSON.stringify(out)
        return { text: serialized.slice(0, 6000), data: out }
      }
      const sliced = text.slice(0, 6000)
      // R425 呈现层：fail-safe 结构化——工具输出为 JSON 时附 data，供客户端布局
      // 指标/键值/列表；解析失败 data=null，客户端回落纯文本，绝不抛出、不假结构。
      let data: unknown = null
      try {
        const parsed = JSON.parse(sliced)
        if (parsed && typeof parsed === 'object') data = parsed
      } catch { /* 非 JSON → 保持 null */ }
      return { text: sliced, data }
    } catch (e) {
      return { error: String(e).slice(0, 300) }
    }
  }
  try {
    const dispose = webServer.register({
      kind: 'exact',
      path: '/plugins/sec-cognition/status',
      handler: async (_req, res) => {
        const b = getBridge()
        // R498：bridge 缺失/未就绪——不跑工具段（会对死桥空等至超时），直接返回
        // 诚实诊断。客户端既有 ok:false 路径会把根因呈现出来（不再裸 404）。
        if (!b || b.readyState !== 'ok') {
          const rr = bridgeState?.resolution() ?? null
          const failure = bridgeState?.failure?.() ?? null
          let error: string
          if (rr && !rr.resolved) {
            error = `Python 桥未就绪：无可用解释器。\n${formatInterpreterFixHint(rr.attempts)}`
          } else {
            const interp = rr?.resolved
              ? `（解释器：${rr.resolved.label}${rr.resolved.version ? `，Python ${rr.resolved.version}` : ''}）`
              : ''
            error = `Python 桥未就绪：${(failure || '未知原因').slice(0, 400)}${interp}。请检查 python/scripts/mcp_server.py 完整性与 Python 版本兼容性；修复后重启 DSH 或热重载插件。`
          }
          const degraded = {
            ok: false,
            at: new Date().toISOString(),
            bridgeReady: false,
            error,
            diagnostics: {
              interpreter: rr?.resolved
                ? { label: rr.resolved.label, source: rr.resolved.source, version: rr.resolved.version ?? null }
                : null,
              attempts: (rr?.attempts ?? []).map((a) => ({
                candidate: a.candidate.label,
                command: a.candidate.command,
                source: a.candidate.source,
                ok: a.ok,
                reason: a.ok ? null : (a.reason ?? null),
                version: a.version ?? null,
              })),
            },
          }
          res.writeHead(200, {
            'content-type': 'application/json; charset=utf-8',
            'cache-control': 'no-store',
          })
          res.end(JSON.stringify(degraded))
          return
        }
        // R491：root 解析链加磁盘提示（跨重启）：configured → 内存 lastRoot → 提示文件。
        const rootHint = readRootHint()
        const root = configuredRoot || getLastRoot() || rootHint || null
        if (root) writeRootHint(root)
        // R499 首装自愈（请求触点）：收据缺而 root 刚解析出 → 后台跑一次门禁（单飞、幂等）。
        // 这是挂在请求上的生命周期动作（fire-and-forget），不是渲染路径的同步计算——
        // 读写分离纪律不变；覆盖「新装首次打开工作台、rootHint 尚未落盘」的 boot 触点盲区。
        if (root) {
          try {
            attemptSelfHeal({
              logger: { info: (m) => ctx.logger?.info?.(m), warn: (m) => ctx.logger?.warn?.(m) },
              resolution: bridgeState?.resolution?.() ?? null,
              root,
            })
          } catch { /* 自愈失败不得影响端点主响应 */ }
        }
        let payload: Record<string, unknown>
        try {
          // R434 扩段：debts/criteria/jr/harvest 供数（窄参压切片内）。
          // R435：lessons(practice list) 已实现——全量回包超 16KB 且含嵌套 events（R434 tasks 暂缓根因），
          // transform 先解析全量再压缩（顶层统计＋前 6 条 decision 记录，lesson 截 400 字符），序列化控 6000 内。
          // insights/insightStats(cg read/insight) 暂缓：cg 不在 bridge 工具注册表（mcp_server.py TOOLS，
          // tools/call fail-closed 未知工具 -32601）——不硬凑、不造假数据（段缺席 optional 卡自动隐藏）。
          // 第一性修复（工作台「内容5秒才出」）：根因＝读路径耦合批量重计算。
          // gate 段原每次加载调 gate 工具（R357 缓存仅 PASS/0err 命中——门禁红灯项目永不命中
          // →全量 gate ~90s），brief 段每次调 executive_brief（derive ~30s 无缓存），且后端为
          // 单进程串行 stdio——Promise.all 的「并行」是假象，端点耗时＝各工具之和。
          // 修复＝仪表盘只读预计算收据：gate/brief 直接读 archive 收据（毫秒级，诚实标注裁定/
          // 生成时刻），批量计算移出关键路径；其余七轻读段（<1.7s）保留实时。端点从 90s+ 降到 ~2s。
          // R498 第二层非实例修复：「状态根未定」从描述性报错升级为可行动指引
          // （config.root 配置 / bootstrap.py 初始化——新装机器两者皆无时的出路）。
          const rootUndetermined = (what: string): string =>
            `状态根未定：无法读${what}（config.root 未配且本会话尚无工具调用；状态根未初始化时先运行 bootstrap.py --state <工作区>）`
          const gate = root ? readGateSnapshot(root) : { text: '', data: null, error: rootUndetermined('门禁收据') }
          const brief = root ? readBriefSnapshot(root) : { text: '', data: null, error: rootUndetermined('总情简报') }
          const consumption = root ? readConsumptionSnapshot(root) : { text: '', data: null, error: rootUndetermined('消费登记流') }
          const [pending, debts, criteria, jr, harvest, lessons, cognitionMap, candidates] = await Promise.all([
            callSection(b, 'rulings_pending'),
            callSection(b, 'disposition_list', { limit: 8 }),
            callSection(b, 'criteria_list', { limit: 20 }),
            callSection(b, 'jr_latest'),
            callSection(b, 'harvest_status'),
            callSection(b, 'practice', { action: 'list' }, transformLessons),
            // R436：cognition_map 聚合段（四层投影骨干＋N/M/D/C/R 五类＋分族/时带/承重），回包已控 6000 内，pass-through 不 transform。
            callSection(b, 'cognition_map'),
            // R487：consume_candidates 复用候选三档显影（accumulate/generalize/dormant），直击 true_absorption_rate 瓶颈。
            callSection(b, 'consume_candidates'),
          ])
          payload = {
            ok: true,
            at: new Date().toISOString(),
            bridgeReady: true,
            root,
            tools: tools.map((t) => t.name),
            sections: { gate, brief, consumption, pending, debts, criteria, jr, harvest, lessons, cognitionMap, candidates },
          }
        } catch (e) {
          payload = { ok: false, error: String(e) }
        }
        // R491 stale-while-revalidate：计算完整（root 已解析且 ≥8/11 段有数据）→ 写磁盘缓存＋供实时；
        // 不完整（root 未定/桥未就绪）→ 回落缓存并诚实标注（cached＋生成时刻＋原因），绝不静默显空卡。
        const secs = (payload.sections ?? {}) as Record<string, { error?: unknown; data?: unknown } | undefined>
        const goodCount = Object.values(secs).filter((s) => s && !s.error && s.data != null).length
        const healthy = payload.ok === true && root != null && goodCount >= 8
        if (healthy && root) {
          writeWorkbenchCache(root, payload)
        } else {
          const cacheRoot = root || rootHint
          const cached = cacheRoot ? readWorkbenchCache(cacheRoot) : null
          if (cached) {
            payload = {
              ...cached,
              cached: true,
              cachedAt: (cached as { at?: string }).at ?? null,
              degraded: {
                reason: root == null
                  ? '状态根未定（config.root 未配且本会话尚无工具调用）：显示最近一次完整快照；首次工具调用解析出 root 后自动恢复实时；状态根未初始化时先运行 bootstrap.py --state <工作区> 初始化'
                  : `实时计算不完整（${goodCount}/${Object.keys(secs).length} 段有数据，桥可能未就绪）：显示最近一次完整快照`,
                goodCount,
                total: Object.keys(secs).length,
              },
            }
          }
        }
        res.writeHead(200, {
          'content-type': 'application/json; charset=utf-8',
          'cache-control': 'no-store',
        })
        res.end(JSON.stringify(payload))
      },
    })
    if (typeof dispose === 'function') disposers.push(dispose)
    ctx.logger?.info?.('sec-cognition: 工作台数据端点已注册（/plugins/sec-cognition/status）')
    return 'registered'
  } catch (e) {
    ctx.logger?.warn?.(`sec-cognition: 工作台端点注册失败（fail-closed）：${String(e)}`)
    return `register-threw(${String(e).slice(0, 200)})`
  }
}

// —— 运行时技能（R425 原任务：skill 可见性落地）：把包内 python/SKILL.md 注册为
// DSH 运行时技能。普通用户装插件即得可见技能，无需手动落盘 ~/.agents/skills。
// fail-closed：skills 服务缺失 / SKILL.md 缺失 / frontmatter 不齐 → 告警跳过。
function registerRuntimeSkill(ctx: PluginContext, disposers: Disposer[]): string {
  const skills = getOptional<SkillsLike>(ctx, 'skills')
  if (!skills || typeof skills.register !== 'function') {
    ctx.logger?.info?.('sec-cognition: skills 服务不可用，运行时技能未注册（知识面退化为对话入口）')
    return 'skipped(no-skills)'
  }
  try {
    const skillFile = join(PACKAGE_ROOT, 'python', 'SKILL.md')
    const raw = readFileSync(skillFile, 'utf-8')
    const fm = parseSkillFrontmatter(raw)
    if (!fm.name || !fm.description) {
      ctx.logger?.warn?.('sec-cognition: python/SKILL.md frontmatter 不齐（缺 name/description），技能未注册（fail-closed）')
      return 'skipped(frontmatter-incomplete)'
    }
    const dispose = skills.register({
      name: fm.name,
      description: fm.description,
      content: fm.body,
      source: 'runtime',
      path: skillFile,
      resourceBase: { kind: 'directory', path: join(PACKAGE_ROOT, 'python') },
      invocation: { modelInvocable: true, userInvocable: true },
    })
    if (typeof dispose === 'function') disposers.push(dispose)
    ctx.logger?.info?.(`sec-cognition: 运行时技能已注册（${fm.name}）`)
    return `registered(${fm.name})`
  } catch (e) {
    ctx.logger?.warn?.(`sec-cognition: 运行时技能注册失败（fail-closed）：${String(e)}`)
    return `threw(${String(e).slice(0, 200)})`
  }
}

export async function apply(ctx: PluginContext, config: Config = Config): Promise<() => void> {
  if (config.enabled === false) {
    ctx.logger?.warn?.('sec-cognition: enabled=false，工具未注册（fail-closed，不冒充就绪）')
    return () => {}
  }

  const configuredRoot = (config.root || '').trim()
  const script = config.moduleArgs?.length ? null : resolveScriptSpec(config.script)

  let disposers: Disposer[] = []
  // 工作台端点无会话上下文：记住最近一次工具调用的状态根
  // （面板标注「最近活动工作区」；从未调用过工具且未配置 root 时为 null，如实呈现）。
  let lastRoot = configuredRoot || undefined
  // R498：bridge 生命周期移入 boot（先解析解释器）。端点/技能注册与 bridge
  // 成败解耦——bridge 未就绪时端点仍注册，但返回诚实诊断（ok:false＋修复
  // 建议），面板不再得到不透明 HTTP 404。
  let bridge: McpBridge | null = null
  let resolution: ResolutionResult | null = null
  let bridgeFailure: string | null = null

  const boot = async (): Promise<void> => {
    // 阶段A：解释器解析＋bridge 启动＋工具注册。单点失败 → 阶段B/C 仍执行。
    let tools: Array<{ name: string; description: string; inputSchema?: Record<string, unknown> }> = []
    try {
      const res = await resolvePythonInterpreter({ configured: (config.python || '').trim() })
      resolution = res
      const r = res.resolved
      if (!r) throw new Error(formatInterpreterFixHint(res.attempts))
      ctx.logger?.info?.(`sec-cognition: Python 解释器已解析：${r.label}（${r.source}${r.version ? `，Python ${r.version}` : ''}）；尝试链：${res.attempts.map((a) => `${a.candidate.label}→${a.ok ? 'ok' : (a.reason || '失败')}`).join('；')}`)
      const b = new McpBridge({
        python: r.command,
        pythonArgs: r.prefixArgs,
        script: script || undefined,
        root: configuredRoot || undefined,
      })
      bridge = b
      if (!script && config.moduleArgs?.length) b.args = config.moduleArgs
      await b.start()
      tools = await b.listTools()
      // R47（DSH rc.7 适配）：defineTool 只接受单 options 对象
      //   options = { name, description, parameters, output:{schema,render}, execute }
      // （rc.6/rc.7 实测：defineTool<...>(options: DefineToolOptions)）。旧式两参
      //   defineTool({name,description,parameters}, fn) 在 rc.7 必抛 TypeError →
      //   工具一个都注册不上。这里优先走 options 形；若宿主仍是旧两参形（无
      //   options 形时的兜底），再回退旧调用——两形按"能否构造出 output 形"探测，
      //   不硬编码版本号。
      type DshToolsShape = {
        defineTool?: (a: unknown, b?: unknown) => ToolDef
      }
      let dshTools: DshToolsShape | null = null
      try {
        // 间接引用模块名：TS 不做静态解析（本机无该 peer 的类型声明），
        // 运行时由 DSH 提供；干净安装缺 peer 时 catch 降级（灵枢 #222 同纪律）。
        const peerName = '@deepseek-ai/dsh-tools'
        dshTools = await import(/* @vite-ignore */ peerName) as DshToolsShape
      } catch { /* 干净安装可能没有 optional peer */ }
      const selected = Array.isArray(config.tools) ? new Set(config.tools) : null
      for (const t of tools) {
        if (selected && !selected.has(t.name)) continue
        if (dshTools?.defineTool) {
          const callToolFn = async (args: Record<string, unknown>): Promise<unknown> => {
            const r = await b.callTool(t.name, args || {}) as {
              content?: Array<{ text?: string }>
              isError?: boolean
            }
            const text = r?.content?.map((c) => c.text || '').join('\n') || ''
            if (r?.isError) throw new Error(text || 'MCP tool error')
            return text
          }
          const executeTool = async (args: unknown, exec?: unknown): Promise<unknown> => {
            const baseArgs = (args || {}) as Record<string, unknown>
            const withRoot = await resolveCallRoot(
              baseArgs, configuredRoot, ctx, exec as ExecContext | undefined)
            const usedRoot = (withRoot as Record<string, unknown>).root
            if (typeof usedRoot === 'string' && usedRoot) lastRoot = usedRoot
            return callToolFn(withRoot)
          }
          let def: ToolDef | undefined
          // 【R425】逐工具隔离＋三段注册：单个工具的 schema 被宿主拒绝时
          // 不得中断整个 boot（现场教训：一个畸形 schema 连坐 9 个工具未注册）。
          // 段1 rc.7 形（参数映射＋output）；段2 旧两参形（rc.6 之前宿主）；
          // 段3 降级（空参数映射——工具仍可用，引擎侧 python 校验兜底；显式告警）。
          const outputSpec = {
            schema: { type: 'string' as const },
            render: (_a: unknown, v: unknown) => [{ type: 'text', text: String(v ?? '') }],
          }
          try {
            // rc.7 形：单 options 对象，parameters 是「参数名→字段定义」映射
            // （隐式开放对象根；不是带 type:object 的 JSON Schema 包裹）。
            // 实测 defineTool 传 {type:'object', properties} → JsonSchemaError
            // 「parameters.type must be a value schema object」；必须传 properties 映射。
            const raw = (t.inputSchema || {}) as Record<string, unknown>
            const props = normalizePropertyMap(raw.properties || {}) as Record<string, unknown>
            def = dshTools.defineTool({
              name: t.name,
              description: t.description || '',
              parameters: props,
              output: outputSpec,
              execute: executeTool,
            })
          } catch (e1) {
            try {
              // 旧两参形兜底：defineTool(def, fn)（rc.6 之前 / 旧 defineTool 形态）
              def = dshTools.defineTool({
                name: t.name,
                description: t.description || '',
                parameters: t.inputSchema || { type: 'object', properties: {} },
              }, executeTool)
            } catch {
              try {
                // 降级注册：空参数映射（宿主拒绝该工具 schema；工具仍可用，
                // 引擎侧 python 校验兜底）。显式告警，不静默降级。
                def = dshTools.defineTool({
                  name: t.name,
                  description: t.description || '',
                  parameters: {},
                  output: outputSpec,
                  execute: executeTool,
                })
                ctx.logger?.warn?.(`sec-cognition: 工具 ${t.name} 参数 schema 被宿主拒绝，已降级注册（无参数 schema）：${String(e1 instanceof Error ? e1.message : e1).slice(0, 200)}`)
              } catch (e3) {
                ctx.logger?.warn?.(`sec-cognition: 工具 ${t.name} 注册失败，跳过（不影响其他工具）：${String(e3)}`)
              }
            }
          }
          if (def) disposers.push(ctx.tools?.register(def) ?? (() => {}))
        } else {
          ctx.logger?.warn?.(`sec-cognition: dsh-tools 不可用，工具 ${t.name} 仅发现未注册`)
        }
      }
      ctx.logger?.info?.(`sec-cognition: 已注册 ${disposers.length} 个工具（${tools.map((t) => t.name).join(', ')}）`)
    } catch (e) {
      bridgeFailure = String(e)
      ctx.logger?.warn?.(`sec-cognition: bridge 启动失败，工具未注册（fail-closed）：${bridgeFailure.slice(0, 600)}`)
    }
    // 阶段B/C：工作台数据端点＋运行时技能——与阶段A 成败解耦（各自 fail-closed
    // 分支）。bridge 未就绪时端点返回诚实诊断（见 registerWorkbenchEndpoint R498）。
    registerWorkbenchEndpoint(ctx, () => bridge, tools, configuredRoot, () => lastRoot, disposers, {
      failure: () => bridgeFailure,
      resolution: () => resolution,
    })
    registerRuntimeSkill(ctx, disposers)
    // R499 首装自愈（boot 触点）：收据缺＋状态根可解析（config.root 或 rootHint）→ 后台跑
    // 一次门禁。与请求触点互补：boot 覆盖「插件加载即自愈」，请求触点覆盖「新装首次打开
    // 工作台、rootHint 尚未落盘」的窗口。单飞锁保证两触点不重复跑。
    attemptSelfHeal({
      logger: { info: (m) => ctx.logger?.info?.(m), warn: (m) => ctx.logger?.warn?.(m) },
      resolution,
      root: configuredRoot || readRootHint(),
    })
  }

  await boot()
  return () => {
    for (const d of disposers) { try { d() } catch { /* 注销幂等 */ } }
    if (bridge) void bridge.stop()
  }
}

export { McpBridge, readGateSnapshot, readBriefSnapshot }
