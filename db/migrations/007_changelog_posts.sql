-- 007: where release notes are posted, and which versions each channel has already had.
-- Channel and message IDs identify places, not people. Nothing here is about a user.

-- The one channel that receives release notes, set with /set-changelog-channel.
-- `announce_after` is the version the bot was running when the channel was chosen: only newer
-- releases are announced on their own, so choosing a channel never floods it with old notes
-- (that is what /backfill-changelog is for).
CREATE TABLE changelog_channel (
    id              BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),  -- allows a single row
    channel_id      BIGINT NOT NULL,
    announce_after  TEXT NOT NULL CHECK (announce_after ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per release note posted. Keyed by channel, so a new channel (or a new server) starts
-- with nothing posted and can be filled in from the changelog.
CREATE TABLE changelog_posts (
    channel_id  BIGINT NOT NULL,
    version     TEXT NOT NULL CHECK (version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
    message_id  BIGINT NOT NULL,
    posted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (channel_id, version)
);
