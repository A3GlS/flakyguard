"""FlakyGuard: find flaky tests from JUnit/TestNG XML reports."""
from .core import TestResult, analyze, parse_junit_xml, parse_testng_xml

__version__ = "0.1.0"
__all__ = ["TestResult", "analyze", "parse_junit_xml", "parse_testng_xml"]
