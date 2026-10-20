# -*- coding: utf-8 -*-
"""Lint wiki markdown for known math rendering pitfalls.

Rules:
  R1  opening $ must be preceded by ASCII whitespace (CJK char before $ breaks detection)
  R2  no `#` in any math span (markdown strips backslash escapes -> raw # reaches KaTeX)
  R3  no `\\|` in inline math (GFM converts to literal |); use \\Vert
  R5  cross-span underscore emphasis: per line, a pure OPENER `_` (e.g. `)_{64}`)
      can pair with a pure CLOSER `_` (e.g. `d_{len}`) across math spans and
      break $ pairing. Uses CommonMark left/right-flanking rules; a delimiter
      that is BOTH opener and closer (e.g. `}_{aes}`) cannot pair alone.
  R6  no `\\_` inside math spans (markdown strips the backslash -> raw _ reaches KaTeX)
  R7  no CJK chars inside math spans (KaTeX CJK support is unreliable)
  R8  inline math must not start or end with whitespace (breaks $ detection)

Skipped contexts: fenced code blocks, indented code blocks (tab / 4+ spaces),
inline code spans, and markdown link destinations. Display $$...$$ blocks may
span multiple lines; they are exempt from R5/R8 but still checked for R2/R6/R7
on the same line.
"""
import re, io, sys

ALNUM = re.compile(r'[A-Za-z0-9]')


def _is_punct(ch):
    return ch is not None and (not ch.isspace()) and (not ALNUM.match(ch))


def underscore_delims(line):
    """Return list of ('opener'|'closer'|'both') for each `_` per CommonMark rules.

    A character counts as punctuation if it is neither whitespace nor
    alphanumeric (simplification of the Unicode punctuation class). Line
    boundaries count as whitespace.
    """
    delims = []
    for k, ch in enumerate(line):
        if ch != '_':
            continue
        prev = line[k - 1] if k > 0 else ' '
        nxt = line[k + 1] if k + 1 < len(line) else ' '
        left_flank = (not nxt.isspace()) and (
            not _is_punct(nxt) or _is_punct(prev) or prev.isspace())
        right_flank = (not prev.isspace()) and (
            not _is_punct(prev) or _is_punct(nxt) or nxt.isspace())
        opener = left_flank and (not right_flank or _is_punct(prev))
        closer = right_flank and (not left_flank or _is_punct(nxt))
        if opener and closer:
            delims.append('both')
        elif opener:
            delims.append('opener')
        elif closer:
            delims.append('closer')
    return delims


def has_emphasis_pairing(line):
    """True if any `_` closer can pair with an earlier `_` opener (cmark-style
    delimiter stack). Such a pairing injects <em> and breaks $ detection."""
    stack = 0  # number of unmatched openers (incl. both)
    for kind in underscore_delims(line):
        if kind in ('opener', 'both'):
            # closer role first: a `both` may close an earlier opener
            if kind == 'both' and stack:
                return True
            stack += 1
        elif kind == 'closer':
            if stack:
                return True
            stack = 0
    return False


LINK_DEST = re.compile(r'\]\([^)\s]*\)')


def scrub(line):
    """Remove contexts where `_`/`$` are inert: code spans and link destinations."""
    line = re.sub(r'`[^`]*`', '', line)
    line = LINK_DEST.sub(']', line)
    return line


def is_indented_code(lines, idx):
    """Indented code block: tab or 4-space indent, and the previous line does
    not continue a paragraph (blank, heading, fence, or itself indented)."""
    line = lines[idx]
    if not (line.startswith('\t') or line.startswith('    ')):
        return False
    if idx == 0:
        return True
    prev = lines[idx - 1]
    if not prev.strip():
        return True
    if prev.startswith(('#', '```', '\t', '    ', '>')):
        return True
    return False


for path in sys.argv[1:]:
    text = io.open(path, encoding='utf-8').read()
    lines = text.split('\n')
    bad = 0
    state = 'text'  # text | codeblock | display
    for ln, line in enumerate(lines, 1):
        if state == 'codeblock':
            if line.startswith('```'):
                state = 'text'
            continue
        if state == 'display':
            if '$$' in line:
                state = 'text'
            continue
        if is_indented_code(lines, ln - 1):
            continue
        # R5: cross-span underscore emphasis on the whole line (code spans and
        # link destinations removed)
        scrubbed = scrub(line)
        if not scrubbed.strip().startswith('$$') and has_emphasis_pairing(scrubbed):
            print(f'{path} L{ln}: cross-span _ emphasis (opener+closer on one line)')
            bad += 1
        i = 0
        while i < len(line):
            if line.startswith('```', i):
                state = 'codeblock'
                break
            c = line[i]
            if c == '`':
                j = line.find('`', i + 1)
                if j == -1:
                    i += 1
                    continue
                i = j + 1
                continue
            if c == '$':
                prev = line[i - 1] if i > 0 else '\n'
                if i > 0 and not prev.isspace():
                    print(f'{path} L{ln}: R1 opening $ not preceded by whitespace: {line[max(0, i-10):i+14]!r}')
                    bad += 1
                if line.startswith('$$', i):
                    j = line.find('$$', i + 2)
                    if j == -1:
                        # multi-line display block: resume scanning after it
                        state = 'display'
                        span = line[i + 2:]
                        bad += 0
                    else:
                        span = line[i + 2:j]
                        i = j + 2
                        _check = True
                else:
                    j = line.find('$', i + 1)
                    if j == -1:
                        print(f'{path} L{ln}: unterminated $')
                        bad += 1
                        break
                    span = line[i + 1:j]
                    if not span or span[0].isspace():
                        print(f'{path} L{ln}: R8 inline math starts with whitespace: {span!r}')
                        bad += 1
                    if span and span[-1].isspace():
                        print(f'{path} L{ln}: R8 inline math ends with whitespace: {span!r}')
                        bad += 1
                    i = j + 1
                if '#' in span:
                    print(f'{path} L{ln}: R2 # in math: {span!r}')
                    bad += 1
                if '\\_' in span:
                    print(f'{path} L{ln}: R6 \\_ in math: {span!r}')
                    bad += 1
                if re.search(r'[\u4e00-\u9fff]', span):
                    print(f'{path} L{ln}: R7 CJK in math: {span!r}')
                    bad += 1
                if '\\|' in span:
                    print(f'{path} L{ln}: R3 \\| in inline math: {span!r}')
                    bad += 1
                continue
            i += 1
    print(f'{path}: issues = {bad}')
