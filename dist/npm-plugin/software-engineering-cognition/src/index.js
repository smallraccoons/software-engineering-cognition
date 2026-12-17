// DSH cordis 插件入口（R194）— 【真源】编译到 src/index.js
// 职责：注入 tools 服务 → spawn bridge → 把 mcp_server.py 的工具注册进 ctx.tools。
//
// 三条纪律（对齐灵枢）：
//   1. 工具名禁前缀：serverName 只作内部标识，注册名逐字用 MCP 返回的 name。
//   2. optional peer 惰性导入（灵枢 #222）：静态 import 会让干净安装整包不可加载。
//   3. fail-closed：bridge 未就绪时显错，不注册空工具冒充成功。
import { fileURLToPath } from 'node:url';
import { dirname, join, isAbsolute, resolve } from 'node:path';
import { createRequire } from 'node:module';
import { McpBridge } from './bridge.js';
const HERE = dirname(fileURLToPath(import.meta.url));
const PACKAGE_ROOT = join(HERE, '..');
const DEFAULT_SCRIPT = join(PACKAGE_ROOT, 'python', 'scripts', 'mcp_server.py');
// 与灵枢同纪律：POSIX 上默认解释器是 python3（PEP 394 的 python 常不存在）。
const DEFAULT_PYTHON = process.platform === 'win32' ? 'python' : 'python3';
export const name = '@coco_water/dsh-plugin';
export const inject = ['tools'];
// cordis 4.1.0 resolveConfig() 对「导出了 Config 的插件」强制读
//   runtime.Config["~standard"].validate(config)
// （cordis/lib/index.js:246）。普通对象字面量没有 ~standard → undefined.validate
// TypeError（用户 desktop 档实测）。故 Config 必须是 schemastery schema：
// schema 原型带字符串键 ~standard（object，含 validate fn），cordis 才能校验。
// peer 由宿主提供（本机与 npx 缓存均为 schemastery 3.19.0），用 createRequire
// 同步解析——Config 须在模块顶层求值，不能像 dsh-tools 那样惰性 await import。
const require = createRequire(import.meta.url);
// 运行期由宿主提供 schemastery（本机/npx 缓存均 3.19.0）；用 any 形状避免
// 本地无该 peer 时的编译期类型解析，行为由 selftest 与 cordis resolveConfig 判据保证。
// R47（DSH rc.7 适配）：profile 顶层不带该 peer 的干净安装（r217-isolated 实测）里
// 顶层 require 会抛 MODULE_NOT_FOUND，整个插件 import 即失败。改为 try/catch 兜底：
//   - 有 peer（desktop/web，profiles/node_modules 顶层提供）→ schemastery schema
//     （带 ~standard，cordis resolveConfig 校验通过）；
//   - 无 peer → 退回带 ~standard 的最小手写校验器（纯 JS，无依赖），cordis 同样可校验；
//     这是配置面兜底，不是功能降级：插件其余逻辑不变。
let Schema = null;
try {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    Schema = require('@deepseek-ai/schemastery');
}
catch { /* 干净安装可能没有 optional peer（r217-isolated 实测） */ }
const FALLBACK_DEFAULTS = {
    python: DEFAULT_PYTHON, script: '', moduleArgs: [], root: '', tools: 'all', enabled: true,
};
const ConfigSchema = Schema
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
            validate(input) {
                const o = (input && typeof input === 'object') ? input : {};
                return { value: { ...FALLBACK_DEFAULTS, ...o } };
            },
        },
    };
export const Config = ConfigSchema;
function resolveScriptSpec(spec) {
    const s = (spec || '').trim();
    if (!s)
        return DEFAULT_SCRIPT;
    // 注释承诺「入口脚本相对本包根」——旧实现把相对路径交给 spawn cwd（DSH 宿主
    // 进程的 cwd 是 profile 目录），结果找不到脚本。这里按包根解析。
    return isAbsolute(s) ? s : resolve(PACKAGE_ROOT, s);
}
function getWorkingDirectory(ctx) {
    try {
        if (typeof ctx.get === 'function') {
            const svc = ctx.get('workingDirectory');
            if (svc)
                return svc;
        }
    }
    catch { /* 可选服务：旧宿主没有 workingDirectory 时回退到会话 header */ }
    return ctx.workingDirectory;
}
async function resolveCallRoot(baseArgs, configuredRoot, ctx, exec) {
    // 显式参数 > 插件配置 root > 会话当前目录。前两者非空时不动参数。
    if (baseArgs.root)
        return baseArgs;
    if (configuredRoot)
        return baseArgs;
    const agent = exec?.agent;
    if (!agent)
        return baseArgs;
    let cwd;
    const wd = getWorkingDirectory(ctx);
    if (wd?.ensure) {
        // DSH 0.3+：workingDirectory 是会话 cwd 的唯一权威。ensure 失败按 fail-closed
        // 抛出（不静默回退到可能已过期的 header cwd），错误由工具执行层呈现。
        cwd = await wd.ensure(agent, exec?.signal);
    }
    if (!cwd)
        cwd = agent.session?.header?.cwd;
    if (!cwd)
        return baseArgs;
    return { ...baseArgs, root: cwd };
}
export async function apply(ctx, config = Config) {
    if (config.enabled === false) {
        ctx.logger?.warn?.('sec-cognition: enabled=false，工具未注册（fail-closed，不冒充就绪）');
        return () => { };
    }
    const configuredRoot = (config.root || '').trim();
    const script = config.moduleArgs?.length ? null : resolveScriptSpec(config.script);
    const bridge = new McpBridge({
        python: config.python || DEFAULT_PYTHON,
        script: script || undefined,
        root: configuredRoot || undefined,
    });
    if (!script && config.moduleArgs?.length)
        bridge.args = config.moduleArgs;
    let disposers = [];
    const boot = async () => {
        try {
            await bridge.start();
            const tools = await bridge.listTools();
            let dshTools = null;
            try {
                // 间接引用模块名：TS 不做静态解析（本机无该 peer 的类型声明），
                // 运行时由 DSH 提供；干净安装缺 peer 时 catch 降级（灵枢 #222 同纪律）。
                const peerName = '@deepseek-ai/dsh-tools';
                dshTools = await import(/* @vite-ignore */ peerName);
            }
            catch { /* 干净安装可能没有 optional peer */ }
            const selected = Array.isArray(config.tools) ? new Set(config.tools) : null;
            for (const t of tools) {
                if (selected && !selected.has(t.name))
                    continue;
                if (dshTools?.defineTool) {
                    const callToolFn = async (args) => {
                        const r = await bridge.callTool(t.name, args || {});
                        const text = r?.content?.map((c) => c.text || '').join('\n') || '';
                        if (r?.isError)
                            throw new Error(text || 'MCP tool error');
                        return text;
                    };
                    const executeTool = async (args, exec) => {
                        const baseArgs = (args || {});
                        const withRoot = await resolveCallRoot(baseArgs, configuredRoot, ctx, exec);
                        return callToolFn(withRoot);
                    };
                    let def;
                    try {
                        // rc.7 形：单 options 对象，parameters 是「参数名→字段定义」映射
                        // （隐式开放对象根；不是带 type:object 的 JSON Schema 包裹）。
                        // 实测 defineTool 传 {type:'object', properties} → JsonSchemaError
                        // 「parameters.type must be a value schema object」；必须传 properties 映射。
                        const raw = (t.inputSchema || {});
                        const props = (raw.properties || {});
                        def = dshTools.defineTool({
                            name: t.name,
                            description: t.description || '',
                            parameters: props,
                            output: {
                                schema: { type: 'string' },
                                render: (_a, v) => [{ type: 'text', text: String(v ?? '') }],
                            },
                            execute: executeTool,
                        });
                    }
                    catch {
                        // 旧两参形兜底：defineTool(def, fn)（rc.6 之前 / 旧 defineTool 形态）
                        def = dshTools.defineTool({
                            name: t.name,
                            description: t.description || '',
                            parameters: t.inputSchema || { type: 'object', properties: {} },
                        }, executeTool);
                    }
                    if (def)
                        disposers.push(ctx.tools?.register(def) ?? (() => { }));
                }
                else {
                    ctx.logger?.warn?.(`sec-cognition: dsh-tools 不可用，工具 ${t.name} 仅发现未注册`);
                }
            }
            ctx.logger?.info?.(`sec-cognition: 已注册 ${disposers.length} 个工具（${tools.map((t) => t.name).join(', ')}）`);
        }
        catch (e) {
            ctx.logger?.warn?.(`sec-cognition: bridge 启动失败，工具未注册（fail-closed）：${String(e)}`);
        }
    };
    await boot();
    return () => {
        for (const d of disposers) {
            try {
                d();
            }
            catch { /* 注销幂等 */ }
        }
        void bridge.stop();
    };
}
export { McpBridge };
//# sourceMappingURL=index.js.map