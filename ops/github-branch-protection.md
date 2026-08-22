# GitHub Branch Protection — DoD Gate

Register the DoD Gate as a **required status check** on `main` for every repo
under `thivaan/*` (starting with `caia-platform`).

## GitHub App

Create a GitHub App `caia-dod-gate` with permissions:
- **Repository → Checks: Read & write**
- **Repository → Pull requests: Read**
- **Repository → Contents: Read** (to fetch changed-files list)

Subscribe to events: `pull_request`.

Store private key in Vault: `secret/stolution/prod/github-app-dod-gate` per
`credential-governance`.

## Webhook

- URL: `https://dod-gate.stolution.com/webhook/github-pr`
- Content type: `application/json`
- Secret: rotated via Vault
- Events: Pull requests

## Branch protection rule

Applied via Terraform under `infrastructure/github/branch-protection/`:

```hcl
resource "github_branch_protection" "caia_platform_main" {
  repository_id = data.github_repository.caia_platform.node_id
  pattern       = "main"

  required_status_checks {
    strict   = true
    contexts = ["dod-gate"]  # <-- the check name posted by our GitHub App
  }

  required_pull_request_reviews {
    dismiss_stale_reviews = true
    # Per no-human-in-loop: reviewers are LLM agents, not humans.
    # required_approving_review_count intentionally 0 — the DoD gate
    # is the merge criterion, not human approval.
  }

  enforce_admins = true  # no admin bypass
}
```
