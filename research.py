"""What the bot says, as Slack Block Kit, with no Slack call in it, so it is tested offline.

    /specstream <question>             a cited answer and the top sources
    /specstream read <url>             the page's main text
    /specstream list <words>           ready lists that match, with row counts and prices
    /specstream list /data/<path>      a list's size and its newest rows, each with its source

Everything from the web is escaped (& < >), so a page title can never ping a channel or forge a link, and every
block stays under Slack's limits.
"""
from __future__ import annotations

from urllib.parse import quote, urlsplit

import specstream_client as ss

SECTION_LIMIT = 3000  # Slack: the most characters in one section's text
SOURCES_SHOWN = 5
ROWS_SHOWN = 5
HELP = (
    "*Ask the live web:* `/specstream who leads the EU AI Office?`\n"
    "*Read a page:* `/specstream read https://example.com/report.pdf`\n"
    "*Find a dataset:* `/specstream list federal grants health` or `/specstream list /data/grants`"
)


def escape(text: object) -> str:
    """Slack mrkdwn escaping: the three characters Slack reads as control characters."""
    return str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def link(url: object, label: object) -> str:
    """<url|label> for an http or https address; the label alone, escaped, for anything else."""
    url, shown = str(url or ""), escape(label or url).replace("|", "¦")
    if urlsplit(url).scheme not in ("http", "https"):
        return shown
    return f"<{quote(url, safe=':/?#[]@!$&()*+,;=%~.-_')}|{shown}>"


def section(text: str) -> dict:
    return {"type": "section", "text": {"type": "mrkdwn", "text": cut(text, SECTION_LIMIT)}}


def context(text: str) -> dict:
    return {"type": "context", "elements": [{"type": "mrkdwn", "text": cut(text, SECTION_LIMIT)}]}


def message(blocks: list[dict], fallback: str, private: bool = False) -> dict:
    """A reply. private marks help and errors, which only the person who asked should see."""
    return {"blocks": blocks[:50], "text": cut(fallback, 3000), "private": private}


def failure(error: ss.SpecStreamError) -> dict:
    if error.status == 402:
        text = "The SpecStream balance is too low for this. Add credit at https://specstream.ai/workspace"
    elif error.status == 429:
        text = "Too many requests at once. Try again in a minute."
    else:
        text = error.message
    return message([section(f":warning: {escape(text)}")], text, private=True)


def search(question: str) -> dict:
    data = ss.web_search(question)
    answer = data.get("answer") or {}
    sources = [s for s in data.get("sources") or [] if s.get("url")]
    blocks = [context(f"*{escape(question)}*")]
    if answer.get("value"):
        blocks.append(section(f"*{escape(answer['value'])}*\n{link(answer.get('page'), 'source')}"))
    elif not sources:
        blocks.append(section("No page on the web answers this yet. Try other words."))
    for s in sources[:SOURCES_SHOWN]:
        when = f" · {escape(s['published'])[:10]}" if s.get("published") else ""
        blocks.append(section(f"{link(s['url'], s.get('title') or s['url'])}\n{escape(s.get('site'))}{when}\n"
                              f"{escape(cut(s.get('snippet') or '', 400))}"))
    took = f"{data['took_ms']:,} ms" if isinstance(data.get("took_ms"), int) else ""
    blocks.append(context(f"Live web search by <https://specstream.ai/search-api|SpecStream> {took}".rstrip()))
    return message(blocks, answer.get("value") or f"{len(sources)} sources for {question}")


def read(url: str) -> dict:
    if urlsplit(url).scheme not in ("http", "https"):
        return message([section("Send a full http or https address.")], "Send a full address.", private=True)
    page = ss.extract(url)
    status = page.get("status") or "failed"
    if status != "ok":
        return message([section(f"Could not read {link(url, url)}: {escape(status)}.")], f"Could not read {url}")
    title = page.get("title") or url
    body = escape(cut(page.get("text") or "", 2600)) or "_No main text on this page._"
    return message([section(f"*{link(url, title)}*"), section(body)], title)


def datasets(words: str) -> dict:
    if words.startswith("/data/"):
        info, rows = ss.describe(words), ss.sample(words)
        columns = [c for c in (info.get("columns") or []) if c not in (rows.get("hidden_columns") or [])][:4]
        blocks = [section(f"*{link('https://specstream.ai' + words, info.get('title') or words)}*\n"
                          f"{info.get('rows') or 0:,} rows · {escape(info.get('period'))}")]
        for row in (rows.get("rows") or [])[:ROWS_SHOWN]:
            cells = " · ".join(escape(row.get(c)) for c in columns if row.get(c) not in (None, ""))
            source = row.get("Source")
            blocks.append(section(cells + (f"\n{link(source, 'source')}" if source else "")))
        blocks.append(context(f"Free sample of the newest rows. The whole list as CSV: {link('https://specstream.ai' + words, 'its page')}"))
        return message(blocks, info.get("title") or words)
    found = ss.find_lists(words)
    if not found:
        return message([section(f"No ready list matches *{escape(words)}*.")], "No list matches.")
    lines = [f"{item.get('rows') or 0:>9,} rows  {link('https://specstream.ai' + item['page'], item.get('title') or item['page'])}"
             for item in found if item.get("page")]
    return message([section("\n".join(lines)), context("Open one with `/specstream list /data/...`")], f"{len(lines)} lists")


def answer(text: str) -> dict:
    """The whole command: the reply for whatever followed /specstream."""
    text = (text or "").strip()
    verb, _, rest = text.partition(" ")
    try:
        if not text or verb == "help":
            return message([section(HELP)], "How to use /specstream", private=True)
        if verb == "read":
            return read(rest.strip())
        if verb == "list":
            return datasets(rest.strip()) if rest.strip() else message([section(HELP)], "How to use /specstream", private=True)
        return search(text[:2000])
    except ss.SpecStreamError as error:
        return failure(error)
