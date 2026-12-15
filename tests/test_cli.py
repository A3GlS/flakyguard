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


def test_directory_reads_only_immediate_xml_files(tmp_path, capsys):
    paths = write_reports(tmp_path)
    (tmp_path / "ignored.txt").write_text("not XML")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "bad.xml").write_text("not XML")
    (tmp_path / "folder.xml").mkdir()
    assert main([*paths, "--json"]) == 0
    expected = json.loads(capsys.readouterr().out)
    assert main([str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == expected


def test_directory_and_explicit_file_count_individual_reports(tmp_path, capsys):
    folder = tmp_path / "reports"
    folder.mkdir()
    write_reports(folder)
    extra = tmp_path / "extra.xml"
    extra.write_text(RUNS[0])
    assert main([str(folder), str(extra), "--min-runs", "6"]) == 0
    assert "across 5 report(s)" in capsys.readouterr().out


def test_directory_without_xml_is_a_usage_error(tmp_path, capsys):
    (tmp_path / "notes.txt").touch()
    with pytest.raises(SystemExit) as exc:
        main([str(tmp_path)])
    assert exc.value.code == 2
    assert f"No XML reports found in {tmp_path}" in capsys.readouterr().err
