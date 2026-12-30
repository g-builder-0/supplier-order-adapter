# Plan: a more compact desk

1. Tests in `supplier_graph/tests_frontend.py` for cases 2 to 4; see them fail.
2. `templates/supplier_graph/demo.html`: wrap the two pairs in `.line-extra` and `.progress-line`.
3. `supplier_graph/static/supplier_graph/demo.css`: smaller header and tiles, tighter cells, wider page.
4. Measure cases 1 and 5 in the browser (not unit-testable without a layout engine).
5. Retake the screenshots, which show the old layout; update the decision log.

Case 6 is covered by the existing page tests. Decisions: D-095, D-096.

Departed from the plan: windows 901 to 1149 px wide needed their own column widths, or the part column was squeezed. The screenshots are retaken after the message-placement fixes.
