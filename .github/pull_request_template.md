Version: <!-- e.g. 0.6.1, or "none (internal)" for changes players never see -->
Stack position: <!-- standalone, or "2 of 4" (base branch is the previous PR) -->

## What and why
<!-- Plain language. One concern per PR. -->

## Checklist
- [ ] Tests were written first (or extended) and `make check` passes
- [ ] Size: about 400 changed lines or fewer, and no file over 300 lines
- [ ] `CHANGELOG-DISCORD.md` updated in the Discord-ready technical format and `CHANGELOG.md` regenerated with `make changelog`, or the version is "none"
- [ ] The version above matches the changelog; the tag `vX.Y.Z` is created when this merges

### Privacy
- [ ] No Discord user ID, name or mention in logs, staff cards, errors or file names
- [ ] No new personal data is collected or kept; or `reporters` is still the only place it lives
- [ ] If a retention number changed: the bot's privacy text, DEPLOY.md and README match
- [ ] No secrets, tokens or real data in the diff
