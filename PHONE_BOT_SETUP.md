# Termux phone bot

This bot has owner-only slash commands for battery/Wi-Fi status, GPS, flashlight, brightness, volume, Wi-Fi scan results, camera photos, sensors, clipboard read/write, contact search, notification list/post, call history/placing calls, SMS inbox/sending SMS, toast, and vibration. Responses are ephemeral in Discord. It runs only fixed Termux:API commands; it does not accept shell commands from Discord. Call and SMS sends require a private confirmation button.

## Discord setup

1. In the Discord Developer Portal, create an application and add a bot.
2. Invite it to a private server with the `bot` and `applications.commands` scopes. It needs no text or administrator permissions.
3. Copy the bot token and your Discord user ID and server ID. Keep the token private.

## Termux setup

Copy `phone_bot.py` onto the phone, then in Termux:

```sh
pkg update
pkg install python
python -m pip install -U discord.py
```

If the file was copied to `Download` and Termux storage access is enabled:

```sh
cp ~/storage/shared/Download/phone_bot.py ~/
```

Set the three values for this shell session. The first command reads the token without echoing it; paste the token and press Enter:

```sh
read -s DISCORD_TOKEN
export DISCORD_TOKEN
export DISCORD_OWNER_ID='YOUR_DISCORD_USER_ID'
export DISCORD_GUILD_ID='YOUR_PRIVATE_SERVER_ID'
python ~/phone_bot.py
```

The phone must stay online and Termux must remain allowed to run in the background. For `/location` and `/wifi-scan`, turn Android Location on and grant Termux:API location permission. `/wifi-scan` returns Android's latest scan results; it does not force a new scan. `/brightness` may require allowing Termux:API to modify system settings. `/camera` needs camera permission. `/contacts`, `/clipboard`, `/notifications`, `/call`, and `/sms` need their corresponding Android permissions; notification listing may also require enabling notification access for Termux:API. The `/location`, `/camera`, `/contacts`, `/clipboard`, and `/notifications` responses are private to the bot owner. Call and SMS requests show a private confirmation button before acting.

To stop the bot, press `Ctrl+C` in Termux. Do not paste the bot token into Discord or this chat. If it is exposed, reset it in the Developer Portal.
