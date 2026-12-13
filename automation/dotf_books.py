#!/usr/bin/env python3
"""Defiance of the Fall books: EPUB -> one Markdown file per chapter, plus search.

Usage:
  python3 automation/dotf_books.py build                 # convert reference/books/Book-N/*.epub -> Book-N/chapters/
  python3 automation/dotf_books.py add <file.epub> [--book N] [--force] [--dry-run]
                                                         # new Book-N folder from an EPUB (used by /ingest);
                                                         # exit 2 = book number unknown, 3 = Book-N exists, 4 = no chapters
  python3 automation/dotf_books.py find "<phrase>" [--book N] [--limit N]   # case-insensitive, prints anchors
  python3 automation/dotf_books.py info

The rules for using the books (rank, facts versus events, citing) are in .agents/reference/dotf-books.md.
The generated chapter files are read-only: the canon guard denies edits under reference/.
"""
import zipfile, sys, re, os, posixpath, html
from html.parser import HTMLParser

BLOCK_P = {'p', 'li', 'h1', 'h2', 'h3', 'h4'}
# <head> holds the page <title> (a repeat of the chapter heading); none of these carry chapter text.
NON_TEXT = {'head', 'title', 'style', 'script'}
# Div class names (Calibre may append a digit: "heading1") whose contents are skipped.
HIDE_CLASSES = ('heading', 'ornamental-break', 'title-block', 'title-subtitle-block')

class Conv(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []          # list of (kind, text)
        self.buf = []
        self.stack = []        # class stack for divs
        self.quote = 0         # depth inside alignment-block
        self.skip = 0          # depth inside hidden / heading blocks
        self.inline = []
    def flush(self, kind='p'):
        t = ''.join(self.buf)
        t = re.sub(r'[ \t\r\n]+', ' ', t).strip()
        t = re.sub(r'\*\*\s*\*\*', '', t).replace('** **', ' ')
        self.buf = []
        if t:
            self.out.append(('quote' if self.quote else kind, t))
    def handle_starttag(self, tag, attrs):
        a = dict(attrs); cls = a.get('class', '') or ''
        if tag in NON_TEXT:
            self.skip += 1
            return
        if tag == 'div':
            # Compare class *names*, not substrings: Book 8 wraps each chapter in "element-with-heading".
            hide = any(t.startswith(HIDE_CLASSES) for t in cls.split())
            q = cls.startswith('alignment-block') and 'content' not in cls
            self.stack.append((hide, q))
            if hide: self.skip += 1
            if q: self.quote += 1
            return
        if self.skip: return
        if tag in BLOCK_P:
            self.flush()
            if cls.startswith('implicit-break') or cls == 'ornamental-break-as-text':
                self.out.append(('break', ''))
        elif tag == 'br':
            self.buf.append('\n')
        elif tag in ('b', 'strong') or (tag == 'span' and 'bold' in cls):
            self.buf.append('**'); self.inline.append('**')
        elif tag in ('i', 'em'):
            self.buf.append('*'); self.inline.append('*')
        elif tag in ('b','strong','i','em'):
            pass
        elif tag == 'img':
            pass
    def handle_endtag(self, tag):
        if tag in NON_TEXT:
            self.skip = max(0, self.skip - 1)
            return
        if tag == 'div':
            if self.stack:
                hide, q = self.stack.pop()
                if not self.skip: self.flush()
                if hide: self.skip -= 1
                if q: self.flush(); self.quote -= 1; self.out.append(('endquote', ''))
            return
        if self.skip: return
        if tag in BLOCK_P:
            self.flush()
        elif tag in ('b', 'strong', 'i', 'em'):
            if self.inline: self.buf.append(self.inline.pop())
    def handle_data(self, d):
        if not self.skip: self.buf.append(d)

def render(blocks):
    lines, prev = [], None
    for kind, t in blocks:
        if kind == 'endquote':
            if prev == 'quote': lines.append('')
            prev = kind; continue
        if kind == 'break':
            if lines and lines[-1] != '* * *':
                lines += ['* * *', '']
            prev = kind; continue
        if kind == 'quote':
            if prev != 'quote' and lines and lines[-1] != '': lines.append('')
            if prev == 'quote': lines.append('>')
            lines.append('> ' + t)
        else:
            if prev == 'quote': lines.append('')
            lines += [t, '']
        prev = kind
    txt = '\n'.join(lines).strip() + '\n'
    return re.sub(r'\n{3,}', '\n\n', txt)

def slug(s):
    s = re.sub(r'[^\w\s-]', '', s.lower())
    return re.sub(r'[\s_]+', '-', s).strip('-')[:60]

def toc(z, opf, base):
    """Table of contents as [(label, spine path)]: the EPUB 2 NCX, else the EPUB 3 nav document."""
    ncxs = [n for n in z.namelist() if n.endswith('.ncx')]
    if ncxs:
        ncx = z.read(ncxs[0]).decode('utf8', 'replace')
        pts = re.findall(r'<text>(.*?)</text>\s*</navLabel>\s*<content src="([^"#]+)', ncx, re.S)
        d = posixpath.dirname(ncxs[0])
    else:
        nav = re.search(r'<item\b[^>]*properties="[^"]*\bnav\b[^"]*"[^>]*>', opf)
        h = nav and re.search(r'\bhref="([^"]+)"', nav.group(0))
        if not h: raise SystemExit('EPUB has no table of contents (no NCX or nav document).')
        navp = posixpath.normpath(posixpath.join(base, h.group(1)))
        doc = z.read(navp).decode('utf8', 'replace')
        toc_nav = re.search(r'<nav\b[^>]*toc[^>]*>(.*?)</nav>', doc, re.S)
        doc = toc_nav.group(1) if toc_nav else doc
        pts = [(re.sub(r'<[^>]+>', '', l), s) for s, l in re.findall(r'<a\b[^>]*href="([^"#]+)[^"]*"[^>]*>(.*?)</a>', doc, re.S)]
        d = posixpath.dirname(navp)
    return [(re.sub(r'\s+', ' ', html.unescape(l)).strip(), posixpath.normpath(posixpath.join(d, s))) for l, s in pts]

# "12. Title" (Books 1-4), and the common "Chapter 12: Title" / "Chapter 12 - Title" / "Chapter 12" forms.
CHAPTER_LABEL = re.compile(r'^(?:(\d+)\.\s*(.*)|Chapter\s+(\d+)\s*(?:[:.\-–—]\s*(.*))?)$', re.I)

def main(epub, outdir, book):
    z = zipfile.ZipFile(epub)
    opf_name = [n for n in z.namelist() if n.endswith('.opf')][0]
    base = posixpath.dirname(opf_name)
    opf = z.read(opf_name).decode('utf8')
    man = {}
    for item in re.findall(r'<item\b[^>]*>', opf):
        i = re.search(r'\bid="([^"]+)"', item); h = re.search(r'\bhref="([^"]+)"', item)
        if i and h: man[i.group(1)] = posixpath.normpath(posixpath.join(base, h.group(1)))
    spine = [man[i] for i in re.findall(r'<itemref[^>]*idref="([^"]+)"', opf)]
    pts = toc(z, opf, base)
    starts = [(spine.index(s), l) for l, s in pts if s in spine]
    starts.sort()
    os.makedirs(outdir, exist_ok=True)
    index = []; n = 0
    for k, (si, label) in enumerate(starts):
        m = CHAPTER_LABEL.match(label)
        prologue = label.lower().startswith('prologue')
        epilogue = label.lower().startswith('epilogue')
        if not (m or prologue or epilogue): continue
        end = starts[k+1][0] if k+1 < len(starts) else len(spine)
        c = Conv()
        for f in spine[si:end]:
            c.feed(z.read(f).decode('utf8', 'replace'))
        c.flush()
        body = render(c.out)
        if m:
            num = int(m.group(1) or m.group(3)); title = (m.group(2) if m.group(1) else m.group(4)) or ''
            fname = f'ch-{num:03d}' + (f'-{slug(title)}' if slug(title) else '') + '.md'
            heading = f'Chapter {num}: {title}' if title else f'Chapter {num}'
        else:
            num = 0 if prologue else 999
            title = re.sub(r'^(Prologue|Epilogue)\W*', '', label).strip()
            fname = ('ch-000-prologue' if prologue else 'ch-999-epilogue') + (f'-{slug(title)}' if title else '') + '.md'
            heading = label.replace('\ufffd', '-')
        words = len(re.findall(r"[\w']+", body))
        fm = f'---\nbook: {book}\nchapter: {num}\ntitle: "{title}"\nsource: Defiance of the Fall, Book {book} (EPUB)\nwords: {words}\n---\n\n'
        with open(os.path.join(outdir, fname), 'w', encoding='utf8', newline='\n') as fh:
            fh.write(fm + f'# {heading}\n\n' + body)
        index.append((num, title, fname, words)); n += 1
    with open(os.path.join(outdir, 'INDEX.md'), 'w', encoding='utf8', newline='\n') as fh:
        fh.write(f'# Defiance of the Fall, Book {book}: chapter index\n\n| # | Title | File | Words |\n| --- | --- | --- | --- |\n')
        for num, title, fname, w in index:
            fh.write(f'| {num} | {title} | [{fname}]({fname}) | {w} |\n')
    print(f'Book {book}: {n} chapters, {sum(i[3] for i in index)} words')
    return n

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'reference', 'books')

def books():
    for d in sorted(os.listdir(ROOT)):
        m = re.match(r'Book-(\d+)$', d)
        if m: yield int(m.group(1)), os.path.join(ROOT, d)

def cmd_build(args):
    for n, d in books():
        eps = [f for f in os.listdir(d) if f.endswith('.epub')]
        if not eps: print(f'Book {n}: no .epub, skipped'); continue
        main(os.path.join(d, eps[0]), os.path.join(d, 'chapters'), str(n))

def detect_book(epub):
    """Book number from the file name ("(Book 5)", "Book-5", "Book 5"), then calibre:series_index, then a
    leading number in the EPUB title ("05. Defiance Of The Fall"). None if nothing says."""
    m = re.search(r'\bBook[\s_-]*(\d+)\b', os.path.basename(epub), re.I)
    if m: return int(m.group(1))
    z = zipfile.ZipFile(epub)
    opf = z.read([n for n in z.namelist() if n.endswith('.opf')][0]).decode('utf8', 'replace')
    m = (re.search(r'name="calibre:series_index"\s+content="(\d+)(?:\.0+)?"', opf)
         or re.search(r'content="(\d+)(?:\.0+)?"\s+name="calibre:series_index"', opf)
         or re.search(r'property="group-position"[^>]*>\s*(\d+)\s*<', opf)
         or re.search(r'<dc:title[^>]*>\s*(\d+)\s*[.:\-]', opf)
         or re.search(r'<dc:title[^>]*>[^<]*\bBook\s+(\d+)\b', opf, re.I))
    return int(m.group(1)) if m else None

def cmd_add(args):
    """Add one EPUB as reference/books/Book-N/: convert it to chapters/ (plus INDEX.md), then move the EPUB in."""
    import shutil, tempfile
    epub = args.epub
    if not (os.path.isfile(epub) and epub.lower().endswith('.epub')):
        print(f'Not an .epub file: {epub}'); return 1
    n = args.book or detect_book(epub)
    if not n:
        print('Could not tell which book this is (no number in the file name or EPUB metadata). Re-run with --book N.')
        return 2
    dest = os.path.join(ROOT, f'Book-{n}')
    if os.path.isdir(os.path.join(dest, 'chapters')) and not args.force:
        print(f'reference/books/Book-{n}/chapters already exists. Re-run with --force to replace it.')
        return 3
    if args.dry_run:
        print(f'Would add {os.path.basename(epub)} as reference/books/Book-{n}/')
        return 0
    tmp = tempfile.mkdtemp(prefix=f'book-{n}-', dir=ROOT)
    try:
        count = main(epub, os.path.join(tmp, 'chapters'), str(n))
        if not count:
            print('No chapters found: the table of contents has no "N. Title", "Chapter N" or Prologue/Epilogue '
                  'entries. Nothing was added.')
            return 4
        os.makedirs(dest, exist_ok=True)
        if os.path.isdir(os.path.join(dest, 'chapters')):
            shutil.rmtree(os.path.join(dest, 'chapters'))
        os.replace(os.path.join(tmp, 'chapters'), os.path.join(dest, 'chapters'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for old in [f for f in os.listdir(dest) if f.lower().endswith('.epub')]:
        if old != os.path.basename(epub): os.remove(os.path.join(dest, old))
    shutil.move(epub, os.path.join(dest, os.path.basename(epub)))
    print(f'Added reference/books/Book-{n}/ ({count} chapter files; EPUB moved there)')
    return 0

def cmd_find(args):
    pat = re.compile(re.escape(args.phrase), re.I); hits = 0
    for n, d in books():
        if args.book and n != args.book: continue
        cd = os.path.join(d, 'chapters')
        if not os.path.isdir(cd): continue
        for f in sorted(os.listdir(cd)):
            if not f.startswith('ch-'): continue
            p = os.path.join(cd, f)
            with open(p, encoding='utf8') as fh: lines = fh.read().split('\n')
            heading = next((l[2:] for l in lines if l.startswith('# ')), f)
            for i, line in enumerate(lines, 1):
                if pat.search(line) and not line.startswith(('title:', '# ')):
                    m = pat.search(line); a = max(0, m.start() - 90)
                    print(f'reference/books/Book-{n}/chapters/{f}:{i}\n  anchor: dotf-book-{n} > {heading}\n  ...{line[a:m.end()+90]}...')
                    hits += 1
                    if hits >= args.limit: print(f'(limit {args.limit} reached; use --limit)'); return
    print(f'{hits} hit(s)' if hits else f"No match for '{args.phrase}'.")

def cmd_info(args):
    for n, d in books():
        cd = os.path.join(d, 'chapters')
        k = len([f for f in os.listdir(cd) if f.startswith('ch-')]) if os.path.isdir(cd) else 0
        print(f'Book {n}: {k} chapter files in {os.path.relpath(cd)}')

if __name__ == '__main__':
    import argparse
    try: sys.stdout.reconfigure(encoding='utf-8')
    except Exception: pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('build').set_defaults(fn=cmd_build)
    f = sub.add_parser('find'); f.add_argument('phrase'); f.add_argument('--book', type=int); f.add_argument('--limit', type=int, default=40); f.set_defaults(fn=cmd_find)
    sub.add_parser('info').set_defaults(fn=cmd_info)
    p = sub.add_parser('add'); p.add_argument('epub'); p.add_argument('--book', type=int)
    p.add_argument('--force', action='store_true'); p.add_argument('--dry-run', action='store_true'); p.set_defaults(fn=cmd_add)
    a = ap.parse_args(); sys.exit(a.fn(a) or 0)
