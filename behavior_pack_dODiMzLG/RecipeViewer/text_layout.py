# -*- coding: utf-8 -*-
"""Conservative glyph-width wrapping for the existing 0.7-scale native labels."""
try:
    UNICODE = unicode
except NameError:
    UNICODE = str


def line_width(value):
    return sum(10 if ord(c) > 127 else 7 for c in value) * .7


def wrap_lines(value, width):
    if not 10 <= width <= 1024:
        raise ValueError('invalid explanatory text width')
    if not isinstance(value, UNICODE):
        value = value.decode('utf-8')
    lines = []
    for paragraph in value.split(u'\n'):
        current = u''; used = 0.0
        for char in paragraph:
            advance = (10 if ord(char) > 127 else 7) * .7
            if current and used + advance > width:
                lines.append(current); current = u''; used = 0.0
            current += char; used += advance
        lines.append(current)
    return lines
