"""Rebuild cloud/src/admin_page.js from cloud/admin.html (the server serves the page from the JS file)."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent.parent
html = (root / "cloud" / "admin.html").read_text(encoding="utf-8")
(root / "cloud" / "src" / "admin_page.js").write_text(
    "// Admin dashboard page (built from cloud/admin.html).\nexport const ADMIN_PAGE = " + json.dumps(html) + ";\n", encoding="utf-8")
print("admin_page.js rebuilt")
