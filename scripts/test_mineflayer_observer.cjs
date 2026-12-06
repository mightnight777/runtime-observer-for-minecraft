'use strict'
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { EventEmitter } = require('node:events')
const { setTimeout: delay } = require('node:timers/promises')
const modulePath = path.join(__dirname, 'mineflayer_observer.cjs')

function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'mc-observer-'))
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }))
  const output = path.join(dir, 'telemetry.jsonl')
  const bot = Object.assign(new EventEmitter(), {
    entity: { position: { x: 1, y: 64, z: -3 }, yaw: 0.25, pitch: -0.5 },
    health: 20, food: 18, currentWindow: null,
    options: { password: 'PRIVATE_OPTIONS' }
  })
  for (const name of ['chat', 'quit', 'end', 'setControlState', 'look', 'clearControlStates']) {
    bot[name] = () => assert.fail(`observer invoked bot.${name}`)
  }
  bot._client = { write: () => assert.fail('observer wrote a packet') }
  return { bot, output, rows: () => fs.readFileSync(output, 'utf8').trim().split('\n').filter(Boolean).map(JSON.parse) }
}
function attach(t, bot, options) {
  assert.ok(fs.existsSync(modulePath), 'the observer module must exist')
  const observer = require(modulePath).attachObserver(bot, options)
  t.after(() => observer.stop())
  return observer
}

test('records documented events and snapshots, preserving application listeners and error semantics', t => {
  const f = fixture(t)
  let appSpawns = 0
  const appListener = () => { appSpawns++ }
  f.bot.on('spawn', appListener)
  attach(t, f.bot, { output: f.output, runId: 'run-events' })
  assert.equal(f.bot.listenerCount('error'), 0)
  const originalError = new Error('application handles this')
  assert.throws(() => f.bot.emit('error', originalError), e => e === originalError)
  f.bot.emit('spawn')
  f.bot.emit('respawn')
  f.bot.health = 14
  f.bot.emit('health')
  const window = { id: 2, type: 'minecraft:generic_9x3', title: { text: 'Chest' }, slots: ['PRIVATE_ITEM'] }
  f.bot.currentWindow = window
  f.bot.emit('windowOpen', window)
  f.bot.currentWindow = null
  f.bot.emit('windowClose', window)
  f.bot.emit('kicked', { text: 'Test complete' }, true)
  f.bot.emit('end', 'socketClosed')
  const rows = f.rows()
  assert.deepEqual(rows.map(r => r.type), ['state', 'spawn', 'respawn', 'health', 'windowOpen', 'windowClose', 'kicked', 'end'])
  assert.deepEqual(rows[1].snapshot, { position: { x: 1, y: 64, z: -3 }, yaw: 0.25, pitch: -0.5, health: 20, food: 18, window: null })
  assert.equal(rows[3].snapshot.health, 14)
  assert.deepEqual(rows[5].window, { id: 2, type: 'minecraft:generic_9x3', title: 'Chest' })
  assert.equal(rows[6].reason, 'Test complete')
  assert.equal(rows[6].logged_in, true)
  rows.forEach((r, i) => {
    assert.equal(r.run_id, 'run-events')
    assert.equal(r.sequence, i + 1)
    assert.ok(Number.isFinite(Date.parse(r.captured_at)))
    assert.ok(r.monotonic_ms >= (rows[i - 1]?.monotonic_ms ?? 0))
  })
  assert.deepEqual(f.bot.listeners('spawn'), [appListener])
  assert.equal(f.bot.listenerCount('end'), 0)
  f.bot.emit('spawn')
  assert.equal(appSpawns, 2)
  assert.equal(f.rows().length, 8)
  assert.doesNotMatch(fs.readFileSync(f.output, 'utf8'), /PRIVATE_OPTIONS|PRIVATE_ITEM/)
})

test('redacts auth text, bounds strings, and never serializes arbitrary objects or invokes getters', t => {
  const f = fixture(t)
  const observer = attach(t, f.bot, { output: f.output, runId: 'safe' })
  const hostile = { secret: 'PRIVATE_DETAIL', toString() { throw new Error('called toString') }, toJSON() { throw new Error('called toJSON') } }
  Object.defineProperty(hostile, 'text', { get() { throw new Error('called getter') } })
  observer.mark('L'.repeat(10000), hostile)
  observer.mark('credentials', '/login LOGIN_SECRET\n/register REGISTER_SECRET')
  observer.mark('tokens', 'token=TOKEN_SECRET password="PASS SECRET" Authorization: Bearer BEARER_SECRET')
  f.bot.entity.position.x = Infinity
  f.bot.entity.position.y = 5n
  f.bot.currentWindow = { id: 9, type: 'T'.repeat(5000), title: hostile }
  assert.doesNotThrow(() => f.bot.emit('kicked', hostile, false))
  observer.stop()
  const rows = f.rows()
  assert.equal(rows[1].details, undefined)
  assert.ok(rows[1].label.length <= 240)
  assert.equal(rows[4].snapshot.position.x, null)
  assert.equal(rows[4].snapshot.position.y, null)
  assert.ok(rows[4].snapshot.window.type.length <= 240)
  assert.equal(rows[4].snapshot.window.title, '')
  assert.doesNotMatch(fs.readFileSync(f.output, 'utf8'), /PRIVATE_DETAIL|LOGIN_SECRET|REGISTER_SECRET|TOKEN_SECRET|PASS SECRET|BEARER_SECRET/)
})

test('explicit stop prevents later marks, events, and timed samples without disconnecting the bot', async t => {
  const f = fixture(t)
  const observer = attach(t, f.bot, { output: f.output, runId: 'stop' })
  observer.mark('before', 'visible')
  observer.stop()
  observer.stop()
  assert.equal(observer.mark('after'), false)
  f.bot.emit('health')
  await delay(1050)
  assert.deepEqual(f.rows().map(r => r.type), ['state', 'mark'])
  assert.equal(f.bot.eventNames().length, 0)
})

test('sampling is limited to 1 Hz and the duration limit stops output and listeners', async t => {
  const f = fixture(t)
  const observer = attach(t, f.bot, { output: f.output, runId: 'duration', intervalMs: 1, maxDurationMs: 1100 })
  await delay(1250)
  const rows = f.rows()
  assert.equal(rows.length, 2)
  assert.ok(rows[1].monotonic_ms - rows[0].monotonic_ms >= 950)
  assert.equal(observer.mark('too-late'), false)
  assert.equal(f.bot.eventNames().length, 0)
})

test('even a requested larger event budget stops at 2000 complete JSONL records', t => {
  const f = fixture(t)
  const observer = attach(t, f.bot, { output: f.output, runId: 'cap', maxEvents: 100000 })
  for (let i = 0; i < 2100; i++) f.bot.emit('health')
  assert.equal(f.rows().length, 2000)
  assert.equal(f.rows().at(-1).sequence, 2000)
  assert.ok(fs.statSync(f.output).size < 1500000)
  assert.equal(observer.mark('over-budget'), false)
  assert.equal(f.bot.eventNames().length, 0)
})

test('exclusive creation preserves an existing file and returns an inactive observer with one notice', t => {
  const f = fixture(t)
  fs.writeFileSync(f.output, 'previous evidence\n')
  const notices = []
  t.mock.method(process.stderr, 'write', text => { notices.push(String(text)); return true })
  const observer = attach(t, f.bot, { output: f.output })
  assert.equal(observer.mark('ignored'), false)
  observer.stop()
  assert.equal(fs.readFileSync(f.output, 'utf8'), 'previous evidence\n')
  assert.equal(f.bot.eventNames().length, 0)
  assert.equal(notices.length, 1)
})

test('partial writes produce complete records; a disk error stops only the observer with one notice', t => {
  const f = fixture(t)
  const appListener = () => {}
  f.bot.on('health', appListener)
  const realWrite = fs.writeSync
  let fail = false
  let failedPartially = false
  t.mock.method(fs, 'writeSync', (fd, buffer, offset, length) => {
    if (fail && failedPartially) throw Object.assign(new Error('disk full'), { code: 'ENOSPC' })
    if (fail) failedPartially = true
    return realWrite(fd, buffer, offset, Math.min(length, 7))
  })
  const notices = []
  t.mock.method(process.stderr, 'write', text => { notices.push(String(text)); return true })
  const observer = attach(t, f.bot, { output: f.output, runId: 'disk' })
  assert.equal(observer.mark('partial-write'), true)
  assert.equal(f.rows().length, 2)
  fail = true
  assert.doesNotThrow(() => f.bot.emit('health'))
  assert.equal(observer.mark('after-error'), false)
  observer.stop()
  assert.equal(notices.length, 1)
  assert.equal(f.rows().length, 2)
  assert.deepEqual(f.bot.listeners('health'), [appListener])
  assert.equal(f.bot.listenerCount('spawn'), 0)
})
