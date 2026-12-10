// MCP stdio 桥（R194 · 吸收灵枢 bridge.ts 机制，零运行时依赖）
// 【真源】本文件是 TypeScript 真源；src/bridge.js 由 tsc -p tsconfig.json 编译生成，禁手改（M2 派生分离）。
// 职责：spawn Python mcp_server.py 子进程，逐行 JSON-RPC（2024-11-05）握手、
// 工具发现与调用。不引入 @modelcontextprotocol/sdk，直接实现协议子集。
//
// 工具名纪律（R194）：本桥不改工具名、不加前缀。serverName 仅内部标识。
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
export class McpBridge {
    python;
    script;
    args; // index.ts 需注入 moduleArgs（-m 模式），故公开
    root;
    timeoutMs;
    proc = null;
    rl = null;
    seq = 0;
    pending = new Map();
    readyState = 'idle';
    constructor({ python = 'python', script, root, timeoutMs = 90000 } = {}) {
        this.python = python;
        this.script = script ?? null;
        this.args = [];
        this.root = root;
        this.timeoutMs = timeoutMs;
    }
    async start() {
        if (this.readyState === 'ok')
            return true;
        const argv = this.script ? [this.script, ...this.args] : [...this.args];
        if (this.root)
            argv.push('--root', this.root);
        this.proc = spawn(this.python, argv, {
            cwd: this.root || process.cwd(),
            stdio: ['pipe', 'pipe', 'pipe'],
            env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
        });
        if (!this.proc.stdout)
            throw new Error('spawn 未给出 stdout');
        this.rl = createInterface({ input: this.proc.stdout });
        this.rl.on('line', (line) => this._onLine(line));
        this.proc.stderr?.on('data', () => { });
        this.proc.on('exit', (code, signal) => this._onExit(code, signal));
        await this._request('initialize', {
            protocolVersion: '2024-11-05',
            capabilities: {},
            clientInfo: { name: 'sec-plugin-bridge', version: '1.0' },
        });
        this._write({ jsonrpc: '2.0', method: 'notifications/initialized' });
        this.readyState = 'ok';
        return true;
    }
    async listTools() {
        const r = await this._request('tools/list', {});
        return r?.tools || [];
    }
    async callTool(name, args = {}) {
        return this._request('tools/call', { name, arguments: args });
    }
    async stop() {
        if (this.proc && !this.proc.killed)
            this.proc.kill();
        this.readyState = 'stopped';
    }
    _write(msg) {
        if (!this.proc?.stdin?.writable) {
            throw new Error('bridge 子进程不可写（未启动或已退出）');
        }
        this.proc.stdin.write(JSON.stringify(msg) + '\n');
    }
    _request(method, params) {
        const id = ++this.seq;
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => {
                this.pending.delete(id);
                reject(new Error(`MCP 请求超时：${method}`));
            }, this.timeoutMs);
            this.pending.set(id, { resolve, reject, timer });
            try {
                this._write({ jsonrpc: '2.0', id, method, params });
            }
            catch (e) {
                clearTimeout(timer);
                this.pending.delete(id);
                reject(e);
            }
        });
    }
    _onLine(line) {
        let msg;
        try {
            msg = JSON.parse(line);
        }
        catch {
            return;
        }
        if (msg.id == null)
            return;
        const entry = this.pending.get(msg.id);
        if (!entry)
            return;
        clearTimeout(entry.timer);
        this.pending.delete(msg.id);
        if (msg.error) {
            entry.reject(new Error(`MCP 错误 ${msg.error.code ?? ''}: ${msg.error.message ?? 'unknown'}`));
        }
        else {
            entry.resolve(msg.result);
        }
    }
    _onExit(code, signal) {
        this.readyState = 'failed';
        for (const [, entry] of this.pending) {
            clearTimeout(entry.timer);
            entry.reject(new Error(`mcp_server.py 退出（code=${code} signal=${signal ?? 'none'}）`));
        }
        this.pending.clear();
    }
}
//# sourceMappingURL=bridge.js.map