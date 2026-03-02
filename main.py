import io
import os
import logging
import discord
import urllib.request
from discord import app_commands
from discord.ext import commands

BOT_TOKEN  = os.environ['BOT_TOKEN']
TEST_GUILD = os.environ['TEST_GUILD']

discord.utils.setup_logging()
logger = logging.getLogger('main')
logger.setLevel(logging.DEBUG)

intents = discord.Intents.default()
intents.message_content = True  # required for commands.Bot

bot = commands.Bot(command_prefix='<', intents=intents)
tree = bot.tree
message_cache = {}
message_attachments_cache = {}

@tree.command(name="delete", description="Deletes a message", guild=discord.Object(id=TEST_GUILD))
async def delete(interaction, id: str):
    """Deletes a message after reposting its content attachments"""
    await interaction.response.send_message(f"Hello, {interaction.user.mention}! This is a slash command response. You have asked to delete {id}.")
    # Get the message and any attachments
    msg = await interaction.channel.fetch_message(id)
    logger.debug(f"Attempting to download attachments into memory")
    # Cache the information so when we get the MESSAGE_DELETE we can refer back to it
    logger.debug(f"Inserting message {id} into the cache (previous length is {len(message_cache)})")
    message_cache[id] = msg   # TODO: set expiry for cache to avoid memory leak
    # Download the attachments into memory before they expire from the CDN
    for x in msg.attachments:
        if not x.url:
            continue
        logger.debug(f"Trying to download to memory {x.url}")
        req = urllib.request.Request(x.url)
        req.add_header('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/60.0.3112.113 Safari/537.36')   # Required for Discord (403 Forbidden without)
        message_attachments_cache[x.id] = urllib.request.urlopen(req).read()   # TODO: set expiry for cache to avoid memory leak
    # Delete the message (should trigger MESSAGE_DELETE)
    logger.debug(f"Deleting message {id}")
    await msg.delete()

@bot.event
async def on_ready():
    logger.debug(f'Logged in as {bot.user}')
    synced = await tree.sync(guild=discord.Object(id=TEST_GUILD))
    logger.debug(f"Synced {len(synced)} command(s) to the test guild.")
    logger.info("Bot is ready!")

@bot.event
async def on_raw_message_delete(payload):
    # TODO: Handle uncached message deletes (this will work for them too if the bot is doing the deleting)
    logger.debug(f"Looks like we found a message that got deleted: {payload.message_id}!")
    msg = message_cache.pop(str(payload.message_id), None)   # clears the cached item and returns it in one call which is fine since a message cannot be deleted twice
    if msg is None:
        return
    files = []
    for x in msg.attachments:
        attachment = message_attachments_cache.pop(x.id, None)
        if attachment is None:
            continue
        # Set up the (virtual) file for reading etc.
        f = discord.File(io.BytesIO(attachment))
        f.description = x.description
        f.filename = x.filename
        files.append(f)
    # Repost the deleted content
    ts = int(msg.created_at.timestamp())   # Discord type coercing
    await msg.channel.send(files=files,
        embed=discord.Embed(
        title="Message deleted",
        description=f"> **User:** <@{msg.author.id}>\n\
            > **User ID:** {msg.author.id}\n\
            > **Message ID:** {msg.id}\n\
            > **Channel:** {msg.channel} (<#{msg.channel.id}>)\n\
            > **Created:** <t:{ts}:f> (<t:{ts}:R>)",
        colour=0xf04848,
    ))

bot.run(BOT_TOKEN, log_handler=None)
