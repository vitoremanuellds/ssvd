"""Structural sanity for the shipped example program folders."""

import subprocess
import unittest
from pathlib import Path

from ssvd.registry import load_manifest, validate_manifest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ShippedFolderTests(unittest.TestCase):
    """Structural sanity for the new-format example folders (subtask 4
    rewrites the content tests; this keeps the shipped folders honest)."""

    def _folders(self) -> list[Path]:
        return sorted(p for p in EXAMPLES.iterdir() if (p / "ssvd.toml").is_file())

    def test_given_shipped_folders_when_manifests_loaded_then_all_valid(self):
        # arrange
        folders = self._folders()
        # act / assert
        self.assertTrue(folders, "no example folders shipped")
        for folder in folders:
            with self.subTest(folder=folder.name):
                manifest = load_manifest(folder)
                validate_manifest(manifest)
                self.assertTrue(
                    any(
                        (folder / name).is_file()
                        for name in ("versions.py", "versions.js", "versions.sh")
                    ),
                    "no versions script",
                )

    def test_given_shipped_versions_scripts_when_compiled_then_syntax_ok(self):
        # arrange
        folders = self._folders()
        # act / assert
        self.assertTrue(folders)
        for folder in folders:
            with self.subTest(folder=folder.name):
                script = folder / "versions.py"
                compile(script.read_text(encoding="utf-8"), str(script), "exec")

    def test_given_shipped_install_scripts_when_syntax_checked_then_ok(self):
        # arrange
        folders = self._folders()
        # act / assert
        self.assertTrue(folders)
        for folder in folders:
            with self.subTest(folder=folder.name):
                shell = folder / "install.sh"
                if shell.is_file():
                    proc = subprocess.run(
                        ["bash", "-n", str(shell)], capture_output=True, text=True
                    )
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                python = folder / "install.py"
                if python.is_file():
                    compile(python.read_text(encoding="utf-8"), str(python), "exec")


if __name__ == "__main__":
    unittest.main()