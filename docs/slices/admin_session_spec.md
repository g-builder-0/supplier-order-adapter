# Slice: record deliveries while logged in to admin

Status: Done

## Goal
Submitting a delivery from the desk works in a browser that is logged in to `/admin/`. It was answered with 403, because the request carried the admin session and no CSRF token.

## In scope
- `POST /api/receiving-events/` ignores the login session.

## Out of scope
- Login or permissions for the API. It stays open to anyone who can reach it.

## Worked examples
| Browser | Submit a good delivery |
|---|---|
| Not logged in | 201, recorded (unchanged) |
| Logged in to `/admin/` | 201, recorded |

## Cases
1. A logged-in admin's request, with CSRF checks on and no token, records the delivery.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and it is checked against a running server.
