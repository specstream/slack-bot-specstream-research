# Slack bot for live web research with sources

A Slack app, built on Bolt for Python, that brings [SpecStream](https://specstream.ai/search-api?src=gh-slack-bot), the live web data engine, into any channel. Ask a question and the channel gets the answer with the page it came from and the top sources. Paste an address and get the page's main text. Name a dataset and see its size and newest rows, each with its official source.

```
/specstream When do the EU AI Act rules for general purpose models apply?
/specstream read https://example.com/annual-report.pdf
/specstream list federal grants health
/specstream list /data/grants
@SpecStream which EU startups raised a Series B in November 2026?
```

SpecStream is first on WideSearch and 99 on SimpleQA Verified ([benchmarks](https://specstream.ai/benchmarks)). The bot searches on the fast tier, which answers at a 937 ms median over 6,548 live calls in the 7 days to December 1, 2026.

## Set up

1. Create a Slack app [from a manifest](https://api.slack.com/apps?new_app=1) and paste [`manifest.yml`](manifest.yml). It asks for three bot scopes: `commands`, `app_mentions:read` and `chat:write`.
2. Install it to your workspace. Copy the bot token (OAuth & Permissions) and the signing secret (Basic Information), then create an app level token with `connections:write` for Socket Mode.
3. Get a SpecStream key under Agents & API at [specstream.ai/workspace](https://specstream.ai/workspace). New accounts get $2 of free credit, which is 2,000 fast searches, with no card.

```bash
git clone https://github.com/specstream/slack-bot-specstream-research
cd slack-bot-specstream-research
pip install -r requirements.txt
cp .env.example .env              # fill it in, then load it into your shell
python bot.py                     # Socket Mode: no public URL needed
python bot.py --http              # or HTTP mode on port 3000, behind your own Request URL
```

## How it answers

| File | What it does |
|---|---|
| [`bot.py`](bot.py) | Bolt wiring. The slash command is acknowledged at once, as Slack asks within 3 seconds, then answered with `respond()`. A mention is answered in its thread. |
| [`research.py`](research.py) | The replies as Block Kit, with no Slack call in it. Web text is escaped, so a page title cannot ping a channel or forge a link; only `http` and `https` addresses become links; every block stays under Slack's limits. |
| [`specstream_client.py`](specstream_client.py) | SpecStream calls with the standard library: `web_search`, `extract`, and the free `describe`, `sample` and `find_lists`. |

Answers to questions go to the channel; help and errors stay visible only to the person who asked. A low balance, a rate limit or a missing key each get a plain sentence, never a stack trace.

## Prices

| | Price |
|---|---|
| `/specstream <question>`: fast web search | $1 per 1,000 |
| `/specstream read <url>`: Extract API | $0.80 per 1,000 pages |
| `/specstream list ...`: dataset search and free sample | free |
| Free credit on sign up | $2, which is 2,000 fast searches, no card |
| [Monthly Pro Pass](https://specstream.ai/v1/billing/credit-plans/checkout?plan=starter) | $49 a month: 5,000 ready list rows a month and $49 of API credit |

## Test

```bash
python -m unittest discover -s tests -v
python check_live.py
```

The unit tests run offline against local stand-ins for SpecStream and Slack: a signed slash command goes through Bolt itself, the ack comes back in the HTTP reply and the answer reaches the `response_url`. They cover null titles and snippets, a title that tries `<!channel>`, a `javascript:` address, a 5,000 character snippet, a page that is gone, a bad signature, and 402 and 429 replies. `check_live.py` runs the free dataset commands against the live API and checks that search answers 402 without a key, so it spends nothing:

```
/specstream list federal grants health: 2 blocks
         714 rows  <https://specstream.ai/data/grants/department/department-of-health-and-human-services|Federal
/specstream list /data/grants: 7 blocks
   *<https://specstream.ai/data/grants|Open federal grant opportunities>*
/specstream <question>: the search route answers 402 without a key. Set SPECSTREAM_API_KEY to search.
```

## Links

* SpecStream in Slack: [specstream.ai/integrations/slack](https://specstream.ai/integrations/slack)
* Search API: [specstream.ai/search-api](https://specstream.ai/search-api)
* Every dataset: [specstream.ai/data](https://specstream.ai/data)
* Prices: [specstream.ai/pricing](https://specstream.ai/pricing)

## License

MIT
