"""Fixture test runner: runs methods prefixed 'ac' and writes JUnit XML like Maven Surefire."""
import sys, unittest, xml.etree.ElementTree as ET
from pathlib import Path

loader = unittest.TestLoader()
loader.testMethodPrefix = "ac"
suite = loader.discover("tests", pattern="test_*.py", top_level_dir=".")
cases = []

class Result(unittest.TextTestResult):
    def addSuccess(self, t): super().addSuccess(t); cases.append((t, None))
    def addFailure(self, t, e): super().addFailure(t, e); cases.append((t, "failure"))
    def addError(self, t, e): super().addError(t, e); cases.append((t, "error"))

res = unittest.TextTestRunner(resultclass=Result, verbosity=2).run(suite)
root = ET.Element("testsuite", name="acceptance", tests=str(res.testsRun))
for t, kind in cases:
    tc = ET.SubElement(root, "testcase", classname=type(t).__name__, name=t._testMethodName)
    if kind:
        ET.SubElement(tc, kind, message="failed")
Path("reports").mkdir(exist_ok=True)
ET.ElementTree(root).write("reports/TEST-acceptance.xml")
sys.exit(0 if res.wasSuccessful() else 1)
