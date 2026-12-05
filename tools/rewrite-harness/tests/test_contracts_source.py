from rewrite.contracts import describe_source, extract_source

from conftest import GOLDEN


def test_pytest_contract():
    c = extract_source(GOLDEN / "test_calc.py")
    assert c.framework == "pytest"
    assert [t.name for t in c.tests] == ["test_add_two_numbers", "test_divide_by_zero", "test_subtract"]
    t0, t1, t2 = c.tests
    assert t0.asserts == 1 and t0.expected_literals == ["5", "2", "3"] and t0.markers == ["smoke"]
    assert t1.raises == 1 and t1.expected_errors == ["ValueError"] and "zero" in t1.expected_literals
    assert t2.markers == ["skip"] and t2.asserts == 1
    assert c.difficulty == "simple" and c.reasons == []
    text = describe_source(c)
    assert "test_calc.py::test_add_two_numbers" in text and "expected values: '5'" in text


def test_unittest_contract():
    c = extract_source(GOLDEN / "test_strutil.py")
    assert c.framework == "unittest"
    t0, t1 = c.tests
    assert t0.name == "TestSlugify::test_basic" and t0.asserts == 1
    assert "hello-world" in t0.expected_literals
    assert t1.raises == 1 and t1.expected_errors == ["ValueError"] and t1.asserts == 0


def test_difficulty_classification(tmp_path):
    src = tmp_path / "test_c.py"
    src.write_text(
        "import pytest\n"
        "@pytest.mark.parametrize('a,b', [(1, 2)])\n"
        "def test_p(a, b):\n"
        "    assert a < b\n"
        "def test_m(monkeypatch):\n"
        "    monkeypatch.setattr('x.y', 1)\n"
        "    assert monkeypatch is not None\n"
        "async def test_a():\n"
        "    assert True\n"
    )
    c = extract_source(src)
    by = {t.name: t for t in c.tests}
    assert by["test_p"].parametrized is True
    assert by["test_m"].uses_mocks is True
    assert by["test_a"].is_async is True
    assert c.difficulty == "complex"
    joined = "; ".join(c.reasons)
    assert "parametrized" in joined and "monkeypatch" in joined and "async" in joined


def test_decorator_markers_and_setup(tmp_path):
    src = tmp_path / "test_d.py"
    src.write_text(
        "import unittest\n"
        "class TestK(unittest.TestCase):\n"
        "    def setUp(self):\n"
        "        self.k = 1\n"
        "    def tearDown(self):\n"
        "        self.k = None\n"
        "    @unittest.skipIf(True, 'later')\n"
        "    def test_x(self):\n"
        "        self.assertEqual(self.k, 1)\n"
        "        self.assertTrue(self.k, 'must be truthy')\n"
    )
    c = extract_source(src)
    t = c.tests[0]
    assert t.markers == ["skipif"] and t.asserts == 2
    assert t.has_setup and t.has_teardown
    assert t.expected_literals == ["1"]  # the msg string is not an expected value


def test_parity_literals_ignore_messages_but_keep_match(tmp_path):
    src = tmp_path / "test_e.py"
    src.write_text(
        "def test_x():\n"
        "    assert 1 == 2, 'should never happen'\n"
        "def test_y():\n"
        "    import pytest\n"
        "    with pytest.raises(KeyError, match='missing key'):\n"
        "        {}['a']\n"
    )
    c = extract_source(src)
    assert c.tests[0].expected_literals == ["1", "2"]
    assert c.tests[1].expected_errors == ["KeyError"]
    assert "missing key" in c.tests[1].expected_literals
