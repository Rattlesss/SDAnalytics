-- 005: where report cards are posted, and which reports have one.
-- Channel and message IDs identify places, not people.

-- The one channel that receives report cards, set with /set-report-channel.
CREATE TABLE report_channel (
    id          BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),  -- allows a single row
    channel_id  BIGINT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per card posted, so /backfill can tell what a channel is missing.
CREATE TABLE report_cards (
    report_id   INTEGER NOT NULL REFERENCES reports (id) ON DELETE CASCADE,
    channel_id  BIGINT NOT NULL,
    message_id  BIGINT NOT NULL,
    posted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (report_id, channel_id)
);

-- A screenshot record means that report's card was posted.
INSERT INTO report_cards (report_id, channel_id, message_id)
SELECT report_id, discord_channel_id, discord_message_id FROM attachments;
