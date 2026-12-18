"""Scan DSH session logs and aggregate token usage into session-cache.json + summary.json.

Incremental: only re-reads session files whose size/mtime changed.
"""
import os, re, json, shutil, subprocess, collections, datetime, sys

HOME = os.environ.get('DSH_HOME') or os.path.join(os.path.expanduser('~'), '.dsh')
EXEC = os.environ.get('DSH_EXEC_HOME') or (HOME.rstrip('\\/') + '-exec')
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, 'session-cache.json')
SUMMARY = os.path.join(BASE, 'summary.json')
FISH = os.path.join(HOME, 'bili-duty', 'usage-log.jsonl')      # optional extra source
LEDGER = os.path.join(HOME, '.dshw-usage.json')                # optional spend ledger
SEVEN = os.environ.get('SEVEN_ZIP') or shutil.which('7z') or r'C:\Program Files\7-Zip\7z.exe'
HOMES = [HOME, EXEC]
pat = re.compile(rb'"usage":\{"inputTokens":(\d+),"outputTokens":(\d+),"cacheReadTokens":(\d+),"cacheWriteTokens":(\d+),"totalTokens":(\d+)\}')
tpat = re.compile(rb'"time":(\d{13})')

os.makedirs(BASE, exist_ok=True)
cache = {}
if os.path.exists(CACHE):
    with open(CACHE, encoding='utf-8') as f:
        cache = json.load(f)

files = []
for h in HOMES:
    for root, dirs, fs in os.walk(os.path.join(h, 'sessions')):
        for f in fs:
            if f.endswith('.jsonl.zstd'):
                files.append(os.path.join(root, f))


def session_lines(p):
    cmd = [SEVEN, 'e', p, '-so']
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as pr:
        yield from pr.stdout
    if pr.returncode:
        raise subprocess.CalledProcessError(pr.returncode, cmd)


def read_session(p, st):
    c = collections.Counter()
    pd = collections.Counter()
    ph = collections.Counter()
    reqs = 0
    for line in session_lines(p):
        if b'"usage":{' not in line:
            continue
        m = pat.search(line)
        if not m:
            continue
        v = [int(x) for x in m.groups()]
        t = tpat.search(line)
        day = None
        hour = None
        if t:
            dt = datetime.datetime.fromtimestamp(int(t.group(1)) / 1000)
            day = dt.strftime('%Y-%m-%d')
            hour = dt.strftime('%Y-%m-%dT%H')
        c['in'] += v[0]; c['out'] += v[1]; c['cache'] += v[2]; c['cw'] += v[3]; c['total'] += v[4]
        reqs += 1
        if day:
            pd[day] += v[4]
        if hour:
            ph[hour] += v[4]
    return {'size': st.st_size, 'mtime': int(st.st_mtime), 'reqs': reqs, 'verified': True,
            'in': c['in'], 'cache': c['cache'], 'out': c['out'], 'total': c['total'],
            'byday': dict(pd), 'byhour': dict(ph)}


new = failed = 0
for p in files:
    try:
        st = os.stat(p)
        ent = cache.get(p)
        # Older entries were written without checking the extractor's exit status.
        if (ent and ent.get('verified') and 'byhour' in ent
                and ent['size'] == st.st_size and ent['mtime'] == int(st.st_mtime)):
            continue
        cache[p] = read_session(p, st)
        new += 1
    except (OSError, subprocess.CalledProcessError) as err:
        cache.pop(p, None)
        failed += 1
        print(f'Cannot scan {p}: {err}', file=sys.stderr)

alive = set(files)
for p in list(cache):
    if p not in alive:
        del cache[p]

with open(CACHE, 'w', encoding='utf-8') as f:
    json.dump(cache, f, ensure_ascii=False)

tot = collections.Counter()
byday = collections.defaultdict(int)
for e in cache.values():
    for k in ('in', 'cache', 'out', 'total'):
        tot[k] += e[k]
    for d, v in e['byday'].items():
        byday[d] += v

fish_tot = collections.Counter()
fish_day = collections.Counter()
if os.path.exists(FISH):
    for line in open(FISH, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        j = json.loads(line)
        for k in ('in', 'cache', 'out'):
            fish_tot[k] += int(j.get(k, 0))
        fish_tot['total'] += int(j.get('in', 0)) + int(j.get('cache', 0)) + int(j.get('out', 0))
        fish_day[j.get('day', '')] += int(j.get('in', 0)) + int(j.get('cache', 0)) + int(j.get('out', 0))

spend = {}
if os.path.exists(LEDGER):
    led = json.load(open(LEDGER, encoding='utf-8'))
    spend = {k: v for k, v in led.get('history', {}).items()}
    spend[led.get('date', 'today')] = led.get('todayUsage', 0)

today = datetime.datetime.now().strftime('%Y-%m-%d')
summary = {
    'generatedAt': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    'sessions': {'files': len(cache), 'in': tot['in'], 'cache': tot['cache'], 'out': tot['out'], 'total': tot['total']},
    'fishpond': {'total': fish_tot['total'], 'in': fish_tot['in'], 'cache': fish_tot['cache'], 'out': fish_tot['out']},
    'grand_total': tot['total'] + fish_tot['total'],
    'byday_sessions': dict(sorted(byday.items())),
    'byday_fishpond': dict(sorted(fish_day.items())),
    'spend': spend,
    'spend_total': round(sum(spend.values()), 2),
    'today': {'sessions': byday.get(today, 0), 'fishpond': fish_day.get(today, 0)},
    'files_rescanned': new,
    'files_failed': failed,
}
with open(SUMMARY, 'w', encoding='utf-8') as f:
    json.dump(summary, f, ensure_ascii=False, indent=1)

if failed:
    print(f'Incomplete scan: {failed} file(s) failed. Run collect.py again to retry.', file=sys.stderr)
    raise SystemExit(1)

pct = 100.0 * tot['cache'] / tot['total'] if tot['total'] else 0
print('rescanned=%d files=%d' % (new, len(cache)))
print('sessions_total=%d (in=%d cache=%d out=%d) cache_hit=%.1f%%' % (tot['total'], tot['in'], tot['cache'], tot['out'], pct))
print('fishpond_total=%d  grand_total=%d' % (fish_tot['total'], tot['total'] + fish_tot['total']))
print('today_sessions=%d today_fishpond=%d' % (byday.get(today, 0), fish_day.get(today, 0)))
print('spend_total=%.2f today_spend=%.2f' % (sum(spend.values()), spend.get(today, 0)))
