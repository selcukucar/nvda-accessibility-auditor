# Changelog

## 1.0.0 (December 2026)

First public release.

- Page audit (NVDA+Shift+A) with more than 50 rules covering images, links, buttons, form fields, headings, landmarks, tables, frames, custom controls, widgets (sliders, spin buttons, tabs, trees, dialogs, radio groups), carousels, label in name, developer-like names, search fields and page language.
- Live monitoring (NVDA+Shift+M): Enter/Space/Escape with no effect, focus lost, focus not moved into opened content, keyboard traps, focus on invisible elements, Tab order going backwards, arrow keys with no effect in widgets, show/hide buttons without state, selection changes that change the page, error messages not linked to fields.
- Results dialog with element inventories, filters, ignore list per site, manual findings and navigation between findings on the page.
- Comparison with the previous scan, accessibility score, guided manual checklist for 31 WCAG 2.2 A/AA criteria.
- HTML report, CSV export (comma or semicolon), ticket text for issue trackers, automatic saving of the session report.
- Repeated findings are grouped (same class, same name pattern, or similar elements across sections).
- Notes images that only have a browser-generated description (Edge) and reports an image inside an unnamed link once.
- Confirmation dialogs place their text in a focused text box so NVDA reads it immediately.
- Tested with Edge, Chrome and Firefox on NVDA 2026.3. English and Turkish.
