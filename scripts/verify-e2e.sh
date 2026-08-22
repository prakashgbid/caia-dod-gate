#!/usr/bin/env bash
# End-to-end verification: create dummy ticket -> try close (REJECT) -> add evidence -> close (APPROVE).
# Run against a deployed dod-gate + real evidence-store on stolution.
set -euo pipefail

: "${DOD_GATE_URL:=https://dod-gate.stolution.com}"
: "${EVIDENCE_STORE_URL:=https://evidence-store.stolution.com}"
: "${JIRA_URL:=https://thivaan.atlassian.net}"
: "${JIRA_TOKEN:?set JIRA_TOKEN via vault kv get secret/stolution/prod/atlassian}"

TICKET_KEY="${1:-STOL-DODGATE-SMOKE}"

echo "== 1. Attempt Done without evidence — MUST reject with 409 =="
resp=$(curl -sw '\n%{http_code}' -X POST "$DOD_GATE_URL/webhook/jira-transition" \
  -H 'content-type: application/json' \
  -d "{
    \"issue\": {\"key\": \"$TICKET_KEY\", \"fields\": {\"labels\": [\"ui\"], \"issuetype\": {\"name\": \"Story\"}}},
    \"transition\": {\"from\": \"In Review\", \"to\": \"Done\"}
  }")
code=$(echo "$resp" | tail -n1); body=$(echo "$resp" | head -n-1)
echo "code=$code"; echo "$body" | jq -r '.detail // .' | head -20
[[ "$code" == "409" ]] || { echo "FAIL: expected 409, got $code"; exit 1; }

echo
echo "== 2. Post passing evidence to evidence-store =="
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
manifest=$(curl -sf -X POST "$EVIDENCE_STORE_URL/manifests" \
  -H 'content-type: application/json' \
  -d "{
    \"ticket_key\": \"$TICKET_KEY\",
    \"tests\": [
      {\"test_type\":\"playwright\",\"passed\":true,\"ran_at\":\"$NOW\",\"runner\":\"live-verify-runner\"},
      {\"test_type\":\"a11y\",\"passed\":true,\"ran_at\":\"$NOW\",\"runner\":\"live-verify-runner\"},
      {\"test_type\":\"cwv\",\"passed\":true,\"ran_at\":\"$NOW\",\"runner\":\"live-verify-runner\"}
    ]
  }")
manifest_id=$(echo "$manifest" | jq -r .manifest_id)
echo "manifest_id=$manifest_id"

echo
echo "== 3. Retry Done — MUST allow with 200 =="
resp=$(curl -sw '\n%{http_code}' -X POST "$DOD_GATE_URL/webhook/jira-transition" \
  -H 'content-type: application/json' \
  -d "{
    \"issue\": {\"key\": \"$TICKET_KEY\", \"fields\": {\"labels\": [\"ui\"], \"issuetype\": {\"name\": \"Story\"}}},
    \"transition\": {\"from\": \"In Review\", \"to\": \"Done\"},
    \"test_evidence_manifest_id\": \"$manifest_id\"
  }")
code=$(echo "$resp" | tail -n1); body=$(echo "$resp" | head -n-1)
echo "code=$code"; echo "$body" | jq .
[[ "$code" == "200" ]] || { echo "FAIL: expected 200, got $code"; exit 1; }

echo
echo "== 4. Metrics scrape sanity =="
curl -sf "$DOD_GATE_URL/metrics" | grep -E '^dod_gate_(decisions|missing|webhook)_total' | head -10

echo
echo "E2E verification PASSED for $TICKET_KEY"
