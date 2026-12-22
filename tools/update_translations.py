"""Refreshes the translation template and the Turkish catalog after code changes.

Usage: python tools/update_translations.py
Needs: pip install polib
1. Extracts every _("...") string from the add-on into tools/msgids.json.
2. Writes accessibilityAuditor.pot and addon/locale/tr/LC_MESSAGES/nvda.po from tools/tr_dict.json,
   checking placeholders and accelerators. Strings missing from tr_dict.json are listed: add them and run again.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(*args):
	subprocess.run([sys.executable] + list(args), check=True)


run(os.path.join(HERE, "extract.py"), os.path.join(ROOT, "addon", "globalPlugins", "accessibilityAuditor"),
	os.path.join(HERE, "msgids.json"))
run(os.path.join(HERE, "build_po.py"), os.path.join(ROOT, "addon", "locale", "tr", "LC_MESSAGES"),
	os.path.join(ROOT, "accessibilityAuditor.pot"))
