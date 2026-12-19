import io
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from eagle_eye.channels.x.adapter import XChannel
from eagle_eye.channels.x.api import XError, make_client
from eagle_eye.channels.x.cli import build_parser


@patch.dict(os.environ, {"EAGLE_X_BACKEND": "blipbird", "EAGLE_X_INTERVAL": "0",
                         "TWITTERAPI_IO_KEY": "legacy", "BLIPBIRD_API_KEY": "new"}, clear=True)
class ReaderTest(unittest.TestCase):
    def test_cli_selects_blipbird(self):
        args = build_parser().parse_args(["--backend", "blipbird", "search", "test"])
        self.assertEqual(args.backend, "blipbird")

    @patch("urllib.request.urlopen")
    def test_search_and_article(self, open_url):
        open_url.side_effect = [io.BytesIO(b'{"tweets":[]}'), io.BytesIO(b'{"article":{}}')]
        client = make_client()
        client.search("from:test", cursor="a+b", query_type="Top")
        client.article("42")
        first, second = [c.args[0] for c in open_url.call_args_list]
        for req in (first, second):
            self.assertEqual(req.host, "api.blipbird.com")
            self.assertEqual(req.get_header("X-api-key"), "new")
            self.assertNotIn("X-api-key", req.headers)  # redirects must not inherit the key
        self.assertEqual(urlsplit(first.full_url).path, "/twitter/tweet/advanced_search")
        self.assertEqual(parse_qs(urlsplit(first.full_url).query),
                         {"query": ["from:test"], "queryType": ["Top"], "cursor": ["a+b"]})
        self.assertEqual(second.full_url, "https://api.blipbird.com/twitter/article?tweet_id=42")

    def test_status_and_client_require_the_same_key(self):
        self.assertTrue(XChannel().status()[0])
        os.environ["BLIPBIRD_API_KEY"] = " "
        self.assertFalse(XChannel().status()[0])
        with self.assertRaisesRegex(XError, "BLIPBIRD_API_KEY"):
            make_client()

    @patch("eagle_eye.channels.x.tws.available", return_value=False)
    def test_auto_does_not_opt_in(self, available):
        self.assertEqual(make_client("auto").api_key, "legacy")
        del os.environ["TWITTERAPI_IO_KEY"]
        with self.assertRaisesRegex(XError, "TWITTERAPI_IO_KEY"):
            make_client("auto")

    @patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"status":"error"}'))
    def test_error_is_not_an_empty_page(self, open_url):
        with self.assertRaises(XError):
            make_client().search("test")
        open_url.assert_called_once()
