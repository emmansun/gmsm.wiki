# -*- coding: utf-8 -*-
"""Wiki internal-link checker.

- skips fenced code blocks, inline code spans, and auto-detection false contexts
- parses link destinations with balanced-paren support (CommonMark rule)
- resolves targets against *.md files in the wiki root (with or without .md)
"""
import glob
import os
import re
import sys
import urllib.parse

WIKI = os.path.dirname(os.path.abspath(__file__))

link_re = re.compile(r'\[([^\]]*)\]\(')


def parse_destination(text, i):
    """Parse a balanced-paren destination starting at text[i] == '('.
    Returns (destination, index_after) or (None, i) if malformed."""
    assert text[i] == '('
    depth = 0
    j = i
    while j < len(text):
        ch = text[j]
        if ch == '\\' and j + 1 < len(text):
            j += 2
            continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0:
                return text[i + 1:j], j + 1
        j += 1
    return None, i  # unbalanced -> malformed inline link


def strip_code(text):
    text = re.sub(r'```.*?```', '', text, flags=re.S)
    text = re.sub(r'`[^`\n]*`', '', text)
    return text


def main():
    all_files = {os.path.relpath(p, WIKI).replace('\\', '/')
                 for p in glob.glob(os.path.join(WIKI, '*')) +
                 glob.glob(os.path.join(WIKI, '*', '*'))
                 if os.path.isfile(p)}
    broken = []
    for path in sorted(glob.glob(os.path.join(WIKI, '*.md'))):
        base = os.path.basename(path)
        text = strip_code(open(path, encoding='utf-8').read())
        for m in link_re.finditer(text):
            dest, _ = parse_destination(text, m.end() - 1)
            if dest is None:
                continue
            dest = dest.split()[0] if dest.split() else ''
            if dest.startswith(('http://', 'https://', '#', 'mailto:')):
                continue
            name = urllib.parse.unquote(dest.split('#')[0])
            if not name:
                continue
            if name in all_files or name + '.md' in all_files:
                continue
            broken.append((base, name))
    if broken:
        for src, name in broken:
            print(f'BROKEN  {src}  ->  {name}')
        print(f'total broken = {len(broken)}')
    else:
        print('all internal links OK')


if __name__ == '__main__':
    sys.exit(main())
