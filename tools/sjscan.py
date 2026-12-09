"""List Shift-JIS text runs in a file: OFFSET<TAB>text. Usage: sjscan.py FILE [minchars]"""
import re, sys
data = open(sys.argv[1], 'rb').read()
mn = int(sys.argv[2]) if len(sys.argv) > 2 else 3
pat = re.compile(rb'(?:[\x81-\x84\x88-\x9f\xe0-\xea][\x40-\x7e\x80-\xfc]|[\x20-\x7e]){%d,}' % mn)
for m in pat.finditer(data):
    s = m.group()
    if not re.search(rb'[\x81-\x84\x88-\x9f\xe0-\xea]', s):
        continue
    try:
        t = s.decode('cp932')
    except UnicodeDecodeError:
        continue
    jp = sum(1 for c in t if ord(c) > 0x3000)
    if jp >= mn:
        print('%08X\t%s' % (m.start(), t))
