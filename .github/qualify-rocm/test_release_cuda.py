#!/usr/bin/env python3
"""CPU-only regression tests for the Linux CUDA 12 release metadata."""

import argparse
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from release_assets import asset_name, check_dir, check_release, families
from release_notes import render


BRANCH = "master"
SHORT = "abc1234"
TAG = f"{BRANCH}-1106-{SHORT}"
REPO = "warmbroke/stable-diffusion.cpp"


class Cuda12ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.fams = families(BRANCH, SHORT)
        self.asset = asset_name(BRANCH, SHORT)

    def test_only_linux_cuda12_family(self):
        self.assertEqual(self.fams, {"cuda12-linux": [self.asset]})
        self.assertEqual(self.asset, f"sd-{BRANCH}-{SHORT}-ubuntu-cuda12-x64.tar.xz")

    def test_complete_release_keeps_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / self.asset).touch()
            with patch.dict(os.environ, {"GITHUB_OUTPUT": ""}), contextlib.redirect_stdout(io.StringIO()):
                check_dir(argparse.Namespace(dir=directory), self.fams)
            self.assertEqual({p.name for p in directory.iterdir()}, {self.asset})

    def test_missing_asset_refuses_to_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with patch.dict(os.environ, {"GITHUB_OUTPUT": ""}), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    check_dir(argparse.Namespace(dir=directory), self.fams)
            self.assertEqual(list(directory.iterdir()), [])

    def test_nightly_requires_asset_and_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = Path(tmp) / "names.txt"
            output = Path(tmp) / "output.txt"
            complete = {self.asset, "checksums.txt"}
            for missing in [None, "checksums.txt", self.asset]:
                with self.subTest(missing=missing):
                    names.write_text("\n".join(sorted(complete - {missing})) + "\n", encoding="utf-8")
                    output.write_text("", encoding="utf-8")
                    with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}), \
                            contextlib.redirect_stdout(io.StringIO()):
                        check_release(argparse.Namespace(
                            names_file=names, assets_json=None,
                            checksums_file=None, body_file=None), self.fams)
                    outputs = dict(line.split("=", 1) for line in
                                   output.read_text(encoding="utf-8").splitlines())
                    self.assertEqual(outputs["complete"], "true" if missing is None else "false")

    def test_release_notes_link_present_archive(self):
        notes = render(TAG, REPO, [self.asset, "checksums.txt"], "test")
        self.assertIn("<details open>", notes)
        self.assertIn("| CUDA 12 | Ubuntu 22.04 or newer |", notes)
        self.assertIn(f"https://github.com/{REPO}/releases/download/{TAG}/{self.asset}", notes)
        self.assertNotIn("**Not in this release**", notes)

    def test_release_notes_report_missing_archive_without_dead_link(self):
        notes = render(TAG, REPO, ["checksums.txt"], "test")
        self.assertIn("**Not in this release**", notes)
        self.assertIn("Linux CUDA 12 x64", notes)
        self.assertNotIn(self.asset, notes)


if __name__ == "__main__":
    unittest.main()
