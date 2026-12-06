'use strict'
// Observe an existing bot only. Caller's error handling and bot lifecycle remain its own.
const fs = require('node:fs')
const { performance } = require('node:perf_hooks')
const { randomUUID } = require('node:crypto')

function own(value, key) {
  try { return value && Object.getOwnPropertyDescriptor(value, key)?.value } catch { return undefined }
}
const number = value => typeof value === 'number' && Number.isFinite(value) ? value : null
const bound = (value, fallback, min, max) => Math.max(min, Math.min(max, Math.floor(number(value) ?? fallback)))
function text(value, limit = 240) {
  if (typeof value !== 'string') {
    value = own(value, 'text') ?? own(value, 'translate') ?? own(own(value, 'json'), 'text')
  }
  if (typeof value !== 'string') return ''
  return value.slice(0, 4096)
    .replace(/\u00a7[0-9a-fk-orx]/gi, '')
    .replace(/[\x00-\x1f\x7f]/g, ' ')
    .replace(/\/(?:login|register|l|reg)\b.*/gi, '/[auth REDACTED]')
    .replace(/\bBearer\s+[^\s,;]+/gi, 'Bearer [REDACTED]')
    .replace(/\b(?:access[_-]?token|refresh[_-]?token|token|password|passwd|secret|authorization)\b\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s,;]+)/gi, '[credential REDACTED]')
    .slice(0, limit)
}
function windowMeta(window) {
  return window && typeof window === 'object'
    ? { id: number(own(window, 'id')), type: text(own(window, 'type'), 80), title: text(own(window, 'title')) }
    : null
}
function snapshot(bot) {
  const entity = own(bot, 'entity'); const position = own(entity, 'position')
  return {
    position: { x: number(own(position, 'x')), y: number(own(position, 'y')), z: number(own(position, 'z')) },
    yaw: number(own(entity, 'yaw')), pitch: number(own(entity, 'pitch')),
    health: number(own(bot, 'health')), food: number(own(bot, 'food')),
    window: windowMeta(own(bot, 'currentWindow'))
  }
}

function attachObserver(bot, { output, runId, intervalMs = 1000, maxDurationMs = 180000, maxEvents = 2000 } = {}) {
  if (!bot || typeof bot.on !== 'function' || typeof bot.removeListener !== 'function') throw new TypeError('An existing EventEmitter bot is required')
  const interval = bound(intervalMs, 1000, 1000, 180000)
  const duration = bound(maxDurationMs, 180000, 1, 180000)
  const budget = bound(maxEvents, 2000, 1, 2000)
  const run = text(runId, 120) || randomUUID()
  const started = performance.now(); const listeners = []
  let fd; let sampleTimer; let deadline; let stopped = false; let warned = false
  let sequence = 0; let committedBytes = 0
  function notice() {
    if (warned) return
    warned = true
    try { process.stderr.write('minecraft-runtime-observer: telemetry stopped after an I/O failure.\n') } catch {}
  }
  function stop() {
    if (stopped) return
    stopped = true
    clearInterval(sampleTimer); clearTimeout(deadline)
    for (const [name, listener] of listeners) bot.removeListener(name, listener)
    if (fd !== undefined) {
      const closing = fd; fd = undefined
      try { fs.closeSync(closing) } catch { notice() }
    }
  }
  function record(type, fields = {}) {
    if (stopped) return false
    const elapsed = performance.now() - started
    if (elapsed >= duration) { stop(); return false }
    try {
      const row = { run_id: run, captured_at: new Date().toISOString(), monotonic_ms: Math.round(elapsed * 1000) / 1000,
        sequence: sequence + 1, type, snapshot: snapshot(bot), ...fields }
      const buffer = Buffer.from(JSON.stringify(row) + '\n')
      let offset = 0
      while (offset < buffer.length) {
        const written = fs.writeSync(fd, buffer, offset, buffer.length - offset)
        if (written <= 0) throw new Error('Incomplete write')
        offset += written
      }
      committedBytes += buffer.length
      if (++sequence >= budget) stop()
      return true
    } catch {
      try { fs.ftruncateSync(fd, committedBytes) } catch {} // Best effort: discard an incomplete final record.
      stop(); notice(); return false
    }
  }
  // Details are text only: never copy user objects, packet data, authentication options, or item contents.
  const observer = { stop, mark: (label, details) => record('mark', {
    label: text(label, 120), details: typeof details === 'string' ? text(details) : undefined
  }) }
  try { fd = fs.openSync(output, 'wx', 0o600) } catch { stop(); notice(); return observer }
  const handlers = {
    spawn: () => record('spawn'), respawn: () => record('respawn'), health: () => record('health'),
    windowOpen: window => record('windowOpen', { window: windowMeta(window) }),
    windowClose: window => record('windowClose', { window: windowMeta(window) }),
    kicked: (reason, loggedIn) => record('kicked', { reason: text(reason), logged_in: typeof loggedIn === 'boolean' ? loggedIn : null }),
    end: reason => { record('end', { reason: text(reason) }); stop() }
  }
  for (const [name, listener] of Object.entries(handlers)) { listeners.push([name, listener]); bot.on(name, listener) }
  sampleTimer = setInterval(() => record('state'), interval); sampleTimer.unref()
  deadline = setTimeout(stop, duration); deadline.unref()
  record('state')
  return observer
}
module.exports = { attachObserver }
