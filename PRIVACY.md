# Privacy

This explains, in plain language, what the SurrounDead feedback bot keeps about you, why, and for how long.
It is written for players. If anything here is unclear, ask.

> **Status:** draft for the maintainer to review. The contact address is a placeholder and the server
> location still needs filling in (see "Where it lives"). This is not legal advice.

## Who is responsible
The bot is a hobby project run by one volunteer maintainer for the SurrounDead community.
It is not run by the game's developers.

**Contact:** hello@rattles.dev *(placeholder address, will change)*

## What it keeps
When you press **Submit** in `/report`, it saves:
- **Your Discord user ID.** A number, not your name. Used only so staff can follow up on your report.
- **What you wrote:** the title, description and any steps, plus the dropdown choices.
- **One screenshot, if you add one.** It is re-saved as a plain PNG or JPEG, which removes hidden data such
  as GPS location or the device it came from. **Screenshots can still show anything visible in the picture**
  (names, chat, server details), so please check before you add one.

It does **not** keep your username, avatar, messages elsewhere, IP address, or anything you did not submit.
Nothing is saved until you press Submit. An unfinished draft lives only in the bot's memory and is thrown away after
15 minutes of inactivity.

## Why
To fix bugs and consider suggestions, and to ask you a follow-up question if that is needed. The report cards in
the private staff channel never show your user ID. Only the maintainer, who runs the database, can see it.

## How long
- Your Discord user ID is **deleted 7 days after your report is closed**. The report stays, anonymously.
- If a report stays open, your ID is still removed **180 days** after your most recent report.
- Backups are deleted after **14 days**, so a removed ID is gone from backups within a further 14 days.
- The report text stays, without your ID, so the community's bug history is kept.
- Screenshots stay in the private staff channel along with the report card. Deleting them automatically
  is not built yet. You can ask for yours to be removed.

## Your rights
You can ask to **see**, **correct** or **delete** your data, or to object to it being kept, at any time.
To do that now, email the contact address above and say which report you mean (the report number from your
confirmation message is enough). The maintainer will answer within 30 days. Deletion removes your user ID from
the database right away; copies in backups are gone within 14 days. A command to do this yourself in Discord is planned.

Depending on where you live (for example the EU, UK, California or Canada) you may have further legal rights,
and you may complain to your local privacy regulator. Using the bot is optional.

## Where it lives
The database runs on a single private server rented from Oracle Cloud, reachable only by the maintainer.
Backups are encrypted and stored in Oracle Object Storage. **Server location: to be filled in by the maintainer.**
Because the bot runs on Discord, your use of Discord is also covered by Discord's own privacy policy.

## Sharing
Your data is not sold, shared with advertisers or used for anything but feedback on the game. It may be
disclosed if the law requires it.

## Children
Discord requires users to be at least 13. This bot is not aimed at children and does not knowingly collect anything
from anyone under 13.

## Changes
If this changes, the change is announced in the bot's changelog channel. The numbers above are checked by the
project's tests against the code, so they cannot quietly drift apart.
