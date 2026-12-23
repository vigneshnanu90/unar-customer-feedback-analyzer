# Operational runbook

Record environment, release digest, service owners, incident contacts, approved region, secrets references, health URLs, dependency status, recovery objectives and tested backups.

1. Validate readiness and rollback compatibility. Confirm the release decision and operator.
2. Apply reviewed migration steps once. Roll out to a limited cohort. Record baseline and regression thresholds.
3. Monitor errors, queue age, provider health, performance and spend. Disable affected features if limits are exceeded.
4. Restore the previous compatible image, prompt and configuration. Use the tested data recovery procedure only with authorization. Verify data integrity and user journeys.
5. Document timeline, actual recovery, customer impact, follow-up and next drill.
