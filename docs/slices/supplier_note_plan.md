# Plan: supplier note in the webhook

Decisions: D-022, D-023.

1. Tests first in `supplier_graph/tests.py` (cases 1-3) and `supplier_graph/tests_frontend.py` (case 4).
2. Rename the field in `models.py`; generate a RenameField migration with `makemigrations`, so existing notes are kept.
3. Update `serializers.py`, `views.py`, `demo.html`, `demo.js`.
4. Run the checks, break the code on purpose, try the demo page.
5. Update README if needed and the decision log.

The `tracing/` scripts still send `note`; they are kept unchanged as a record.
