import unittest

from strutil import slugify


class TestSlugify(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(slugify("Hello World", "-"), "hello-world")

    def test_empty_raises(self):
        with self.assertRaises(ValueError):
            slugify("", "-")
