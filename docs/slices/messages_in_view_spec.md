# Slice: messages stay in view

Status: Done

## Goal
A message that answers something the employee just did can be seen without hunting for it.

## Scope
In: the result of "Submit receiving event"; a failed cancel or restore in delivery history.
Out: where the messages sit in the page, and their wording.

## Worked example
Measured before the change in a window 650 px tall: the submit result started at 729 px (off screen), and a failed cancel started at 685 px, behind the "Close" bar at 565 px.

## Cases
1. After a submission the result is fully visible, on a short desktop window and on a phone.
2. A failed cancel is fully visible above the "Close" bar.
3. A failed restore is fully visible above the "Close" bar.

## Definition of done
The full suite, the front-end tests, `ruff check .` and the migration check pass; cases 1 to 3 are measured in the running app.

Measured after the change, 650 px tall: the submit result ends at 638 px; a failed cancel ends at 553 px and a failed restore at 333 px, above the bar at 565 px. On a 375 x 812 phone the result ends at 800 px.
