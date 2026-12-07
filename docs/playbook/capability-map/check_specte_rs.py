#!/usr/bin/env python3
"""Check of the specte-rs column of the capability map (Part 00c).

Re-reads capability-map.json and confirms every specte-rs entry point: the file
exists under the wallet-core worktree, and the symbol is seen within three lines
of the recorded line. Prints the counts. The vector counts written in `tests`
are compared with vectors/manifest.json. Exit status 1 when something fails.
"""
import argparse
import collections
import json
os = __import__('os')
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rsloc

VECTORS = 'rust/wallet-vectors/tests/vectors.rs'


def vector_counts(text):
    """`a.b: 3, c.d: 4` of a tests string that names the vectors test."""
    if not text.startswith(VECTORS) or 'kinds ' not in text and 'kind ' not in text:
        return None
    inner = text[text.index('(') + 1:text.rindex(')')]
    inner = inner.split('kinds ', 1)[-1] if 'kinds ' in inner else inner.split('kind ', 1)[-1]
    out = {}
    for item in inner.split(';')[0].split(','):
        name, _, count = item.strip().rpartition(': ')
        if count.strip().isdigit():
            out[name.strip()] = int(count)
    return out


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--map', default=os.path.join(here, 'capability-map.json'))
    parser.add_argument('--worktree', default=os.environ.get('SPECTE_RS_WORKTREE', rsloc.DEFAULT_WORKTREE))
    parser.add_argument('--slack', type=int, default=3)
    args = parser.parse_args()
    with open(args.map, encoding='utf-8') as handle:
        capability_map = json.load(handle)
    with open(os.path.join(args.worktree, 'vectors', 'manifest.json'), encoding='utf-8') as handle:
        per_kind = json.load(handle)['per_kind']

    status = collections.Counter()
    confidence = collections.Counter()
    commits = collections.Counter()
    areas = collections.Counter()
    failures = []
    rows = crate_rows = points = existing = seen = 0
    counts_checked = counts_equal = 0
    for capability_id, capability in capability_map['capabilities'].items():
        row = capability['implementations'].get('specte-rs')
        if row is None:
            failures.append(capability_id + ': no specte-rs implementation')
            continue
        rows += 1
        status[row.get('status')] += 1
        confidence[row.get('confidence')] += 1
        commits[row.get('commit')] += 1
        points_of_row = row.get('entry_points', [])
        crate_rows += any(point['path'].startswith('rust/wallet/') for point in points_of_row)
        for point in points_of_row:
            points += 1
            parts = point['path'].split('/')
            areas['/'.join(parts[:2])] += 1
            is_file = os.path.isfile(os.path.join(args.worktree, point['path']))
            is_seen = rsloc.seen_on(point['path'], point['symbol'], point.get('line'), args.worktree, args.slack)
            existing += is_file
            seen += is_seen
            if not (is_file and is_seen):
                failures.append('%s: %s [%s] line %s: %s' % (
                    capability_id, point['path'], point['symbol'], point.get('line'),
                    'file missing under the worktree' if not is_file else 'symbol not within three lines'))
        for text in row.get('tests', []):
            claimed = vector_counts(text)
            if claimed is None:
                continue
            for kind, count in claimed.items():
                counts_checked += 1
                counts_equal += per_kind.get(kind) == count
                if per_kind.get(kind) != count:
                    failures.append('%s: kind %s: map says %s, manifest %s' % (capability_id, kind, count, per_kind.get(kind)))

    def show(label, counter, order):
        print('%s: %d (%s)' % (label, sum(counter.values()), ', '.join('%s %d' % (k, counter[k]) for k in order if counter[k])))

    show('specte-rs implementations by status', status, ('present', 'partial', 'absent', 'not established'))
    show('specte-rs implementations by confidence', confidence, ('verified', 'claimed'))
    print('commits named by the implementations: ' + ', '.join('%s %d' % item for item in sorted(commits.items())))
    print('rows with an entry point in rust/wallet: %d; rows with no entry point: %d' % (
        crate_rows, sum(1 for c in capability_map['capabilities'].values() if not c['implementations']['specte-rs'].get('entry_points'))))
    print('entry points: %d; file exists under the worktree: %d; symbol within three lines of the recorded line: %d' % (points, existing, seen))
    print('entry points by area: ' + ', '.join('%s %d' % item for item in sorted(areas.items())))
    print('vector counts in tests against vectors/manifest.json: %d checked, %d equal (manifest total %d)' % (counts_checked, counts_equal, sum(per_kind.values())))
    if failures:
        print('FAILURES: %d' % len(failures))
        for line in failures:
            print('  ' + line)
        return 1
    print('RESULT: every specte-rs entry point confirmed; no failure.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
