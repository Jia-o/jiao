"""Rebuild readings.json from the "best reads" Google Doc.

Each line in the Doc looks like:
    <hyperlinked title> | Themes: #humour, #IR
Lines without a hyperlink or a "Themes:" part are ignored.

Env vars:
    GOOGLE_SERVICE_ACCOUNT_JSON  full JSON key of the service account
    READINGS_DOC_ID              the Google Doc's ID
"""
import json
import os
import re
import sys

THEME_RE = re.compile(r"#([\w-]+)")


def fetch_doc(doc_id: str) -> dict:
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession

    info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/documents.readonly"]
    )
    session = AuthorizedSession(creds)
    r = session.get(f"https://docs.googleapis.com/v1/documents/{doc_id}")
    r.raise_for_status()
    return r.json()


def iter_paragraphs(doc: dict):
    """Yield paragraphs from every tab (or the legacy body)."""
    def walk_tabs(tabs):
        for tab in tabs:
            yield from tab.get("documentTab", {}).get("body", {}).get("content", [])
            yield from walk_tabs(tab.get("childTabs", []))

    content = list(walk_tabs(doc.get("tabs", []))) or doc.get("body", {}).get("content", [])
    for el in content:
        if "paragraph" in el:
            yield el["paragraph"]


def parse(doc: dict) -> dict:
    readings = []
    for para in iter_paragraphs(doc):
        runs = [e["textRun"] for e in para.get("elements", []) if "textRun" in e]
        title, url, rest = "", None, ""
        for run in runs:
            link = run.get("textStyle", {}).get("link", {}).get("url")
            if link and url in (None, link) and not rest:
                url = link
                title += run["content"]
            else:
                rest += run["content"]
        if not url or "themes" not in rest.lower():
            continue
        themes = [t.lower() for t in THEME_RE.findall(rest.split(":", 1)[-1])]
        readings.append({"title": title.strip(), "url": url, "themes": themes})

    tags = sorted({t for r in readings for t in r["themes"]})
    return {"readings": readings, "tags": tags}


def main():
    doc = fetch_doc(os.environ["READINGS_DOC_ID"])
    data = parse(doc)
    if not data["readings"]:
        sys.exit("Parsed 0 readings; not overwriting readings.json. Check the Doc format.")
    with open("readings.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(data['readings'])} readings, {len(data['tags'])} tags.")


if __name__ == "__main__":
    main()
