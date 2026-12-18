# -*- coding: utf-8 -*-
"""Windowed token report from session-cache.json (no decompression)."""
import argparse, collections, datetime, json, math, os, shutil, subprocess

HOME = os.environ.get('DSH_HOME') or os.path.join(os.path.expanduser('~'), '.dsh')
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, 'session-cache.json')
LABELS = os.path.join(BASE, 'labels.json')
SEVEN = os.environ.get('SEVEN_ZIP') or shutil.which('7z') or r'C:\Program Files\7-Zip\7z.exe'
FISH = os.path.join(HOME, 'bili-duty', 'usage-log.jsonl')
LEDGER = os.path.join(HOME, '.dshw-usage.json')


def label_for(sid, path, labels):
    if sid in labels:
        return labels[sid]
    name = ''
    try:
        pr = subprocess.Popen([SEVEN, 'e', '-so', path], stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL)
        for i, raw in enumerate(pr.stdout):
            if i > 200:
                break
            if b'"inserted"' not in raw:
                continue
            try:
                d = (json.loads(raw).get('data') or {})
                for m in d.get('inserted') or []:
                    src = (m.get('source') or {}).get('kind')
                    if (m.get('role') or 'user') != 'user' or src not in (None, 'user'):
                        continue
                    for part in m.get('content') or []:
                        if part.get('type') == 'text' and part.get('text', '').strip():
                            name = ' '.join(part['text'].split())[:26]
                            break
                    if name:
                        break
            except Exception:
                pass
            if name:
                break
        pr.stdout.close()
        pr.kill()
    except Exception:
        pass
    labels[sid] = name
    return name

# CNY per million tokens: (cache hit, miss, output)
VALLEY = (0.02, 1.0, 4.0)
PEAK = (0.04, 2.0, 8.0)


def price_for(dt):
    if dt.weekday() >= 5:
        return VALLEY
    return PEAK if 9 <= dt.hour < 24 else VALLEY


def money(hit, miss, out, p):
    return hit / 1e6 * p[0] + miss / 1e6 * p[1] + out / 1e6 * p[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hours', type=float, default=1)
    ap.add_argument('--day')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--top', type=int, default=8)
    a = ap.parse_args()

    if not math.isfinite(a.hours) or not 0 < a.hours <= 876000:
        ap.error('--hours must be a positive finite interval of at most 100 years')
    now = datetime.datetime.now()
    if not os.path.exists(CACHE):
        ap.error('Run python collect.py before generating a report')
    summary = os.path.join(os.path.dirname(CACHE), 'summary.json')
    if os.path.exists(summary):
        with open(summary, encoding='utf-8') as f:
            if json.load(f).get('files_failed'):
                ap.error('Incomplete scan. Run python collect.py again before reporting.')
    with open(CACHE, encoding='utf-8') as f:
        cache = json.load(f)

    if a.all:
        lo, hi = datetime.datetime(2000, 1, 1), now + datetime.timedelta(hours=1)
        label = 'all time'
    elif a.day:
        lo = datetime.datetime.strptime(a.day, '%Y-%m-%d')
        hi = lo + datetime.timedelta(days=1)
        label = a.day
    else:
        hi = now + datetime.timedelta(minutes=1)
        lo = now - datetime.timedelta(hours=a.hours)
        label = 'last %gh' % a.hours

    start_hour = lo.replace(minute=0, second=0, microsecond=0)
    hours = math.ceil((hi - start_hour).total_seconds() / 3600)
    cost = 0.0
    files = 0
    rows = {}
    paths = {}
    for path, e in cache.items():
        h = e.get('byhour') or {}
        if not h:
            continue
        hit = 0
        if not e.get('total'):
            continue
        for key, tokens in h.items():
            try:
                hour = datetime.datetime.strptime(key, '%Y-%m-%dT%H')
            except ValueError:
                continue
            if not start_hour <= hour < hi:
                continue
            hit += tokens
            cost += money(e['cache'], e['in'], e['out'], price_for(hour)) * tokens / e['total']
        if not hit:
            continue
        # approximate split: scale file-level totals by share of window
        share = hit / e['total'] if e['total'] else 0
        sid = os.path.basename(os.path.dirname(path))
        r = {
            'hit': int(e['cache'] * share),
            'miss': int(e['in'] * share),
            'out': int(e['out'] * share),
            'total': int(hit),
            'reqs': int(round(e['reqs'] * share)) if e['reqs'] else 0,
        }
        files += 1
        rows.setdefault(sid, collections.Counter()).update(r)
        paths[sid] = path

    tot = collections.Counter()
    for r in rows.values():
        for k in ('hit', 'miss', 'out', 'total', 'reqs'):
            tot[k] += r[k]

    fish_n = fish_tok = 0
    if os.path.exists(FISH):
        for line in open(FISH, encoding='utf-8', errors='ignore'):
            line = line.strip()
            if not line:
                continue
            try:
                j = json.loads(line)
                ts = datetime.datetime.strptime(j['at'][:19], '%Y-%m-%dT%H:%M:%S')
            except Exception:
                continue
            ts = ts.replace(tzinfo=None) + datetime.timedelta(hours=8)
            if lo <= ts < hi:
                fish_n += 1
                fish_tok += int(j.get('in', 0)) + int(j.get('cache', 0)) + int(j.get('out', 0))

    grand = tot['total'] + fish_tok
    print('window=%s  hours=%d  price=by usage hour' % (label, hours))
    print('--- top sessions')
    labels = {}
    if os.path.exists(LABELS):
        try:
            with open(LABELS, encoding='utf-8') as f:
                labels = json.load(f)
        except Exception:
            labels = {}
    for sid, r in sorted(rows.items(), key=lambda kv: -kv[1]['total'])[:max(1, a.top)]:
        nm = label_for(sid, paths[sid], labels)
        print('  %-38s %10d (reqs=%-4d) %s' % (sid[:38], r['total'], r['reqs'], nm))
    try:
        with open(LABELS, 'w', encoding='utf-8') as f:
            json.dump(labels, f, ensure_ascii=False)
    except Exception:
        pass
    print('--- sessions: %d files  reqs=%d  hit=%d  miss=%d  out=%d  total=%d'
          % (files, tot['reqs'], tot['hit'], tot['miss'], tot['out'], tot['total']))
    print('--- fishpond: %d rounds  %d tokens' % (fish_n, fish_tok))
    print('=== GRAND: %d (%.2f M)  est_cost=%.2f CNY  cache_hit=%.1f%%'
          % (grand, grand / 1e6, cost, 100.0 * tot['hit'] / tot['total'] if tot['total'] else 0))

    if a.hours <= 1.5 and not a.all and not a.day and os.path.exists(LEDGER):
        led = json.load(open(LEDGER, encoding='utf-8'))
        bal = led.get('lastBalance')
        print('--- ledger: today=%s CNY balance=%s' % (led.get('todayUsage'), bal))


if __name__ == '__main__':
    main()
