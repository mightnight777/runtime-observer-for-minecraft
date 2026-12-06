# Passive Mineflayer telemetry

The CommonJS adapter attaches to a bot that your test harness already owns. The adapter uses Node.js built-ins. It records allowlisted lifecycle and window events, position, yaw/pitch, health and food. Event fields can be empty or null when the bot object does not expose them as direct data properties.

```javascript
const { attachObserver } = require('./scripts/mineflayer_observer.cjs')

// Call before the scenario starts. The parent directory must exist.
const observer = attachObserver(existingBot, {
  output: './demo-run/bot.jsonl',
  runId: 'demo',
  intervalMs: 1000,
  maxDurationMs: 30000,
  maxEvents: 250
})
observer.mark('before-test')
// The existing harness runs the scenario here.
observer.stop()
```

Use a new file for each run. The adapter stops on explicit stop, bot end, I/O failure, or the configured limits. It samples at most once per second and writes up to 2,000 records over at most 180 seconds. Each record includes a UTC timestamp and a sequence number. The harness keeps responsibility for the bot's connection and error handling.

Use mark labels and details that are safe to store. Window titles and disconnect reasons can still contain private data. Treat log redaction as best effort and review JSONL before sharing.
