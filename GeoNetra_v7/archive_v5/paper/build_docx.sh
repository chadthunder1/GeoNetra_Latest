#!/usr/bin/env bash
# Rebuild GeoNetra_IEEE.docx from geonetra_docx.md.
#
#   pandoc  -> a plain docx carrying the text and OMML equations
#   styles  -> IEEE typography (Times 10 pt, small-caps section heads, ...)
#   layout  -> single-column front matter, two-column body, tables, schema order
#
# Requires: pandoc. Verification also uses LibreOffice and Poppler.
set -euo pipefail
cd "$(dirname "$0")"

pandoc --print-default-data-file reference.docx > ref_base.docx
rm -rf ref && mkdir ref && (cd ref && unzip -oq ../ref_base.docx)
python3 ieee_styles.py
(cd ref && zip -Xrq ../reference.docx .)

pandoc geonetra_docx.md -o stage1.docx --reference-doc=reference.docx
rm -rf out && mkdir out && (cd out && unzip -oq ../stage1.docx)
python3 ieee_layout.py
rm -f GeoNetra_IEEE.docx
(cd out && zip -Xrq ../GeoNetra_IEEE.docx .)

rm -rf ref out ref_base.docx stage1.docx
echo "built GeoNetra_IEEE.docx"
