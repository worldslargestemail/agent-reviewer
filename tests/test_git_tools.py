import tempfile
import unittest
from pathlib import Path

from agent_reviewer.git_tools import git_command, nearest_git_container


class GitToolsTest(unittest.TestCase):
    def test_git_command_marks_only_current_root_safe(self):
        root = Path(tempfile.gettempdir()) / "agent-reviewer-safe-root"

        command = git_command(root, ["status", "--short"])

        self.assertEqual(command[:3], ["git", "-c", f"safe.directory={root.resolve().as_posix()}"])
        self.assertEqual(command[3:], ["status", "--short"])

    def test_nearest_git_container_walks_up_from_subdirectory(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            child = repo / "nested" / "child"
            child.mkdir(parents=True)
            (repo / ".git").mkdir()

            self.assertEqual(nearest_git_container(child), repo.resolve())

    def test_nearest_git_container_returns_start_without_git_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            start = Path(tmp) / "not-a-repo"
            start.mkdir()

            self.assertEqual(nearest_git_container(start), start.resolve())


if __name__ == "__main__":
    unittest.main()
