# Step Giveaway

A Telegram Mini App for running giveaways. An aiogram bot and a FastAPI service share one SQLite database.

[![Checks](https://github.com/Scaifoll/step-giveaway/actions/workflows/check.yml/badge.svg)](https://github.com/Scaifoll/step-giveaway/actions/workflows/check.yml)

## From announcement to draw

| Actor | Action | Implementation |
| --- | --- | --- |
| Organizer | Create a draw with `/create`, then activate it with `/activate <id>` | [Bot wizard](bot.py) |
| Participant | Open the Mini App and join with a Telegram session | [Browser client](webapp/app.js) |
| API | Check signed init data, session age and optional channel membership | [FastAPI routes](webapp_api.py) |
| Storage | Accept one entry per user per draw with a composite unique constraint | [SQLite operations](db.py) |

`/list` shows draws, `/announce <id>` publishes one, `/draw <id>` selects an entry at random and `/close <id>` deactivates it. The selection is a fresh SQL query on each call. There is no permanent winner record.

## Configuration

Copy [.env.example](.env.example) to `.env`. Set `BOT_TOKEN`, `BOT_USERNAME`, comma-separated numeric `ADMIN_IDS` and the public HTTPS address of the FastAPI app in `WEBAPP_URL`. Keep both processes in the same directory. To gate participation, set `REQUIRED_CHAT_ID` and grant the bot access to verify membership. Publishing to a channel additionally requires `ANNOUNCE_CHAT_ID` and permission to post.

Run the last two commands in separate terminals. The [database tests](test_giveaway.py) use temporary files and need no Telegram account. Keep the database private as it contains participant IDs and names.

## Local setup

Use Python 3.12 from the repository root in an activated virtual environment.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python -m uvicorn webapp_api:app --port 8000
python bot.py
```
