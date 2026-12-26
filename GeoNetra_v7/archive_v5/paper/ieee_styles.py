#!/usr/bin/env python3
"""Rewrite pandoc's reference styles.xml into an IEEE conference look."""
import re, sys, io, os

path = "ref/word/styles.xml"
s = open(path, encoding="utf-8").read()

TIMES = '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman"/>'

# ---------------------------------------------------------------- defaults --
defaults = (
    '<w:docDefaults><w:rPrDefault><w:rPr>' + TIMES +
    '<w:sz w:val="20"/><w:szCs w:val="20"/><w:lang w:val="en-GB"/>'
    '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>'
    '<w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>'
    '<w:jc w:val="both"/></w:pPr></w:pPrDefault></w:docDefaults>'
)
if "<w:docDefaults>" in s:
    s = re.sub(r"<w:docDefaults>.*?</w:docDefaults>", defaults, s, flags=re.S)
else:
    s = s.replace("<w:styles", "<w:styles", 1)
    s = re.sub(r"(<w:styles[^>]*>)", r"\1" + defaults, s, count=1)


def body(pPr="", rPr=""):
    out = ""
    if pPr:
        out += "<w:pPr>" + pPr + "</w:pPr>"
    if rPr:
        out += "<w:rPr>" + TIMES + rPr + "</w:rPr>"
    return out


SPEC = {
    # style id : (pPr inner, rPr inner beyond the font)
    "Normal": ('<w:spacing w:before="0" w:after="0"/><w:jc w:val="both"/>',
               '<w:sz w:val="20"/><w:szCs w:val="20"/>'),
    "BodyText": ('<w:spacing w:before="0" w:after="0"/><w:ind w:firstLine="216"/>'
                 '<w:jc w:val="both"/>',
                 '<w:sz w:val="20"/><w:szCs w:val="20"/>'),
    "FirstParagraph": ('<w:spacing w:before="0" w:after="0"/><w:ind w:firstLine="0"/>'
                       '<w:jc w:val="both"/>',
                       '<w:sz w:val="20"/><w:szCs w:val="20"/>'),
    "Compact": ('<w:spacing w:before="0" w:after="0"/><w:jc w:val="both"/>',
                '<w:sz w:val="20"/><w:szCs w:val="20"/>'),
    "Title": ('<w:keepNext/><w:spacing w:before="0" w:after="120"/>'
              '<w:jc w:val="center"/>',
              '<w:sz w:val="48"/><w:szCs w:val="48"/><w:color w:val="000000"/>'),
    "Subtitle": ('<w:spacing w:before="0" w:after="120"/><w:jc w:val="center"/>',
                 '<w:sz w:val="24"/><w:szCs w:val="24"/><w:color w:val="000000"/>'),
    "Author": ('<w:keepNext/><w:spacing w:before="0" w:after="0"/>'
               '<w:jc w:val="center"/>',
               '<w:sz w:val="22"/><w:szCs w:val="22"/>'),
    "Date": ('<w:spacing w:before="0" w:after="120"/><w:jc w:val="center"/>',
             '<w:sz w:val="20"/><w:szCs w:val="20"/>'),
    # Section head: roman numeral + small caps, centred
    "Heading1": ('<w:keepNext/><w:spacing w:before="240" w:after="120"/>'
                 '<w:jc w:val="center"/><w:outlineLvl w:val="0"/>',
                 '<w:smallCaps/><w:sz w:val="20"/><w:szCs w:val="20"/>'
                 '<w:color w:val="000000"/>'),
    # Subsection: italic, left, hanging
    "Heading2": ('<w:keepNext/><w:spacing w:before="120" w:after="60"/>'
                 '<w:jc w:val="left"/><w:outlineLvl w:val="1"/>',
                 '<w:i/><w:sz w:val="20"/><w:szCs w:val="20"/>'
                 '<w:color w:val="000000"/>'),
    "Heading3": ('<w:keepNext/><w:spacing w:before="120" w:after="60"/>'
                 '<w:ind w:firstLine="216"/><w:jc w:val="left"/>'
                 '<w:outlineLvl w:val="2"/>',
                 '<w:i/><w:sz w:val="20"/><w:szCs w:val="20"/>'
                 '<w:color w:val="000000"/>'),
    "Heading4": ('<w:keepNext/><w:spacing w:before="120" w:after="60"/>'
                 '<w:jc w:val="left"/><w:outlineLvl w:val="3"/>',
                 '<w:i/><w:sz w:val="20"/><w:szCs w:val="20"/>'
                 '<w:color w:val="000000"/>'),
    "AbstractTitle": ('<w:spacing w:before="0" w:after="0"/><w:jc w:val="left"/>',
                      '<w:b/><w:i/><w:sz w:val="18"/><w:szCs w:val="18"/>'),
    "Abstract": ('<w:spacing w:before="0" w:after="120"/><w:jc w:val="both"/>',
                 '<w:b/><w:sz w:val="18"/><w:szCs w:val="18"/>'),
    "Caption": ('<w:keepNext/><w:spacing w:before="60" w:after="60"/>'
                '<w:ind w:firstLine="0"/><w:jc w:val="center"/>',
                '<w:sz w:val="16"/><w:szCs w:val="16"/><w:caps/>'),
    "TableCaption": ('<w:keepNext/><w:spacing w:before="120" w:after="60"/>'
                     '<w:ind w:firstLine="0"/><w:jc w:val="center"/>',
                     '<w:sz w:val="16"/><w:szCs w:val="16"/>'),
    "ImageCaption": ('<w:spacing w:before="60" w:after="120"/>'
                     '<w:ind w:firstLine="0"/><w:jc w:val="center"/>',
                     '<w:sz w:val="16"/><w:szCs w:val="16"/>'),
    "Bibliography": ('<w:spacing w:before="0" w:after="0"/>'
                     '<w:ind w:left="288" w:hanging="288"/><w:jc w:val="both"/>',
                     '<w:sz w:val="16"/><w:szCs w:val="16"/>'),
    "BlockText": ('<w:spacing w:before="60" w:after="60"/>'
                  '<w:ind w:left="216" w:right="216"/><w:jc w:val="both"/>',
                  '<w:i/><w:sz w:val="20"/><w:szCs w:val="20"/>'),
}

missing = []
for sid, (p, r) in SPEC.items():
    pat = re.compile(r'(<w:style [^>]*w:styleId="%s">)(.*?)(</w:style>)' % sid, re.S)
    m = pat.search(s)
    if not m:
        missing.append(sid)
        continue
    inner = m.group(2)
    # keep the identity/inheritance elements, drop old formatting
    keep = "".join(
        re.findall(r"<w:(?:name|basedOn|next|link|uiPriority|qFormat|semiHidden|"
                   r"unhideWhenUsed)\b[^>]*/>", inner)
    )
    s = s[:m.start()] + m.group(1) + keep + body(p, r) + m.group(3) + s[m.end():]

# table body text small
s = re.sub(r'(<w:style w:type="table"[^>]*w:styleId="Table">)(.*?)(</w:style>)',
           lambda m: m.group(1) + m.group(2) + m.group(3), s, flags=re.S)

open(path, "w", encoding="utf-8").write(s)
print("patched:", len(SPEC) - len(missing), "styles;  missing:", missing or "none")
