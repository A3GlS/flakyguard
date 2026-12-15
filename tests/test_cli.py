import json

import pytest

from flakyguard.cli import main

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
