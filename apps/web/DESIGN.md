# DESIGN.md: Plant Ledger web

Recorded 13 Dec 2026 after the design review. This records the current look as a deliberate choice; it is not a new visual direction. Change it here first, then in `app/globals.css`.

## Feel
A numbers-first work tool for plant owners and their O&M teams, read every morning, often on a budget Android phone. Plain, dense, calm: the rupee figure is the hero, not decoration. Every number carries its source and date.

## Colour
| Token | Light | Dark | Use |
|---|---|---|---|
| --surface-1 | #fff | #191919 | page |
| --text-primary | #191919 | #efefef | body text |
| --text-secondary | #666 | #9c9c9c | labels, notes (passes 4.5:1 on both surfaces) |
| --grid | #e6e6e6 | #333 | rules, borders |
| --link | #1d6fd0 | #6aaaf2 | links and the one button style (4.96:1 and 7.24:1 against text on it) |
| --flag | #c62828 | #ef5350 | a mismatch worth querying, always with words |
| --series-1..5 | chart palette | dark steps | DSM penalty, soiling, faults and outages, curtailment, unexplained, in that fixed order |

Pure white and system fonts are chosen on purpose: no web-font download on slow connections, and white reads best outdoors.

## Type
System UI stack. Body 16 px, line height 1.5; table text 14 px with tabular numerals; tile figures 24 px; h1 26 px; h2 18 px; chart labels 12 px. Nothing below 12 px. Prose lines at most 72 characters.

## Space and shape
Page max width 1040 px, side padding 20 px. Tiles: 1 px border, 10 px radius, 12-14 px padding, grid of min 200 px. Table cells 6 px x 8 px. Buttons at least 44 px tall.

## Rules
- Money with a direction is written in words (₹56,151 paid, ₹1.29 lakh received), never by sign or colour alone.
- Numbers and dates never wrap; wide tables and the chart scroll inside their own box on phones.
- Status is never colour alone; the chart has a table view.
- Show titles, not internal ids (rule titles come from `shared/india-dsm-rules/rules.json` via `lib/rule-titles.json`).
- Banned looks (Vivek, 13 Dec 2026): dark backgrounds with gold highlights; cream or parchment.
