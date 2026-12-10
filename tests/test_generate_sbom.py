"""Exercise the SBOM guard without installing packages or accessing the cloud."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


GENERATOR = Path(__file__).resolve().parents[1] / "scripts/generate_sbom.py"


class SbomTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root = Path(workspace.name)
        self.generator = root / "scripts/generate_sbom.py"
        self.generator.parent.mkdir()
        shutil.copyfile(GENERATOR, self.generator)
        self.bom = root / "sbom.cdx.json"
        self.pyproject = root / "pyproject.toml"
        self.pyproject.write_text(
            '[build-system]\nrequires = ["setuptools>=77"]\n'
            '[project]\nname = "fixture"\nversion = "1.0"\n'
            '[project.optional-dependencies]\ncredentials = ["keyring>=25,<26"]\n'
        )
        deployment = root / "infrastructure/deployments/example"
        deployment.mkdir(parents=True)
        (deployment / "main.tf").touch()
        self.lock = deployment / ".terraform.lock.hcl"
        self.lock.write_text(
            'provider "registry.terraform.io/hashicorp/random" {\n'
            '  version     = "3.9.1"\n'
            '  constraints = "~> 3.9"\n'
            '}\n'
        )

    def run_generator(self, *args):
        return subprocess.run([sys.executable, self.generator, *args], capture_output=True, text=True)

    def test_requires_a_current_inventory(self):
        missing = self.run_generator("--check")
        self.assertEqual(missing.returncode, 1, missing.stderr)
        self.assertFalse(self.bom.exists())

        result = self.run_generator()
        self.assertEqual(result.returncode, 0, result.stderr)
        original = self.bom.read_bytes()
        regenerated = self.run_generator()
        self.assertEqual(regenerated.returncode, 0, regenerated.stderr)
        self.assertEqual(self.bom.read_bytes(), original)
        current = self.run_generator("--check")
        self.assertEqual(current.returncode, 0, current.stderr)

        inventory = json.loads(original)
        components = {component["name"]: component for component in inventory["components"]}
        self.assertEqual(components["random"]["version"], "3.9.1")
        self.assertEqual(components["keyring"]["scope"], "optional")
        self.assertNotIn("version", components["setuptools"])

        input_changes = (
            (self.lock, "3.9.1", "3.9.2"),
            (self.lock, "~> 3.9", ">= 3.9"),
            (self.pyproject, "25,<26", "26,<27"),
        )
        for manifest, old, new in input_changes:
            with self.subTest(manifest=manifest.name, change=new):
                contents = manifest.read_text()
                manifest.write_text(contents.replace(old, new))
                stale = self.run_generator("--check")
                self.assertEqual(stale.returncode, 1, stale.stderr)
                self.assertIn("missing or stale", stale.stderr)
                self.assertEqual(self.bom.read_bytes(), original)
                manifest.write_text(contents)

    def test_rejects_a_deployment_without_a_lock(self):
        self.lock.unlink()
        result = self.run_generator()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(".terraform.lock.hcl", result.stderr)
        self.assertFalse(self.bom.exists())
