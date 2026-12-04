#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright 2026 Nitrux Latinoamericana S.C. <hello@nxos.org>

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPOSITORY = Path(__file__).resolve().parents[2]


class EfiSigningTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.images, self.tools = self.root / "images", self.root / "tools"
        self.images.mkdir()
        self.tools.mkdir()
        self.trace = self.root / "trace"
        for name in ["key", "certificate"]:
            (self.root / name).write_text("disposable test placeholder")
        scripts = {
            "sbsign": '''#!/bin/sh
set -eu
printf 'sign\\n' >> "$TRACE"
while [ "$#" -gt 0 ]; do
 case "$1" in
  --key|--cert) shift 2 ;;
  --output) output=$2; shift 2 ;;
  *) input=$1; shift ;;
 esac
done
cp "$input" "$output"
''',
            "sbverify": '''#!/bin/sh
printf 'verify\\n' >> "$TRACE"
exit "${VERIFY_RESULT:-0}"
''',
        }
        for name, content in scripts.items():
            tool = self.tools / name
            tool.write_text(content)
            tool.chmod(0o755)
        self.environment = os.environ.copy()
        self.environment.update(PATH=str(self.tools) + ":" + self.environment["PATH"], TRACE=str(self.trace))

    def tearDown(self):
        self.temporary.cleanup()

    def sign(self):
        return subprocess.run(["sh", str(REPOSITORY / "debian/sign-efi-images"), str(self.images),
                               str(self.root / "signed"), str(self.root / "key"), str(self.root / "certificate")],
                              capture_output=True, text=True, env=self.environment)

    def test_every_image_is_verified_immediately_after_signing(self):
        for image in ["grubx64.efi", "gcdx64.efi"]:
            (self.images / image).write_bytes(b"test EFI image")
        result = self.sign()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.trace.read_text().splitlines(), ["sign", "verify", "sign", "verify"])

    def test_verification_failure_stops_the_build(self):
        for image in ["first.efi", "second.efi"]:
            (self.images / image).write_bytes(b"test EFI image")
        self.environment["VERIFY_RESULT"] = "1"
        self.assertNotEqual(self.sign().returncode, 0)
        self.assertEqual(self.trace.read_text().splitlines(), ["sign", "verify"])

    def test_empty_image_directory_is_rejected(self):
        self.assertNotEqual(self.sign().returncode, 0)

    def test_sbat_generation_matches_debian(self):
        for name in ["nitrux", "debian"]:
            template = (REPOSITORY / f"debian/sbat.{name}.csv.in").read_text()
            self.assertIn("\ngrub,7,", template)
        self.assertIn("\ngrub.nitrux,1,", (REPOSITORY / "debian/sbat.nitrux.csv.in").read_text())


if __name__ == "__main__":
    unittest.main()
