# Collector's Ambition Alerts UK — Custom Picker Bot

This is the bot behind #select-alerts. It is NOT a clone of Galar's bot — it is
your own code, for your own server (ID 1576390344432418907).

What it does, like Galar's picker:
- Buttons under the #select-alerts message: Stores, All shops, Alerts, My regions,
  Edit alerts, Everything, Clear, Hide #all-alerts
- Stores: pick the shops you want pinged for
- Alerts: pick the sets you want at ANY shop, plus a price cap within % of UK RRP
- My regions: pick your region for in-store sightings
- Everything: all shops + every alert type in one tap
- Clear: all off
- Hide #all-alerts: hides the duplicate copy in #all-alerts (tap again to bring it back)
- Edit alerts: shows what you currently have on / off

It stores each member's choices in a small SQLite database (`picker.db`),
and assigns / removes Discord roles to match. The stock-alert bot then only
needs to ping the right roles — it does not need to know about the picker.

## Roles it uses / creates

- Shop roles: `Shop — Smyths`, `Shop — Costco`, `Shop — GAME`, etc.
- Set roles: `Set — Delta Reign`, `Set — 30th Celebration`, etc.
- `Alert — Pokemon Center`, `Alert — Amazon UK`, `Alert — RRP Only`,
  `Alert — Preorders`, `Alert — Sale / Price Drop` — already in your server
- Region roles: `Region — North East`, `Region — London`, etc.
- `Hide All Alerts` — denies View Channel on #all-alerts for that member

The bot's role must be ABOVE all of these roles in Server Settings > Roles,
or Discord will refuse to assign them.

## Setup

1. Discord Developer Portal — https://discord.com/developers/applications
   - New Application: "Collectors Ambition Alerts"
   - Bot > Reset Token — copy it, never share it, never paste it in chat
   - Bot > Privileged Gateway Intents: turn ON Server Members Intent
   - OAuth2 > URL Generator: scope `bot`, permissions:
     Manage Roles, Manage Channels, Send Messages, Embed Links, Read Message History
   - Invite the bot to Collector's Ambition Alerts UK with that URL

2. On the machine that will run it (your PC for now, a VPS later):
```
cd picker-bot
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edit .env — see below, never commit it
python picker_bot.py
```

3. `.env`:
```
DISCORD_BOT_TOKEN=your_bot_token_here
DISCORD_GUILD_ID=1576390344432418907
SELECT_ALERTS_CHANNEL_ID=   # right-click #select-alerts > Copy Channel ID, or leave blank and use /post_picker
```

4. In Discord, run `/post_picker` in #select-alerts (server owner / Moderator only).
   That posts the "YOUR ALERTS, YOUR WAY" message with the buttons, and pins it.
   The buttons are persistent — they keep working after a bot restart.

## Smyths finder

`/post_smyths` in #smyths-finder (server owner / Moderator only) posts the
Smyths finder message, with buttons:
- **Pick my stores** — tick up to 5 Smyths stores near you (town names)
- **Check stock** — pick a hot product, the bot checks Smyths' search page
  and tells only you the answer (ephemeral)
- **Only my stores** — only get Smyths pings for your 5 stores
- **All Smyths alerts** — get all Smyths pings again

Saved in `picker.db` (`smyths_prefs` table). Honest limit: Smyths sits behind
Imperva and often returns 403 to automated checks from a datacentre IP.
When that happens the bot says so plainly and does not fake a stock result.
Auto DM alerts when a picked store gets stock need a working Smyths checker
first (Distill monitor, or a browser-session checker) — v1 is pick + on-demand
check, not round-the-clock polling.

## How the stock bot uses this

When the Pokémon alert bot posts an alert, it should ping:
- the shop role for that shop, e.g. `<@&Shop — Smyths role id>`
- the set role for that set, e.g. `<@&Set — Delta Reign role id>`
- `Alert — RRP Only` if price <= RRP, `Alert — Pokemon Center` for PC UK, etc.

That is a later wiring step — the picker works on its own first.

## Running 24/7

Same problem as the stock bot: this bot only answers while the machine it runs
on is on. Use the same host as the stock bot when you get a VPS on payday.
A systemd unit is in `picker-bot.service` — copy it to /etc/systemd/system/
and change the paths / user to match your host.

## Files

- `picker_bot.py` — the whole bot
- `requirements.txt` — discord.py
- `.env.example` — config, no secrets
- `picker-bot.service` — systemd unit for Linux hosts
