# src/consent_audit.py
# Admin-consent governance bot with robust GitHub token check and better error messages.

import os
import json
import time
import requests
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()  # load .env from project root

# ── Environment ────────────────────────────────────────────────────────────────
TENANT_ID = os.getenv("TENANT_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")

GITHUB_REPO_OWNER = os.getenv("GITHUB_REPO_OWNER")
GITHUB_REPO_NAME  = os.getenv("GITHUB_REPO_NAME")
GITHUB_TOKEN      = os.getenv("GITHUB_TOKEN")
if GITHUB_TOKEN:
    GITHUB_TOKEN = GITHUB_TOKEN.strip()  # remove stray spaces/newlines

AUTH_URL = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"
GRAPH    = "https://graph.microsoft.com/v1.0"
GITHUB   = "https://api.github.com"


# ── Helpers ───────────────────────────────────────────────────────────────────
def require_env(var: str) -> str:
    v = os.getenv(var)
    if not v:
        raise SystemExit(f"Missing {var}. Open .env and fill it in.")
    return v


def get_app_token(scope: str = "https://graph.microsoft.com/.default") -> str:
    """Client credentials flow for Microsoft Graph."""
    require_env("TENANT_ID"); require_env("CLIENT_ID"); require_env("CLIENT_SECRET")
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "client_credentials",
        "scope": scope,
    }
    r = requests.post(AUTH_URL, data=data, timeout=30)
    if r.status_code >= 400:
        print("Token error:", r.status_code, r.text)
        r.raise_for_status()
    return r.json()["access_token"]


def gget_all(path: str, token: str, max_pages: int = 50) -> list:
    """
    Microsoft Graph GET helper with pagination + simple throttling backoff.
    Avoids $orderby problems by letting us sort locally later.
    """
    items, url = [], GRAPH + path
    headers = {"Authorization": f"Bearer {token}"}
    pages = 0
    while url and pages < max_pages:
        r = requests.get(url, headers=headers, timeout=30)
        if r.status_code == 429:
            wait_s = int(r.headers.get("Retry-After", "2"))
            print(f"Throttled by Graph (429). Sleeping {wait_s}s…")
            time.sleep(wait_s)
            continue
        if r.status_code >= 400:
            print("Graph error:", r.status_code, r.text)
            r.raise_for_status()
        data = r.json()
        items.extend(data.get("value", []))
        url = data.get("@odata.nextLink")
        pages += 1
    return items


def label_risk(scope_string: str) -> str:
    """Tiny risk model for well-known powerful Graph scopes."""
    if not scope_string:
        return "review"
    risky = {
        "Directory.ReadWrite.All",
        "Application.ReadWrite.All",
        "User.ReadWrite.All",
        "Group.ReadWrite.All",
        "RoleManagement.ReadWrite.Directory",
    }
    scopes = {s.strip() for s in scope_string.split() if s.strip()}
    return "high-risk" if risky.intersection(scopes) else "review"


# ── GitHub helpers ────────────────────────────────────────────────────────────
def gh_headers():
    if not GITHUB_TOKEN:
        # No token → DRY RUN mode
        return {"Accept": "application/vnd.github+json", "User-Agent": "consent-gov-bot/1.0"}
    return {
        "Authorization": f"token {GITHUB_TOKEN}",   # canonical format for PATs
        "Accept": "application/vnd.github+json",
        "User-Agent": "consent-gov-bot/1.0",
    }


def check_github_access():
    """
    Light self-check: verifies the token is valid and can read the target repo.
    Gives actionable messages if something is wrong.
    """
    if not GITHUB_TOKEN:
        print("[INFO] GITHUB_TOKEN not set → DRY RUN mode (no issues will be created).")
        return

    # 1) Who am I?
    r = requests.get(f"{GITHUB}/user", headers=gh_headers(), timeout=30)
    if r.status_code == 401:
        print("\n[ERROR] GitHub says: 401 Bad credentials.")
        print("• Make a new Personal Access Token (fine-grained with Issues: Read & Write, or classic with repo/public_repo).")
        print("• Paste it into GITHUB_TOKEN in .env (no quotes, no spaces).")
        r.raise_for_status()
    if r.status_code >= 400:
        print("GitHub /user error:", r.status_code, r.text)
        r.raise_for_status()
    me = r.json().get("login", "<unknown>")
    print(f"[OK] GitHub token authenticated as: {me}")

    # 2) Can I see the repo?
    repo_url = f"{GITHUB}/repos/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}"
    r = requests.get(repo_url, headers=gh_headers(), timeout=30)
    if r.status_code == 404:
        print(f"\n[ERROR] Repo not found or token lacks access: {GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}")
        print("• Double-check GITHUB_REPO_OWNER and GITHUB_REPO_NAME in .env")
        print("• If repo is private, ensure the token has access to it (fine-grained: repo selected; classic: repo scope).")
        r.raise_for_status()
    if r.status_code >= 400:
        print("GitHub /repos error:", r.status_code, r.text)
        r.raise_for_status()
    print(f"[OK] Repo reachable: {GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}")


def create_issue(title: str, body: str, labels=None):
    """Create a GitHub issue, or print a DRY RUN message if no token."""
    if not GITHUB_TOKEN:
        print("[DRY RUN] Would create issue:", title)
        return
    url = f"{GITHUB}/repos/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/issues"
    payload = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels
    r = requests.post(url, headers=gh_headers(), json=payload, timeout=30)
    if r.status_code == 401:
        print("\n[ERROR] GitHub returned 401 Unauthorized while creating an issue.")
        print("• Your PAT may be invalid/expired, missing repo access, or lacking Issues: Read & Write.")
        print("• Recreate the token and update GITHUB_TOKEN in .env (no quotes).")
        print("Response:", r.text)
        r.raise_for_status()
    if r.status_code == 403:
        print("\n[ERROR] 403 Forbidden. If your repo is in an org with SSO, authorize the PAT for the org.")
        print("Response:", r.text)
        r.raise_for_status()
    if r.status_code >= 400:
        print("GitHub issue error:", r.status_code, r.text)
        r.raise_for_status()
    print("Created issue:", r.json().get("html_url"))


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    # Optional GitHub self-check (safe & fast)
    check_github_access()

    # Graph read
    os.makedirs("evidence", exist_ok=True)
    token = get_app_token()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")

    # ServicePrincipals: fetch (no $orderby), then sort newest-first locally
    sps = gget_all("/servicePrincipals?$top=200", token)
    sps_sorted = sorted(sps, key=lambda sp: sp.get("createdDateTime", ""), reverse=True)

    # Tenant-wide OAuth2 permission grants (consents)
    grants = gget_all("/oauth2PermissionGrants?$top=999", token)

    findings = {
        "timestamp": ts,
        "servicePrincipals": [
            {
                "id": sp["id"],
                "appId": sp.get("appId"),
                "displayName": sp.get("displayName"),
                "createdDateTime": sp.get("createdDateTime"),
            }
            for sp in sps_sorted
        ],
        "oauth2PermissionGrants": [],
    }

    high_count = 0
    for g in grants:
        scope = g.get("scope", "")
        risk = label_risk(scope)
        record = {
            "id": g.get("id"),
            "clientId": g.get("clientId"),
            "resourceId": g.get("resourceId"),
            "consentType": g.get("consentType"),
            "scope": scope,
            "risk": risk,
        }
        findings["oauth2PermissionGrants"].append(record)

        if risk == "high-risk":
            high_count += 1
            title = f"High-risk consent detected: {scope}"
            body = (
                "Detected high-risk OAuth2 permission grant:\n\n```json\n"
                + json.dumps(record, indent=2)
                + "\n```"
            )
            create_issue(title, body, labels=["consent", "high-risk"])

    out = f"evidence/consent-snapshot-{ts}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(findings, f, indent=2)

    print(f"Wrote {out}")
    print(f"Service principals: {len(findings['servicePrincipals'])}")
    print(f"OAuth2 grants: {len(findings['oauth2PermissionGrants'])}")
    print(f"High-risk consents: {high_count}")


if __name__ == "__main__":
    main()
