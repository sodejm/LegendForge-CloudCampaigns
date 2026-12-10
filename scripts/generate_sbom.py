#!/usr/bin/env python3
"""Generate or verify the repository's CycloneDX dependency inventory."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
BOM_PATH = "sbom.cdx.json"
PROVIDER_BLOCK = re.compile(r'^provider "([\w.-]+/[\w-]+/[\w-]+)" \{\n(.*?)^}', re.M | re.S)
PROVIDER_VERSION = re.compile(r'^  version += "([0-9]+\.[0-9]+\.[0-9]+[\w.+-]*)"$', re.M)
PACKAGE_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?")


def property_entry(name, value):
    return {"name": f"legendforge:{name}", "value": value}


def terraform_inventory(root):
    deployments = root / "infrastructure/deployments"
    configuration_files = (*deployments.glob("*/*.tf"), *deployments.glob("*/*.tf.json"))
    deployment_dirs = sorted({path.parent for path in configuration_files})
    if not deployment_dirs:
        raise ValueError("No Terraform deployment roots found")

    components = {}
    dependencies = []
    for directory in deployment_dirs:
        relative_dir = directory.relative_to(root).as_posix()
        lock_path = directory / ".terraform.lock.hcl"
        lock_text = lock_path.read_text(encoding="utf-8")
        providers = PROVIDER_BLOCK.findall(lock_text)
        remaining = PROVIDER_BLOCK.sub("", lock_text)
        if not providers or any(line.strip() and not line.startswith("#") for line in remaining.splitlines()):
            raise ValueError(f"Expected canonical Terraform provider lock entries in {relative_dir}")

        deployment_ref = f"terraform-deployment:{relative_dir}"
        components[deployment_ref] = {
            "type": "application",
            "bom-ref": deployment_ref,
            "name": directory.name,
            "properties": [
                property_entry("terraform:lockfile", f"{relative_dir}/.terraform.lock.hcl"),
                property_entry("terraform:lockfile:sha256", hashlib.sha256(lock_text.encode("utf-8")).hexdigest()),
            ],
        }
        provider_refs = []
        addresses = set()
        for address, block in providers:
            versions = PROVIDER_VERSION.findall(block)
            if len(versions) != 1 or address in addresses:
                raise ValueError(f"Expected one locked version for {address} in {relative_dir}")
            addresses.add(address)
            version = versions[0]
            provider_ref = f"terraform-provider:{address}@{version}"
            registry, namespace, name = address.split("/")
            component = {
                "type": "library",
                "bom-ref": provider_ref,
                "group": namespace,
                "name": name,
                "version": version,
                "properties": [property_entry("terraform:provider-address", address)],
            }
            if registry == "registry.terraform.io":
                component["externalReferences"] = [
                    {"type": "website", "url": f"https://{registry}/providers/{namespace}/{name}/{version}"}
                ]
            components[provider_ref] = component
            provider_refs.append(provider_ref)
        dependencies.append({"ref": deployment_ref, "dependsOn": sorted(provider_refs)})
    return components, dependencies


def python_inventory(pyproject):
    project = pyproject["project"]
    if set(project.get("dynamic", [])) & {"version", "dependencies", "optional-dependencies"}:
        raise ValueError("The SBOM generator requires static Python project metadata")

    requirement_groups = {
        "build-system": pyproject["build-system"]["requires"],
        "runtime": project.get("dependencies", []),
    }
    requirement_groups.update(
        (f"extra:{extra}", requirements)
        for extra, requirements in project.get("optional-dependencies", {}).items()
    )
    components = {}
    for group, requirements in sorted(requirement_groups.items()):
        for requirement in sorted(requirements):
            match = PACKAGE_NAME.match(requirement.lstrip())
            if match is None:
                raise ValueError(f"Expected a named Python requirement in {group}")
            name = re.sub(r"[-_.]+", "-", match[0]).lower()
            ref = f"python-requirement:{name}"
            component = components.setdefault(ref, {
                "type": "library", "bom-ref": ref, "name": name, "purl": f"pkg:pypi/{name}",
                "scope": "optional", "properties": [],
            })
            if group in {"runtime", "build-system"}:
                component.pop("scope", None)
            component["properties"].append(property_entry(f"python:{group}", requirement))
    return components


def build_bom(root):
    with (root / "pyproject.toml").open("rb") as stream:
        pyproject = tomllib.load(stream)
    project = pyproject["project"]
    project_name = project["name"]
    project_ref = f"project:{project_name}"
    terraform_components, deployments = terraform_inventory(root)
    python_components = python_inventory(pyproject)
    components = terraform_components | python_components
    project_dependencies = sorted([*python_components, *(deployment["ref"] for deployment in deployments)])

    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {"component": {
            "type": "application",
            "bom-ref": project_ref,
            "name": project_name,
            "version": project["version"],
        }},
        "components": [components[ref] for ref in sorted(components)],
        "dependencies": [
            {"ref": project_ref, "dependsOn": project_dependencies},
            *deployments,
        ],
        "compositions": [{"aggregate": "incomplete", "assemblies": [project_ref]}],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the committed SBOM is missing or stale")
    args = parser.parse_args()
    try:
        generated = (json.dumps(build_bom(ROOT), indent=2) + "\n").encode("utf-8")
        output = ROOT / BOM_PATH
        if not args.check:
            output.write_bytes(generated)
        elif not output.is_file() or output.read_text(encoding="utf-8").encode("utf-8") != generated:
            print(f"{BOM_PATH} is missing or stale. Run python3 scripts/generate_sbom.py.", file=sys.stderr)
            return 1
    except (OSError, ValueError, KeyError) as error:
        print(f"Unable to generate the CycloneDX SBOM: {error}", file=sys.stderr)
        return 1
    print(f"{BOM_PATH} {'is current' if args.check else 'generated'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
