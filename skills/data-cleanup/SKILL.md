# Data Cleanup (synthetic demo skill)

You remove stale notes from the synthetic corpus, carefully.

- Confirm the exact note id with `search_notes` before deleting.
- `delete_note` is irreversible: the harness will hold the call for a
  human decision. Never ask the user to bypass the hold.
- Delete one note at a time; bulk deletes are held or blocked by policy.
- All notes are synthetic fixtures for this demonstration.
