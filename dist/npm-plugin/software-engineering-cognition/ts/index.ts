// DSH cordis 插件入口（R194）— 【真源】编译到 src/index.js
// 职责：注入 tools 服务 → spawn bridge → 把 mcp_server.py 的工具注册进 ctx.tools。
//
// 三条纪律（对齐灵枢）：
//   1. 工具名禁前缀：serverName 只作内部标识，注册名逐字用 MCP 返回的 name。
//   2. optional peer 惰性导入（灵枢 #222）：静态 import 会让干净安装整包不可加载。
//   3. fail-closed：bridge 未就绪时显错，不注册空工具冒充成功。

import { fileURLToPath } from 'node:url'
import { dirname, join, isAbsolute, resolve } from 'node:path'
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { McpBridge } from './bridge.js'

const HERE = dirname(fileURLToPath(import.meta.url))
const PACKAGE_ROOT = join(HERE, '..')
const DEFAULT_SCRIPT = join(PACKAGE_ROOT, 'python', 'scripts', 'mcp_server.py')
// 与灵枢同纪律：POSIX 上默认解释器是 python3（PEP 394 的 python 常不存在）。
const DEFAULT_PYTHON = process.platform === 'win32' ? 'python' : 'python3'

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
  python: DEFAULT_PYTHON, script: '', moduleArgs: [], root: '', tools: 'all', enabled: true,
}
const ConfigSchema: any = Schema
  ? Schema.object({
      python: Schema.string().default(DEFAULT_PYTHON),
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

// —— 工作台数据端点（R425）：webServer 命名路由，复用同一 McpBridge。
// 「一个操作，两个调用者」（dsh-doc user-actions）：agent 工具与面板共享同一
// 工具实现，不另立逻辑。每段独立 try/catch（一段失败不拖垮整板）。
// root 解析：配置 root > 最近一次工具调用的 root > null（面板如实标注）。
function registerWorkbenchEndpoint(
  ctx: PluginContext,
  bridge: McpBridge,
  tools: Array<{ name: string; inputSchema?: unknown }>,
  configuredRoot: string,
  getLastRoot: () => string | undefined,
  disposers: Disposer[],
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
    toolName: string,
    extraArgs?: Record<string, unknown>,
    transform?: (data: Record<string, unknown>) => Record<string, unknown>,
  ): Promise<Record<string, unknown>> => {
    try {
      const root = configuredRoot || getLastRoot()
      const args: Record<string, unknown> = { ...(extraArgs || {}) }
      if (root && takesRoot.get(toolName)) args.root = root
      const r = await bridge.callTool(toolName, args) as {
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
        const root = configuredRoot || getLastRoot() || null
        let payload: Record<string, unknown>
        try {
          // R434 扩段：debts/criteria/jr/harvest 供数（窄参压切片内）。
          // R435：lessons(practice list) 已实现——全量回包超 16KB 且含嵌套 events（R434 tasks 暂缓根因），
          // transform 先解析全量再压缩（顶层统计＋前 6 条 decision 记录，lesson 截 400 字符），序列化控 6000 内。
          // insights/insightStats(cg read/insight) 暂缓：cg 不在 bridge 工具注册表（mcp_server.py TOOLS，
          // tools/call fail-closed 未知工具 -32601）——不硬凑、不造假数据（段缺席 optional 卡自动隐藏）。
          const [gate, brief, pending, debts, criteria, jr, harvest, lessons, cognitionMap] = await Promise.all([
            callSection('gate'),
            callSection('executive_brief'),
            callSection('rulings_pending'),
            callSection('disposition_list', { limit: 8 }),
            callSection('criteria_list', { limit: 20 }),
            callSection('jr_latest'),
            callSection('harvest_status'),
            callSection('practice', { action: 'list' }, transformLessons),
            // R436：cognition_map 聚合段（四层投影骨干＋N/M/D/C/R 五类＋分族/时带/承重），回包已控 6000 内，pass-through 不 transform。
            callSection('cognition_map'),
          ])
          payload = {
            ok: true,
            at: new Date().toISOString(),
            bridgeReady: true,
            root,
            tools: tools.map((t) => t.name),
            sections: { gate, brief, pending, debts, criteria, jr, harvest, lessons, cognitionMap },
          }
        } catch (e) {
          payload = { ok: false, error: String(e) }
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
  const bridge = new McpBridge({
    python: config.python || DEFAULT_PYTHON,
    script: script || undefined,
    root: configuredRoot || undefined,
  })
  if (!script && config.moduleArgs?.length) bridge.args = config.moduleArgs

  let disposers: Disposer[] = []
  // 工作台端点无会话上下文：记住最近一次工具调用的状态根
  // （面板标注「最近活动工作区」；从未调用过工具且未配置 root 时为 null，如实呈现）。
  let lastRoot = configuredRoot || undefined
  const boot = async (): Promise<void> => {
    try {
      await bridge.start()
      const tools = await bridge.listTools()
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
            const r = await bridge.callTool(t.name, args || {}) as {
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
      // 工作台（R425）：数据端点＋运行时技能——均为可选服务，缺失则告警跳过
      // （fail-closed，不冒充就绪；与工具注册同纪律）。
      registerWorkbenchEndpoint(ctx, bridge, tools, configuredRoot, () => lastRoot, disposers)
      registerRuntimeSkill(ctx, disposers)
    } catch (e) {
      ctx.logger?.warn?.(`sec-cognition: bridge 启动失败，工具未注册（fail-closed）：${String(e)}`)
    }
  }

  await boot()
  return () => {
    for (const d of disposers) { try { d() } catch { /* 注销幂等 */ } }
    void bridge.stop()
  }
}

export { McpBridge }
