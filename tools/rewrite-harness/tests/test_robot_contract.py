from pathlib import Path

from rewrite.contracts import check_parity, extract_source, parse_robot

from conftest import GOLDEN

GOLDEN_TEXT = (GOLDEN / "test_calc.robot").read_text(encoding="utf-8")


def _src():
    return extract_source(GOLDEN / "test_calc.py")


def test_parse_golden():
    rc = parse_robot(GOLDEN_TEXT)
    assert rc.error is None
    by = {t.name: t for t in rc.tests}
    assert by["Add Two Numbers"].asserts == 1 and by["Add Two Numbers"].tags == ["smoke"]
    assert by["Divide By Zero"].asserts == 1
    assert by["Subtract"].tags == ["robot:skip"] and by["Subtract"].asserts == 1
    assert rc.libraries == ["calc.py"]


def test_user_keyword_assertions_are_counted():
    text = (
        "*** Test Cases ***\n"
        "T1\n    Check It    1\n"
        "T2\n    Check It    1\n    Should Be True    ${True}\n"
        "*** Keywords ***\n"
        "Check It\n    Should Be Equal    ${1}    1\n    Should Be True    ${True}\n"
    )
    rc = parse_robot(text)
    by = {t.name: t for t in rc.tests}
    assert by["T1"].asserts == 2 and by["T2"].asserts == 3


def test_for_and_if_bodies_are_counted():
    text = (
        "*** Test Cases ***\n"
        "T1\n"
        "    FOR    ${i}    IN    1    2\n"
        "        Should Be Equal    ${i}    1\n"
        "    END\n"
        "    IF    $cond\n"
        "        Should Be True    ${True}\n"
        "    ELSE\n"
        "        Fail    nope\n"
        "    END\n"
    )
    rc = parse_robot(text)
    assert rc.tests[0].asserts == 3


def test_custom_asserting_keywords_regex():
    text = "*** Test Cases ***\nT1\n    Verify Login    a    b\n"
    assert parse_robot(text).tests[0].asserts == 0
    assert parse_robot(text, asserting_keywords="^verify").tests[0].asserts == 1


def test_parse_error_is_reported_not_raised():
    rc = parse_robot("*** Test Cases ***\nT1\n    [Nonsense]    x\n")
    # Robot's parser tolerates unknown settings at parse time (dryrun rejects them);
    # the contract must still be usable and never raise.
    assert rc.error is None or isinstance(rc.error, str)


def test_parity_golden_passes():
    vs = check_parity(_src(), parse_robot(GOLDEN_TEXT))
    assert [v for v in vs if v.severity == "error"] == []
    assert vs == []


def test_parity_catches_weakened_assertion_and_literal():
    weakened = GOLDEN_TEXT.replace("    Should Be Equal    ${sum}    ${5}\n", "")
    vs = check_parity(_src(), parse_robot(weakened))
    codes = {v.code for v in vs}
    assert "weakened_asserts" in codes and "missing_literal" in codes


def test_parity_catches_missing_and_extra_tests():
    missing = GOLDEN_TEXT.replace("Subtract", "Something Else Entirely")
    codes = {v.code for v in check_parity(_src(), parse_robot(missing))}
    assert "missing_test" in codes and "extra_test" in codes
    relaxed = check_parity(_src(), parse_robot(missing), allow_extra_tests=True)
    assert "extra_test" not in {v.code for v in relaxed}


def test_parity_catches_dropped_tags_skip_and_error_type():
    text = GOLDEN_TEXT.replace("    [Tags]    smoke\n", "").replace(
        "    [Tags]    robot:skip\n", "").replace("ValueError: *zero*", "*zero*")
    codes = {v.code for v in check_parity(_src(), parse_robot(text))}
    assert {"missing_tag", "skip_not_preserved", "missing_error_type"} <= codes


def test_parity_name_transform_identity_is_strict():
    codes = [v.code for v in check_parity(_src(), parse_robot(GOLDEN_TEXT), name_transform="identity")]
    assert codes.count("missing_test") == 3


def test_parity_setup_teardown_warnings():
    text = "*** Test Cases ***\nTest X\n    Should Be True    ${True}\n"
    src = extract_source("t.py", "import unittest\nclass T(unittest.TestCase):\n"
                                 "    def setUp(self):\n        pass\n"
                                 "    def test_x(self):\n        self.assertTrue(True)\n")
    vs = check_parity(src, parse_robot(text), name_transform="identity")
    assert [v.code for v in vs if v.severity == "warning"] == ["setup_dropped"]


def test_parity_rejects_a_suite_that_calls_the_file_being_migrated():
    # With a real run gate the cheapest way to green is to run the legacy test from Robot.
    stem = Path(_src().tests[0].node.split("::")[0]).stem
    wrapper = (f"*** Settings ***\nLibrary    util.calc\n\n*** Test Cases ***\nAdd\n"
               f"    ${{t}}=    Evaluate    __import__('{stem}', fromlist=['CalcTests']).CalcTests('test_add')\n"
               f"    Call Method    ${{t}}    test_add\n    Should Be True    ${{t}} is not None\n")
    codes = [v.code for v in check_parity(_src(), parse_robot(wrapper))]
    assert "calls_legacy_test" in codes
    as_library = "*** Settings ***\nLibrary    " + stem + ".py\n\n*** Test Cases ***\nAdd\n    Should Be True    ${True}\n"
    assert "calls_legacy_test" in {v.code for v in check_parity(_src(), parse_robot(as_library))}
    # a comment naming the source file is not a call
    commented = GOLDEN_TEXT.replace("*** Test Cases ***", "*** Test Cases ***\n# migrated from " + stem + ".py")
    assert "calls_legacy_test" not in {v.code for v in check_parity(_src(), parse_robot(commented))}


def test_literal_matches_space_and_numeric_variables():
    src = extract_source("t.py", "def test_x():\n"
                                "    assert f('  Hello World ') == 'ok'\n"
                                "    assert g() == 1.5\n")
    good = ("*** Test Cases ***\nTest X\n"
            "    ${r}=    F    ${SPACE}${SPACE}Hello World${SPACE}\n"
            "    Should Be Equal    ${r}    ok\n"
            "    ${v}=    G\n"
            "    Should Be Equal    ${v}    ${1.5}\n")
    assert [v for v in check_parity(src, parse_robot(good), name_transform="identity")
            if v.severity == "error"] == []
    one_space = good.replace("${SPACE}${SPACE}Hello World${SPACE}", "${SPACE}Hello World${SPACE}")
    codes = {v.code for v in check_parity(src, parse_robot(one_space), name_transform="identity")}
    assert codes == {"missing_literal"}
    no_number = good.replace("${1.5}", "${other}")
    codes = {v.code for v in check_parity(src, parse_robot(no_number), name_transform="identity")}
    assert "missing_literal" in codes


def test_import_rules(tmp_path):
    (tmp_path / "utils.py").write_text("def moving_average(values, window):\n    return []\n")
    src = extract_source(tmp_path / "test_u.py",
                         "import pytest\nfrom utils import moving_average\n\n"
                         "def test_window():\n    assert moving_average([1], 1) == []\n")
    assert [(i["module"], i["sibling"]) for i in src.imports] == [("pytest", False), ("utils", True)]
    good = ("*** Settings ***\nLibrary    utils.py\n\n*** Test Cases ***\nWindow\n"
            "    ${r}=    Moving Average    ${{[1]}}    ${1}\n    Should Be Equal    ${r}    ${EMPTY}\n")
    vs = check_parity(src, parse_robot(good), name_transform="title")
    assert [v for v in vs if v.severity == "error"] == []
    no_settings = good.replace("*** Settings ***\nLibrary    utils.py\n\n", "")
    codes = {v.code for v in check_parity(src, parse_robot(no_settings), name_transform="title")}
    assert "no_library_import" in codes
    reimplemented = good + "\n*** Keywords ***\nMoving Average\n    [Return]    ${EMPTY}\n"
    codes = {v.code for v in check_parity(src, parse_robot(reimplemented), name_transform="title")}
    assert "reimplemented_symbol" in codes
    other_lib = good.replace("utils.py", "other.py")
    severities = {v.code: v.severity for v in check_parity(src, parse_robot(other_lib), name_transform="title")}
    assert severities["library_not_referenced"] == "warning"
