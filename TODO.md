# TODO

- [ ] (hello@rattles.dev is a placeholder in PRIVACY.md and .env.example; swap it for the real address
      once it exists, in both files and on the server's .env.) Set up a separate contact email for the tool via Cloudflare Email Routing
      (not tied to my name or personal email). Use it as the privacy/deletion contact
      in PRIVACY.md and the bot's privacy notice.
- [ ] Server runs Ubuntu 22.04 (standard updates end April 2027). Before then, either
      attach free Ubuntu Pro (`sudo pro attach <token>`) or upgrade in place:
      run `deploy/backup.sh` first, then `sudo do-release-upgrade`.
