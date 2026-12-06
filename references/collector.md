# Evidence collector

On Linux, use `python3`. On Windows, use `py -3` or the Python executable from your virtual environment. In the examples below, paths are relative to the repository root. Run `python3 scripts/observer.py snapshot --help` for all snapshot flags.

## One run

Capture a baseline before the test action and use the same labels and files for every stage.

```bash
python3 scripts/observer.py baseline --run-id demo --out demo-run/baseline.json --log server=logs/latest.log
python3 scripts/observer.py snapshot --run-id demo --stage after --out demo-run/after --baseline demo-run/baseline.json --log server=logs/latest.log
```

Append `--image PATH --image-kind real-client-screen --require-image` if a verified client frame is available. See [capture backends](backends.md) for VM options. Omit the baseline to capture a bounded tail that can include older events.

## Read the results

- `evidence.json` records timestamps, source paths, collection status, log offsets and hashes.
- `screen.png` contains the converted frame when decoding succeeded. Compare timestamps with the test and open the frame to verify the visual result.
- Each `LABEL.log` is a bounded UTF-8 excerpt. `since_baseline` means the file identity and sampled bytes matched the baseline. `rotated_or_truncated`, `short_read`, and `truncated` indicate missing or uncertain coverage. A sampled fingerprint cannot detect every possible rewrite.
- Exit `0` means the configured collection completed. Exit `2` means a partial collection or invalid input. A partial snapshot can still contain useful evidence. Check `evidence.json` when it is present.

By default, the collector reads up to 32 KiB per log and accepts images up to 15 seconds old. It always leaves the scenario verdict to the reviewer. Baselines and snapshots should live in an output directory that only the operator can write. Windows artifacts inherit that directory's permissions.
