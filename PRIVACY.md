# Privacy

This explains, in plain language, what the SurrounDead feedback bot keeps about you, why, and for how long.
It is written for players. If anything here is unclear, ask a moderator in our Discord server
(discord.gg/Surroundead).

**Effective:** January 1, 2027

**Reading the law lines.** Under each heading, a *Law* line names the rules that part of this page answers to, so
you can see what it is meant to protect. "GDPR" is the EU's General Data Protection Regulation (Regulation (EU)
2016/679). "UK GDPR" is the same text as kept in UK law, together with the Data Protection Act 2018; its
articles are numbered the same way, so an Art. number here applies to both. "Cal." means California statutes.

## Who is responsible

*Law: GDPR and UK GDPR Art. 4(7) (who counts as the controller) and Art. 13(1)(a) (name and contact details must be given). Cal. Bus. & Prof. Code §22575(b) (CalOPPA: a policy must be posted and say how to reach the operator).*

The bot is a hobby project run by one volunteer maintainer (Rattles) for the SurrounDead community. The
maintainer acts as the Data Controller and is responsible for determining how and why personal data is
processed, ensuring it is only collected when necessary for the purposes below.

The game's developers do not run the bot and have no access to its database. They can read the reports people
submit (see "Who can see what"), and can see who sent them. Please do not contact the developers or anyone credited
to the game about this bot: only the maintainer and moderation staff can help.

**Contact:** privacy@rattles.dev

## What it keeps

*Law: GDPR and UK GDPR Art. 5(1)(a) and (c) (fair, transparent, and only what is needed). Cal. Civ. Code §1798.100(a)(1) (CCPA notice of categories collected) and Cal. Bus. & Prof. Code §22575(b) (CalOPPA: categories of personal information collected).*

When you press **Submit** in the report panel, it saves to the database:
- **Your Discord user ID.** A number, not your name. It is used so staff can follow up on your report if needed, and
  to deal with misuse of the bot (see "Why").
- **What you wrote:** the title, description, and any steps, plus the dropdown choices.
- **One screenshot, if you add one.** It is re-saved as a plain PNG or JPEG, which removes hidden data such as GPS
  location or the device it came from. **Screenshots can still show anything visible in the picture** (names, chat,
  server details), so please check before you add one. The same goes for anything you type: if you put your name
  or contact details in a report, they are part of the report.

It does **not** keep your username, avatar, messages elsewhere, IP address, or anything you did not submit.
Nothing is saved until you press Submit. An unfinished draft lives only in the bot's memory and is thrown away after
15 minutes of inactivity.

## Why, and on what basis

*Law: GDPR and UK GDPR Art. 5(1)(b) (a stated purpose, not reused for others), Art. 6(1)(f) (legitimate interests) and Art. 13(1)(c)-(d) (the purposes and basis must be stated). Cal. Civ. Code §1798.100(a)(1) and (c) (purposes stated; use must be reasonably necessary and proportionate to them).*

We use this data for two purposes:
1. **To improve the game:** fix bugs, consider suggestions, and ask you a follow-up question if that is needed.
2. **To protect the bot and the community from misuse:** for example spam, harassment, or deliberately false or
   malicious reports, so that the people responsible can be identified and moderation action can be taken.

Under the EU/UK GDPR, our basis for both is **legitimate interests** (Article 6(1)(f)): keeping a free feedback tool
working and keeping the community safe, which we believe is proportionate because we collect very little, restrict
who can see it, and delete it on a schedule. You may object at any time (see "Your rights").

## Who can see what

*Law: GDPR and UK GDPR Art. 5(1)(f) and Art. 32 (integrity and confidentiality), Art. 25 (privacy by design), Art. 13(1)(e) (who receives the data). Cal. Civ. Code §1798.100(e) and §1798.81.5 (reasonable security for personal information).*

- **Report contents (without your user ID)** are visible to the SurrounDead development team and moderation staff,
  in the private staff channel and in an internal dashboard (planned, not built yet). They use it only to improve the
  game. Report cards and the dashboard never show your Discord user ID, with only your server nickname appearing on report cards. Nobody else has access.
- **Staff review each report first.** A moderator approves or denies it in the staff channel, and can undo that.
  Only approved reports appear on the dashboard.
- **Your Discord user ID** is in the database, which only the maintainer can open. **Moderators** (anyone with the Ban
  Members permission in the server) can also see who sent a report: a **Who sent this?** button on the report's full
  card replies privately, to the moderator who pressed it, with your Discord account as a mention. It is there so a
  moderator can ask the reporter a question or deal with misuse of the bot, and it is used for nothing else. The
  reply is not posted in any channel, the bot keeps no record of who looked, and it stops working when your ID is
  removed (see "How long"). People without that permission, including the development team if they are not
  moderators, cannot use it, and the dashboard never shows it.
- Any moderation action itself (for example a server ban) is handled with Discord's own moderation tools under the
  server rules and Discord's terms. It is not recorded in this database.

## How long

*Law: GDPR and UK GDPR Art. 5(1)(e) (kept no longer than necessary) and Art. 13(2)(a) (the retention period must be stated). Cal. Civ. Code §1798.100(a)(3) (CCPA notice of how long each category is kept).*

- Your Discord user ID is **deleted 7 days after your report is closed**. The report stays, anonymously.
  You can also delete it yourself at any time with `/forget-me` (see "Your rights").
- A report that staff **deny** (for example spam or something off-topic) is **deleted completely 72 hours after it is
  denied**: the text, any screenshot, its card in the private staff channel, and your ID. Staff can undo a denial
  before then, and the report goes back to waiting for review. Copies in backups are gone within a further 14 days.
- If a report stays open, your ID is still removed **180 days** after your most recent report.
- These periods also apply to the misuse purpose: the ID can be used to identify someone while it is kept, and is
  deleted on the same schedule.
- Backups are deleted after **14 days**, so a removed ID is gone from backups within a further 14 days.
- The text of every other report stays, without your ID, so the community's bug history is kept.
- Screenshots stay in the private staff channel along with the report card, except those of a denied report, which
  are deleted with it (see above). Deleting other screenshots automatically is not built yet. You can ask for your
  whole report to be removed, however (see "Your rights" below).

## Your rights

*Law: GDPR and UK GDPR Art. 12(3) (answer within one month), Art. 15 (access), Art. 16 (correction), Art. 17 (erasure), Art. 18 (restriction), Art. 21 (objection), Art. 77 (complain to a regulator). Cal. Civ. Code §1798.105 (delete), §1798.106 (correct), §1798.110 (know), §1798.130(a)(2) (45 days to respond); Cal. Bus. & Prof. Code §22575(b) (how to review and change your information).*

You can ask to **see**, **correct** or **delete** your data, or to **object** to it being kept or used, at any time.
To do that, email the contact address above from, or mentioning, your Discord username, and say which report you mean
(the report number from your confirmation message is enough). We may ask you to prove the Discord account is yours,
for example by messaging a moderator from it, before we show or delete anything. The maintainer will answer within
30 days. Deletion removes your user ID from the database right away; copies in backups are gone within 14 days.

You can also do the two most common things yourself, in Discord, without waiting for an answer:
- **`/my-data`** shows, only to you, the reports that are still linked to your Discord user ID (number, type,
  status, date and title), and nothing about anyone else.
- **`/forget-me`** asks you to confirm, then deletes your Discord user ID from the database right away. Every
  report you sent stays, but nothing links it to you any more, and an unsent report draft is thrown away.
  It cannot be undone, and copies in backups are gone within 14 days. It does not remove what you wrote or
  showed in a report (the text and any screenshot are part of the report, in the private staff channel): ask a
  moderator or email the contact address if you want a report or screenshot removed too.

The right to take your data with you (GDPR Art. 20, "portability") applies only to data we hold because you agreed or
because of a contract. We hold yours for legitimate interests, so it does not apply here.

Depending on where you live (for example the EU, the UK, California or Canada) you may have further legal rights,
and you may complain to your local privacy regulator: your national data protection authority in the EU, the
Information Commissioner's Office (ICO, ico.org.uk) in the UK, or the California Attorney General or California
Privacy Protection Agency. We would appreciate the chance to put things right first: this
is a solo project, and while the maintainer has taken great care to protect your privacy, gaps could still exist. If
you tell us about one, we will fix it in a timely manner. Using the bot is optional.

## Where it lives

*Law: GDPR and UK GDPR Art. 13(1)(f) (you must be told if data goes to another country) and Chapter V, Arts. 44-49 (rules for transfers abroad).*

The database runs on a single private server rented from Oracle Cloud, reachable only by the maintainer. Backups
are encrypted and stored in Oracle Object Storage. **Both are in the United States (Ashburn, Virginia).** If you are
in the EU or UK, that means your data is transferred to the US. Because the bot runs on Discord, your use of Discord
is also covered by Discord's own privacy policy.

## Sharing

*Law: GDPR and UK GDPR Art. 13(1)(e) (who receives the data) and Art. 5(1)(b). Cal. Civ. Code §1798.120 (the right to opt out of sale or sharing) and Cal. Bus. & Prof. Code §22575(b) (disclosure of third-party sharing).*

Your data is not sold, shared with advertisers or used for anything other than the two purposes above. It may be
disclosed if the law requires it.

## Children

*Law: United States: Children's Online Privacy Protection Act, 15 U.S.C. §§6501-6506 and 16 C.F.R. Part 312 (under 13). EU: GDPR Art. 8 (the age at which a child can consent is set between 13 and 16 by each country; it matters only where consent is the basis, and ours is legitimate interests). UK: Data Protection Act 2018 s.9 (age 13) and the ICO's Age Appropriate Design Code ("Children's code", s.123), which applies to services young people are likely to use.*

Discord requires users to be at least 13 (higher in some countries). This bot is not aimed at children and does not
knowingly collect anything from anyone under that age. Because a game community can include teenagers, we keep to
the same rules for everyone: we collect little, show nothing about you publicly, and delete on a schedule.

## For California residents

*Law: California Consumer Privacy Act, Cal. Civ. Code §1798.100 and following; business thresholds at §1798.140(d). California Online Privacy Protection Act, Cal. Bus. & Prof. Code §§22575-22579.*

- **The CCPA** covers for-profit businesses above certain size or data-selling thresholds. This is a volunteer
  project with no income, and we do not believe it meets them. We follow the same rights anyway (see "Your rights").
- We **do not sell or share** personal information, including for cross-context behavioral advertising.
- **Do Not Track:** the bot has no website and does not track you across other sites or services, so there is
  nothing for a Do Not Track signal to change. Apart from Discord (which runs the platform) and our hosting
  provider (see "Where it lives"), no other party collects information about you through it.
- You can review, correct, or delete your information as described under "Your rights".

## Changes

*Law: GDPR and UK GDPR Art. 12(1) (information must be clear and easy to find). Cal. Bus. & Prof. Code §22575(b) (how users are told of material changes, and the policy's effective date).*

If this document changes, the change is announced in the bot's changelog channel, and the effective date at the top
is updated.
