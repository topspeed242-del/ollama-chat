# Implementation Plan: Use Ollama Chat from my iPhone

**Feature Directory**: `specs/003-phone-access` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Status**: app side built (66 tests pass); `tailscale serve --bg 8770` answered "Serve is not enabled on your tailnet" and is waiting for the owner to enable it.

## Summary

Tailscale's `serve` gives the PC a private https address (`https://mon.<tailnet>.ts.net`) that only devices
on the owner's Tailscale network can reach, and passes those requests to the app on 127.0.0.1:8770 together
with the sign-in name of the person asking. The app treats such requests as "remote": it accepts them only
when phone access is on and the sign-in name is the owner's, and it keeps the risky things at the PC.

## What was checked on this PC (2026-11-29, read-only)

- Tailscale 1.104.7 is running; the PC is "mon"; the iPhone is online on the same account.
- No https name is available yet (`CertDomains` is empty): HTTPS certificates must be switched on in the
  Tailscale admin console (DNS page). Only the owner can do that.
- `tailscale serve` has no configuration.

## Design

- **Network step (needs the owner's yes)**: `tailscale serve --bg 8770`. This is `serve`, never `funnel`:
  funnel would put the app on the public internet.
- **Who is asking**: `serve` adds `Tailscale-User-Login` to every request and removes any copy a client sent.
  The app compares it with the owner's sign-in name stored in `settings.json` (`phone.login`), read once
  from `tailscale status` at set-up.
- **Remote or local**: a request is remote when its `Host` is the Tailscale name. Remote requests need
  `phone.on`, the right `Host`, the right sign-in name, and for changes an `Origin` of the same https
  address. Local requests are checked as today.
- **Kept at the PC**: for remote requests the server refuses `PUT /api/settings`, `/api/pick-folder` and
  `/api/documents/update`, and refuses `run_command` and command approvals unless `phone.commands` is on.
- **Page**: `GET /api/settings` says `remote: true`; the Access window is then view-only. Add to Home
  Screen: web manifest, 180/192/512 px icons, standalone display, safe-area spacing.
- **Content-Security-Policy**: add `manifest-src 'self'`; nothing else changes.

## Constitution Check

| Principle | How this plan meets it |
|---|---|
| I. Local and private | Still listens on 127.0.0.1 only; reachable through the owner's private network only; never public |
| II. Owner approves | Phone access is a switch, off by default; settings and folders change only at the PC; commands from the phone need a second switch and a tap each time |
| III. Friendly | One address to open; plain message when the PC cannot be reached |
| IV. Small | No new components in the app; Tailscale is already installed by the owner |
| V. Verified | Unit tests for the remote gate; live test from the iPhone needs the owner |

## Steps for the owner

1. In the Tailscale admin console, DNS page: turn on **HTTPS Certificates**.
2. Say yes to `tailscale serve` on the PC (run for them from this project).
3. On the iPhone: open the https address in Safari, Share, **Add to Home Screen**.
