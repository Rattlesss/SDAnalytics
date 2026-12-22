# TODO

- [ ] hello@rattles.dev is the privacy and deletion contact for now (PRIVACY.md, .env.example, and
      `PRIVACY_CONTACT_EMAIL` in the server's .env). Later, set up a separate address for the tool via Cloudflare
      Email Routing (not tied to my name or personal email) and swap it in all three places.
- [ ] Server runs Ubuntu 22.04 (standard updates end April 2027). Before then, either
      attach free Ubuntu Pro (`sudo pro attach <token>`) or upgrade in place:
      run `deploy/backup.sh` first, then `sudo do-release-upgrade`.
