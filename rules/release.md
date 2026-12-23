# Release policy

Run actual tests in an isolated environment. Attach report paths, tested revision, dependencies, environment, timestamp, results and reviewer. Keep artifacts outside `.runs/` in a controlled, redacted location. Review every applicable gate in the generated graph.

| Gate | Required evidence |
|---|---|
| contracts | API schema validation, client compilation, accepted and denied journeys |
| isolation | Independent principal tests across reads, writes, jobs, files, caches and revocation |
| security | Applicable ASVS controls, dependency and secret checks, threat review and retests |
| privacy | Data inventory, minimization, retention, deletion, export and subprocessor review |
| market | Jurisdiction, language, sector and age considerations signed off by responsible owners |
| recovery | Migration, backup restore, provider outage, rollback and incident drill |
| ci | Reproducible build, unit and integration results, readiness probes and dependency locks |
| ai-evaluation | Dataset version, model ID, thresholds, baseline, samples, language breakdown and human review |
| cost | Step, concurrency, token and spend limits under retries and cancellation |
| retrieval | Authorized citations, support, abstention, freshness and deletion tests |
| approval | Expired, altered and replayed action tests plus audit records |
| accessibility | WCAG 2.2 AA review with keyboard and screen reader checks |
| performance | Bundle and lab results before release, plan for field monitoring |
| visual | Reviewed mobile and desktop screenshots with all interaction states |
| creative-fallback | Reduced motion, no GPU, failed asset and low-power checks |
| billing | Usage reconciliation, entitlement changes and duplicate event handling |
| localization | Representative translated journeys, locale formatting and text direction |

Record one JSON report per gate following [the example](../templates/evidence.json). Only a current passed report counts. Missing, skipped, blocked or failed required checks prevent readiness. `verify` validates recorded evidence integrity. `release-check` also checks live configuration. Neither runs customer tests, verifies the truth of a report, certifies compliance or authorizes deployment.

Use [ISO/IEC 25010](https://www.iso.org/standard/78176.html) for quality goals, [ISO/IEC 27001](https://www.iso.org/standard/27001) for security management, [ISO/IEC 42001](https://www.iso.org/standard/42001) and the [NIST GenAI profile](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence) for AI governance. Record applicability and owners. Formal audits and market-specific legal decisions remain with qualified reviewers.

## MCP evidence

Match any recorded tool results to the tested revision and target. Distinguish live, blocked and simulated checks. Follow [the MCP policy](mcp.md) for the separate release request. Production and preview deploys, rollbacks, database changes and paid jobs are outside verification. Neither a gate report nor its reviewer field grants consent.
