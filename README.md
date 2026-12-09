# Short Video Editor

Make TikToks, Reels and YouTube Shorts by chatting with AI. Drop in your clips, pictures and music, say what you want in normal words, and get one finished tall video back.

- Joins your clips with transitions (fade, dissolve, slide, wipe)
- Cuts clips any way you like: trim the start or end, remove a part in the middle, reuse a part, slow motion or fast, "make it 30 seconds", "a 20-second highlight of the best parts"
- Adds text in three ready styles, and captions made from the voice
- Adds background music that dips while people talk
- A friendly chat (Claude) that does the editing for you, and knows what's in your clips ("what's in my clips?", "put the clip where the dog jumps first")
- Watch the result in the app and save it

It runs on your own PC. You use your own Claude API key, which is saved only on your PC.

**What is sent to Anthropic (Claude):** your messages to the chat, and, so the chat knows what's in your clips, small still pictures from each clip (one every half second; one for a picture) plus the words people say in it. The words are found on your PC: **the sound itself never leaves your PC.** Your videos stay on your PC.

**What it costs:** the app uses your Claude credit. Each new clip is looked at once when you add it: about 4-5 US cents for a full 1 minute 30 seconds of clips (a picture is about 0.1 cent). Each chat message costs well under 1 cent. If you update from an older version, the clips you already added are looked at (again) the first time you start the app. After updating, reload the app's page in your browser; if you forget, the page reminds you.

**Everything else** (every setting, the chat, what each message means): see the [full guide](docs/GUIDE.md).

---

## Before you start

**1. Get the project onto your PC.** On this GitHub page, click the green **Code** button, then **Download ZIP**. Unzip it somewhere easy, like your Desktop. Unzipping often makes a folder inside a folder: the project folder is the one that has `scripts`, `backend` and `frontend` in it. (If you use Git: `git clone https://github.com/ikramkakaroffical-cpu/short-video-editor.git`.)

**2. Get a Claude API key.** Sign in at https://console.anthropic.com and add some credit under **Billing** (you need a payment card; a few dollars is plenty to start). Then make a key under **API keys** (https://console.anthropic.com/settings/keys). It starts with `sk-ant-` and is **shown only once**, so copy it straight away and keep it somewhere safe; you'll paste it into the app later. Saving it in the app costs nothing; the chat uses a little credit each time you send a message.

**3. Open a terminal in the project folder.** A terminal is the window where you type commands. All the commands below are typed (or pasted) there, followed by Enter.

| Computer | How |
|---|---|
| Windows 11 | Open the project folder in File Explorer, right-click an empty space and choose **Open in Terminal** |
| Windows 10 | Open the project folder in File Explorer, click the address bar at the top, type `powershell` and press Enter |
| Mac | Open **Terminal**, type `cd ` (with a space), drag the folder onto the window, press Enter |
| Linux | Right-click inside the folder and choose **Open in Terminal** |

**4. Pick one of the two ways** to run the app:

| | Way 1: With Docker | Way 2: Without Docker |
|---|---|---|
| You install | Docker Desktop only | uv, Node.js and FFmpeg |
| Good for | The easiest setup | PCs without Docker, or developers |

---

## Way 1: With Docker

**Install** Docker Desktop from https://www.docker.com/products/docker-desktop/. You don't need anything else.

- On Windows, if the installer asks to turn on **WSL 2** or to restart the PC, say yes and restart.
- Open Docker Desktop, accept the terms (you can skip signing in), and wait until it says the engine is **running**. It must be open whenever you use the app.
- Linux users can install Docker Engine instead; then put `sudo` in front of the start and stop commands.

**Start** the app by pasting the line for your computer (the first start builds the app and takes a few minutes; later starts are quick):

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\start-windows.ps1` |
| Mac | `bash scripts/start-mac.sh` |
| Linux | `bash scripts/start-linux.sh` |

When it says **Short Video Editor is running**, you can close the terminal: the app keeps running.

**Open** http://localhost:8000 in your browser.

**Stop** the app when you are done (open a terminal in the project folder again):

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\stop-windows.ps1` |
| Mac | `bash scripts/stop-mac.sh` |
| Linux | `bash scripts/stop-linux.sh` |

Then jump to [Your first video](#your-first-video).

---

## Way 2: Without Docker

**Install these three programs, in this order:**

1. **uv** (it installs Python for you):
   - Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
   - Mac and Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - More ways: https://docs.astral.sh/uv/getting-started/installation/
2. **Node.js**, version 20 or newer: download the **LTS** version from https://nodejs.org/, run the installer and keep the normal choices.
3. **FFmpeg** (it does the video work):
   - Windows: `winget install Gyan.FFmpeg` (if `winget` isn't found, download the "release full" build from https://www.gyan.dev/ffmpeg/builds/ and follow its instructions)
   - Mac: `brew install ffmpeg`. This needs Homebrew: paste the line from https://brew.sh into the terminal first, then do the "Next steps" it prints.
   - Linux: `sudo apt install ffmpeg` on Ubuntu/Debian, or your system's package manager on others.

**Close the terminal and open a new one** in the project folder, then check each program answers with a version number:

```
uv --version
node --version
ffmpeg -version
```

If one says "not recognized" or "command not found", open a new terminal and try again; if it still fails, install that program again.

**Start** the app (the first start downloads what it needs and takes a few minutes):

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1` |
| Mac and Linux | `bash scripts/start-local.sh` |

When it says **Short Video Editor is running**, you can close the terminal: the app keeps running.

**Open** http://localhost:8000 in your browser.

**Stop** the app when you are done (open a terminal in the project folder again):

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1` |
| Mac and Linux | `bash scripts/stop-local.sh` |

---

## Your first video

The same for both ways, once the app is open at http://localhost:8000:

1. **Add your key.** Paste your Claude API key and click **Save key**. The app checks it (free) and saves it on your PC, so you're asked only once.
2. **Add your files.** Drag clips, pictures or music onto the right half of the page (or click **Choose files**). Clips and pictures can be up to 1 minute 30 seconds together. The chat looks at each new clip once (it takes a few seconds; the first time a little longer, while a speech model downloads), then shows "Seen: …" under it.
3. **Make it.** Either:
   - **Ask the chat** on the left, for example: *"Put the beach clip first, cut its first 3 seconds, fill the screen and keep me in view, use a fade, add the title 'Summer trip' and make the video."* It fills in the settings and makes the video for you, or
   - set things yourself in the tabs (**Text**, **Captions**, **Music**, **Transition**, **Pieces**) and click **Make video**. **Pieces** shows which part of each clip is used, how fast, and whether it fills the screen (**Fill**: zoomed in, no black bars), so you can fix any cut by hand. **File size** next to **Make video** makes a smaller file, for example for WhatsApp.
4. **Watch and save.** When it's ready, a player opens. Press play, then click **Save video** to download it.

That's it. Your key, uploads and videos stay in the project's `data/` folder when you stop the app.

## Trouble?

The [full guide](docs/GUIDE.md#if-something-goes-wrong) explains every message the app can show. The most common ones:

- **"Docker is not running"**: open Docker Desktop, wait until it says running, then run the start command again.
- **"The build failed"** (the first Docker start): often a short internet hiccup. Run the start command again.
- **"This site can't be reached"** in the browser: the app isn't running. Run the start command again.
- **"Port 8000 is already in use"** (or "Is something else using port 8000?"): another program, or another copy of the app, is using the app's address. Run the stop command, then start again.
- **"… is not installed"** or **"FFmpeg is needed"** (Way 2 only): that program isn't installed, or the terminal can't find it yet. Install it, open a new terminal and start again.

---

## Licence

MIT, see [LICENSE](LICENSE). The fonts keep their own licence (SIL Open Font License); see [Credits](docs/GUIDE.md#credits).
