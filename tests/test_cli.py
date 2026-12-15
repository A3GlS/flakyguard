import json

import pytest

from flakyguard.cli import main
from flakyguard.core import TestResult

RUNS = [
    # run 1: coin fails, mostly passes
    """<?xml version="1.0"?>
<testsuite name="suite">
  <testcase classname="S" name="coin"><failure message="boom"/></testcase>
  <testcase classname="S" name="mostly"/>
  <testcase classname="S" name="stable"/>
</testsuite>
""",
    # run 2: coin passes, mostly passes
    """<?xml version="1.0"?>
<testsuite name="suite">
  <testcase classname="S" name="coin"/>
  <testcase classname="S" name="mostly"/>
  <testcase classname="S" name="stable"/>
</testsuite>
""",
    # run 3: coin fails, mostly passes
    """<?xml version="1.0"?>
<testsuite name="suite">
  <testcase classname="S" name="coin"><failure message="boom"/></testcase>
  <testcase classname="S" name="mostly"/>
  <testcase classname="S" name="stable"/>
</testsuite>
""",
    # run 4: coin passes, mostly fails
    """<?xml version="1.0"?>
<testsuite name="suite">
  <testcase classname="S" name="coin"/>
  <testcase classname="S" name="mostly"><failure message="boom"/></testcase>
  <testcase classname="S" name="stable"/>
</testsuite>
""",
]


def write_reports(tmp_path):
    paths = []
    for i, body in enumerate(RUNS):
        p = tmp_path / f"run{i}.xml"
        p.write_text(body)
        paths.append(str(p))
    return paths


def test_table_shows_average_seconds_without_changing_json(monkeypatch, capsys):
    records = [TestResult("slow", "failed", 1.234)] + [TestResult("slow", "passed", 1.234)] * 2
    monkeypatch.setattr("flakyguard.cli.parse_report", lambda path: records)
    assert main(["report.xml"]) == 0
    header, row = capsys.readouterr().out.splitlines()[:2]
    assert header.index("AVG") == row.index("1.23s")
    assert header.index("TEST") == row.index("slow")
    assert main(["report.xml", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["flaky"][0]["avg_duration"] == 1.234


def test_top_limits_table_rows(tmp_path, capsys):
    paths = write_reports(tmp_path)
    assert main([*paths, "--top", "1"]) == 0
    out = capsys.readouterr().out
    assert "S::coin" in out
    assert "S::mostly" not in out
    assert "Showing top 1 of 2 flaky test(s) out of 3 tracked." in out


def test_default_shows_all_flaky_tests(tmp_path, capsys):
    paths = write_reports(tmp_path)
    assert main(paths) == 0
    out = capsys.readouterr().out
    assert "S::coin" in out and "S::mostly" in out
    assert "2 flaky test(s) out of 3 tracked." in out


def test_top_keeps_full_json_output(tmp_path, capsys):
    paths = write_reports(tmp_path)
    assert main([*paths, "--top", "1", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [r["name"] for r in payload["flaky"]] == ["S::coin", "S::mostly"]
    assert len(payload["all"]) == 3


def test_top_zero_is_rejected(tmp_path, capsys):
    paths = write_reports(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        main([*paths, "--top", "0"])
    assert excinfo.value.code == 2
    assert "--top must be 1 or greater" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ([], ["beta", "gamma", "alpha"]),
        (["--sort", "score"], ["beta", "gamma", "alpha"]),
        (["--sort", "name"], ["alpha", "beta", "gamma"]),
        (["--sort", "fails"], ["gamma", "beta", "alpha"]),
    ],
)
def test_table_order(options, expected, monkeypatch, capsys):
    records = [
        TestResult(name, "failed" if i < fails else "passed")
        for name, fails in [("alpha", 1), ("beta", 2), ("gamma", 3)]
        for i in range(4)
    ]
    monkeypatch.setattr("flakyguard.cli.parse_report", lambda path: records)
    assert main(["report.xml", "--fail-on-flaky", *options]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[-1] for line in lines[1:4]] == expected

    assert main(["report.xml", "--json", *options]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [row["name"] for row in result["flaky"]] == ["beta", "gamma", "alpha"]


def test_top_selects_by_score_before_sorting(tmp_path, capsys):
    paths = write_reports(tmp_path)
    assert main([*paths, "--top", "1", "--sort", "fails", "--fail-on-flaky"]) == 1
    out = capsys.readouterr().out
    assert "S::coin" in out and "S::mostly" not in out
    assert main([*paths, "--top", "1", "--sort", "fails", "--json"]) == 0
    assert [r["name"] for r in json.loads(capsys.readouterr().out)["flaky"]] == [
        "S::coin", "S::mostly"
    ]


def test_equal_failure_counts_keep_score_order(monkeypatch, capsys):
    records = [
        TestResult(name, "failed" if i == 0 else "passed")
        for name, runs in [("alpha", 5), ("beta", 3)]
        for i in range(runs)
    ]
    monkeypatch.setattr("flakyguard.cli.parse_report", lambda path: records)
    assert main(["report.xml", "--sort", "fails"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[-1] for line in lines[1:3]] == ["beta", "alpha"]
