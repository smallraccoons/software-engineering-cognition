// DSH cordis 插件入口（R194）— 【真源】编译到 src/index.js
// 职责：注入 tools 服务 → spawn bridge → 把 mcp_server.py 的工具注册进 ctx.tools。
//
// 三条纪律（对齐灵枢）：
//   1. 工具名禁前缀：serverName 只作内部标识，注册名逐字用 MCP 返回的 name。
//   2. optional peer 惰性导入（灵枢 #222）：静态 import 会让干净安装整包不可加载。
//   3. fail-closed：bridge 未就绪时显错，不注册空工具冒充成功。

import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { McpBridge } from './bridge.js'

const HERE = dirname(fileURLToPath(import.meta.url))
const DEFAULT_SCRIPT = join(HERE, '..', 'python', 'scripts', 'mcp_server.py')

export const name = '@software-engineering-cognition/dsh-plugin'
export const inject = ['tools']

// 最小 Context 形状：不依赖 peer 包类型（本机无 cordis 源码），用结构类型对齐。
interface Disposer { (): void }
interface ToolDef { name: string; description: string; parameters: unknown }
interface PluginContext {
  tools?: { register(def: ToolDef): Disposer }
  logger?: {
    info?(msg: string): void
    warn?(msg: string): void
  }
}

export interface Config {
  python: string
  moduleArgs: string[]
  script?: string
  root: string
  tools: 'all' | string[]
  enabled: boolean
}

export const Config: Config = {
  python: 'python',
  moduleArgs: [],
  root: '',
  tools: 'all',
  enabled: true,
}

export async function apply(ctx: PluginContext, config: Config = Config): Promise<() => void> {
  if (config.enabled === false) {
    ctx.logger?.warn?.('sec-cognition: enabled=false，工具未注册（fail-closed，不冒充就绪）')
    return () => {}
  }

  const script = config.moduleArgs?.length ? null : (config.script || DEFAULT_SCRIPT)
  const bridge = new McpBridge({
    python: config.python || 'python',
    script: script || undefined,
    root: config.root || undefined,
  })
  if (!script && config.moduleArgs?.length) bridge.args = config.moduleArgs

  let disposers: Disposer[] = []
  const boot = async (): Promise<void> => {
    try {
      await bridge.start()
      const tools = await bridge.listTools()
      type DshToolsShape = {
        defineTool?: (def: unknown, fn: (args: Record<string, unknown>) => Promise<unknown>) => ToolDef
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
          const def = dshTools.defineTool({
            name: t.name,
            description: t.description || '',
            parameters: t.inputSchema || { type: 'object', properties: {} },
          }, async (args: Record<string, unknown>) => {
            const r = await bridge.callTool(t.name, args || {}) as {
              content?: Array<{ text?: string }>
              isError?: boolean
            }
            const text = r?.content?.map((c) => c.text || '').join('\n') || ''
            return r?.isError ? { error: text } : { content: text }
          })
          disposers.push(ctx.tools?.register(def) ?? (() => {}))
        } else {
          ctx.logger?.warn?.(`sec-cognition: dsh-tools 不可用，工具 ${t.name} 仅发现未注册`)
        }
      }
      ctx.logger?.info?.(`sec-cognition: 已注册 ${disposers.length} 个工具（${tools.map((t) => t.name).join(', ')}）`)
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
