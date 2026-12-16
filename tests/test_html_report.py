"""CLI tests for the self-contained HTML export."""

import xml.etree.ElementTree as ET

import pytest

from flakyguard.cli import main


def _reports(tmp_path, batches):
    paths = []
    for index, batch in enumerate(batches):
        report = ET.Element("testsuite")
        for name, status in batch:
            case = ET.SubElement(report, "testcase", name=name, time="1.25")
            if status == "failed":
                ET.SubElement(case, "failure")
        path = tmp_path / f"run-{index}.xml"
        ET.ElementTree(report).write(path, encoding="utf-8")
        paths.append(str(path))
    return paths


def test_html_report_is_standalone_and_sorted_by_score(tmp_path):
    name = "zéta <sample> & value"
    paths = _reports(tmp_path, [
        [(name, "passed"), ("alpha", "failed"), ("stable", "passed")],
        [(name, "failed"), ("alpha", "passed"), ("stable", "passed")],
        [(name, "passed"), ("alpha", "passed"), ("stable", "passed")],
        [(name, "failed"), ("alpha", "passed"), ("stable", "passed")],
    ])
    output = tmp_path / "report.html"

    assert main([*paths, "--html", str(output), "--sort", "name", "--top", "1"]) == 0
    doc = output.read_text(encoding="utf-8")
    assert doc.startswith('<!doctype html>\n<html lang="en">')
    assert '<meta charset="utf-8">' in doc
    assert "<style>" in doc and "<script" not in doc and "href=" not in doc
    assert doc.index("zéta &lt;sample&gt; &amp; value") < doc.index(">alpha<")
    assert "<sample>" not in doc and ">stable<" not in doc
    assert "2 flaky test(s) across 4 report(s)." in doc

    assert main([*paths, "--html", str(output), "--min-score", "0.9", "--fail-on-flaky"]) == 1
    assert ">alpha<" not in output.read_text(encoding="utf-8")


def test_html_report_with_no_flaky_tests(tmp_path):
    paths = _reports(tmp_path, [[("stable", "passed")]] * 3)
    output = tmp_path / "empty.html"

    assert main([*paths, "--html", str(output), "--fail-on-flaky"]) == 0
    assert "No flaky tests found." in output.read_text(encoding="utf-8")


@pytest.mark.parametrize("other", ["--csv", "--json"])
def test_html_report_conflicts_with_other_formats(other):
    with pytest.raises(SystemExit) as exc:
        main(["report.xml", "--html", "out.html", other])
    assert exc.value.code == 2


def test_html_output_write_error_is_reported(tmp_path, capsys):
    paths = _reports(tmp_path, [[("stable", "passed")]] * 3)
    assert main([*paths, "--html", str(tmp_path)]) == 2
    assert "could not write HTML report" in capsys.readouterr().err
