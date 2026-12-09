#!/usr/bin/env python3
"""Proof that nothing else changed (Part 00c).

Takes `generated`, `projects.specte-rs` and the `specte-rs` implementation of
every capability out of the old and the new map and compares what is left, as
parsed JSON and as text with those spans masked. Prints the method and the result.
Exit status 1 when anything else differs.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = '/root/rewrite/specte-rs/docs/playbook/capability-map/capability-map.json'


def spans(text):
    """(start, end) of every `"specte-rs": {` object, braces matched outside strings."""
    found = []
    for match in re.finditer(r'"specte-rs": \{', text):
        depth, index, in_string, escaped = 0, match.end() - 1, False, False
        while index < len(text):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == '\\':
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char == '{':
                depth += 1
            elif char == '}':
                depth -= 1
                if depth == 0:
                    break
            index += 1
        found.append((match.start() + len('"specte-rs": '), index + 1))
    return found


def masked(text):
    for start, end in reversed(spans(text)):
        text = text[:start] + '<specte-rs>' + text[end:]
    return re.sub(r'("generated": )"[^"]*"', r'\1"<generated>"', text, count=1)


def rest(capability_map):
    copy = json.loads(json.dumps(capability_map))
    copy.pop('generated')
    copy['projects'].pop('specte-rs')
    for capability in copy['capabilities'].values():
        capability['implementations'].pop('specte-rs')
    return copy


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--old', default=os.path.join(HERE, 'capability-map.orig.json'))
    parser.add_argument('--new', default=os.path.join(HERE, 'capability-map.json'))
    args = parser.parse_args()
    with open(args.old, 'rb') as handle:
        old_raw = handle.read()
    with open(args.new, 'rb') as handle:
        new_raw = handle.read()
    old = json.loads(old_raw)
    new = json.loads(new_raw)
    others = collections.Counter(
        project for capability in new['capabilities'].values() for project in capability['implementations']
        if project != 'specte-rs')

    method = ('method: old = %s (sha256 %s, %d bytes; the copy taken from %s at the start of the run), '
              'new = %s (%d bytes). Out of both: `generated`, `projects.specte-rs` and the `specte-rs` '
              'implementation of each of the %d capabilities. Compared (a) as parsed JSON and (b) as text, '
              'with the %d replaced objects and the `generated` line masked.') % (
        os.path.basename(args.old), hashlib.sha256(old_raw).hexdigest()[:16], len(old_raw), SOURCE,
        os.path.basename(args.new), len(new_raw), len(new['capabilities']), len(spans(old_raw.decode('utf-8'))))
    print(method)

    same_source = hashlib.sha256(open(SOURCE, 'rb').read()).hexdigest() == hashlib.sha256(old_raw).hexdigest()
    print('the source map in /root/rewrite/specte-rs is still the one this run started from: %s' % same_source)

    semantic = rest(old) == rest(new)
    canonical = json.dumps(rest(old), sort_keys=True) == json.dumps(rest(new), sort_keys=True)
    textual = masked(old_raw.decode('utf-8')) == masked(new_raw.decode('utf-8'))
    print('(a) parsed JSON, specte-rs parts taken out, old == new: %s' % semantic)
    print('(a) canonical dump of the same: %s' % canonical)
    print('(b) text with the masked spans, old == new: %s' % textual)
    print('implementations of the other projects, compared and untouched: %d (%s)' % (
        sum(others.values()), ', '.join('%s %d' % item for item in sorted(others.items()))))
    print('order of the top-level keys, of projects and of capabilities kept: %s' % (
        list(old) == list(new) and list(old['projects']) == list(new['projects']) and list(old['capabilities']) == list(new['capabilities'])))
    if semantic and canonical and textual:
        print('RESULT: EMPTY. Nothing outside the specte-rs parts changed.')
        return 0
    print('RESULT: DIFFERENCE outside the specte-rs parts.')
    return 1


if __name__ == '__main__':
    sys.exit(main())
