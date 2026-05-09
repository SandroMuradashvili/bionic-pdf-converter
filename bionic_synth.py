"""
Bionic Reader - Synthetic Bold via PDF Text Rendering Mode
──────────────────────────────────────────────────────────
Instead of embedding a different font, we keep the EXACT same font (T1_0 / Sabon)
and use PDF text rendering mode 2 (fill+stroke) with a thin stroke width to
synthetically bold the bionic prefix characters.

  0 Tr = fill only (normal)
  2 Tr = fill + stroke (synthetic bold)

We split each word in the content stream, wrap the bionic prefix with:
  0.3 w  2 Tr  (bold prefix chars)Tj  0 Tr
and leave the rest at default rendering mode 0.

No font change. No reflow. Exact same glyphs, just stroked.
"""

import re, math, zlib, sys
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    DictionaryObject, DecodedStreamObject,
    NameObject, NumberObject
)


# ── Bionic algorithm ──────────────────────────────────────────────────────────
def bionic_n(word: str) -> int:
    n = len(word)
    if n <= 1:  return 1
    if n <= 3:  return 1
    if n <= 5:  return 2
    if n <= 7:  return 3
    if n <= 11: return math.ceil(n * 0.4)
    return math.ceil(n * 0.35)


# ── String encode/decode ──────────────────────────────────────────────────────
def decode_pdf_string(raw: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(raw):
        if raw[i:i+1] == b'\\':
            nxt = raw[i+1:i+2]
            if   nxt == b'n':  out.append(0x0a); i += 2
            elif nxt == b'r':  out.append(0x0d); i += 2
            elif nxt == b't':  out.append(0x09); i += 2
            elif nxt == b'b':  out.append(0x08); i += 2
            elif nxt == b'f':  out.append(0x0c); i += 2
            elif nxt == b'(':  out.append(0x28); i += 2
            elif nxt == b')':  out.append(0x29); i += 2
            elif nxt == b'\\': out.append(0x5c); i += 2
            elif raw[i+1:i+2] in b'01234567':
                j = i + 1
                oct_str = b''
                while j < len(raw) and raw[j:j+1] in b'01234567' and len(oct_str) < 3:
                    oct_str += raw[j:j+1]; j += 1
                out.append(int(oct_str, 8)); i = j
            else:
                out.append(raw[i+1]); i += 2
        else:
            out.append(raw[i]); i += 1
    return bytes(out)


def encode_pdf_string(raw: bytes) -> bytes:
    out = bytearray()
    for b in raw:
        if   b == 0x28: out += b'\\('
        elif b == 0x29: out += b'\\)'
        elif b == 0x5c: out += b'\\\\'
        else:           out.append(b)
    return bytes(out)


# ── Word tokenizer ────────────────────────────────────────────────────────────
def is_letter(b: int) -> bool:
    return (0x41 <= b <= 0x5a) or (0x61 <= b <= 0x7a)


def split_tokens(text: bytes):
    """Split into ('word', bytes) and ('other', bytes) tokens."""
    tokens = []
    i = 0
    while i < len(text):
        if is_letter(text[i]):
            j = i
            while j < len(text) and is_letter(text[j]):
                j += 1
            tokens.append(('word', text[i:j]))
            i = j
        else:
            j = i
            while j < len(text) and not is_letter(text[j]):
                j += 1
            tokens.append(('other', text[i:j]))
            i = j
    return tokens


# ── Bionic rewriter for a decoded string ─────────────────────────────────────
STROKE_WIDTH = b'0.25'   # thin enough not to cause spacing issues

def bionic_string_ops(text: bytes, in_bold: bool) -> tuple[bytes, bool]:
    """
    Given decoded text bytes and current bold state,
    return (new_pdf_operators, final_bold_state).
    """
    tokens = split_tokens(text)
    out = b''
    bold = in_bold

    for kind, chunk in tokens:
        if kind == 'other' or not chunk:
            # Non-word: always render normal
            if bold:
                out += b'0 Tr\n'
                bold = False
            out += b'(' + encode_pdf_string(chunk) + b')Tj\n'
        else:
            word_str = chunk.decode('latin-1', errors='replace')
            n = bionic_n(word_str)
            prefix = chunk[:n]
            rest   = chunk[n:]

            # Bold prefix
            if prefix:
                if not bold:
                    out += STROKE_WIDTH + b' w 2 Tr\n'
                    bold = True
                out += b'(' + encode_pdf_string(prefix) + b')Tj\n'

            # Normal rest
            if rest:
                if bold:
                    out += b'0 Tr\n'
                    bold = False
                out += b'(' + encode_pdf_string(rest) + b')Tj\n'

    return out, bold


# ── TJ array parser ───────────────────────────────────────────────────────────
def parse_TJ(arr: bytes):
    """Parse TJ array bytes into list of ('str', bytes) or ('kern', bytes)."""
    items = []
    i = 0
    while i < len(arr):
        c = arr[i:i+1]
        if c == b'(':
            depth = 0; j = i
            while j < len(arr):
                if arr[j:j+1] == b'\\': j += 2; continue
                if arr[j:j+1] == b'(': depth += 1
                elif arr[j:j+1] == b')':
                    depth -= 1
                    if depth == 0:
                        items.append(('str', arr[i+1:j]))
                        i = j + 1; break
                j += 1
            else: break
        elif c in b'0123456789.-+':
            j = i
            while j < len(arr) and arr[j:j+1] not in b'( \t\n\r':
                j += 1
            items.append(('kern', arr[i:j]))
            i = j
        else:
            i += 1
    return items


def bionic_TJ_ops(arr: bytes, in_bold: bool) -> tuple[bytes, bool]:
    """Rewrite a TJ array content applying bionic bold."""
    items = parse_TJ(arr)
    out = b''
    bold = in_bold

    for kind, val in items:
        if kind == 'kern':
            # emit kern as single-item TJ to preserve spacing
            if bold:
                out += b'0 Tr\n'
                bold = False
            out += b'[' + val + b'] TJ\n'
        else:
            text = decode_pdf_string(val)
            new_ops, bold = bionic_string_ops(text, bold)
            out += new_ops

    return out, bold


# ── Content stream rewriter ───────────────────────────────────────────────────
TARGET_FONT = 'T1_0'   # the body-text font resource name

def rewrite_stream(data: bytes) -> bytes:
    lines = data.split(b'\n')
    out = []
    in_BT = False
    current_font = None
    bold = False          # track whether we're currently in bold mode

    # Simple Tj pattern (no nested parens in this PDF)
    simple_tj = re.compile(rb'^\(([^)\\]*(?:\\.[^)\\]*)*)\)\s*Tj$')
    # TJ array pattern
    tj_arr    = re.compile(rb'^\[(.+)\]\s*TJ$', re.DOTALL)
    # Font switch
    font_tf   = re.compile(rb'^/(\S+)\s+[\d.]+\s+Tf$')

    for line in lines:
        s = line.strip()

        if s == b'BT':
            in_BT = True; bold = False
            out.append(line); continue

        if s == b'ET':
            # Ensure we reset bold before ET
            if bold:
                out.append(b'0 Tr')
                bold = False
            in_BT = False
            out.append(line); continue

        if not in_BT:
            out.append(line); continue

        # Track font switches (possibly embedded in longer lines too)
        m = font_tf.match(s)
        if m:
            current_font = m.group(1).decode()
            if bold:
                # reset bold on font switch
                out.append(b'0 Tr')
                bold = False
            out.append(line); continue

        # Also detect font in compound lines like "... /T1_0 1 Tf"
        tf_inline = re.search(rb'/(\S+)\s+[\d.]+\s+Tf', s)
        if tf_inline:
            current_font = tf_inline.group(1).decode()

        should_bionic = (current_font == TARGET_FONT)

        # ── Simple Tj ──
        m = simple_tj.match(s)
        if m:
            if should_bionic:
                text = decode_pdf_string(m.group(1))
                new_ops, bold = bionic_string_ops(text, bold)
                out.append(new_ops.rstrip(b'\n'))
            else:
                if bold: out.append(b'0 Tr'); bold = False
                out.append(line)
            continue

        # ── TJ array ──
        m = tj_arr.match(s)
        if m:
            if should_bionic:
                new_ops, bold = bionic_TJ_ops(m.group(1), bold)
                out.append(new_ops.rstrip(b'\n'))
            else:
                if bold: out.append(b'0 Tr'); bold = False
                out.append(line)
            continue

        out.append(line)

    return b'\n'.join(out)


# ── Main ──────────────────────────────────────────────────────────────────────
def convert(input_path: str, output_path: str):
    print(f"Reading: {input_path}")
    reader = PdfReader(input_path)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    total = len(writer.pages)
    print(f"Pages: {total}")

    modified = 0
    for i in range(total):
        if i % 20 == 0:
            print(f"  Page {i+1}/{total}...")

        page = writer.pages[i]
        res = page.get('/Resources')
        if not res or '/Font' not in res:
            continue
        if '/T1_0' not in res['/Font']:
            continue

        contents = page.get('/Contents')
        if not contents:
            continue

        try:
            content_obj = contents.get_object()
            raw = content_obj.get_data()
        except Exception:
            continue

        if b'T1_0' not in raw:
            continue

        new_raw = rewrite_stream(raw)

        compressed = zlib.compress(new_raw)
        content_obj[NameObject('/Filter')] = NameObject('/FlateDecode')
        content_obj[NameObject('/Length')] = NumberObject(len(compressed))
        content_obj._data = compressed
        modified += 1

    print(f"Modified {modified} pages.")
    print(f"Writing: {output_path}")
    with open(output_path, 'wb') as f:
        writer.write(f)
    print("Done!")


if __name__ == '__main__':
    inp  = sys.argv[1] if len(sys.argv) > 1 else 'orwell1984.pdf'
    outp = sys.argv[2] if len(sys.argv) > 2 else 'orwell1984_bionic.pdf'
    convert(inp, outp)