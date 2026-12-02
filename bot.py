"""A Slack bot that answers from the live web, reads pages and opens datasets, with SpecStream.

    python bot.py                 Socket Mode, with SLACK_APP_TOKEN (no public URL needed)
    python bot.py --http          HTTP mode on port 3000, for a public Request URL

Slack wants each slash command acknowledged within 3 seconds, so the bot acks at once, then answers with respond().
"""
from __future__ import annotations

import os
import re
import sys

from slack_bolt import App

import research


def slash(ack, command, respond):
    text = (command.get("text") or "").strip()
    ack(response_type="ephemeral", text=f"Looking that up: {research.escape(text[:200]) or 'help'}")
    reply = research.answer(text)
    public = bool(text) and text.split()[0] != "help"
    respond(response_type="in_channel" if public else "ephemeral", **reply)


def mention(event, say):
    question = re.sub(r"<@[A-Z0-9]+>", "", event.get("text") or "").strip()
    say(thread_ts=event.get("thread_ts") or event.get("ts"), **research.answer(question))


def build_app(**options) -> App:
    app = App(
        token=options.pop("token", os.environ.get("SLACK_BOT_TOKEN")),
        signing_secret=options.pop("signing_secret", os.environ.get("SLACK_SIGNING_SECRET")),
        **options,
    )
    app.command("/specstream")(slash)
    app.event("app_mention")(mention)
    return app


def main() -> None:
    app = build_app()
    if "--http" in sys.argv:
        app.start(port=int(os.environ.get("PORT", "3000")))
    else:
        from slack_bolt.adapter.socket_mode import SocketModeHandler

        SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()


if __name__ == "__main__":
    main()
