# Slice: demo page accessibility and status labels (spec)

Status: Done

## Goal
Make the demo page (`/demo/`) meet WCAG AA text contrast, and stop the front end keeping its own copy of the order-line status names. Today the script writes the raw value (`partial`) into the status cell after a submission, while the server renders the display label (`Partially received`).

## In scope
Text colours in `templates/supplier_graph/demo.html`; the status labels used by its script; tests that guard both.

## Out of scope
Visual redesign, layout, new styles or files, the form and log behaviour (next slice).

## Worked examples
Rule source: WCAG 2.x contrast ratio, AA = at least 4.5:1 for normal text. Before the fix (measured with the WCAG formula): `.status-pending` and the log hint `#888` are 3.54:1 on white and 3.28:1 on the `#f6f6f6` panel; `.status-partial` `#a66a00` is 4.48:1 on white and 4.15:1 on the panel. The log colours `.valid` and `.invalid` already pass. Every text colour is checked against the `#f6f6f6` panel, the darker of the page's two light backgrounds, so passing there means passing on white too.

After a successful submission the order-line row shows the same label the server renders, for example `Partially received`, not `partial`.

## Numbered cases
1. Every `color:` declared in the page's style block has a contrast ratio of at least 4.5:1 against `#f6f6f6`.
2. The "(polls every 2s)" hint takes its colour from the style block, not an inline style (so case 1 covers it).
3. The page embeds the status labels as JSON, equal to the `OrderLine.Status` choices (value to label).
4. Every `OrderLine.Status` value has a `.status-<value>` rule in the page's CSS.
5. The script reads the embedded labels when updating a status cell.
6. The server-rendered rows show the display label for each status.

## Definition of done
`python manage.py test`, `ruff check .` and `makemigrations --check` pass; each break-it check fails a test; the page was run in a browser, a submission was made, and a screenshot is in `docs/screenshots/`. Known limit: the script is not executed by any automated test (no browser test tooling in the project), so case 5 is a text check plus the manual browser check.
