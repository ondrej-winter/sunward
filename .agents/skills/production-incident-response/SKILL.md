---
name: production-incident-response
description: Coordinate the response to an outage or ongoing degradation in a live service. Use when users or their data are affected, an alert needs incident triage, or responders need to mitigate impact and verify restoration.
metadata:
  version: "1.1.0"
  last-verified: "2026-12-24T13:08:58Z"
---

# Production Incident Response

Use the team's incident procedure, service ownership and recovery objectives.
Keep a working record of who is affected, what responders have tried, what the
service is doing now, and who owns the next action. Use the same record for a
shift handoff. A single responder can own both coordination and mitigation.

## 1. Establish impact and ownership

Identify the failing user operation, environment, affected population, earliest
known impact and last known healthy state. Record timestamps with their time
zone. Compare the alert with a user report, service outcome or representative
read-only check. Keep suspected impact visible when telemetry is delayed or
incomplete. Apply the team's severity and escalation criteria.
If representative evidence shows normal service throughout the suspected
window, document how the alert was explained and route any faulty signal for
follow-up. If evidence covers only the present, record earlier impact as unknown.

Identify the response owner and who can authorize and perform each mitigation.
Keep concurrent responders aware of active changes. For updates, summarize
confirmed impact, mitigation status, uncertainty and the next update time.
Send or page only within the user's existing authorization. With read-only
access, prepare the operator handoff and continue evaluating available signals.

## 2. Limit ongoing harm

Choose the smallest available action likely to improve the affected operation.
Use prior recovery evidence and the service runbook to compare its time to
effect, reversibility, and risks to data and healthy users. Record the expected
signal, observation window and condition for stopping or reversing the action.
Capture enough evidence to investigate later while mitigation proceeds.

Execute within the operator's authority. Coordinate changes that act on the
same resource and record the actor, time, scope and observed effect of each.
If an action times out, inspect downstream and durable state before retrying.
If impact grows, or an intervention fails its check, reassess with the response
owner. Keep hypotheses and confirmed causes distinct.

## 3. Verify restoration from the user's side

Inspect terminal outcomes or run a safe, authorized representative operation.
For effects such as charges or message delivery, check the original work's
status first. Replaying a real user's request can duplicate an effect even
when the client saw a timeout. Use a designated test path where available.
Check the affected cohorts, including those hidden by a fleet-wide average.
Use an observation window justified by normal traffic, reporting delay and the
service's recovery objective. Confirm what happened to work accepted during
the disruption, including queued, duplicated or partially completed operations.

Report partial mitigation while failures continue. If traffic or access is
insufficient to observe recovery, name the missing observation and its owner.
Record service restoration once the agreed user outcomes hold. Track outstanding
data repairs, temporary controls, cause investigation and recurrence checks with
an owner and a condition for closure.

For example, after a queue worker restarts, a green health check shows the worker
is reachable. To establish recovery, check whether new jobs finish on time and
whether jobs accepted during the outage are draining without duplicate effects.
If new work succeeds while old jobs remain stuck, report which users still need
repair.

Route a release-specific rollout decision to `shipping-and-launch` when
available. Route a remaining cause or recurrence investigation to
`debugging-and-error-recovery`, carrying the impact timeline, interventions and
their observed effects. Use the team's established procedures when either skill
is unavailable. Record which decisions or observations still require an operator.

For a worked example of incident roles and coordination, see the
[Google SRE Workbook chapter on incident response](https://sre.google/workbook/incident-response/).
