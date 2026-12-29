"""Tests for ssvd.registry.archives — zip/tar.gz extraction for registration."""

import tarfile
import unittest
import zipfile
from pathlib import Path

from ssvd.errors import SsvdError
from ssvd.registry.archives import extract_archive
from tests.harness import HomeRedirectTests

MANIFEST = b'program = "prog"\n'


class ArchiveTests(HomeRedirectTests):
    PREFIX = "ssvd-archives-"

    def setUp(self):
        super().setUp()
        self.dest = self.home / "dest"

    def _zip(self, members: dict[str, bytes], name: str = "prog.zip") -> Path:
        path = self.home / name
        with zipfile.ZipFile(path, "w") as zf:
            for member, body in members.items():
                zf.writestr(member, body)
        return path

    def _tar(self, members: dict[str, bytes], name: str = "prog.tar.gz") -> Path:
        path = self.home / name
        with tarfile.open(path, "w:gz") as tf:
            for member, body in members.items():
                info = tarfile.TarInfo(member)
                info.size = len(body)
                tf.addfile(info, __import__("io").BytesIO(body))
        return path

    # --- accepted layouts ----------------------------------------------------

    def test_given_zip_with_manifest_at_root_when_extracted_then_root_returned(self):
        # arrange
        archive = self._zip({"ssvd.toml": MANIFEST, "versions.py": b"pass\n"})
        # act
        root = extract_archive(archive, self.dest)
        # assert
        self.assertEqual(root, self.dest)
        self.assertTrue((root / "versions.py").is_file())

    def test_given_zip_with_single_top_folder_when_extracted_then_folder_returned(self):
        # arrange
        archive = self._zip({"prog/ssvd.toml": MANIFEST, "prog/versions.py": b"pass\n"})
        # act
        root = extract_archive(archive, self.dest)
        # assert
        self.assertEqual(root, self.dest / "prog")
        self.assertTrue((root / "versions.py").is_file())

    def test_given_tar_gz_when_extracted_then_members_extracted(self):
        # arrange
        archive = self._tar({"prog/ssvd.toml": MANIFEST})
        # act
        root = extract_archive(archive, self.dest)
        # assert
        self.assertEqual(root, self.dest / "prog")
        self.assertEqual((root / "ssvd.toml").read_bytes(), MANIFEST)

    def test_given_tgz_suffix_when_extracted_then_accepted(self):
        # arrange: .tgz is an alias for the same tar format
        archive = self._tar({"ssvd.toml": MANIFEST}, name="prog.tgz")
        # act
        root = extract_archive(archive, self.dest)
        # assert
        self.assertEqual(root, self.dest)

    def test_given_uppercase_suffix_when_extracted_then_accepted(self):
        # arrange
        archive = self._zip({"ssvd.toml": MANIFEST}, name="prog.ZIP")
        # act
        root = extract_archive(archive, self.dest)
        # assert
        self.assertEqual(root, self.dest)

    # --- loud refusals ----------------------------------------------------------

    def test_given_missing_archive_when_extracted_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError):
            extract_archive(self.home / "nope.zip", self.dest)

    def test_given_unsupported_suffix_when_extracted_then_error_lists_supported(self):
        # arrange
        path = self.home / "prog.tar.bz2"
        path.write_bytes(b"x")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            extract_archive(path, self.dest)
        self.assertIn(".zip", str(ctx.exception))

    def test_given_corrupt_zip_when_extracted_then_error(self):
        # arrange
        path = self.home / "bad.zip"
        path.write_bytes(b"not a zip at all")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            extract_archive(path, self.dest)
        self.assertIn("cannot extract", str(ctx.exception))

    def test_given_zip_without_manifest_when_extracted_then_error(self):
        # arrange
        archive = self._zip({"README": b"hi"})
        # act / assert
        with self.assertRaises(SsvdError):
            extract_archive(archive, self.dest)

    def test_given_zip_with_two_top_folders_when_extracted_then_ambiguous_error(self):
        # arrange: no single program root can be inferred
        archive = self._zip(
            {"a/ssvd.toml": MANIFEST, "b/ssvd.toml": MANIFEST}
        )
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            extract_archive(archive, self.dest)
        self.assertIn("ssvd.toml", str(ctx.exception))

    def test_given_zip_slip_member_when_extracted_then_rejected(self):
        # arrange: an absolute member path trying to escape the dest
        archive = self._zip({str(self.home / "escaped.txt"): b"x"})
        # act / assert
        with self.assertRaises(SsvdError):
            extract_archive(archive, self.dest)
        self.assertFalse((self.home / "escaped.txt").exists())

    def test_given_tar_slip_member_when_extracted_then_rejected(self):
        # arrange: a ../ member trying to escape the dest
        archive = self._tar({"../escaped.txt": b"x"})
        # act / assert
        with self.assertRaises(SsvdError):
            extract_archive(archive, self.dest)
        self.assertFalse((self.home / "escaped.txt").exists())


if __name__ == "__main__":
    unittest.main()