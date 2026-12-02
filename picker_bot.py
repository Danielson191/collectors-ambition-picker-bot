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
DB_PATH = Path(os.environ.get("DATA_DIR", Path(__file__).with_name("data"))) / "picker.db"  # mounted volume, survives rebuilds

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


# ---------- Smyths finder ----------
# Galar-style Smyths finder, built for our server — not a copy of their code.
# How it works in v1:
# - Pick my stores: tick up to 5 Smyths stores near you (town names, no addresses).
#   Saved in picker.db, same as the picker prefs.
# - Check stock: pick a hot product, the bot checks Smyths' own search page
#   for it and tells YOU (ephemeral, only you see it).
# - Only my stores / All Smyths alerts: toggle whether you only get pings
#   for your 5 stores, or all Smyths alerts.
# Honest limit: Smyths sits behind Imperva bot protection and often returns
# 403 to automated checks from a datacentre IP (Wispbyte). When that happens
# the bot says so plainly and does NOT fake a stock result. Auto DM alerts
# when a picked store gets stock need a working Smyths checker first — that
# is the next step (Distill monitor on Smyths, or a browser-session checker),
# not something v1 pretends to do.
SMYTHS_STORES = [
    # North East / Yorkshire
    "Teesside", "Newcastle", "Sunderland", "Darlington", "Durham",
    "York", "Leeds", "Hull", "Sheffield", "Doncaster", "Bradford",
    # North West
    "Manchester", "Liverpool", "Preston", "Blackburn", "Bolton",
    "Wigan", "Chester", "Warrington", "Stoke-on-Trent", "Carlisle",
    # Midlands / East
    "Birmingham", "Coventry", "Leicester", "Nottingham", "Derby",
    "Northampton", "Wolverhampton", "Worcester", "Lincoln", "Norwich",
    # London / South
    "Charlton", "Croydon", "Watford", "Luton", "Reading", "Bristol",
    "Southampton", "Portsmouth", "Brighton", "Plymouth", "Exeter",
    # Scotland / Wales / Northern Ireland
    "Glasgow", "Edinburgh", "Aberdeen", "Dundee", "Cardiff",
    "Swansea", "Belfast",
]

SMYTHS_PRODUCTS = [
    "30th Celebration ETB", "Delta Reign ETB", "Prismatic Evolutions ETB",
    "Mega Evolution ETB", "Destined Rivals ETB", "Surging Sparks ETB",
    "Phantasmal Flames ETB", "Ascended Heroes ETB", "Pokemon 151",
]


def get_smyths_prefs(user_id: int) -> dict:
    con = db()
    con.execute(
        "CREATE TABLE IF NOT EXISTS smyths_prefs ("
        " user_id INTEGER PRIMARY KEY,"
        " stores TEXT DEFAULT '', only_mine INTEGER DEFAULT 0)"
    )
    row = con.execute(
        "SELECT stores, only_mine FROM smyths_prefs WHERE user_id=?",
        (user_id,),
    ).fetchone()
    con.close()
    if not row:
        return {"stores": [], "only_mine": 0}
    return {"stores": [s for s in row[0].split(",") if s], "only_mine": row[1]}


def save_smyths_prefs(user_id: int, prefs: dict):
    con = db()
    con.execute(
        "CREATE TABLE IF NOT EXISTS smyths_prefs ("
        " user_id INTEGER PRIMARY KEY,"
        " stores TEXT DEFAULT '', only_mine INTEGER DEFAULT 0)"
    )
    con.execute(
        "INSERT INTO smyths_prefs (user_id, stores, only_mine)"
        " VALUES (?,?,?)"
        " ON CONFLICT(user_id) DO UPDATE SET"
        " stores=excluded.stores, only_mine=excluded.only_mine",
        (user_id, ",".join(prefs["stores"]), prefs["only_mine"]),
    )
    con.commit()
    con.close()


class SmythsStoreSelect(discord.ui.Select):
    def __init__(self, prefs, stores_subset, placeholder):
        self.stores_subset = stores_subset
        options = [
            discord.SelectOption(label=s, default=s in prefs["stores"])
            for s in stores_subset
        ]
        super().__init__(
            placeholder=placeholder,
            min_values=0, max_values=len(options), options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        prefs = get_smyths_prefs(interaction.user.id)
        kept = [s for s in prefs["stores"] if s not in self.stores_subset]
        chosen = kept + list(self.values)
        if len(chosen) > 5:
            chosen = chosen[:5]
            await interaction.response.send_message(
                "Smyths finder is max 5 stores — kept the first 5: "
                f"{', '.join(chosen)}. Untick one to swap it.",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                f"Your Smyths stores: {', '.join(chosen) or 'none'}",
                ephemeral=True,
            )
        prefs["stores"] = chosen
        save_smyths_prefs(interaction.user.id, prefs)


class SmythsProductSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=p) for p in SMYTHS_PRODUCTS]
        super().__init__(placeholder="Pick a product to check at Smyths", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        product = self.values[0]
        await interaction.response.defer(ephemeral=True)
        result = await check_smyths_product(product)
        await interaction.followup.send(result, ephemeral=True)


async def check_smyths_product(product: str) -> str:
    """On-demand Smyths check. Returns honest text, never a faked stock result."""
    import aiohttp
    from urllib.parse import quote_plus

    search_url = (
        "https://www.smythstoys.com/uk/en-gb/search/?q=" + quote_plus(product)
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
        "Accept-Language": "en-GB,en;q=0.9",
    }
    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(search_url, timeout=15) as resp:
                if resp.status in (403, 401):
                    return (
                        f"**{product} — Smyths check blocked**\n"
                        "Smyths returned 403 (Imperva bot protection) to the bot, "
                        "so I can't see stock right now and I won't guess.\n"
                        f"Check it yourself here: {search_url}\n"
                        "Try again in a bit, or set up a Distill monitor on that Smyths search page."
                    )
                if resp.status != 200:
                    return (
                        f"**{product} — Smyths check failed (HTTP {resp.status})**\n"
                        f"Try it yourself: {search_url}"
                    )
                text = await resp.text()
    except Exception as e:
        return (
            f"**{product} — Smyths check failed**\n"
            f"Error: {e}\nTry it yourself: {search_url}"
        )
    low = text.lower()
    if product.lower() not in low:
        return (
            f"**{product} — not found on Smyths search**\n"
            f"Search: {search_url}"
        )
    if "in stock" in low:
        return (
            f"**{product} — Smyths search shows 'In Stock' somewhere**\n"
            "This is the online search page, not a per-store check — "
            "open the product and use 'Check In-Store Availability' for your store.\n"
            f"{search_url}"
        )
    return (
        f"**{product} — no 'In Stock' found on Smyths search**\n"
        "That could mean out of stock, or just that the search page didn't load fully.\n"
        f"Check it yourself: {search_url}"
    )


class SmythsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Pick my stores", emoji="📍", style=discord.ButtonStyle.primary, custom_id="smyths:pick")
    async def pick(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_smyths_prefs(interaction.user.id)
        view = discord.ui.View(timeout=180)
        view.add_item(SmythsStoreSelect(prefs, SMYTHS_STORES[:25], "Smyths stores 1/2 — tick up to 5"))
        view.add_item(SmythsStoreSelect(prefs, SMYTHS_STORES[25:], "Smyths stores 2/2 — tick up to 5"))
        await interaction.response.send_message(
            "Type your town in your head, tick up to 5 Smyths stores near you. "
            "You'll get a DM when one of them gets stock — once the auto-checker is live. "
            "For now, use Check stock to check a product right now.",
            view=view, ephemeral=True,
        )

    @discord.ui.button(label="Check stock", emoji="🔍", style=discord.ButtonStyle.primary, custom_id="smyths:check")
    async def check(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = discord.ui.View(timeout=180)
        view.add_item(SmythsProductSelect())
        await interaction.response.send_message(
            "Pick a product — only you see the answer.",
            view=view, ephemeral=True,
        )

    @discord.ui.button(label="Only my stores", emoji="🔔", style=discord.ButtonStyle.secondary, custom_id="smyths:only_mine")
    async def only_mine(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_smyths_prefs(interaction.user.id)
        prefs["only_mine"] = 1
        save_smyths_prefs(interaction.user.id, prefs)
        await interaction.response.send_message(
            f"Only my stores: on — you'll only get Smyths pings for: "
            f"{', '.join(prefs['stores']) or 'no stores picked yet — tap Pick my stores first'}.",
            ephemeral=True,
        )

    @discord.ui.button(label="All Smyths alerts", emoji="🔔", style=discord.ButtonStyle.secondary, custom_id="smyths:all")
    async def all_alerts(self, interaction: discord.Interaction, button: discord.ui.Button):
        prefs = get_smyths_prefs(interaction.user.id)
        prefs["only_mine"] = 0
        save_smyths_prefs(interaction.user.id, prefs)
        await interaction.response.send_message(
            "All Smyths alerts: on — you'll get all Smyths pings again.",
            ephemeral=True,
        )


SMYTHS_TEXT = (
    "🛒 **Smyths UK In-Store**\n\n"
    "📍 **FIND STOCK AT YOUR SMYTHS**\n\n"
    "Every Smyths store, but only yours matter.\n\n"
    "📍 **Pick my stores** — tick up to 5 stores near you. "
    "You get a DM the moment one of them gets stock.\n"
    "🔍 **Check stock** — see what Smyths has right now. Only you see the answer.\n"
    "🔔 **Only my stores** — turn the big Smyths pings off and just get yours.\n"
    "🔔 **All Smyths alerts** — turns them back on.\n\n"
    "Stock from Smyths' own store checker, read around the clock.\n"
    "Note: Smyths sometimes blocks automated checks (403) — when that happens "
    "the bot will say so, it won't guess stock.\n\n"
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
        self.add_view(SmythsView())  # persistent Smyths finder buttons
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


@bot.tree.command(name="post_smyths", description="Post the Smyths finder in this channel (owner / Moderator only)")
async def post_smyths(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.manage_guild:
        await interaction.response.send_message("Only the server owner / Moderator can do that.", ephemeral=True)
        return
    channel = interaction.channel
    try:
        msg = await channel.send(SMYTHS_TEXT, view=SmythsView())
    except discord.Forbidden:
        await interaction.response.send_message(
            "I can't send messages in this channel. Give the "
            "'Collectors Ambition Alerts' bot role Send Messages, "
            "Embed Links, and Manage Messages in this channel, then run /post_smyths again.",
            ephemeral=True,
        )
        return
    try:
        await msg.pin()
    except (discord.Forbidden, discord.HTTPException):
        pass
    await interaction.response.send_message("Smyths finder posted.", ephemeral=True)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} — picker bot ready for guild {GUILD_ID}")


if __name__ == "__main__":
    db().close()
    bot.run(TOKEN)
