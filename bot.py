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

# --- Persistent storage directory (volume mount) ---
DATA_DIR = '/data'
os.makedirs(DATA_DIR, exist_ok=True)

TIMERS_FILE      = os.path.join(DATA_DIR, 'timers.json')
CHANNELS_FILE    = os.path.join(DATA_DIR, 'channels.json')
NOTIFIED_FILE    = os.path.join(DATA_DIR, 'notified.json')
PERMISSIONS_FILE = os.path.join(DATA_DIR, 'permissions.json')
LOGS_FILE        = os.path.join(DATA_DIR, 'logs.json')
ROLES_FILE       = os.path.join(DATA_DIR, 'roles.json')

# --- Permission Configuration ---
OWNER_USERNAME = "evanora0"
ALLOWED_ROLES = {"dev", "moderator", "mod", "admin"}

# --- Anti-Spam Config ---
KILL_COOLDOWN = timedelta(minutes=5)  # Reject duplicate kills within 5 minutes

# --- In-Memory Cache (boss static data only) ---
SPAWN_DATA: Optional[Dict] = None
BOSS_LOOKUP: Dict[str, dict] = {}
BOSS_NAME_LOOKUP: Dict[str, dict] = {}
CATEGORY_LOOKUP: Dict[str, str] = {}

# Last 200 log entries kept in memory for fast display
logs_cache: List[str] = []

# --- Boss Shortcuts ---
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

# --- Role Notification Mapping ---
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
#   JSON STORAGE HELPERS
# ===========================

_json_lock = asyncio.Lock()

def _read_json(path: str, default=None):
    if default is None:
        default = {}
    if not os.path.exists(path):
        return default
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            return json.loads(content) if content else default
    except Exception:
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

# --- Timers ---

def db_get_timer(guild_id: str, boss_key: str) -> Optional[datetime]:
    data = _read_json(TIMERS_FILE)
    raw = data.get(guild_id, {}).get(boss_key)
    if raw is None:
        return None
    return datetime.fromisoformat(raw)

def db_get_guild_timers(guild_id: str) -> Dict[str, datetime]:
    data = _read_json(TIMERS_FILE)
    guild = data.get(guild_id, {})
    return {k: datetime.fromisoformat(v) for k, v in guild.items()}

def db_get_all_timers() -> Dict[str, Dict[str, datetime]]:
    data = _read_json(TIMERS_FILE)
    result: Dict[str, Dict[str, datetime]] = {}
    for guild_id, bosses in data.items():
        result[guild_id] = {k: datetime.fromisoformat(v) for k, v in bosses.items()}
    return result

def db_upsert_timer(guild_id: str, boss_key: str, last_kill: datetime):
    data = _read_json(TIMERS_FILE)
    if guild_id not in data:
        data[guild_id] = {}
    data[guild_id][boss_key] = last_kill.isoformat()
    _write_json(TIMERS_FILE, data)

def db_delete_timer(guild_id: str, boss_key: str):
    data = _read_json(TIMERS_FILE)
    if guild_id in data:
        data[guild_id].pop(boss_key, None)
        if not data[guild_id]:
            del data[guild_id]
    _write_json(TIMERS_FILE, data)

def db_delete_guild_timers(guild_id: str):
    data = _read_json(TIMERS_FILE)
    data.pop(guild_id, None)
    _write_json(TIMERS_FILE, data)

# --- Channels ---

def db_get_channel(guild_id: str) -> Optional[str]:
    data = _read_json(CHANNELS_FILE)
    return data.get(guild_id)

def db_get_all_channels() -> Dict[str, str]:
    return _read_json(CHANNELS_FILE)

def db_upsert_channel(guild_id: str, channel_id: str):
    data = _read_json(CHANNELS_FILE)
    data[guild_id] = channel_id
    _write_json(CHANNELS_FILE, data)

# --- Notified ---

def db_is_notified(key: str) -> bool:
    data = _read_json(NOTIFIED_FILE)
    return key in data

def db_set_notified(key: str):
    data = _read_json(NOTIFIED_FILE)
    data[key] = True
    _write_json(NOTIFIED_FILE, data)

def db_delete_notified(key: str):
    data = _read_json(NOTIFIED_FILE)
    data.pop(key, None)
    _write_json(NOTIFIED_FILE, data)

def db_delete_notified_prefix(prefix: str):
    data = _read_json(NOTIFIED_FILE)
    keys_to_delete = [k for k in data if k.startswith(prefix)]
    for k in keys_to_delete:
        del data[k]
    _write_json(NOTIFIED_FILE, data)

# --- Permissions ---

def db_is_permitted(guild_id: str, user_id: str) -> bool:
    data = _read_json(PERMISSIONS_FILE)
    return user_id in data.get(guild_id, [])

def db_get_permitted_users(guild_id: str) -> List[str]:
    data = _read_json(PERMISSIONS_FILE)
    return data.get(guild_id, [])

def db_add_permission(guild_id: str, user_id: str):
    data = _read_json(PERMISSIONS_FILE)
    if guild_id not in data:
        data[guild_id] = []
    if user_id not in data[guild_id]:
        data[guild_id].append(user_id)
    _write_json(PERMISSIONS_FILE, data)

def db_remove_permission(guild_id: str, user_id: str) -> bool:
    data = _read_json(PERMISSIONS_FILE)
    guild_perms = data.get(guild_id, [])
    if user_id not in guild_perms:
        return False
    guild_perms.remove(user_id)
    data[guild_id] = guild_perms
    _write_json(PERMISSIONS_FILE, data)
    return True

# --- Logs ---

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

# --- Role Notification Mapping ---

def db_get_roles(guild_id: str) -> Dict[str, str]:
    data = _read_json(ROLES_FILE)
    return data.get(guild_id, {})

def db_set_role(guild_id: str, category_key: str, role_id: str):
    data = _read_json(ROLES_FILE)
    if guild_id not in data:
        data[guild_id] = {}
    data[guild_id][category_key] = role_id
    _write_json(ROLES_FILE, data)

def db_remove_role(guild_id: str, category_key: str) -> bool:
    data = _read_json(ROLES_FILE)
    if guild_id in data and category_key in data[guild_id]:
        del data[guild_id][category_key]
        if not data[guild_id]:
            del data[guild_id]
        _write_json(ROLES_FILE, data)
        return True
    return False

# ===========================
#       LOGGING (JSON)
# ===========================

def log_event(msg: str):
    """Persist event to logs.json and keep last 200 in memory."""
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
    if not hasattr(member, 'roles'): return False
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
        if can_use_critical(ctx): return True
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
    if default is None: default = {}
    if not os.path.exists(filename): return default
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            return json.loads(content) if content else default
    except Exception:
        return default

def save_json(filename: str, data) -> bool:
    """Used only for data.json (static boss data)."""
    try:
        tmp = filename + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, separators=(',', ': '))
        os.replace(tmp, filename)
        return True
    except Exception as e:
        print(f"❌ Save error: {e}")
        return False

def load_spawn_data():
    """Load static boss data from data.json and rebuild lookup tables."""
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
    if not query: return None
    q = query.strip().lower()
    if q in BOSS_LOOKUP: return BOSS_LOOKUP[q]
    for name, boss in BOSS_NAME_LOOKUP.items():
        if q in name: return boss
    return None

def parse_duration(s: str) -> timedelta:
    if not s: return timedelta(0)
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
        if match: total += int(match.group(1)) * multiplier
    return timedelta(seconds=total)

def format_time(td: timedelta) -> str:
    secs = max(0, int(td.total_seconds()))
    if secs == 0: return "0s"
    d, r = divmod(secs, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    parts = []
    if d: parts.append(f"{d}d")
    if h: parts.append(f"{h}h")
    if m: parts.append(f"{m}m")
    if s and not d: parts.append(f"{s}s")
    return " ".join(parts) if parts else "0s"

# ===========================
#   PROGRESS BAR SYSTEM
# ===========================

def make_progress_bar(percent: float, length: int = 12) -> str:
    percent = max(0.0, min(100.0, percent))
    filled = int((percent / 100) * length)
    empty = length - filled
    
    if percent < 25:   fill_char = "🔴"
    elif percent < 50: fill_char = "🟠"
    elif percent < 75: fill_char = "🟡"
    else:              fill_char = "🟢"
    
    return f"{fill_char * filled}{'⚫' * empty} `{percent:.0f}%`"

def get_spawn_progress(boss: dict, last_kill: datetime, now: datetime) -> Tuple[float, timedelta, datetime]:
    spawn_duration = parse_duration(boss["spawn"])
    next_spawn = last_kill + spawn_duration
    remaining = next_spawn - now
    
    if spawn_duration.total_seconds() <= 0:
        return 100.0, timedelta(0), next_spawn
    
    elapsed = (now - last_kill).total_seconds()
    total = spawn_duration.total_seconds()
    progress = max(0.0, min(100.0, (elapsed / total) * 100))
    
    return progress, remaining, next_spawn

def get_window_progress(boss: dict, next_spawn: datetime, now: datetime) -> Tuple[float, timedelta, datetime]:
    window_duration = parse_duration(boss["window"])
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
    if current: chunks.append("\n".join(current))
    return chunks

# ===========================
#   MODERN UI / EMBED HELPERS
# ===========================

async def build_category_embeds(guild: discord.Guild, cat_name: str) -> List[discord.Embed]:
    """Build detailed category embeds used by !dl, !warden, dropdown menu, etc."""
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

    try:
        guild_timers = await asyncio.get_event_loop().run_in_executor(
            None, db_get_guild_timers, guild_id
        )
    except Exception:
        guild_timers = {}

    lines = []

    for boss in SPAWN_DATA[cat_name]:
        key = boss["name"].lower()
        level = boss.get("level", "?")

        spawn_dur = format_time(parse_duration(boss.get("spawn", "0")))
        window_dur = format_time(parse_duration(boss.get("window", "0")))

        last_kill = guild_timers.get(key)

        if last_kill is not None:
            if last_kill.tzinfo is None:
                last_kill = last_kill.replace(tzinfo=now.tzinfo)

            try:
                status = get_status(boss, last_kill, now, is_raid)

                spawn_d = parse_duration(boss["spawn"])
                window_d = parse_duration(boss["window"])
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
            f"{status}\n"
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
    """Build a boss timer embed for interaction buttons."""
    boss = BOSS_NAME_LOOKUP.get(boss_key)

    if not boss:
        return discord.Embed(
            title="❌ Boss not found",
            description="This boss no longer exists in data.json.",
            color=0xe74c3c
        )

    try:
        last_kill = await asyncio.get_event_loop().run_in_executor(
            None, db_get_timer, guild_id, boss_key
        )
    except Exception as e:
        return discord.Embed(
            title="❌ Database Error",
            description=str(e),
            color=0xe74c3c
        )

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

        guild_id = str(interaction.guild.id)
        now = discord.utils.utcnow()

        try:
            last_kill = await asyncio.get_event_loop().run_in_executor(
                None, db_get_timer, guild_id, self.boss_key
            )
        except Exception as e:
            return await interaction.response.send_message(f"❌ Database error: {e}", ephemeral=True)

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

        try:
            await asyncio.get_event_loop().run_in_executor(
                None, db_upsert_timer, guild_id, self.boss_key, now
            )
            await asyncio.get_event_loop().run_in_executor(
                None, db_delete_notified_prefix, f"{guild_id}_{self.boss_key}_"
            )
        except Exception as e:
            return await interaction.response.send_message(f"❌ Database error: {e}", ephemeral=True)

        log_event(f"Button Kill: {boss['name']} by {interaction.user.name}")

        for child in self.children:
            child.disabled = True

        if interaction.message.embeds:
            embed = interaction.message.embeds[0]
            embed.color = 0x2ecc71
            embed.add_field(
                name="✅ Kill Recorded",
                value=f"Recorded by {interaction.user.mention} at <t:{int(now.timestamp())}:t>",
                inline=False
            )
        else:
            embed = discord.Embed(
                title="✅ Kill Recorded",
                description=f"**{boss['name']}** recorded by {interaction.user.mention}",
                color=0x2ecc71,
                timestamp=now
            )

        await interaction.response.edit_message(embed=embed, view=self)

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

# ===========================
#   ROLE NOTIFICATION HELPERS
# ===========================

def resolve_role_for_category(guild: discord.Guild, category: str) -> Optional[discord.Role]:
    info = ROLE_CATEGORIES.get(category)
    if not info or not guild:
        return None

    guild_id = str(guild.id)
    try:
        roles_data = db_get_roles(guild_id)
    except Exception:
        roles_data = {}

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

def get_role_mention_content(guild: discord.Guild, boss_key: str) -> str:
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
    if not SPAWN_DATA: return
    now = discord.utils.utcnow()
    try:
        all_channels = await asyncio.get_event_loop().run_in_executor(None, db_get_all_channels)
        all_timers   = await asyncio.get_event_loop().run_in_executor(None, db_get_all_timers)
    except Exception as e:
        print(f"⚠️ check_spawns DB error: {e}")
        return

    active_guilds = set(all_timers.keys()) & set(all_channels.keys())

    for guild_id in active_guilds:
        channel = bot.get_channel(int(all_channels[guild_id]))
        if not channel: continue
        guild = channel.guild

        for boss_key, last_kill in list(all_timers[guild_id].items()):
            boss = BOSS_NAME_LOOKUP.get(boss_key)
            if not boss: continue

            if last_kill.tzinfo is None:
                last_kill = last_kill.replace(tzinfo=discord.utils.utcnow().tzinfo)

            spawn_d   = parse_duration(boss["spawn"])
            window_d  = parse_duration(boss["window"])
            next_spawn = last_kill + spawn_d
            window_end = next_spawn + window_d
            double_end = next_spawn + (window_d * 2)

            base_key = f"{guild_id}_{boss_key}"
            key_soon = f"{base_key}_soon"
            key_open = f"{base_key}_open"

            try:
                if next_spawn - timedelta(minutes=5) <= now < next_spawn:
                    already = await asyncio.get_event_loop().run_in_executor(None, db_is_notified, key_soon)
                    if not already:
                        role_mention = get_role_mention_content(guild, boss_key)
                        level = boss.get('level', '?')
                        embed = discord.Embed(
                            title="⚠️ Spawning Soon!",
                            description=f"**{boss['name']}** (Lv.{level}) spawns in **< 5 minutes!**",
                            color=0xffa500, timestamp=now
                        )
                        await channel.send(
                            content=role_mention if role_mention else "",
                            embed=embed,
                            view=SpawnSoonView(boss_key)
                        )
                        await asyncio.get_event_loop().run_in_executor(None, db_set_notified, key_soon)
                elif next_spawn <= now <= window_end:
                    already = await asyncio.get_event_loop().run_in_executor(None, db_is_notified, key_open)
                    if not already:
                        role_mention = get_role_mention_content(guild, boss_key)
                        level = boss.get('level', '?')
                        embed = discord.Embed(
                            title="🟢 BOSS IS OPEN!",
                            description=f"**{boss['name']}** (Lv.{level}) is open now\nCloses <t:{int(window_end.timestamp())}:R>",
                            color=0x00ff00, timestamp=now
                        )
                        await channel.send(
                            content=role_mention if role_mention else "",
                            embed=embed,
                            view=BossOpenView(boss_key)
                        )
                        await asyncio.get_event_loop().run_in_executor(None, db_set_notified, key_open)
                elif now > double_end:
                    await asyncio.get_event_loop().run_in_executor(None, db_delete_notified, key_soon)
                    await asyncio.get_event_loop().run_in_executor(None, db_delete_notified, key_open)
            except discord.Forbidden:
                pass
            except Exception as e:
                print(f"⚠️ Notify error: {e}")

@tasks.loop(hours=6)
async def cleanup_loop():
    try:
        cutoff = discord.utils.utcnow() - timedelta(days=30)

        timers_data = _read_json(TIMERS_FILE)
        removed_timers = 0
        for guild_id in list(timers_data.keys()):
            for boss_key in list(timers_data[guild_id].keys()):
                raw = timers_data[guild_id][boss_key]
                try:
                    ts = datetime.fromisoformat(raw)
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=discord.utils.utcnow().tzinfo)
                    if ts < cutoff:
                        del timers_data[guild_id][boss_key]
                        removed_timers += 1
                except Exception:
                    pass
            if not timers_data[guild_id]:
                del timers_data[guild_id]
        if removed_timers:
            _write_json(TIMERS_FILE, timers_data)

        notified_data = _read_json(NOTIFIED_FILE)
        stale = [k for k in notified_data if not any(b in k for b in BOSS_NAME_LOOKUP)]
        for k in stale:
            del notified_data[k]
        if stale:
            _write_json(NOTIFIED_FILE, notified_data)

        if removed_timers or stale:
            print(f"🧹 Cleaned: {len(stale)} notifications, {removed_timers} old timers")
    except Exception as e:
        print(f"⚠️ cleanup_loop error: {e}")

@check_spawns.before_loop
@cleanup_loop.before_loop
async def before_tasks(): await bot.wait_until_ready()

# ===========================
#    PERMISSION COMMANDS
# ===========================

@bot.command(name="permit", aliases=["addperm", "trust"])
async def permit_user(ctx, user: discord.Member = None):
    if not (is_owner(ctx.author) or has_allowed_role(ctx.author)): return await ctx.send("🔒 Owner/Mod only.")
    if not user: return await ctx.send("Usage: `!permit @user`")
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, db_add_permission, str(ctx.guild.id), str(user.id)
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
    log_event(f"Permitted {user.name} by {ctx.author.name}")
    await ctx.send(f"✅ **{user.display_name}** can now use critical commands.")

@bot.command(name="unpermit", aliases=["removeperm", "revoke"])
async def unpermit_user(ctx, user: discord.Member = None):
    if not (is_owner(ctx.author) or has_allowed_role(ctx.author)): return await ctx.send("🔒 Owner/Mod only.")
    if not user: return await ctx.send("Usage: `!unpermit @user`")
    try:
        deleted = await asyncio.get_event_loop().run_in_executor(
            None, db_remove_permission, str(ctx.guild.id), str(user.id)
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
    if deleted:
        log_event(f"Revoked {user.name} by {ctx.author.name}")
        return await ctx.send(f"🗑️ Removed permissions from **{user.display_name}**.")
    await ctx.send(f"⚠️ **{user.display_name}** wasn't permitted.")

@bot.command(name="perms")
async def list_perms(ctx):
    embed = discord.Embed(title="🔐 Permission List", color=0x9b59b6)
    embed.add_field(name="👑 Owner", value=f"`{OWNER_USERNAME}`", inline=False)
    embed.add_field(name="🛡️ Auto-Roles", value=", ".join(f"`{r}`" for r in ALLOWED_ROLES), inline=False)
    try:
        permitted = await asyncio.get_event_loop().run_in_executor(
            None, db_get_permitted_users, str(ctx.guild.id)
        )
    except Exception:
        permitted = []
    if permitted:
        users = [ctx.guild.get_member(int(uid)).mention if ctx.guild.get_member(int(uid)) else f"`{uid}`" for uid in permitted]
        embed.add_field(name=f"✅ Permitted ({len(permitted)})", value="\n".join(users), inline=False)
    else:
        embed.add_field(name="✅ Permitted", value="*None*", inline=False)
    await ctx.send(embed=embed)

# ===========================
#    ROLE NOTIFICATION COMMANDS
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

    try:
        await asyncio.get_event_loop().run_in_executor(
            None, db_set_role, str(ctx.guild.id), cat_key, str(role.id)
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")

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
    try:
        removed = await asyncio.get_event_loop().run_in_executor(
            None, db_remove_role, str(ctx.guild.id), cat_key
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
    if removed:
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
    """Test if role ping works for a category"""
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
    if is_owner(ctx.author): perm_level = "👑 Owner"
    elif has_allowed_role(ctx.author): perm_level = "🛡️ Mod/Dev"
    elif is_permitted_user(str(ctx.guild.id), str(ctx.author.id)): perm_level = "✅ Permitted"
    else: perm_level = "👤 User"

    pages = {
        "main": {
            "title": "📚 Boss Timer Bot",
            "color": 0x2ecc71,
            "desc": "Track boss spawns with accurate timers, notifications, and statistics!",
            "fields": [
                ("⏱️ Timers", "`!help timers` — Kill, view, and set timers", False),
                ("📋 Lists", "`!help lists` — View categories and spawn data", False),
                ("⚙️ Config", "`!help config` — Set channels, roles, and more", False),
                ("🔐 Admin", "`!help admin` — Permissions and management", False),
                ("Your Access", f"**{perm_level}**", False)
            ],
            "footer": "Progress: 0% (just killed) → 100% (ready to spawn)"
        },
        "timers": {
            "title": "⏱️ Timer Commands",
            "color": 0x3498db,
            "desc": "Core commands for tracking bosses",
            "fields": [
                ("!kill <boss>", "Record a kill right now\n`!kill prot`\n⚠️ 5-minute anti-spam protection active", False),
                ("!timer <boss>", "View remaining time + progress bar", False),
                ("!set <boss> <time>", "Set timer (flexible)\n`!set prot 2d 5h 30m`", False),
                ("!next", "Show upcoming spawns", True),
                ("!up", "Show currently open bosses", True),
                ("🔒 !clear <boss>", "Delete one timer", True),
                ("🔒 !reset", "Delete ALL timers (with confirmation)", True)
            ],
            "footer": "🔒 = Requires permission | Duplicate kills within 5min are rejected"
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
            "desc": "Server settings (Admin only)",
            "fields": [
                ("🔒 !setchannel", "Set current channel for notifications", False),
                ("🔒 !setrole <cat> @role", "Map DL/EDL/midraid/raids to a role\n`!setrole dl @DL`", False),
                ("🔒 !unsetrole <cat>", "Remove manual role override", False),
                ("!roles", "Show which role pings for each category", True),
                ("🔒 !editboss <boss> <time>", "Change base spawn duration", False),
                ("!backup", "Download boss data as zip", True)
            ],
            "footer": "If no override is set, the bot auto-detects roles named DL/EDL/MidRaid/Raids"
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
        if page in ["timer", "timers", "time"]: page_key = "timers"
        elif page in ["list", "lists", "bosses"]: page_key = "lists"
        elif page in ["config", "setting", "settings", "setup"]: page_key = "config"
        elif page in ["admin", "perms", "permission", "permissions"]: page_key = "admin"

    data = pages[page_key]
    embed = discord.Embed(title=data["title"], description=data.get("desc", ""), color=data["color"])
    for name, value, inline in data.get("fields", []):
        embed.add_field(name=name, value=value, inline=inline)
    embed.set_footer(text=data.get("footer", ""))
    await ctx.send(embed=embed)

@bot.command()
async def status(ctx):
    try:
        guild_timers = await asyncio.get_event_loop().run_in_executor(
            None, db_get_guild_timers, str(ctx.guild.id)
        )
        timer_count = len(guild_timers)
    except Exception:
        timer_count = 0
    embed = discord.Embed(title="📊 Bot Status", color=0x1abc9c)
    embed.add_field(name="Ping", value=f"{round(bot.latency*1000)}ms", inline=True)
    embed.add_field(name="Bosses", value=str(len(BOSS_NAME_LOOKUP)), inline=True)
    embed.add_field(name="Active Timers", value=str(timer_count), inline=True)
    embed.add_field(
        name="Your Access",
        value="👑 Owner" if is_owner(ctx.author) else (
            "🛡️ Mod" if has_allowed_role(ctx.author) else (
                "✅ Permitted" if is_permitted_user(str(ctx.guild.id), str(ctx.author.id)) else "👤 User"
            )
        ),
        inline=False
    )
    await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def reload(ctx):
    load_spawn_data()
    if check_spawns.is_running(): check_spawns.restart()
    log_event(f"Reloaded by {ctx.author.name}")
    await ctx.send("✅ Boss data reloaded!")

@bot.command()
async def kill(ctx, *, query: str):
    boss = find_boss(query)
    if not boss: return await ctx.send(f"❌ Boss not found: `{query}`")

    guild_id = str(ctx.guild.id)
    key = boss["name"].lower()
    now = discord.utils.utcnow()

    try:
        last_kill = await asyncio.get_event_loop().run_in_executor(
            None, db_get_timer, guild_id, key
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")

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

    try:
        await asyncio.get_event_loop().run_in_executor(
            None, db_upsert_timer, guild_id, key, now
        )
        await asyncio.get_event_loop().run_in_executor(
            None, db_delete_notified_prefix, f"{guild_id}_{key}_"
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")

    log_event(f"Kill: {boss['name']} by {ctx.author.name}")
    await ctx.send(f"✅ Kill recorded: **{boss['name']}** at <t:{int(now.timestamp())}:t>")

@bot.command(name="set", aliases=["settime", "sett"])
@critical_command()
@commands.cooldown(1, 5, commands.BucketType.guild)
async def set_timer(ctx, *, args: str):
    parts = args.split(" ", 1)
    if len(parts) < 2: return await ctx.send("❌ Format: `!set <boss> <time>`\nExample: `!set prot 2d 5h 30m`")
    boss_query, time_str = parts
    boss = find_boss(boss_query)
    if not boss: return await ctx.send(f"❌ Boss not found: `{boss_query}`")

    desired = parse_duration(time_str)
    if desired.total_seconds() == 0: return await ctx.send("❌ Invalid time. Use: `2d 5h 30m`, `12h`, `30m`")

    now = discord.utils.utcnow()
    spawn_d = parse_duration(boss["spawn"])
    fake_kill = (now + desired) - spawn_d

    guild_id = str(ctx.guild.id)
    key = boss["name"].lower()
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, db_upsert_timer, guild_id, key, fake_kill
        )
        await asyncio.get_event_loop().run_in_executor(
            None, db_delete_notified_prefix, f"{guild_id}_{key}_"
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")

    log_event(f"Set: {boss['name']} to {format_time(desired)} by {ctx.author.name}")
    await ctx.send(f"✅ **{boss['name']}** set to **{format_time(desired)}**")

@bot.command()
async def timer(ctx, *, query: str):
    boss = find_boss(query)
    if not boss: return await ctx.send("❌ Boss not found.")
    guild_id = str(ctx.guild.id)
    key = boss["name"].lower()
    try:
        last_kill = await asyncio.get_event_loop().run_in_executor(
            None, db_get_timer, guild_id, key
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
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
    await ctx.send(embed=embed)

@bot.command()
async def next(ctx):
    guild_id = str(ctx.guild.id)
    try:
        guild_timers = await asyncio.get_event_loop().run_in_executor(
            None, db_get_guild_timers, guild_id
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
    if not guild_timers: return await ctx.send("❌ No timers set.")
    now = discord.utils.utcnow()
    upcoming = []
    for boss_key, last_kill in guild_timers.items():
        boss = BOSS_NAME_LOOKUP.get(boss_key)
        if not boss: continue
        if last_kill.tzinfo is None:
            last_kill = last_kill.replace(tzinfo=now.tzinfo)
        remaining = (last_kill + parse_duration(boss["spawn"])) - now
        if remaining.total_seconds() > 0: upcoming.append((remaining, boss))
    if not upcoming: return await ctx.send("🟢 All bosses are UP or passed!")

    upcoming.sort(key=lambda x: x[0])
    embed = discord.Embed(title="⏭️ Next Bosses", color=0xe67e22)
    lines = []
    for i, (rem, boss) in enumerate(upcoming[:5]):
        spawn_dur = parse_duration(boss["spawn"])
        progress = max(0.0, min(100.0, ((spawn_dur - rem).total_seconds() / spawn_dur.total_seconds()) * 100)) if spawn_dur.total_seconds() > 0 else 100.0
        bar = make_progress_bar(progress, length=8)
        medal = ["🥇", "🥈", "🥉"][i] if i < 3 else "▫️"
        lines.append(f"{medal} **{boss['name']}** — {format_time(rem)} {bar}")
    embed.description = "\n".join(lines)
    await ctx.send(embed=embed)

@bot.command()
async def up(ctx):
    guild_id = str(ctx.guild.id)
    now = discord.utils.utcnow()
    try:
        guild_timers = await asyncio.get_event_loop().run_in_executor(
            None, db_get_guild_timers, guild_id
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
    open_bosses = []
    for boss_key, last_kill in guild_timers.items():
        boss = BOSS_NAME_LOOKUP.get(boss_key)
        if not boss: continue
        if last_kill.tzinfo is None:
            last_kill = last_kill.replace(tzinfo=now.tzinfo)
        next_spawn = last_kill + parse_duration(boss["spawn"])
        window_end = next_spawn + parse_duration(boss["window"])
        if next_spawn <= now <= window_end: open_bosses.append(boss["name"])
    if not open_bosses:
        await ctx.send("❌ No bosses currently open.")
    else:
        embed = discord.Embed(title="🟢 Currently Open", description="\n".join(f"• {b}" for b in open_bosses), color=0x00ff00)
        await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def clear(ctx, *, query: str):
    boss = find_boss(query)
    if not boss: return await ctx.send(f"❌ Boss not found: `{query}`")

    async def do_clear():
        guild_id = str(ctx.guild.id)
        key = boss["name"].lower()
        existing = await asyncio.get_event_loop().run_in_executor(
            None, db_get_timer, guild_id, key
        )
        if existing is not None:
            await asyncio.get_event_loop().run_in_executor(
                None, db_delete_timer, guild_id, key
            )
            await asyncio.get_event_loop().run_in_executor(
                None, db_delete_notified_prefix, f"{guild_id}_{key}_"
            )
            log_event(f"Clear: {boss['name']} by {ctx.author.name}")
            return f"🗑️ Deleted **{boss['name']}**"
        return f"❌ No timer for **{boss['name']}**"

    view = ConfirmView(ctx, do_clear)
    view.message = await ctx.send(f"Delete timer for **{boss['name']}**?", view=view)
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
        guild_id = str(ctx.guild.id)
        guild_timers = await asyncio.get_event_loop().run_in_executor(
            None, db_get_guild_timers, guild_id
        )
        count = len(guild_timers)
        await asyncio.get_event_loop().run_in_executor(
            None, db_delete_guild_timers, guild_id
        )
        await asyncio.get_event_loop().run_in_executor(
            None, db_delete_notified_prefix, f"{guild_id}_"
        )
        if count > 0:
            log_event(f"Reset all by {ctx.author.name} ({count})")
        return f"🗑️ Reset **{count}** timers"

    view = ConfirmView(ctx, do_reset)
    view.message = await ctx.send("⚠️ Delete **ALL** timers?", view=view)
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
    if len(parts) < 2: return await ctx.send("❌ Format: `!editboss <boss> <time>`")
    boss_query, time_str = parts
    new_dur = parse_duration(time_str)
    if new_dur.total_seconds() == 0: return await ctx.send("❌ Invalid duration")
    boss_found = find_boss(boss_query)
    if not boss_found: return await ctx.send(f"❌ Boss not found: `{boss_query}`")
    dur_str = f"{new_dur.days}d {new_dur.seconds//3600}h {(new_dur.seconds%3600)//60}m"
    for cat, bosses in SPAWN_DATA.items():
        for b in bosses:
            if b["name"].lower() == boss_found["name"].lower():
                b["spawn"] = dur_str
                save_json(DATA_FILE, SPAWN_DATA)
                BOSS_LOOKUP[b["name"].lower()] = b
                for sc, full in BOSS_SHORTCUTS.items():
                    if full.lower() == b["name"].lower(): BOSS_LOOKUP[sc.lower()] = b
                log_event(f"Edit: {b['name']} spawn to {dur_str} by {ctx.author.name}")
                return await ctx.send(f"✅ **{b['name']}** spawn → `{dur_str}`")
    await ctx.send("❌ Not found in data")

@bot.command(name="bosses", aliases=["menu", "bossmenu", "categories"])
async def bosses_menu(ctx):
    embed = discord.Embed(
        title="📋 Boss Menu",
        description=(
            "Choose a boss category from the dropdown below.\n\n"
            "This menu shows boss level, spawn/window time, live status, and progress bars."
        ),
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
        f"`Spawn: {format_time(parse_duration(b.get('spawn', '0')))} | Window: {format_time(parse_duration(b.get('window', '0')))}`" 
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

@bot.command()
@critical_command()
async def setchannel(ctx):
    try:
        await asyncio.get_event_loop().run_in_executor(
            None, db_upsert_channel, str(ctx.guild.id), str(ctx.channel.id)
        )
    except Exception as e:
        return await ctx.send(f"❌ Database error: {e}")
    log_event(f"Channel set to {ctx.channel.id} by {ctx.author.name}")
    await ctx.send(f"✅ Notifications set to {ctx.channel.mention}")

@bot.command()
@critical_command()
async def logs(ctx):
    global logs_cache
    if not logs_cache:
        try:
            logs_cache = await asyncio.get_event_loop().run_in_executor(None, db_get_recent_logs, 200)
        except Exception:
            pass
    if not logs_cache: return await ctx.send("📜 No logs recorded yet.")
    embed = discord.Embed(title="📜 Bot Activity Log", description="\n".join(logs_cache[-20:]), color=0x7289da)
    embed.set_footer(text=f"Total entries: {len(logs_cache)} | Stored in /data/logs.json")
    await ctx.send(embed=embed)

@bot.command()
@critical_command()
async def backup(ctx):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        if os.path.exists(DATA_FILE): zf.write(DATA_FILE)
    buf.seek(0)
    await ctx.send("📦 Backup (boss data only — all timer/channel/permission data is in /data/):",
                   file=discord.File(buf, "backup.zip"))

# ===========================
#       EVENTS
# ===========================

@bot.event
async def on_ready():
    print(f'✅ Online: {bot.user}')
    load_spawn_data()
    global logs_cache
    try:
        logs_cache = db_get_recent_logs(200)
    except Exception as e:
        print(f"⚠️ Could not load logs: {e}")
    if not check_spawns.is_running(): check_spawns.start()
    if not cleanup_loop.is_running(): cleanup_loop.start()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, (commands.CommandNotFound, commands.CheckFailure)): return
    if isinstance(error, commands.CommandOnCooldown): return await ctx.send(f"⏳ Wait {error.retry_after:.1f}s")
    print(f"Error: {error}")

async def shutdown():
    await bot.close()

if sys.platform != "win32":
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_event_loop().add_signal_handler(sig, lambda: asyncio.create_task(shutdown()))
    except: pass


token = os.getenv("TOKEN")
if not token:
    raise RuntimeError("TOKEN env variable not set")

bot.run(token)