# Short Video Editor

Make TikToks, Reels and YouTube Shorts by chatting with AI. Drop in your clips, pictures and music, say what you want in normal words, and get one finished tall video back.

- Joins your clips with transitions (fade, dissolve, slide, wipe)
- Adds text in three ready styles, and captions made from the voice
- Adds background music that dips while people talk
- A friendly chat (Claude) that does the editing for you
- Watch the result in the app and save it

It runs on your own PC. You use your own Claude API key, which is saved only on your PC.

**Everything else** (every setting, the chat, what each message means): see the [full guide](docs/GUIDE.md).

---

## Before you start

**1. Get the project onto your PC.** On this GitHub page, click the green **Code** button, then **Download ZIP**. Unzip it somewhere easy, like your Desktop. (If you use Git: `git clone https://github.com/ikramkakaroffical-cpu/short-video-editor.git`.)

**2. Get a Claude API key.** Sign in at https://console.anthropic.com, add some credit under **Billing**, then make a key under **API keys** (https://console.anthropic.com/settings/keys). Copy it; you'll paste it into the app later. The chat uses a little credit each time you send a message.

**3. Open a terminal in the project folder.** All the commands below are typed there.

| Computer | How |
|---|---|
| Windows | Open the unzipped folder in File Explorer, right-click an empty space and choose **Open in Terminal** |
| Mac | Open **Terminal**, type `cd ` (with a space), drag the folder onto the window, press Enter |
| Linux | Right-click inside the folder and choose **Open in Terminal** |

**4. Pick one of the two ways** to run the app:

| | Way 1: With Docker | Way 2: Without Docker |
|---|---|---|
| You install | Docker Desktop only | uv, Node.js and FFmpeg |
| Good for | The easiest setup | PCs without Docker, or developers |

---

## Way 1: With Docker

**Install** Docker Desktop from https://www.docker.com/products/docker-desktop/ (Linux users can install Docker Engine instead). Start it and wait until it says it is running. You don't need anything else.

**Start** the app (the first start builds it and takes a few minutes; later starts are quick):

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\start-windows.ps1` |
| Mac | `bash scripts/start-mac.sh` |
| Linux | `bash scripts/start-linux.sh` |

**Open** http://localhost:8000 in your browser.

**Stop** the app when you are done:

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
2. **Node.js**, version 20 or newer: download the **LTS** version from https://nodejs.org/
3. **FFmpeg** (it does the video work):
   - Windows: `winget install Gyan.FFmpeg`
   - Mac: `brew install ffmpeg` (needs Homebrew from https://brew.sh)
   - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

**Close the terminal and open a new one** in the project folder, then check each program answers with a version number:

```
uv --version
node --version
ffmpeg -version
```

**Start** the app (the first start downloads what it needs and takes a few minutes):

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1` |
| Mac and Linux | `bash scripts/start-local.sh` |

**Open** http://localhost:8000 in your browser.

**Stop** the app when you are done:

| Computer | Command |
|---|---|
| Windows | `powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1` |
| Mac and Linux | `bash scripts/stop-local.sh` |

---

## Your first video

The same for both ways, once the app is open at http://localhost:8000:

1. **Add your key.** Paste your Claude API key and click **Save key**. The app checks it (free) and saves it on your PC, so you're asked only once.
2. **Add your files.** Drag clips, pictures or music onto the right half of the page (or click **Choose files**). Clips and pictures can be up to 1 minute 30 seconds together.
3. **Make it.** Either:
   - **Ask the chat** on the left, for example: *"Put the beach clip first, use a fade, add the title 'Summer trip' and make the video."* It fills in the settings and makes the video for you, or
   - set things yourself in the tabs (**Text**, **Captions**, **Music**, **Transition**) and click **Make video**.
4. **Watch and save.** When it's ready, a player opens. Press play, then click **Save video** to download it.

That's it. Your key, uploads and videos stay in the project's `data/` folder when you stop the app.

Stuck? The [full guide](docs/GUIDE.md#if-something-goes-wrong) explains every message the app can show. The most common ones:

- **"This site can't be reached"** in the browser: the app isn't running. Run the start command again.
- **Port 8000 is busy**: another copy of the app (or another program) is running. Run the stop command, then start again.
- **"FFmpeg is needed"** (Way 2 only): FFmpeg isn't installed or the terminal can't find it. Install it, open a new terminal and start again.

---

## Licence

MIT, see [LICENSE](LICENSE). The fonts keep their own licence (SIL Open Font License); see [Credits](docs/GUIDE.md#credits).
