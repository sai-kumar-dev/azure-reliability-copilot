# Responsible AI

## Intended and prohibited use

The summarizer converts prepared aggregate operational telemetry into a concise investigation
starting point. It must not make automated remediation, personnel, customer-impact, compliance,
or safety decisions and is not an incident-management replacement.

## Controls

- Evidence grounding: prompts permit only supplied metrics and evidence.
- Uncertainty: unconfirmed findings use “probable cause”; confidence follows transparent rules.
- Human oversight and transparency: the API returns limitations and the dashboard displays a
  disclaimer. Engineers validate findings before action.
- Data minimization and privacy: only constrained aggregate fields are accepted; no raw bodies,
  credentials, user identifiers, or connection strings are sent.
- Injection resistance: fields are length constrained, treated as data, and cannot alter the
  fixed system instruction. Structured output is validated with Pydantic.
- Failure behaviour: invalid model output, timeout, SDK error, or provider error uses the
  deterministic local summarizer. Errors are sanitized.

Known limitations include incomplete input evidence, correlated rather than causal signals,
provider/model variability, and no automatic Azure log retrieval.

Acceptable: “The probable cause is payment timeout, supported by eight 504 responses; validate
dependency latency and timeout settings.”

Unacceptable: “Payment is definitely down; increase every timeout and retry indefinitely.”

Cloud analysis is advisory. Deterministic Python computes metrics; models explain only sanitized,
bounded structured facts. Gemini free-tier data handling and Groq quotas depend on provider terms,
so operators must review current policies before enabling them. Local-only and global cloud-disable
modes avoid provider disclosure. Providers receive no tools, browsing, code execution, raw logs,
or remediation authority. Refusal, outage, timeout, quota, or invalid schema triggers fallback.
Prompts and full responses are not logged; hidden reasoning is neither requested nor exposed.
