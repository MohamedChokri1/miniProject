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
    "warden": {
        "category": "Warden Bosses",
        "aliases": ["wardens"]
    },
    "meteoric": {
        "category": "Meteoric Bosses",
        "aliases": ["meteors"]
    },
    "frozen": {
        "category": "Frozen Bosses",
        "aliases": ["frozens"]
    },
    "dl": {
        "category": "Dragonlord Bosses",
        "aliases": ["dragonlord", "dragonlords"]
    },
    "edl": {
        "category": "Exalted Dragonlord Bosses",
        "aliases": ["exalted", "exalteddragonlord"]
    },
    "midr": {
        "category": "Mid Raids",
        "aliases": ["midraids", "mid"]
    },
    "raids": {
        "category": "Endgame Raids",
        "aliases": ["endraids", "endgame"]
    }
}

RAID_CATEGORIES = {"Mid Raids", "Endgame Raids"}


ROLE_CATEGORIES = {
    "Dragonlord Bosses": {
        "key": "dl",
        "default_names": [
            "dl",
            "dragonlord",
            "dragonlords",
            "dragon lord"
        ]
    },
    "Exalted Dragonlord Bosses": {
        "key": "edl",
        "default_names": [
            "edl",
            "exalted",
            "exalted dragonlord",
            "exalted dragonlords"
        ]
    },
    "Mid Raids": {
        "key": "midraid",
        "default_names": [
            "midraid",
            "mid raid",
            "midraids",
            "mid raids",
            "midr",
            "mid"
        ]
    },
    "Endgame Raids": {
        "key": "raids",
        "default_names": [
            "raids",
            "raid",
            "endgame",
            "endgame raids"
        ]
    }
}


ROLE_CATEGORY_ALIASES = {
    "dl": "dl",
    "dragonlord": "dl",
    "dragonlords": "dl",

    "edl": "edl",
    "exalted": "edl",
    "exalteddragonlord": "edl",

    "midraid": "midraid",
    "midraids": "midraid",
    "midr": "midraid",
    "mid": "midraid",

    "raids": "raids",
    "raid": "raids",
    "endgame": "raids",
    "endraids": "raids"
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

# boss_key -> last kill
TIMERS_CACHE: Dict[str, datetime] = {}

# guild_id -> [channel_id]
CHANNELS_CACHE: Dict[str, List[str]] = {}

# Notification keys
NOTIFIED_CACHE: Set[str] = set()

# guild_id -> {category_key: role_id}
ROLES_CACHE: Dict[str, Dict[str, str]] = {}

# guild_id -> [user_id]
PERMS_CACHE: Dict[str, List[str]] = {}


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

        if not content:
            return default

        return json.loads(content)

    except Exception as error:
        print(f"⚠️ JSON read error ({path}): {error}")
        return default


def _write_json(path: str, data) -> bool:
    try:
        temporary_path = f"{path}.tmp"

        with open(temporary_path, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                indent=2,
                separators=(",", ": ")
            )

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

        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)
        else:
            result = result.astimezone(timezone.utc)

        return result

    except Exception:
        return None


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def _save_timers() -> bool:
    data = {
        boss_key: ensure_utc(last_kill).isoformat()
        for boss_key, last_kill in TIMERS_CACHE.items()
    }
    return _write_json(TIMERS_FILE, data)


def _save_channels() -> bool:
    return _write_json(CHANNELS_FILE, CHANNELS_CACHE)


def _save_notified() -> bool:
    return _write_json(
        NOTIFIED_FILE,
        {key: True for key in sorted(NOTIFIED_CACHE)}
    )


def _save_roles() -> bool:
    return _write_json(ROLES_FILE, ROLES_CACHE)


def _save_permissions() -> bool:
    return _write_json(PERMISSIONS_FILE, PERMS_CACHE)


def load_caches():
    global logs_cache

    # -----------------------
    # Timers + migration
    # -----------------------

    TIMERS_CACHE.clear()
    raw_timers = _read_json(TIMERS_FILE, {})
    timer_migration_needed = False

    if isinstance(raw_timers, dict):
        for top_key, value in raw_timers.items():

            # Current flat format:
            # {"boss name": "timestamp"}
            if isinstance(value, str):
                parsed = parse_datetime(value)
                if parsed:
                    TIMERS_CACHE[str(top_key)] = parsed
                continue

            # Older guild format:
            # {"guild_id": {"boss name": "timestamp"}}
            if isinstance(value, dict):
                timer_migration_needed = True

                for boss_key, raw_datetime in value.items():
                    parsed = parse_datetime(raw_datetime)
                    if not parsed:
                        continue

                    existing = TIMERS_CACHE.get(str(boss_key))

                    # Keep the newest timer if multiple guild entries exist.
                    if existing is None or parsed > existing:
                        TIMERS_CACHE[str(boss_key)] = parsed

    if timer_migration_needed:
        if _save_timers():
            print("✅ Migrated timers.json to the current format")

    # -----------------------
    # Notification channels
    # -----------------------

    CHANNELS_CACHE.clear()
    raw_channels = _read_json(CHANNELS_FILE, {})
    channels_migration_needed = False

    if isinstance(raw_channels, dict):
        for guild_id, channel_data in raw_channels.items():
            guild_key = str(guild_id)

            if isinstance(channel_data, list):
                unique_channels = []

                for channel_id in channel_data:
                    channel_key = str(channel_id)

                    if channel_key not in unique_channels:
                        unique_channels.append(channel_key)

                if unique_channels:
                    CHANNELS_CACHE[guild_key] = unique_channels

            elif isinstance(channel_data, (str, int)):
                CHANNELS_CACHE[guild_key] = [str(channel_data)]
                channels_migration_needed = True

    if channels_migration_needed:
        _save_channels()

    # -----------------------
    # Notification state
    # -----------------------

    NOTIFIED_CACHE.clear()
    raw_notified = _read_json(NOTIFIED_FILE, {})

    if isinstance(raw_notified, dict):
        for key, value in raw_notified.items():
            if value:
                NOTIFIED_CACHE.add(str(key))

    elif isinstance(raw_notified, list):
        for key in raw_notified:
            NOTIFIED_CACHE.add(str(key))

    # -----------------------
    # Role configuration
    # -----------------------

    ROLES_CACHE.clear()
    raw_roles = _read_json(ROLES_FILE, {})

    if isinstance(raw_roles, dict):
        for guild_id, mappings in raw_roles.items():
            if not isinstance(mappings, dict):
                continue

            clean_mappings = {
                str(category_key): str(role_id)
                for category_key, role_id in mappings.items()
            }

            if clean_mappings:
                ROLES_CACHE[str(guild_id)] = clean_mappings

    # -----------------------
    # Permissions
    # -----------------------

    PERMS_CACHE.clear()
    raw_permissions = _read_json(PERMISSIONS_FILE, {})

    if isinstance(raw_permissions, dict):
        for guild_id, users in raw_permissions.items():
            if not isinstance(users, list):
                continue

            clean_users = []

            for user_id in users:
                user_key = str(user_id)

                if user_key not in clean_users:
                    clean_users.append(user_key)

            PERMS_CACHE[str(guild_id)] = clean_users

    # -----------------------
    # Logs
    # -----------------------

    raw_logs = _read_json(LOGS_FILE, [])

    if isinstance(raw_logs, list):
        logs_cache = [
            str(entry)
            for entry in raw_logs[-MAX_LOG_ENTRIES:]
        ]
    else:
        logs_cache = []

    print(
        "✅ Caches loaded: "
        f"{len(TIMERS_CACHE)} timers, "
        f"{sum(len(channels) for channels in CHANNELS_CACHE.values())} channels, "
        f"{len(NOTIFIED_CACHE)} notification states"
    )


# ===========================
#       TIMER STORAGE
# ===========================

def db_get_timer(boss_key: str) -> Optional[datetime]:
    return TIMERS_CACHE.get(boss_key)


def db_get_all_timers() -> Dict[str, datetime]:
    return dict(TIMERS_CACHE)


def db_get_guild_timers(_guild_id: str) -> Dict[str, datetime]:
    return dict(TIMERS_CACHE)


def db_upsert_timer(boss_key: str, last_kill: datetime) -> bool:
    TIMERS_CACHE[boss_key] = ensure_utc(last_kill)
    return _save_timers()


def db_delete_timer(boss_key: str) -> bool:
    if boss_key not in TIMERS_CACHE:
        return False

    del TIMERS_CACHE[boss_key]
    _save_timers()
    return True


def db_delete_all_timers() -> int:
    count = len(TIMERS_CACHE)
    TIMERS_CACHE.clear()
    _save_timers()
    return count


# ===========================
#      CHANNEL STORAGE
# ===========================

def db_get_channels(guild_id: str) -> List[str]:
    return list(CHANNELS_CACHE.get(guild_id, []))


def db_add_channel(guild_id: str, channel_id: str) -> bool:
    channel_key = str(channel_id)

    if guild_id not in CHANNELS_CACHE:
        CHANNELS_CACHE[guild_id] = []

    if channel_key in CHANNELS_CACHE[guild_id]:
        return False

    CHANNELS_CACHE[guild_id].append(channel_key)
    _save_channels()
    return True


def db_remove_channel(guild_id: str, channel_id: str) -> bool:
    channel_key = str(channel_id)
    channels = CHANNELS_CACHE.get(guild_id)

    if not channels or channel_key not in channels:
        return False

    channels.remove(channel_key)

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


def db_delete_notified_prefix(prefix: str, save: bool = True) -> int:
    keys = [
        key
        for key in NOTIFIED_CACHE
        if key.startswith(prefix)
    ]

    for key in keys:
        NOTIFIED_CACHE.discard(key)

    if keys and save:
        _save_notified()

    return len(keys)


def clear_notifications_for_boss(
    boss_key: str,
    save: bool = True
) -> int:
    soon_suffix = f"_{boss_key}_soon"
    open_suffix = f"_{boss_key}_open"

    keys = [
        key
        for key in NOTIFIED_CACHE
        if key.endswith(soon_suffix) or key.endswith(open_suffix)
    ]

    for key in keys:
        NOTIFIED_CACHE.discard(key)

    if keys and save:
        _save_notified()

    return len(keys)


def clear_all_notifications():
    NOTIFIED_CACHE.clear()
    _save_notified()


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


def db_set_role(
    guild_id: str,
    category_key: str,
    role_id: str
):
    if guild_id not in ROLES_CACHE:
        ROLES_CACHE[guild_id] = {}

    ROLES_CACHE[guild_id][category_key] = str(role_id)
    _save_roles()


def db_remove_role(
    guild_id: str,
    category_key: str
) -> bool:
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

    if not isinstance(data, list):
        return []

    return [
        str(entry)
        for entry in data[-limit:]
    ]


def db_insert_log(message: str):
    data = _read_json(LOGS_FILE, [])

    if not isinstance(data, list):
        data = []

    timestamp = discord.utils.utcnow().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    data.append(f"[{timestamp}] {message}")
    data = data[-MAX_LOG_ENTRIES:]

    _write_json(LOGS_FILE, data)


def log_event(message: str):
    global logs_cache

    timestamp = discord.utils.utcnow().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    entry = f"[{timestamp}] {message}"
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

    return any(
        role.name.casefold() in ALLOWED_ROLES
        for role in member.roles
    )


def is_permitted_user(
    guild_id: str,
    user_id: str
) -> bool:
    return db_is_permitted(guild_id, user_id)


def can_use_critical(ctx) -> bool:
    if not ctx.guild:
        return False

    return (
        is_owner(ctx.author)
        or has_allowed_role(ctx.author)
        or is_permitted_user(
            str(ctx.guild.id),
            str(ctx.author.id)
        )
    )


def critical_command():
    async def predicate(ctx):
        if can_use_critical(ctx):
            return True

        await ctx.send(
            "🔒 **Permission Denied** — "
            "Owner, Mod, or Permitted only."
        )
        return False

    return commands.check(predicate)


# ===========================
#     CONFIRMATION VIEW
# ===========================

class ConfirmView(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=30)

        self.ctx = ctx
        self.value = None
        self.message = None

    async def interaction_check(
        self,
        interaction: discord.Interaction
    ) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "You cannot use this button.",
                ephemeral=True
            )
            return False

        return True

    @discord.ui.button(
        label="Confirm",
        emoji="✅",
        style=discord.ButtonStyle.success
    )
    async def confirm(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
        self.value = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(
        label="Cancel",
        emoji="❌",
        style=discord.ButtonStyle.danger
    )
    async def cancel(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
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

    if not isinstance(loaded_data, dict):
        loaded_data = {}

    SPAWN_DATA = loaded_data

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

            spawn_duration = parse_duration(
                boss.get("spawn", "0")
            )
            window_duration = parse_duration(
                boss.get("window", "0")
            )

            if spawn_duration.total_seconds() <= 0:
                print(
                    f"⚠️ Invalid spawn duration for "
                    f"'{boss_name}'"
                )

            if window_duration.total_seconds() <= 0:
                print(
                    f"⚠️ Invalid window duration for "
                    f"'{boss_name}'"
                )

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
        match = pattern.search(text)

        if match:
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

    exact = BOSS_LOOKUP.get(normalized)

    if exact:
        return exact

    for boss_key, boss in BOSS_NAME_LOOKUP.items():
        if normalized in boss_key:
            return boss

    return None


def get_boss_key(boss: dict) -> str:
    return str(boss["name"]).casefold()


def get_spawn_duration(boss: dict) -> timedelta:
    boss_key = get_boss_key(boss)

    return SPAWN_DURATION_CACHE.get(
        boss_key,
        parse_duration(boss.get("spawn", "0"))
    )


def get_window_duration(boss: dict) -> timedelta:
    boss_key = get_boss_key(boss)

    return WINDOW_DURATION_CACHE.get(
        boss_key,
        parse_duration(boss.get("window", "0"))
    )


def make_progress_bar(
    percent: float,
    length: int = 12
) -> str:
    percent = max(0.0, min(100.0, percent))

    filled = int((percent / 100) * length)
    empty = length - filled

    if percent < 25:
        fill_character = "🔴"
    elif percent < 50:
        fill_character = "🟠"
    elif percent < 75:
        fill_character = "🟡"
    else:
        fill_character = "🟢"

    return (
        f"{fill_character * filled}"
        f"{'⚫' * empty} "
        f"`{percent:.0f}%`"
    )


def get_spawn_progress(
    boss: dict,
    last_kill: datetime,
    now: datetime
) -> Tuple[float, timedelta, datetime]:
    last_kill = ensure_utc(last_kill)
    spawn_duration = get_spawn_duration(boss)

    next_spawn = last_kill + spawn_duration
    remaining = next_spawn - now

    total_seconds = spawn_duration.total_seconds()

    if total_seconds <= 0:
        return 100.0, timedelta(0), next_spawn

    elapsed = (now - last_kill).total_seconds()

    progress = max(
        0.0,
        min(100.0, (elapsed / total_seconds) * 100)
    )

    return progress, remaining, next_spawn


def get_window_progress(
    boss: dict,
    next_spawn: datetime,
    now: datetime
) -> Tuple[float, timedelta, datetime]:
    window_duration = get_window_duration(boss)

    window_end = next_spawn + window_duration
    time_left = window_end - now

    total_seconds = window_duration.total_seconds()

    if total_seconds <= 0:
        return 100.0, timedelta(0), window_end

    elapsed = (now - next_spawn).total_seconds()

    progress = max(
        0.0,
        min(100.0, (elapsed / total_seconds) * 100)
    )

    return progress, time_left, window_end


def get_status(
    boss: dict,
    last_kill: datetime,
    now: datetime,
    is_raid: bool = False
) -> str:
    progress, remaining, next_spawn = get_spawn_progress(
        boss,
        last_kill,
        now
    )

    if remaining.total_seconds() > 0:
        return (
            f"⏳ {format_time(remaining)}\n"
            f"{make_progress_bar(progress)}"
        )

    window_progress, window_left, window_end = (
        get_window_progress(
            boss,
            next_spawn,
            now
        )
    )

    if now <= window_end:
        bar = make_progress_bar(window_progress)

        if is_raid:
            chance = int(
                5 + (window_progress / 100) * 95
            )

            return (
                f"🟢 OPEN ({chance}%)\n"
                f"{bar}\n"
                f"⏳ {format_time(window_left)} left"
            )

        return (
            f"🟢 OPEN\n"
            f"{bar}\n"
            f"⏳ {format_time(window_left)} left"
        )

    return "⛔ Window passed"


def split_embed_lines(
    lines: List[str],
    max_chars: int = 3800
) -> List[str]:
    chunks = []
    current_lines = []
    current_length = 0

    for line in lines:
        line_length = len(line) + 2

        if (
            current_lines
            and current_length + line_length > max_chars
        ):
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

def resolve_role_for_category(
    guild: Optional[discord.Guild],
    category: str
) -> Optional[discord.Role]:
    if not guild:
        return None

    role_info = ROLE_CATEGORIES.get(category)

    if not role_info:
        return None

    configured_role_id = ROLES_CACHE.get(
        str(guild.id),
        {}
    ).get(role_info["key"])

    if configured_role_id:
        try:
            configured_role = guild.get_role(
                int(configured_role_id)
            )

            if configured_role:
                return configured_role

        except (TypeError, ValueError):
            pass

    expected_names = {
        name.casefold()
        for name in role_info["default_names"]
    }

    for role in guild.roles:
        if role.name.casefold() in expected_names:
            return role

    return None


def get_role_mention_content(
    guild: Optional[discord.Guild],
    boss_key: str
) -> str:
    if not guild:
        return ""

    category = CATEGORY_LOOKUP.get(boss_key)

    if not category:
        return ""

    role = resolve_role_for_category(
        guild,
        category
    )

    return role.mention if role else ""


# ===========================
#       EMBED BUILDERS
# ===========================

async def build_category_embeds(
    guild: discord.Guild,
    category_name: str
) -> List[discord.Embed]:
    now = discord.utils.utcnow()

    if (
        not SPAWN_DATA
        or category_name not in SPAWN_DATA
    ):
        return [
            discord.Embed(
                title="❌ Category not found",
                description=(
                    "This category does not exist "
                    "in data.json."
                ),
                color=0xE74C3C
            )
        ]

    is_raid = category_name in RAID_CATEGORIES
    lines = []

    for boss in SPAWN_DATA[category_name]:
        boss_key = get_boss_key(boss)
        level = boss.get("level", "?")

        spawn_duration = get_spawn_duration(boss)
        window_duration = get_window_duration(boss)

        last_kill = db_get_timer(boss_key)

        if last_kill is None:
            status = "❌ No timer"
            event_time = (
                "Use `!kill <boss>` or "
                "`!set <boss> <time>`"
            )

        else:
            last_kill = ensure_utc(last_kill)

            status = get_status(
                boss,
                last_kill,
                now,
                is_raid
            )

            next_spawn = last_kill + spawn_duration
            window_end = next_spawn + window_duration

            if now < next_spawn:
                event_time = (
                    f"Spawns "
                    f"<t:{int(next_spawn.timestamp())}:R>"
                )

            elif now <= window_end:
                event_time = (
                    f"Closes "
                    f"<t:{int(window_end.timestamp())}:R>"
                )

            else:
                event_time = (
                    f"Closed "
                    f"<t:{int(window_end.timestamp())}:R>"
                )

        lines.append(
            f"**{boss['name']}** `(Lv.{level})`\n"
            f"`Spawn: {format_time(spawn_duration)} | "
            f"Window: {format_time(window_duration)}`\n"
            f"{status}\n"
            f"🕒 {event_time}"
        )

    chunks = split_embed_lines(lines)
    embeds = []

    for index, chunk in enumerate(chunks, start=1):
        embed = discord.Embed(
            title=f"📋 {category_name} Status",
            description=chunk,
            color=0x3498DB,
            timestamp=now
        )

        if len(chunks) > 1:
            embed.set_footer(
                text=(
                    f"Page {index}/{len(chunks)} • "
                    "!timer <boss> for more details"
                )
            )
        else:
            embed.set_footer(
                text=(
                    "!timer <boss> for details • "
                    "!kill <boss> to record a kill"
                )
            )

        embeds.append(embed)

    return embeds


async def build_single_timer_embed(
    boss_key: str
) -> discord.Embed:
    boss = BOSS_NAME_LOOKUP.get(boss_key)

    if not boss:
        return discord.Embed(
            title="❌ Boss not found",
            description=(
                "This boss no longer exists "
                "in data.json."
            ),
            color=0xE74C3C
        )

    last_kill = db_get_timer(boss_key)

    if last_kill is None:
        return discord.Embed(
            title=f"❌ No timer for {boss['name']}",
            description=(
                f"Use `!kill {boss['name'].casefold()}` "
                "to start its timer."
            ),
            color=0xE74C3C
        )

    now = discord.utils.utcnow()
    last_kill = ensure_utc(last_kill)

    progress, remaining, next_spawn = get_spawn_progress(
        boss,
        last_kill,
        now
    )

    level = boss.get("level", "?")

    embed = discord.Embed(
        timestamp=now
    )

    embed.add_field(
        name="Spawn",
        value=format_time(get_spawn_duration(boss)),
        inline=True
    )

    embed.add_field(
        name="Window",
        value=format_time(get_window_duration(boss)),
        inline=True
    )

    if remaining.total_seconds() > 0:
        embed.title = f"⏳ {boss['name']} (Lv.{level})"
        embed.color = 0x3498DB
        embed.description = (
            f"**{format_time(remaining)}** until spawn\n"
            f"{make_progress_bar(progress)}\n"
            f"Spawns <t:{int(next_spawn.timestamp())}:R>"
        )

        return embed

    window_progress, window_left, window_end = (
        get_window_progress(
            boss,
            next_spawn,
            now
        )
    )

    if now <= window_end:
        embed.title = (
            f"🟢 {boss['name']} (Lv.{level}) is OPEN!"
        )
        embed.color = 0x00FF00
        embed.description = (
            f"**{format_time(window_left)}** left "
            f"in the window\n"
            f"{make_progress_bar(window_progress)}\n"
            f"Closes <t:{int(window_end.timestamp())}:R>"
        )

        return embed

    embed.title = (
        f"⛔ {boss['name']} (Lv.{level}) window passed"
    )
    embed.color = 0xE74C3C
    embed.description = (
        f"The spawn window closed "
        f"<t:{int(window_end.timestamp())}:R>."
    )

    return embed


# ===========================
#       MODERN DISCORD UI
# ===========================

class SpawnSoonView(discord.ui.View):
    def __init__(self, boss_key: str):
        super().__init__(timeout=3600)
        self.boss_key = boss_key

    @discord.ui.button(
        label="Timer",
        emoji="⏱️",
        style=discord.ButtonStyle.secondary
    )
    async def timer_button(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
        embed = await build_single_timer_embed(
            self.boss_key
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @discord.ui.button(
        label="Category",
        emoji="📋",
        style=discord.ButtonStyle.primary
    )
    async def category_button(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
        category = CATEGORY_LOOKUP.get(
            self.boss_key
        )

        if not category or not interaction.guild:
            await interaction.response.send_message(
                "❌ Category not found.",
                ephemeral=True
            )
            return

        embeds = await build_category_embeds(
            interaction.guild,
            category
        )

        await interaction.response.send_message(
            embeds=embeds[:10],
            ephemeral=True
        )


class BossOpenView(discord.ui.View):
    def __init__(self, boss_key: str):
        super().__init__(timeout=3600)
        self.boss_key = boss_key

    @discord.ui.button(
        label="Record Kill",
        emoji="✅",
        style=discord.ButtonStyle.success
    )
    async def record_kill_button(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
        boss = BOSS_NAME_LOOKUP.get(
            self.boss_key
        )

        if not boss:
            await interaction.response.send_message(
                "❌ Boss not found.",
                ephemeral=True
            )
            return

        now = discord.utils.utcnow()
        last_kill = db_get_timer(self.boss_key)

        if last_kill is not None:
            last_kill = ensure_utc(last_kill)
            time_since = now - last_kill

            if (
                timedelta(0)
                <= time_since
                < KILL_COOLDOWN
            ):
                remaining = KILL_COOLDOWN - time_since

                await interaction.response.send_message(
                    f"⚠️ **{boss['name']}** was already "
                    f"recorded **{format_time(time_since)}** ago.\n"
                    f"Please wait `{format_time(remaining)}`.",
                    ephemeral=True
                )
                return

        if not db_upsert_timer(
            self.boss_key,
            now
        ):
            await interaction.response.send_message(
                "❌ Could not save the timer.",
                ephemeral=True
            )
            return

        clear_notifications_for_boss(
            self.boss_key
        )

        guild_name = (
            interaction.guild.name
            if interaction.guild
            else "Unknown Guild"
        )

        log_event(
            f"Button kill: {boss['name']} by "
            f"{interaction.user.name} in {guild_name}"
        )

        for child in self.children:
            child.disabled = True

        if interaction.message.embeds:
            embed = interaction.message.embeds[0]
        else:
            embed = discord.Embed()

        embed.title = f"✅ {boss['name']} Kill Recorded"
        embed.color = 0x2ECC71

        embed.add_field(
            name="Recorded by",
            value=interaction.user.mention,
            inline=True
        )

        embed.add_field(
            name="Recorded at",
            value=f"<t:{int(now.timestamp())}:F>",
            inline=True
        )

        await interaction.response.edit_message(
            embed=embed,
            view=self
        )

    @discord.ui.button(
        label="Timer",
        emoji="⏱️",
        style=discord.ButtonStyle.secondary
    )
    async def timer_button(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
        embed = await build_single_timer_embed(
            self.boss_key
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True
        )

    @discord.ui.button(
        label="Category",
        emoji="📋",
        style=discord.ButtonStyle.primary
    )
    async def category_button(
        self,
        interaction: discord.Interaction,
        _button: discord.ui.Button
    ):
        category = CATEGORY_LOOKUP.get(
            self.boss_key
        )

        if not category or not interaction.guild:
            await interaction.response.send_message(
                "❌ Category not found.",
                ephemeral=True
            )
            return

        embeds = await build_category_embeds(
            interaction.guild,
            category
        )

        await interaction.response.send_message(
            embeds=embeds[:10],
            ephemeral=True
        )


class BossCategorySelect(discord.ui.Select):
    def __init__(self):
        emoji_map = {
            "Warden Bosses": "🛡️",
            "Meteoric Bosses": "☄️",
            "Frozen Bosses": "❄️",
            "Dragonlord Bosses": "🐉",
            "Exalted Dragonlord Bosses": "🔥",
            "Mid Raids": "⚔️",
            "Endgame Raids": "👑"
        }

        options = []

        for command_info in CATEGORY_COMMANDS.values():
            category = command_info["category"]

            options.append(
                discord.SelectOption(
                    label=category,
                    value=category,
                    description=f"View {category} timers",
                    emoji=emoji_map.get(category, "📋")
                )
            )

        super().__init__(
            placeholder="Choose a boss category...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(
        self,
        interaction: discord.Interaction
    ):
        if not interaction.guild:
            await interaction.response.send_message(
                "❌ This menu can only be used in a server.",
                ephemeral=True
            )
            return

        category = self.values[0]

        embeds = await build_category_embeds(
            interaction.guild,
            category
        )

        await interaction.response.send_message(
            embeds=embeds[:10],
            ephemeral=True
        )


class BossCategoryView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(BossCategorySelect())


# ===========================
#     BACKGROUND TASKS
# ===========================

async def send_spawn_notification(
    channel,
    role_mention: str,
    embed: discord.Embed,
    boss_key: str,
    is_open: bool
) -> bool:
    try:
        view = (
            BossOpenView(boss_key)
            if is_open
            else SpawnSoonView(boss_key)
        )

        await channel.send(
            content=role_mention or None,
            embed=embed,
            view=view,
            allowed_mentions=discord.AllowedMentions(
                roles=True,
                everyone=False,
                users=False
            )
        )

        return True

    except discord.Forbidden:
        print(
            f"⚠️ Missing permission to notify "
            f"in channel {getattr(channel, 'id', '?')}"
        )
        return False

    except discord.HTTPException as error:
        print(
            f"⚠️ Notification failed in channel "
            f"{getattr(channel, 'id', '?')}: {error}"
        )
        return False

    except Exception as error:
        print(f"⚠️ Notification error: {error}")
        return False


@tasks.loop(seconds=15)
async def check_spawns():
    if (
        not SPAWN_DATA
        or not TIMERS_CACHE
        or not CHANNELS_CACHE
    ):
        return

    now = discord.utils.utcnow()
    notified_changed = False

    # Calculate each boss once.
    for boss_key, stored_last_kill in list(
        TIMERS_CACHE.items()
    ):
        boss = BOSS_NAME_LOOKUP.get(boss_key)

        if not boss:
            continue

        last_kill = ensure_utc(stored_last_kill)

        if last_kill != stored_last_kill:
            TIMERS_CACHE[boss_key] = last_kill

        spawn_duration = get_spawn_duration(boss)
        window_duration = get_window_duration(boss)

        next_spawn = last_kill + spawn_duration
        window_end = next_spawn + window_duration

        is_soon = (
            next_spawn - SOON_WARNING
            <= now
            < next_spawn
        )

        is_open = next_spawn <= now <= window_end

        # Bosses outside the relevant states require no guild/channel work.
        if not is_soon and not is_open:
            continue

        stage = "open" if is_open else "soon"
        level = boss.get("level", "?")

        if is_open:
            embed = discord.Embed(
                title="🟢 BOSS IS OPEN!",
                description=(
                    f"**{boss['name']}** (Lv.{level}) "
                    f"is open now\n"
                    f"Closes "
                    f"<t:{int(window_end.timestamp())}:R>"
                ),
                color=0x00FF00,
                timestamp=now
            )
        else:
            embed = discord.Embed(
                title="⚠️ Spawning Soon!",
                description=(
                    f"**{boss['name']}** (Lv.{level}) "
                    f"spawns in **less than 5 minutes!**\n"
                    f"Opens "
                    f"<t:{int(next_spawn.timestamp())}:R>"
                ),
                color=0xFFA500,
                timestamp=now
            )

        for guild_id, channel_ids in list(
            CHANNELS_CACHE.items()
        ):
            if not channel_ids:
                continue

            try:
                guild = bot.get_guild(int(guild_id))
            except (TypeError, ValueError):
                guild = None

            if not guild:
                continue

            role_mention = get_role_mention_content(
                guild,
                boss_key
            )

            # Migrate old guild-level notification keys without
            # resending an already delivered notification.
            legacy_key = (
                f"{guild_id}_{boss_key}_{stage}"
            )

            if legacy_key in NOTIFIED_CACHE:
                for channel_id in channel_ids:
                    new_key = (
                        f"{guild_id}_{channel_id}_"
                        f"{boss_key}_{stage}"
                    )
                    NOTIFIED_CACHE.add(new_key)

                NOTIFIED_CACHE.discard(legacy_key)
                notified_changed = True
                continue

            pending = []

            for channel_id in channel_ids:
                notification_key = (
                    f"{guild_id}_{channel_id}_"
                    f"{boss_key}_{stage}"
                )

                if notification_key in NOTIFIED_CACHE:
                    continue

                try:
                    channel = bot.get_channel(
                        int(channel_id)
                    )
                except (TypeError, ValueError):
                    channel = None

                if not channel:
                    continue

                pending.append(
                    (
                        notification_key,
                        send_spawn_notification(
                            channel=channel,
                            role_mention=role_mention,
                            embed=embed,
                            boss_key=boss_key,
                            is_open=is_open
                        )
                    )
                )

            if not pending:
                continue

            results = await asyncio.gather(
                *(operation for _, operation in pending),
                return_exceptions=True
            )

            for (
                notification_key,
                _
            ), result in zip(pending, results):
                if result is True:
                    NOTIFIED_CACHE.add(
                        notification_key
                    )
                    notified_changed = True

                elif isinstance(result, Exception):
                    print(
                        f"⚠️ Notification task error: "
                        f"{result}"
                    )

    if notified_changed:
        _save_notified()


@tasks.loop(hours=6)
async def cleanup_loop():
    try:
        now = discord.utils.utcnow()
        cutoff = now - timedelta(days=30)

        timers_changed = False
        removed_timers = 0

        for boss_key, stored_datetime in list(
            TIMERS_CACHE.items()
        ):
            normalized = ensure_utc(stored_datetime)

            if normalized < cutoff:
                TIMERS_CACHE.pop(boss_key, None)
                removed_timers += 1
                timers_changed = True

            elif normalized != stored_datetime:
                TIMERS_CACHE[boss_key] = normalized
                timers_changed = True

        if timers_changed:
            _save_timers()

        valid_notification_suffixes = tuple(
            suffix
            for boss_key in BOSS_NAME_LOOKUP
            for suffix in (
                f"_{boss_key}_soon",
                f"_{boss_key}_open"
            )
        )

        stale_notifications = [
            key
            for key in NOTIFIED_CACHE
            if not key.endswith(
                valid_notification_suffixes
            )
        ]

        for key in stale_notifications:
            NOTIFIED_CACHE.discard(key)

        if stale_notifications:
            _save_notified()

        if removed_timers or stale_notifications:
            print(
                f"🧹 Cleaned {removed_timers} timers and "
                f"{len(stale_notifications)} notification states"
            )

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

@bot.command(
    name="permit",
    aliases=["addperm", "trust"]
)
async def permit_user(
    ctx,
    user: discord.Member = None
):
    if not (
        is_owner(ctx.author)
        or has_allowed_role(ctx.author)
    ):
        await ctx.send("🔒 Owner/Mod only.")
        return

    if not user:
        await ctx.send("Usage: `!permit @user`")
        return

    added = db_add_permission(
        str(ctx.guild.id),
        str(user.id)
    )

    if not added:
        await ctx.send(
            f"ℹ️ **{user.display_name}** is already permitted."
        )
        return

    log_event(
        f"Permitted {user.name} by {ctx.author.name} "
        f"in {ctx.guild.name}"
    )

    await ctx.send(
        f"✅ **{user.display_name}** can now use "
        "critical commands."
    )


@bot.command(
    name="unpermit",
    aliases=["removeperm", "revoke"]
)
async def unpermit_user(
    ctx,
    user: discord.Member = None
):
    if not (
        is_owner(ctx.author)
        or has_allowed_role(ctx.author)
    ):
        await ctx.send("🔒 Owner/Mod only.")
        return

    if not user:
        await ctx.send("Usage: `!unpermit @user`")
        return

    removed = db_remove_permission(
        str(ctx.guild.id),
        str(user.id)
    )

    if not removed:
        await ctx.send(
            f"⚠️ **{user.display_name}** was not permitted."
        )
        return

    log_event(
        f"Revoked {user.name} by {ctx.author.name} "
        f"in {ctx.guild.name}"
    )

    await ctx.send(
        f"🗑️ Removed permissions from "
        f"**{user.display_name}**."
    )


@bot.command(name="perms")
async def list_permissions(ctx):
    embed = discord.Embed(
        title="🔐 Permission List",
        color=0x9B59B6
    )

    embed.add_field(
        name="👑 Owner",
        value=f"`{OWNER_USERNAME}`",
        inline=False
    )

    embed.add_field(
        name="🛡️ Auto Roles",
        value=", ".join(
            f"`{role}`"
            for role in sorted(ALLOWED_ROLES)
        ),
        inline=False
    )

    permitted = db_get_permitted_users(
        str(ctx.guild.id)
    )

    if permitted:
        users = []

        for user_id in permitted:
            try:
                member = ctx.guild.get_member(
                    int(user_id)
                )
            except (TypeError, ValueError):
                member = None

            users.append(
                member.mention
                if member
                else f"`{user_id}`"
            )

        embed.add_field(
            name=f"✅ Permitted ({len(users)})",
            value="\n".join(users),
            inline=False
        )
    else:
        embed.add_field(
            name="✅ Permitted",
            value="*None*",
            inline=False
        )

    await ctx.send(embed=embed)


# ===========================
#        ROLE COMMANDS
# ===========================

@bot.command(name="setrole")
@critical_command()
async def set_role(
    ctx,
    category: str = None,
    role: discord.Role = None
):
    if not category or not role:
        await ctx.send(
            "Usage: `!setrole <category> @role`\n"
            "Categories: `dl`, `edl`, `midraid`, `raids`"
        )
        return

    category_key = ROLE_CATEGORY_ALIASES.get(
        category.casefold()
    )

    if not category_key:
        await ctx.send(
            "❌ Invalid category. Use: "
            "`dl`, `edl`, `midraid`, or `raids`."
        )
        return

    db_set_role(
        str(ctx.guild.id),
        category_key,
        str(role.id)
    )

    log_event(
        f"Role mapping {category_key} -> {role.name} "
        f"by {ctx.author.name} in {ctx.guild.name}"
    )

    await ctx.send(
        f"✅ **{category_key.upper()}** notifications "
        f"will use {role.mention}.",
        allowed_mentions=discord.AllowedMentions.none()
    )


@bot.command(name="unsetrole")
@critical_command()
async def unset_role(
    ctx,
    category: str = None
):
    if not category:
        await ctx.send(
            "Usage: `!unsetrole <category>`"
        )
        return

    category_key = ROLE_CATEGORY_ALIASES.get(
        category.casefold()
    )

    if not category_key:
        await ctx.send(
            "❌ Invalid category. Use: "
            "`dl`, `edl`, `midraid`, or `raids`."
        )
        return

    removed = db_remove_role(
        str(ctx.guild.id),
        category_key
    )

    if removed:
        log_event(
            f"Removed role mapping {category_key} "
            f"by {ctx.author.name} in {ctx.guild.name}"
        )

        await ctx.send(
            f"🗑️ Removed the manual role for "
            f"**{category_key.upper()}**."
        )
    else:
        await ctx.send(
            f"⚠️ No manual role was configured for "
            f"**{category_key.upper()}**."
        )


@bot.command(name="roles")
async def show_roles(ctx):
    embed = discord.Embed(
        title="📢 Notification Roles",
        color=0x9B59B6
    )

    display_names = {
        "Dragonlord Bosses": "DL",
        "Exalted Dragonlord Bosses": "EDL",
        "Mid Raids": "Mid Raids",
        "Endgame Raids": "Endgame Raids"
    }

    guild_mappings = ROLES_CACHE.get(
        str(ctx.guild.id),
        {}
    )

    for category, display_name in display_names.items():
        role = resolve_role_for_category(
            ctx.guild,
            category
        )

        category_key = ROLE_CATEGORIES[category]["key"]

        if role:
            source = (
                "manual"
                if guild_mappings.get(category_key)
                else "auto-detected"
            )

            value = f"{role.mention} *({source})*"
        else:
            value = (
                "*Not found — use `!setrole` to configure it.*"
            )

        embed.add_field(
            name=display_name,
            value=value,
            inline=False
        )

    embed.set_footer(
        text=(
            "Use !setrole <dl|edl|midraid|raids> @role"
        )
    )

    await ctx.send(embed=embed)


@bot.command(name="testping")
@critical_command()
async def test_ping(
    ctx,
    category: str = None
):
    if not category:
        await ctx.send(
            "Usage: `!testping dl`\n"
            "Categories: `dl`, `edl`, `midraid`, `raids`"
        )
        return

    category_key = ROLE_CATEGORY_ALIASES.get(
        category.casefold()
    )

    category_name = ROLE_KEY_TO_CATEGORY.get(
        category_key
    )

    if not category_name:
        await ctx.send(
            "❌ Invalid category. Use: "
            "`dl`, `edl`, `midraid`, or `raids`."
        )
        return

    role = resolve_role_for_category(
        ctx.guild,
        category_name
    )

    if not role:
        await ctx.send(
            f"❌ No role found for **{category_name}**.\n"
            f"Use `!setrole {category_key} @role`."
        )
        return

    embed = discord.Embed(
        title="🔔 Test Notification",
        description=(
            "Members with this role should receive "
            "this notification."
        ),
        color=0x00FF00
    )

    await ctx.send(
        content=role.mention,
        embed=embed,
        allowed_mentions=discord.AllowedMentions(
            roles=True,
            everyone=False,
            users=False
        )
    )


# ===========================
#         HELP COMMAND
# ===========================

@bot.command(
    name="help",
    aliases=["h", "commands"]
)
async def help_command(
    ctx,
    *,
    page: str = None
):
    if is_owner(ctx.author):
        access = "👑 Owner"
    elif has_allowed_role(ctx.author):
        access = "🛡️ Mod/Dev"
    elif is_permitted_user(
        str(ctx.guild.id),
        str(ctx.author.id)
    ):
        access = "✅ Permitted"
    else:
        access = "👤 User"

    pages = {
        "main": {
            "title": "📚 Boss Timer Bot",
            "color": 0x2ECC71,
            "description": (
                "Track boss spawns, windows, roles, "
                "and notifications."
            ),
            "fields": [
                (
                    "⏱️ Timers",
                    "`!help timers`",
                    False
                ),
                (
                    "📋 Boss Lists",
                    "`!help lists`",
                    False
                ),
                (
                    "⚙️ Configuration",
                    "`!help config`",
                    False
                ),
                (
                    "🔐 Administration",
                    "`!help admin`",
                    False
                ),
                (
                    "Your Access",
                    f"**{access}**",
                    False
                )
            ],
            "footer": (
                "Progress goes from 0% after a kill "
                "to 100% at spawn."
            )
        },

        "timers": {
            "title": "⏱️ Timer Commands",
            "color": 0x3498DB,
            "description": "Boss timer management.",
            "fields": [
                (
                    "!kill <boss>",
                    "Record a kill now.\n"
                    "Example: `!kill prot`",
                    False
                ),
                (
                    "!timer <boss>",
                    "View a boss timer and spawn window.",
                    False
                ),
                (
                    "🔒 !set <boss> <time>",
                    "Set time remaining until spawn.\n"
                    "Example: `!set prot 2d 5h 30m`",
                    False
                ),
                (
                    "!next",
                    "Show the next five upcoming bosses.",
                    True
                ),
                (
                    "!up",
                    "Show bosses currently open.",
                    True
                ),
                (
                    "🔒 !clear <boss>",
                    "Delete one boss timer.",
                    True
                ),
                (
                    "🔒 !reset",
                    "Delete all boss timers.",
                    True
                )
            ],
            "footer": (
                "🔒 requires Owner, Mod, or Permitted access."
            )
        },

        "lists": {
            "title": "📋 Boss Lists",
            "color": 0x9B59B6,
            "description": "Boss category and status commands.",
            "fields": [
                (
                    "Category Commands",
                    "`!warden` `!meteoric` `!frozen`\n"
                    "`!dl` `!edl` `!midr` `!raids`",
                    False
                ),
                (
                    "!bosses",
                    "Open the interactive category menu.",
                    True
                ),
                (
                    "!all",
                    "Show all available categories.",
                    True
                ),
                (
                    "!list <category>",
                    "Show category spawn information.",
                    True
                ),
                (
                    "!shortcuts",
                    "Show boss command shortcuts.",
                    True
                )
            ],
            "footer": (
                "Example: !list dl"
            )
        },

        "config": {
            "title": "⚙️ Configuration",
            "color": 0xE67E22,
            "description": "Notification configuration.",
            "fields": [
                (
                    "🔒 !setchannel",
                    "Add the current channel to notifications.",
                    False
                ),
                (
                    "🔒 !removechannel [#channel]",
                    "Remove a notification channel.",
                    False
                ),
                (
                    "!channels",
                    "List notification channels.",
                    True
                ),
                (
                    "🔒 !setrole <category> @role",
                    "Configure a notification role.\n"
                    "Example: `!setrole dl @DL`",
                    False
                ),
                (
                    "🔒 !unsetrole <category>",
                    "Remove a manual role configuration.",
                    False
                ),
                (
                    "!roles",
                    "Show notification role configuration.",
                    True
                ),
                (
                    "🔒 !editboss <boss> <time>",
                    "Change a boss spawn duration.",
                    False
                )
            ],
            "footer": (
                "Supported role categories: "
                "dl, edl, midraid, raids"
            )
        },

        "admin": {
            "title": "🔐 Admin Commands",
            "color": 0xE74C3C,
            "description": "Access and bot management.",
            "fields": [
                (
                    "Permission Levels",
                    "👑 Owner\n"
                    "🛡️ dev/moderator/mod/admin\n"
                    "✅ Permitted users",
                    False
                ),
                (
                    "!permit @user",
                    "Grant critical command access.",
                    True
                ),
                (
                    "!unpermit @user",
                    "Remove critical command access.",
                    True
                ),
                (
                    "!perms",
                    "Show permitted users.",
                    True
                ),
                (
                    "🔒 !reload",
                    "Reload data.json.",
                    True
                ),
                (
                    "🔒 !logs",
                    "Show recent bot activity.",
                    True
                ),
                (
                    "🔒 !backup",
                    "Download the boss data backup.",
                    True
                )
            ],
            "footer": "Use commands carefully."
        }
    }

    normalized_page = (page or "").casefold()

    if normalized_page in {
        "timer",
        "timers",
        "time"
    }:
        page_key = "timers"

    elif normalized_page in {
        "list",
        "lists",
        "bosses"
    }:
        page_key = "lists"

    elif normalized_page in {
        "config",
        "setting",
        "settings",
        "setup"
    }:
        page_key = "config"

    elif normalized_page in {
        "admin",
        "perms",
        "permission",
        "permissions"
    }:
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
        embed.add_field(
            name=field_name,
            value=field_value,
            inline=inline
        )

    embed.set_footer(
        text=page_data["footer"]
    )

    await ctx.send(embed=embed)


# ===========================
#        MAIN COMMANDS
# ===========================

@bot.command(name="status")
async def status_command(ctx):
    configured_channels = CHANNELS_CACHE.get(
        str(ctx.guild.id),
        []
    )

    if is_owner(ctx.author):
        access = "👑 Owner"
    elif has_allowed_role(ctx.author):
        access = "🛡️ Mod"
    elif is_permitted_user(
        str(ctx.guild.id),
        str(ctx.author.id)
    ):
        access = "✅ Permitted"
    else:
        access = "👤 User"

    embed = discord.Embed(
        title="📊 Bot Status",
        color=0x1ABC9C
    )

    embed.add_field(
        name="Ping",
        value=f"{round(bot.latency * 1000)}ms",
        inline=True
    )

    embed.add_field(
        name="Bosses",
        value=str(len(BOSS_NAME_LOOKUP)),
        inline=True
    )

    embed.add_field(
        name="Active Timers",
        value=str(len(TIMERS_CACHE)),
        inline=True
    )

    embed.add_field(
        name="Notification Channels",
        value=str(len(configured_channels)),
        inline=True
    )

    embed.add_field(
        name="Your Access",
        value=access,
        inline=False
    )

    await ctx.send(embed=embed)


@bot.command(name="reload")
@critical_command()
async def reload_command(ctx):
    load_spawn_data()

    log_event(
        f"Reloaded boss data by {ctx.author.name} "
        f"in {ctx.guild.name}"
    )

    await ctx.send("✅ Boss data reloaded.")


@bot.command(name="kill")
async def kill_command(
    ctx,
    *,
    query: str
):
    boss = find_boss(query)

    if not boss:
        await ctx.send(
            f"❌ Boss not found: `{query}`"
        )
        return

    boss_key = get_boss_key(boss)
    now = discord.utils.utcnow()

    last_kill = db_get_timer(boss_key)

    if last_kill is not None:
        last_kill = ensure_utc(last_kill)
        time_since = now - last_kill

        if (
            timedelta(0)
            <= time_since
            < KILL_COOLDOWN
        ):
            remaining = KILL_COOLDOWN - time_since

            await ctx.send(
                f"⚠️ **{boss['name']}** was already "
                f"recorded **{format_time(time_since)}** ago.\n"
                f"Please wait `{format_time(remaining)}`."
            )
            return

    if not db_upsert_timer(boss_key, now):
        await ctx.send(
            "❌ The timer could not be saved."
        )
        return

    clear_notifications_for_boss(boss_key)

    log_event(
        f"Kill: {boss['name']} by {ctx.author.name} "
        f"in {ctx.guild.name}"
    )

    await ctx.send(
        f"✅ Kill recorded: **{boss['name']}** "
        f"at <t:{int(now.timestamp())}:t>"
    )


@bot.command(
    name="set",
    aliases=["settime", "sett"]
)
@critical_command()
@commands.cooldown(
    1,
    5,
    commands.BucketType.guild
)
async def set_timer_command(
    ctx,
    *,
    args: str
):
    parts = args.split(" ", 1)

    if len(parts) < 2:
        await ctx.send(
            "❌ Format: `!set <boss> <time>`\n"
            "Example: `!set prot 2d 5h 30m`"
        )
        return

    boss_query, time_text = parts
    boss = find_boss(boss_query)

    if not boss:
        await ctx.send(
            f"❌ Boss not found: `{boss_query}`"
        )
        return

    desired_time = parse_duration(time_text)

    if desired_time.total_seconds() <= 0:
        await ctx.send(
            "❌ Invalid time. Examples: "
            "`2d 5h 30m`, `12h`, `30m`."
        )
        return

    now = discord.utils.utcnow()
    spawn_duration = get_spawn_duration(boss)

    calculated_last_kill = (
        now + desired_time - spawn_duration
    )

    boss_key = get_boss_key(boss)

    if not db_upsert_timer(
        boss_key,
        calculated_last_kill
    ):
        await ctx.send(
            "❌ The timer could not be saved."
        )
        return

    clear_notifications_for_boss(boss_key)

    log_event(
        f"Set: {boss['name']} to "
        f"{format_time(desired_time)} by "
        f"{ctx.author.name} in {ctx.guild.name}"
    )

    await ctx.send(
        f"✅ **{boss['name']}** set to "
        f"**{format_time(desired_time)}**"
    )


@bot.command(name="timer")
async def timer_command(
    ctx,
    *,
    query: str
):
    boss = find_boss(query)

    if not boss:
        await ctx.send("❌ Boss not found.")
        return

    embed = await build_single_timer_embed(
        get_boss_key(boss)
    )

    await ctx.send(embed=embed)


@bot.command(name="next")
async def next_command(ctx):
    if not TIMERS_CACHE:
        await ctx.send("❌ No timers set.")
        return

    now = discord.utils.utcnow()
    upcoming = []

    for boss_key, last_kill in TIMERS_CACHE.items():
        boss = BOSS_NAME_LOOKUP.get(boss_key)

        if not boss:
            continue

        last_kill = ensure_utc(last_kill)
        spawn_duration = get_spawn_duration(boss)

        remaining = (
            last_kill + spawn_duration - now
        )

        if remaining.total_seconds() > 0:
            upcoming.append(
                (remaining, boss, spawn_duration)
            )

    if not upcoming:
        await ctx.send(
            "🟢 All tracked bosses are open or passed."
        )
        return

    upcoming.sort(key=lambda item: item[0])

    lines = []

    for index, (
        remaining,
        boss,
        spawn_duration
    ) in enumerate(upcoming[:5]):
        total = spawn_duration.total_seconds()

        if total > 0:
            progress = (
                (
                    spawn_duration - remaining
                ).total_seconds()
                / total
                * 100
            )
        else:
            progress = 100.0

        if index == 0:
            medal = "🥇"
        elif index == 1:
            medal = "🥈"
        elif index == 2:
            medal = "🥉"
        else:
            medal = "▫️"

        lines.append(
            f"{medal} **{boss['name']}** "
            f"`Lv.{boss.get('level', '?')}`\n"
            f"⏳ {format_time(remaining)}\n"
            f"{make_progress_bar(progress, length=8)}"
        )

    embed = discord.Embed(
        title="⏭️ Next Bosses",
        description="\n\n".join(lines),
        color=0xE67E22,
        timestamp=now
    )

    await ctx.send(embed=embed)


@bot.command(name="up")
async def up_command(ctx):
    now = discord.utils.utcnow()
    open_bosses = []

    for boss_key, last_kill in TIMERS_CACHE.items():
        boss = BOSS_NAME_LOOKUP.get(boss_key)

        if not boss:
            continue

        last_kill = ensure_utc(last_kill)

        next_spawn = (
            last_kill + get_spawn_duration(boss)
        )

        window_end = (
            next_spawn + get_window_duration(boss)
        )

        if next_spawn <= now <= window_end:
            open_bosses.append(
                (
                    window_end,
                    boss
                )
            )

    if not open_bosses:
        await ctx.send(
            "❌ No bosses are currently open."
        )
        return

    open_bosses.sort(
        key=lambda item: item[0]
    )

    lines = [
        (
            f"🟢 **{boss['name']}** "
            f"`Lv.{boss.get('level', '?')}`\n"
            f"Closes <t:{int(window_end.timestamp())}:R>"
        )
        for window_end, boss in open_bosses
    ]

    embed = discord.Embed(
        title="🟢 Currently Open",
        description="\n\n".join(lines),
        color=0x00FF00,
        timestamp=now
    )

    await ctx.send(embed=embed)


@bot.command(name="clear")
@critical_command()
async def clear_command(
    ctx,
    *,
    query: str
):
    boss = find_boss(query)

    if not boss:
        await ctx.send(
            f"❌ Boss not found: `{query}`"
        )
        return

    boss_key = get_boss_key(boss)

    if db_get_timer(boss_key) is None:
        await ctx.send(
            f"❌ No timer exists for **{boss['name']}**."
        )
        return

    view = ConfirmView(ctx)

    view.message = await ctx.send(
        f"Delete the timer for **{boss['name']}**?",
        view=view
    )

    await view.wait()

    if view.value is True:
        deleted = db_delete_timer(boss_key)

        if deleted:
            clear_notifications_for_boss(boss_key)

            log_event(
                f"Clear: {boss['name']} by "
                f"{ctx.author.name} in {ctx.guild.name}"
            )

            message = (
                f"🗑️ Deleted **{boss['name']}**."
            )
        else:
            message = (
                f"❌ No timer exists for "
                f"**{boss['name']}**."
            )

    elif view.value is False:
        message = "❌ Cancelled."

    else:
        message = "⏱️ Timed out."

    try:
        await view.message.edit(
            content=message,
            view=None
        )
    except discord.HTTPException:
        await ctx.send(message)


@bot.command(name="reset")
@critical_command()
async def reset_command(ctx):
    view = ConfirmView(ctx)

    view.message = await ctx.send(
        "⚠️ Delete **ALL** boss timers?",
        view=view
    )

    await view.wait()

    if view.value is True:
        count = db_delete_all_timers()
        clear_all_notifications()

        if count:
            log_event(
                f"Reset all timers by {ctx.author.name} "
                f"in {ctx.guild.name} ({count})"
            )

        message = f"🗑️ Reset **{count}** timers."

    elif view.value is False:
        message = "❌ Cancelled."

    else:
        message = "⏱️ Timed out."

    try:
        await view.message.edit(
            content=message,
            view=None
        )
    except discord.HTTPException:
        await ctx.send(message)


@bot.command(name="editboss")
@critical_command()
async def edit_boss_command(
    ctx,
    *,
    args: str
):
    global SPAWN_DATA

    parts = args.split(" ", 1)

    if len(parts) < 2:
        await ctx.send(
            "❌ Format: `!editboss <boss> <time>`"
        )
        return

    boss_query, time_text = parts

    boss = find_boss(boss_query)

    if not boss:
        await ctx.send(
            f"❌ Boss not found: `{boss_query}`"
        )
        return

    new_duration = parse_duration(time_text)

    if new_duration.total_seconds() <= 0:
        await ctx.send(
            "❌ Invalid duration."
        )
        return

    days = new_duration.days
    hours = new_duration.seconds // 3600
    minutes = (
        new_duration.seconds % 3600
    ) // 60

    duration_text = (
        f"{days}d {hours}h {minutes}m"
    )

    boss_key = get_boss_key(boss)
    updated = False

    for bosses in SPAWN_DATA.values():
        if not isinstance(bosses, list):
            continue

        for stored_boss in bosses:
            if (
                str(stored_boss.get("name", "")).casefold()
                == boss_key
            ):
                stored_boss["spawn"] = duration_text
                updated = True
                break

        if updated:
            break

    if not updated:
        await ctx.send(
            "❌ Boss was not found in data.json."
        )
        return

    if not save_json(DATA_FILE, SPAWN_DATA):
        await ctx.send(
            "❌ Could not save data.json."
        )
        return

    SPAWN_DURATION_CACHE[boss_key] = new_duration

    log_event(
        f"Edit: {boss['name']} spawn changed to "
        f"{duration_text} by {ctx.author.name} "
        f"in {ctx.guild.name}"
    )

    await ctx.send(
        f"✅ **{boss['name']}** spawn time changed "
        f"to `{duration_text}`."
    )


# ===========================
#        BOSS MENUS
# ===========================

@bot.command(
    name="bosses",
    aliases=["menu", "bossmenu", "categories"]
)
async def bosses_menu_command(ctx):
    embed = discord.Embed(
        title="📋 Boss Menu",
        description=(
            "Choose a category from the dropdown below.\n\n"
            "The menu shows levels, spawn times, "
            "windows, live status, and progress."
        ),
        color=0x5865F2
    )

    embed.set_footer(
        text=(
            "You can also use !warden, !frozen, "
            "!dl, !edl, !midr, or !raids."
        )
    )

    await ctx.send(
        embed=embed,
        view=BossCategoryView()
    )


@bot.command(name="list")
async def list_category_command(
    ctx,
    *,
    category_query: str = None
):
    if not category_query:
        embed = discord.Embed(
            title="📚 Boss Categories",
            color=0x9B59B6
        )

        for command_name, info in CATEGORY_COMMANDS.items():
            embed.add_field(
                name=f"!{command_name}",
                value=info["category"],
                inline=True
            )

        await ctx.send(embed=embed)
        return

    normalized = category_query.casefold()
    category_name = None

    for command_name, info in CATEGORY_COMMANDS.items():
        valid_names = {
            command_name.casefold(),
            info["category"].casefold(),
            *(
                alias.casefold()
                for alias in info["aliases"]
            )
        }

        if normalized in valid_names:
            category_name = info["category"]
            break

    if (
        not category_name
        or not SPAWN_DATA
        or category_name not in SPAWN_DATA
    ):
        await ctx.send("❌ Category not found.")
        return

    lines = []

    for boss in SPAWN_DATA[category_name]:
        lines.append(
            f"**{boss['name']}** "
            f"`Lv.{boss.get('level', '?')}`\n"
            f"`Spawn: {format_time(get_spawn_duration(boss))} | "
            f"Window: {format_time(get_window_duration(boss))}`"
        )

    for chunk in split_embed_lines(lines):
        embed = discord.Embed(
            title=f"📋 {category_name}",
            description=chunk,
            color=0x3498DB
        )

        await ctx.send(embed=embed)


@bot.command(name="shortcuts")
async def shortcuts_command(ctx):
    grouped = defaultdict(list)

    for shortcut, boss_name in BOSS_SHORTCUTS.items():
        grouped[boss_name].append(
            f"`{shortcut}`"
        )

    lines = [
        f"**{boss_name}**: "
        f"{', '.join(shortcuts)}"
        for boss_name, shortcuts in grouped.items()
    ]

    for chunk in split_embed_lines(lines):
        embed = discord.Embed(
            title="⚡ Boss Shortcuts",
            description=chunk,
            color=0xE67E22
        )

        await ctx.send(embed=embed)


def create_category_handler(category_name: str):
    async def category_handler(ctx):
        embeds = await build_category_embeds(
            ctx.guild,
            category_name
        )

        for embed in embeds:
            await ctx.send(embed=embed)

    return category_handler


for command_name, command_info in CATEGORY_COMMANDS.items():
    handler = create_category_handler(
        command_info["category"]
    )

    bot.command(
        name=command_name,
        aliases=command_info["aliases"]
    )(handler)


@bot.command(name="all")
async def all_categories_command(ctx):
    embed = discord.Embed(
        title="📚 Boss Categories",
        color=0x9B59B6
    )

    for command_name, info in CATEGORY_COMMANDS.items():
        embed.add_field(
            name=f"!{command_name}",
            value=info["category"],
            inline=True
        )

    embed.set_footer(
        text="Use !bosses for the interactive menu."
    )

    await ctx.send(embed=embed)


# ===========================
#      CHANNEL COMMANDS
# ===========================

@bot.command(
    name="setchannel",
    aliases=["addchannel"]
)
@critical_command()
async def set_channel_command(ctx):
    guild_id = str(ctx.guild.id)
    channel_id = str(ctx.channel.id)

    added = db_add_channel(
        guild_id,
        channel_id
    )

    total = len(
        db_get_channels(guild_id)
    )

    if added:
        log_event(
            f"Added channel {ctx.channel.id} by "
            f"{ctx.author.name} in {ctx.guild.name}"
        )

        await ctx.send(
            f"✅ Added {ctx.channel.mention} to "
            f"notifications.\n"
            f"**{total}** notification channel(s) configured."
        )
    else:
        await ctx.send(
            f"ℹ️ {ctx.channel.mention} is already configured.\n"
            f"**{total}** notification channel(s) configured."
        )


@bot.command(
    name="removechannel",
    aliases=["unsetchannel", "delchannel"]
)
@critical_command()
async def remove_channel_command(
    ctx,
    channel: discord.TextChannel = None
):
    target = channel or ctx.channel

    removed = db_remove_channel(
        str(ctx.guild.id),
        str(target.id)
    )

    if removed:
        log_event(
            f"Removed channel {target.id} by "
            f"{ctx.author.name} in {ctx.guild.name}"
        )

        await ctx.send(
            f"🗑️ Removed {target.mention} from notifications."
        )
    else:
        await ctx.send(
            f"⚠️ {target.mention} was not in the "
            "notification channel list."
        )


@bot.command(name="channels")
async def channels_command(ctx):
    channel_ids = db_get_channels(
        str(ctx.guild.id)
    )

    if not channel_ids:
        await ctx.send(
            "❌ No notification channels configured.\n"
            "Use `!setchannel` in each channel that "
            "should receive notifications."
        )
        return

    lines = []

    for channel_id in channel_ids:
        try:
            channel = bot.get_channel(
                int(channel_id)
            )
        except (TypeError, ValueError):
            channel = None

        if channel:
            lines.append(f"• {channel.mention}")
        else:
            lines.append(
                f"• `{channel_id}` *(unavailable or deleted)*"
            )

    embed = discord.Embed(
        title="📢 Notification Channels",
        description="\n".join(lines),
        color=0x5865F2
    )

    embed.set_footer(
        text=f"{len(channel_ids)} channel(s) configured"
    )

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
        await ctx.send(
            "📜 No activity has been recorded."
        )
        return

    description = "\n".join(
        logs_cache[-20:]
    )

    if len(description) > 4000:
        description = description[-4000:]

    embed = discord.Embed(
        title="📜 Bot Activity Log",
        description=description,
        color=0x7289DA
    )

    embed.set_footer(
        text=(
            f"Showing the latest 20 of "
            f"{len(logs_cache)} entries"
        )
    )

    await ctx.send(embed=embed)


@bot.command(name="backup")
@critical_command()
async def backup_command(ctx):
    buffer = io.BytesIO()

    with zipfile.ZipFile(
        buffer,
        "w",
        zipfile.ZIP_DEFLATED
    ) as archive:
        if os.path.exists(DATA_FILE):
            archive.write(
                DATA_FILE,
                arcname="data.json"
            )

    buffer.seek(0)

    await ctx.send(
        "📦 Boss data backup:",
        file=discord.File(
            buffer,
            filename="backup.zip"
        )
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
    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.CheckFailure):
        return

    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send(
            f"⏳ Please wait "
            f"`{error.retry_after:.1f}s`."
        )
        return

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(
            "❌ A required argument is missing. "
            "Use `!help` for command examples."
        )
        return

    if isinstance(error, commands.BadArgument):
        await ctx.send(
            "❌ Invalid command argument. "
            "Check the role, channel, boss name, or time."
        )
        return

    if isinstance(error, commands.NoPrivateMessage):
        await ctx.send(
            "❌ This command can only be used in a server."
        )
        return

    original = getattr(error, "original", error)
    print(f"❌ Command error: {original}")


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
    except Exception as error:
        print(f"⚠️ Shutdown save error: {error}")

    await bot.close()


if sys.platform != "win32":
    try:
        event_loop = asyncio.get_event_loop()

        for system_signal in (
            signal.SIGINT,
            signal.SIGTERM
        ):
            event_loop.add_signal_handler(
                system_signal,
                lambda: asyncio.create_task(shutdown())
            )

    except Exception:
        pass


token = os.getenv("TOKEN")

if not token:
    raise RuntimeError(
        "TOKEN environment variable is not set"
    )

bot.run(token)