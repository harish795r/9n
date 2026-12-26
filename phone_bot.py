import asyncio
import json
import os

import discord
from discord import app_commands


TOKEN = os.environ.get("DISCORD_TOKEN")
OWNER_ID = int(os.environ.get("DISCORD_OWNER_ID", "0"))
GUILD_ID = int(os.environ.get("DISCORD_GUILD_ID", "0"))

if not TOKEN or not OWNER_ID or not GUILD_ID:
    raise SystemExit(
        "Set DISCORD_TOKEN, DISCORD_OWNER_ID, and DISCORD_GUILD_ID before starting."
    )


class PhoneBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.none()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        await self.tree.sync(guild=guild)


bot = PhoneBot()


async def run_termux_api(command, *args):
    """Run only a fixed Termux:API executable; never a shell command string."""
    proc = await asyncio.create_subprocess_exec(
        command,
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError("Phone API timed out.")
    if proc.returncode:
        message = stderr.decode(errors="replace").strip()
        raise RuntimeError(message or f"{command} exited with {proc.returncode}.")
    return stdout.decode(errors="replace").strip()


async def owner_only(interaction: discord.Interaction) -> bool:
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message("This bot is owner-only.", ephemeral=True)
        return False
    return True


@bot.tree.command(name="battery", description="Show the phone battery status")
async def battery(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        raw = await run_termux_api("termux-battery-status")
        data = json.loads(raw)
        text = (
            f"Battery: {data.get('percentage', '?')}%\n"
            f"Status: {data.get('status', '?')}\n"
            f"Plugged in: {data.get('plugged', '?')}\n"
            f"Temperature: {data.get('temperature', '?')} °C"
        )
        await interaction.followup.send(text, ephemeral=True)
    except Exception as exc:
        await interaction.followup.send(f"Battery query failed: {exc}", ephemeral=True)


@bot.tree.command(name="wifi", description="Show current Wi-Fi connection details")
async def wifi(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        data = json.loads(await run_termux_api("termux-wifi-connectioninfo"))
        ssid = data.get("ssid", "unknown")
        ip = data.get("ip", "unknown")
        frequency = data.get("frequency_mhz", "unknown")
        await interaction.followup.send(
            f"SSID: {ssid}\nIP: {ip}\nFrequency: {frequency} MHz",
            ephemeral=True,
        )
    except Exception as exc:
        await interaction.followup.send(f"Wi-Fi query failed: {exc}", ephemeral=True)


@bot.tree.command(name="toast", description="Show a short message on the phone")
@app_commands.describe(message="Text to display on the phone")
async def toast(interaction: discord.Interaction, message: str):
    if not await owner_only(interaction):
        return
    message = message[:200]
    try:
        await run_termux_api("termux-toast", message)
        await interaction.response.send_message("Toast sent to the phone.", ephemeral=True)
    except Exception as exc:
        await interaction.response.send_message(f"Toast failed: {exc}", ephemeral=True)


@bot.tree.command(name="vibrate", description="Vibrate the phone briefly")
async def vibrate(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    try:
        await run_termux_api("termux-vibrate", "-d", "300")
        await interaction.response.send_message("Vibration sent.", ephemeral=True)
    except Exception as exc:
        await interaction.response.send_message(f"Vibration failed: {exc}", ephemeral=True)


@bot.event
async def on_ready():
    print(f"Connected as {bot.user}; slash commands synced to the configured server.")


bot.run(TOKEN)
