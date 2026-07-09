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
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional, Dict, List, Tuple

# --- Configuration ---
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None,
    case_insensitive=True,
    allowed_mentions=discord.AllowedMentions(roles=True, everyone=False, users=False)
)

DATA_FILE = 'data.json'
DATA_DIR = '/data'
os.makedirs(DATA_DIR, exist_ok=True)

# All timers in one flat file (shared across servers)
TIMERS_FILE = os.path.join(DATA_DIR, 'timers.json')
CHANNELS_FILE = os.path.join(DATA_DIR, 'channels.json')
NOTIFIED_FILE = os.path.join(DATA_DIR, 'notified.json')
PERMISSIONS_FILE = os.path.join(DATA_DIR, 'permissions.json')
LOGS_FILE = os.path.join(DATA_DIR, 'logs.json')
ROLES_FILE = os.path.join(DATA_DIR, 'roles.json')
CLAIMS_FILE = os.path.join(DATA_DIR, 'claims.json')

OWNER_USERNAME = "evanora0"
ALLOWED_ROLES = {"dev", "moderator", "mod", "admin"}
KILL_COOLDOWN = timedelta(minutes=5)
CLAIM_DURATION = timedelta(minutes=15)

# --- In-Memory Caches ---
SPAWN_DATA: Optional[Dict] = None
BOSS_LOOKUP: Dict[str, dict] = {}
BOSS_NAME_LOOKUP: Dict[str, dict] = {}
CATEGORY_LOOKUP: Dict[str, str] = {}
logs_cache: List[str] = []

# SHARED TIMERS - flat structure (no guild_id, just boss_key -> datetime)
TIMERS_CACHE: Dict[str, datetime] = {}

# Per-server caches
CHANNELS_CACHE: Dict[str, List[str]] = {}
NOTIFIED_CACHE: Dict[str, bool] = {}
ROLES_CACHE: Dict[str, Dict[str, str]] = {}
PERMS_CACHE: Dict[str, List[str]] = {}
CLAIMS_CACHE: Dict[str, Dict[str, Tuple[str, datetime]]] = {}

# --- Boss Data ---
BOSS_SHORTCUTS = {
    "mani": "Crom's Hellborne Manikin",
    "prot": "Proteus", "gele": "Gelebron", "bt": "Bloodthorn the Ravenous",
    "bloodthorn": "Bloodthorn the Ravenous", "dino": "Dhiothu",
    "necro": "Efnisien the Necromancer", "mord": "Mordris", "hrung": "Hrungnir",
    "180": "King Snorri Bonechewer", "70": "Inferno Fellfire",
    "75": "Sleatskean Chillmist", "80": "Aberrant Starspell",
    "85": "Spirehoof the Corrupted", "falgren": "Falgren Bloodbinde",
    "fal": "Falgren Bloodbinde", "90": "Falgren Bloodbinde",
    "doggy85": "Stonefang", "stone": "Stonefang", "fang": "Stonefang",
    "gor": "Goretusk", "pig": "Goretusk", "bone": "Bonehead",
    "90bo": "Bonehead", "90bl": "Bladewing", "rb": "Redbane",
    "95red": "Redbane", "100sp": "Spearhorn", "sp": "Spearhorn",
    "spear": "Spearhorn", "95": "Ironscale", "iron": "Ironscale",
    "100": "Shivercowl", "100sh": "Shivercowl", "rock": "Rockbelly",
    "105lir": "Rockbelly", "cop": "Coppinger", "120": "The All-Knowing One",
    "eye": "The All-Knowing One", "125": "The Swamp King",
    "swapy": "The Swamp King", "130": "Gnarlroot the Ancient",
    "woody": "Gnarlroot the Ancient", "135": "Chained Empero",
    "chain": "Chained Empero", "stonelord": "Ragnok the Stonelord",
    "140": "Ragnok the Stonelord", "145": "Ignus the Lavalord",
    "lavalord": "Ignus the Lavalord", "150": "Glashtyn Deepscale",
    "spider": "Spider Queen Ulrob", "155": "Spider Queen Ulrob",
    "160": "High Priest Bor-Ag-Valon", "165": "High King Krem-Nor-Borok",
    "170": "Firbolg Champion Sreng", "185": "Ifryn Onyxclaw",
    "190": "Magister Skath", "195": "General Gron", "200": "Krothur the Condemned",
    "205": "Cragskor", "210": "Revenant of Anguish", "215": "Unox Mindrender"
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

# ===========================
#   JSON HELPERS
# ===========================
def _read_json(path: str, default=None):
    if default is None:
        default = {}
    if not os.path.exists(path):
        return default
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            return json.loads(content) if content else default
    except Exception as e:
        print(f"❌ Read error ({path}): {e}")
        return default

def _write_json(path: str, data) -> bool:
    try:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, separators=(',', ': '))
        os.replace(tmp, path)
        return True
    except Exception as e:
        print(f"❌ Write error ({path}): {e}")
        return False

def _save_timers():
    _write_json(TIMERS_FILE, {k: v.isoformat() for k, v in TIMERS_CACHE.items()})

def _save_channels():
    _write_json(CHANNELS_FILE, CHANNELS_CACHE)

def _save_notified():
    _write_json(NOTIFIED_FILE, NOTIFIED_CACHE)

def _save_roles():
    _write_json(ROLES_FILE, ROLES_CACHE)

def _save_perms():
    _write_json(PERMISSIONS_FILE, PERMS_CACHE)

def _save_claims():
    data = {}
    for gid, claims in CLAIMS_CACHE.items():
        data[gid] = {}
        for bkey, (uid, expiry) in claims.items():
            data[gid][bkey] = (uid, expiry.isoformat())
    _write_json(CLAIMS_FILE, data)

def load_caches():
    global logs_cache

    # SHARED TIMERS - load flat structure
    TIMERS_CACHE.clear()
    raw = _read_json(TIMERS_FILE)
    if isinstance(raw, dict):
        for bkey, iso in raw.items():
            try:
                dt = datetime.fromisoformat(iso)
                TIMERS_CACHE[bkey] = dt
            except Exception:
                continue

    # Channels
    CHANNELS_CACHE.clear()
    raw = _read_json(CHANNELS_FILE)
    if isinstance(raw, dict):
        for gid, val in raw.items():
            if isinstance(val, list):
                CHANNELS_CACHE[gid] = [str(x) for x in val]
            elif isinstance(val, str):
                CHANNELS_CACHE[gid] = [val]

    # Notified
    NOTIFIED_CACHE.clear()
    raw = _read_json(NOTIFIED_FILE)
    if isinstance(raw, dict):
        NOTIFIED_CACHE.update(raw)

    # Roles
    ROLES_CACHE.clear()
    raw = _read_json(ROLES_FILE)
    if isinstance(raw, dict):
        ROLES_CACHE.update(raw)

    # Permissions
    PERMS_CACHE.clear()
    raw = _read_json(PERMISSIONS_FILE)
    if isinstance(raw, dict):
        PERMS_CACHE.update(raw)

    # Claims
    CLAIMS_CACHE.clear()
    raw = _read_json(CLAIMS_FILE)
    if isinstance(raw, dict):
        for gid, claims in raw.items():
            CLAIMS_CACHE[gid] = {}
            for bkey, (uid, iso) in claims.items():
                try:
                    CLAIMS_CACHE[gid][bkey] = (uid, datetime.fromisoformat(iso))
                except Exception:
                    continue

    try:
        logs_cache = _read_json(LOGS_FILE, default=[])[-200:]
    except Exception:
        logs_cache = []

    print(f"✅ Caches loaded: {len(TIMERS_CACHE)} shared timers, "
          f"{sum(len(v) for v in CHANNELS_CACHE.values())} channels, "
          f"{len(NOTIFIED_CACHE)} notified, {len(CLAIMS_CACHE)} claims")

# ===========================
#   SHARED TIMER FUNCTIONS (NO guild_id)
# ===========================
def db_get_timer(boss_key: str) -> Optional[datetime]:
    return TIMERS_CACHE.get(boss_key)

def db_get_all_timers() -> Dict[str, datetime]:
    return dict(TIMERS_CACHE)

def db_upsert_timer(boss_key: str, last_kill: datetime):
    TIMERS_CACHE[boss_key] = last_kill
    _save_timers()

def db_delete_timer(boss_key: str):
    if boss_key in TIMERS_CACHE:
        del TIMERS_CACHE[boss_key]
        _save_timers()

def db_delete_all_timers():
    TIMERS_CACHE.clear()
    _save_timers()

def db_get_guild_timers(guild_id: str) -> Dict[str, datetime]:
    """Returns shared timers - same for all guilds"""
    return dict(TIMERS_CACHE)

# --- Channel Functions ---
def db_get_channels(guild_id: str) -> List[str]:
    return list(CHANNELS_CACHE.get(guild_id, []))

def db_get_all_channels() -> Dict[str, List[str]]:
    return {gid: list(chs) for gid, chs in CHANNELS_CACHE.items()}

def db_add_channel(guild_id: str, channel_id: str) -> bool:
    cid = str(channel_id)
    if guild_id not in CHANNELS_CACHE:
        CHANNELS_CACHE[guild_id] = []
    if cid not in CHANNELS_CACHE[guild_id]:
        CHANNELS_CACHE[guild_id].append(cid)
        _save_channels()
        return True
    return False

def db_upsert_channel(guild_id: str, channel_id: str):
    return db_add_channel(guild_id, channel_id)

def db_remove_channel(guild_id: str, channel_id: str) -> bool:
    cid = str(channel_id)
    if guild_id in CHANNELS_CACHE and cid in CHANNELS_CACHE[guild_id]:
        CHANNELS_CACHE[guild_id].remove(cid)
        if not CHANNELS_CACHE[guild_id]:
            del CHANNELS_CACHE[guild_id]
        _save_channels()
        return True
    return False

# --- Notified Functions ---
def db_is_notified(key: str) -> bool:
    return key in NOTIFIED_CACHE

def db_set_notified(key: str):
    NOTIFIED_CACHE[key] = True
    _save_notified()

def db_delete_notified(key: str):
    if key in NOTIFIED_CACHE:
        del NOTIFIED_CACHE[key]
        _save_notified()

def db_delete_notified_prefix(prefix: str) -> int:
    keys = [k for k in NOTIFIED_CACHE if k.startswith(prefix)]
    for k in keys:
        del NOTIFIED_CACHE[k]
    if keys:
        _save_notified()
    return len(keys)

# --- Permission Functions ---
def db_is_permitted(guild_id: str, user_id: str) -> bool:
    return user_id in PERMS_CACHE.get(guild_id, [])

def db_get_permitted_users(guild_id: str) -> List[str]:
    return list(PERMS_CACHE.get(guild_id, []))

def db_add_permission(guild_id: str, user_id: str):
    if guild_id not in PERMS_CACHE:
        PERMS_CACHE[guild_id] = []
    if user_id not in PERMS_CACHE[guild_id]:
        PERMS_CACHE[guild_id].append(user_id)
        _save_perms()

def db_remove_permission(guild_id: str, user_id: str) -> bool:
    if guild_id in PERMS_CACHE and user_id in PERMS_CACHE[guild_id]:
        PERMS_CACHE[guild_id].remove(user_id)
        _save_perms()
        return True
    return False

# --- Role Functions ---
def db_get_roles(guild_id: str) -> Dict[str, str]:
    return dict(ROLES_CACHE.get(guild_id, {}))

def db_set_role(guild_id: str, category_key: str, role_id: str):
    if guild_id not in ROLES_CACHE:
        ROLES_CACHE[guild_id] = {}
    ROLES_CACHE[guild_id][category_key] = role_id
    _save_roles()

def db_remove_role(guild_id: str, category_key: str) -> bool:
    if guild_id in ROLES_CACHE and category_key in ROLES_CACHE[guild_id]:
        del ROLES_CACHE[guild_id][category_key]
        if not ROLES_CACHE[guild_id]:
            del ROLES_CACHE[guild_id]
        _save_roles()
        return True
    return False

# --- Claim Functions ---
def db_get_claim(guild_id: str, boss_key: str) -> Optional[Tuple[str, datetime]]:
    claims = CLAIMS_CACHE.get(guild_id, {})
    claim = claims.get(boss_key)
    if claim and claim[1] > discord.utils.utcnow():
        return claim
    return None

def db_set_claim(guild_id: str, boss_key: str, user_id: str):
    if guild_id not in CLAIMS_CACHE:
        CLAIMS_CACHE[guild_id] = {}
    expiry = discord.utils.utcnow() + CLAIM_DURATION
    CLAIMS_CACHE[guild_id][boss_key] = (user_id, expiry)
    _save_claims()

def db_remove_claim(guild_id: str, boss_key: str) -> bool:
    if guild_id in CLAIMS_CACHE and boss_key in CLAIMS_CACHE[guild_id]:
        del CLAIMS_CACHE[guild_id][boss_key]
        _save_claims()
        return True
    return False

def db_get_all_claims() -> Dict[str, Dict[str, Tuple[str, datetime]]]:
    return {gid: dict(claims) for gid, claims in CLAIMS_CACHE.items()}

def db_remove_expired_claims():
    now = discord.utils.utcnow()
    removed = 0
    for gid in list(CLAIMS_CACHE.keys()):
        for bkey in list(CLAIMS_CACHE[gid].keys()):
            _, expiry = CLAIMS_CACHE[gid][bkey]
            if expiry <= now:
                del CLAIMS_CACHE[gid][bkey]
                removed += 1
    if removed:
        _save_claims()
    return removed

# --- Log Functions ---
def db_get_recent_logs(limit: int = 200) -> List[str]:
    data = _read_json(LOGS_FILE, default=[])
    return data[-limit:]

def db_insert_log(message: str):
    data = _read_json(LOGS_FILE, default=[])
    ts = discord.utils.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    data.append(f"[{ts}] {message}")
    if len(data) > 200:
        data = data[-200:]
    _write_json(LOGS_FILE, data)

def log_event(msg: str):
    global logs_cache
    ts = discord.utils.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    entry = f"[{ts}] {msg}"
    logs_cache.append(entry)
    if len(logs_cache) > 200:
        logs_cache = logs_cache[-200:]
    try:
        db_insert_log(msg)
    except Exception as e:
        print(f"⚠️ Log write error: {e}")

# ===========================
#    PERMISSION SYSTEM
# ===========================
def is_owner(user) -> bool:
    return user.name.lower() == OWNER_USERNAME.lower()

def has_allowed_role(member) -> bool:
    if not hasattr(member, 'roles'):
        return False
    return any(role.name.lower() in ALLOWED_ROLES for role in member.roles)

def is_permitted_user(guild_id: str, user_id: str) -> bool:
    try:
        return db_is_permitted(guild_id, user_id)
    except Exception:
        return False

def can_use_critical(ctx) -> bool:
    return (is_owner(ctx.author) or
            has_allowed_role(ctx.author) or
            is_permitted_user(str(ctx.guild.id), str(ctx.author.id)))

def critical_command():
    async def predicate(ctx):
        if can_use_critical(ctx):
            return True
        await ctx.send("🔒 **Permission Denied** — Owner, Mod, or Permitted only.")
        return False
    return commands.check(predicate)

# ===========================
#    CONFIRMATION BUTTONS
# ===========================
class ConfirmView(discord.ui.View):
    def __init__(self, ctx, confirm_callback):
        super().__init__(timeout=30)
        self.ctx = ctx
        self.confirm_callback = confirm_callback
        self.value = None
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("You cannot use this button.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="✅ Confirm", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="❌ Cancel", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = False
        await interaction.response.defer()
        self.stop()

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except:
                pass

# ===========================
#    STATIC DATA LOADER
# ===========================
def load_json(filename: str, default=None):
    if default is None:
        default = {}
    if not os.path.exists(filename):
        return default
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            return json.loads(content) if content else default
    except Exception as e:
        print(f"❌ Load error ({filename}): {e}")
        return default

def save_json(filename: str, data) -> bool:
    try:
        tmp = filename + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, separators=(',', ': '))
        os.replace(tmp, filename)
        return True
    except Exception as e:
        print(f"❌ Save error ({filename}): {e}")
        return False

def load_spawn_data():
    global SPAWN_DATA
    SPAWN_DATA = load_json(DATA_FILE, {})
    BOSS_LOOKUP.clear()
    BOSS_NAME_LOOKUP.clear()
    CATEGORY_LOOKUP.clear()

    if SPAWN_DATA:
        for cat_name, bosses in SPAWN_DATA.items():
            for boss in bosses:
                if "spawn" not in boss or "window" not in boss:
                    print(f"⚠️ Missing data for '{boss.get('name', '?')}'")

                # Pre-compute durations
                try:
                    boss["_spawn_td"] = parse_duration(boss.get("spawn", "0"))
                    boss["_window_td"] = parse_duration(boss.get("window", "0"))
                except Exception:
                    boss["_spawn_td"] = timedelta(0)
                    boss["_window_td"] = timedelta(0)

                name_lower = boss["name"].lower()
                BOSS_NAME_LOOKUP[name_lower] = boss
                CATEGORY_LOOKUP[name_lower] = cat_name
                BOSS_LOOKUP[name_lower] = boss

                for shortcut, full in BOSS_SHORTCUTS.items():
                    if full.lower() == name_lower:
                        BOSS_LOOKUP[shortcut.lower()] = boss

    print(f"✅ Loaded: {len(BOSS_NAME_LOOKUP)} bosses")

# ===========================
#     CORE UTILITIES
# ===========================
def find_boss(query: str) -> Optional[dict]:
    if not query:
        return None
    q = query.strip().lower()
    if q in BOSS_LOOKUP:
        return BOSS_LOOKUP[q]
    for name, boss in BOSS_NAME_LOOKUP.items():
        if q in name:
            return boss
    return None

def parse_duration(s: str) -> timedelta:
    if not s:
        return timedelta(0)
    s = str(s).lower()
    total = 0
    patterns = [
        (r'(\d+)\s*d(?:ays?)?', 86400),
        (r'(\d+)\s*h(?:ours?)?', 3600),
        (r'(\d+)\s*m(?:ins?|inutes?)?', 60),
        (r'(\d+)\s*s(?:ecs?|econds?)?', 1)
    ]
    for pattern, multiplier in patterns:
        match = re.search(pattern, s)
        if match:
            total += int(match.group(1)) * multiplier
    return timedelta(seconds=total)

def format_time(td: timedelta) -> str:
    secs = max(0, int(td.total_seconds()))
    if secs == 0:
        return "0s"
    d, r = divmod(secs, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h:
        parts.append(f"{h}h")
    if m:
        parts.append(f"{m}m")
    if s and not d:
        parts.append(f"{s}s")
    return " ".join(parts) if parts else "0s"

# ===========================
#   PROGRESS BAR SYSTEM
# ===========================
def make_progress_bar(percent: float, length: int = 12) -> str:
    percent = max(0.0, min(100.0, percent))
    filled = int((percent / 100) * length)
    empty = length - filled

    if percent < 25:
        fill_char = "🔴"
    elif percent < 50:
        fill_char = "🟠"
    elif percent < 75:
        fill_char = "🟡"
    else:
        fill_char = "🟢"

    return f"{fill_char * filled}{'⚫' * empty} `{percent:.0f}%`"

def get_spawn_progress(boss: dict, last_kill: datetime, now: datetime) -> Tuple[float, timedelta, datetime]:
    spawn_duration = boss.get("_spawn_td") or parse_duration(boss.get("spawn", "0"))
    next_spawn = last_kill + spawn_duration
    remaining = next_spawn - now

    if spawn_duration.total_seconds() <= 0:
        return 100.0, timedelta(0), next_spawn

    elapsed = (now - last_kill).total_seconds()
    total = spawn_duration.total_seconds()
    progress = max(0.0, min(100.0, (elapsed / total) * 100))

    return progress, remaining, next_spawn

def get_window_progress(boss: dict, next_spawn: datetime, now: datetime) -> Tuple[float, timedelta, datetime]:
    window_duration = boss.get("_window_td") or parse_duration(boss.get("window", "0"))
    window_end = next_spawn + window_duration
    time_left = window_end - now

    if window_duration.total_seconds() <= 0:
        return 100.0, timedelta(0), window_end

    elapsed = (now - next_spawn).total_seconds()
    total = window_duration.total_seconds()
    progress = max(0.0, min(100.0, (elapsed / total) * 100))

    return progress, time_left, window_end

def get_status(boss: dict, last_kill: datetime, now: datetime, is_raid: bool = False) -> str:
    progress, remaining, next_spawn = get_spawn_progress(boss, last_kill, now)

    if remaining.total_seconds() > 0:
        bar = make_progress_bar(progress)
        return f"⏳ {format_time(remaining)}\n{bar}"

    window_progress, window_left, window_end = get_window_progress(boss, next_spawn, now)

    if now <= window_end:
        bar = make_progress_bar(window_progress)
        if is_raid:
            chance = int(5 + (window_progress / 100) * 95)
            return f"🟢 OPEN ({chance}%)\n{bar}\n⏳ {format_time(window_left)} left"
        return f"🟢 OPEN\n{bar}\n⏳ {format_time(window_left)} left"

    return "⛔ Passed"

def split_embed_lines(lines: List[str], max_chars: int = 4000) -> List[str]:
    chunks, current, current_len = [], [], 0
    for line in lines:
        l_len = len(line) + 1
        if current_len + l_len > max_chars and current:
            chunks.append("\n".join(current))
            current, current_len = [line], l_len
        else:
            current.append(line)
            current_len += l_len
    if current:
        chunks.append("\n".join(current))
    return chunks

# ===========================
#   MODERN UI / EMBED HELPERS
# ===========================
async def build_category_embeds(guild: discord.Guild, cat_name: str) -> List[discord.Embed]:
    now = discord.utils.utcnow()

    if not SPAWN_DATA or cat_name not in SPAWN_DATA:
        return [
            discord.Embed(
                title="❌ Category not found",
                description="This category does not exist in data.json.",
                color=0xe74c3c
            )
        ]

    guild_id = str(guild.id)
    is_raid = cat_name in RAID_CATEGORIES
    # Use SHARED timers - same for all guilds
    all_timers = db_get_all_timers()
    lines = []

    for boss in SPAWN_DATA[cat_name]:
        key = boss["name"].lower()
        level = boss.get("level", "?")

        spawn_dur = format_time(boss.get("_spawn_td") or parse_duration(boss.get("spawn", "0")))
        window_dur = format_time(boss.get("_window_td") or parse_duration(boss.get("window", "0")))

        last_kill = all_timers.get(key)
        claim_info = ""
        claim = db_get_claim(guild_id, key)
        if claim:
            user_id, expiry = claim
            user = guild.get_member(int(user_id))
            if user:
                claim_info = f"\n🛡️ Claimed by {user.mention} (expires <t:{int(expiry.timestamp())}:R>)"

        if last_kill is not None:
            if last_kill.tzinfo is None:
                last_kill = last_kill.replace(tzinfo=now.tzinfo)

            try:
                status = get_status(boss, last_kill, now, is_raid)

                spawn_d = boss.get("_spawn_td") or parse_duration(boss["spawn"])
                window_d = boss.get("_window_td") or parse_duration(boss["window"])
                next_spawn = last_kill + spawn_d
                window_end = next_spawn + window_d

                if next_spawn > now:
                    extra_time = f"Spawns <t:{int(next_spawn.timestamp())}:R>"
                elif next_spawn <= now <= window_end:
                    extra_time = f"Closes <t:{int(window_end.timestamp())}:R>"
                else:
                    extra_time = "Window passed"

            except Exception:
                status = "❌ Error"
                extra_time = "Unable to calculate time"
        else:
            status = "❌ No timer"
            extra_time = "Use `!kill <boss>` or `!set <boss> <time>`"

        lines.append(
            f"**{boss['name']}** `(Lv.{level})`\n"
            f"`Spawn: {spawn_dur} | Window: {window_dur}`\n"
            f"{status}{claim_info}\n"
            f"🕒 {extra_time}"
        )

    embeds = []
    chunks = split_embed_lines(lines, max_chars=3800)

    for index, chunk in enumerate(chunks, start=1):
        embed = discord.Embed(
            title=f"📋 {cat_name} Status",
            description=chunk,
            color=0x3498db,
            timestamp=now
        )

        if len(chunks) > 1:
            embed.set_footer(text=f"Page {index}/{len(chunks)} | Use !timer <boss> for single boss detail")
        else:
            embed.set_footer(text="Use !timer <boss> for single boss detail | Use !kill <boss> to record kill")

        embeds.append(embed)

    return embeds

async def build_single_timer_embed(guild_id: str, boss_key: str) -> discord.Embed:
    boss = BOSS_NAME_LOOKUP.get(boss_key)

    if not boss:
        return discord.Embed(
            title="❌ Boss not found",
            description="This boss no longer exists in data.json.",
            color=0xe74c3c
        )

    # Get shared timer
    last_kill = db_get_timer(boss_key)
    if last_kill is None:
        return discord.Embed(
            title=f"❌ No timer for {boss['name']}",
            description=f"Use `!kill {boss['name'].lower()}` first.",
            color=0xe74c3c
        )

    now = discord.utils.utcnow()

    if last_kill.tzinfo is None:
        last_kill = last_kill.replace(tzinfo=now.tzinfo)

    progress, remaining, next_spawn = get_spawn_progress(boss, last_kill, now)

    level = boss.get("level", "?")
    embed = discord.Embed(color=0x3498db, timestamp=now)

    if remaining.total_seconds() > 0:
        bar = make_progress_bar(progress)
        embed.title = f"⏳ {boss['name']} `(Lv.{level})`"
        embed.description = (
            f"**{format_time(remaining)}** until spawn\n"
            f"{bar}\n"
            f"Spawns <t:{int(next_spawn.timestamp())}:R>"
        )
    else:
        window_prog, window_left, window_end = get_window_progress(boss, next_spawn, now)
        bar = make_progress_bar(window_prog)
        embed.title = f"🟢 {boss['name']} `(Lv.{level})` is OPEN!"
        embed.color = 0x00ff00
        embed.description = (
            f"**{format_time(window_left)}** left in window\n"
            f"{bar}\n"
            f"Closes <t:{int(window_end.timestamp())}:R>"
        )

    # Add claim info
    claim = db_get_claim(guild_id, boss_key)
    if claim:
        user_id, expiry = claim
        user = bot.get_user(int(user_id))
        if user:
            embed.add_field(
                name="🛡️ Claimed by",
                value=f"{user.mention} (expires <t:{int(expiry.timestamp())}:R>)",
                inline=False
            )

    return embed

# ===========================
#       MODERN DISCORD UI
# ===========================
class SpawnSoonView(discord.ui.View):
    def __init__(self, boss_key: str):
        super().__init__(timeout=3600)
        self.boss_key = boss_key

    @discord.ui.button(label="⏱️ Timer", style=discord.ButtonStyle.secondary)
    async def timer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = await build_single_timer_embed(str(interaction.guild.id), self.boss_key)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="📋 Category", style=discord.ButtonStyle.primary)
    async def category_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        category = CATEGORY_LOOKUP.get(self.boss_key)
        if not category:
            return await interaction.response.send_message("❌ Category not found.", ephemeral=True)

        embeds = await build_category_embeds(interaction.guild, category)
        await interaction.response.send_message(embeds=embeds[:10], ephemeral=True)

class BossOpenView(discord.ui.View):
    def __init__(self, boss_key: str):
        super().__init__(timeout=3600)
        self.boss_key = boss_key

    @discord.ui.button(label="✅ Record Kill", style=discord.ButtonStyle.success)
    async def record_kill_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        boss = BOSS_NAME_LOOKUP.get(self.boss_key)

        if not boss:
            return await interaction.response.send_message("❌ Boss not found.", ephemeral=True)

        now = discord.utils.utcnow()

        last_kill = db_get_timer(self.boss_key)
        if last_kill is not None:
            if last_kill.tzinfo is None:
                last_kill = last_kill.replace(tzinfo=now.tzinfo)

            time_since = now - last_kill
            if time_since < KILL_COOLDOWN:
                remaining = KILL_COOLDOWN - time_since
                return await interaction.response.send_message(
                    f"⚠️ **{boss['name']}** was already killed **{format_time(time_since)}** ago.\n"
                    f"Please wait `{format_time(remaining)}` before recording again.",
                    ephemeral=True
                )

        # Update shared timer (affects ALL servers)
        db_upsert_timer(self.boss_key, now)
        db_delete_notified_prefix(f"{self.boss_key}_")
        db_remove_claim(str(interaction.guild.id), self.boss_key)

        log_event(f"Button Kill: {boss['name']} by {interaction.user.name} (global)")

        for child in self.children:
            child.disabled = True

        if interaction.message.embeds:
            embed = interaction.message.embeds[0]
            embed.color = 0x2ecc71
            embed.add_field(
                name="✅ Kill Recorded (Global)",
                value=f"Recorded by {interaction.user.mention} at <t:{int(now.timestamp())}:t>\n"
                      f"*This affects all servers!*",
                inline=False
            )
        else:
            embed = discord.Embed(
                title="✅ Kill Recorded (Global)",
                description=f"**{boss['name']}** recorded by {interaction.user.mention}\n"
                           f"*This affectes all servers!*",
                color=0x2ecc71,
                timestamp=now
            )

        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="🛡️ Claim", style=discord.ButtonStyle.primary)
    async def claim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        boss = BOSS_NAME_LOOKUP.get(self.boss_key)
        if not boss:
            return await interaction.response.send_message("❌ Boss not found.", ephemeral=True)

        guild_id = str(interaction.guild.id)
        claim = db_get_claim(guild_id, self.boss_key)

        if claim:
            user_id, _ = claim
            if user_id == str(interaction.user.id):
                db_remove_claim(guild_id, self.boss_key)
                await interaction.response.send_message(
                    f"🗑️ You have unclaimed **{boss['name']}**.",
                    ephemeral=True
                )
            else:
                user = interaction.guild.get_member(int(user_id))
                await interaction.response.send_message(
                    f"⚠️ **{boss['name']}** is already claimed by {user.mention if user else f'<@{user_id}>'}.",
                    ephemeral=True
                )
        else:
            db_set_claim(guild_id, self.boss_key, str(interaction.user.id))
            expiry = discord.utils.utcnow() + CLAIM_DURATION
            await interaction.response.send_message(
                f"🛡️ You have claimed **{boss['name']}**! (expires <t:{int(expiry.timestamp())}:R>)",
                ephemeral=True
            )

    @discord.ui.button(label="⏱️ Timer", style=discord.ButtonStyle.secondary)
    async def timer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = await build_single_timer_embed(str(interaction.guild.id), self.boss_key)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="📋 Category", style=discord.ButtonStyle.primary)
    async def category_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        category = CATEGORY_LOOKUP.get(self.boss_key)
        if not category:
            return await interaction.response.send_message("❌ Category not found.", ephemeral=True)

        embeds = await build_category_embeds(interaction.guild, category)
        await interaction.response.send_message(embeds=embeds[:10], ephemeral=True)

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

        for cmd, info in CATEGORY_COMMANDS.items():
            cat_name = info["category"]
            options.append(
                discord.SelectOption(
                    label=cat_name,
                    value=cat_name,
                    description=f"View {cat_name} timers",
                    emoji=emoji_map.get(cat_name, "📋")
                )
            )

        super().__init__(
            placeholder="Choose a boss category...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        cat_name = self.values[0]
        embeds = await build_category_embeds(interaction.guild, cat_name)

        await interaction.response.send_message(
            embeds=embeds[:10],
            ephemeral=True
        )

class BossCategoryView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(BossCategorySelect())

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True

def resolve_role_for_category(guild: discord.Guild, category: str) -> Optional[discord.Role]:
    info = ROLE_CATEGORIES.get(category)
    if not info or not guild:
        return None

    guild_id = str(guild.id)
    roles_data = ROLES_CACHE.get(guild_id, {})
    role_id = roles_data.get(info["key"])

    if role_id:
        role = guild.get_role(int(role_id))
        if role:
            return role

    # Auto-detect by name (case-insensitive exact match)
    for name in info["default_names"]:
        for r in guild.roles:
            if r.name.lower() == name.lower():
                return r

    return None

def get_role_mention_content(guild: Optional[discord.Guild], boss_key: str) -> str:
    if not guild:
        return ""

    category = CATEGORY_LOOKUP.get(boss_key)
    if not category:
        return ""

    role = resolve_role_for_category(guild, category)
    return role.mention if role else ""

# ===========================
#     BACKGROUND TASKS
# ===========================
@tasks.loop(seconds=15)
async def check_spawns():
    if not SPAWN_DATA or not TIMERS_CACHE or not CHANNELS_CACHE:
        return

    now = discord.utils.utcnow()

    # Clean up expired claims
    db_remove_expired_claims()

    notified_dirty = False

    # For each guild with channels
    for guild_id in list(CHANNELS_CACHE.keys()):
        channel_ids = CHANNELS_CACHE.get(guild_id, [])
        if not channel_ids:
            continue

        # Resolve channels once per guild
        channels = []
        guild_obj = None
        for cid_str in channel_ids:
            try:
                ch = bot.get_channel(int(cid_str))
                if ch:
                    channels.append(ch)
                    if guild_obj is None:
                        guild_obj = ch.guild
            except Exception:
                continue

        if not channels:
            continue

        # Iterate over all SHARED timers
        for boss_key, last_kill in list(TIMERS_CACHE.items()):
            boss = BOSS_NAME_LOOKUP.get(boss_key)
            if not boss:
                continue

            if last_kill.tzinfo is None:
                last_kill = last_kill.replace(tzinfo=now.tzinfo)
                TIMERS_CACHE[boss_key] = last_kill
                _save_timers()

            spawn_d = boss.get("_spawn_td") or parse_duration(boss.get("spawn", "0"))
            window_d = boss.get("_window_td") or parse_duration(boss.get("window", "0"))
            next_spawn = last_kill + spawn_d
            window_end = next_spawn + window_d
            double_end = next_spawn + (window_d * 2)

            # Use guild-specific notification keys
            base_key = f"{guild_id}_{boss_key}"
            key_soon = f"{base_key}_soon"
            key_open = f"{base_key}_open"

            try:
                if next_spawn - timedelta(minutes=5) <= now < next_spawn:
                    if key_soon not in NOTIFIED_CACHE:
                        role_mention = get_role_mention_content(guild_obj, boss_key)
                        level = boss.get('level', '?')
                        embed = discord.Embed(
                            title="⚠️ Spawning Soon!",
                            description=f"**{boss['name']}** (Lv.{level}) spawns in **< 5 minutes!**\n*Shared across all servers*",
                            color=0xffa500,
                            timestamp=now
                        )

                        # Add claim info if exists
                        claim = db_get_claim(guild_id, boss_key)
                        if claim:
                            user_id, _ = claim
                            user = guild_obj.get_member(int(user_id))
                            if user:
                                embed.add_field(
                                    name="🛡️ Claimed by",
                                    value=user.mention,
                                    inline=False
                                )

                        for ch in channels:
                            try:
                                await ch.send(
                                    content=role_mention if role_mention else "",
                                    embed=embed,
                                    view=SpawnSoonView(boss_key)
                                )
                            except Exception:
                                pass

                        NOTIFIED_CACHE[key_soon] = True
                        notified_dirty = True

                elif next_spawn <= now <= window_end:
                    if key_open not in NOTIFIED_CACHE:
                        role_mention = get_role_mention_content(guild_obj, boss_key)
                        level = boss.get('level', '?')
                        embed = discord.Embed(
                            title="🟢 BOSS IS OPEN!",
                            description=f"**{boss['name']}** (Lv.{level}) is open now\n"
                                      f"Closes <t:{int(window_end.timestamp())}:R>\n"
                                      f"*Shared across all servers*",
                            color=0x00ff00,
                            timestamp=now
                        )

                        # Add claim info if exists
                        claim = db_get_claim(guild_id, boss_key)
                        if claim:
                            user_id, expiry = claim
                            user = guild_obj.get_member(int(user_id))
                            if user:
                                embed.add_field(
                                    name="🛡️ Claimed by",
                                    value=f"{user.mention} (expires <t:{int(expiry.timestamp())}:R>)",
                                    inline=False
                                )

                        for ch in channels:
                            try:
                                await ch.send(
                                    content=role_mention if role_mention else "",
                                    embed=embed,
                                    view=BossOpenView(boss_key)
                                )
                            except Exception:
                                pass

                        NOTIFIED_CACHE[key_open] = True
                        notified_dirty = True

                elif now > double_end:
                    if key_soon in NOTIFIED_CACHE:
                        del NOTIFIED_CACHE[key_soon]
                        notified_dirty = True
                    if key_open in NOTIFIED_CACHE:
                        del NOTIFIED_CACHE[key_open]
                        notified_dirty = True

            except discord.Forbidden:
                pass
            except Exception as e:
                print(f"⚠️ Notify error: {e}")

    if notified_dirty:
        _save_notified()

@tasks.loop(hours=6)
async def cleanup_loop():
    try:
        cutoff = discord.utils.utcnow() - timedelta(days=30)
        removed = 0

        # Clean shared timers
        for bkey in list(TIMERS_CACHE.keys()):
            dt = TIMERS_CACHE[bkey]
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=cutoff.tzinfo)
            if dt < cutoff:
                del TIMERS_CACHE[bkey]
                removed += 1

        if removed:
            _save_timers()
            print(f"🧹 Cleaned {removed} old timers")

        # Clean notified
        stale = [k for k in NOTIFIED_CACHE if not any(b in k for b in BOSS_NAME_LOOKUP)]
        for k in stale:
            del NOTIFIED_CACHE[k]

        if stale:
            _save_notified()
            print(f"🧹 Cleaned {len(stale)} stale notifications")

        # Clean claims
        claim_removed = db_remove_expired_claims()
        if claim_removed:
            print(f"🧹 Cleaned {claim_removed} expired claims")

    except Exception as e:
        print(f"⚠️ cleanup_loop error: {e}")

@check_spawns.before_loop
@cleanup_loop.before_loop
async def before_tasks():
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

    db_add_permission(str(ctx.guild.id), str(user.id))
    log_event(f"Permitted {user.name} by {ctx.author.name}")
    await ctx.send(f"✅ **{user.display_name}** can now use critical commands.")

@bot.command(name="unpermit", aliases=["removeperm", "revoke"])
async def unpermit_user(ctx, user: discord.Member = None):
    if not (is_owner(ctx.author) or has_allowed_role(ctx.author)):
        return await ctx.send("🔒 Owner/Mod only.")

    if not user:
        return await ctx.send("Usage: `!unpermit @user`")

    if db_remove_permission(str(ctx.guild.id), str(user.id)):
        log_event(f"Revoked {user.name} by {ctx.author.name}")
        return await ctx.send(f"🗑️ Removed permissions from **{user.display_name}**.")

    await ctx.send(f"⚠️ **{user.display_name}** wasn't permitted.")

@bot.command(name="perms")
async def list_perms(ctx):
    embed = discord.Embed(title="🔐 Permission List", color=0x9b59b6)
    embed.add_field(name="👑 Owner", value=f"`{OWNER_USERNAME}`", inline=False)
    embed.add_field(name="🛡️ Auto-Roles", value=", ".join(f"`{r}`" for r in ALLOWED_ROLES), inline=False)

    permitted = db_get_permitted_users(str(ctx.guild.id))
    if permitted:
        users = []
        for uid in permitted:
            user = ctx.guild.get_member(int(uid))
            users.append(user.mention if user else f"`{uid}`")
        embed.add_field(name=f"✅ Permitted ({len(permitted)})", value="\n".join(users), inline=False)
    else:
        embed.add_field(name="✅ Permitted", value="*None*", inline=False)

    await ctx.send(embed=embed)

# ===========================
#    ROLE COMMANDS
# ===========================
@bot.command(name="setrole")
@critical_command()
async def set_role(ctx, category: str = None, role: discord.Role = None):
    valid_map = {
        "dl": "dl", "dragonlord": "dl", "dragonlords": "dl",
        "edl": "edl", "exalted": "edl",
        "midraid": "midraid", "midr": "midraid", "mid": "midraid", "midraids": "midraid",
        "raids": "raids", "raid": "raids", "endgame": "raids"
    }

    if not category or not role:
        return await ctx.send(
            "Usage: `!setrole <category> @role`\n"
            "Valid categories: `dl`, `edl`, `midraid`, `raids`"
        )

    cat_key = valid_map.get(category.lower())
    if not cat_key:
        return await ctx.send("❌ Invalid category. Use: `dl`, `edl`, `midraid`, or `raids`")

    db_set_role(str(ctx.guild.id), cat_key, str(role.id))
    log_event(f"Role mapping: {cat_key} -> @{role.name} by {ctx.author.name}")
    await ctx.send(f"✅ **{cat_key.upper()}** notifications will now ping {role.mention}")

@bot.command(name="unsetrole")
@critical_command()
async def unset_role(ctx, category: str = None):
    valid_map = {
        "dl": "dl", "dragonlord": "dl", "dragonlords": "dl",
        "edl": "edl", "exalted": "edl",
        "midraid": "midraid", "midr": "midraid", "mid": "midraid", "midraids": "midraid",
        "raids": "raids", "raid": "raids", "endgame": "raids"
    }

    if not category:
        return await ctx.send("Usage: `!unsetrole <category>`")

    cat_key = valid_map.get(category.lower())
    if not cat_key:
        return await ctx.send("❌ Invalid category. Use: `dl`, `edl`, `midraid`, or `raids`")

    if db_remove_role(str(ctx.guild.id), cat_key):
        log_event(f"Role override removed: {cat_key} by {ctx.author.name}")
        await ctx.send(f"🗑️ Override removed for **{cat_key.upper()}**. Will auto-detect by role name now.")
    else:
        await ctx.send(f"⚠️ No manual override set for **{cat_key.upper()}**.")

@bot.command(name="roles")
async def show_roles(ctx):
    embed = discord.Embed(title="📢 Notification Roles", color=0x9b59b6)
    display = {
        "Dragonlord Bosses": "DL (Dragonlord)",
        "Exalted Dragonlord Bosses": "EDL (Exalted Dragonlord)",
        "Mid Raids": "Mid Raids",
        "Endgame Raids": "Endgame Raids"
    }

    for category, label in display.items():
        role = resolve_role_for_category(ctx.guild, category)
        if role:
            info = ROLE_CATEGORIES[category]
            roles_data = db_get_roles(str(ctx.guild.id))
            source = "manual" if roles_data.get(info["key"]) else "auto-detected"
            value = f"{role.mention} *({source})*"
        else:
            value = "*Not found — create a role or use `!setrole`*"

        embed.add_field(name=label, value=value, inline=False)

    embed.set_footer(text="Use !setrole <dl|edl|midraid|raids> @role to override")
    await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def testping(ctx, category: str = None):
    if not category:
        return await ctx.send("Usage: `!testping dl` or `!testping edl` etc.")

    category_map = {
        "dl": "Dragonlord Bosses",
        "edl": "Exalted Dragonlord Bosses",
        "midraid": "Mid Raids",
        "raids": "Endgame Raids"
    }

    cat_full = category_map.get(category.lower())
    if not cat_full:
        return await ctx.send("Valid categories: `dl`, `edl`, `midraid`, `raids`")

    role = resolve_role_for_category(ctx.guild, cat_full)
    if role:
        await ctx.send(
            content=f"Test ping for {cat_full}: {role.mention}",
            embed=discord.Embed(title="🔔 Test Notification", description="If you see this ping, the system works!", color=0x00ff00)
        )
    else:
        await ctx.send(f"❌ No role found for {cat_full}. Use `!setrole {category} @role`")

# ===========================
#       MAIN COMMANDS
# ===========================
@bot.command(name="help", aliases=["h", "commands"])
async def help_cmd(ctx, *, page: str = None):
    if is_owner(ctx.author):
        perm_level = "👑 Owner"
    elif has_allowed_role(ctx.author):
        perm_level = "🛡️ Mod/Dev"
    elif is_permitted_user(str(ctx.guild.id), str(ctx.author.id)):
        perm_level = "✅ Permitted"
    else:
        perm_level = "👤 User"

    pages = {
        "main": {
            "title": "📚 Boss Timer Bot [Global Timers]",
            "color": 0x2ecc71,
            "desc": "Track boss spawns with SHARED timers across all servers!",
            "fields": [
                ("⏱️ Timers", "`!help timers` — Kill, view, and set timers", False),
                ("📋 Lists", "`!help lists` — View categories and spawn data", False),
                ("⚙️ Config", "`!help config` — Set channels, roles, and more", False),
                ("🔐 Admin", "`!help admin` — Permissions and management", False),
                ("Your Access", f"**{perm_level}**", False)
            ],
            "footer": "⚡ Timers are shared across ALL servers!"
        },
        "timers": {
            "title": "⏱️ Timer Commands [Global]",
            "color": 0x3498db,
            "desc": "Core commands for tracking bosses (shared across servers)",
            "fields": [
                ("!kill <boss>", "Record a kill globally\n`!kill prot`\n⚠️ Affects ALL servers!", False),
                ("!timer <boss>", "View remaining time + progress bar", False),
                ("!set <boss> <time>", "Set timer (flexible)\n`!set prot 2d 5h 30m`", False),
                ("!next", "Show upcoming spawns", True),
                ("!up", "Show currently open bosses", True),
                ("🔒 !clear <boss>", "Delete one timer (affects all)", True),
                ("🔒 !reset", "Delete ALL timers (affects all)", True)
            ],
            "footer": "⚠️ Kills/timers are SHARED across all servers"
        },
        "lists": {
            "title": "📋 Boss Lists",
            "color": 0x9b59b6,
            "desc": "View categories and spawn information",
            "fields": [
                ("Category Commands", "`!warden` `!meteoric` `!frozen`\n`!dl` `!edl` `!midr` `!raids`", False),
                ("!bosses", "Open interactive dropdown boss menu", True),
                ("!all", "Show all available categories", True),
                ("!list <category>", "Show detailed spawn data for a category", True),
                ("!shortcuts", "View all boss name shortcuts", True)
            ],
            "footer": "Use !list warden to see spawn and window times"
        },
        "config": {
            "title": "⚙️ Configuration",
            "color": 0xe67e22,
            "desc": "Server settings (Admin only) - per-server",
            "fields": [
                ("🔒 !setchannel", "Add THIS channel to notifications (run in multiple channels)", False),
                ("🔒 !removechannel", "Remove THIS or #channel from notifications", False),
                ("!channels", "List active notification channels", True),
                ("🔒 !setrole <cat> @role", "`!setrole dl @DL`", False),
                ("🔒 !unsetrole <cat>", "Remove manual role override", False),
                ("!roles", "Show which role pings for each category", True),
                ("🔒 !editboss <boss> <time>", "Change base spawn duration", False),
                ("!backup", "Download boss data as zip", True)
            ],
            "footer": "Channels/roles are per-server. Timers are SHARED globally."
        },
        "admin": {
            "title": "🔐 Admin & Permissions",
            "color": 0xe74c3c,
            "desc": "Manage access and bot data",
            "fields": [
                ("Permission Levels", "👑 Owner (`evanora0`)\n🛡️ Roles: dev, moderator, mod, admin\n✅ Permitted users", False),
                ("🔒 !permit @user", "Grant critical command access", True),
                ("🔒 !unpermit @user", "Revoke access", True),
                ("!perms", "List all permitted users", True),
                ("🔒 !reload", "Reload boss data from data.json", True),
                ("🔒 !logs", "View recent bot actions (persisted in /data/logs.json)", True)
            ],
            "footer": "Critical commands: !set, !clear, !reset, !editboss, !reload, !setchannel, !setrole"
        }
    }

    page_key = "main"
    if page:
        page = page.lower()
        if page in ["timer", "timers", "time"]:
            page_key = "timers"
        elif page in ["list", "lists", "bosses"]:
            page_key = "lists"
        elif page in ["config", "setting", "settings", "setup"]:
            page_key = "config"
        elif page in ["admin", "perms", "permission", "permissions"]:
            page_key = "admin"

    data = pages[page_key]
    embed = discord.Embed(title=data["title"], description=data.get("desc", ""), color=data["color"])

    for name, value, inline in data.get("fields", []):
        embed.add_field(name=name, value=value, inline=inline)

    embed.set_footer(text=data.get("footer", ""))
    await ctx.send(embed=embed)

@bot.command()
async def status(ctx):
    timer_count = len(TIMERS_CACHE)
    channel_count = len(CHANNELS_CACHE.get(str(ctx.guild.id), []))
    claim_count = len(CLAIMS_CACHE.get(str(ctx.guild.id), {}))

    embed = discord.Embed(title="📊 Bot Status [Global Timers]", color=0x1abc9c)
    embed.add_field(name="Ping", value=f"{round(bot.latency*1000)}ms", inline=True)
    embed.add_field(name="Bosses", value=str(len(BOSS_NAME_LOOKUP)), inline=True)
    embed.add_field(name="Active Timers", value=str(timer_count), inline=True)
    embed.add_field(name="Alert Channels", value=str(channel_count), inline=True)
    embed.add_field(name="Active Claims", value=str(claim_count), inline=True)
    embed.add_field(name="🔄 Timers", value="**SHARED** across all servers", inline=False)

    access = "👑 Owner" if is_owner(ctx.author) else (
        "🛡️ Mod" if has_allowed_role(ctx.author) else (
            "✅ Permitted" if is_permitted_user(str(ctx.guild.id), str(ctx.author.id)) else "👤 User"
        )
    )
    embed.add_field(name="Your Access", value=access, inline=False)

    await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def reload(ctx):
    load_spawn_data()
    if check_spawns.is_running():
        check_spawns.restart()
    log_event(f"Reloaded by {ctx.author.name}")
    await ctx.send("✅ Boss data reloaded!")

@bot.command()
async def kill(ctx, *, query: str):
    boss = find_boss(query)
    if not boss:
        return await ctx.send(f"❌ Boss not found: `{query}`")

    key = boss["name"].lower()
    now = discord.utils.utcnow()

    last_kill = db_get_timer(key)
    if last_kill is not None:
        if last_kill.tzinfo is None:
            last_kill = last_kill.replace(tzinfo=now.tzinfo)

        time_since = now - last_kill
        if time_since < KILL_COOLDOWN:
            remaining = KILL_COOLDOWN - time_since
            return await ctx.send(
                f"⚠️ **{boss['name']}** was already killed **{format_time(time_since)}** ago.\n"
                f"Please wait `{format_time(remaining)}` before recording again."
            )

    # Update SHARED timer
    db_upsert_timer(key, now)
    db_remove_claim(str(ctx.guild.id), key)

    # Clear notifications for ALL servers
    for gid in CHANNELS_CACHE:
        db_delete_notified_prefix(f"{gid}_{key}_")

    log_event(f"Kill: {boss['name']} by {ctx.author.name} (GLOBAL)")
    await ctx.send(f"✅ Kill recorded **GLOBALLY**: **{boss['name']}** at <t:{int(now.timestamp())}:t>\n"
                   f"*This timer is now updated for ALL servers!*")

@bot.command(name="set", aliases=["settime", "sett"])
@critical_command()
@commands.cooldown(1, 5, commands.BucketType.guild)
async def set_timer(ctx, *, args: str):
    parts = args.split(" ", 1)
    if len(parts) < 2:
        return await ctx.send("❌ Format: `!set <boss> <time>`\nExample: `!set prot 2d 5h 30m`")

    boss_query, time_str = parts
    boss = find_boss(boss_query)
    if not boss:
        return await ctx.send(f"❌ Boss not found: `{boss_query}`")

    desired = parse_duration(time_str)
    if desired.total_seconds() == 0:
        return await ctx.send("❌ Invalid time. Use: `2d 5h 30m`, `12h`, `30m`")

    now = discord.utils.utcnow()
    spawn_d = boss.get("_spawn_td") or parse_duration(boss["spawn"])
    fake_kill = (now + desired) - spawn_d

    key = boss["name"].lower()

    # Update SHARED timer
    db_upsert_timer(key, fake_kill)

    # Clear notifications for ALL servers
    for gid in CHANNELS_CACHE:
        db_delete_notified_prefix(f"{gid}_{key}_")

    log_event(f"Set: {boss['name']} to {format_time(desired)} by {ctx.author.name} (GLOBAL)")
    await ctx.send(f"✅ **{boss['name']}** set to **{format_time(desired)}** (GLOBAL)")

@bot.command()
async def timer(ctx, *, query: str):
    boss = find_boss(query)
    if not boss:
        return await ctx.send("❌ Boss not found.")

    guild_id = str(ctx.guild.id)
    key = boss["name"].lower()

    last_kill = db_get_timer(key)
    if last_kill is None:
        return await ctx.send(f"❌ No timer for **{boss['name']}**. Use `!kill {key}` first.")

    now = discord.utils.utcnow()
    if last_kill.tzinfo is None:
        last_kill = last_kill.replace(tzinfo=now.tzinfo)

    progress, remaining, next_spawn = get_spawn_progress(boss, last_kill, now)
    embed = discord.Embed(color=0x3498db)

    if remaining.total_seconds() > 0:
        bar = make_progress_bar(progress)
        embed.title = f"⏳ {boss['name']}"
        embed.description = f"**{format_time(remaining)}** until spawn\n{bar}\nSpawns <t:{int(next_spawn.timestamp())}:R>"
    else:
        window_prog, window_left, window_end = get_window_progress(boss, next_spawn, now)
        bar = make_progress_bar(window_prog)
        embed.title = f"🟢 {boss['name']} is OPEN!"
        embed.color = 0x00ff00
        embed.description = f"**{format_time(window_left)}** left in window\n{bar}\nCloses <t:{int(window_end.timestamp())}:R>"

    # Add claim info
    claim = db_get_claim(guild_id, key)
    if claim:
        user_id, expiry = claim
        user = ctx.guild.get_member(int(user_id))
        if user:
            embed.add_field(
                name="🛡️ Claimed by",
                value=f"{user.mention} (expires <t:{int(expiry.timestamp())}:R>)",
                inline=False
            )

    embed.set_footer(text="Timers are SHARED across all servers")
    await ctx.send(embed=embed)

@bot.command()
async def next(ctx):
    all_timers = db_get_all_timers()
    if not all_timers:
        return await ctx.send("❌ No timers set.")

    now = discord.utils.utcnow()
    upcoming = []

    for boss_key, last_kill in all_timers.items():
        boss = BOSS_NAME_LOOKUP.get(boss_key)
        if not boss:
            continue

        if last_kill.tzinfo is None:
            last_kill = last_kill.replace(tzinfo=now.tzinfo)

        spawn_d = boss.get("_spawn_td") or parse_duration(boss["spawn"])
        remaining = (last_kill + spawn_d) - now

        if remaining.total_seconds() > 0:
            upcoming.append((remaining, boss))

    if not upcoming:
        return await ctx.send("🟢 All bosses are UP or passed!")

    upcoming.sort(key=lambda x: x[0])
    embed = discord.Embed(title="⏭️ Next Bosses", color=0xe67e22)
    lines = []

    for i, (rem, boss) in enumerate(upcoming[:5]):
        spawn_dur = boss.get("_spawn_td") or parse_duration(boss["spawn"])
        progress = max(0.0, min(100.0, ((spawn_dur - rem).total_seconds() / spawn_dur.total_seconds()) * 100)) if spawn_dur.total_seconds() > 0 else 100.0
        bar = make_progress_bar(progress, length=8)
        medal = ["🥇", "🥈", "🥉"][i] if i < 3 else "▫️"
        lines.append(f"{medal} **{boss['name']}** — {format_time(rem)} {bar}")

    embed.description = "\n".join(lines)
    await ctx.send(embed=embed)

@bot.command()
async def up(ctx):
    now = discord.utils.utcnow()
    open_bosses = []

    for boss_key, last_kill in db_get_all_timers().items():
        boss = BOSS_NAME_LOOKUP.get(boss_key)
        if not boss:
            continue

        if last_kill.tzinfo is None:
            last_kill = last_kill.replace(tzinfo=now.tzinfo)

        spawn_d = boss.get("_spawn_td") or parse_duration(boss["spawn"])
        window_d = boss.get("_window_td") or parse_duration(boss["window"])
        next_spawn = last_kill + spawn_d
        window_end = next_spawn + window_d

        if next_spawn <= now <= window_end:
            open_bosses.append(boss["name"])

    if not open_bosses:
        await ctx.send("❌ No bosses currently open.")
    else:
        embed = discord.Embed(title="🟢 Currently Open", description="\n".join(f"• {b}" for b in open_bosses), color=0x00ff00)
        await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def clear(ctx, *, query: str):
    boss = find_boss(query)
    if not boss:
        return await ctx.send(f"❌ Boss not found: `{query}`")

    async def do_clear():
        key = boss["name"].lower()

        if db_get_timer(key) is not None:
            db_delete_timer(key)
            # Clear notifications for ALL servers
            for gid in CHANNELS_CACHE:
                db_delete_notified_prefix(f"{gid}_{key}_")
            log_event(f"Clear: {boss['name']} by {ctx.author.name} (GLOBAL)")
            return f"🗑️ Deleted **{boss['name']}** (GLOBAL)"
        return f"❌ No timer for **{boss['name']}**"

    view = ConfirmView(ctx, do_clear)
    view.message = await ctx.send(f"Delete timer for **{boss['name']}**? (Affects ALL servers)", view=view)
    await view.wait()

    if view.value is True:
        result = await do_clear()
        await view.message.edit(content=result, view=None)
    elif view.value is False:
        await view.message.edit(content="❌ Cancelled.", view=None)
    else:
        await view.message.edit(content="⏱️ Timed out.", view=None)

@bot.command()
@critical_command()
async def reset(ctx):
    async def do_reset():
        count = len(TIMERS_CACHE)
        db_delete_all_timers()
        # Clear ALL notifications for ALL servers
        for gid in CHANNELS_CACHE:
            for bkey in BOSS_NAME_LOOKUP:
                db_delete_notified_prefix(f"{gid}_{bkey}_")
        if guild_id in CLAIMS_CACHE:
            del CLAIMS_CACHE[guild_id]
            _save_claims()
        if count > 0:
            log_event(f"Reset all by {ctx.author.name} ({count}) (GLOBAL)")
        return f"🗑️ Reset **{count}** timers (GLOBAL)"

    guild_id = str(ctx.guild.id)
    view = ConfirmView(ctx, do_reset)
    view.message = await ctx.send("⚠️ Delete **ALL** timers? (Affects ALL servers)", view=view)
    await view.wait()

    if view.value is True:
        result = await do_reset()
        await view.message.edit(content=result, view=None)
    elif view.value is False:
        await view.message.edit(content="❌ Cancelled.", view=None)
    else:
        await view.message.edit(content="⏱️ Timed out.", view=None)

@bot.command()
@critical_command()
async def editboss(ctx, *, args: str):
    global SPAWN_DATA
    parts = args.split(" ", 1)
    if len(parts) < 2:
        return await ctx.send("❌ Format: `!editboss <boss> <time>`")

    boss_query, time_str = parts
    new_dur = parse_duration(time_str)
    if new_dur.total_seconds() == 0:
        return await ctx.send("❌ Invalid duration")

    boss_found = find_boss(boss_query)
    if not boss_found:
        return await ctx.send(f"❌ Boss not found: `{boss_query}`")

    dur_str = f"{new_dur.days}d {new_dur.seconds//3600}h {(new_dur.seconds%3600)//60}m"

    for cat, bosses in SPAWN_DATA.items():
        for b in bosses:
            if b["name"].lower() == boss_found["name"].lower():
                b["spawn"] = dur_str
                b["_spawn_td"] = new_dur
                save_json(DATA_FILE, SPAWN_DATA)
                BOSS_LOOKUP[b["name"].lower()] = b
                for sc, full in BOSS_SHORTCUTS.items():
                    if full.lower() == b["name"].lower():
                        BOSS_LOOKUP[sc.lower()] = b
                log_event(f"Edit: {b['name']} spawn to {dur_str} by {ctx.author.name}")
                return await ctx.send(f"✅ **{b['name']}** spawn → `{dur_str}`")

    await ctx.send("❌ Not found in data")

@bot.command(name="claim")
async def claim_boss(ctx, *, query: str):
    boss = find_boss(query)
    if not boss:
        return await ctx.send(f"❌ Boss not found: `{query}`")

    guild_id = str(ctx.guild.id)
    key = boss["name"].lower()

    # Check if boss is open
    last_kill = db_get_timer(key)
    if last_kill is None:
        return await ctx.send(f"❌ No timer for **{boss['name']}**. Use `!kill {key}` first.")

    now = discord.utils.utcnow()
    if last_kill.tzinfo is None:
        last_kill = last_kill.replace(tzinfo=now.tzinfo)

    spawn_d = boss.get("_spawn_td") or parse_duration(boss["spawn"])
    window_d = boss.get("_window_td") or parse_duration(boss["window"])
    next_spawn = last_kill + spawn_d
    window_end = next_spawn + window_d

    if now < next_spawn:
        return await ctx.send(f"❌ **{boss['name']}** is not open yet. Spawns <t:{int(next_spawn.timestamp())}:R>")
    if now > window_end:
        return await ctx.send(f"❌ **{boss['name']}** window has passed. Closed <t:{int(window_end.timestamp())}:R>")

    # Check existing claim
    claim = db_get_claim(guild_id, key)
    if claim:
        user_id, _ = claim
        if user_id == str(ctx.author.id):
            db_remove_claim(guild_id, key)
            await ctx.send(f"🗑️ You have unclaimed **{boss['name']}**.")
        else:
            user = ctx.guild.get_member(int(user_id))
            await ctx.send(
                f"⚠️ **{boss['name']}** is already claimed by {user.mention if user else f'<@{user_id}>'}."
            )
    else:
        db_set_claim(guild_id, key, str(ctx.author.id))
        expiry = discord.utils.utcnow() + CLAIM_DURATION
        await ctx.send(
            f"🛡️ You have claimed **{boss['name']}**! (expires <t:{int(expiry.timestamp())}:R>)"
        )

@bot.command(name="bosses", aliases=["menu", "bossmenu", "categories"])
async def bosses_menu(ctx):
    embed = discord.Embed(
        title="📋 Boss Menu [Global Timers]",
        description="Choose a category from the dropdown below.\n\n"
                   "This menu shows boss level, spawn/window time, live status, and progress bars.\n"
                   "⚡ Timers are SHARED across all servers!",
        color=0x5865F2
    )
    embed.set_footer(text="You can still use !dl, !edl, !warden, !frozen, !raids, etc.")

    await ctx.send(embed=embed, view=BossCategoryView())

@bot.command(name="list")
async def list_cat(ctx, *, cat: str = None):
    if not cat:
        embed = discord.Embed(title="Categories", color=0x9b59b6)
        for cmd, info in CATEGORY_COMMANDS.items():
            embed.add_field(name=f"!{cmd}", value=info["category"], inline=True)
        return await ctx.send(embed=embed)

    cat_name = None
    for cmd, info in CATEGORY_COMMANDS.items():
        if cat.lower() in [cmd, info["category"].lower()] or cat.lower() in info["aliases"]:
            cat_name = info["category"]
            break

    if not cat_name or cat_name not in SPAWN_DATA:
        return await ctx.send("❌ Category not found")

    lines = [
        f"**{b['name']}** (Lv.{b.get('level', '?')})\n"
        f"`Spawn: {format_time(b.get('_spawn_td') or parse_duration(b.get('spawn', '0')))} | "
        f"Window: {format_time(b.get('_window_td') or parse_duration(b.get('window', '0')))}`"
        for b in SPAWN_DATA[cat_name]
    ]

    for chunk in split_embed_lines(lines):
        await ctx.send(embed=discord.Embed(title=f"📋 {cat_name}", description=chunk, color=0x3498db))

@bot.command(name="shortcuts")
async def shortcuts(ctx):
    grouped = defaultdict(list)
    for sc, full in BOSS_SHORTCUTS.items():
        grouped[full].append(f"`{sc}`")

    lines = [f"**{name}**: {', '.join(shorts)}" for name, shorts in grouped.items()]

    for chunk in split_embed_lines(lines):
        await ctx.send(embed=discord.Embed(title="⚡ Shortcuts", description=chunk, color=0xe67e22))

for cmd_name, info in CATEGORY_COMMANDS.items():
    @bot.command(name=cmd_name, aliases=info["aliases"])
    async def cmd(ctx, cat_name=info["category"]):
        embeds = await build_category_embeds(ctx.guild, cat_name)
        for embed in embeds:
            await ctx.send(embed=embed)

@bot.command(name='all')
async def all_cmd(ctx):
    embed = discord.Embed(title="📚 Categories", color=0x9b59b6)
    for cmd, info in CATEGORY_COMMANDS.items():
        embed.add_field(name=f"!{cmd}", value=info["category"], inline=True)
    await ctx.send(embed=embed)

@bot.command(name="setchannel", aliases=["addchannel"])
@critical_command()
async def setchannel(ctx):
    added = db_add_channel(str(ctx.guild.id), str(ctx.channel.id))
    log_event(f"Channel added {ctx.channel.id} by {ctx.author.name}")
    total = len(db_get_channels(str(ctx.guild.id)))

    if added:
        await ctx.send(f"✅ Added {ctx.channel.mention} to notifications. **{total}** active channel(s).")
    else:
        await ctx.send(f"ℹ️ {ctx.channel.mention} already in list. **{total}** active channel(s).")

@bot.command(name="removechannel", aliases=["unsetchannel", "delchannel"])
@critical_command()
async def removechannel_cmd(ctx, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    if db_remove_channel(str(ctx.guild.id), str(target.id)):
        log_event(f"Channel removed {target.id} by {ctx.author.name}")
        await ctx.send(f"🗑️ Removed {target.mention} from notifications.")
    else:
        await ctx.send(f"⚠️ {target.mention} wasn't in notification list. Use `!channels` to see list.")

@bot.command(name="channels")
async def list_channels_cmd(ctx):
    chs = db_get_channels(str(ctx.guild.id))
    if not chs:
        return await ctx.send("❌ No notification channels. Use `!setchannel` in the channels you want alerts.")

    mentions = []
    for cid in chs:
        c = bot.get_channel(int(cid))
        mentions.append(c.mention if c else f"`{cid}` (deleted)")

    embed = discord.Embed(title="📢 Notification Channels", description="\n".join(mentions), color=0x5865F2)
    embed.set_footer(text=f"{len(mentions)} channel(s) active. Timers are SHARED globally.")
    await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def logs(ctx):
    if not logs_cache:
        try:
            logs_cache.extend(db_get_recent_logs(200))
        except Exception:
            pass

    if not logs_cache:
        return await ctx.send("📜 No logs recorded yet.")

    embed = discord.Embed(title="📜 Bot Activity Log", description="\n".join(logs_cache[-20:]), color=0x7289da)
    embed.set_footer(text=f"Total entries: {len(logs_cache)} | Stored in /data/logs.json")
    await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def backup(ctx):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        if os.path.exists(DATA_FILE):
            zf.write(DATA_FILE)
    buf.seek(0)
    await ctx.send("📦 Backup (boss data only — all timer/channel/permission data is in /data/):",
                   file=discord.File(buf, "backup.zip"))

@bot.event
async def on_ready():
    print(f'✅ Online: {bot.user}')
    load_spawn_data()
    load_caches()
    if not check_spawns.is_running():
        check_spawns.start()
    if not cleanup_loop.is_running():
        cleanup_loop.start()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, (commands.CommandNotFound, commands.CheckFailure)):
        return
    if isinstance(error, commands.CommandOnCooldown):
        return await ctx.send(f"⏳ Wait {error.retry_after:.1f}s")
    print(f"Error: {error}")

async def shutdown():
    await bot.close()

if sys.platform != "win32":
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_event_loop().add_signal_handler(sig, lambda: asyncio.create_task(shutdown()))
    except Exception:
        pass

token = os.getenv("TOKEN")
if not token:
    raise RuntimeError("TOKEN env variable not set")

bot.run(token)