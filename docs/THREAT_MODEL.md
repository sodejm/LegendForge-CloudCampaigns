# LegendForge-CloudCampaigns detailed threat-model baseline

## Status and scope

Source baseline: `d47bfa710330f4aab6cb743286b01ae9e5c79939`. Adoption: 2026-10-08.
The baseline includes two dependency-only commits newer than the commit from
which this document was drafted: `18fada7` updates CI security actions and
`d47bfa7` updates the GCP provider lockfile; both belong to the R-CI inventory
and T07 scope, not to the reviewed component evidence below.
Status: source-based initial model; independent human security review pending.
This model contains attack hypotheses, not validated vulnerability findings.
Existing canonical security documentation and stricter acceptance gates remain
applicable. Future changes must update this baseline rather than treating its
source revision as evidence for newer behavior.

Python planning/CLI and local credential wizard plus Terraform recipes for AWS, Azure, GCP and Hetzner. Recipes and local checks are not evidence of deployed isolation or permission correctness. Cloud apply, paid resources and live security validation need separately authorized execution.

## Assets, actors and assumptions

Assets: Cloud credentials and keyring references; Terraform plans/state/user-data; resource/account identities; deployment budget; wizard session token; generated infrastructure and operator machine.

Actors: Local operator; hostile browser page; local process; malicious configuration author; compromised provider/dependency/image; cloud principal with excessive permissions.

Assume an authorized operator, a trusted host and reviewed checkout. Treat input,
remote responses and imported content as untrusted. Repository access or a local
host administrator can bypass controls inside that same authority domain. Live
IAM, network controls, secret backend behavior and release protection require
operating evidence; they are not inferred from configuration files. Credentials,
private payloads and real identifiers must never be copied into this document.

## Components, data flows and trust boundaries

| Flow | Boundary and effective authority |
| --- | --- |
| Browser → loopback wizard → credential store | Session bearer token, Host and Origin guards protect a privileged local service; local processes remain a different threat. |
| Foundry Store API → CatalogAdapter → wizard/CLI → browser | Live remote boundary in `src/legendforge/catalog.py`: bounded HTTPS GETs to two allowlisted endpoints on `www.foundryvtt.store` return untrusted JSON/HTML metadata that is size-limited, schema-checked and text-normalized before the wizard serves it to the browser; authentic transport does not make remote content trusted. |
| CLI → plan/config → Terraform provider → cloud account | **Proposed, not supported.** The CLI intentionally has no apply command and no production code constructs a `DeploymentPlan`; Terraform roots run only under an operator with separate authorization. If connected, untrusted values and provider execution can gain resource creation and billing authority. |
| Credential reference → OS backend → provider invocation | **Proposed, not supported.** The OS keyring boundary at `src/legendforge/credentials.py` is implemented; no production call site reads credentials back for a provider. Only intended recipients should receive credential material; repr redaction does not remove memory or state exposure. |
| Player/operator → DNS/ingress → Foundry runtime | Deployed boundary documented in ARCHITECTURE.md: a provider load balancer or Cloudflare Tunnel fronts the Foundry host. Ingress rules and tunnel tokens are per-provider recipe behavior whose live effectiveness is unverified. |
| Foundry runtime → campaign data, secrets, database, backups, monitoring | Deployed data paths documented in ARCHITECTURE.md: provider-specific persistence, cloud-native secret stores, managed databases and backup paths with differing durability guarantees (Azure lacks application-data backup). |

```mermaid
flowchart LR
  O[Operator browser] --> W[Loopback wizard with session token]
  F[Foundry Store API] --> A[CatalogAdapter]
  A --> W
  W --> P[Validated immutable deployment plan - proposed]
  P --> T[Terraform and deployment scripts - operator-run only]
  T --> S[Backend state and credentials]
  T --> C[Cloud account and billable resources]
  R[Repository dependencies and CI] --> T
  U[Players and operators] --> D[DNS and ingress]
  D --> FR[Deployed Foundry runtime]
  FR --> DA[Campaign data, secrets, database, backups, monitoring]
```

The plan-to-Terraform connection is a supported path only as manual operator
execution; automated CLI apply remains proposed. The deployed-runtime rows
extend the model to the hosted service described in ARCHITECTURE.md; their
evidence is configuration-level, not live operation.

The flow table defines the project-specific boundaries behind this overview.
Authentication of an upstream service does not make its content trusted. Review
the effective filesystem path, subprocess arguments, network recipient, cloud
account and credential recipient rather than only their user-supplied labels.

## Implementation evidence inventory

- `src/legendforge/wizard.py`: inspect at the baseline revision; evidence scope is limited to this component.
- `src/legendforge/catalog.py`: inspect at the baseline revision; evidence scope is limited to this component.
- `src/legendforge/credentials.py`: inspect at the baseline revision; evidence scope is limited to this component.
- `infrastructure/deployments`: inspect at the baseline revision; evidence scope is limited to this component.
- `infrastructure/modules`: inspect at the baseline revision; the active deployment roots delegate IAM, networking, secrets, storage, databases, compute and load balancing to these local modules, so T03–T05 evidence must include the referenced modules rather than the deployment roots alone. Evidence scope is limited to the modules each active root consumes.
- `AGENTS.md`: inspect at the baseline revision; evidence scope is limited to this component.

## Threat register and prioritization

Impact High means private-data/credential exposure, authority escalation, material
integrity loss or substantial operational harm. Medium means bounded disclosure,
misleading results or recoverable disruption. Likelihood Medium means an exposed
or routinely supplied input could reach the boundary; Low needs stronger local
access or multiple prerequisites. P1 requires review/remediation or explicit human
risk acceptance before the affected capability is released; P2 requires scheduled
hardening and validation before expanding exposure. These are qualitative planning
priorities, not CVSS scores or proof of exploitability.

For every entry below, the human accountable owner is **maintainer/security
reviewer, assignment pending**. Triage within 30 days of adoption; complete P1
validation before the affected release/capability expansion and schedule P2 within
90 days. Existing controls do not close the hypothesis without validation.

### T01: Wizard cross-origin abuse

- Attack path / prerequisite: A malicious website submits credentials or triggers privileged local operations.
- Inherent impact: High; likelihood: Medium; priority: P1.
- Existing evidence / limitation: wizard.py binds loopback ephemeral port, checks Host/Origin and compares random session bearer tokens.
- Proposed mitigation and validation: Test missing/mismatched token, Origin and Host, DNS rebinding and unsupported methods; do not equate loopback with authentication.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T02: Secret backend downgrade

- Attack path / prerequisite: Missing secure backend silently falls back to plaintext credential storage.
- Inherent impact: High; likelihood: Medium; priority: P1.
- Existing evidence / limitation: credentials.py allowlists supported keyring backends and uses redacted/nonpickleable Secret values.
- Proposed mitigation and validation: Test unavailable or unexpected backend failures; confirm no plaintext fallback and no credential-bearing exception output.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T02.1: Malicious catalog content

- Attack path / prerequisite: The Foundry Store service, its network path or a page of its results returns crafted JSON/HTML metadata, inconsistent pagination or oversized responses that reach the wizard and operator browser.
- Inherent impact: Medium; likelihood: Medium; priority: P2.
- Existing evidence / limitation: catalog.py allowlists two endpoints, disables redirects, requires JSON content type, bounds responses at 4 MiB, checks pagination consistency, restricts identifiers and strips markup to plain text; CatalogError payloads never include remote bodies.
- Proposed mitigation and validation: Test malformed/oversized responses, unexpected content types, redirect and endpoint abuse, inconsistent or cyclic pagination and HTML/script payloads; confirm remote text cannot execute in the wizard page.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T03: Plan/state disclosure

- Attack path / prerequisite: Terraform state, plans or user-data expose secrets through Git, logs or artifacts.
- Inherent impact: High; likelihood: Medium; priority: P1.
- Existing evidence / limitation: Credential references reduce direct handling; Terraform files remain sensitive operational assets.
- Proposed mitigation and validation: Inventory each provider state/backend and secret sink; require encryption, restricted access and retention before live use.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T04: Excessive cloud authority

- Attack path / prerequisite: A plan targets the wrong account/project or creates broad network access; on the deployed service, the public ingress (load balancer or Cloudflare Tunnel) is abused to reach the Foundry runtime or its administrative paths.
- Inherent impact: High; likelihood: Medium; priority: P1.
- Existing evidence / limitation: Recipes exist for multiple providers; actual IAM/firewall effectiveness is unverified. ARCHITECTURE.md documents per-provider ingress (provider load balancer or Cloudflare Tunnel; GCP Cloud Armor in preview); no live rule set is validated by this model.
- Proposed mitigation and validation: Review exact account/project, least-privilege role and inbound rules in the plan; test policy and deployment separately. For the runtime boundary, validate hostname/DNS binding, tunnel token handling and ingress rule scope per provider before exposure.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T05: Cost/availability abuse

- Attack path / prerequisite: Repeated applies or expensive defaults create budget loss or outage.
- Inherent impact: High; likelihood: Medium; priority: P1.
- Existing evidence / limitation: Planning is distinct from authorization to apply.
- Proposed mitigation and validation: Require explicit cost/account approval, budget alerts and verified teardown; record deletion dependencies and backups.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T06: Acknowledgment drift

- Attack path / prerequisite: Operator approves one plan but later config/session executes another.
- Inherent impact: High; likelihood: Low; priority: P2.
- Existing evidence / limitation: wizard.py contains immutable acknowledgment handling.
- Proposed mitigation and validation: Test mutation after acknowledgment and replay; bind execution evidence to exact plan/config digest and human decision.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T07: Build or dependency compromise

- Attack path / prerequisite: A compromised dependency, image or workflow obtains developer or release authority.
- Inherent impact: High; likelihood: Medium; priority: P1.
- Existing control and evidence: The required `pre-commit-gates` job checks the [CycloneDX SBOM](SBOM.md) against the Terraform provider locks and Python dependency declarations. Pull request inputs are read by a job with read-only repository permissions. The inventory documents its coverage limits.
- Proposed mitigation and validation: Review dependency changes, inventory CI tooling and deployed images, scan for known issues, and verify the provenance of the exact release artifacts.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

### T08: Incident recovery failure

- Attack path / prerequisite: Credentials, campaign data or service availability cannot be recovered after compromise or accidental change; provider-specific gaps (retained volumes not
reattached to replacements, Azure's ephemeral data path, unarchived Hetzner
volumes) turn a routine replacement into data loss.
- Inherent impact: High; likelihood: Low; priority: P2.
- Existing evidence / limitation: Operational checkpoints preserve code history; data and credential recovery require separate procedures. ARCHITECTURE.md documents per-provider persistence and backup behavior, including the absence of Azure application-data backup.
- Proposed mitigation and validation: Human owner must document detection signals, restricted incident evidence, credential revocation, backups and a disposable restore exercise per provider; verify the documented recovery path for each supported deployment root.
- Residual risk / status: unverified; human review and evidence pending. Retain
  this entry until a reviewer records outcome, exact revision and remaining risk.

## STRIDE and privacy coverage

| Category | Review obligation |
| --- | --- |
| Spoofing | Verify user/service/endpoint identity and binding to effective resource; reject stale/replayed authorization. |
| Tampering | Protect source, state, imported records and generated artifacts; test races and malformed input. |
| Repudiation | Record bounded, redacted action and review evidence with revision and actor; protect audit access. |
| Information disclosure | Trace secrets/private data through storage, logs, exports, backups and external recipients. |
| Denial of service | Bound input size, concurrency, retries and time; test dependency failure and recovery. |
| Elevation of privilege | Inventory tool/subprocess, filesystem, cloud and release privileges; deny unauthorized capability expansion. |
| Privacy | Confirm purpose, consent, minimization, retention/deletion and provider handling before real private data use. |

These obligations apply to each flow above. A component without a given surface
must record why the control is inapplicable; absence of evidence is not a pass.

## Security operations and open questions

Before real deployment or expanded capability, assign named human owners and
confirm effective identity/IAM, endpoint and network exposure, secret storage and
rotation, private-data lifecycle, dependency provenance, release authority and
resource limits. Record deployment/version-specific evidence and unresolved gaps.
Define redacted detection signals for rejected authorization, unexpected endpoint
changes, repeated parse failures and resource exhaustion where applicable. Keep
incident evidence access restricted. Document credential revocation, containment,
recovery owner, backups and restore validation; do not execute live destructive
or paid operations without their existing authorization.

Validate threats with synthetic negative tests and bounded local fixtures first;
use authorized integration/live checks only where needed and identify their
actual operating scope. A passing static/local test does not establish hosted,
packaged, cloud or physical-device assurance. Security findings discovered during
validation need reproducible evidence and separate tracked remediation.

## Maintenance and human acceptance

Update this model alongside changes to any listed asset, flow, recipient,
permission, parser, dependency, build or deployment assumption. Review at each
release and quarterly; record next review date when a human accepts the baseline.
Use [Engineering review policy](ENGINEERING_REVIEW.md) for reference frameworks,
checkpoint commits and exact-revision approval, and
[Review coverage](security/REVIEW_COVERAGE.md) for the outstanding retroactive
inventory. Human reviewer/date/accepted revision: **pending**. No residual risk is
accepted by this initial document.
