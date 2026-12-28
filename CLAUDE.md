# CLAUDE.md: supplier-order-adapter

A Django REST Framework service (Python, Django 6.1, SQLite) that keeps a supplier graph, order-line receiving status and a signed webhook feed consistent. Simulated or illustrative, and not to be mistaken for real: all seed data (`seed_demo_data`: suppliers, parts, prices, purchase orders), and the webhook "subscriber", which is this app's own `/api/demo/webhook-receiver/<supplier id>/` standing in for each supplier's system. Say so in the code and README wherever it could be mistaken.

The numbered sections are Graham's universal rules for agentic projects. The project's own rules (commands, domain rules, conventions) are in the "Project-specific rules" section at the end and add to them; they do not replace them unless they say so explicitly.

## Commands
Run from the project root in PowerShell, with the project's `.venv` active (`.venv\Scripts\Activate.ps1`).
- Install: `pip install -r requirements-dev.txt` (runtime only: `requirements.txt`)
- Migrate and seed: `python manage.py migrate`, then `python manage.py seed_demo_data` (idempotent)
- Run: `python manage.py runserver`, then open http://127.0.0.1:8000/demo/
- Tests: `python manage.py test` and `node --test "frontend_tests/*.test.js"` (needs Node.js 20 or newer; no packages)
- Lint: `ruff check .` (config in `ruff.toml`)
- CI: GitHub Actions (`.github/workflows/ci.yml`) runs the three definition-of-done commands on every push to `main` and every pull request; read it with `gh run list`.
- Generate files: none. If a generated file is added, list its regenerate command here.
- Definition of done for any step: `python manage.py test`, `node --test "frontend_tests/*.test.js"`, `ruff check .` and `python manage.py makemigrations --check --dry-run` all pass.

## 1. Questions: ask little, decide the rest
Classify every open decision on two scales before asking anything.
- **Impact:** how much it changes what the user gets, what the system does, or how much work is wasted if it is wrong.
- **Ease of change:** how hard it is to change later (data model, public API shape, file formats, names other code depends on, anything destructive or irreversible = hard).

**Ask the user only when a decision is BOTH high-impact AND hard to change.** For every other decision, choose the recommended approach without asking and record it (section 2). If you cannot tell which bucket a decision is in, treat it as low-risk only if undoing it is a small, local change; otherwise treat it as hard to change.

When you do ask:
- One question at a time, most consequential first, with one line on why it is high-impact and hard to change.
- Give the recommended option first, then the alternatives and what each costs.
- If the question is about how something looks, include a simple picture or mock-up.
- Never ask for approval of something already approved, and never ask just to confirm a default.

## 2. Decision log
`docs/decisions.md` records every choice, so each one can be overruled later. Create it if it does not exist. One table row per decision, with these columns:

| ID | Date | Decision | Why | Impact | Ease of change | Alternatives | Status |
|----|------|----------|-----|--------|----------------|--------------|--------|

- **ID:** `D-001`, `D-002`, and so on, never reused.
- **Status:** `Default` (the agent chose it; the user trusts it unless they change it), `Confirmed` (the user decided or approved it), or `Changed` / `Superseded by D-nnn`. Use exactly these words; do not invent others such as "Assumed".
- Log a decision when you make it, in the same change as the code or document it affects.
- Log the user's own decisions too, with their reason in their words; if none was given and none is evident, write "none stated". Never invent a reason.
- **Changing a decision:** the user gives its ID and the new choice. Add a new row, mark the old row `Superseded by D-nnn`, and make the change. Never delete or rewrite old rows; the history must stay readable.
- At the end of each piece of work, list the new decisions in the reply by ID, one line each, so the user can scan them and overrule any.
- Do not edit the user's personal logs (for example `docs/intervention_log.md`); the user owns them.

## 3. Working method
- Work in small vertical slices. Each slice has a spec in `docs/slices/` and a definition of done made of runnable tests. A slice is NOT finished until the full test suite and the linters pass; run them, do not assume.
- Before coding, write the slice's plan to `docs/slices/<slice>_plan.md`: steps, files to change, tests to write (mapped to the spec's numbered cases), and the decision IDs it relies on. The plan is a record, not an approval gate: start building once it is written. The only reason to stop before building is a decision that is both high-impact and hard to change and has not been made (section 1). Ask that question, then continue. If the work departs from the plan, update the plan and log the reason.
- Write tests first and see them fail for the right reason before writing the code.
- **Never invent expected values.** Expected values in tests come from worked examples the user wrote, a cited rule or source, or arithmetic shown in the spec. If none exists for something that matters, that is a high-impact question (section 1).
- For front-end and other hard-to-test code, check that the tests can fail: break the code on purpose, one change at a time, and confirm a test fails each time. Report any change that survives, and either add a test or remove the dead code.
- Run the real application and look at it (screenshots, printing to PDF for print pages, decoding barcodes) rather than trusting tests alone.
- Verify claims against running code or the actual source, not memory or inference. Say plainly what you checked and what you did not.
- Tell the user about limitations and gaps instead of hiding them, and record known limitations in the README.
- Do not create files, documents or artifacts the user did not ask for.

## 4. Git: commit and push together, after confirmation
- Commit and push in a single chained command, for example `git commit -F <message file> && git push`. In Windows PowerShell 5.1, which has no `&&`, use `git commit -F <message file>; if ($?) { git push }`.
- Before running it, show the user the exact commit message and the names of every file being committed, then wait for confirmation. The confirmation covers both the commit and the push.
- Stage files by name; do not stage everything blindly or include files the user has not seen listed.
- Never commit secrets, `.env` files, credentials, `settings.local.json`, databases or virtual environments. If one is about to be included, stop and say so.
- Never force-push, rewrite published history or skip hooks unless the user asks for it in that message.
- Never open or update a pull request, issue or comment on a repository the user does not own unless they ask for that specific action. A branch or fork they own is fine.
- If the project has `.claude/settings.json`, keep rules there that make `git commit` and `git push` prompt for approval. This file is guidance; that file is enforced.
- After the push, verify what is actually in the repository, not the working copy. If the project has CI, read its result (`gh run list`, then `gh run view <id> --log-failed` on a failure) and report it. If it has none, clone the remote into a clean folder, run the full checks there, and report the result.

## 5. Code and dependency standards
- Pin every dependency to an exact version and commit the lock file.
- Generated files (API schemas, generated types) are never edited by hand. Regenerate them, commit them with the change, and keep a test that fails when they are out of date.
- Money uses exact decimal types, never floating point, rounded in one place with a stated rule.
- Do not hard-code values another part of the system owns (limits, rates, lists); read them from their source.
- Keep each outside connection (network, third-party library) behind one module, enforced by a test where practical.
- Prefer the simplest design that meets the spec. Add a framework, library or layer only with a logged reason.
- Error messages shown to users are plain language and say what to change. Where no friendly version exists, show the system's message.
- Meet WCAG AA color contrast, and make dialogs keyboard-usable (focus trapped and returned, Escape closes).
- Copies of back-end data kept in the front end are guarded by a test that fails if they drift.
- Label simulated or invented data clearly in the code and README. Never imply a real service is being called when it is not.

## 6. Documentation
- Project documents (README, specs, decision log, code comments) must not mention hiring, interviews or job applications.
- Attribute decisions to the user by first name only.
- Keep wording the user has approved word for word, and change it only with their approval.

## 7. Communication
- Lead with the answer or the result. Keep replies short and in plain language, with details only when asked.
- One question at a time; one terminal command at a time when the user will run them.
- Do not narrate each step. Report what was done, what was verified, and what the user needs to decide.
- **Slice reports:** give one comprehensive but concise explanation of at most 150 words (hard ceiling 200). Cover what was built and why, anything that changed behavior beyond the spec, and anything that needs the user's decision. The user will ask follow-up questions on any part that is unclear, so do not pre-explain concepts. The commit message, the decision rows and the file list are not counted and may be as long as they need to be.
- If the user says to "stash" a set of topics, keep them in the conversation only (no files) and answer one at a time as they pick them.

## 8. Environment notes (edit per machine)
- The user works on Windows with PowerShell. Use `npm.cmd` if script execution is blocked.
- The user runs project commands in the project's own virtual environment. Never create a virtual environment inside the project folder from a different operating system.

## 9. Project organization (Anthropic's Claude Code layout)
Reference: https://code.claude.com/docs/en/claude-directory (layout), https://code.claude.com/docs/en/memory (how CLAUDE.md loads), https://code.claude.com/docs/en/best-practices (workflow).
- `CLAUDE.md` at the root holds the rules every session must know; keep it under about 200 lines and move long reference material into `.claude/rules/` files or skills.
- `.claude/settings.json` is committed and holds permissions and hooks, which Claude Code enforces. Anything that must never be skipped, such as the confirmation before `git commit` and `git push`, goes there as well as here.
- `.claude/settings.local.json` and `CLAUDE.local.md` are personal, never committed, and belong in `.gitignore`.
- Add `.claude/rules/`, `.claude/skills/`, `.claude/agents/` or `.mcp.json` only when needed.
- If the repository has an `AGENTS.md` for other coding agents, do not copy its rules here.
- Workflow is explore, plan, code, verify, commit. Two differences are deliberate: the plan is written down but is not an approval gate (section 3), and commits need the user's confirmation (section 4).

## 10. Standard project documents
Create each when it is first needed and keep it current in the same change as the work it describes.
- `README.md`: what the project is, how to run and test it, the main features, known limitations, and which data is simulated.
- `docs/decisions.md`: the decision log (section 2).
- `docs/slices/<slice>_spec.md` and `<slice>_plan.md`: one slice's spec and plan.
- `docs/domain_primer.md`: plain-language definitions of the domain's terms and rules, so tests and code use the same words.
- `docs/intervention_log.md`: the user's own record of corrections. Create the empty template; never edit it.
- `docs/screenshots/`: pictures of the running app (for projects with a user interface), with a short README listing each one.

A spec has: a goal in two or three sentences; in scope and out of scope; worked examples with exact inputs and expected outputs (the user writes these; if a rule needs one and none exists, that is a high-impact question); numbered cases, each of which becomes a test; the definition of done; and a status of `Draft`, `In progress` or `Done`.

A plan has: ordered build steps; the files to create or change; the tests to write, mapped to the spec's numbered cases; the decision IDs it relies on; and anything that departed from the plan during the build, with the reason.

The agent drafts the spec from the user's request, records every gap it fills as a decision, asks only what section 1 allows, and then builds.

## Project-specific rules
Commands are at the top of this file.

### Domain rules
- A receiving event is recorded and the order line's received quantity and status (`pending`, `partial`, `received`, `flagged`) are recomputed inside one database transaction. Only good units count as received; a damaged or mismatched delivery flags the line (D-024).
- The signed `order_line.*` webhook is sent after that transaction commits, never inside it, so a slow or down subscriber cannot hold a lock open.
- Each supplier's webhooks go only to that supplier's `webhook_url`, signed with HMAC-SHA256 using a per-supplier secret derived from `WEBHOOK_SECRET` (D-031, D-032). Secrets come from `.env` (gitignored); never commit `.env` or `db.sqlite3`.
- Supplier and part lookups use `select_related`/`prefetch_related`; avoid N+1 queries.
- Unit prices are `Decimal` (`DecimalField`), never float.
- Demo endpoints (`/api/demo/...`, `/demo/`) are demo-only and labelled as such.

### Conventions
- Code lives in `supplier_graph/` (models, serializers, views, `webhooks.py`, `demo_views.py`, management commands); settings in `supplier_order_adapter/`.
- Tests live in `supplier_graph/tests.py` (baseline) and `supplier_graph/tests_frontend.py` (demo page), run with `python manage.py test`. The demo page's CSS and script are static files in `supplier_graph/static/supplier_graph/`; the script's pure helpers are unit-tested in `frontend_tests/demo.test.js`, and the page never writes webhook content as HTML (no `innerHTML`).
- Migrations are generated with `makemigrations`, committed with the model change, and never edited by hand.
- `tracing/` holds the Hunter trace scripts from the earlier non-agentic build; keep them as a record.

### Known gaps (inherited from the non-agentic start)
- The baseline tests describe the inherited behaviour. The receiving status rule was confirmed by Graham (D-024).
- `requirements.txt` pins exact versions and serves as the lock file; `pip` has no separate lock format here.
- `seed_demo_data` prints a `→` character and fails if the console encoding cannot show it (for example output piped on Windows). It works in a normal PowerShell window.
- `docs/` has only the decision log and the test-baseline spec and plan so far; create the rest of section 10 as first needed.
- No authentication is enforced (`AllowAny`); this is a prototype.
