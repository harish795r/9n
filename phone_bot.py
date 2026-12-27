import asyncio
import json
import os
import re
import uuid
from pathlib import Path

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
NO_MENTIONS = discord.AllowedMentions.none()


async def run_termux_api(command, *args, timeout=15):
    """Run only a fixed Termux:API executable; never a shell command string."""
    proc = await asyncio.create_subprocess_exec(
        command,
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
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


class ConfirmActionView(discord.ui.View):
    def __init__(self, owner_id, action, success_text):
        super().__init__(timeout=60)
        self.owner_id = owner_id
        self.action = action
        self.success_text = success_text

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "This confirmation belongs to the bot owner.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Confirmed. Processing…", view=None)
        try:
            await self.action()
            await interaction.followup.send(
                self.success_text, ephemeral=True, allowed_mentions=NO_MENTIONS
            )
        except Exception as exc:
            await interaction.followup.send(
                f"Action failed: {exc}", ephemeral=True, allowed_mentions=NO_MENTIONS
            )
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Cancelled.", view=None)
        self.stop()


def normalize_phone_number(number: str) -> str:
    normalized = re.sub(r"[\s()-]", "", number)
    if not re.fullmatch(r"\+?\d{7,15}", normalized):
        raise ValueError("Enter a phone number with 7–15 digits, optionally starting with +.")
    return normalized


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


@bot.tree.command(name="status", description="Show battery and Wi-Fi status")
async def status(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        battery_data, wifi_data = await asyncio.gather(
            run_termux_api("termux-battery-status"),
            run_termux_api("termux-wifi-connectioninfo"),
        )
        battery_info = json.loads(battery_data)
        wifi_info = json.loads(wifi_data)
        text = (
            f"Battery: {battery_info.get('percentage', '?')}%"
            f" ({battery_info.get('status', '?')})\n"
            f"Temperature: {battery_info.get('temperature', '?')} °C\n"
            f"Wi-Fi: {wifi_info.get('ssid', 'unknown')}\n"
            f"Phone IP: {wifi_info.get('ip', 'unknown')}"
        )
        await interaction.followup.send(text, ephemeral=True, allowed_mentions=NO_MENTIONS)
    except Exception as exc:
        await interaction.followup.send(f"Status query failed: {exc}", ephemeral=True)


@bot.tree.command(name="location", description="Show the phone's current GPS location")
async def location(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        raw = await run_termux_api(
            "termux-location", "-p", "gps", "-r", "once", timeout=60
        )
        data = json.loads(raw)
        latitude = float(data["latitude"])
        longitude = float(data["longitude"])
        accuracy = data.get("accuracy")
        provider = data.get("provider", "gps")
        map_url = (
            "https://www.openstreetmap.org/"
            f"?mlat={latitude:.6f}&mlon={longitude:.6f}"
            f"#map=16/{latitude:.6f}/{longitude:.6f}"
        )
        lines = [f"Location: [{latitude:.6f}, {longitude:.6f}]({map_url})"]
        if accuracy is not None:
            lines.append(f"Accuracy: about {float(accuracy):.0f} m")
        lines.append(f"Provider: {provider}")
        await interaction.followup.send("\n".join(lines), ephemeral=True)
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        await interaction.followup.send(
            "Location query returned no coordinates. Check that Android Location is on "
            "and Termux:API has location permission, then try again.",
            ephemeral=True,
        )
    except Exception as exc:
        await interaction.followup.send(f"Location query failed: {exc}", ephemeral=True)


@bot.tree.command(name="wifi-scan", description="Show nearby Wi-Fi networks from the last scan")
async def wifi_scan(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        results = json.loads(await run_termux_api("termux-wifi-scaninfo", timeout=20))
        if not isinstance(results, list) or not results:
            text = "No recent Wi-Fi scan results. Android supplies the scan; this command reads the latest results."
        else:
            rows = []
            for item in results[:12]:
                ssid = item.get("ssid") or "<hidden>"
                rssi = item.get("rssi", "?")
                frequency = item.get("frequency_mhz", item.get("frequency", "?"))
                rows.append(f"{ssid} — {rssi} dBm, {frequency} MHz")
            text = "\n".join(rows)
        await interaction.followup.send(text[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS)
    except Exception as exc:
        await interaction.followup.send(f"Wi-Fi scan query failed: {exc}", ephemeral=True)


@bot.tree.command(name="torch", description="Turn the phone flashlight on or off")
@app_commands.choices(mode=[
    app_commands.Choice(name="On", value="on"),
    app_commands.Choice(name="Off", value="off"),
])
async def torch(interaction: discord.Interaction, mode: app_commands.Choice[str]):
    if not await owner_only(interaction):
        return
    try:
        await run_termux_api("termux-torch", mode.value)
        await interaction.response.send_message(
            f"Flashlight turned {mode.value}.", ephemeral=True
        )
    except Exception as exc:
        await interaction.response.send_message(f"Flashlight failed: {exc}", ephemeral=True)


@bot.tree.command(name="brightness", description="Set screen brightness from 5 to 100 percent")
@app_commands.describe(percent="Brightness percentage, from 5 to 100")
async def brightness(interaction: discord.Interaction, percent: app_commands.Range[int, 5, 100]):
    if not await owner_only(interaction):
        return
    value = round(percent * 255 / 100)
    try:
        await run_termux_api("termux-brightness", str(value))
        await interaction.response.send_message(
            f"Brightness set to {percent}%.", ephemeral=True
        )
    except Exception as exc:
        await interaction.response.send_message(
            f"Brightness change failed: {exc}. Termux:API may need Modify system settings permission.",
            ephemeral=True,
        )


@bot.tree.command(name="volume", description="Show or set an audio stream volume")
@app_commands.describe(stream="Audio stream", percent="Optional volume percentage")
@app_commands.choices(stream=[
    app_commands.Choice(name="Music", value="music"),
    app_commands.Choice(name="Ring", value="ring"),
    app_commands.Choice(name="Notification", value="notification"),
    app_commands.Choice(name="Alarm", value="alarm"),
    app_commands.Choice(name="System", value="system"),
    app_commands.Choice(name="Call", value="call"),
])
async def volume(
    interaction: discord.Interaction,
    stream: app_commands.Choice[str],
    percent: int | None = None,
):
    if not await owner_only(interaction):
        return
    if percent is not None and not 0 <= percent <= 100:
        await interaction.response.send_message(
            "Volume percentage must be between 0 and 100.", ephemeral=True
        )
        return
    try:
        raw = await run_termux_api("termux-volume")
        streams = json.loads(raw)
        if percent is None:
            lines = [
                f"{item.get('stream', '?')}: {item.get('volume', '?')}/{item.get('max_volume', '?')}"
                for item in streams
            ]
            await interaction.response.send_message(
                "\n".join(lines)[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS
            )
            return
        match = next(
            (item for item in streams if str(item.get("stream", "")).lower() == stream.value),
            None,
        )
        if match is None:
            raise RuntimeError(f"Could not find the {stream.value} stream.")
        maximum = int(match.get("max_volume", 0))
        target = round(maximum * percent / 100)
        await run_termux_api("termux-volume", stream.value, str(target))
        await interaction.response.send_message(
            f"{stream.name} volume set to {percent}% ({target}/{maximum}).", ephemeral=True
        )
    except Exception as exc:
        await interaction.response.send_message(f"Volume command failed: {exc}", ephemeral=True)


@bot.tree.command(name="camera", description="Take a photo and send it privately here")
@app_commands.describe(camera_id="Camera ID from termux-camera-info; usually 0 is rear and 1 is front")
async def camera(interaction: discord.Interaction, camera_id: app_commands.Range[int, 0, 4] = 0):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    photo_path = Path.home() / f"phonebot-camera-{uuid.uuid4().hex}.jpg"
    try:
        await run_termux_api(
            "termux-camera-photo", "-c", str(camera_id), str(photo_path), timeout=45
        )
        if not photo_path.exists() or photo_path.stat().st_size == 0:
            raise RuntimeError("Camera returned without creating a photo.")
        await interaction.followup.send(
            content="Photo captured.",
            file=discord.File(str(photo_path), filename="phone-photo.jpg"),
            ephemeral=True,
            allowed_mentions=NO_MENTIONS,
        )
    except Exception as exc:
        await interaction.followup.send(f"Camera failed: {exc}", ephemeral=True)
    finally:
        photo_path.unlink(missing_ok=True)


@bot.tree.command(name="sensors", description="Read one sample from the phone sensors")
async def sensors(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        raw = await run_termux_api("termux-sensor", "-a", "-n", "1", timeout=20)
        text = raw if raw else "No sensor data returned."
        await interaction.followup.send(
            text[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS
        )
    except Exception as exc:
        await interaction.followup.send(f"Sensor query failed: {exc}", ephemeral=True)


@bot.tree.command(name="clipboard", description="Read the phone clipboard privately")
async def clipboard(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    try:
        text = await run_termux_api("termux-clipboard-get")
        if not text:
            text = "(clipboard is empty)"
        await interaction.response.send_message(
            text[:1800], ephemeral=True, allowed_mentions=NO_MENTIONS
        )
    except Exception as exc:
        await interaction.response.send_message(f"Clipboard read failed: {exc}", ephemeral=True)


@bot.tree.command(name="clipboard-set", description="Set the phone clipboard")
@app_commands.describe(text="Text to copy to the phone")
async def clipboard_set(interaction: discord.Interaction, text: str):
    if not await owner_only(interaction):
        return
    try:
        await run_termux_api("termux-clipboard-set", text[:4000])
        await interaction.response.send_message("Phone clipboard updated.", ephemeral=True)
    except Exception as exc:
        await interaction.response.send_message(f"Clipboard write failed: {exc}", ephemeral=True)


@bot.tree.command(name="contacts", description="Search phone contacts by name")
@app_commands.describe(query="Name text to search for")
async def contacts(interaction: discord.Interaction, query: str):
    if not await owner_only(interaction):
        return
    query = query.strip()
    if not query or len(query) > 80:
        await interaction.response.send_message(
            "Enter a contact-name search between 1 and 80 characters.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        data = json.loads(await run_termux_api("termux-contact-list", timeout=20))
        needle = query.casefold()
        matches = [
            item for item in data
            if needle in str(item.get("name", "")).casefold()
        ][:10]
        if not matches:
            text = "No matching contacts."
        else:
            text = "\n".join(
                f"{item.get('name', 'Unnamed')}: {item.get('number', 'no number')}"
                for item in matches
            )
        await interaction.followup.send(text[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS)
    except Exception as exc:
        await interaction.followup.send(f"Contact search failed: {exc}", ephemeral=True)


@bot.tree.command(name="sms-inbox", description="Read recent SMS messages privately")
async def sms_inbox(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        data = json.loads(await run_termux_api("termux-sms-list", "-t", "inbox", "-l", "10", timeout=20))
        if not data:
            text = "No recent inbox SMS messages returned."
        else:
            rows = []
            for item in data[:10]:
                body = str(item.get("body", "")).replace("\n", " ")
                rows.append(
                    f"{item.get('number', '?')} ({item.get('received', '')}): {body}"
                )
            text = "\n".join(rows)
        await interaction.followup.send(text[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS)
    except Exception as exc:
        await interaction.followup.send(f"SMS inbox query failed: {exc}", ephemeral=True)


@bot.tree.command(name="call-log", description="Read recent call history privately")
async def call_log(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        data = json.loads(await run_termux_api("termux-call-log", "-o", "0", "-l", "10", timeout=20))
        if not data:
            text = "No recent call history returned."
        else:
            rows = []
            for item in data[:10]:
                rows.append(
                    f"{item.get('type', '?')}: {item.get('name') or item.get('number', '?')} "
                    f"({item.get('date', '')}, {item.get('duration', '?')}s)"
                )
            text = "\n".join(rows)
        await interaction.followup.send(text[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS)
    except Exception as exc:
        await interaction.followup.send(f"Call log query failed: {exc}", ephemeral=True)


@bot.tree.command(name="notify", description="Show a notification on the phone")
@app_commands.describe(title="Notification title", message="Notification text")
async def notify(interaction: discord.Interaction, title: str, message: str):
    if not await owner_only(interaction):
        return
    try:
        await run_termux_api("termux-notification", "-t", title[:100], "-c", message[:500])
        await interaction.response.send_message("Phone notification posted.", ephemeral=True)
    except Exception as exc:
        await interaction.response.send_message(f"Notification failed: {exc}", ephemeral=True)


@bot.tree.command(name="notifications", description="List active phone notifications privately")
async def notifications(interaction: discord.Interaction):
    if not await owner_only(interaction):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        data = json.loads(await run_termux_api("termux-notification-list", timeout=20))
        if not data:
            text = "No active notifications returned. Termux:API may need notification access."
        else:
            items = data if isinstance(data, list) else data.get("notifications", [])
            text = "\n".join(
                f"{item.get('packageName', item.get('package', '?'))}: "
                f"{item.get('title', '')} — {item.get('content', item.get('text', ''))}"
                for item in items[:10]
            ) or "No active notifications returned."
        await interaction.followup.send(text[:1900], ephemeral=True, allowed_mentions=NO_MENTIONS)
    except Exception as exc:
        await interaction.followup.send(f"Notification list failed: {exc}", ephemeral=True)


@bot.tree.command(name="call", description="Place a call after private confirmation")
@app_commands.describe(number="Phone number to call")
async def call(interaction: discord.Interaction, number: str):
    if not await owner_only(interaction):
        return
    try:
        number = normalize_phone_number(number)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return

    async def place_call():
        await run_termux_api("termux-telephony-call", number, timeout=20)

    view = ConfirmActionView(OWNER_ID, place_call, f"Call request sent to {number}.")
    await interaction.response.send_message(
        f"Place a call to `{number}`?", view=view, ephemeral=True, allowed_mentions=NO_MENTIONS
    )


@bot.tree.command(name="sms", description="Send an SMS after private confirmation")
@app_commands.describe(number="Recipient phone number", message="SMS text")
async def sms(interaction: discord.Interaction, number: str, message: str):
    if not await owner_only(interaction):
        return
    try:
        number = normalize_phone_number(number)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return
    message = message[:500]

    async def send_sms():
        await run_termux_api("termux-sms-send", "-n", number, message, timeout=20)

    preview = message if len(message) <= 160 else message[:157] + "…"
    view = ConfirmActionView(OWNER_ID, send_sms, f"SMS request sent to {number}.")
    await interaction.response.send_message(
        f"Send SMS to `{number}`?\n> {preview}",
        view=view,
        ephemeral=True,
        allowed_mentions=NO_MENTIONS,
    )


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
