## What and why

<!-- What does this change and why is it needed? Link the issue if there is one. -->

## How I verified it

<!-- Tests added/updated, a real export you checked, screenshots for UI changes. -->

## Checklist

- [ ] `ruff check` and `pytest` pass (backend)
- [ ] `eslint`, `tsc --noEmit` and `next build` pass (frontend)
- [ ] Layout or caption changes are mirrored between `render.py`/`captions.py` and `geometry.ts`/`captions.tsx`
- [ ] No new network calls, telemetry or uploads (or they're opt-in and documented)
- [ ] Docs/CHANGELOG updated if behavior changed
