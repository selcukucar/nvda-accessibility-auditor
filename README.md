# Accessibility Auditor for NVDA

An NVDA add-on that audits web pages using the accessibility information NVDA actually receives from the browser, so the results show what a screen reader user will really hear.

- Lists issues with WCAG 2.2 success criterion, severity, location, code locator (tag, id, class) and a suggested fix.
- Move between issues on the page with NVDA+Shift+Page Down / Page Up, copy any issue as ticket text for Jira or Azure DevOps.
- Live monitoring records keyboard problems while you use the page: keys with no effect, focus lost or moved to invisible elements, keyboard traps, Escape not closing dialogs, arrow keys not working in widgets, show/hide buttons without state, unlinked error messages.
- Inventory of all headings, landmarks, links, buttons, form fields, images, tables, frames, widgets and custom clickable elements.
- Compares each scan with the previous one (new / still present / fixed), accessibility score, guided manual checklist for 31 WCAG criteria that cannot be checked automatically.
- HTML reports, CSV export and automatic saving of the session report.
- Rule based and fully local: no artificial intelligence service is used and nothing is sent anywhere. The same page always gives the same result.

Tested with Microsoft Edge, Google Chrome and Mozilla Firefox. Available in English and Turkish.

## Default gestures

| Gesture | Action |
|---|---|
| NVDA+Shift+A | Audit the page and open the results dialog |
| NVDA+Ctrl+Shift+A | Reopen the results dialog |
| NVDA+Shift+Page Down / Page Up | Next / previous finding on the page |
| NVDA+Shift+N | Add a finding manually for the current element |
| NVDA+Ctrl+Shift+C | Copy the last visited finding as ticket text |
| NVDA+Shift+M | Turn live monitoring on or off |

The full user guide is in [addon/doc/en/readme.html](addon/doc/en/readme.html) (Turkish: [addon/doc/tr/readme.html](addon/doc/tr/readme.html)) and is available from NVDA's Add-on Store after installation.

## Building

Requires Python 3 only (no other packages):

```
python build.py
```

This compiles the translations and creates `accessibilityAuditor-<version>.nvda-addon`.

## Translations

Translations are welcome. Copy `accessibilityAuditor.pot` to `addon/locale/<language>/LC_MESSAGES/nvda.po`, translate it with Poedit or any PO editor, and translate `addon/locale/<language>/manifest.ini` and `addon/doc/<language>/readme.html`.

## Türkçe

Erişilebilirlik Denetçisi, web sayfalarını NVDA'nın tarayıcıdan gerçekte aldığı erişilebilirlik bilgisine göre denetleyen bir NVDA eklentisidir. Sorunları WCAG kriteri, önem derecesi, konum ve çözüm önerisiyle listeler; canlı izleme ile klavye sorunlarını kullanım sırasında kaydeder; HTML rapor ve CSV üretir. Tüm işlemler bilgisayarınızda kurallarla yapılır, hiçbir yapay zekâ hizmeti kullanılmaz ve hiçbir veri dışarı gönderilmez. Kullanım kılavuzu: [addon/doc/tr/readme.html](addon/doc/tr/readme.html).

## License

GNU General Public License version 2. See [COPYING.txt](COPYING.txt).

Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

## Development

- `python run_tests.py` runs the offline test suites (NVDA is stubbed).
- `python tools/update_translations.py` refreshes the template and the Turkish catalog after changing user-facing strings (needs `pip install polib`; add new Turkish strings to `tools/tr_dict.json`).
- `python build.py` builds the package.
- `tests/test-page.html` is a local test page with correct and faulty examples for every rule; open it in a browser and audit it with NVDA.
