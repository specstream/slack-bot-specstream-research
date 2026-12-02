import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fake_api  # noqa: E402

API_SERVER, API_URL = fake_api.start(fake_api.SpecStreamAPI)
import specstream_client  # noqa: E402

specstream_client.API = API_URL
import research  # noqa: E402

try:
    import bot
except ImportError:  # slack_bolt not installed: the Block Kit tests still run
    bot = None


def texts(reply: dict) -> str:
    out = []
    for block in reply["blocks"]:
        if block["type"] == "section":
            out.append(block["text"]["text"])
        else:
            out.extend(e["text"] for e in block["elements"])
    return "\n".join(out)


class ResearchTest(unittest.TestCase):
    def setUp(self):
        os.environ["SPECSTREAM_API_KEY"] = "test-key"
        fake_api.SpecStreamAPI.seen.clear()

    def test_search_answer_sources_and_fast_tier(self):
        reply = research.answer("When do the AI Act GPAI rules apply?")
        self.assertEqual(fake_api.SpecStreamAPI.seen[-1]["body"], {"q": "When do the AI Act GPAI rules apply?", "speed": "fast"})
        self.assertEqual(fake_api.SpecStreamAPI.seen[-1]["auth"], "Bearer test-key")
        shown = texts(reply)
        self.assertIn("*August 2, 2025*\n<https://eu.example/ai-act|source>", shown)
        self.assertIn("<https://eu.example/ai-act|AI Act ¦ timeline>", shown)
        self.assertEqual(reply["text"], "August 2, 2025")

    def test_web_text_cannot_ping_or_forge_links(self):
        shown = texts(research.answer("anything"))
        self.assertNotIn("<!channel>", shown)
        self.assertNotIn("<https://evil.example", shown)
        self.assertIn("&lt;!channel&gt; Win &amp; &lt;https://evil.example¦click here&gt;", shown)
        self.assertNotIn("<javascript:", shown)  # shown as text, never as a link

    def test_blocks_stay_under_slack_limits(self):
        for reply in (research.answer("anything"), research.answer("read https://example.com/report")):
            self.assertLessEqual(len(reply["blocks"]), 50)
            for block in reply["blocks"]:
                text = block["text"]["text"] if block["type"] == "section" else block["elements"][0]["text"]
                self.assertLessEqual(len(text), research.SECTION_LIMIT)
            self.assertLessEqual(len(reply["text"]), 3000)

    def test_no_result(self):
        self.assertIn("No page on the web answers this yet", texts(research.answer("nothing at all")))

    def test_read_page_and_page_gone_and_bad_address(self):
        self.assertIn("Report &lt;2026&gt;", texts(research.answer("read https://example.com/report")))
        self.assertEqual(fake_api.SpecStreamAPI.seen[-1]["body"], {"urls": ["https://example.com/report"], "format": "markdown"})
        self.assertIn("not_found", texts(research.answer("read https://gone.example/")))
        calls = len(fake_api.SpecStreamAPI.seen)
        self.assertIn("full http or https", texts(research.answer("read file:///etc/passwd")))
        self.assertEqual(len(fake_api.SpecStreamAPI.seen), calls)

    def test_dataset_sample_hides_hidden_columns_and_handles_nulls(self):
        os.environ["SPECSTREAM_API_KEY"] = ""
        shown = texts(research.answer("list /data/grants"))
        self.assertIn("1,097 rows", shown)
        self.assertIn("Rural &lt;health&gt; · 2027-01-15", shown)
        self.assertNotIn("Contact email", shown)
        self.assertIn("NIH", shown)
        self.assertTrue(all(s.get("auth") is None for s in fake_api.SpecStreamAPI.seen))

    def test_dataset_search(self):
        shown = texts(research.answer("list federal grants health"))
        self.assertIn("675 rows", shown)
        self.assertIn("No ready list matches", texts(research.answer("list zzz")))

    def test_errors_read_plainly(self):
        os.environ["SPECSTREAM_API_KEY"] = "low-balance"
        self.assertIn("balance is too low", texts(research.answer("q")))
        os.environ["SPECSTREAM_API_KEY"] = "busy"
        self.assertIn("Try again in a minute", texts(research.answer("q")))
        os.environ["SPECSTREAM_API_KEY"] = ""
        self.assertIn("SPECSTREAM_API_KEY", texts(research.answer("q")))

    def test_help(self):
        self.assertIn("/specstream read", texts(research.answer("")))
        self.assertIn("/specstream read", texts(research.answer("help")))


@unittest.skipIf(bot is None, "pip install -r requirements.txt to test the Bolt wiring")
class BoltTest(unittest.TestCase):
    """A signed slash command through Bolt itself: the ack comes back in the HTTP reply, the answer via response_url."""

    @classmethod
    def setUpClass(cls):
        cls.hook, cls.hook_url = fake_api.start(fake_api.ResponseURL)
        cls.slack, cls.slack_url = fake_api.start(fake_api.SlackAPI)

    @classmethod
    def tearDownClass(cls):
        for server in (cls.hook, cls.slack):
            server.shutdown()
            server.server_close()

    def app(self):
        from slack_sdk import WebClient

        client = WebClient(token="test-bot-token", base_url=self.slack_url + "/")
        return bot.build_app(token=None, client=client, signing_secret="test-signing-secret", token_verification_enabled=False)

    def test_slash_command_acks_then_responds(self):
        from slack_bolt.request import BoltRequest

        os.environ["SPECSTREAM_API_KEY"] = "test-key"
        app = self.app()
        body = urllib.parse.urlencode({
            "command": "/specstream", "text": "When do the AI Act GPAI rules apply?", "user_id": "U1", "channel_id": "C1",
            "team_id": "T1", "response_url": self.hook_url + "/commands/1", "trigger_id": "1",
        })
        stamp = str(int(time.time()))
        signature = "v0=" + hmac.new(b"test-signing-secret", f"v0:{stamp}:{body}".encode(), hashlib.sha256).hexdigest()
        fake_api.ResponseURL.arrived.clear()
        reply = app.dispatch(BoltRequest(body=body, headers={
            "content-type": ["application/x-www-form-urlencoded"],
            "x-slack-request-timestamp": [stamp], "x-slack-signature": [signature]}))
        self.assertEqual(reply.status, 200)
        self.assertIn("Looking that up", json.loads(reply.body)["text"])
        self.assertTrue(fake_api.ResponseURL.arrived.wait(10))
        posted = fake_api.ResponseURL.posted[-1]
        self.assertEqual(posted["response_type"], "in_channel")
        self.assertEqual(posted["text"], "August 2, 2025")
        self.assertNotIn("private", posted)

    def test_errors_and_help_stay_private(self):
        from slack_bolt.request import BoltRequest

        app = self.app()
        for key, text in (("low-balance", "When do the AI Act GPAI rules apply?"), ("test-key", "help")):
            os.environ["SPECSTREAM_API_KEY"] = key
            body = urllib.parse.urlencode({
                "command": "/specstream", "text": text, "user_id": "U1", "channel_id": "C1", "team_id": "T1",
                "response_url": self.hook_url + "/commands/2", "trigger_id": "2",
            })
            stamp = str(int(time.time()))
            signature = "v0=" + hmac.new(b"test-signing-secret", f"v0:{stamp}:{body}".encode(), hashlib.sha256).hexdigest()
            fake_api.ResponseURL.arrived.clear()
            app.dispatch(BoltRequest(body=body, headers={
                "content-type": ["application/x-www-form-urlencoded"],
                "x-slack-request-timestamp": [stamp], "x-slack-signature": [signature]}))
            self.assertTrue(fake_api.ResponseURL.arrived.wait(10))
            posted = fake_api.ResponseURL.posted[-1]
            self.assertEqual(posted["response_type"], "ephemeral", text)
            self.assertNotIn("private", posted)

    def test_bad_signature_is_refused(self):
        from slack_bolt.request import BoltRequest

        app = self.app()
        reply = app.dispatch(BoltRequest(body="command=%2Fspecstream&text=x", headers={
            "content-type": ["application/x-www-form-urlencoded"],
            "x-slack-request-timestamp": [str(int(time.time()))], "x-slack-signature": ["v0=0"]}))
        self.assertEqual(reply.status, 401)

    def test_mention_answers_in_thread(self):
        os.environ["SPECSTREAM_API_KEY"] = "test-key"
        said = {}
        bot.mention({"text": "<@U0BOT> When do the AI Act GPAI rules apply?", "ts": "1.2"}, lambda **kw: said.update(kw))
        self.assertEqual(said["thread_ts"], "1.2")
        self.assertNotIn("private", said)
        self.assertEqual(said["text"], "August 2, 2025")


if __name__ == "__main__":
    unittest.main()
