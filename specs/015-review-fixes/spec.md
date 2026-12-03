# Feature Specification: Fixes from the second review

**Feature Directory**: `specs/015-review-fixes` · **Created**: 2026-12-03 · **Status**: Implemented

**Input**: second review 26/40 (`.impeccable/critique/2026-12-03T02-49-05Z__web-index-html.md`). Owner: fix the 3
major issues; "How it reasoned": keep and tidy it; "all at once".

## Done

1. **Arabic direction**: `arabicShare()` / `mostlyArabic()` (Arabic letters over 30% of letters, code and links
   left out) set the whole reply `dir="rtl" lang="ar"` and remove per-block directions (code keeps ltr); Copy and
   Try again follow the same rule; sidebar titles `text-align: start`. Checked: the Paris-flights list is rtl
   with numbers on the right although items start with "Skyscanner".
2. **No silent switch to an older model**: `leaveOlderModel()` on opening a chat: a model without a role (or no
   longer installed) is replaced by the default main model and a toast says so ("This chat used an older model
   (qwen3.8:27b). It now uses Everyday." with "Keep the older one"). Main models and the cloud model are kept.
3. **Plain words**: finished reasoning is shown formatted (markdown) at the box's size; "Other models" say "Not
   one of your main models" instead of a size; in Access the skills fold behind "N of M skills are on ·
   Manage", with readable titles (file name on hover) and two-line descriptions (full on hover).

Checks: 142 tests pass; browser checked (old qwen chat, Arabic chat, Access skills). Design scan: only the two
known false positives (`.dots` live pulse; the Options popover read as a nested card).
