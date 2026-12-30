# shellcheck shell=bash
# Is this release tag really from the maintainer? Sourced by update.sh, not run.
#
# Release tags must be SSH-signed (git tag -s, gpg.format ssh) by a key listed in the allowed-signers file.
# That file lives outside the checkout (default /etc/sdbot/allowed_signers; UPDATE_ALLOWED_SIGNERS in .env
# changes the path). There is deliberately no setting that skips the check: whatever cannot be verified is
# not deployed, nothing is touched, and the next run tries again. See deploy/SIGNING.md.

refuse() {
    echo "error: not deploying $1: $2" >&2
    exit 1
}

# verify_release vX.Y.Z  ->  sets release_sha to the verified commit. Build that SHA, never the name again.
verify_release() {
    local tag="$1" signers tag_object
    signers="$(env_get_optional UPDATE_ALLOWED_SIGNERS)"
    signers="${signers:-/etc/sdbot/allowed_signers}"
    [[ -s "$signers" ]] || refuse "$tag" "allowed signers file ${signers} is missing or empty"
    tag_object="$(git rev-parse --verify --quiet "refs/tags/${tag}")" || refuse "$tag" "tag cannot be resolved"
    [[ "$(git cat-file -t "$tag_object")" == tag ]] || refuse "$tag" "tag is not an annotated, signed tag"
    # -c on the command line beats anything in the repository's own git config. Output is dropped on purpose.
    git -c gpg.format=ssh -c "gpg.ssh.allowedSignersFile=${signers}" verify-tag "$tag_object" >/dev/null 2>&1 ||
        refuse "$tag" "tag is not signed by an allowed key"
    # A signed tag object copied under another name would verify, so the name inside it must match.
    [[ "$(git cat-file tag "$tag_object" | sed -n 's/^tag //p' | head -n 1)" == "$tag" ]] ||
        refuse "$tag" "the signed tag names a different version"
    release_sha="$(git rev-parse --verify "${tag_object}^{commit}")" || refuse "$tag" "tag does not point to a commit"
    git merge-base --is-ancestor "$release_sha" origin/main || refuse "$tag" "the tagged commit is not on main"
}
