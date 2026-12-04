import os
import tempfile
import unittest

from shortener import Shortener, encode_id


class ShortenerTests(unittest.TestCase):
    def test_encode_id_uses_base62(self):
        self.assertEqual(encode_id(1), "1")
        self.assertEqual(encode_id(61), "Z")
        self.assertEqual(encode_id(62), "10")

    def test_encode_rejects_non_positive(self):
        with self.assertRaises(ValueError):
            encode_id(0)

    def test_shorten_and_resolve(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com/very/long/path")
        self.assertEqual(shortener.resolve(code), "https://example.com/very/long/path")

    def test_shorten_rejects_bad_url(self):
        with self.assertRaises(ValueError):
            Shortener().shorten("example.com")

    def test_unknown_code_returns_none(self):
        self.assertIsNone(Shortener().resolve("missing"))

    def test_persistence_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "links.json")
            code = Shortener(path).shorten("https://example.com")
            self.assertEqual(Shortener(path).resolve(code), "https://example.com")


class HitStatsTests(unittest.TestCase):
    def test_resolve_increments_hits(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        shortener.resolve(code)
        self.assertEqual(shortener.stats()[code], 1)

    def test_repeated_resolves_accumulate(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        for _ in range(3):
            shortener.resolve(code)
        self.assertEqual(shortener.stats()[code], 3)

    def test_unknown_code_does_not_create_hit(self):
        shortener = Shortener()
        self.assertIsNone(shortener.resolve("missing"))
        self.assertEqual(shortener.stats(), {})

    def test_hits_survive_persistence_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "links.json")
            shortener = Shortener(path)
            code = shortener.shorten("https://example.com")
            shortener.resolve(code)
            shortener.resolve(code)
            self.assertEqual(Shortener(path).stats()[code], 2)

    def test_stats_returns_a_copy(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        shortener.resolve(code)
        stats = shortener.stats()
        stats[code] = 99
        self.assertEqual(shortener.stats()[code], 1)


class ResolveManyTests(unittest.TestCase):
    def test_resolves_known_and_omits_unknown_codes(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        alias = shortener.shorten("https://example.org", alias="my-link")
        self.assertEqual(
            shortener.resolve_many([code, "missing", alias]),
            {
                code: "https://example.com",
                alias: "https://example.org",
            },
        )

    def test_increments_hits_for_known_codes_only(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        shortener.resolve_many([code, "missing", code])
        self.assertEqual(shortener.stats(), {code: 2})

    def test_empty_input_returns_empty_dict(self):
        shortener = Shortener()
        shortener.shorten("https://example.com")
        self.assertEqual(shortener.resolve_many([]), {})
        self.assertEqual(shortener.stats(), {})


class ListLinksTests(unittest.TestCase):
    def test_list_links_returns_code_to_url(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        alias = shortener.shorten("https://example.org", alias="my-link")
        self.assertEqual(
            shortener.list_links(),
            {code: "https://example.com", alias: "https://example.org"},
        )

    def test_list_links_returns_a_copy(self):
        shortener = Shortener()
        shortener.shorten("https://example.com")
        links = shortener.list_links()
        links["extra"] = "https://example.net"
        self.assertNotIn("extra", shortener.list_links())


class DeleteTests(unittest.TestCase):
    def test_delete_removes_existing_code(self):
        from shortener import Shortener

        shortener = Shortener()
        code = shortener.shorten("https://example.com")
        self.assertTrue(shortener.delete(code))
        self.assertIsNone(shortener.resolve(code))

    def test_delete_returns_false_for_unknown_code(self):
        from shortener import Shortener

        self.assertFalse(Shortener().delete("missing"))


class AliasTests(unittest.TestCase):
    def test_custom_alias_resolves(self):
        shortener = Shortener()
        code = shortener.shorten("https://example.com", alias="my-link")
        self.assertEqual(code, "my-link")
        self.assertEqual(shortener.resolve("my-link"), "https://example.com")

    def test_invalid_alias_raises(self):
        shortener = Shortener()
        with self.assertRaises(ValueError):
            shortener.shorten("https://example.com", alias="ab")
        with self.assertRaises(ValueError):
            shortener.shorten("https://example.com", alias="bad alias")

    def test_duplicate_alias_raises(self):
        shortener = Shortener()
        shortener.shorten("https://example.com", alias="my-link")
        with self.assertRaises(ValueError):
            shortener.shorten("https://example.org", alias="my-link")

    def test_alias_survives_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "links.json")
            Shortener(path).shorten("https://example.com", alias="my-link")
            self.assertEqual(
                Shortener(path).resolve("my-link"),
                "https://example.com",
            )

    def test_auto_codes_continue_after_alias(self):
        shortener = Shortener()
        shortener.shorten("https://example.com", alias="my-link")
        self.assertEqual(shortener.shorten("https://example.org"), encode_id(1))


class TopLinksTests(unittest.TestCase):
    def test_ranks_by_hits(self):
        from shortener import Shortener

        shortener = Shortener()
        first = shortener.shorten("https://a.com")
        second = shortener.shorten("https://b.com")
        shortener.resolve(first)
        shortener.resolve(first)
        shortener.resolve(second)
        top = shortener.top_links()
        self.assertEqual([item["code"] for item in top], [first, second])
        self.assertEqual(top[0]["hits"], 2)

    def test_rejects_bad_limit(self):
        from shortener import Shortener

        with self.assertRaises(ValueError):
            Shortener().top_links(0)


class ShortenManyTests(unittest.TestCase):
    def test_multiple_codes_resolve(self):
        shortener = Shortener()
        urls = ["https://a.com", "https://b.com"]
        codes = shortener.shorten_many(url for url in urls)
        self.assertEqual(len(codes), 2)
        self.assertEqual([shortener.resolve(code) for code in codes], urls)

    def test_aliases_are_honored(self):
        shortener = Shortener()
        codes = shortener.shorten_many(
            ["https://a.com", "https://b.com"],
            aliases=["first-link", "second-link"],
        )
        self.assertEqual(codes, ["first-link", "second-link"])
        self.assertEqual(shortener.resolve("first-link"), "https://a.com")
        self.assertEqual(shortener.resolve("second-link"), "https://b.com")

    def test_length_mismatch_raises(self):
        shortener = Shortener()
        with self.assertRaises(ValueError):
            shortener.shorten_many(["https://a.com"], aliases=["one", "two"])
        self.assertEqual(shortener.list_links(), {})

    def test_invalid_alias_raises_without_changes(self):
        shortener = Shortener()
        with self.assertRaises(ValueError):
            shortener.shorten_many(["https://a.com"], aliases=["ab"])
        self.assertEqual(shortener.list_links(), {})

    def test_duplicate_alias_in_batch_raises(self):
        shortener = Shortener()
        with self.assertRaises(ValueError):
            shortener.shorten_many(
                ["https://a.com", "https://b.com"],
                aliases=["same-link", "same-link"],
            )
        self.assertEqual(shortener.list_links(), {})

    def test_already_used_alias_raises(self):
        shortener = Shortener()
        shortener.shorten("https://existing.com", alias="used-link")
        with self.assertRaises(ValueError):
            shortener.shorten_many(["https://a.com"], aliases=["used-link"])
        self.assertEqual(
            shortener.list_links(),
            {"used-link": "https://existing.com"},
        )

    def test_invalid_url_causes_no_state_change(self):
        shortener = Shortener()
        with self.assertRaises(ValueError):
            shortener.shorten_many(
                ["https://a.com", "not-a-url", "https://c.com"]
            )
        self.assertEqual(shortener.list_links(), {})
        self.assertEqual(shortener.shorten("https://a.com"), encode_id(1))

    def test_empty_input_returns_empty_list(self):
        shortener = Shortener()
        self.assertEqual(shortener.shorten_many([]), [])
        self.assertEqual(shortener.list_links(), {})


if __name__ == "__main__":
    unittest.main()
