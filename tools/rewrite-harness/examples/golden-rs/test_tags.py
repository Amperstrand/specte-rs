from unittest import TestCase

from tags import MAX_TAGS, slugify, top_tags


class SlugifyTest(TestCase):
    def test_slugify_basic(self):
        self.assertEqual(slugify("Hello World"), "hello-world")
        self.assertEqual(slugify("  --A--B--  "), "a-b")
        self.assertEqual(slugify("!!!"), "")

    def test_slugify_drops_non_ascii(self):
        self.assertEqual(slugify("Grüße"), "gr-e")

    def test_slugify_never_starts_or_ends_with_a_dash(self):
        for text in ["-a-", " - ", "a b", ""]:
            result = slugify(text)
            self.assertFalse(result.startswith("-"))
            self.assertFalse(result.endswith("-"))


class TopTagsTest(TestCase):
    def test_top_tags_keeps_order_and_drops_duplicates(self):
        self.assertEqual(top_tags(["b", " a ", "b", ""]), ["b", "a"])

    def test_top_tags_respects_limit(self):
        self.assertEqual(len(top_tags(["x", "y", "z"], limit=2)), 2)

    def test_top_tags_default_limit_is_max_tags(self):
        self.assertEqual(MAX_TAGS, 3)
        self.assertEqual(len(top_tags(["p", "q", "r", "s"])), MAX_TAGS)
