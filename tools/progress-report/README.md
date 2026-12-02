# Next Pitch progress reports

Create local, branded parent-facing reports from approved athlete data. Python 3.10+ is required. No third-party Python packages are required.

## Generate and edit

```sh
python3 tools/progress-report/report.py create --athlete "Alex Example" --period-id 2027-01 --data tools/progress-report/examples/fictional-athlete.json
python3 tools/progress-report/report.py serve --report reports/progress/alex-example/2027-01 --port 8766
```

Open the printed URL. Select Edit report to change fields, highlights, or table rows. Changes save to report.json. Preview hides the controls. Export data downloads JSON. Print / Save PDF opens the browser print dialog. Select Letter paper, enable background graphics, and disable browser headers and footers.

Omit --data for a blank report. Each athlete and period gets a separate folder. Existing folders cannot be overwritten. Use --port 0 for an available port.

```sh
python3 tools/progress-report/report.py validate --report reports/progress/alex-example/2027-01
python3 tools/progress-report/report.py rebuild --report reports/progress/alex-example/2027-01
python3 tools/progress-report/report.py list
python3 -m unittest discover -s tools/progress-report/tests -v
```

## Data and reuse

report.schema.json defines version 2. The fictional example demonstrates every field; its results are not athlete defaults. report.json is the source of truth. The master HTML, CSS, JavaScript, and wordmark live under templates/progress-reports/_master. Rebuild applies template changes without overwriting report data. The generated HTML can open directly; use Export data to preserve edits without the server. Fonts use Google Fonts with system fallbacks.

Optional create arguments --drive-folder-id and --progress-folder-id record verified Drive destinations in local athlete.json. They do not upload files. Reports, metadata, and real athlete data remain ignored by Git.

## Parent-facing workflow

1. Read the athlete’s session notes and latest coach corrections.
2. Write direct statements of progress, the next phase, target outcomes, and measurement methods.
3. Preserve supplied distances, units, frequencies, and durations exactly.
4. Keep internal questions and evidence gaps outside the parent-facing report.
5. Do not invent results, target numbers, diagnoses, or exercise prescriptions.
6. Keep each assessment schedule explicit; monthly capacity tests and fortnightly Arm Care assessments are distinct.
7. Generate, edit, preview, and review the report with the coach.
8. Use the Drive connector to verify the athlete folder and its progress report subfolder, beside evals.
9. Upload the approved HTML or PDF with a period-specific name. Verify the destination by readback.
10. Retain source JSON locally for later revisions. Do not place athlete data in Git.

The CLI does not infer training plans, publish a site, send reports, or upload to Drive automatically.

## Verification

Seven automated tests cover schema rejection, saved edits, period isolation, overwrite protection, script escaping, local-origin checks, and conflicting saves. Browser checks verified edits, added/removed highlights, reload persistence, and clean preview. Chrome generated a two-page fictional PDF on 2026-12-01; the user saved that PDF for evidence. Longer reports can span additional pages; the template does not clip content to fixed page heights.
