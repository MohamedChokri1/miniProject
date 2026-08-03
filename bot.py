import discord
from discord.ext import tasks, commands
import json
import os
import re
import asyncio
import signal
import sys
import zipfile
import io
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from typing import Optional, Dict, List, Tuple, Set


# ===========================
#       CONFIGURATION
# ===========================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None,
    case_insensitive=True,
    allowed_mentions=discord.AllowedMentions(
        roles=True,
        everyone=False,
        users=False
    )
)

DATA_FILE = "data.json"
DATA_DIR = "/data"
os.makedirs(DATA_DIR, exist_ok=True)

TIMERS_FILE = os.path.join(DATA_DIR, "timers.json")
CHANNELS_FILE = os.path.join(DATA_DIR, "channels.json")
NOTIFIED_FILE = os.path.join(DATA_DIR, "notified.json")
PERMISSIONS_FILE = os.path.join(DATA_DIR, "permissions.json")
LOGS_FILE = os.path.join(DATA_DIR, "logs.json")
ROLES_FILE = os.path.join(DATA_DIR, "roles.json")
MUTES_FILE = os.path.join(DATA_DIR, "mutes.json")

OWNER_USERNAME = "evanora0"
ALLOWED_ROLES = {"dev", "moderator", "mod", "admin"}

KILL_COOLDOWN = timedelta(minutes=5)
SOON_WARNING = timedelta(minutes=5)
MAX_LOG_ENTRIES = 200

BOT_INITIALIZED = False


# ===========================
#        BOSS DATA
# ===========================

SPAWN_DATA: Optional[Dict] = None

BOSS_LOOKUP: Dict[str, dict] = {}
BOSS_NAME_LOOKUP: Dict[str, dict] = {}
CATEGORY_LOOKUP: Dict[str, str] = {}

SPAWN_DURATION_CACHE: Dict[str, timedelta] = {}
WINDOW_DURATION_CACHE: Dict[str, timedelta] = {}

logs_cache: List[str] = []


BOSS_SHORTCUTS = {
    "mani": "Crom's Hellborne Manikin",
    "prot": "Proteus",
    "gele": "Gelebron",
    "bt": "Bloodthorn the Ravenous",
    "bloodthorn": "Bloodthorn the Ravenous",
    "dino": "Dhiothu",
    "necro": "Efnisien the Necromancer",
    "mord": "Mordris",
    "hrung": "Hrungnir",
    "180": "King Snorri Bonechewer",
    "70": "Inferno Fellfire",
    "75": "Sleatskean Chillmist",
    "80": "Aberrant Starspell",
    "85": "Spirehoof the Corrupted",
    "falgren": "Falgren Bloodbinde",
    "fal": "Falgren Bloodbinde",
    "90": "Falgren Bloodbinde",
    "doggy85": "Stonefang",
    "stone": "Stonefang",
    "fang": "Stonefang",
    "gor": "Goretusk",
    "pig": "Goretusk",
    "bone": "Bonehead",
    "90bo": "Bonehead",
    "90bl": "Bladewing",
    "rb": "Redbane",
    "95red": "Redbane",
    "100sp": "Spearhorn",
    "sp": "Spearhorn",
    "spear": "Spearhorn",
    "95": "Ironscale",
    "iron": "Ironscale",
    "100": "Shivercowl",
    "100sh": "Shivercowl",
    "rock": "Rockbelly",
    "105lir": "Rockbelly",
    "cop": "Coppinger",
    "120": "The All-Knowing One",
    "eye": "The All-Knowing One",
    "125": "The Swamp King",
    "swapy": "The Swamp King",
    "130": "Gnarlroot the Ancient",
    "woody": "Gnarlroot the Ancient",
    "135": "Chained Empero",
    "chain": "Chained Empero",
    "stonelord": "Ragnok the Stonelord",
    "140": "Ragnok the Stonelord",
    "145": "Ignus the Lavalord",
    "lavalord": "Ignus the Lavalord",
    "150": "Glashtyn Deepscale",
    "spider": "Spider Queen Ulrob",
    "155": "Spider Queen Ulrob",
    "160": "High Priest Bor-Ag-Valon",
    "165": "High King Krem-Nor-Borok",
    "170": "Firbolg Champion Sreng",
    "185": "Ifryn Onyxclaw",
    "190": "Magister Skath",
    "195": "General Gron",
    "200": "Krothur the Condemned",
    "205": "Cragskor",
    "210": "Revenant of Anguish",
    "215": "Unox Mindrender"
}

CATEGORY_COMMANDS = {
    "warden": {"category": "Warden Bosses", "aliases": ["wardens"]},
    "meteoric": {"category": "Meteoric Bosses", "aliases": ["meteors"]},
    "frozen": {"category": "Frozen Bosses", "aliases": ["frozens"]},
    "dl": {"category": "Dragonlord Bosses", "aliases": ["dragonlord", "dragonlords"]},
    "edl": {"category": "Exalted Dragonlord Bosses", "aliases": ["exalted", "exalteddragonlord"]},
    "midr": {"category": "Mid Raids", "aliases": ["midraids", "mid"]},
    "raids": {"category": "Endgame Raids", "aliases": ["endraids", "endgame"]}
}

RAID_CATEGORIES = {"Mid Raids", "Endgame Raids"}

ROLE_CATEGORIES = {
    "Dragonlord Bosses": {
        "key": "dl",
        "default_names": ["dl", "dragonlord", "dragonlords", "dragon lord"]
    },
    "Exalted Dragonlord Bosses": {
        "key": "edl",
        "default_names": ["edl", "exalted", "exalted dragonlord", "exalted dragonlords"]
    },
    "Mid Raids": {
        "key": "midraid",
        "default_names": ["midraid", "mid raid", "midraids", "mid raids", "midr", "mid"]
    },
    "Endgame Raids": {
        "key": "raids",
        "default_names": ["raids", "raid", "endgame", "endgame raids"]
    }
}

ROLE_CATEGORY_ALIASES = {
    "dl": "dl", "dragonlord": "dl", "dragonlords": "dl",
    "edl": "edl", "exalted": "edl", "exalteddragonlord": "edl",
    "midraid": "midraid", "midraids": "midraid", "midr": "midraid", "mid": "midraid",
    "raids": "raids", "raid": "raids", "endgame": "raids", "endraids": "raids"
}

ROLE_KEY_TO_CATEGORY = {
    "dl": "Dragonlord Bosses",
    "edl": "Exalted Dragonlord Bosses",
    "midraid": "Mid Raids",
    "raids": "Endgame Raids"
}

TIME_PATTERNS = [
    (re.compile(r"(\d+)\s*d(?:ays?)?", re.IGNORECASE), 86400),
    (re.compile(r"(\d+)\s*h(?:ours?)?", re.IGNORECASE), 3600),
    (re.compile(r"(\d+)\s*m(?:ins?|inutes?)?", re.IGNORECASE), 60),
    (re.compile(r"(\d+)\s*s(?:ecs?|econds?)?", re.IGNORECASE), 1)
]


# ===========================
#       DATA CACHES
# ===========================

TIMERS_CACHE: Dict[str, datetime] = {}
CHANNELS_CACHE: Dict[str, List[str]] = {}
NOTIFIED_CACHE: Set[str] = set()
ROLES_CACHE: Dict[str, Dict[str, str]] = {}
PERMS_CACHE: Dict[str, List[str]] = {}
MUTES_CACHE: Dict[str, Dict[str, List[str]]] = {}


# ===========================
#       JSON HELPERS
# ===========================

def _read_json(path: str, default=None):
    if default is None:
        default = {}
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as file:
            content = file.read().strip()
        return json.loads(content) if content else default
    except Exception as error:
        print(f"⚠️ JSON read error ({path}): {error}")
        return default


def _write_json(path: str, data) -> bool:
    try:
        temporary_path = f"{path}.tmp"
        with open(temporary_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, separators=(",", ": "))
        os.replace(temporary_path, path)
        return True
    except Exception as error:
        print(f"❌ JSON write error ({path}): {error}")
        return False


def parse_datetime(raw) -> Optional[datetime]:
    if not isinstance(raw, str):
        return None
    try:
        value = raw.strip()
        if value.endswith("Z"):
            value = f"{value[:-1]}+00:00"
        result = datetime.fromisoformat(value)
        return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
    except Exception:
        return None


def ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _save_timers() -> bool:
    data = {key: ensure_utc(last_kill).isoformat() for key, last_kill in TIMERS_CACHE.items()}
    return _write_json(TIMERS_FILE, data)


def _save_channels() -> bool:
    return _write_json(CHANNELS_FILE, CHANNELS_CACHE)


def _save_notified() -> bool:
    return _write_json(NOTIFIED_FILE, {key: True for key in sorted(NOTIFIED_CACHE)})


def _save_roles() -> bool:
    return _write_json(ROLES_FILE, ROLES_CACHE)


def _save_permissions() -> bool:
    return _write_json(PERMISSIONS_FILE, PERMS_CACHE)


def _save_mutes() -> bool:
    return _write_json(MUTES_FILE, MUTES_CACHE)


def load_caches():
    global logs_cache

    # 1. Timers
    TIMERS_CACHE.clear()
    raw_timers = _read_json(TIMERS_FILE, {})
    timer_migration_needed = False

    if isinstance(raw_timers, dict):
        for top_key, value in raw_timers.items():
            if isinstance(value, str):
                parsed = parse_datetime(value)
                if parsed:
                    TIMERS_CACHE[str(top_key).strip().casefold()] = parsed
                continue

            if isinstance(value, dict):
                timer_migration_needed = True
                for boss_key, raw_dt in value.items():
                    parsed = parse_datetime(raw_dt)
                    if not parsed:
                        continue
                    clean_key = str(boss_key).strip().casefold()
                    existing = TIMERS_CACHE.get(clean_key)
                    if existing is None or parsed > existing:
                        TIMERS_CACHE[clean_key] = parsed

    if timer_migration_needed:
        _save_timers()
        print("✅ Migrated timers.json to flat structure")

    # 2. Channels
    CHANNELS_CACHE.clear()
    raw_channels = _read_json(CHANNELS_FILE, {})
    channels_migration_needed = False

    if isinstance(raw_channels, dict):
        for guild_id, channel_data in raw_channels.items():
            guild_key = str(guild_id)
            if isinstance(channel_data, list):
                unique_channels = []
                for cid in channel_data:
                    c_key = str(cid)
                    if c_key not in unique_channels:
                        unique_channels.append(c_key)
                if unique_channels:
                    CHANNELS_CACHE[guild_key] = unique_channels
            elif isinstance(channel_data, (str, int)):
                CHANNELS_CACHE[guild_key] = [str(channel_data)]
                channels_migration_needed = True

    if channels_migration_needed:
        _save_channels()

    # 3. Notification state
    NOTIFIED_CACHE.clear()
    raw_notified = _read_json(NOTIFIED_FILE, {})
    if isinstance(raw_notified, dict):
        for key, val in raw_notified.items():
            if val:
                NOTIFIED_CACHE.add(str(key))
    elif isinstance(raw_notified, list):
        for key in raw_notified:
            NOTIFIED_CACHE.add(str(key))

    # 4. Roles
    ROLES_CACHE.clear()
    raw_roles = _read_json(ROLES_FILE, {})
    if isinstance(raw_roles, dict):
        for guild_id, mappings in raw_roles.items():
            if isinstance(mappings, dict):
                clean_mappings = {str(k): str(v) for k, v in mappings.items()}
                if clean_mappings:
                    ROLES_CACHE[str(guild_id)] = clean_mappings

    # 5. Permissions
    PERMS_CACHE.clear()
    raw_permissions = _read_json(PERMISSIONS_FILE, {})
    if isinstance(raw_permissions, dict):
        for guild_id, users in raw_permissions.items():
            if isinstance(users, list):
                clean_users = []
                for uid in users:
                    u_key = str(uid)
                    if u_key not in clean_users:
                        clean_users.append(u_key)
                PERMS_CACHE[str(guild_id)] = clean_users

    # 6. Mutes / hides
    MUTES_CACHE.clear()
    raw_mutes = _read_json(MUTES_FILE, {})
    if isinstance(raw_mutes, dict):
        for guild_id, channels in raw_mutes.items():
            if not isinstance(channels, dict):
                continue
            clean_channels = {}
            for channel_id, entries in channels.items():
                if isinstance(entries, list):
                    clean_channels[str(channel_id)] = [str(e) for e in entries]
            if clean_channels:
                MUTES_CACHE[str(guild_id)] = clean_channels

    # 7. Logs
    raw_logs = _read_json(LOGS_FILE, [])
    logs_cache = [str(entry) for entry in raw_logs[-MAX_LOG_ENTRIES:]] if isinstance(raw_logs, list) else []

    hidden_total = sum(len(v) for ch in MUTES_CACHE.values() for v in ch.values())
    print(
        f"✅ Caches loaded: {len(TIMERS_CACHE)} timers, "
        f"{sum(len(c) for c in CHANNELS_CACHE.values())} channels, "
        f"{len(NOTIFIED_CACHE)} notification states, "
        f"{hidden_total} hidden entries"
    )


# ===========================
#       TIMER STORAGE
# ===========================

def db_get_timer(boss_key: str) -> Optional[datetime]:
    return TIMERS_CACHE.get(boss_key.strip().casefold())


def db_get_all_timers() -> Dict[str, datetime]:
    return dict(TIMERS_CACHE)


def db_get_guild_timers(_guild_id: str) -> Dict[str, datetime]:
    return dict(TIMERS_CACHE)


def db_upsert_timer(boss_key: str, last_kill: datetime) -> bool:
    clean_key = boss_key.strip().casefold()
    TIMERS_CACHE[clean_key] = ensure_utc(last_kill)
    clear_notifications_for_boss(clean_key)
    return _save_timers()


def db_delete_timer(boss_key: str) -> bool:
    clean_key = boss_key.strip().casefold()
    if clean_key not in TIMERS_CACHE:
        return False
    del TIMERS_CACHE[clean_key]
    clear_notifications_for_boss(clean_key)
    return _save_timers()


def db_delete_all_timers() -> int:
    count = len(TIMERS_CACHE)
    TIMERS_CACHE.clear()
    clear_all_notifications()
    _save_timers()
    return count


# ===========================
#      CHANNEL STORAGE
# ===========================

def db_get_channels(guild_id: str) -> List[str]:
    return list(CHANNELS_CACHE.get(guild_id, []))


def db_add_channel(guild_id: str, channel_id: str) -> bool:
    c_key = str(channel_id)
    if guild_id not in CHANNELS_CACHE:
        CHANNELS_CACHE[guild_id] = []
    if c_key in CHANNELS_CACHE[guild_id]:
        return False
    CHANNELS_CACHE[guild_id].append(c_key)
    _save_channels()
    return True


def db_remove_channel(guild_id: str, channel_id: str) -> bool:
    c_key = str(channel_id)
    channels = CHANNELS_CACHE.get(guild_id)
    if not channels or c_key not in channels:
        return False
    channels.remove(c_key)
    if not channels:
        CHANNELS_CACHE.pop(guild_id, None)
    _save_channels()
    return True


# ===========================
#    NOTIFICATION STORAGE
# ===========================

def db_is_notified(key: str) -> bool:
    return key in NOTIFIED_CACHE


def db_set_notified(key: str, save: bool = True):
    NOTIFIED_CACHE.add(key)
    if save:
        _save_notified()


def clear_notifications_for_boss(boss_key: str, save: bool = True) -> int:
    clean_key = boss_key.strip().casefold()
    soon_suffix = f"_{clean_key}_soon"
    open_suffix = f"_{clean_key}_open"
    keys = [k for k in list(NOTIFIED_CACHE) if k.endswith(soon_suffix) or k.endswith(open_suffix)]
    for k in keys:
        NOTIFIED_CACHE.discard(k)
    if keys and save:
        _save_notified()
    return len(keys)


def clear_all_notifications():
    NOTIFIED_CACHE.clear()
    _save_notified()


# ===========================
#     MUTE / HIDE STORAGE
# ===========================

def resolve_mute_target(query: str):
    """Returns (mute_key, display_name). Supports categories and bosses."""
    normalized = query.strip().casefold()

    for command_name, info in CATEGORY_COMMANDS.items():
        valid = {
            command_name.casefold(),
            info["category"].casefold(),
            *(alias.casefold() for alias in info["aliases"])
        }
        if normalized in valid:
            return f"cat:{info['category'].casefold()}", info["category"]

    boss = find_boss(query)
    if boss:
        return boss["name"].casefold(), boss["name"]

    return None, None


def db_is_muted(guild_id: str, channel_id: str, boss_key: str) -> bool:
    entries = MUTES_CACHE.get(str(guild_id), {}).get(str(channel_id))
    if not entries:
        return False

    clean_key = boss_key.strip().casefold()
    if clean_key in entries:
        return True

    category = CATEGORY_LOOKUP.get(clean_key)
    if category and f"cat:{category.casefold()}" in entries:
        return True

    return False


def db_add_mute(guild_id: str, channel_id: str, mute_key: str) -> bool:
    guild_id, channel_id = str(guild_id), str(channel_id)
    MUTES_CACHE.setdefault(guild_id, {}).setdefault(channel_id, [])
    if mute_key in MUTES_CACHE[guild_id][channel_id]:
        return False
    MUTES_CACHE[guild_id][channel_id].append(mute_key)
    _save_mutes()
    return True


def db_remove_mute(guild_id: str, channel_id: str, mute_key: str) -> bool:
    guild_id, channel_id = str(guild_id), str(channel_id)
    entries = MUTES_CACHE.get(guild_id, {}).get(channel_id)
    if not entries or mute_key not in entries:
        return False
    entries.remove(mute_key)
    if not entries:
        MUTES_CACHE[guild_id].pop(channel_id, None)
    if not MUTES_CACHE.get(guild_id):
        MUTES_CACHE.pop(guild_id, None)
    _save_mutes()
    return True


def db_get_mutes(guild_id: str, channel_id: str) -> List[str]:
    return list(MUTES_CACHE.get(str(guild_id), {}).get(str(channel_id), []))


def db_clear_mutes(guild_id: str, channel_id: str) -> int:
    guild_id, channel_id = str(guild_id), str(channel_id)
    entries = MUTES_CACHE.get(guild_id, {}).get(channel_id, [])
    count = len(entries)
    if count:
        MUTES_CACHE[guild_id].pop(channel_id, None)
        if not MUTES_CACHE.get(guild_id):
            MUTES_CACHE.pop(guild_id, None)
        _save_mutes()
    return count


def format_mute_entry(mute_key: str) -> str:
    if mute_key.startswith("cat:"):
        return f"📂 **{mute_key[4:].title()}** *(entire category)*"
    boss = BOSS_NAME_LOOKUP.get(mute_key)
    return f"⚔️ **{boss['name'] if boss else mute_key}**"


def extract_channel(ctx, text: str):
    """Pulls a #channel mention out of text. Returns (channel, remaining_text)."""
    match = re.search(r"<#(\d+)>", text)
    if not match:
        return ctx.channel, text.strip()
    channel = ctx.guild.get_channel(int(match.group(1)))
    cleaned = text.replace(match.group(0), "").strip()
    return (channel or ctx.channel), cleaned


# ===========================
#     PERMISSION STORAGE
# ===========================

def db_is_permitted(guild_id: str, user_id: str) -> bool:
    return user_id in PERMS_CACHE.get(guild_id, [])


def db_get_permitted_users(guild_id: str) -> List[str]:
    return list(PERMS_CACHE.get(guild_id, []))


def db_add_permission(guild_id: str, user_id: str) -> bool:
    if guild_id not in PERMS_CACHE:
        PERMS_CACHE[guild_id] = []
    if user_id in PERMS_CACHE[guild_id]:
        return False
    PERMS_CACHE[guild_id].append(user_id)
    _save_permissions()
    return True


def db_remove_permission(guild_id: str, user_id: str) -> bool:
    users = PERMS_CACHE.get(guild_id)
    if not users or user_id not in users:
        return False
    users.remove(user_id)
    if not users:
        PERMS_CACHE.pop(guild_id, None)
    _save_permissions()
    return True


# ===========================
#        ROLE STORAGE
# ===========================

def db_get_roles(guild_id: str) -> Dict[str, str]:
    return dict(ROLES_CACHE.get(guild_id, {}))


def db_set_role(guild_id: str, category_key: str, role_id: str):
    if guild_id not in ROLES_CACHE:
        ROLES_CACHE[guild_id] = {}
    ROLES_CACHE[guild_id][category_key] = str(role_id)
    _save_roles()


def db_remove_role(guild_id: str, category_key: str) -> bool:
    mappings = ROLES_CACHE.get(guild_id)
    if not mappings or category_key not in mappings:
        return False
    del mappings[category_key]
    if not mappings:
        ROLES_CACHE.pop(guild_id, None)
    _save_roles()
    return True


# ===========================
#           LOGS
# ===========================

def db_get_recent_logs(limit: int = MAX_LOG_ENTRIES) -> List[str]:
    data = _read_json(LOGS_FILE, [])
    return [str(e) for e in data[-limit:]] if isinstance(data, list) else []


def db_insert_log(message: str):
    data = _read_json(LOGS_FILE, [])
    if not isinstance(data, list):
        data = []
    ts = discord.utils.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    data.append(f"[{ts}] {message}")
    _write_json(LOGS_FILE, data[-MAX_LOG_ENTRIES:])


def log_event(message: str):
    global logs_cache
    ts = discord.utils.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"[{ts}] {message}"
    logs_cache.append(entry)
    logs_cache = logs_cache[-MAX_LOG_ENTRIES:]
    try:
        db_insert_log(message)
    except Exception as error:
        print(f"⚠️ Log write error: {error}")


# ===========================
#     PERMISSION SYSTEM
# ===========================

def is_owner(user) -> bool:
    return user.name.casefold() == OWNER_USERNAME.casefold()


def has_allowed_role(member) -> bool:
    if not hasattr(member, "roles"):
        return False
    return any(role.name.casefold() in ALLOWED_ROLES for role in member.roles)


def is_permitted_user(guild_id: str, user_id: str) -> bool:
    return db_is_permitted(guild_id, user_id)


def can_use_critical(ctx) -> bool:
    if not ctx.guild:
        return False
    return (
        is_owner(ctx.author)
        or has_allowed_role(ctx.author)
        or is_permitted_user(str(ctx.guild.id), str(ctx.author.id))
    )


def critical_command():
    async def predicate(ctx):
        if can_use_critical(ctx):
            return True
        await ctx.send("🔒 **Permission Denied** — Owner, Mod, or Permitted only.")
        return False
    return commands.check(predicate)


# ===========================
#       DM RESTRICTION
# ===========================

@bot.check
async def block_direct_messages(ctx):
    # Allow all server commands
    if ctx.guild is not None:
        return True
    # Allow owner in DMs
    if is_owner(ctx.author):
        return True
    # Silently deny everyone else
    return False


# ===========================
#     CONFIRMATION VIEW
# ===========================

class ConfirmView(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=30)
        self.ctx = ctx
        self.value = None
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("You cannot use this button.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirm", emoji="✅", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button):
        self.value = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="Cancel", emoji="❌", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, _button: discord.ui.Button):
        self.value = False
        await interaction.response.defer()
        self.stop()

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


# ===========================
#      STATIC DATA FILE
# ===========================

def load_json(filename: str, default=None):
    return _read_json(filename, default)


def save_json(filename: str, data) -> bool:
    return _write_json(filename, data)


def load_spawn_data():
    global SPAWN_DATA
    loaded_data = load_json(DATA_FILE, {})
    SPAWN_DATA = loaded_data if isinstance(loaded_data, dict) else {}

    BOSS_LOOKUP.clear()
    BOSS_NAME_LOOKUP.clear()
    CATEGORY_LOOKUP.clear()
    SPAWN_DURATION_CACHE.clear()
    WINDOW_DURATION_CACHE.clear()

    for category_name, bosses in SPAWN_DATA.items():
        if not isinstance(bosses, list):
            continue
        for boss in bosses:
            if not isinstance(boss, dict):
                continue
            boss_name = boss.get("name")
            if not boss_name:
                continue

            boss_key = boss_name.casefold()
            spawn_duration = parse_duration(boss.get("spawn", "0"))
            window_duration = parse_duration(boss.get("window", "0"))

            BOSS_NAME_LOOKUP[boss_key] = boss
            BOSS_LOOKUP[boss_key] = boss
            CATEGORY_LOOKUP[boss_key] = category_name
            SPAWN_DURATION_CACHE[boss_key] = spawn_duration
            WINDOW_DURATION_CACHE[boss_key] = window_duration

            for shortcut, full_name in BOSS_SHORTCUTS.items():
                if full_name.casefold() == boss_key:
                    BOSS_LOOKUP[shortcut.casefold()] = boss

    print(f"✅ Loaded: {len(BOSS_NAME_LOOKUP)} bosses")


# ===========================
#       CORE UTILITIES
# ===========================

def parse_duration(value: str) -> timedelta:
    if not value:
        return timedelta(0)
    text = str(value)
    total_seconds = 0
    for pattern, multiplier in TIME_PATTERNS:
        if match := pattern.search(text):
            total_seconds += int(match.group(1)) * multiplier
    return timedelta(seconds=total_seconds)


def format_time(value: timedelta) -> str:
    seconds = max(0, int(value.total_seconds()))
    if seconds == 0:
        return "0s"
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds and not days:
        parts.append(f"{seconds}s")
    return " ".join(parts)


def find_boss(query: str) -> Optional[dict]:
    if not query:
        return None
    normalized = query.strip().casefold()
    if exact := BOSS_LOOKUP.get(normalized):
        return exact
    for boss_key, boss in BOSS_NAME_LOOKUP.items():
        if normalized in boss_key:
            return boss
    return None


def get_boss_key(boss: dict) -> str:
    return str(boss["name"]).casefold()


def get_spawn_duration(boss: dict) -> timedelta:
    return SPAWN_DURATION_CACHE.get(get_boss_key(boss), parse_duration(boss.get("spawn", "0")))


def get_window_duration(boss: dict) -> timedelta:
    return WINDOW_DURATION_CACHE.get(get_boss_key(boss), parse_duration(boss.get("window", "0")))


def make_progress_bar(percent: float, length: int = 12) -> str:
    percent = max(0.0, min(100.0, percent))
    filled = int((percent / 100) * length)
    empty = length - filled
    fill_character = "🔴" if percent < 25 else "🟠" if percent < 50 else "🟡" if percent < 75 else "🟢"
    return f"{fill_character * filled}{'⚫' * empty} `{percent:.0f}%`"


def get_spawn_progress(boss: dict, last_kill: datetime, now: datetime) -> Tuple[float, timedelta, datetime]:
    last_kill = ensure_utc(last_kill)
    spawn_duration = get_spawn_duration(boss)
    next_spawn = last_kill + spawn_duration
    remaining = next_spawn - now
    total_seconds = spawn_duration.total_seconds()
    if total_seconds <= 0:
        return 100.0, timedelta(0), next_spawn
    elapsed = (now - last_kill).total_seconds()
    progress = max(0.0, min(100.0, (elapsed / total_seconds) * 100))
    return progress, remaining, next_spawn


def get_window_progress(boss: dict, next_spawn: datetime, now: datetime) -> Tuple[float, timedelta, datetime]:
    window_duration = get_window_duration(boss)
    window_end = next_spawn + window_duration
    time_left = window_end - now
    total_seconds = window_duration.total_seconds()
    if total_seconds <= 0:
        return 100.0, timedelta(0), window_end
    elapsed = (now - next_spawn).total_seconds()
    progress = max(0.0, min(100.0, (elapsed / total_seconds) * 100))
    return progress, time_left, window_end


def get_status(boss: dict, last_kill: datetime, now: datetime, is_raid: bool = False) -> str:
    progress, remaining, next_spawn = get_spawn_progress(boss, last_kill, now)
    if remaining.total_seconds() > 0:
        return f"⏳ {format_time(remaining)}\n{make_progress_bar(progress)}"
    window_progress, window_left, window_end = get_window_progress(boss, next_spawn, now)
    if now <= window_end:
        bar = make_progress_bar(window_progress)
        if is_raid:
            chance = int(5 + (window_progress / 100) * 95)
            return f"🟢 OPEN ({chance}%)\n{bar}\n⏳ {format_time(window_left)} left"
        return f"🟢 OPEN\n{bar}\n⏳ {format_time(window_left)} left"
    return "⛔ Window passed"


def split_embed_lines(lines: List[str], max_chars: int = 3800) -> List[str]:
    chunks, current_lines, current_length = [], [], 0
    for line in lines:
        line_length = len(line) + 2
        if current_lines and current_length + line_length > max_chars:
            chunks.append("\n\n".join(current_lines))
            current_lines = [line]
            current_length = line_length
        else:
            current_lines.append(line)
            current_length += line_length
    if current_lines:
        chunks.append("\n\n".join(current_lines))
    return chunks


# ===========================
#       ROLE HELPERS
# ===========================

def resolve_role_for_category(guild: Optional[discord.Guild], category: str) -> Optional[discord.Role]:
    if not guild or not (role_info := ROLE_CATEGORIES.get(category)):
        return None

    configured_role_id = ROLES_CACHE.get(str(guild.id), {}).get(role_info["key"])
    if configured_role_id:
        try:
            if configured_role := guild.get_role(int(configured_role_id)):
                return configured_role
        except (TypeError, ValueError):
            pass

    expected_names = {name.casefold() for name in role_info["default_names"]}
    for role in guild.roles:
        if role.name.casefold() in expected_names:
            return role
    return None


def get_role_mention_content(guild: Optional[discord.Guild], boss_key: str) -> str:
    if not guild or not (category := CATEGORY_LOOKUP.get(boss_key)):
        return ""
    role = resolve_role_for_category(guild, category)
    return role.mention if role else ""


# ===========================
#       EMBED BUILDERS
# ===========================

async def build_category_embeds(guild: discord.Guild, channel_id: str, category_name: str) -> List[discord.Embed]:
    now = discord.utils.utcnow()
    if not SPAWN_DATA or category_name not in SPAWN_DATA:
        return [discord.Embed(
            title="❌ Category not found",
            description="This category does not exist in data.json.",
            color=0xE74C3C
        )]

    is_raid = category_name in RAID_CATEGORIES
    guild_id = str(guild.id)
    lines = []

    for boss in SPAWN_DATA[category_name]:
        boss_key = get_boss_key(boss)

        # Hide muted bosses from this channel's view
        if db_is_muted(guild_id, channel_id, boss_key):
            continue

        level = boss.get("level", "?")
        spawn_duration = get_spawn_duration(boss)
        window_duration = get_window_duration(boss)
        last_kill = db_get_timer(boss_key)

        if last_kill is None:
            status = "❌ No timer"
            event_time = "Use `!kill <boss>` or `!set <boss> <time>`"
        else:
            last_kill = ensure_utc(last_kill)
            status = get_status(boss, last_kill, now, is_raid)
            next_spawn = last_kill + spawn_duration
            window_end = next_spawn + window_duration

            if now < next_spawn:
                event_time = f"Spawns <t:{int(next_spawn.timestamp())}:R>"
            elif now <= window_end:
                event_time = f"Closes <t:{int(window_end.timestamp())}:R>"
            else:
                event_time = f"Closed <t:{int(window_end.timestamp())}:R>"

        lines.append(
            f"**{boss['name']}** `(Lv.{level})`\n"
            f"`Spawn: {format_time(spawn_duration)} | Window: {format_time(window_duration)}`\n"
            f"{status}\n"
            f"🕒 {event_time}"
        )

    if not lines:
        return [discord.Embed(
            title=f"📋 {category_name}",
            description="🔇 All bosses in this category are hidden in this channel.\nUse `!show <category>` to unhide them.",
            color=0x95A5A6,
            timestamp=now
        )]

    chunks = split_embed_lines(lines)
    embeds = []
    for index, chunk in enumerate(chunks, start=1):
        embed = discord.Embed(
            title=f"📋 {category_name} Status",
            description=chunk,
            color=0x3498DB,
            timestamp=now
        )
        embed.set_footer(
            text=f"Page {index}/{len(chunks)} • !timer <boss> for more details"
            if len(chunks) > 1
            else "!timer <boss> for details • !kill <boss> to record a kill"
        )
        embeds.append(embed)
    return embeds


async def build_single_timer_embed(boss_key: str) -> discord.Embed:
    boss = BOSS_NAME_LOOKUP.get(boss_key)
    if not boss:
        return discord.Embed(
            title="❌ Boss not found",
            description="This boss no longer exists in data.json.",
            color=0xE74C3C
        )

    last_kill = db_get_timer(boss_key)
    if last_kill is None:
        return discord.Embed(
            title=f"❌ No timer for {boss['name']}",
            description=f"Use `!kill {boss['name'].casefold()}` to start its timer.",
            color=0xE74C3C
        )

    now = discord.utils.utcnow()
    last_kill = ensure_utc(last_kill)
    progress, remaining, next_spawn = get_spawn_progress(boss, last_kill, now)
    level = boss.get("level", "?")

    embed = discord.Embed(timestamp=now)
    embed.add_field(name="Spawn", value=format_time(get_spawn_duration(boss)), inline=True)
    embed.add_field(name="Window", value=format_time(get_window_duration(boss)), inline=True)

    if remaining.total_seconds() > 0:
        embed.title = f"⏳ {boss['name']} (Lv.{level})"
        embed.color = 0x3498DB
        embed.description = (
            f"**{format_time(remaining)}** until spawn\n"
            f"{make_progress_bar(progress)}\n"
            f"Spawns <t:{int(next_spawn.timestamp())}:R>"
        )
        return embed

    window_progress, window_left, window_end = get_window_progress(boss, next_spawn, now)
    if now <= window_end:
        embed.title = f"🟢 {boss['name']} (Lv.{level}) is OPEN!"
        embed.color = 0x00FF00
        embed.description = (
            f"**{format_time(window_left)}** left in the window\n"
            f"{make_progress_bar(window_progress)}\n"
            f"Closes <t:{int(window_end.timestamp())}:R>"
        )
        return embed

    embed.title = f"⛔ {boss['name']} (Lv.{level}) window passed"
    embed.color = 0xE74C3C
    embed.description = f"The spawn window closed <t:{int(window_end.timestamp())}:R>."
    return embed


# ===========================
#       MODERN DISCORD UI
# ===========================

class SpawnSoonView(discord.ui.View):
    def __init__(self, boss_key: str):
        super().__init__(timeout=3600)
        self.boss_key = boss_key

    @discord.ui.button(label="Timer", emoji="⏱️", style=discord.ButtonStyle.secondary)
    async def timer_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await interaction.response.send_message(
            embed=await build_single_timer_embed(self.boss_key),
            ephemeral=True
        )

    @discord.ui.button(label="Category", emoji="📋", style=discord.ButtonStyle.primary)
    async def category_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not interaction.guild:
            return await interaction.response.send_message("❌ This can only be used in a server.", ephemeral=True)
        if not (category := CATEGORY_LOOKUP.get(self.boss_key)):
            return await interaction.response.send_message("❌ Category not found.", ephemeral=True)
        await interaction.response.send_message(
            embeds=(await build_category_embeds(interaction.guild, str(interaction.channel.id), category))[:10],
            ephemeral=True
        )


class BossOpenView(discord.ui.View):
    def __init__(self, boss_key: str):
        super().__init__(timeout=3600)
        self.boss_key = boss_key

    @discord.ui.button(label="Record Kill", emoji="✅", style=discord.ButtonStyle.success)
    async def record_kill_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not (boss := BOSS_NAME_LOOKUP.get(self.boss_key)):
            return await interaction.response.send_message("❌ Boss not found.", ephemeral=True)

        now = discord.utils.utcnow()
        if (last_kill := db_get_timer(self.boss_key)) is not None:
            time_since = now - ensure_utc(last_kill)
            if timedelta(0) <= time_since < KILL_COOLDOWN:
                return await interaction.response.send_message(
                    f"⚠️ **{boss['name']}** was already recorded **{format_time(time_since)}** ago.\n"
                    f"Please wait `{format_time(KILL_COOLDOWN - time_since)}`.",
                    ephemeral=True
                )

        if not db_upsert_timer(self.boss_key, now):
            return await interaction.response.send_message("❌ Could not save the timer.", ephemeral=True)

        log_event(
            f"Button kill: {boss['name']} by {interaction.user.name} "
            f"in {interaction.guild.name if interaction.guild else 'Unknown'}"
        )
        for child in self.children:
            child.disabled = True

        embed = interaction.message.embeds[0] if interaction.message.embeds else discord.Embed()
        embed.title = f"✅ {boss['name']} Kill Recorded"
        embed.color = 0x2ECC71
        embed.add_field(name="Recorded by", value=interaction.user.mention, inline=True)
        embed.add_field(name="Recorded at", value=f"<t:{int(now.timestamp())}:F>", inline=True)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Timer", emoji="⏱️", style=discord.ButtonStyle.secondary)
    async def timer_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await interaction.response.send_message(
            embed=await build_single_timer_embed(self.boss_key),
            ephemeral=True
        )

    @discord.ui.button(label="Category", emoji="📋", style=discord.ButtonStyle.primary)
    async def category_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        if not interaction.guild:
            return await interaction.response.send_message("❌ This can only be used in a server.", ephemeral=True)
        if not (category := CATEGORY_LOOKUP.get(self.boss_key)):
            return await interaction.response.send_message("❌ Category not found.", ephemeral=True)
        await interaction.response.send_message(
            embeds=(await build_category_embeds(interaction.guild, str(interaction.channel.id), category))[:10],
            ephemeral=True
        )


class BossCategorySelect(discord.ui.Select):
    def __init__(self):
        emoji_map = {
            "Warden Bosses": "🛡️", "Meteoric Bosses": "☄️", "Frozen Bosses": "❄️",
            "Dragonlord Bosses": "🐉", "Exalted Dragonlord Bosses": "🔥",
            "Mid Raids": "⚔️", "Endgame Raids": "👑"
        }
        options = [
            discord.SelectOption(
                label=info["category"],
                value=info["category"],
                description=f"View {info['category']} timers",
                emoji=emoji_map.get(info["category"], "📋")
            ) for info in CATEGORY_COMMANDS.values()
        ]
        super().__init__(
            placeholder="Choose a boss category...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("❌ This menu can only be used in a server.", ephemeral=True)
        await interaction.response.send_message(
            embeds=(await build_category_embeds(interaction.guild, str(interaction.channel.id), self.values[0]))[:10],
            ephemeral=True
        )


class BossCategoryView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(BossCategorySelect())


class TestNotifyView(discord.ui.View):
    """Safe view for !testnotify — kill button does NOT record a real kill."""
    def __init__(self, boss_key: str):
        super().__init__(timeout=300)
        self.boss_key = boss_key

    @discord.ui.button(label="Record Kill (test)", emoji="✅", style=discord.ButtonStyle.success)
    async def test_kill_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await interaction.response.send_message(
            "✅ Button works! This was a test — no kill recorded.",
            ephemeral=True
        )

    @discord.ui.button(label="Timer", emoji="⏱️", style=discord.ButtonStyle.secondary)
    async def timer_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await interaction.response.send_message(
            embed=await build_single_timer_embed(self.boss_key),
            ephemeral=True
        )


# ===========================
#     BACKGROUND TASKS
# ===========================

async def send_spawn_notification(channel, role_mention: str, embed: discord.Embed, boss_key: str, is_open: bool) -> bool:
    try:
        view = BossOpenView(boss_key) if is_open else SpawnSoonView(boss_key)
        await channel.send(
            content=role_mention or None,
            embed=embed,
            view=view,
            allowed_mentions=discord.AllowedMentions(roles=True, everyone=False, users=False)
        )
        return True
    except Exception as error:
        print(f"⚠️ Notification error in channel {getattr(channel, 'id', '?')}: {error}")
        return False


@tasks.loop(seconds=15)
async def check_spawns():
    if not SPAWN_DATA or not TIMERS_CACHE or not CHANNELS_CACHE:
        return

    now = discord.utils.utcnow()
    notified_changed = False

    for boss_key, stored_last_kill in list(TIMERS_CACHE.items()):
        if not (boss := BOSS_NAME_LOOKUP.get(boss_key)):
            continue
        last_kill = ensure_utc(stored_last_kill)
        if last_kill != stored_last_kill:
            TIMERS_CACHE[boss_key] = last_kill

        spawn_duration = get_spawn_duration(boss)
        window_duration = get_window_duration(boss)
        next_spawn = last_kill + spawn_duration
        window_end = next_spawn + window_duration

        is_soon = next_spawn - SOON_WARNING <= now < next_spawn
        is_open = next_spawn <= now <= window_end
        if not is_soon and not is_open:
            continue

        stage = "open" if is_open else "soon"
        level = boss.get("level", "?")

        embed = discord.Embed(
            title="🟢 BOSS IS OPEN!" if is_open else "⚠️ Spawning Soon!",
            description=(
                f"**{boss['name']}** (Lv.{level}) is open now\n"
                f"Closes <t:{int(window_end.timestamp())}:R>"
                if is_open else
                f"**{boss['name']}** (Lv.{level}) spawns in **less than 5 minutes!**\n"
                f"Opens <t:{int(next_spawn.timestamp())}:R>"
            ),
            color=0x00FF00 if is_open else 0xFFA500,
            timestamp=now
        )

        for guild_id, channel_ids in list(CHANNELS_CACHE.items()):
            if not channel_ids:
                continue
            guild = bot.get_guild(int(guild_id))
            role_mention = get_role_mention_content(guild, boss_key)

            for channel_id in channel_ids:
                notification_key = f"{guild_id}_{channel_id}_{boss_key}_{stage}"
                if notification_key in NOTIFIED_CACHE:
                    continue

                # Skip channels where this boss/category is hidden
                if db_is_muted(guild_id, channel_id, boss_key):
                    continue

                channel = bot.get_channel(int(channel_id))
                if not channel:
                    try:
                        channel = await bot.fetch_channel(int(channel_id))
                    except Exception:
                        continue

                if await send_spawn_notification(
                    channel=channel,
                    role_mention=role_mention,
                    embed=embed,
                    boss_key=boss_key,
                    is_open=is_open
                ):
                    NOTIFIED_CACHE.add(notification_key)
                    notified_changed = True

    if notified_changed:
        _save_notified()


@tasks.loop(hours=6)
async def cleanup_loop():
    try:
        now = discord.utils.utcnow()
        cutoff = now - timedelta(days=30)
        timers_changed, removed_timers = False, 0

        for boss_key, stored_datetime in list(TIMERS_CACHE.items()):
            if (normalized := ensure_utc(stored_datetime)) < cutoff:
                TIMERS_CACHE.pop(boss_key, None)
                removed_timers += 1
                timers_changed = True
            elif normalized != stored_datetime:
                TIMERS_CACHE[boss_key] = normalized
                timers_changed = True

        if timers_changed:
            _save_timers()

        valid_suffixes = tuple(s for b in BOSS_NAME_LOOKUP for s in (f"_{b}_soon", f"_{b}_open"))
        stale = [k for k in NOTIFIED_CACHE if not k.endswith(valid_suffixes)]
        for k in stale:
            NOTIFIED_CACHE.discard(k)
        if stale:
            _save_notified()

        if removed_timers or stale:
            print(f"🧹 Cleaned {removed_timers} timers and {len(stale)} notification states")
    except Exception as error:
        print(f"⚠️ Cleanup error: {error}")


@check_spawns.before_loop
async def before_check_spawns():
    await bot.wait_until_ready()


@cleanup_loop.before_loop
async def before_cleanup():
    await bot.wait_until_ready()


# ===========================
#    PERMISSION COMMANDS
# ===========================

@bot.command(name="permit", aliases=["addperm", "trust"])
async def permit_user(ctx, user: discord.Member = None):
    if not (is_owner(ctx.author) or has_allowed_role(ctx.author)):
        return await ctx.send("🔒 Owner/Mod only.")
    if not user:
        return await ctx.send("Usage: `!permit @user`")
    if not db_add_permission(str(ctx.guild.id), str(user.id)):
        return await ctx.send(f"ℹ️ **{user.display_name}** is already permitted.")
    log_event(f"Permitted {user.name} by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send(f"✅ **{user.display_name}** can now use critical commands.")


@bot.command(name="unpermit", aliases=["removeperm", "revoke"])
async def unpermit_user(ctx, user: discord.Member = None):
    if not (is_owner(ctx.author) or has_allowed_role(ctx.author)):
        return await ctx.send("🔒 Owner/Mod only.")
    if not user:
        return await ctx.send("Usage: `!unpermit @user`")
    if not db_remove_permission(str(ctx.guild.id), str(user.id)):
        return await ctx.send(f"⚠️ **{user.display_name}** was not permitted.")
    log_event(f"Revoked {user.name} by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send(f"🗑️ Removed permissions from **{user.display_name}**.")


@bot.command(name="perms")
async def list_permissions(ctx):
    embed = discord.Embed(title="🔐 Permission List", color=0x9B59B6)
    embed.add_field(name="👑 Owner", value=f"`{OWNER_USERNAME}`", inline=False)
    embed.add_field(name="🛡️ Auto Roles", value=", ".join(f"`{role}`" for role in sorted(ALLOWED_ROLES)), inline=False)
    if permitted := db_get_permitted_users(str(ctx.guild.id)):
        users = [member.mention if (member := ctx.guild.get_member(int(uid))) else f"`{uid}`" for uid in permitted]
        embed.add_field(name=f"✅ Permitted ({len(users)})", value="\n".join(users), inline=False)
    else:
        embed.add_field(name="✅ Permitted", value="*None*", inline=False)
    await ctx.send(embed=embed)


# ===========================
#        ROLE COMMANDS
# ===========================

@bot.command(name="setrole")
@critical_command()
async def set_role(ctx, category: str = None, role: discord.Role = None):
    if not category or not role:
        return await ctx.send("Usage: `!setrole <category> @role`\nCategories: `dl`, `edl`, `midraid`, `raids`")
    if not (category_key := ROLE_CATEGORY_ALIASES.get(category.casefold())):
        return await ctx.send("❌ Invalid category. Use: `dl`, `edl`, `midraid`, or `raids`.")
    db_set_role(str(ctx.guild.id), category_key, str(role.id))
    log_event(f"Role mapping {category_key} -> {role.name} by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send(
        f"✅ **{category_key.upper()}** notifications will use {role.mention}.",
        allowed_mentions=discord.AllowedMentions.none()
    )


@bot.command(name="unsetrole")
@critical_command()
async def unset_role(ctx, category: str = None):
    if not category:
        return await ctx.send("Usage: `!unsetrole <category>`")
    if not (category_key := ROLE_CATEGORY_ALIASES.get(category.casefold())):
        return await ctx.send("❌ Invalid category. Use: `dl`, `edl`, `midraid`, or `raids`.")
    if db_remove_role(str(ctx.guild.id), category_key):
        log_event(f"Removed role mapping {category_key} by {ctx.author.name} in {ctx.guild.name}")
        await ctx.send(f"🗑️ Removed the manual role for **{category_key.upper()}**.")
    else:
        await ctx.send(f"⚠️ No manual role was configured for **{category_key.upper()}**.")


@bot.command(name="roles")
async def show_roles(ctx):
    embed = discord.Embed(title="📢 Notification Roles", color=0x9B59B6)
    display_names = {
        "Dragonlord Bosses": "DL",
        "Exalted Dragonlord Bosses": "EDL",
        "Mid Raids": "Mid Raids",
        "Endgame Raids": "Endgame Raids"
    }
    guild_mappings = ROLES_CACHE.get(str(ctx.guild.id), {})
    for category, display_name in display_names.items():
        role = resolve_role_for_category(ctx.guild, category)
        category_key = ROLE_CATEGORIES[category]["key"]
        value = (
            f"{role.mention} *({'manual' if guild_mappings.get(category_key) else 'auto-detected'})*"
            if role else
            "*Not found — use `!setrole` to configure it.*"
        )
        embed.add_field(name=display_name, value=value, inline=False)
    embed.set_footer(text="Use !setrole <dl|edl|midraid|raids> @role")
    await ctx.send(embed=embed)


@bot.command(name="testping")
@critical_command()
async def test_ping(ctx, category: str = None):
    if not category:
        return await ctx.send("Usage: `!testping dl`\nCategories: `dl`, `edl`, `midraid`, `raids`")
    if not (category_key := ROLE_CATEGORY_ALIASES.get(category.casefold())):
        return await ctx.send("❌ Invalid category. Use: `dl`, `edl`, `midraid`, or `raids`.")
    category_name = ROLE_KEY_TO_CATEGORY.get(category_key)
    if not (role := resolve_role_for_category(ctx.guild, category_name)):
        return await ctx.send(f"❌ No role found for **{category_name}**.\nUse `!setrole {category_key} @role`.")
    await ctx.send(
        content=role.mention,
        embed=discord.Embed(
            title="🔔 Test Notification",
            description="Members with this role should receive this notification.",
            color=0x00FF00
        ),
        allowed_mentions=discord.AllowedMentions(roles=True, everyone=False, users=False)
    )


# ===========================
#      HIDE / SHOW COMMANDS
# ===========================

@bot.command(name="hide", aliases=["mute"])
@critical_command()
async def hide_command(ctx, *, args: str = None):
    if not args:
        return await ctx.send(
            "Usage: `!hide <boss or category> [#channel]`\n"
            "Examples: `!hide mordris` • `!hide dl` • `!hide prot #general`"
        )
    channel, query = extract_channel(ctx, args)
    if not query:
        return await ctx.send("❌ Specify a boss or category to hide.")
    mute_key, display = resolve_mute_target(query)
    if not mute_key:
        return await ctx.send(f"❌ No boss or category found for `{query}`.")
    if db_add_mute(ctx.guild.id, channel.id, mute_key):
        log_event(f"Hide {display} in #{channel.name} by {ctx.author.name}")
        await ctx.send(f"🔇 **{display}** is now hidden in {channel.mention} (no pings, not listed).")
    else:
        await ctx.send(f"ℹ️ **{display}** is already hidden in {channel.mention}.")


@bot.command(name="show", aliases=["unmute"])
@critical_command()
async def show_command(ctx, *, args: str = None):
    if not args:
        return await ctx.send("Usage: `!show <boss or category> [#channel]`")
    channel, query = extract_channel(ctx, args)
    if not query:
        return await ctx.send("❌ Specify a boss or category to unhide.")
    mute_key, display = resolve_mute_target(query)
    if not mute_key:
        return await ctx.send(f"❌ No boss or category found for `{query}`.")
    if db_remove_mute(ctx.guild.id, channel.id, mute_key):
        log_event(f"Show {display} in #{channel.name} by {ctx.author.name}")
        await ctx.send(f"🔊 **{display}** is visible again in {channel.mention}.")
    else:
        await ctx.send(f"⚠️ **{display}** was not hidden in {channel.mention}.")


@bot.command(name="hidden", aliases=["muted", "hidelist", "mutelist"])
async def hidden_command(ctx, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    entries = db_get_mutes(ctx.guild.id, target.id)
    if not entries:
        return await ctx.send(f"👀 Nothing is hidden in {target.mention}.")
    categories = [format_mute_entry(e) for e in entries if e.startswith("cat:")]
    bosses = [format_mute_entry(e) for e in entries if not e.startswith("cat:")]
    embed = discord.Embed(title=f"🔇 Hidden in #{target.name}", color=0x95A5A6)
    if categories:
        embed.add_field(name="Categories", value="\n".join(categories), inline=False)
    if bosses:
        embed.add_field(name="Bosses", value="\n".join(bosses), inline=False)
    embed.set_footer(text=f"{len(entries)} hidden • !show <name> to unhide")
    await ctx.send(embed=embed)


@bot.command(name="unhideall", aliases=["unmuteall", "showall"])
@critical_command()
async def unhide_all_command(ctx, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    count = db_clear_mutes(ctx.guild.id, target.id)
    if count:
        log_event(f"Cleared {count} hides in #{target.name} by {ctx.author.name}")
        await ctx.send(f"🔊 Cleared **{count}** hidden entr{'y' if count == 1 else 'ies'} in {target.mention}.")
    else:
        await ctx.send(f"ℹ️ Nothing was hidden in {target.mention}.")


# ===========================
#       TEST COMMANDS
# ===========================

@bot.command(name="testnotify")
@critical_command()
async def test_notify_command(ctx, mode: str = "soon"):
    mode = mode.casefold()
    if mode not in {"soon", "open"}:
        return await ctx.send("Usage: `!testnotify soon` or `!testnotify open`")

    boss = find_boss("prot") or next(iter(BOSS_NAME_LOOKUP.values()), None)
    if not boss:
        return await ctx.send("❌ No boss data loaded.")

    boss_key = get_boss_key(boss)
    level = boss.get("level", "?")
    now = discord.utils.utcnow()

    if mode == "open":
        embed = discord.Embed(
            title="🟢 BOSS IS OPEN!",
            description=(
                f"**{boss['name']}** (Lv.{level}) is open now\n"
                f"Closes <t:{int((now + timedelta(hours=2)).timestamp())}:R>\n"
                f"*(test message — kill button is safe)*"
            ),
            color=0x00FF00,
            timestamp=now
        )
    else:
        embed = discord.Embed(
            title="⚠️ Spawning Soon!",
            description=(
                f"**{boss['name']}** (Lv.{level}) will be open in **less than 5 minutes!**\n"
                f"Opens <t:{int((now + timedelta(minutes=3)).timestamp())}:R>\n"
                f"*(test message)*"
            ),
            color=0xFFA500,
            timestamp=now
        )

    role_mention = get_role_mention_content(ctx.guild, boss_key)
    await ctx.send(
        content=role_mention or None,
        embed=embed,
        view=TestNotifyView(boss_key),
        allowed_mentions=discord.AllowedMentions(roles=True, everyone=False, users=False)
    )
    await ctx.send(
        f"🔔 Test `{mode}` notification sent. "
        f"Role ping: {'✅ yes' if role_mention else '❌ no role configured'}."
    )


@bot.command(name="diagnose", aliases=["selftest", "test"])
@critical_command()
async def diagnose_command(ctx):
    guild_id = str(ctx.guild.id)
    channel_ids = db_get_channels(guild_id)
    current_configured = str(ctx.channel.id) in channel_ids

    lines = [
        f"🟢 Bot online as **{bot.user}**",
        f"📡 Latency: **{round(bot.latency * 1000)}ms**",
        f"📦 data.json: **{len(BOSS_NAME_LOOKUP)}** bosses loaded",
        f"⏱️ Active timers: **{len(TIMERS_CACHE)}**",
        f"📢 Channels configured: **{len(channel_ids)}** — current channel: "
        f"{'✅ configured' if current_configured else '❌ NOT configured (run `!setchannel`)'}",
    ]

    role_lines = []
    for category in ROLE_CATEGORIES:
        role = resolve_role_for_category(ctx.guild, category)
        role_lines.append(f"• {category}: {role.mention if role else '❌ none'}")
    lines.append("🎭 **Roles:**\n" + "\n".join(role_lines))

    hidden = db_get_mutes(guild_id, str(ctx.channel.id))
    lines.append(f"🔇 Hidden in this channel: **{len(hidden)}**")

    try:
        test_path = os.path.join(DATA_DIR, ".write_test")
        with open(test_path, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(test_path)
        lines.append("💾 /data volume: ✅ writable")
    except Exception as e:
        lines.append(f"💾 /data volume: ❌ {e}")

    lines.append(f"🔁 check_spawns loop: {'✅ running' if check_spawns.is_running() else '❌ stopped'}")
    lines.append(f"🧹 cleanup_loop: {'✅ running' if cleanup_loop.is_running() else '❌ stopped'}")

    embed = discord.Embed(
        title="🩺 Bot Diagnosis",
        description="\n".join(lines),
        color=0x2ECC71,
        timestamp=discord.utils.utcnow()
    )
    await ctx.send(embed=embed)


# ===========================
#         HELP COMMAND
# ===========================

@bot.command(name="help", aliases=["h", "commands"])
async def help_command(ctx, *, page: str = None):
    access = (
        "👑 Owner" if is_owner(ctx.author)
        else "🛡️ Mod/Dev" if has_allowed_role(ctx.author)
        else "✅ Permitted" if is_permitted_user(str(ctx.guild.id), str(ctx.author.id))
        else "👤 User"
    )
    pages = {
        "main": {
            "title": "📚 Boss Timer Bot",
            "color": 0x2ECC71,
            "description": "Track boss spawns, windows, roles, and notifications.",
            "fields": [
                ("⏱️ Timers", "`!help timers`", False),
                ("📋 Boss Lists", "`!help lists`", False),
                ("⚙️ Configuration", "`!help config`", False),
                ("🔐 Administration", "`!help admin`", False),
                ("Your Access", f"**{access}**", False)
            ],
            "footer": "Progress goes from 0% after a kill to 100% at spawn."
        },
        "timers": {
            "title": "⏱️ Timer Commands",
            "color": 0x3498DB,
            "description": "Boss timer management.",
            "fields": [
                ("!kill <boss>", "Record a kill now.\nExample: `!kill prot`", False),
                ("!timer <boss>", "View a boss timer and spawn window.", False),
                ("🔒 !set <boss> <time>", "Set time remaining until spawn.\nExample: `!set prot 2d 5h 30m`", False),
                ("!next", "Show upcoming bosses.", True),
                ("!up", "Show bosses currently open.", True),
                ("🔒 !clear <boss>", "Delete one boss timer.", True),
                ("🔒 !reset", "Delete all boss timers.", True)
            ],
            "footer": "🔒 requires Owner, Mod, or Permitted access."
        },
        "lists": {
            "title": "📋 Boss Lists",
            "color": 0x9B59B6,
            "description": "Boss category and status commands.",
            "fields": [
                ("Category Commands", "`!warden` `!meteoric` `!frozen`\n`!dl` `!edl` `!midr` `!raids`", False),
                ("!bosses", "Open the interactive category menu.", True),
                ("!all", "Show all available categories.", True),
                ("!list <category>", "Show category spawn information.", True),
                ("!shortcuts", "Show boss command shortcuts.", True)
            ],
            "footer": "Hidden bosses are filtered per channel."
        },
        "config": {
            "title": "⚙️ Configuration",
            "color": 0xE67E22,
            "description": "Notification and visibility configuration.",
            "fields": [
                ("🔒 !setchannel", "Add the current channel to notifications.", False),
                ("🔒 !removechannel [#channel]", "Remove a notification channel.", False),
                ("!channels", "List notification channels.", True),
                ("🔒 !setrole <category> @role", "Configure a notification role.\nExample: `!setrole dl @DL`", False),
                ("🔒 !unsetrole <category>", "Remove a manual role configuration.", False),
                ("!roles", "Show notification role configuration.", True),
                ("🔒 !hide <boss|category> [#ch]", "Hide a boss/category here (no pings, not listed).", False),
                ("🔒 !show <boss|category> [#ch]", "Unhide a boss/category.", False),
                ("!hidden [#channel]", "List what is hidden in a channel.", True),
                ("🔒 !unhideall [#channel]", "Clear all hides in a channel.", True),
                ("🔒 !testnotify [soon|open]", "Send a safe test notification here.", False),
                ("🔒 !diagnose", "Run a configuration health check.", False),
                ("🔒 !editboss <boss> <time>", "Change a boss spawn duration.", False)
            ],
            "footer": "Role categories: dl, edl, midraid, raids"
        },
        "admin": {
            "title": "🔐 Admin Commands",
            "color": 0xE74C3C,
            "description": "Access and bot management.",
            "fields": [
                ("Permission Levels", "👑 Owner\n🛡️ dev/moderator/mod/admin\n✅ Permitted users", False),
                ("!permit @user", "Grant critical command access.", True),
                ("!unpermit @user", "Remove critical command access.", True),
                ("!perms", "Show permitted users.", True),
                ("🔒 !reload", "Reload data.json.", True),
                ("🔒 !logs", "Show recent bot activity.", True),
                ("🔒 !backup", "Download data.json only.", True),
                ("🔒 !fullbackup", "Download all JSON data files.", True),
                ("🔒 !testping <category>", "Test category role ping.", True),
                ("🔒 !testnotify <soon|open>", "Send a safe test notification.", True),
                ("🔒 !diagnose", "Run a health check.", True)
            ],
            "footer": "Use commands carefully."
        }
    }

    normalized_page = (page or "").casefold()
    if normalized_page in {"timer", "timers", "time"}:
        page_key = "timers"
    elif normalized_page in {"list", "lists", "bosses"}:
        page_key = "lists"
    elif normalized_page in {"config", "setting", "settings", "setup"}:
        page_key = "config"
    elif normalized_page in {"admin", "perms", "permission", "permissions"}:
        page_key = "admin"
    else:
        page_key = "main"

    page_data = pages[page_key]
    embed = discord.Embed(
        title=page_data["title"],
        description=page_data["description"],
        color=page_data["color"]
    )
    for field_name, field_value, inline in page_data["fields"]:
        embed.add_field(name=field_name, value=field_value, inline=inline)
    embed.set_footer(text=page_data["footer"])
    await ctx.send(embed=embed)


# ===========================
#        MAIN COMMANDS
# ===========================

@bot.command(name="status")
async def status_command(ctx):
    access = (
        "👑 Owner" if is_owner(ctx.author)
        else "🛡️ Mod" if has_allowed_role(ctx.author)
        else "✅ Permitted" if is_permitted_user(str(ctx.guild.id), str(ctx.author.id))
        else "👤 User"
    )
    embed = discord.Embed(title="📊 Bot Status", color=0x1ABC9C)
    embed.add_field(name="Ping", value=f"{round(bot.latency * 1000)}ms", inline=True)
    embed.add_field(name="Bosses", value=str(len(BOSS_NAME_LOOKUP)), inline=True)
    embed.add_field(name="Active Timers", value=str(len(TIMERS_CACHE)), inline=True)
    embed.add_field(
        name="Notification Channels",
        value=str(len(CHANNELS_CACHE.get(str(ctx.guild.id), []))),
        inline=True
    )
    embed.add_field(name="Your Access", value=access, inline=False)
    await ctx.send(embed=embed)


@bot.command(name="reload")
@critical_command()
async def reload_command(ctx):
    load_spawn_data()
    log_event(f"Reloaded boss data by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send("✅ Boss data reloaded.")


@bot.command(name="kill")
async def kill_command(ctx, *, query: str):
    if not (boss := find_boss(query)):
        return await ctx.send(f"❌ Boss not found: `{query}`")
    boss_key = get_boss_key(boss)
    now = discord.utils.utcnow()
    if (last_kill := db_get_timer(boss_key)) is not None:
        if timedelta(0) <= (time_since := now - ensure_utc(last_kill)) < KILL_COOLDOWN:
            return await ctx.send(
                f"⚠️ **{boss['name']}** was already recorded **{format_time(time_since)}** ago.\n"
                f"Please wait `{format_time(KILL_COOLDOWN - time_since)}`."
            )
    if not db_upsert_timer(boss_key, now):
        return await ctx.send("❌ The timer could not be saved.")
    log_event(f"Kill: {boss['name']} by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send(f"✅ Kill recorded: **{boss['name']}** at <t:{int(now.timestamp())}:t>")


@bot.command(name="set", aliases=["settime", "sett"])
@critical_command()
@commands.cooldown(1, 5, commands.BucketType.guild)
async def set_timer_command(ctx, *, args: str):
    parts = args.split(" ", 1)
    if len(parts) < 2:
        return await ctx.send("❌ Format: `!set <boss> <time>`\nExample: `!set prot 2d 5h 30m`")
    if not (boss := find_boss(parts[0])):
        return await ctx.send(f"❌ Boss not found: `{parts[0]}`")
    if (desired_time := parse_duration(parts[1])).total_seconds() <= 0:
        return await ctx.send("❌ Invalid time. Examples: `2d 5h 30m`, `12h`, `30m`.")
    now = discord.utils.utcnow()
    if not db_upsert_timer(get_boss_key(boss), now + desired_time - get_spawn_duration(boss)):
        return await ctx.send("❌ The timer could not be saved.")
    log_event(f"Set: {boss['name']} to {format_time(desired_time)} by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send(f"✅ **{boss['name']}** set to **{format_time(desired_time)}**")


@bot.command(name="timer")
async def timer_command(ctx, *, query: str):
    if not (boss := find_boss(query)):
        return await ctx.send("❌ Boss not found.")
    await ctx.send(embed=await build_single_timer_embed(get_boss_key(boss)))


@bot.command(name="next")
async def next_command(ctx):
    if not TIMERS_CACHE:
        return await ctx.send("❌ No timers set.")
    now = discord.utils.utcnow()
    upcoming = []
    for boss_key, last_kill in TIMERS_CACHE.items():
        if not (boss := BOSS_NAME_LOOKUP.get(boss_key)):
            continue
        spawn_duration = get_spawn_duration(boss)
        if (remaining := ensure_utc(last_kill) + spawn_duration - now).total_seconds() > 0:
            upcoming.append((remaining, boss, spawn_duration))
    if not upcoming:
        return await ctx.send("🟢 All tracked bosses are open or passed.")
    upcoming.sort(key=lambda item: item[0])

    lines = []
    for index, (remaining, boss, spawn_duration) in enumerate(upcoming[:5]):
        progress = (
            ((spawn_duration - remaining).total_seconds() / total * 100)
            if (total := spawn_duration.total_seconds()) > 0 else 100.0
        )
        medal = "🥇" if index == 0 else "🥈" if index == 1 else "🥉" if index == 2 else "▫️"
        lines.append(
            f"{medal} **{boss['name']}** `Lv.{boss.get('level', '?')}`\n"
            f"⏳ {format_time(remaining)}\n{make_progress_bar(progress, length=8)}"
        )
    await ctx.send(embed=discord.Embed(
        title="⏭️ Next Bosses",
        description="\n\n".join(lines),
        color=0xE67E22,
        timestamp=now
    ))


@bot.command(name="up")
async def up_command(ctx):
    now = discord.utils.utcnow()
    open_bosses = []
    for boss_key, last_kill in TIMERS_CACHE.items():
        if not (boss := BOSS_NAME_LOOKUP.get(boss_key)):
            continue
        last_kill = ensure_utc(last_kill)
        next_spawn = last_kill + get_spawn_duration(boss)
        if next_spawn <= now <= (window_end := next_spawn + get_window_duration(boss)):
            open_bosses.append((window_end, boss))
    if not open_bosses:
        return await ctx.send("❌ No bosses are currently open.")
    open_bosses.sort(key=lambda item: item[0])
    lines = [
        f"🟢 **{boss['name']}** `Lv.{boss.get('level', '?')}`\n"
        f"Closes <t:{int(window_end.timestamp())}:R>"
        for window_end, boss in open_bosses
    ]
    await ctx.send(embed=discord.Embed(
        title="🟢 Currently Open",
        description="\n\n".join(lines),
        color=0x00FF00,
        timestamp=now
    ))


@bot.command(name="clear")
@critical_command()
async def clear_command(ctx, *, query: str):
    if not (boss := find_boss(query)):
        return await ctx.send(f"❌ Boss not found: `{query}`")
    boss_key = get_boss_key(boss)
    if db_get_timer(boss_key) is None:
        return await ctx.send(f"❌ No timer exists for **{boss['name']}**.")

    view = ConfirmView(ctx)
    view.message = await ctx.send(f"Delete the timer for **{boss['name']}**?", view=view)
    await view.wait()
    if view.value is True:
        if db_delete_timer(boss_key):
            log_event(f"Clear: {boss['name']} by {ctx.author.name} in {ctx.guild.name}")
            message = f"🗑️ Deleted **{boss['name']}**."
        else:
            message = f"❌ No timer exists for **{boss['name']}**."
    elif view.value is False:
        message = "❌ Cancelled."
    else:
        message = "⏱️ Timed out."

    try:
        await view.message.edit(content=message, view=None)
    except discord.HTTPException:
        await ctx.send(message)


@bot.command(name="reset")
@critical_command()
async def reset_command(ctx):
    view = ConfirmView(ctx)
    view.message = await ctx.send("⚠️ Delete **ALL** boss timers?", view=view)
    await view.wait()
    if view.value is True:
        count = db_delete_all_timers()
        if count:
            log_event(f"Reset all timers by {ctx.author.name} in {ctx.guild.name} ({count})")
        message = f"🗑️ Reset **{count}** timers."
    elif view.value is False:
        message = "❌ Cancelled."
    else:
        message = "⏱️ Timed out."

    try:
        await view.message.edit(content=message, view=None)
    except discord.HTTPException:
        await ctx.send(message)


@bot.command(name="editboss")
@critical_command()
async def edit_boss_command(ctx, *, args: str):
    global SPAWN_DATA
    parts = args.split(" ", 1)
    if len(parts) < 2:
        return await ctx.send("❌ Format: `!editboss <boss> <time>`")
    if not (boss := find_boss(parts[0])):
        return await ctx.send(f"❌ Boss not found: `{parts[0]}`")
    if (new_duration := parse_duration(parts[1])).total_seconds() <= 0:
        return await ctx.send("❌ Invalid duration.")

    duration_text = f"{new_duration.days}d {new_duration.seconds // 3600}h {(new_duration.seconds % 3600) // 60}m"
    boss_key = get_boss_key(boss)
    updated = False

    for bosses in SPAWN_DATA.values():
        if not isinstance(bosses, list):
            continue
        for stored_boss in bosses:
            if str(stored_boss.get("name", "")).casefold() == boss_key:
                stored_boss["spawn"] = duration_text
                updated = True
                break
        if updated:
            break

    if not updated:
        return await ctx.send("❌ Boss was not found in data.json.")
    if not save_json(DATA_FILE, SPAWN_DATA):
        return await ctx.send("❌ Could not save data.json.")
    SPAWN_DURATION_CACHE[boss_key] = new_duration
    log_event(f"Edit: {boss['name']} spawn changed to {duration_text} by {ctx.author.name} in {ctx.guild.name}")
    await ctx.send(f"✅ **{boss['name']}** spawn time changed to `{duration_text}`.")


# ===========================
#        BOSS MENUS
# ===========================

@bot.command(name="bosses", aliases=["menu", "bossmenu", "categories"])
async def bosses_menu_command(ctx):
    embed = discord.Embed(
        title="📋 Boss Menu",
        description=(
            "Choose a category from the dropdown below.\n\n"
            "The menu shows levels, spawn times, windows, live status, and progress."
        ),
        color=0x5865F2
    )
    embed.set_footer(text="You can also use !warden, !frozen, !dl, !edl, !midr, or !raids.")
    await ctx.send(embed=embed, view=BossCategoryView())


@bot.command(name="list")
async def list_category_command(ctx, *, category_query: str = None):
    if not category_query:
        embed = discord.Embed(title="📚 Boss Categories", color=0x9B59B6)
        for command_name, info in CATEGORY_COMMANDS.items():
            embed.add_field(name=f"!{command_name}", value=info["category"], inline=True)
        return await ctx.send(embed=embed)

    normalized = category_query.casefold()
    category_name = None
    for command_name, info in CATEGORY_COMMANDS.items():
        if normalized in {
            command_name.casefold(),
            info["category"].casefold(),
            *(alias.casefold() for alias in info["aliases"])
        }:
            category_name = info["category"]
            break

    if not category_name or not SPAWN_DATA or category_name not in SPAWN_DATA:
        return await ctx.send("❌ Category not found.")

    guild_id = str(ctx.guild.id)
    channel_id = str(ctx.channel.id)
    lines = []
    for boss in SPAWN_DATA[category_name]:
        boss_key = get_boss_key(boss)
        if db_is_muted(guild_id, channel_id, boss_key):
            continue
        lines.append(
            f"**{boss['name']}** `Lv.{boss.get('level', '?')}`\n"
            f"`Spawn: {format_time(get_spawn_duration(boss))} | "
            f"Window: {format_time(get_window_duration(boss))}`"
        )

    if not lines:
        return await ctx.send("🔇 Everything in this category is hidden in this channel.")

    for chunk in split_embed_lines(lines):
        await ctx.send(embed=discord.Embed(
            title=f"📋 {category_name}",
            description=chunk,
            color=0x3498DB
        ))


@bot.command(name="shortcuts")
async def shortcuts_command(ctx):
    grouped = defaultdict(list)
    for shortcut, boss_name in BOSS_SHORTCUTS.items():
        grouped[boss_name].append(f"`{shortcut}`")
    lines = [f"**{boss_name}**: {', '.join(shortcuts)}" for boss_name, shortcuts in grouped.items()]
    for chunk in split_embed_lines(lines):
        await ctx.send(embed=discord.Embed(
            title="⚡ Boss Shortcuts",
            description=chunk,
            color=0xE67E22
        ))


def create_category_handler(category_name: str, command_name: str):
    async def category_handler(ctx):
        embeds = await build_category_embeds(ctx.guild, str(ctx.channel.id), category_name)
        for embed in embeds:
            await ctx.send(embed=embed)
    category_handler.__name__ = f"category_command_{command_name}"
    return category_handler


for command_name, command_info in CATEGORY_COMMANDS.items():
    handler = create_category_handler(command_info["category"], command_name)
    bot.command(name=command_name, aliases=command_info["aliases"])(handler)


@bot.command(name="all")
async def all_categories_command(ctx):
    embed = discord.Embed(title="📚 Boss Categories", color=0x9B59B6)
    for command_name, info in CATEGORY_COMMANDS.items():
        embed.add_field(name=f"!{command_name}", value=info["category"], inline=True)
    embed.set_footer(text="Use !bosses for the interactive menu.")
    await ctx.send(embed=embed)


# ===========================
#      CHANNEL COMMANDS
# ===========================

@bot.command(name="setchannel", aliases=["addchannel"])
@critical_command()
async def set_channel_command(ctx):
    added = db_add_channel(str(ctx.guild.id), str(ctx.channel.id))
    total = len(db_get_channels(str(ctx.guild.id)))
    if added:
        log_event(f"Added channel {ctx.channel.id} by {ctx.author.name} in {ctx.guild.name}")
        await ctx.send(
            f"✅ Added {ctx.channel.mention} to notifications.\n"
            f"**{total}** notification channel(s) configured."
        )
    else:
        await ctx.send(
            f"ℹ️ {ctx.channel.mention} is already configured.\n"
            f"**{total}** notification channel(s) configured."
        )


@bot.command(name="removechannel", aliases=["unsetchannel", "delchannel"])
@critical_command()
async def remove_channel_command(ctx, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    if db_remove_channel(str(ctx.guild.id), str(target.id)):
        log_event(f"Removed channel {target.id} by {ctx.author.name} in {ctx.guild.name}")
        await ctx.send(f"🗑️ Removed {target.mention} from notifications.")
    else:
        await ctx.send(f"⚠️ {target.mention} was not in the notification channel list.")


@bot.command(name="channels")
async def channels_command(ctx):
    if not (channel_ids := db_get_channels(str(ctx.guild.id))):
        return await ctx.send(
            "❌ No notification channels configured.\n"
            "Use `!setchannel` in each channel that should receive notifications."
        )
    lines = [
        f"• {channel.mention}"
        if (channel := bot.get_channel(int(cid)))
        else f"• `{cid}` *(unavailable or deleted)*"
        for cid in channel_ids
    ]
    embed = discord.Embed(
        title="📢 Notification Channels",
        description="\n".join(lines),
        color=0x5865F2
    )
    embed.set_footer(text=f"{len(channel_ids)} channel(s) configured")
    await ctx.send(embed=embed)


# ===========================
#      LOGS AND BACKUP
# ===========================

@bot.command(name="logs")
@critical_command()
async def logs_command(ctx):
    global logs_cache
    if not logs_cache:
        logs_cache = db_get_recent_logs()
    if not logs_cache:
        return await ctx.send("📜 No activity has been recorded.")
    description = "\n".join(logs_cache[-20:])
    embed = discord.Embed(
        title="📜 Bot Activity Log",
        description=description[-4000:] if len(description) > 4000 else description,
        color=0x7289DA
    )
    embed.set_footer(text=f"Showing the latest 20 of {len(logs_cache)} entries")
    await ctx.send(embed=embed)


@bot.command(name="backup")
@critical_command()
async def backup_command(ctx):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if os.path.exists(DATA_FILE):
            archive.write(DATA_FILE, arcname="data.json")
    buffer.seek(0)
    await ctx.send(
        "📦 Boss data backup:",
        file=discord.File(buffer, filename="backup.zip")
    )


@bot.command(name="fullbackup")
@critical_command()
async def full_backup_command(ctx):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in [
            DATA_FILE, TIMERS_FILE, CHANNELS_FILE, NOTIFIED_FILE,
            PERMISSIONS_FILE, ROLES_FILE, LOGS_FILE, MUTES_FILE
        ]:
            if os.path.exists(path):
                archive.write(path, arcname=os.path.basename(path))
    buffer.seek(0)
    await ctx.send(
        "📦 Full data backup:",
        file=discord.File(buffer, filename="full_backup.zip")
    )


# ===========================
#           EVENTS
# ===========================

@bot.event
async def on_ready():
    global BOT_INITIALIZED
    print(f"✅ Online: {bot.user}")
    if not BOT_INITIALIZED:
        load_spawn_data()
        load_caches()
        BOT_INITIALIZED = True
    if not check_spawns.is_running():
        check_spawns.start()
    if not cleanup_loop.is_running():
        cleanup_loop.start()


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, (commands.CommandNotFound, commands.CheckFailure)):
        return
    if isinstance(error, commands.CommandOnCooldown):
        return await ctx.send(f"⏳ Please wait `{error.retry_after:.1f}s`.")
    if isinstance(error, commands.MissingRequiredArgument):
        return await ctx.send("❌ A required argument is missing. Use `!help` for command examples.")
    if isinstance(error, commands.BadArgument):
        return await ctx.send("❌ Invalid command argument. Check the role, channel, boss name, or time.")
    if isinstance(error, commands.NoPrivateMessage):
        return await ctx.send("❌ This command can only be used in a server.")
    print(f"❌ Command error: {getattr(error, 'original', error)}")


# ===========================
#          SHUTDOWN
# ===========================

async def shutdown():
    try:
        _save_timers()
        _save_channels()
        _save_notified()
        _save_roles()
        _save_permissions()
        _save_mutes()
    except Exception as error:
        print(f"⚠️ Shutdown save error: {error}")
    await bot.close()


if sys.platform != "win32":
    try:
        event_loop = asyncio.get_event_loop()
        for system_signal in (signal.SIGINT, signal.SIGTERM):
            event_loop.add_signal_handler(
                system_signal,
                lambda: asyncio.create_task(shutdown())
            )
    except Exception:
        pass


token = os.getenv("TOKEN")
if not token:
    raise RuntimeError("TOKEN environment variable is not set")

bot.run(token)