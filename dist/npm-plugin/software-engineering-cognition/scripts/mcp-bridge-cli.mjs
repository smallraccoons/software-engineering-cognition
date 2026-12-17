#!/usr/bin/env node
// 独立桥 CLI：不装进 DSH 也能验证 bridge→mcp_server 协议链（selftest 用）。
import { McpBridge } from '../src/bridge.js'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const HERE = dirname(fileURLToPath(import.meta.url))
const SCRIPT = join(HERE, '..', 'python', 'scripts', 'mcp_server.py')

const argv = process.argv.slice(2)
const cmd = argv[0] || 'selftest'
const root = argv.includes('--root') ? argv[argv.indexOf('--root') + 1] : process.cwd()

const python = process.env.SEC_PYTHON
  || (process.platform === 'win32' ? 'python' : 'python3')
const b = new McpBridge({ python, script: SCRIPT, root })
try {
  await b.start()
  const tools = await b.listTools()
  if (cmd === 'list') {
    console.log(JSON.stringify(tools, null, 2))
  } else if (cmd === 'call') {
    const name = argv[1]
    if (!name) throw new Error('call 需工具名：node mcp-bridge-cli.mjs call <name>')
    const r = await b.callTool(name, {})
    console.log(JSON.stringify(r, null, 2))
  } else {
    console.log(`bridge OK: ${tools.length} tools (${tools.map((t) => t.name).join(', ')})`)
  }
  await b.stop()
  process.exit(0)
} catch (e) {
  console.error('bridge FAIL:', String(e))
  await b.stop()
  process.exit(1)
}
