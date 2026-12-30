# Slice: limit sign-in attempts

Status: Done

## Goal
Passwords cannot be guessed without limit: after 5 wrong passwords in a row, a user name is locked for 15 minutes.

## In scope
- The lock, on the desk's sign-in and on `/admin/` (D-084, D-085).
- A message saying what to do (D-087), and unlocking in `/admin/` (D-088).
- The stand-in webhook receiver no longer checks passwords (D-089).

## Out of scope
- Limits by computer or network address, password reset, alerts, and limits on other requests.

## Worked examples
One user name. Times are from the 5th wrong password.

| What happens | Result |
|---|---|
| 4 wrong, then the right one | signed in; the count starts again |
| 5 wrong, then the right one | refused, with the lock message |
| Right password at 14 min 59 s | refused |
| Right password at 15 min | signed in |
| Another user name meanwhile | unaffected |

## Cases
1. Four wrong then right signs in, and the count starts again.
2. Five wrong locks the name, and the message says so.
3. The lock ends at 15 minutes; tries during it do not extend it.
4. Other user names are unaffected, and someone already signed in stays signed in.
5. A name that has no account locks the same way, with the same message.
6. Capital letters do not give extra tries.
7. `/admin/` shares the count and shows the message.
8. A try is counted before the password is checked, so tries sent together cannot get past the limit.
9. An administrator can unlock a name in `/admin/`.
10. The stand-in receiver ignores any password sent to it.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and locking is tried in a browser on a copy of the database.
