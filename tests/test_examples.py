"""Hermetic tests for the shipped example configs — schema and transform."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ssvd.pairs import parse_pairs
from ssvd.registry import validate_config

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _load(name: str) -> dict:
    with open(EXAMPLES / name, encoding="utf-8") as fh:
        return json.load(fh)


def _releases_fixture() -> list[dict]:
    return [
        {
            "tag_name": "b100",
            "published_at": "2025-08-01T00:00:00Z",
            "assets": [
                {
                    "name": "llama-b100-bin-ubuntu-x64.tar.gz",
                    "browser_download_url": "https://example.com/ubuntu-x64.tar.gz",
                    "digest": "sha256:" + "a" * 64,
                },
                {
                    "name": "llama-b100-bin-ubuntu-x64-vulkan.tar.gz",
                    "browser_download_url": "https://example.com/ubuntu-x64-vulkan.tar.gz",
                    "digest": "sha256:" + "d" * 64,
                },
                {
                    "name": "llama-b100-bin-win-cpu-x64.zip",
                    "browser_download_url": "https://example.com/win-cpu-x64.zip",
                    "digest": "sha256:" + "b" * 64,
                },
            ],
        },
        {
            "tag_name": "b99",
            "published_at": "2025-07-01T00:00:00Z",
            "assets": [
                {
                    "name": "llama-b99-bin-macos-arm64.tar.gz",
                    "browser_download_url": "https://example.com/macos-arm64.tar.gz",
                },
            ],
        },
        {
            "tag_name": "b98",
            "published_at": "2025-06-01T00:00:00Z",
            "assets": [
                {
                    "name": "llama-b98-ui.tar.gz",
                    "browser_download_url": "https://example.com/ui.tar.gz",
                    "digest": "sha256:" + "c" * 64,
                },
            ],
        },
    ]


def _run_transform(config: dict, releases: list[dict], asset: str) -> str:
    """Run the config's versions-step transform as a subprocess, hermetically."""
    with tempfile.TemporaryDirectory() as workdir:
        body = Path(workdir) / "result_1"
        body.write_text(json.dumps(releases), encoding="utf-8")
        script = "\n".join(config["versions"]["after"])
        env = {
            **os.environ,
            "RESULT_FILE_1": str(body),
            "SSVD_VARIABLES": json.dumps({"asset": asset}),
        }
        proc = subprocess.run(
            [sys.executable, "-c", script],
            env=env,
            capture_output=True,
            text=True,
            cwd=workdir,
        )
        if proc.returncode != 0:
            raise AssertionError(f"transform failed: {proc.stderr}")
        return proc.stdout


class ShippedConfigTests(unittest.TestCase):
    def test_given_shipped_llama_config_when_validated_then_no_error(self):
        # arrange
        config = _load("llama.cpp.json")
        # act
        validate_config(config)
        # assert
        self.assertEqual(config["program"], "llama.cpp")
        self.assertEqual(config["versions"]["use"], "python")


class TransformTests(unittest.TestCase):
    def test_given_releases_fixture_when_transformed_then_knob_asset_pair_emitted(self):
        # arrange
        config = _load("llama.cpp.json")
        releases = _releases_fixture()
        # act
        stdout = _run_transform(config, releases, "ubuntu-x64")
        # assert
        lines = [line for line in stdout.splitlines() if line]
        self.assertEqual(len(lines), 1)
        pair = json.loads(lines[0])
        self.assertEqual(pair["version"], "b100")
        self.assertEqual(pair["url"], "https://example.com/ubuntu-x64.tar.gz")
        self.assertEqual(pair["sha256"], "a" * 64)
        self.assertEqual(pair["date"], "2025-08-01T00:00:00Z")

    def test_given_variant_assets_when_transformed_then_plain_asset_wins(self):
        # arrange
        config = _load("llama.cpp.json")
        releases = _releases_fixture()
        # act
        stdout = _run_transform(config, releases, "ubuntu-x64")
        # assert
        pair = json.loads(stdout.strip())
        self.assertNotIn("vulkan", pair["url"])
        self.assertNotEqual(pair["sha256"], "d" * 64)

    def test_given_asset_without_digest_when_transformed_then_pair_omits_sha256(self):
        # arrange
        config = _load("llama.cpp.json")
        releases = _releases_fixture()
        # act
        stdout = _run_transform(config, releases, "macos-arm64")
        # assert
        pair = json.loads(stdout.strip())
        self.assertEqual(pair["version"], "b99")
        self.assertNotIn("sha256", pair)

    def test_given_releases_without_matching_asset_when_transformed_then_skipped(self):
        # arrange
        config = _load("llama.cpp.json")
        releases = _releases_fixture()
        # act
        stdout = _run_transform(config, releases, "s390x")
        # assert
        self.assertEqual(stdout.strip(), "")

    def test_given_transform_output_when_parsed_then_valid_pairs(self):
        # arrange
        config = _load("llama.cpp.json")
        releases = _releases_fixture()
        stdout = _run_transform(config, releases, "ubuntu-x64")
        # act
        pairs = parse_pairs(stdout)
        # assert
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0].version, "b100")
        self.assertEqual(pairs[0].sha256, "a" * 64)


if __name__ == "__main__":
    unittest.main()