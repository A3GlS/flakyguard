from pathlib import Path

from flakyguard.core import TestResult, analyze, flake_score, parse_junit_xml, parse_testng_xml

JUNIT = """<?xml version="1.0"?>
<testsuite name="suite">
  <testcase classname="LoginTest" name="validLogin" time="0.5"/>
  <testcase classname="LoginTest" name="flakyLogin" time="1.2">
    <failure message="timeout"/>
  </testcase>
  <testcase classname="LoginTest" name="skippedOne"><skipped/></testcase>
</testsuite>
"""

TESTNG = """<?xml version="1.0"?>
<testng-results>
  <suite name="Suite"><test name="Test"><class name="CheckoutTest">
    <test-method name="pay" status="PASS" duration-ms="800"/>
    <test-method name="setUp" status="PASS" duration-ms="10" is-config="true"/>
  </class></test></suite>
</testng-results>
"""


def test_parse_junit(tmp_path):
    p = tmp_path / "junit.xml"
    p.write_text(JUNIT)
    results = parse_junit_xml(str(p))
    assert [(r.name, r.status) for r in results] == [
        ("LoginTest::validLogin", "passed"),
        ("LoginTest::flakyLogin", "failed"),
        ("LoginTest::skippedOne", "skipped"),
    ]


def test_parse_testng_skips_config(tmp_path):
    p = tmp_path / "testng-results.xml"
    p.write_text(TESTNG)
    results = parse_testng_xml(str(p))
    assert len(results) == 1
    assert results[0].name == "pay" and results[0].status == "passed"


def test_testng_retries_count_attempts_without_promoting_ordinary_skips():
    path = Path(__file__).parents[1] / "examples" / "testng-retries.xml"
    results = parse_testng_xml(str(path))
    rows = {r["name"]: r for r in analyze(results, min_runs=2)}
    assert set(rows) == {"pay", "refund", "cancel", "login"}
    pay = rows["pay"]
    assert (pay["passes"], pay["fails"], pay["skips"]) == (1, 1, 0)
    assert pay["flaky"] and pay["flake_score"] == 1.0
    assert pay["avg_duration"] == 1.0
    assert rows["refund"]["fails"] == 2 and not rows["refund"]["flaky"]
    assert rows["cancel"]["skips"] == 1 and rows["cancel"]["runs"] == 0
    assert rows["login"]["runs"] == 1 and not rows["login"]["flaky"]
    assert not any(r["flaky"] for r in analyze(results))  # default minimum is three


def test_flake_score():
    assert flake_score(10, 0) == 0.0
    assert flake_score(5, 5) == 1.0
    assert 0 < flake_score(9, 1) < 1


def test_analyze_flags_only_mixed_results():
    results = (
        [TestResult("stable", "passed")] * 5
        + [TestResult("flaky", "passed")] * 3
        + [TestResult("flaky", "failed")] * 2
        + [TestResult("broken", "failed")] * 5
    )
    report = {r["name"]: r for r in analyze(results)}
    assert report["flaky"]["flaky"] is True
    assert report["stable"]["flaky"] is False
    assert report["broken"]["flaky"] is False  # always failing is broken, not flaky
