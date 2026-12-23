import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from codebase_memory_mcp.python_backend.quick import main


class QuickCommandTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.write("worker.py", "def run():\n    return 1\n")
        self.write("app.py", "from worker import run\n\ndef start():\n    return run()\n")
        self.write("tests/test_app.py", "from app import start\n\ndef test_start():\n    start()\n")

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def run_command(self, *arguments):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            code = main([*arguments, "--root", str(self.root)])
        return code, output.getvalue(), errors.getvalue()

    def git(self, *arguments):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", *arguments],
            cwd=self.root, check=True, capture_output=True,
        )

    def test_find_prints_a_clickable_location(self):
        code, output, _ = self.run_command("find", "start")
        self.assertEqual(code, 0)
        self.assertIn("app.py:3  function  start", output)

    def test_find_without_a_match_returns_one(self):
        code, output, _ = self.run_command("find", "missing_name")
        self.assertEqual(code, 1)
        self.assertIn("No function or class", output)

    def test_impact_separates_direct_and_indirect_files(self):
        code, output, _ = self.run_command("impact", "worker.py")
        self.assertEqual(code, 0)
        self.assertIn("2 files depend on worker.py", output)
        self.assertIn("direct    app.py", output)
        self.assertIn("indirect  tests/test_app.py", output)

    def test_health_lists_syntax_errors(self):
        self.write("broken.py", "def unfinished(:\n")
        code, output, _ = self.run_command("health")
        self.assertEqual(code, 0)
        self.assertIn("syntax error  broken.py", output)

    def test_map_reports_circular_imports(self):
        self.write("one.py", "import two\n")
        self.write("two.py", "import one\n")
        code, output, _ = self.run_command("map")
        self.assertEqual(code, 0)
        self.assertIn("cycle  one.py, two.py", output)

    def test_json_output_is_machine_readable(self):
        _, output, _ = self.run_command("impact", "worker.py", "--json")
        self.assertEqual(json.loads(output)["count"], 2)

    def test_risk_uses_changed_and_new_files_from_git(self):
        self.git("init")
        self.git("add", ".")
        self.git("commit", "-m", "first")
        self.write("worker.py", "def run():\n    return 2\n")
        self.write("extra.py", "VALUE = 1\n")
        code, output, _ = self.run_command("risk", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["changed_files"], ["extra.py", "worker.py"])

    def test_risk_with_a_clean_tree_says_so(self):
        self.git("init")
        self.git("add", ".")
        self.git("commit", "-m", "first")
        code, output, _ = self.run_command("risk")
        self.assertEqual(code, 0)
        self.assertIn("No changed Python files", output)

    def test_risk_outside_git_asks_for_file_names(self):
        code, _, errors = self.run_command("risk")
        self.assertEqual(code, 2)
        self.assertIn("name the files", errors)

    def test_unknown_file_is_a_short_error(self):
        code, _, errors = self.run_command("impact", "nothing.py")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", errors)

    def test_setup_prints_config_without_writing_files(self):
        before = sorted(self.root.rglob("*"))
        code, output, _ = self.run_command("setup", "vscode")
        self.assertEqual(code, 0)
        server = json.loads(output)["servers"]["codebase-memory-python"]
        self.assertEqual(server["args"][-1], str(self.root.resolve()))
        self.assertEqual(sorted(self.root.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
