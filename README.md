# Admin-Consent Governance + Approval Bot (Entra ID + Microsoft Graph)

## Summary (non-technical)
We disabled self-service app permissions and enabled an admin approval workflow in Entra ID. A small Python bot scans for new app permissions and flags high-risk scopes (e.g., `Directory.ReadWrite.All`). If it finds one, it automatically opens a GitHub Issue. We keep screenshots, logs, and a compliance pack (NIST/ISO/CIS/SOC 2/PCI mappings) so an auditor can verify the control quickly.

**Outcomes**
- Preventive: End-user consent disabled; admin consent workflow enabled
- Detective: Bot catches risky consents and raises tickets
- Evidence: JSON snapshots + portal screenshots + (optional) audit CSVs
- Compliance: Control mapped to NIST SP 800-53 (AC-2/AC-3/AC-6…), ISO 27001 Annex A, CIS v8, SOC 2, PCI DSS

---

## Architecture (technical)
- **Entra ID**
  - `Enterprise applications → Consent and permissions`
  - *User consent:* **Disabled**
  - *Admin consent requests:* **Enabled** (reviewers + notifications)
- **Bot (Python, app-only Graph)**
  - `/servicePrincipals` *(sorted locally by `createdDateTime`)*
  - `/oauth2PermissionGrants` *(tenant-wide consents)*
  - Risk labels if scopes include: `Directory.ReadWrite.All`, `RoleManagement.ReadWrite.Directory`, `Group.ReadWrite.All`, `Policy.ReadWrite.ConditionalAccess`, `Policy.ReadWrite.Authorization`, etc.
  - Optional: creates GitHub Issues
- **Evidence**
  - JSON: `evidence/consent-snapshot-*.json`
  - Screenshots in `evidence/screenshots/`
  - (Optional) Entra `Audit logs` and `Sign-in logs` CSVs

---

## Setup

### 1) Configure Entra ID (preventive)
- **User consent:** set to **Do not allow user consent**
- **Admin consent requests:** **Enable**, add reviewers, enable notifications

Screenshots to capture:
- `YYYY-MM-DD_user-consent-disabled.png`
- `YYYY-MM-DD_admin-consent-workflow.png`

### 2) App registration for the bot (`ConsentGovBot`)
- **App permissions (Graph / Application)**: `Application.Read.All`, `Directory.Read.All`
- Click **Grant admin consent**
- **Client secret:** create and copy its **Value**
- Record **Tenant ID** and **Client ID** from *Overview*

### 3) Environment (`.env`)
TENANT_ID=<tenant guid>
CLIENT_ID=<app (client) id>
CLIENT_SECRET=<client secret VALUE>
GITHUB_REPO_OWNER=<github username>
GITHUB_REPO_NAME=iam-admin-consent-governance
GITHUB_TOKEN=<PAT; optional; leave empty for DRY RUN>

> `.env` is ignored by Git via `.gitignore`.

### 4) Python env & deps
- VS Code → **Python: Create Environment** → Venv → choose `requirements.txt`
- Or terminal:
py -m venv .venv
..venv\Scripts\Activate.ps1
pip install -r requirements.txt

---

## Run
- Open `src/consent_audit.py` in VS Code → **Run → Run Without Debugging** (Ctrl+F5)
- Output example:

[OK] GitHub token authenticated as: aafzal80
[OK] Repo reachable: aafzal80/iam-admin-consent-governance
Wrote evidence/consent-snapshot-2025-08-27T141203Z.json
Service principals: 142
OAuth2 grants: 19
High-risk consents: 1
Created issue: https://github.com/aafzal80/iam-admin-consent-governance/issues/12

> If `GITHUB_TOKEN` is blank, you’ll see “DRY RUN” lines instead of Issue creation.

---

## Evidence
- JSON snapshots in `/evidence`
- Screenshots in `/evidence/screenshots`:
  - `YYYY-MM-DD_user-consent-disabled.png`
  - `YYYY-MM-DD_admin-consent-workflow.png`
  - `YYYY-MM-DD_app-overview.png`
  - `YYYY-MM-DD_api-permissions.png`
  - `YYYY-MM-DD_client-secret-created.png` *(mask value)*
  - `YYYY-MM-DD_bot-run-success.png`
  - *(Optional)* `YYYY-MM-DD_high-risk-issues.png`
- (Optional) CSVs from **Entra → Monitoring → Audit logs / Sign-in logs**

---

## Compliance Pack
See `/compliance`:
- `CONTROL-MAPPINGS.md` — NIST/ISO/CIS/SOC 2/PCI alignment
- `CONTROL-NARRATIVES.md` — purpose, implementation, testing, metrics, evidence
- `POLICY-Admin-Consent.md` — formal policy statement
- `PROCEDURE-Admin-Consent-Workflow.md` — how requests are processed
- `EVIDENCE-CHECKLIST.md` — items to retain

---

## Problems encountered → Resolutions (root cause + fix)

### 1) **PowerShell tried to “run” `.gitignore` patterns**
- **Symptom:** Errors like `__pycache__ not recognized as a cmdlet...`
- **Root cause:** Pasting `.gitignore` lines into the terminal instead of saving them to a file.
- **Fix:** Create `.gitignore` *as a text file* (VS Code → New File → `.gitignore`) and paste:
.venv/
.pyc
pycache/
evidence/.csv
evidence/*.json
.env
- **Lesson learned:** `.gitignore` is configuration, not a command.

### 2) **Graph 400 Bad Request** on `$orderby=createdDateTime`
- **Symptom:** `GET /servicePrincipals?$orderby=createdDateTime%20desc` returned 400.
- **Root cause:** Some Graph endpoints don’t support `$orderby` on certain properties.
- **Fix:** Remove `$orderby` and **sort locally** in Python:
```python
sps = gget_all("/servicePrincipals?$top=200", token)
sps_sorted = sorted(sps, key=lambda sp: sp.get("createdDateTime",""), reverse=True)
Why safe: ISO timestamps sort correctly lexicographically; results are identical.

3) GitHub 401 Bad credentials creating Issues

Symptom: 401 Unauthorized from POST /repos/.../issues.

Root cause: Token missing/invalid, wrong header, or insufficient permissions.

Fixes applied in code:

Use header Authorization: token <PAT> and add User-Agent.

Trim whitespace: GITHUB_TOKEN = GITHUB_TOKEN.strip().

Add a self-check: GET /user and GET /repos/{owner}/{repo} before creating issues (prints clear guidance).

PAT requirements:

Fine-grained PAT: select this repo; Issues: Read & Write

Classic PAT: repo (or public_repo if public)

Fallback: Leave GITHUB_TOKEN blank → DRY RUN (no API calls).
Incident case study (example you can discuss)

Finding: Snapshot contained a tenant-wide grant (consentType=AllPrincipals) with powerful scopes including:
Directory.ReadWrite.All, RoleManagement.ReadWrite.Directory, Group.ReadWrite.All, Policy.ReadWrite.ConditionalAccess, Policy.ReadWrite.Authorization, etc.

Risk (non-technical): The app could change directory settings, roles, and Conditional Access if compromised.

Response (portal quick fix):

Entra → Enterprise applications → open the client app

Permissions / Admin consent → Revoke admin consent

Re-grant minimum read scopes only if justified

Response (PowerShell precise fix):
Connect-MgGraph -Scopes Application.ReadWrite.All,Directory.ReadWrite.All
Remove-MgOauth2PermissionGrant -OAuth2PermissionGrantId "<GRANT_ID_FROM_SNAPSHOT>"
Verification: Re-run bot → High-risk consents: 0
Evidence: Keep “before” and “after” snapshots + portal screenshots; close the GitHub Issue with a remediation note.
Metrics (report in README or release notes)

% consents via admin workflow: target 100%

MTTD: Detection time for risky grant

MTTR: Time to revoke/reduce the grant

High-risk consents: before → after trend
How to talk about this (stakeholder-ready)

Non-technical: “We blocked self-service app permissions, require admin approval, and continuously monitor for risky permissions. When the bot detected an unsafe grant, we removed it and confirmed the environment is clean.”

Technical: “Preventive control via Entra consent settings; detective control via Graph inventory of oauth2PermissionGrants with risk labeling; response via portal or Graph PowerShell; validated by a second scan; evidence retained.”
Runbook (operators)

Weekly: review Admin consent requests and the latest consent-snapshot-*.json

Monthly: update metrics and confirm High-risk consents = 0

Token hygiene: rotate PAT and app secret as per policy

---

# 4) Publish from VS Code (quick)

- Source Control → **Initialize Repository** → **Commit**  
- **Publish Branch** → Public → name: `iam-admin-consent-governance`  
- Confirm `.env` and `evidence/*.json` are **not** in GitHub (ignored)

---

If you want, I can also add a tiny **GitHub Actions workflow** that runs the bot nightly in **DRY RUN** and uploads the `evidence/` file as an artifact (and later move it to keyless OIDC when you’re ready).
::contentReference[oaicite:0]{index=0}

