"""
Collector's Ambition Alerts UK — Custom Picker Bot
Your own alert picker, not a copy of Galar's bot.

Buttons: Stores | All shops | Alerts | My regions | Edit alerts | Everything | Clear | Hide #all-alerts

Run: DISCORD_BOT_TOKEN=... DISCORD_GUILD_ID=1576390344432418907 python picker_bot.py
Then in Discord: /post_picker in #select-alerts (owner / Moderator only)

Requires discord.py 2.x, Server Members Intent on in the Developer Portal.
Bot role must be above all alert roles in Server Settings > Roles.
"""
import os
import sqlite3
from pathlib import Path

# Load .env if present (Wispbyte / local runs) — no extra dependency needed.
# Real environment variables still win over .env values.
_env_path = Path(__file__).with_name(".env")
if _env_path.exists():
    for _line in _env_path.read_text().splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _v = _line.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import discord
from discord import app_commands
from discord.ext import commands

GUILD_ID = int(os.environ.get("DISCORD_GUILD_ID", "1576390344432418907"))
TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")
if not TOKEN:
    raise SystemExit(
        "DISCORD_BOT_TOKEN is not set. Add it in Wispbyte Startup Variables, "
        "or create a .env file next to picker_bot.py with "
        "DISCORD_BOT_TOKEN=your_token_here"
    )
SELECT_CHANNEL_ID = os.environ.get("SELECT_ALERTS_CHANNEL_ID") or None
DB_PATH = Path(__file__).with_name("picker.db")

SHOPS = [
    "Smyths", "Costco", "GAME", "The Entertainer", "B&M", "Waterstones", "HMV",
    "Argos", "Tesco", "Asda", "Sainsburys", "Menkind", "Miniso", "Hobbycraft",
    "Sports Direct", "Selfridges", "Harrods", "TG Jones", "WHSmith", "Rymans",
    "Magic Madhouse", "Total Cards", "Chaos Cards", "The Card Vault",
    "Titan Cards", "Hokey Poke Games", "John Lewis", "Very", "Hills Cards",
    "JD Williams", "Pokemon Center UK", "Amazon UK",
]

SETS = [
    "Delta Reign", "30th Celebration", "Prismatic Evolutions", "Ascended Heroes",
    "Phantasmal Flames", "Mega Evolution", "Destined Rivals", "Surging Sparks",
    "Pokemon 151", "Mega Forces Tin", "Pitch Black", "Chaos Rising",
]

REGIONS = [
    "North East", "North West", "Midlands", "London", "South", "Scotland",
    "Wales", "Northern Ireland",
]

CAPS = ["0", "5", "10", "20"]  # % over UK RRP allowed


# ---------- storage ----------
def db():
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "CREATE TABLE IF NOT EXISTS prefs ("
        " user_id INTEGER PRIMARY KEY,"
        " shops TEXT DEFAULT '', sets TEXT DEFAULT '',"
        " cap TEXT DEFAULT '0', region TEXT DEFAULT '', hide_all INTEGER DEFAULT 0)"
    )
    return con


def get_prefs(user_id: int) -> dict:
    con = db()
    row = con.execute(
        "SELECT shops, sets, cap, region, hide_all FROM prefs WHERE user_id=?",
        (user_id,),
    ).fetchone()
    con.close()
    if not row:
        return {"shops": [], "sets": [], "cap": "0", "region": "", "hide_all": 0}
    return {
        "shops": [s for s in row[0].split(",") if s],
        "sets": [s for s in row[1].split(",") if s],
        "cap": row[2],
        "region": row[3],
        "hide_all": row[4],
    }


def save_prefs(user_id: int, prefs: dict):
    con = db()
    con.execute(
        "INSERT INTO prefs (user_id, shops, sets, cap, region, hide_all)"
        " VALUES (?,?,?,?,?,?)"
        " ON CONFLICT(user_id) DO UPDATE SET"
        " shops=excluded.shops, sets=excluded.sets, cap=excluded.cap,"
        " region=excluded.region, hide_all=excluded.hide_all",
        (
            user_id,
            ",".join(prefs["shops"]),
            ",".join(prefs["sets"]),
            prefs["cap"],
            prefs["region"],
            prefs["hide_all"],
        ),
    )
    con.commit()
    con.close()


# ---------- roles ----------
async def get_or_create_role(guild: discord.Guild, name: str) -> discord.Role:
    role = discord.utils.get(guild.roles, name=name)
    if role is None:
        role = await guild.create_role(name=name, mentionable=True)
    return role


async def sync_roles(member: discord.Member, prefs: dict):
    """Make the member's roles match their saved prefs."""
    guild = member.guild
    # Shop roles
    for shop in SHOPS:
        role = await get_or_create_role(guild, f"Shop — {shop}")
        if shop in prefs["shops"]:
            if role not in member.roles:
                await member.add_roles(role)
        else:
            if role in member.roles:
                await member.remove_roles(role)
    # Set roles
    for set_name in SETS:
        role = await get_or_create_role(guild, f"Set — {set_name}")
        if set_name in prefs["sets"]:
            if role not in member.roles:
                await member.add_roles(role)
        else:
            if role in member.roles:
                await member.remove_roles(role)
    # Region role
    for region in REGIONS:
        role = await get_or_create_role(guild, f"Region — {region}")
        if region == prefs["region"] and region:
            if role not in member.roles:
                await member.add_roles(role)
        else:
            if role in member.roles:
                await member.remove_roles(role)
    # Hide #all-alerts
    hide_role = await get_or_create_role(guild, "Hide All Alerts")
    all_alerts = discord.utils.get(guild.text_channels, name="all-alerts")
    if all_alerts:
        await all_alerts.set_permissions(
            hide_role, view_channel=not bool(prefs["hide_all"])
        )
    if prefs["hide_all"]:
        if hide_role not in member.roles:
            await member.add_roles(hide_role)
    else:
        if hide_role in member.roles:
            await member.remove_roles(hide_role)


def summary_text(prefs: dict) -> str:
    return (
        f"**Your alerts**\n"
        f"🛒 Shops: {', '.join(prefs['shops']) or 'none — tap Stores'}\n"
        f"🎯 Sets: {', '.join(prefs['sets']) or 'none — tap Alerts'}\n"
        f"💷 Price cap: within {prefs['cap']}% of UK RRP\n"
        f"📍 Region: {prefs['region'] or 'none — tap My regions'}\n"
        f"🔕 Hide #all-alerts: {'on' if prefs['hide_all'] else 'off'}\n"
        f"\nPokemon Center, Amazon invites, giveaways and big Pokemon news are on for everyone."
    )


# ---------- UI ----------
class ShopSelect(discord.ui.Select):
    # Discord allows max 25 options per select. SHOPS has 32, so we split
    # it into two selects. Each callback merges its subset with the other
    # subset's saved shops, instead of overwriting them.
    def __init__(self, prefs, shops_subset, placeholder):
        self.shops_subset = shops_subset
        options = [
            discord.SelectOption(label=s, default=s in prefs["shops"])
            for s in shops_subset
        ]
        super().__init__(
            placeholder=placeholder,
            min_values=0, max_values=len(options), options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        prefs = get_prefs(interaction.user.id)
        kept = [s for s in prefs["shops"] if s not in self.shops_subset]
        prefs["shops"] = kept + list(self.values)
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message(
            f"Shops saved: {', '.join(prefs['shops']) or 'none'}",
            ephemeral=True,
        )


class SetSelect(discord.ui.Select):
    def __init__(self, prefs):
        options = [
            discord.SelectOption(label=s, default=s in prefs["sets"])
            for s in SETS
        ]
        super().__init__(
            placeholder="Pick the sets you want at ANY shop",
            min_values=0, max_values=len(options), options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        prefs = get_prefs(interaction.user.id)
        prefs["sets"] = list(self.values)
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message(
            f"Sets saved: {', '.join(prefs['sets']) or 'none'}",
            ephemeral=True,
        )


class CapSelect(discord.ui.Select):
    def __init__(self, prefs):
        options = [
            discord.SelectOption(
                label=f"Within {c}% of RRP", value=c, default=c == prefs["cap"]
            )
            for c in CAPS
        ]
        super().__init__(placeholder="Price cap", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        prefs = get_prefs(interaction.user.id)
        prefs["cap"] = self.values[0]
        save_prefs(interaction.user.id, prefs)
        await interaction.response.send_message(
            f"Price cap saved: within {prefs['cap']}% of UK RRP",
            ephemeral=True,
        )


class RegionSelect(discord.ui.Select):
    def __init__(self, prefs):
        options = [
            discord.SelectOption(label=r, default=r == prefs["region"])
            for r in REGIONS
        ]
        super().__init__(placeholder="Pick your region", min_values=0, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        prefs = get_prefs(interaction.user.id)
        prefs["region"] = self.values[0] if self.values else ""
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message(
            f"Region saved: {prefs['region'] or 'none'}",
            ephemeral=True,
        )


class PickerView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Stores", emoji="🛒", style=discord.ButtonStyle.primary, custom_id="picker:stores")
    async def stores(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        view = discord.ui.View(timeout=180)
        # 32 shops > Discord's 25-option limit, so split into two menus
        view.add_item(ShopSelect(prefs, SHOPS[:25], "Shops 1/2 — tick the shops you want"))
        view.add_item(ShopSelect(prefs, SHOPS[25:], "Shops 2/2 — tick the shops you want"))
        await interaction.response.send_message(
            "Tick the shops you want pinged for. Untick to turn one off. "
            "Pick from both menus — your choices are saved together.",
            view=view, ephemeral=True,
        )

    @discord.ui.button(label="All shops", emoji="⭐", style=discord.ButtonStyle.secondary, custom_id="picker:all_shops")
    async def all_shops(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        prefs["shops"] = list(SHOPS)
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message("All shops on.", ephemeral=True)

    @discord.ui.button(label="Alerts", emoji="🎯", style=discord.ButtonStyle.primary, custom_id="picker:alerts")
    async def alerts(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        view = discord.ui.View(timeout=180)
        view.add_item(SetSelect(prefs))
        view.add_item(CapSelect(prefs))
        await interaction.response.send_message(
            "Pick your sets, and a price cap within % of UK RRP.",
            view=view, ephemeral=True,
        )

    @discord.ui.button(label="My regions", emoji="📍", style=discord.ButtonStyle.secondary, custom_id="picker:regions")
    async def regions(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        view = discord.ui.View(timeout=180)
        view.add_item(RegionSelect(prefs))
        await interaction.response.send_message(
            "Pick your region for in-store sightings.",
            view=view, ephemeral=True,
        )

    @discord.ui.button(label="Edit alerts", emoji="✏️", style=discord.ButtonStyle.secondary, custom_id="picker:edit")
    async def edit(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        await interaction.response.send_message(summary_text(prefs), ephemeral=True)

    @discord.ui.button(label="Everything", emoji="⚡", style=discord.ButtonStyle.success, custom_id="picker:everything")
    async def everything(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        prefs["shops"] = list(SHOPS)
        prefs["sets"] = list(SETS)
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message(
            "Everything on — all shops + all sets.", ephemeral=True
        )

    @discord.ui.button(label="Clear", emoji="🧹", style=discord.ButtonStyle.danger, custom_id="picker:clear")
    async def clear(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = {"shops": [], "sets": [], "cap": "0", "region": "", "hide_all": 0}
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message("All alerts off.", ephemeral=True)

    @discord.ui.button(label="Hide #all-alerts", emoji="🔕", style=discord.ButtonStyle.secondary, custom_id="picker:hide")
    async def hide(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_prefs(interaction.user.id)
        prefs["hide_all"] = 0 if prefs["hide_all"] else 1
        save_prefs(interaction.user.id, prefs)
        await sync_roles(interaction.user, prefs)
        await interaction.response.send_message(
            "Hide #all-alerts: on" if prefs["hide_all"] else "Hide #all-alerts: off — #all-alerts is visible again.",
            ephemeral=True,
        )


PICKER_TEXT = (
    "🔔 **YOUR ALERTS, YOUR WAY**\n\n"
    "You're pinged for the shops you tick, plus the sets you pick at ANY shop.\n"
    "Untick a shop and it goes quiet (except for your sets and price cap).\n\n"
    "🛒 **Stores** — tick the shops you want pinged for.\n"
    "⭐ **All shops** — every shop in one tap.\n"
    "🎯 **Alerts** — your sets and a price cap (within % of UK RRP), both at any shop; pre-orders and new listings in #preorders.\n"
    "📍 **My regions** — get pinged when members spot stock in shops near you.\n"
    "✏️ **Edit alerts** — see what's on / off.\n"
    "⚡ **Everything** — all shops + every alert type in one tap.\n"
    "🧹 **Clear** — all off.\n"
    "🔕 **Hide #all-alerts** — seeing alerts twice? Every alert pings in its shop's channel; this hides the copy in #all-alerts (tap again to bring it back).\n\n"
    "🔔 Pokemon Center, Amazon invites, giveaways and big Pokemon news are on for everyone.\n\n"
    "Collector's Ambition Alerts UK — free UK Pokemon alerts"
)


# ---------- bot ----------
class PickerBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        self.add_view(PickerView())  # persistent buttons, survive restarts
        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)


bot = PickerBot()


@bot.tree.command(name="post_picker", description="Post the alert picker in #select-alerts (owner / Moderator only)")
async def post_picker(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.manage_guild:
        await interaction.response.send_message("Only the server owner / Moderator can do that.", ephemeral=True)
        return
    channel = interaction.channel
    if SELECT_CHANNEL_ID:
        channel = bot.get_channel(int(os.environ["SELECT_ALERTS_CHANNEL_ID"])) or channel
    try:
        msg = await channel.send(PICKER_TEXT, view=PickerView())
    except discord.Forbidden:
        await interaction.response.send_message(
            "I can't send messages in this channel. In Discord, go to "
            "#select-alerts > Edit Channel > Permissions, add the "
            "'Collectors Ambition Alerts' bot role, and allow Send Messages, "
            "Embed Links, and Manage Messages. Then run /post_picker again.",
            ephemeral=True,
        )
        return
    try:
        await msg.pin()
    except (discord.Forbidden, discord.HTTPException):
        pass
    await interaction.response.send_message("Picker posted.", ephemeral=True)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} — picker bot ready for guild {GUILD_ID}")


if __name__ == "__main__":
    db().close()
    bot.run(TOKEN)
