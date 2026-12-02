# Retrospective Form Update Requests

This document describes the process by which a center corrects a form visit that has
already been accepted into its **retrospective** project.

Visits in a retrospective project are imported from legacy system and treated as settled data. A center that later finds an error in one of those visits cannot simply resubmit the visit, retrospective data is not editable by the centers.

Instead the center *requests* a change through the ADRC portal. The system validates the request, works out exactly what it would change, and routes it to the NACC Research Team for review. **No change is applied without review.** A change request that is approved is applied to the visit in Flywheel; a request that is rejected leaves the visit untouched.

## Workflow

```mermaid
flowchart TD
    submit([Center submits update<br/>requests via ADRC portal])
    elig{"Valid request?<br/>(updates only, no new submissions,<br/>no changes to key identifying fields -<br/>visitdate, visitnum, packet, formver)"}
    record[Record the request in REDCap<br/>and notify RT]
    inreview[Request shown as<br/>IN REVIEW on the portal]
    review[[Research Team<br/>reviews the request]]:::planned
    apply[Update the visit in the<br/>retrospective project]:::planned
    rejected([REJECTED]):::stop
    approved([APPROVED]):::stop

    submit --> elig
    elig -- no --> rejected
    elig -- yes --> record
    record --> inreview
    inreview --> review
    review -- rejects --> rejected
    review -- approves --> apply
    apply --> approved

    classDef stop fill:#fde2e2,stroke:#c0392b,color:#7b241c;
    classDef planned stroke-dasharray:5 5,stroke:#8e44ad,color:#6c3483;
```

## Submitting a request

A center submits update requests through the ADRC portal as a CSV file covering a single
module. Each row is one request against one visit, and carries:

- the values that identify the visit the center wants corrected — participant, visit date
  and, for modules that use them, visit number; and
- the values the center believes the visit should have.

One row per visit. If a center needs to correct two visits, that is two rows; if it
submits two rows for the same visit, neither is accepted, because there is no way to tell
which one it means.

> **A blank cell means "clear this field."** It is not read as "leave this field alone."
> If a column is blank for a visit that currently holds a value, the request is asking for
> that value to be deleted. An accidentally blank column is therefore a request to erase
> data, and is reviewed as one — check blank columns before
> submitting.

## Eligibility

Before looking at what a request would change, the system checks whether the visit can
accept a request at all, and then whether the request is a coherent, meaningful change.
The following are **not accepted**:

| Not accepted | Why |
|---|---|
| The submission contains more than one request for the same visit | Ambiguous — there is no way to tell which one the center intends |
| An earlier request for the same visit is still under review | A center cannot stack corrections on a visit that is already being reviewed |
| No visit matches the request | The visit identifiers do not resolve to anything in the center's retrospective project |
| More than one visit matches the request | The identifiers are not specific enough to name a single visit |
| The request would change a field that identifies the visit | PTID, packet, visit number, visit date and form version cannot be corrected this way — see below |
| The request names a field that is not part of the module | The field does not exist for this form, so there is nothing to update |
| Every requested value already matches the visit | There is nothing to change |
| The only fields changed are initials | A request must be a real data correction, not a change of who recorded it |

**Identifying fields cannot be corrected through this process.** Those fields are what
the request uses to find the visit in the first place, so a request to change one is
self-contradictory: it would have to match the old value to locate the visit and the changes to be applied.

A request that fails any of these checks is set to **REJECTED** in the ADRC portal, with
the reason. The rejected request is not allowed and will not be reconsidered —
resubmitting it unchanged will not change the outcome.

There is one exception worth knowing, because it is the common case. A center that
mistyped an identifying value — a PTID, visit date, visit number, packet or form version
— produces a request that either matches no visit or reads as an attempt to change the
visit's identity, and is rejected either way. That is a mistake in the *request*, not in
the visit, and the remedy is simply to submit a **new** request carrying the correct
identifying values.

## Finding the delta

A request that passes eligibility is compared field by field against the stored visit.
What survives is the **delta**: for each field that would actually change, the value held
now and the value requested.

The delta is what a reviewer reads first — a short list of real changes rather than a full
form — but it is not all they get. The Research Team has the delta alongside the **full
visit as it stands now** and the **full visit as it would be** if the request were
applied, so a change can be judged in the context of the whole record rather than in
isolation.


## Review

Accepted requests are recorded in a REDCap project — one record per visit, carrying the
delta and the current and proposed versions of the visit — and the Research Team is
notified. The request is then shown as **IN REVIEW** in the ADRC portal, so the center can
see that its request was accepted and is waiting on NACC review.

The Research Team examines each request and either approves or rejects it. A request
rejected at review is set to **REJECTED** in the portal; the visit is not changed.

## Applying an approved update

An approved request is applied to the visit in the center's retrospective project, using
the delta recorded at review time. Once the visit has been updated, the request is set to
**APPROVED** in the ADRC portal.

## Request statuses

| Status | Set when | What the center does |
|---|---|---|
| **REJECTED** (validation) | The request fails an eligibility check, or is not a real data change | Nothing for that request; if an identifying value was entered wrong, submit a new request with the correct values |
| **IN REVIEW** | The request was accepted and recorded for review | Wait; no action needed |
| **APPROVED** | The Research Team approved the request and the visit was updated | Confirm the corrected visit |
| **REJECTED** (review) | The Research Team declined the request | Follow up with NACC if the correction is still needed |
