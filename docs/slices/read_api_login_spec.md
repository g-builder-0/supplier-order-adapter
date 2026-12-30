# Slice: require a login for supplier information

Status: Done

## Goal
Supplier prices, contact emails and certifications can be read only by someone signed in, so that price offers from suppliers stay confidential (D-063).

## In scope
- `GET /api/parts/<sku>/suppliers/` and `GET /api/suppliers/<pk>/certifications/` need a signed-in session.
- The "Who else supplies this?" window says so when the sign-in has ended.

## Out of scope
- Roles, limits on sign-in attempts and password reset.
- Access for programs that cannot sign in (there are no API keys).

## Worked examples
| Request | Signed out | Signed in |
|---|---|---|
| Suppliers of a part on file | 403, no supplier data | 200 |
| Certifications of a supplier on file | 403, no supplier data | 200 |
| A part or supplier that does not exist | 403 | 404 |

## Cases
1. Signed out, both addresses answer 403 and return no supplier data.
2. Signed out, unknown and known items answer alike.
3. Signed in through a session, both answer 200.
4. A user name and password sent with the request (basic authentication) is refused.
5. When the sign-in has ended, the window tells the employee to reload and sign in.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the window is checked in a browser on a copy of the database.
