import discord
from discord.ext import commands
from discord import app_commands
from PIL import Image, ImageDraw, ImageFont
import json
import io
import requests
from datetime import datetime
import os


TOKEN = os.getenv("DISCORD_TOKEN")

# =========================
# LOAD CONFIG
# =========================
with open("config.json", "r") as f:
    config = json.load(f)

OFFICER_ROLES = set(config["roles"]["officer"])
MILITARY_ROLES = set(config["roles"]["military"])
CITIZEN_ROLES = set(config["roles"]["citizen"])
SPECIAL_ROLES = set(config["roles"]["special"])
BOT_ROLE = set(config["roles"]["bot_role"])
ID_LOG_CHANNEL = config["id_log_channel"]

TEMPLATES = {
    "officer": "officer.png",
    "military": "military.png",
    "citizen": "citizen.png",
    "special": "special.png"
}

FONT = ImageFont.truetype("Redig.ttf", 80)

# =========================
# INTENTS
# =========================
intents = discord.Intents.default()
intents.members = True

class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        # THIS IS THE SYNC STEP
        await self.tree.sync()
        print("Slash commands synced.")

bot = MyBot()

# =========================
# ROLE DETECTION
# =========================
def get_user_type(member):
    role_ids = {role.id for role in member.roles}

    if role_ids & SPECIAL_ROLES:
        return "special"

    elif role_ids & OFFICER_ROLES:
        return "officer"

    elif role_ids & MILITARY_ROLES:
        return "military"

    elif role_ids & CITIZEN_ROLES:
        return "citizen"

    return None

# =========================
# AVATAR (simple version)
# =========================
def get_avatar(member, size=450):
    url = member.display_avatar.url
    data = requests.get(url).content

    img = Image.open(io.BytesIO(data)).convert("RGBA")
    return img.resize((size, size))

# =============
# ID Maker
# =============

async def get_join_order(guild, target_member):

    members = [
        m for m in guild.members
        if (
            not m.bot
            and BOT_ROLE not in {role.id for role in m.roles}
        )
    ]

    # sort oldest first
    members.sort(key=lambda m: m.joined_at or datetime.max)

    for index, m in enumerate(members, start=0):
        if m.id == target_member.id:
            return index

    return 0

def is_registry_member(member):

    # Ignore actual Discord bots
    if member.bot:
        return False

    role_ids = {role.id for role in member.roles}

    # Ignore members with bot role
    if BOT_ROLE in role_ids:
        return False

    # Must have at least one registry role
    valid_roles = (
        OFFICER_ROLES |
        MILITARY_ROLES |
        CITIZEN_ROLES |
        SPECIAL_ROLES
    )

    return bool(role_ids & valid_roles)

# =========================
# SLASH COMMAND
# =========================

@bot.tree.command(name="idcard", description="Your ID Card")
@app_commands.describe(
    user="Target user (owner only)"
)
async def idcard(
    interaction: discord.Interaction,
    user: discord.Member = None
):

    await interaction.response.defer(ephemeral=True)
    OWNER_ID = 1459559059270140083

    # =========================
    # PERMISSION LOGIC
    # =========================

    # If user is trying to target someone else → OWNER ONLY
    if user and user != interaction.user:
        if interaction.user.id != OWNER_ID:
            await interaction.followup.send(
                "❌ Only the owner can generate ID cards for others.",
                ephemeral=True
            )
            return

    member = user or interaction.user

    if not is_registry_member(member):
        await interaction.followup.send(
            "❌ This user is not registered as a citizen of the Empire of Meowgray.",
            ephemeral=True
        )
        return


    role_type = get_user_type(member)

    base = Image.open(TEMPLATES[role_type]).convert("RGBA")
    draw = ImageDraw.Draw(base)

    name = member.display_name

    # =========================
    # JOIN DATE
    # =========================
    join_date = member.joined_at
    if join_date:
        join_date = join_date.strftime("%d-%m-%Y")
    else:
        join_date = "Unknown"

    rank_digit_map = {
        "citizen": "1",
        "military": "2",
        "officer": "3",
        "special": "4"
    }

    rank_digit = rank_digit_map[role_type]

    join_order = await get_join_order(interaction.guild, member)

    display_id = f"{rank_digit}{str(join_order).zfill(4)}"

    text_width = draw.textlength(name, font=FONT)

    x1 = 5
    x2 = 1023
    center_x = (x1 + x2) / 2
    text_x = center_x - (text_width / 2)

    draw.text((text_x, 30), name, font=FONT, fill="white")
    draw.text((467, 210), f"ID: {display_id}", font=FONT, fill="white")
    draw.text((467, 300), f"Rank: {role_type.upper()}", font=FONT, fill="white")
    draw.text((467, 465), f"Joined Nation: {join_date}", font=FONT, fill="white")
    avatar = get_avatar(member)
    base.paste(avatar, (5, 156), avatar)

    buffer = io.BytesIO()
    base.save(buffer, format="PNG")
    buffer.seek(0)

    await interaction.followup.send(
        file=discord.File(buffer, "idcard.png"),
        ephemeral=True
    )
    log_channel = bot.get_channel(ID_LOG_CHANNEL)

    if log_channel:
        buffer.seek(0)  # reset file pointer

        await log_channel.send(
            content=f"🪪 ID Card issued for {member.mention} (`{display_id}`)",
            file=discord.File(buffer, "idcard.png")
        )
# RUN BOT
# =========================
bot.run(TOKEN)