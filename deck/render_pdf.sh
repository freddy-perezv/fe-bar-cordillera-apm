#!/bin/zsh
# Render the deck to PDF with Microsoft PowerPoint for macOS (text stays selectable; fonts embedded), then verify.
# Requires DM Sans (static Regular/Bold) installed in ~/Library/Fonts.
set -e
D=$(cd "$(dirname "$0")" && pwd); N=Cordillera_APM_Executive_Deck
rm -f "$D/$N.pdf"
osascript -e 'tell application "Microsoft PowerPoint" to quit' 2>/dev/null || true; sleep 3
open -a "Microsoft PowerPoint" "$D/$N.pptx"; sleep 12
osascript -e "tell application \"Microsoft PowerPoint\" to save active presentation in (POSIX file \"$D/$N.pdf\") as save as PDF"
for i in $(seq 1 30); do [ -s "$D/$N.pdf" ] && break; sleep 3; done
osascript -e 'tell application "Microsoft PowerPoint" to close active presentation saving no' 2>/dev/null || true
pdfinfo "$D/$N.pdf" | grep -E "Pages|Page size"
pdffonts "$D/$N.pdf" | awk 'NR>2{print $1}' | sed 's/.*+//' | sort -u | tr '\n' ' '; echo
echo "slides with selectable text mentioning 'simulated': $(pdftotext -layout "$D/$N.pdf" - | grep -c -i simulated)"
