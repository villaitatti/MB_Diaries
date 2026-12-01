"""
Per-diary manual-intervention steps applied to the source .docx BEFORE parsing.

Each step edits the docx in place and is idempotent, so it is safe to run after
every `-gdoc` download (which replaces the local docx with the Drive copy).
Register a diary's steps in PREPROCESS below.
"""
import json
import os
import re
import sys

from docx import Document
from docx.oxml.ns import qn

from .fix_transcription_issues import _split_run_around

_WEEKDAY = r'(?:Mon|Tues?|Wed(?:nes)?|Thu(?:rs)?|Fri|Sat(?:ur)?|Sun)[a-z]*'
_MONTH = r'(?:Christmas|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)'
# A date header is a short standalone paragraph that opens with a weekday and
# names a month. shortcut: matches English weekday-first headers only, extend if
# another diary writes dates differently.
_HEADER = re.compile(rf'^\s*{_WEEKDAY}\b.*\b{_MONTH}', re.IGNORECASE)
# Place-first headers ("I Tatti, Wednesday, Mar. 18. 1903."): a year is required so
# ordinary sentences that mention a weekday after a comma are not caught.
_PLACE_HEADER = re.compile(rf'^\s*[A-Z].{{0,60}}?,\s*{_WEEKDAY}\b.*\b{_MONTH}.*\b(?:1[89]\d\d|0\d)\b', re.IGNORECASE)
_MAX_HEADER_LEN = 80
# A header may share its paragraph with a leading page marker ("[0102] Tuesday ...")
# and a stray "x"; only the part after them is underlined.
_PREFIX = re.compile(r'^\s*\[p?\d+\]\s*(?:x\s+)?')


def underline_dates(docx_path):
  """Underline every date-header paragraph (the transcribers did not). Returns the list of paragraphs changed."""
  doc = Document(docx_path)
  changed = []
  for p in doc.paragraphs:
    prefix = _PREFIX.match(p.text)
    start = prefix.end() if prefix else 0
    text = p.text[start:].strip()
    runs = [r for r in p.runs if r.text]
    if not (text and len(text) <= _MAX_HEADER_LEN and (_HEADER.match(text) or _PLACE_HEADER.match(text)) and runs):
      continue
    if prefix:
      # shortcut: the header must sit inside one run; otherwise skipped, fix by hand
      run = next((r for r in runs if text in r.text), None)
      if run is None or run.underline:
        continue
      _split_run_around(run, text).underline = True
    elif all(r.underline for r in runs if r.text.strip()):
      continue
    else:
      for r in runs:
        r.underline = True
    changed.append(text)
  if changed:
    doc.save(docx_path)
    diary = os.path.splitext(os.path.basename(docx_path))[0]
    log = os.path.join(os.path.dirname(docx_path), f'transcription_fixes_changelog_{diary}_underline_dates.json')
    entries = json.load(open(log, encoding='utf-8')) if os.path.exists(log) else []
    entries += [{'status': 'APPLIED', 'underline': t} for t in changed]
    with open(log, 'w', encoding='utf-8') as f:
      json.dump(entries, f, indent=2, ensure_ascii=False)
  return changed


def unwrap_hyperlinks(docx_path):
  """Unwrap Google Docs heading-anchor hyperlinks so their text (often a single space) is not
  dropped by python-docx `paragraph.runs`. Digit-only hyperlinks are footnote numbers and are kept
  hidden on purpose. Returns the list of unwrapped texts."""
  doc = Document(docx_path)
  changed = []
  for p in doc.paragraphs:
    for link in list(p._p.iterchildren(qn('w:hyperlink'))):
      text = ''.join(t.text or '' for t in link.iter(qn('w:t')))
      if not text or text.strip().isdigit():
        continue
      for child in list(link):
        link.addprevious(child)
      p._p.remove(link)
      changed.append(text)
  if changed:
    doc.save(docx_path)
  return changed


PREPROCESS = {
    '1891-93': [underline_dates],
    '1894-95': [underline_dates],
    '1895-96': [underline_dates],
    '1896-98': [underline_dates],
    '1898-99': [underline_dates],
    '1899-02': [underline_dates],
    '1902-03': [unwrap_hyperlinks, underline_dates],
    '1903-04': [underline_dates],
}


def run(diary, docx_path):
  for step in PREPROCESS.get(diary, []):
    changed = step(docx_path)
    print(f'preprocess {step.__name__}: {len(changed)} change(s)')


if __name__ == '__main__':
  run(sys.argv[1], sys.argv[2])
