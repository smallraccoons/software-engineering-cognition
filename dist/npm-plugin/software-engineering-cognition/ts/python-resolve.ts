// Python 解释器解析链（R498 · 非实例修复：分发态开箱即用）。
// 根因（Windows 现场实证闭环）：旧版假设「OS 默认 python 即真解释器」——新装 Windows 上
// python 常是微软商店占位符（0 字节 reparse point，exit 9009 "Python was not found"），
// 或未装 Python → bridge.start() 必败 → 工具与工作台端点全不注册 → 面板只得裸 HTTP 404。
// 本模块把「猜解释器」收口为「解析链＋健康探测」：
//   config.python > DSH 自带运行时（<home>/dsh-runtimes/*/dependencies/python）> 平台默认
// 逐候选探测（`import sys` 须 exit 0），首个成功者胜；全败产出结构化诊断
// （候选×原因×修复建议），上层（index.ts）据此 fail-closed 呈现，不再裸 404。
// 纪律：纯函数（buildPythonCandidates/formatInterpreterFixHint）由 selftest C10 自证；
// probe 是唯一 IO 点；不假设任何候选可用（fail-closed 同源）。

import { spawn, type ChildProcess } from 'node:child_process'
import { existsSync, readdirSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

export interface PythonCandidate {
  command: string        // 可执行文件（名字或绝对路径）
  prefixArgs: string[]   // 插在脚本前的参数（如 py launcher 的 ['-3']）
  source: string         // 候选来源：config | dsh-runtime | py-launcher | PATH
  label: string          // 人读标签（诊断/日志用）
}

export interface ProbeAttempt {
  candidate: PythonCandidate
  ok: boolean
  reason?: string   // 失败原因（exit code＋stderr 首行 / spawn 错误 / 超时）
  version?: string  // 成功时的 sys.version 短形状
}

export interface ResolutionResult {
  resolved: {
    command: string
    prefixArgs: string[]
    source: string
    label: string
    version?: string
  } | null
  attempts: ProbeAttempt[]
}

export interface BuildCandidatesOptions {
  configured?: string      // config.python（空＝未配置，解析链接管）
  platform?: string        // process.platform（测试可注入）
  dshHome?: string         // DSH 家目录（测试可注入；缺省 DSH_HOME > ~/.dsh）
  probeTimeoutMs?: number
}

// —— DSH 自带运行时 Python 发现（DSH 稳定约定：<home>/dsh-runtimes/*/dependencies/python/）。
// 实测（2026-12-28 双机）：Windows 为 dependencies/python/python.exe；POSIX 形状按
// bin/python3 → bin/python → python3 依次探测（best-effort，找不到不造路径）。
export function discoverDshRuntimePythons(opts: { platform?: string; dshHome?: string } = {}): string[] {
  const platform = opts.platform || process.platform
  const homes: string[] = []
  if (opts.dshHome) {
    homes.push(opts.dshHome)
  } else {
    const envHome = (process.env.DSH_HOME || '').trim()
    if (envHome) homes.push(envHome)
    try { homes.push(join(homedir(), '.dsh')) } catch { /* home 不可解析：跳过该源 */ }
  }
  const out: string[] = []
  const seen = new Set<string>()
  for (const home of homes) {
    let entries: string[] = []
    try { entries = readdirSync(join(home, 'dsh-runtimes')) } catch { continue }
    for (const entry of entries) {
      const base = join(home, 'dsh-runtimes', entry, 'dependencies', 'python')
      const shapes = platform === 'win32'
        ? [join(base, 'python.exe')]
        : [join(base, 'bin', 'python3'), join(base, 'bin', 'python'), join(base, 'python3')]
      for (const exe of shapes) {
        if (seen.has(exe)) continue
        try {
          if (existsSync(exe)) { seen.add(exe); out.push(exe); break }
        } catch { /* 单条目失败忽略 */ }
      }
    }
  }
  return out
}

// —— 候选链（纯函数，C10 自证）：config 最先（尊重用户显式意图，失败回退链并告警）
// > DSH 自带运行时 > 平台默认。去重（command＋prefixArgs 同即同候选）。
export function buildPythonCandidates(opts: BuildCandidatesOptions = {}): PythonCandidate[] {
  const platform = opts.platform || process.platform
  const isWin = platform === 'win32'
  const configured = (opts.configured || '').trim()
  const out: PythonCandidate[] = []
  const seen = new Set<string>()
  const push = (c: PythonCandidate): void => {
    const key = c.command + '\u0000' + c.prefixArgs.join('\u0000')
    if (seen.has(key)) return
    seen.add(key)
    out.push(c)
  }
  if (configured) {
    push({ command: configured, prefixArgs: [], source: 'config', label: `config.python=${configured}` })
  }
  for (const exe of discoverDshRuntimePythons({ platform, dshHome: opts.dshHome })) {
    push({ command: exe, prefixArgs: [], source: 'dsh-runtime', label: `DSH 自带运行时 ${exe}` })
  }
  if (isWin) {
    // py launcher 是 Windows 标准多版本入口（不依赖商店别名）；裸 python 保底。
    push({ command: 'py', prefixArgs: ['-3'], source: 'py-launcher', label: 'py -3（Windows 启动器）' })
    push({ command: 'python', prefixArgs: [], source: 'PATH', label: 'python（PATH）' })
  } else {
    // PEP 394：POSIX 规范名 python3；python 常不存在或指向 py2。
    push({ command: 'python3', prefixArgs: [], source: 'PATH', label: 'python3（PATH）' })
    push({ command: 'python', prefixArgs: [], source: 'PATH', label: 'python（PATH）' })
  }
  return out
}

// —— 健康探测：spawn `-c "import sys; print(sys.version)"`，要求 exit 0 且有版本输出。
// 微软商店占位符（exit 9009，stderr "Python was not found..."）如实记入 reason；
// ENOENT/超时/异常退出均诚实记录——不假设任何候选可用。
export async function probePython(candidate: PythonCandidate, timeoutMs = 5000): Promise<ProbeAttempt> {
  return new Promise<ProbeAttempt>((resolveP) => {
    let proc: ChildProcess
    try {
      proc = spawn(candidate.command, [...candidate.prefixArgs, '-c', 'import sys; print(sys.version)'], {
        stdio: ['ignore', 'pipe', 'pipe'],
        env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
      })
    } catch (e) {
      resolveP({ candidate, ok: false, reason: `spawn 失败：${String(e).slice(0, 160)}` })
      return
    }
    let stdout = ''
    let stderr = ''
    let settled = false
    let timer: ReturnType<typeof setTimeout> | null = null
    const finish = (attempt: ProbeAttempt): void => {
      if (settled) return
      settled = true
      if (timer) clearTimeout(timer)
      resolveP(attempt)
    }
    timer = setTimeout(() => {
      try { proc.kill() } catch { /* 忽略 */ }
      finish({ candidate, ok: false, reason: `探测超时（>${timeoutMs}ms）` })
    }, timeoutMs)
    proc.stdout?.on('data', (d: Buffer) => { stdout += String(d) })
    proc.stderr?.on('data', (d: Buffer) => { if (stderr.length < 400) stderr += String(d) })
    proc.on('error', (err: Error) => {
      finish({ candidate, ok: false, reason: err.message.slice(0, 160) })
    })
    proc.on('exit', (code: number | null) => {
      if (code === 0 && stdout.trim()) {
        const m = /Python (\S+)/.exec(stdout)
        finish({ candidate, ok: true, version: m ? m[1] : stdout.trim().slice(0, 40) })
      } else {
        const firstLine = (stderr.trim().split(/\r?\n/)[0] || '').slice(0, 140)
        finish({ candidate, ok: false, reason: `exit ${code ?? 'null'}${firstLine ? `: ${firstLine}` : ''}` })
      }
    })
  })
}

// —— 解析链：按序探测候选，首个成功即胜（短路）；全败返回结构化 attempts——
// 上层（index.ts）据此 fail-closed 诊断与端点降级呈现。
export async function resolvePythonInterpreter(
  opts: BuildCandidatesOptions = {},
): Promise<ResolutionResult> {
  const candidates = buildPythonCandidates(opts)
  const attempts: ProbeAttempt[] = []
  for (const c of candidates) {
    const a = await probePython(c, opts.probeTimeoutMs || 5000)
    attempts.push(a)
    if (a.ok) {
      return {
        resolved: {
          command: c.command,
          prefixArgs: c.prefixArgs,
          source: c.source,
          label: c.label,
          version: a.version,
        },
        attempts,
      }
    }
  }
  return { resolved: null, attempts }
}

// —— 修复建议（纯函数，C10 自证）：逐候选×原因＋三条修复路径＋重载指引。
// 微软商店占位符特别标注（新装 Windows 最常见坑）。
export function formatInterpreterFixHint(attempts: ProbeAttempt[]): string {
  const lines: string[] = ['未找到可用的 Python 解释器。已尝试候选：']
  for (const a of attempts) {
    const note = /not found|9009|Microsoft Store/i.test(a.reason || '') ? '（疑似 Microsoft Store 占位符）' : ''
    lines.push(`  - ${a.candidate.label} → ${a.ok ? 'ok' : (a.reason || '失败')}${note}`)
  }
  lines.push(
    '修复（任选其一）：',
    '  1) 安装 Python 3（python.org 安装包，勾选 "Add Python to PATH"），随后重启 DSH；',
    '  2) 在插件配置把 config.python 指向完整解释器路径（如 DSH 自带运行时：Windows %USERPROFILE%\\.dsh\\dsh-runtimes\\*\\dependencies\\python\\python.exe；POSIX .../dependencies/python/bin/python3）；',
    '  3) 确认 DSH 运行时自带 Python（检查上述 dsh-runtimes 目录）。',
    '修好后重启 DSH 桌面端或热重载插件（plugin_manager set_plugin enabled=true），工作台数据通道即恢复。',
  )
  return lines.join('\n')
}
