# Jira Automation Rule — DoD Gate

**Rule name:** `Block Done unless DoD Gate passes`
**Project:** STOL (apply to all issue types)
**Trigger:** `Issue transitioned` (from any status → Done, Closed, Resolved, Deployed, In Production)

## Rule body

1. **Send web request** (before transition)
   - URL: `https://dod-gate.stolution.com/webhook/jira-transition`
   - Method: `POST`
   - Web request body (Custom data):
     ```json
     {
       "issue": {
         "key": "{{issue.key}}",
         "fields": {
           "labels": {{issue.labels.asJsonArray}},
           "issuetype": {"name": "{{issue.issueType.name}}"},
           "customfield_changed_paths": {{issue.customfield_changed_paths|default([])}},
           "customfield_deployed_url": "{{issue.customfield_deployed_url|default('')}}"
         }
       },
       "transition": {"from": "{{fromStatus.name}}", "to": "{{toStatus.name}}"},
       "test_evidence_manifest_id": "{{issue.customfield_evidence_manifest|default('')}}"
     }
     ```
   - Wait for response: **Yes**
   - Delay execution of subsequent rule actions until we've received a response: **Yes**

2. **If** web response `status != 200`
   - **Block the transition:** transition issue back to previous status.
   - **Add comment:**
     ```
     DoD Gate blocked this transition to {{toStatus.name}}.
     Decision: {{webhookResponse.body.decision}}
     Missing tests: {{webhookResponse.body.missing_tests.join(", ")}}
     Reasons:
     {{#webhookResponse.body.reasons}}- {{.}}
     {{/webhookResponse.body.reasons}}
     Fix: run the missing tests via live-verify-runner, then retry.
     ```
   - **Label the issue:** `dod-gate-blocked`

3. **Else** log to audit stream and allow.

## No manual override

Per `no-human-in-loop`: no bypass button, no "admin override" flag. Failing tickets fix
their evidence and retry. If evidence-store is legitimately down, the gate fails closed
and the operator sees the outage via `dod_gate_webhook_total{outcome="deny"}` spike.
