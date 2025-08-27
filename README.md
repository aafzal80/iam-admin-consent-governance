# Admin-Consent Governance + Approval Bot (Entra ID + Microsoft Graph)

> **TL;DR (non-technical)**  
> I disabled self-service app permissions and enabled an admin approval workflow in Entra ID. A small Python bot scans for new app permissions and flags high-risk scopes (e.g., `Directory.ReadWrite.All`). When it finds one, it can automatically open a GitHub Issue. We keep screenshots, logs, and a compliance pack (NIST/ISO/CIS/SOC 2/PCI mappings) so an auditor can verify the control quickly.

**Outcomes**
- **Preventive:** End-user consent disabled; admin consent workflow enabled  
- **Detective:** Bot catches risky consents and raises tickets  
- **Evidence:** JSON snapshots + portal screenshots + (optional) audit CSVs  
- **Compliance:** Mapped to NIST SP 800-53 (AC-2/AC-3/AC-6…), ISO 27001 Annex A, CIS v8, SOC 2, PCI DSS

---

## Table of contents
- [Architecture (technical)](#architecture-technical)
- [Repo structure](#repo-structure)
- [Setup](#setup)
  - [1) Configure Entra ID (preventive)](#1-configure-entra-id-preventive)
  - [2) App registration for the bot](#2-app-registration-for-the-bot)
  - [3) Environment `.env`](#3-environment-env)
  - [4) Python env & deps](#4-python-env--deps)
- [Run](#run)
- [Evidence](#evidence)
- [Compliance pack](#compliance-pack)
- [Problems encountered → Resolutions](#problems-encountered--resolutions)
- [Incident case study (example)](#incident-case-study-example)
- [Metrics](#metrics)
- [Publish to GitHub](#publish-to-github)
- [Security & hygiene](#security--hygiene)

---

## Architecture (technical)

- **Entra ID**
  - **Enterprise applications → Consent and permissions**
  - **User consent:** **Disabled**
  - **Admin consent requests:** **Enabled** (reviewers + notifications)
- **Bot (Python, app-only Graph)**
  - Reads `/servicePrincipals` *(sorted locally by `createdDateTime`)*  
  - Reads `/oauth2PermissionGrants` *(tenant-wide consents)*  
  - Labels risk if scopes include:  
    `Directory.ReadWrite.All`, `RoleManagement.ReadWrite.Directory`,  
    `Group.ReadWrite.All`, `Policy.ReadWrite.ConditionalAccess`,  
    `Policy.ReadWrite.Authorization`, etc.  
  - Optional: creates GitHub Issues
- **Evidence**
  - JSON snapshots in `evidence/`
  - Screenshots in `evidence/screenshots/`
  - (Optional) Entra **Audit logs** / **Sign-in logs** CSVs

---

## Repo structure
```
iam-admin-consent-governance/
├─ src/
│  └─ consent_audit.py
├─ evidence/
│  └─ screenshots/
├─ compliance/
│  ├─ CONTROL-MAPPINGS.md
│  ├─ CONTROL-NARRATIVES.md
│  ├─ POLICY-Admin-Consent.md
│  ├─ PROCEDURE-Admin-Consent-Workflow.md
│  └─ EVIDENCE-CHECKLIST.md
├─ docs/
│  └─ SCREENSHOTS.md
├─ runbooks/
├─ data/
├─ .gitignore
├─ .env                # NOT committed
├─ requirements.txt
└─ README.md
```

---

## Setup

### 1) Configure Entra ID (preventive)
- **User consent:** set to **Do not allow user consent**  
- **Admin consent requests:** **Enable**, add reviewers, enable notifications

**Screenshots to capture** (save in `evidence/screenshots/`):
- `YYYY-MM-DD_user-consent-disabled.png`  
- `YYYY-MM-DD_admin-consent-workflow.png`

**Non-technical:** employees must request approval; no accidental high-risk app permissions.  
**Technical:** enforced least-privilege; approvals & notifications are auditable.

---

### 2) App registration for the bot
- Create **`ConsentGovBot`** (Single tenant)  
- **API permissions (Application):** `Application.Read.All`, `Directory.Read.All` → **Grant admin consent**  
- **Client secret:** create and copy its **Value**  
- From **Overview**, note **Tenant ID** + **Client ID**

**Screenshots:**  
`YYYY-MM-DD_app-overview.png`, `YYYY-MM-DD_api-permissions.png`, `YYYY-MM-DD_client-secret-created.png` *(mask value)*

---

### 3) Environment `.env`
```ini
TENANT_ID=<tenant guid>
CLIENT_ID=<app (client) id>
CLIENT_SECRET=<client secret VALUE>
GITHUB_REPO_OWNER=<github username>
GITHUB_REPO_NAME=iam-admin-consent-governance
GITHUB_TOKEN=<PAT; optional; leave empty for DRY RUN>
```
> `.env` is ignored by Git via `.gitignore`.

---

### 4) Python env & deps
**VS Code** → *Python: Create Environment* → **Venv** → choose `requirements.txt`  
**Or terminal:**
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## Run
Open `src/consent_audit.py` → **Run → Run Without Debugging** (Ctrl+F5)

**Output example**
```
[OK] GitHub token authenticated as: aafzal80
[OK] Repo reachable: aafzal80/iam-admin-consent-governance
Wrote evidence/consent-snapshot-2025-08-27T141203Z.json
Service principals: 142
OAuth2 grants: 19
High-risk consents: 1
Created issue: https://github.com/aafzal80/iam-admin-consent-governance/issues/12
```
> If `GITHUB_TOKEN` is blank, you’ll see **DRY RUN** lines instead of Issue creation.

---

## Evidence
- JSON snapshots in **`/evidence`**  
- Screenshots in **`/evidence/screenshots`**:
  - `YYYY-MM-DD_user-consent-disabled.png`
  - `YYYY-MM-DD_admin-consent-workflow.png`
  - `YYYY-MM-DD_app-overview.png`
  - `YYYY-MM-DD_api-permissions.png`
  - `YYYY-MM-DD_client-secret-created.png` *(mask value)*
  - `YYYY-MM-DD_bot-run-success.png`
  - *(Optional)* `YYYY-MM-DD_high-risk-issues.png`
- (Optional) CSVs from **Entra → Monitoring → Audit logs / Sign-in logs**

---

## Compliance pack
See `/compliance`:
- `CONTROL-MAPPINGS.md` — NIST/ISO/CIS/SOC 2/PCI alignment  
- `CONTROL-NARRATIVES.md` — purpose, implementation, testing, metrics, evidence  
- `POLICY-Admin-Consent.md` — formal policy statement  
- `PROCEDURE-Admin-Consent-Workflow.md` — how requests are processed  
- `EVIDENCE-CHECKLIST.md` — items to retain

---

## Problems encountered → Resolutions

### 1) PowerShell tried to “run” `.gitignore` patterns
**Symptom:** errors like `__pycache__ not recognized…`  
**Root cause:** pasting `.gitignore` lines into the terminal instead of saving a file.  
**Fix:** create `.gitignore` as a **text file** (VS Code → *New File* → `.gitignore`) with:
```gitignore
.venv/
*.pyc
__pycache__/
evidence/*.csv
evidence/*.json
.env
```

### 2) Graph **400 Bad Request** on `$orderby=createdDateTime`
**Root cause:** some Graph endpoints don’t support `$orderby` on that property.  
**Fix:** remove `$orderby`; **sort locally** in Python:
```python
sps = gget_all("/servicePrincipals?$top=200", token)
sps_sorted = sorted(sps, key=lambda sp: sp.get("createdDateTime",""), reverse=True)
```
**Why safe:** ISO timestamps sort correctly lexicographically.

### 3) GitHub **401 Bad credentials** creating Issues
**Root cause:** missing/invalid PAT, wrong header, or insufficient permissions.  
**Fixes:**  
- Use header `Authorization: token <PAT>` + `User-Agent`  
- Strip whitespace from PAT  
- Self-check before creating issues: `GET /user` and `GET /repos/{owner}/{repo}`  
**PAT scopes:**  
- Fine-grained: select this repo; **Issues: Read & Write**  
- Classic: **repo** (or **public_repo** if repo is public)  
**Fallback:** leave `GITHUB_TOKEN` empty → **DRY RUN** (no API calls)

---

## Incident case study (example)
**Finding:** Snapshot showed `consentType=AllPrincipals` with powerful scopes (e.g., `Directory.ReadWrite.All`, `RoleManagement.ReadWrite.Directory`, `Policy.ReadWrite.ConditionalAccess`).  
**Risk (non-technical):** app could change directory settings, roles, and Conditional Access if compromised.  
**Response (portal):** Entra → *Enterprise applications* → client app → **Permissions** → **Revoke admin consent**; re-grant **minimum** read scopes if justified.  
**Response (PowerShell):**
```powershell
Connect-MgGraph -Scopes Application.ReadWrite.All,Directory.ReadWrite.All
Remove-MgOauth2PermissionGrant -OAuth2PermissionGrantId "<GRANT_ID_FROM_SNAPSHOT>"
```
**Verification:** re-run bot → `High-risk consents: 0`  
**Evidence:** before/after snapshots + screenshots; close the GitHub Issue with remediation notes.

---

## Metrics
- **% consents via admin workflow:** target **100%**  
- **MTTD:** detection time for risky grant  
- **MTTR:** time to revoke/reduce the grant  
- **High-risk consents:** before → after trend

---

## Publish to GitHub
**VS Code UI (easiest)**
1. Source Control → **Initialize Repository**  
2. Commit: `Initial commit: consent governance + bot + compliance pack`  
3. **Publish Branch** → Public → repo name: `iam-admin-consent-governance`  
4. Confirm `.env` and `evidence/*.json` are **not** in GitHub (ignored)

**CLI (alternative)**
```powershell
git init
git add .
git commit -m "Initial commit: consent governance + bot + compliance pack"
git branch -M main
git remote add origin https://github.com/<YOU>/iam-admin-consent-governance.git
git push -u origin main
```

---

## Security & hygiene
- Never commit `.env` or evidence JSONs; rotate app secrets and PATs regularly.  
- Use a **test tenant** for demos that create high-risk grants.  
- Prefer **least privilege**; time-box approvals if high-risk scopes are unavoidable.

