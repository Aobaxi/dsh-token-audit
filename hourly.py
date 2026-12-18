"""Live scan: token usage in the last N minutes, per session. No cache, no state."""
import json, os, re, shutil, subprocess, sys, tempfile, time

HOME = os.environ.get('DSH_HOME') or os.path.join(os.path.expanduser('~'), '.dsh')
EXEC = os.environ.get('DSH_EXEC_HOME') or (HOME.rstrip('\\/') + '-exec')
SEVEN = os.environ.get('SEVEN_ZIP') or shutil.which('7z') or r'C:\Program Files\7-Zip\7z.exe'
MINUTES = int(sys.argv[1]) if len(sys.argv) > 1 else 60

now_ms = int(time.time() * 1000)
since = now_ms - MINUTES * 60 * 1000

pat = re.compile(rb'"usage":\{"inputTokens":(\d+),"outputTokens":(\d+),"cacheReadTokens":(\d+),"cacheWriteTokens":(\d+),"totalTokens":(\d+)\}')
tpat = re.compile(rb'"time":(\d+)')

roots = [os.path.join(HOME, 'sessions'), os.path.join(EXEC, 'sessions')]
files = []
for root in roots:
    for dirpath, _, names in os.walk(root):
        for n in names:
            if n == 'session.v4.jsonl.zstd':
                p = os.path.join(dirpath, n)
                st = os.stat(p)
                if st.st_mtime * 1000 > since - 10 * 60 * 1000:
                    files.append((p, st.st_mtime))

rows = {}
for p, _ in files:
    sid = os.path.basename(os.path.dirname(p))
    with tempfile.TemporaryDirectory(prefix='hourly-') as tmp:
        result = subprocess.run([SEVEN, 'e', p, '-o' + tmp, '-y'], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        j = os.path.join(tmp, 'session.v4.jsonl')
        if result.returncode or not os.path.isfile(j):
            print(f'Cannot extract {p} (7-Zip exit {result.returncode})', file=sys.stderr)
            raise SystemExit(1)
        with open(j, 'rb') as f:
            for line in f:
                if b'"usage":{' not in line:
                    continue
                m = pat.search(line)
                if not m:
                    continue
                tm = tpat.search(line)
                if not tm or int(tm.group(1)) < since:
                    continue
                k = sid
                r = rows.setdefault(k, {'in': 0, 'out': 0, 'cache': 0, 'cw': 0, 'total': 0, 'reqs': 0})
                r['in'] += int(m.group(1)); r['out'] += int(m.group(2)); r['cache'] += int(m.group(3))
                r['cw'] += int(m.group(4)); r['total'] += int(m.group(5)); r['reqs'] += 1

tot = {k: 0 for k in ('in', 'out', 'cache', 'cw', 'total', 'reqs')}
print('=== last %d min, sessions ===' % MINUTES)
for sid, r in sorted(rows.items(), key=lambda kv: -kv[1]['total']):
    print('%-42s reqs=%-5d in=%-9d cache=%-11d out=%-8d total=%-11d' % (sid[:42], r['reqs'], r['in'], r['cache'], r['out'], r['total']))
    for k in tot:
        tot[k] += r[k]

# optional extra source: a separate agent process logging its own usage
fish = os.path.join(HOME, 'bili-duty', 'usage-log.jsonl')
ftot = 0; fn = 0
if os.path.exists(fish):
    for line in open(fish, encoding='utf-8', errors='ignore'):
        try:
            j = json.loads(line)
        except Exception:
            continue
        at = j.get('at') or ''
        try:
            ts = int(time.mktime(time.strptime(at[:19], '%Y-%m-%dT%H:%M:%S')) * 1000) if at else 0
        except Exception:
            ts = 0
        if ts >= since:
            ftot += int(j.get('in', 0)) + int(j.get('cache', 0)) + int(j.get('out', 0)); fn += 1
print('=== extra source rounds in window: %d, tokens=%d' % (fn, ftot))
print('=== TOTAL sessions: reqs=%d in=%d cache=%d out=%d cw=%d total=%d' % (tot['reqs'], tot['in'], tot['cache'], tot['out'], tot['cw'], tot['total']))
gt = tot['total'] + ftot
print('=== GRAND: %d (%.2f M)  cache_hit=%.1f%%' % (gt, gt / 1e6, 100.0 * tot['cache'] / tot['total'] if tot['total'] else 0))
