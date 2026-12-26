#!/usr/bin/env python3
"""Post-process pandoc's docx into an IEEE two-column conference layout.

Front matter (title, author, affiliation, abstract, index terms) stays in a
single-column section; the body runs in two columns. Also centres display
equations, styles the table captions, and shrinks table text.
"""
import re, sys

DOC = "out/word/document.xml"
STY = "out/word/styles.xml"

d = open(DOC, encoding="utf-8").read()

# ------------------------------------------------------------ page geometry --
# US Letter, IEEE margins: top 0.75in, bottom 1in, left/right 0.625in
PGSZ = '<w:pgSz w:w="12240" w:h="15840"/>'
PGMAR = ('<w:pgMar w:top="1080" w:right="900" w:bottom="1440" w:left="900" '
         'w:header="720" w:footer="720" w:gutter="0"/>')

# CT_SectPr order: type, pgSz, pgMar, ..., cols
SECT_ONE = ('<w:sectPr><w:type w:val="continuous"/>' + PGSZ + PGMAR +
            '<w:cols w:space="360"/></w:sectPr>')
SECT_TWO = ('<w:sectPr><w:type w:val="continuous"/>' + PGSZ + PGMAR +
            '<w:cols w:num="2" w:space="360" w:equalWidth="1"/></w:sectPr>')

# ------------------------------------------------------- split into paragraphs
paras = re.findall(r"<w:p\b.*?</w:p>|<w:p\b[^>]*/>|<w:tbl>.*?</w:tbl>", d, re.S)
if not paras:
    sys.exit("no paragraphs found")


def text_of(p):
    return "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S))


# CT_PPr enforces child order; a jc before an ind makes the file invalid.
PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr",
             "widowControl", "numPr", "suppressLineNumbers", "pBdr", "shd",
             "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
             "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN",
             "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind",
             "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
             "textDirection", "textAlignment", "textboxTightWrap",
             "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]
RANK = {n: i for i, n in enumerate(PPR_ORDER)}


def _split(xml):
    """Split a pPr body into (tagname, xml) pairs, keeping later duplicates."""
    parts, i = [], 0
    while i < len(xml):
        m = re.compile(r"<w:(\w+)").search(xml, i)
        if not m:
            break
        tag = m.group(1)
        if xml.startswith("<w:%s" % tag, m.start()):
            close = "</w:%s>" % tag
            j = xml.find(close, m.start())
            selfclose = re.compile(r"<w:%s\b[^>]*?/>" % tag).match(xml, m.start())
            if selfclose:
                parts.append((tag, selfclose.group(0)))
                i = selfclose.end()
                continue
            if j == -1:
                break
            parts.append((tag, xml[m.start():j + len(close)]))
            i = j + len(close)
        else:
            i = m.end()
    return parts


def set_pPr(p, extra, replace_style=None):
    """Merge XML into a paragraph's pPr, re-emitting children in schema order."""
    m = re.search(r"<w:pPr>(.*?)</w:pPr>", p, re.S)
    existing = m.group(1) if m else ""
    merged = {}
    for tag, xml in _split(existing) + _split(extra):
        merged[tag] = xml            # later definition wins
    if replace_style:
        merged["pStyle"] = '<w:pStyle w:val="%s"/>' % replace_style
    ordered = "".join(
        xml for _, xml in sorted(merged.items(),
                                 key=lambda kv: RANK.get(kv[0], 99))
    )
    new = "<w:pPr>" + ordered + "</w:pPr>"
    if m:
        return p[:m.start()] + new + p[m.end():]
    m = re.search(r"(<w:p\b[^>]*>)", p)
    return p[:m.end(1)] + new + p[m.end(1):]


CENTER = '<w:ind w:firstLine="0" w:left="0"/><w:jc w:val="center"/>'

# ------------------------------------------- locate the front-matter boundary
idx_abstract = idx_index = None
for i, p in enumerate(paras):
    t = text_of(p)
    if idx_abstract is None and t.lstrip().startswith("Abstract"):
        idx_abstract = i
    if t.lstrip().startswith("Index Terms"):
        idx_index = i
        break
if idx_index is None:
    sys.exit("could not find the Index Terms paragraph")

out = []
for i, p in enumerate(paras):
    t = text_of(p).strip()

    # title block: everything between the Author paragraph and the Abstract
    if idx_abstract and 0 < i < idx_abstract and 'w:val="Title"' not in p:
        p = set_pPr(p, CENTER)

    # abstract + index terms: 9 pt, justified, no indent
    if idx_abstract is not None and i in (idx_abstract, idx_index):
        p = set_pPr(p, '<w:ind w:firstLine="0"/><w:jc w:val="both"/>')
        p = re.sub(r"<w:rPr>", '<w:rPr><w:sz w:val="18"/><w:szCs w:val="18"/>', p)
        p = re.sub(r"<w:r><w:t", '<w:r><w:rPr><w:sz w:val="18"/>'
                                '<w:szCs w:val="18"/></w:rPr><w:t', p)

    # the section break that ends the single-column front matter
    if i == idx_index:
        p = set_pPr(p, SECT_ONE)

    # display equations: centre them, kill the first-line indent
    if "oMathPara" in p or ("m:oMath" in p and "<w:t" not in p):
        p = set_pPr(p, CENTER)

    # table captions
    if re.match(r"^Table\s+[IVX]+\.", t):
        p = set_pPr(p, CENTER, replace_style="TableCaption")

    out.append(p)

body = "".join(out)

# Pandoc emits <w:numPr> before <w:pStyle>, and CT_PPr requires the reverse;
# normalise every paragraph's pPr through the schema order above.
body = re.sub(r"<w:p\b.*?</w:p>", lambda m: set_pPr(m.group(0), ""), body,
              flags=re.S)

# ------------------------------------------------------------------ tables --
# Pandoc emits equal-width columns at 100 % table width. Percentage widths
# break in Google Docs, so restate everything in DXA against the real column
# width: (12240 - 900 - 900 - 360) / 2 = 5040.
COLW = 5040
SPEC_W = {
    5: [1150, 780, 520, 700, 1890],   # Traffic | Slice | SST | 5QI | Requirement
    3: [1300, 700, 3040],             # Component | Lines | Function
}
CENTRED_COLS = {5: {1, 2, 3}, 3: {1}}


def fix_table(t):
    grid = re.search(r"<w:tblGrid>.*?</w:tblGrid>", t, re.S)
    ncol = len(re.findall(r"<w:gridCol", grid.group(0)))
    widths = SPEC_W.get(ncol) or [COLW // ncol] * ncol
    widths[-1] += COLW - sum(widths)

    t = t.replace(grid.group(0),
                  "<w:tblGrid>" +
                  "".join('<w:gridCol w:w="%d"/>' % w for w in widths) +
                  "</w:tblGrid>")
    t = re.sub(r'<w:tblW[^>]*/>', '<w:tblW w:type="dxa" w:w="%d"/>' % COLW, t)
    # Without a fixed layout the renderer re-derives its own column widths and
    # the header cells wrap a character at a time.
    if "<w:tblLayout" not in t:
        t = t.replace("<w:tblLook", '<w:tblLayout w:type="fixed"/><w:tblLook', 1)

    rows = re.findall(r"<w:tr\b.*?</w:tr>", t, re.S)
    for ri, row in enumerate(rows):
        cells = re.findall(r"<w:tc>.*?</w:tc>", row, re.S)
        new_row = row
        for ci, cell in enumerate(cells):
            if ci >= len(widths):
                break
            nc = re.sub(r'<w:tcW[^>]*/>',
                        '<w:tcW w:type="dxa" w:w="%d"/>' % widths[ci], cell)
            if "<w:tcW" not in nc:
                w = '<w:tcW w:type="dxa" w:w="%d"/>' % widths[ci]
                if re.search(r"<w:tcPr\s*/>", nc):        # pandoc emits it empty
                    nc = re.sub(r"<w:tcPr\s*/>", "<w:tcPr>" + w + "</w:tcPr>",
                                nc, count=1)
                elif "<w:tcPr>" in nc:
                    nc = nc.replace("<w:tcPr>", "<w:tcPr>" + w, 1)
                else:
                    nc = nc.replace("<w:tc>", "<w:tc><w:tcPr>" + w + "</w:tcPr>", 1)
            # Cell paragraphs inherit BodyText's first-line indent and
            # justification, which looks wrong at this column width.
            jc = "center" if (ri == 0 or ci in CENTRED_COLS.get(ncol, set())) \
                 else "left"
            extra = ('<w:ind w:firstLine="0" w:left="0"/>'
                     '<w:jc w:val="%s"/>' % jc)
            nc = re.sub(r"<w:p\b.*?</w:p>",
                        lambda pm: set_pPr(pm.group(0), extra), nc, flags=re.S)
            if ri == 0:   # header row in small caps, per IEEE table style
                nc = re.sub(r"<w:r><w:t",
                            "<w:r><w:rPr><w:smallCaps/></w:rPr><w:t", nc)
            # The paragraph style inside a cell outranks the table style, so
            # the 8 pt table size has to be stamped on the runs themselves.
            nc = re.sub(r"</w:rPr>",
                        '<w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr>', nc)
            nc = re.sub(r"<w:r><w:t",
                        '<w:r><w:rPr><w:sz w:val="16"/>'
                        '<w:szCs w:val="16"/></w:rPr><w:t', nc)
            new_row = new_row.replace(cell, nc, 1)
        t = t.replace(row, new_row, 1)
    return t


body = re.sub(r"<w:tbl>.*?</w:tbl>", lambda m: fix_table(m.group(0)), body,
              flags=re.S)

# CT_TblPr order puts w:jc before w:tblLook; pandoc emits it after.
def _tblpr(m):
    inner = m.group(1)
    jc = re.search(r'<w:jc w:val="[^"]*"\s*/>', inner)
    if not jc:
        return m.group(0)
    inner = inner.replace(jc.group(0), "")
    inner = re.sub(r'(<w:tblW[^>]*/>)', r"\1" + jc.group(0), inner, count=1)
    return "<w:tblPr>" + inner + "</w:tblPr>"


body = re.sub(r"<w:tblPr>(.*?)</w:tblPr>", _tblpr, body, flags=re.S)

# CT_DPr order is begChr, sepChr, endChr, grow; pandoc emits endChr second.
body = re.sub(
    r'(<m:begChr[^>]*/>)(<m:endChr[^>]*/>)(<m:sepChr[^>]*/>)',
    r"\1\3\2", body)

# reassemble: keep everything before the first paragraph and after the last
head = d[:d.index(paras[0])]
tail = d[d.rindex(paras[-1]) + len(paras[-1]):]
tail = re.sub(r"<w:sectPr\s*/>", "", tail)
tail = tail.replace("</w:body>", SECT_TWO + "</w:body>")
d = head + body + tail

open(DOC, "w", encoding="utf-8").write(d)

# --------------------------------------------------------------- table style --
s = open(STY, encoding="utf-8").read()
TBL = (
    '<w:style w:type="table" w:styleId="Table"><w:name w:val="Table"/>'
    # CT_Style order: name, pPr, rPr, tblPr
    '<w:pPr><w:spacing w:before="0" w:after="0"/><w:ind w:firstLine="0"/>'
    '<w:jc w:val="left"/></w:pPr>'
    '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman"/>'
    '<w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr>'
    '<w:tblPr><w:tblBorders>'
    '<w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
    '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
    '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
    '</w:tblBorders>'
    '<w:tblCellMar><w:top w:w="30" w:type="dxa"/><w:left w:w="60" w:type="dxa"/>'
    '<w:bottom w:w="30" w:type="dxa"/><w:right w:w="60" w:type="dxa"/>'
    '</w:tblCellMar></w:tblPr></w:style>'
)
if re.search(r'<w:style w:type="table"[^>]*w:styleId="Table">.*?</w:style>', s, re.S):
    s = re.sub(r'<w:style w:type="table"[^>]*w:styleId="Table">.*?</w:style>',
               TBL, s, flags=re.S)
else:
    s = s.replace("</w:styles>", TBL + "</w:styles>")
open(STY, "w", encoding="utf-8").write(s)

# pandoc emits several settings elements out of schema order; replace the part
# with a minimal, correctly ordered document.
SET = "out/word/settings.xml"
st = open(SET, encoding="utf-8").read()
head = re.match(r'.*?<w:settings[^>]*>', st, re.S).group(0)
foot = "".join(re.findall(r"<w:footnotePr>.*?</w:footnotePr>", st, re.S))
open(SET, "w", encoding="utf-8").write(
    head + '<w:defaultTabStop w:val="720"/>'
         + '<w:characterSpacingControl w:val="doNotCompress"/>'
         + foot + "<w:rsids/></w:settings>")

print("front matter ends at paragraph", idx_index)
print("paragraphs:", len(paras))

# pandoc writes w:nsid values shorter than the eight hex digits the schema
# requires; pad them rather than dropping the numbering definitions.
NUM = "out/word/numbering.xml"
try:
    nb = open(NUM, encoding="utf-8").read()
    nb2 = re.sub(r'<w:nsid w:val="([0-9A-Fa-f]{1,8})"\s*/>',
                 lambda m: '<w:nsid w:val="%s"/>' % m.group(1).rjust(8, "0"), nb)
    if nb2 != nb:
        open(NUM, "w", encoding="utf-8").write(nb2)
        print("padded nsid values")
except FileNotFoundError:
    pass

# CT_RPR (math run properties) wants m:sty ahead of m:nor.
DOC2 = open(DOC, encoding="utf-8").read()
DOC2 = DOC2.replace("<m:nor /><m:sty", "<m:sty").replace(
    '<m:sty m:val="p" /></m:rPr>', '<m:sty m:val="p" /><m:nor /></m:rPr>', 0)
DOC2 = re.sub(r'<m:rPr><m:nor\s*/>(<m:sty[^>]*/>)</m:rPr>',
              r"<m:rPr>\1<m:nor/></m:rPr>", DOC2)
# CT_MCPr wants m:count before m:mcJc; pandoc emits them the other way round.
DOC2 = re.sub(r'(<m:mcJc[^>]*/>)\s*(<m:count[^>]*/>)', r"\2\1", DOC2)
open(DOC, "w", encoding="utf-8").write(DOC2)

# CT_TcPr wants tcBorders before vAlign; pandoc's reference has them reversed.
st2 = open(STY, encoding="utf-8").read()
st2 = re.sub(r"(<w:tcPr>)(\s*<w:vAlign[^>]*/>)(\s*<w:tcBorders>.*?</w:tcBorders>)",
             r"\1\3\2", st2, flags=re.S)
open(STY, "w", encoding="utf-8").write(st2)
