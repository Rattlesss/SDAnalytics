# Privacy

This explains, in plain language, what the SurrounDead feedback bot keeps about you, why, and for how long.
It is written for players. If anything here is unclear, ask a moderator in our Discord server
(discord.gg/Surroundead).

> **Status:** draft for the maintainer to review. The contact address is a placeholder.
> This is not legal advice.

## Who is responsible
The bot is a hobby project run by one volunteer maintainer (Rattles) for the SurrounDead community. The
maintainer decides what is collected and why, and is the person responsible for your data in this bot.

The game's developers do not run the bot and have no access to its database or to Discord user IDs. They can
read the reports people submit (see "Who can see what"). Please do not contact the developers or anyone credited
to the game about this bot: only the maintainer and moderation staff can help.

**Contact:** hello@rattles.dev *(placeholder address, will change)*

## What it keeps
When you press **Submit** in `/report`, it saves:
- **Your Discord user ID.** A number, not your name. It is used so staff can follow up on your report if needed, and
  to deal with misuse of the bot (see "Why").
- **What you wrote:** the title, description and any steps, plus the dropdown choices.
- **One screenshot, if you add one.** It is re-saved as a plain PNG or JPEG, which removes hidden data such as GPS
  location or the device it came from. **Screenshots can still show anything visible in the picture** (names, chat,
  server details), so please check before you add one. The same goes for anything you type: if you put your name
  or contact details in a report, they are part of the report.

It does **not** keep your username, avatar, messages elsewhere, IP address, or anything you did not submit.
Nothing is saved until you press Submit. An unfinished draft lives only in the bot's memory and is thrown away after
15 minutes of inactivity.

## Why, and on what basis
We use this data for two purposes:
1. **To improve the game:** fix bugs, consider suggestions, and ask you a follow-up question if that is needed.
2. **To protect the bot and the community from misuse:** for example spam, harassment, or deliberately false or
   malicious reports, so that the people responsible can be identified and moderation action can be taken.

Under the EU/UK GDPR, our basis for both is **legitimate interests** (Article 6(1)(f)): keeping a free feedback tool
working and keeping the community safe, which we believe is proportionate because we collect very little, restrict
who can see it, and delete it on a schedule. You may object at any time (see "Your rights").

## Who can see what
- **Report contents (without your user ID)** are visible to the SurrounDead development team and moderation staff,
  in the private staff channel and in an internal dashboard (planned, not built yet). They use it only to improve the
  game. Report cards and the dashboard never show your Discord user ID. Nobody else has access.
- **Your Discord user ID** can be seen only by the maintainer, who runs the database. A moderator can ask the
  maintainer for a user ID where there is a genuine need, for example to ask the reporter a question or to deal with
  misuse of the bot. The maintainer decides each request, grants it only where the need is clear, and keeps a note of
  what was asked and why.
- Any moderation action itself (for example a server ban) is handled with Discord's own moderation tools under the
  server rules and Discord's terms. It is not recorded in this database.

## How long
- Your Discord user ID is **deleted 7 days after your report is closed**. The report stays, anonymously.
- If a report stays open, your ID is still removed **180 days** after your most recent report.
- These periods also apply to the misuse purpose: the ID can be used to identify someone while it is kept, and is
  deleted on the same schedule.
- Backups are deleted after **14 days**, so a removed ID is gone from backups within a further 14 days.
- The report text stays, without your ID, so the community's bug history is kept.
- Screenshots stay in the private staff channel along with the report card. Deleting them automatically is not built
  yet. You can ask for yours to be removed.

## Your rights
You can ask to **see**, **correct** or **delete** your data, or to **object** to it being kept or used, at any time.
To do that, email the contact address above from, or mentioning, your Discord username, and say which report you mean
(the report number from your confirmation message is enough). We may ask you to prove the Discord account is yours,
for example by messaging a moderator from it, before we show or delete anything. The maintainer will answer within
30 days. Deletion removes your user ID from the database right away; copies in backups are gone within 14 days.
A command to do this yourself in Discord is planned.

Depending on where you live (for example the EU, the UK, California or Canada) you may have further legal rights,
and you may complain to your local privacy regulator. We would appreciate the chance to put things right first: this
is a solo project, and while the maintainer has taken great care to protect your privacy, gaps could still exist. If
you tell us about one, we will fix it in a timely manner. Using the bot is optional.

## Where it lives
The database runs on a single private server rented from Oracle Cloud, reachable only by the maintainer. Backups
are encrypted and stored in Oracle Object Storage. **Both are in the United States (Ashburn, Virginia).** If you are
in the EU or UK, that means your data is transferred to the US. Because the bot runs on Discord, your use of Discord
is also covered by Discord's own privacy policy.

## Sharing
Your data is not sold, shared with advertisers or used for anything other than the two purposes above. It may be
disclosed if the law requires it.

## Children
Discord requires users to be at least 13 (higher in some countries). This bot is not aimed at children and does not
knowingly collect anything from anyone under that age.

## Changes
If this document changes, the change is announced in the bot's changelog channel.
