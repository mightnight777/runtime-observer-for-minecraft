"""Bounded runtime evidence collection. Never decides whether a game test passed.

Python 3.11+. Screenshots require Pillow 13.0.0 or later.
Only explicit source paths/VMs are read. No server starts, network listeners,
keystrokes, credential discovery, background loops, or automatic installs.
"""
import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import PackageNotFoundError, version
import io
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import time


FINGERPRINT_BYTES = 4096
BASELINE_BYTES = 1024 * 1024
IMAGE_BYTES = 50 * 1024 * 1024
IMAGE_FORMATS = ('PNG', 'JPEG', 'PPM')
MIN_PILLOW = (13, 0, 0)
WINDOWS_DEVICES = re.compile(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])', re.I)


def utc(timestamp=None):
    return datetime.fromtimestamp(time.time() if timestamp is None else timestamp,
                                  timezone.utc).isoformat(timespec='milliseconds')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private_file(path, mode):
    encoding = {} if mode == 'xb' else {'encoding': 'utf-8', 'newline': '\n'}
    return open(path, mode, opener=lambda name, flags: os.open(name, flags, 0o600), **encoding)


def save_json(path, data):
    with private_file(path, 'x') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def open_source(path):
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError('source is not a regular file')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('source is not a regular file')
        return os.fdopen(fd, 'rb', buffering=0)
    except BaseException:
        os.close(fd)
        raise


def pillow_version():
    try:
        return version('Pillow')
    except PackageNotFoundError:
        return None


def supported_pillow(installed):
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:\.post\d+)?', installed or '')
    return bool(match and tuple(map(int, match.groups())) >= MIN_PILLOW)


def capture_tool(name):
    # Search trusted, absolute PATH entries only. In particular, do not let
    # Windows select an executable from the current project directory.
    filename = name + '.exe' if os.name == 'nt' else name
    for folder in os.get_exec_path():
        path = Path(folder)
        if path.is_absolute():
            resolved = shutil.which(str(path / filename))
            if resolved:
                return resolved
    return None


def log_sources(values):
    sources = {}
    seen = set()
    for value in values:
        label, sep, raw = value.partition('=')
        if not sep or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,40}', label) or not raw:
            raise ValueError('use --log LABEL=PATH with letters, digits, - or _ in LABEL')
        if WINDOWS_DEVICES.fullmatch(label):
            raise ValueError('reserved log label: ' + label)
        if label.lower() in seen:
            raise ValueError('duplicate log label: ' + label)
        seen.add(label.lower())
        sources[label] = Path(raw).expanduser().resolve()
    return sources


def redact(text):
    # Deliberately best-effort: review before sharing, never promise anonymity.
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]', '', text)
    text = re.sub(r'(?im)(/(?:login|log|l|register|reg)[ \t]+)[^\r\n]+', r'\1[REDACTED]', text)
    text = re.sub(r'(?i)\b(?:Bearer|Authorization[ \t]*:[ \t]*Basic)[ \t]+[^\s,;"\x27}]+',
                  '[credential REDACTED]', text)
    text = re.sub(
        r'(?i)(\b(?:password|passwd|(?:access[_-]?|refresh[_-]?)?token|secret|api[_-]?key|'
        r'authorization)\b["\x27]?[ \t]*[:=][ \t]*)'
        r'(?:"(?:\\[^\r\n]|[^"\\\r\n])*(?:"|\\?(?=$|\r?\n))|'
        r"'(?:\\[^\r\n]|[^'\\\r\n])*(?:'|\\?(?=$|\r?\n))|[^\s,;\x22\x27}]+)",
        r'\1[REDACTED]', text)
    return text


def fingerprint(path):
    with open_source(path) as stream:
        info = os.fstat(stream.fileno())
        count = min(info.st_size, FINGERPRINT_BYTES)
        prefix = stream.read(count)
        stream.seek(info.st_size - count)
        tail = stream.read(count)
        after = os.fstat(stream.fileno())
        if (len(prefix) != count or len(tail) != count or
                after.st_size != info.st_size or after.st_mtime_ns != info.st_mtime_ns):
            raise ValueError('log changed while creating baseline; capture a new baseline')
    return {'path': str(path), 'device': info.st_dev, 'inode': info.st_ino,
            'offset': info.st_size, 'prefix_bytes': len(prefix),
            'prefix_sha256': digest(prefix), 'tail_bytes': len(tail),
            'tail_sha256': digest(tail), 'source_mtime': utc(info.st_mtime)}


def baseline_integer(record, field, maximum):
    value = record.get(field)
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f'baseline {field} must be an integer in 0..{maximum}')
    return value


def baseline_timestamp(value, field):
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError(f'baseline {field} must be an ISO timestamp with a timezone')
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'baseline {field} must be an ISO timestamp with a timezone') from exc
    if parsed.utcoffset() is None:
        raise ValueError(f'baseline {field} must include a timezone')


def validate_log_baseline(record, path):
    if not isinstance(record, dict):
        raise ValueError('baseline log record must be an object')
    raw_path = record.get('path')
    if (not isinstance(raw_path, str) or '\x00' in raw_path or len(raw_path) > 32768 or
            not Path(raw_path).is_absolute() or raw_path != str(path)):
        raise ValueError('baseline log path must match the configured absolute source path')
    baseline_integer(record, 'device', 2 ** 64 - 1)
    baseline_integer(record, 'inode', 2 ** 64 - 1)
    offset = baseline_integer(record, 'offset', 2 ** 63 - 1)
    if 'tail_bytes' not in record or 'tail_sha256' not in record:
        raise ValueError('baseline lacks EOF continuity data; capture a new baseline')
    for sample in ('prefix', 'tail'):
        count = baseline_integer(record, sample + '_bytes', FINGERPRINT_BYTES)
        if count != min(offset, FINGERPRINT_BYTES):
            raise ValueError(f'baseline {sample}_bytes does not match the recorded offset')
        checksum = record.get(sample + '_sha256')
        if not isinstance(checksum, str) or not re.fullmatch(r'[0-9a-f]{64}', checksum):
            raise ValueError(f'baseline {sample}_sha256 must be a SHA-256 hex digest')
    baseline_timestamp(record.get('source_mtime'), 'source_mtime')


def validate_baseline(data, run_id, sources):
    if not isinstance(data, dict):
        raise ValueError('baseline root must be an object')
    if type(data.get('schema')) is not int or data['schema'] != 1 or data.get('run_id') != run_id:
        raise ValueError('baseline schema/run_id does not match this run')
    baseline_timestamp(data.get('created_at'), 'created_at')
    if not isinstance(data.get('errors'), list):
        raise ValueError('baseline errors must be a list')
    if data['errors']:
        raise ValueError('baseline has errors; fix missing sources and capture a new baseline')
    if not isinstance(data.get('logs'), dict) or set(data['logs']) != set(sources):
        raise ValueError('baseline and snapshot must have the same log labels')
    for label, path in sources.items():
        try:
            validate_log_baseline(data['logs'][label], path)
        except ValueError as exc:
            raise ValueError(f'baseline log {label}: {exc}') from exc


def baseline(args, sources):
    data = {'schema': 1, 'run_id': args.run_id, 'created_at': utc(), 'logs': {}}
    errors = []
    for label, path in sources.items():
        try:
            data['logs'][label] = fingerprint(path)
        except (OSError, ValueError) as exc:
            errors.append({'label': label, 'error': str(exc)})
    data['errors'] = errors
    output = Path(args.out).expanduser().absolute()
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    save_json(output, data)
    print(json.dumps({'baseline': str(output), 'errors': errors}))
    return 2 if errors else 0


def collect_log(label, path, output, previous, limit):
    result = {'label': label, 'source': str(path), 'status': 'error'}
    try:
        if previous is not None:
            validate_log_baseline(previous, path)
        with open_source(path) as stream:
            info = os.fstat(stream.fileno())
            scope, offset = 'tail_includes_prior_entries', 0
            if previous is not None:
                same = (previous['path'] == str(path) and
                        previous['device'] == info.st_dev and previous['inode'] == info.st_ino and
                        info.st_size >= previous['offset'])
                if same:
                    # Sampling both ends catches common copytruncate/regrow cases.
                    # Sparse fingerprints cannot prove that arbitrary rewrites did not occur.
                    prefix = stream.read(previous['prefix_bytes'])
                    stream.seek(previous['offset'] - previous['tail_bytes'])
                    tail = stream.read(previous['tail_bytes'])
                    same = (digest(prefix) == previous['prefix_sha256'] and
                            digest(tail) == previous['tail_sha256'])
                scope = 'since_baseline' if same else 'rotated_or_truncated'
                if same:
                    offset = previous['offset']
            start = max(offset, info.st_size - limit)
            boundary = b'\n'
            if start:
                stream.seek(start - 1)
                boundary = stream.read(1)
            stream.seek(start)
            expected = max(0, info.st_size - start)
            raw = stream.read(expected)
            after = os.fstat(stream.fileno())
        short_read = len(raw) != expected or not boundary
        end = start + len(raw)
        omitted = 0
        if boundary != b'\n' and raw:
            newline = raw.find(b'\n')
            omitted = len(raw) if newline < 0 else newline + 1
            raw = raw[omitted:]
        excerpt = redact(raw.decode('utf-8', errors='replace')).encode('utf-8')
        name = f'{label}.log'
        with private_file(output / name, 'xb') as dest:
            dest.write(excerpt)
        result.update(status='collected', file=name, scope=scope,
                      start_offset=start + omitted, end_offset=end,
                      truncated=start > offset or omitted > 0,
                      omitted_leading_bytes=omitted,
                      omitted_leading_interval=({'start_offset': start, 'end_offset': start + omitted}
                                                if omitted else None),
                      short_read=short_read, source_mtime=utc(info.st_mtime),
                      source_changed_during_read=(after.st_size != info.st_size or after.st_mtime_ns != info.st_mtime_ns),
                      sha256=digest(excerpt), redaction='best_effort')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result['error'] = str(exc)
    return result


def collect_image(args, output):
    result = {'status': 'unavailable', 'kind': args.image_kind,
              'visually_inspected': False, 'capture_liveness': 'unverified'}
    if not (args.image or args.libvirt or args.virtualbox):
        result['reason'] = 'no image source configured'
        return result
    raw_path = None
    try:
        if not supported_pillow(pillow_version()):
            raise RuntimeError('Screenshots require Pillow 13.0.0 or later; see requirements-image.txt')
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError('Could not import Pillow from the current Python environment') from exc
        if args.image:
            source = Path(args.image).expanduser().resolve()
            result.update(backend='file', source=str(source),
                          freshness_basis='source_file_mtime_not_proof_of_live_capture')
        else:
            raw_path = output / 'screen.raw'
            source = raw_path
            if args.libvirt:
                command = ['virsh', '--connect', args.uri, 'screenshot', '--domain', args.libvirt,
                           '--file', str(source), '--screen', str(args.screen)]
                backend, vm = 'libvirt', args.libvirt
            else:
                command = ['VBoxManage', 'controlvm', args.virtualbox, 'screenshotpng',
                           str(source), str(args.screen)]
                backend, vm = 'virtualbox', args.virtualbox
            result.update(backend=backend, vm=vm, kind='vm-console', screen=args.screen,
                          freshness_basis='capture_command_interval', command_started_at=utc())
            executable = capture_tool(command[0])
            if executable is None:
                raise RuntimeError(f'{command[0]} was not found on PATH')
            command[0] = executable
            proc = subprocess.run(command, timeout=args.timeout, check=False,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
            result.update(command_finished_at=utc(), command_exit_code=proc.returncode)
            if proc.returncode:
                raise RuntimeError(f'{backend} capture failed with exit code {proc.returncode}')
        with open_source(source) as stream:
            info = os.fstat(stream.fileno())
            if info.st_size > IMAGE_BYTES:
                raise ValueError('image exceeds 50 MiB collection limit')
            raw = stream.read(IMAGE_BYTES + 1)
            after = os.fstat(stream.fileno())
        if len(raw) > IMAGE_BYTES:
            raise ValueError('image exceeds 50 MiB collection limit')
        changed = (len(raw) != info.st_size or info.st_mtime_ns != after.st_mtime_ns
                   or info.st_size != after.st_size)
        age = time.time() - info.st_mtime
        result.update(source_mtime=utc(info.st_mtime), source_age_seconds=round(age, 3),
                      source_sha256=digest(raw), source_changed_during_read=changed)
        try:
            with Image.open(io.BytesIO(raw), formats=IMAGE_FORMATS) as probe:
                image_format = probe.format
                width, height = probe.size
                if width * height > 40000000:
                    raise ValueError('image exceeds 40 megapixel limit')
                probe.verify()
            with Image.open(io.BytesIO(raw), formats=IMAGE_FORMATS) as image:
                image.load()
                with private_file(output / 'screen.png', 'xb') as frame:
                    image.convert('RGB').save(frame, format='PNG')
        except Image.DecompressionBombError as exc:
            raise ValueError('image exceeds safe pixel limit: ' + str(exc)) from exc
        status = 'collected'
        if changed:
            status = 'changed_during_read'
        elif age < -5:
            status = 'clock_skew'
        elif age > args.max_age:
            status = 'stale'
        result.update(status=status, file='screen.png', source_format=image_format,
                      width=width, height=height,
                      sha256=digest((output / 'screen.png').read_bytes()))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        result.update(status='error', error=str(exc))
    finally:
        if raw_path is not None:
            try:
                raw_path.unlink(missing_ok=True)
            except OSError:
                result.update(status='error', error='could not remove temporary capture screen.raw')
    return result


def snapshot(args, sources):
    previous = None
    if args.baseline:
        baseline_path = Path(args.baseline).expanduser()
        with open_source(baseline_path) as stream:
            raw = stream.read(BASELINE_BYTES + 1)
        if len(raw) > BASELINE_BYTES:
            raise ValueError('baseline exceeds 1 MiB collection limit')
        try:
            previous = json.loads(raw)
        except RecursionError as exc:
            raise ValueError('baseline JSON nesting is too deep') from exc
        validate_baseline(previous, args.run_id, sources)
    output = Path(args.out).expanduser().absolute()
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    data = {'schema': 1, 'run_id': args.run_id, 'stage': args.stage,
            'collection_started_at': utc(), 'scenario_verdict': 'not_evaluated',
            'notes': ['Review the actual image with an image tool; file freshness does not prove a live client.',
                      'Log excerpts require matching session/player IDs and source clocks; redaction is best-effort.']}
    data['image'] = collect_image(args, output)
    data['logs'] = [collect_log(label, path, output,
                               previous['logs'][label] if previous else None, args.log_bytes)
                    for label, path in sources.items()]
    bad_image = data['image']['status'] not in ('collected', 'unavailable')
    if args.require_image and data['image']['status'] != 'collected':
        bad_image = True
    incomplete_logs = any(item['status'] != 'collected' or item.get('scope') == 'rotated_or_truncated'
                          or item.get('truncated') or item.get('source_changed_during_read')
                          or item.get('short_read') for item in data['logs'])
    data['collection_status'] = 'partial' if bad_image or incomplete_logs else 'complete'
    data['collection_finished_at'] = utc()
    save_json(output / 'evidence.json', data)
    print(json.dumps({'manifest': str(output / 'evidence.json'),
                      'image': str(output / 'screen.png') if data['image'].get('file') else None,
                      'collection_status': data['collection_status'],
                      'scenario_verdict': data['scenario_verdict']}))
    return 2 if data['collection_status'] == 'partial' else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    sub.add_parser('inspect', help='show local capabilities; does not access any VM')
    for operation in ('baseline', 'snapshot'):
        command = sub.add_parser(operation)
        command.add_argument('--out', required=True, help='new file for baseline; new directory for snapshot')
        command.add_argument('--run-id', required=True)
        command.add_argument('--log', action='append', default=[], metavar='LABEL=PATH')
        if operation == 'snapshot':
            command.add_argument('--stage', default='sample')
            command.add_argument('--baseline')
            command.add_argument('--require-image', action='store_true')
            group = command.add_mutually_exclusive_group()
            group.add_argument('--image', help='existing fresh image from a verified capture method')
            group.add_argument('--libvirt', metavar='VM', help='capture this domain on the accessible host')
            group.add_argument('--virtualbox', metavar='VM', help='capture this VM on the accessible host')
            command.add_argument('--uri', help='explicit verified libvirt connection URI')
            command.add_argument('--screen', type=int, default=0)
            command.add_argument('--image-kind', choices=['real-client-screen', 'vm-console', 'bot-world-render'], default='vm-console')
            command.add_argument('--max-age', type=float, default=15)
            command.add_argument('--timeout', type=float, default=15)
            command.add_argument('--log-bytes', type=int, default=32768)
    args = parser.parse_args(argv)
    try:
        if args.operation == 'inspect':
            installed = pillow_version()
            print(json.dumps({'os': platform.system(), 'python': platform.python_version(),
                              'pillow': installed, 'image_support': supported_pillow(installed),
                              'session_type': os.environ.get('XDG_SESSION_TYPE'),
                              'tools': {name: shutil.which(name) for name in
                                        ('virsh', 'VBoxManage', 'magick', 'grim', 'spectacle', 'ssh', 'node')},
                              'note': 'availability is not VM access or capture readiness'}, indent=2))
            return 0
        if not args.run_id.strip():
            raise ValueError('run-id cannot be empty')
        sources = log_sources(args.log)
        if args.operation == 'baseline':
            return baseline(args, sources)
        if not math.isfinite(args.max_age) or args.max_age <= 0:
            raise ValueError('max-age must be finite and positive')
        if not math.isfinite(args.timeout) or not 0 < args.timeout <= 60:
            raise ValueError('timeout must be in (0, 60] seconds')
        if not 1 <= args.log_bytes <= 2 * 1024 * 1024 or args.screen < 0:
            raise ValueError('log-bytes must be 1..2097152; screen must be nonnegative')
        if args.libvirt and not args.uri:
            raise ValueError('--libvirt requires an explicit --uri')
        vm = args.libvirt if args.libvirt is not None else args.virtualbox
        if vm is not None and (not vm.strip() or vm.startswith('-')):
            raise ValueError('VM name or ID must be nonempty and cannot start with a dash')
        return snapshot(args, sources)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print('observer: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
