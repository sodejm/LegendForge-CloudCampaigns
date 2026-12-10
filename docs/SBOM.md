# Software bill of materials

The [CycloneDX 1.6 SBOM](../sbom.cdx.json) inventories the Terraform provider
versions selected in each deployment's `.terraform.lock.hcl` and the Python
requirements declared in `pyproject.toml`. Each deployment links to its provider
components. A digest records each deployment's lockfile with normalized line
endings, including changes to Terraform's platform-specific checksum lists.

Run the generator from the repository root with Python 3.11 or later.

```bash
python3 scripts/generate_sbom.py
python3 scripts/generate_sbom.py --check
```

Commit the regenerated file with changes to the dependency inputs. The required
GitHub Actions job `pre-commit-gates` verifies the committed inventory on every
pull request targeting `main` and every push to `main`. It fails when the file
is missing, differs from the generated inventory, or has unreadable inputs.
The job repeats verification after Terraform initialization, which can rewrite
lockfiles when provider requirements change. Follow the [Terraform validation
guide](TERRAFORM_VALIDATION.md) to refresh and commit affected locks before
regenerating the SBOM.

The SBOM marks the project inventory incomplete. Python has no lockfile, so
the SBOM records declared requirement strings for the build, base package, and
extras, with resolved versions and indirect requirements left unspecified. All
Terraform modules currently come from this repository. Their provider
requirements are included in the root locks. The inventory excludes module
source trees, Terraform and CI tooling, cloud or guest operating system images,
Foundry and its add-ons, and software installed by cloud bootstrap scripts.
The verifier checks consistency with the manifests and lockfiles. Provenance
and vulnerability review are separate checks.
