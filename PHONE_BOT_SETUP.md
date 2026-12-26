# Termux phone bot

This starter bot has owner-only slash commands for battery status, Wi-Fi details, a phone toast, and a short vibration. Responses are ephemeral in Discord. It runs only fixed Termux:API commands; it does not accept shell commands from Discord.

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

The phone must stay online and Termux must remain allowed to run in the background. Start with `/battery`, `/wifi`, `/toast`, or `/vibrate` in the configured server. If Wi-Fi details fail, grant Termux location permission and turn Android Location on; Android 9 can require that to reveal Wi-Fi details.

To stop the bot, press `Ctrl+C` in Termux. Do not paste the bot token into Discord or this chat. If it is exposed, reset it in the Developer Portal.
