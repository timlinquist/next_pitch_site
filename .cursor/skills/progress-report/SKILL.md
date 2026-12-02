---
name: progress-report
description: Create and edit branded Next Pitch parent-facing athlete progress reports from session notes, with reusable JSON data and local edit/preview/PDF flow.
---

Read tools/progress-report/README.md and report.schema.json first. Use the fictional example only to understand structure, never as athlete data.

Produce direct parent-facing statements covering progress, the next phase, target outcomes, and measurements. Follow the coach’s latest corrections. Keep missing-data commentary and internal source notes outside the report. Do not invent numerical results, units, targets, or training doses.

Create a separate ignored reports/progress/<athlete>/<period> folder through report.py create. Populate schema-v2 JSON from the supplied notes. Serve it with report.py serve, verify edit/save/reload and preview, and provide the local URL. Print through the browser when requested. Never overwrite an earlier reporting period.

When the user requests Drive storage, resolve the athlete folder through the connected Drive tools. Reuse or create its progress report folder beside evals. Store verified IDs in local athlete.json. Upload only the requested report formats and verify the file parent afterward. Do not change sharing or send messages unless requested.

Commit only reusable code, templates, documentation, tests, and fictional examples. Keep athlete data and Drive IDs out of commits.
