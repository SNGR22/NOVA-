# NOVA

## Download and run (Windows)

1. Go to the **Releases** page and download `NOVA-windows.zip`.
2. Extract it anywhere and double-click `NOVA.exe`.
3. Windows may show "Windows protected your PC" because the app isn't code-signed yet.
   Click **More info**, then **Run anyway**.
4. Click **Settings** in NOVA's window to add your AI key and Spotify details (both optional).
   Your settings are saved in `%APPDATA%\NOVA`.

The downloadable app uses the online speech service. Offline Whisper is only available when running from source.

A voice assistant for Windows. Say "Nova" and a command:

- "open Chrome" / "close Chrome"
- "play Blinding Lights on Spotify", "open the playlist Workout and start playing"
- "pause", "next song", "what's this song"
- "set volume to 40", "mute", "brightness up"
- "remind me to call Sam at 5 pm", "remind me in 10 minutes to check the oven", "what's on my list", "mark buy milk as done"
- "find the invoice I downloaded last week", "open my latest resume", "search my computer for holiday photos"
- "what time is it", "search for pasta recipes"
- "prepare my workspace for programming" (your own routines, set in `config.json`)
- "why is my computer slow", "what's using my storage", "find duplicate files", "take a screenshot", "turn on dark mode"
- "summarize my latest invoice", "what's on my screen?"
- "remember that my project is the APU assignment", "what do you remember", "forget everything"
- Anything else goes to a cloud AI of your choice, which can also use all of the above as tools
  ("Nova, get ready for my lecture", "how far is the moon?")

**Early alpha (v0.2).** Expect rough edges. Windows only.

## Run from source

1. Install Python 3.10-3.12 and run `pip install -r requirements.txt`.
2. Copy `config.example.json` to `config.json` and fill in what you want to use (everything is optional).
3. Run `python nova.py`.

`config.json` holds your private keys and is git-ignored. Never share or commit it.

## What leaves your PC

NOVA uses cloud services, and only these:

| What | Where it goes | When |
|---|---|---|
| Your voice (short clips after the mic hears speech) | Google's speech service | Always, unless `"stt": "whisper"` |
| Questions NOVA can't handle itself, plus the last few turns | The AI provider you configure, with your own API key | Only for those questions |
| Song/playlist searches | Spotify | Only when you use Spotify commands |
| One screenshot of your main screen | Your AI provider | Only when you ask about your screen |
| The text of one document (first ~30,000 characters) | Your AI provider | Only when you ask for a summary |
| Facts you told NOVA to remember | Your AI provider, with each AI request | Always, once you've saved any; say "forget everything" to clear them |
| Results of tools the AI used (file names, reminders, PC stats) | Your AI provider | Only when a request goes to the AI and it uses a tool |

Built-in commands (apps, volume, reminders, file search, PC health, duplicates, screenshots, routines,
memory) run entirely on your PC. The AI can't delete, move or overwrite files: nothing in NOVA does yet.
Reminders and file search run entirely on your PC: reminders are saved in `%APPDATA%\NOVA`, and file search
looks at file names, types and dates only (never contents), with the index kept in memory.
Your files, screen and installed apps are never sent anywhere. For fully offline speech
recognition, run `pip install -r requirements-optional.txt` and set `"stt": "whisper"`.

## AI provider

Each user brings their own key, so nothing is shared and the project pays for nothing.
`"provider": "anthropic"` uses the Claude API. `"provider": "openai"` works with OpenAI or any
OpenAI-compatible service (set `base_url` and `model`). Keys can also come from the
`ANTHROPIC_API_KEY` or `OPENAI_API_KEY` environment variables.

## Spotify

Spotify only lets Premium accounts control playback through its API, and new developer apps are
limited (Premium owner, five authorized users). Every user creates their own free app at
developer.spotify.com/dashboard with the Redirect URI `http://127.0.0.1:8888/callback`, then puts
the Client ID and Secret in `config.json`.

## BitChord

BitChord has no public control API on Windows. NOVA can open it and use media keys; typing songs
into its search box is experimental and needs `bitchord.search_hotkey` in `config.json`.

## Building the app yourself

On Windows, run `build.bat`. It produces `dist\NOVA\NOVA.exe` and `dist\NOVA-windows.zip`.
On GitHub, pushing a tag like `v0.3.0` makes the included workflow build the zip and attach it to a release.
