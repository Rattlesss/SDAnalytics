# Signing releases

The server deploys a release tag only if it is signed by a key the server trusts. If someone got into
the maintainer's GitHub account, they could still push a tag, but the server would refuse it because
they do not hold the signing key.

The check is in `deploy/verify.sh`, run by `deploy/update.sh`. It **fails closed**: with no allowed-signers
file, an unsigned tag, a tag from another key, or any error, nothing is deployed, no backup is taken, and
the next run tries again. There is no setting that turns the check off.

## ROLLOUT ORDER (read before releasing the version that adds this)

Do these in order, or the updater refuses every tag and deploys stall:

1. Create the signing key and the allowed-signers file on the server (below).
2. Set up signing on your computer and **sign the tag for the release that adds this check too**
   (`git tag -s`), then check it with `git verify-tag` as shown below.
3. Only then merge and tag. The server's existing updater deploys that release. From then on the new
   updater is running, and every later tag must be signed.

Old unsigned tags are not retro-verified. The server only checks the tag it is about to deploy; versions
already running stay as they are.

## 1. Make a signing key (on your computer)

Use a key that is separate from your GitHub login. Best is a hardware security key:

```bash
ssh-keygen -t ed25519-sk -f ~/.ssh/sdbot_signing -C "sdbot release signing"
```

If you have no hardware key, use a normal key **with a passphrase**:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/sdbot_signing -C "sdbot release signing"
```

Keep the private key off the server and out of the repository. The `.pub` file is safe to share.

## 2. Tell git to sign with it

```bash
git config gpg.format ssh
git config user.signingkey ~/.ssh/sdbot_signing.pub
```

(Add `--global` to use it in every repository.) Then create releases with a signed, annotated tag:

```bash
git tag -s v0.7.8 -m "v0.7.8"
git push origin v0.7.8
```

## 3. Trust the key on the server

The file lives outside the checkout, so a bad release cannot rewrite it. The default path is
`/etc/sdbot/allowed_signers`; set `UPDATE_ALLOWED_SIGNERS` in `.env` to use another path. It needs one line
per trusted key, in the form `name namespaces="git" <the contents of the .pub file>`:

```bash
sudo mkdir -p /etc/sdbot
echo "maintainer namespaces=\"git\" $(cat sdbot_signing.pub)" | sudo tee /etc/sdbot/allowed_signers
sudo chown root:root /etc/sdbot /etc/sdbot/allowed_signers
sudo chmod 755 /etc/sdbot && sudo chmod 644 /etc/sdbot/allowed_signers
```

(Copy `sdbot_signing.pub` to the server first.) The updater user only needs to read the file, not write it.

## Checking it

On your computer, before pushing a tag:

```bash
echo "maintainer namespaces=\"git\" $(cat ~/.ssh/sdbot_signing.pub)" > /tmp/allowed_signers
git -c gpg.ssh.allowedSignersFile=/tmp/allowed_signers verify-tag v0.7.8
```

On the server, run `deploy/update.sh` by hand. A refusal prints one line starting with
`error: not deploying`, saying which check failed.

## Changing or losing the key

Add the new public key as another line in the file before you sign with it. Remove a line to stop
trusting a key. If you lose the key, replace the line, then sign the next tag with the new key.
