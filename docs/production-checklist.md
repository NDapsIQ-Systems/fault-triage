# What a real engagement adds

These projects are built to production standards in structure, testing and safety habits. They are still examples. This is the honest list of what we would add or decide with you before running them on live systems.

| Area | In these examples | In a real engagement |
|---|---|---|
| Data | Invented samples, files on disk | Your systems of record, real access controls, data retention rules |
| Identity | A name typed on the command line | Single sign-on; approver identity from your directory; separation of duties |
| State | SQLite and JSON files | Postgres or your platform's store, backups, migrations |
| Secrets | Environment variable | A secrets manager, rotation, no keys on laptops |
| Observability | Logs and an audit file | Tracing (for example LangSmith or OpenTelemetry), metrics, alerts on escalation and refusal rates |
| Model use | Optional, one provider, tested with fakes | Model choice and cost limits, rate limiting, evaluation on your own data, a fallback when the provider is down |
| Evaluation | Small labelled sets written by the same author as the rules | Cases from your real history, labelled by your experts, re-run on every change |
| Scale | Thousands of items | Load tests, queues, timeouts, backpressure |
| Deployment | A Dockerfile and a CI build | Your pipeline, environments, rollback, change approval |
| Compliance | None claimed | Privacy impact review, records of AI use, sector rules |
| Ownership | MIT licence | Your contract sets IP and support terms |

If a row matters to you, that is the conversation to have first.
