# Slice: require a login to record deliveries

Status: Done

## Goal
Only a signed-in person can record a delivery, and each delivery says who recorded it.

## In scope
- Sign-in page and sign-out for the desk (D-055, D-057).
- Recording and resending need a signed-in account and a CSRF token (D-054).
- Each delivery stores who recorded it (D-056).

## Out of scope
- Sign-up, password reset, roles. Accounts are made in `/admin/` or with `createsuperuser`.
- The two supplier read APIs and the stand-in webhook receiver stay open.

## Worked examples
| Who | Does | Result |
|---|---|---|
| Signed out | Opens `/demo/` | Sent to `/login/?next=/demo/` |
| Signed out | Posts a delivery | 403, nothing recorded |
| `clerk`, signed in | Records 4 good units | 201, delivery saved with `clerk` |
| `clerk`, signed in | Posts without the CSRF token | 403, nothing recorded |
| `clerk`, signed in | Sends `received_by` naming someone else | Saved with `clerk` |

## Cases
1. A signed-out request records nothing.
2. A signed-in request records the delivery with the person's name, and the response states it.
3. A signed-in request without the CSRF token is refused.
4. The name cannot be set by the request.
5. The desk and its webhook log, failed list and resend need a login; the stand-in receiver does not.
6. Signing in with the right password goes to the desk; a wrong one says so; signing out ends it.
7. The desk shows who is signed in, and the script sends the token and says when the person is signed out.
8. The supplier's webhook does not name the employee.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and sign-in, a delivery and sign-out are checked in a browser on a copy of the database.
