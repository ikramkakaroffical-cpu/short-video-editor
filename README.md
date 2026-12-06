# Short Video Editor

Edit TikToks, Reels and YouTube Shorts by chatting with AI. Upload your clips and pictures, say what you want in normal words, and get one finished video back.

It runs on your own PC. You use your own Claude API key, which is saved only on your PC.

> **Status:** the first page (adding your Claude API key) is built. Chat, uploads and video editing are coming next.

You can run the app in **two ways**. Pick one.

| | With Docker | Without Docker |
|---|---|---|
| You install | Docker Desktop only | uv, Node.js and FFmpeg |
| Good for | The easiest setup | Developers, or PCs without Docker |

Either way, the app opens at **http://localhost:8000**.

---

## Way 1: With Docker

### What to install

1. **Docker Desktop**: https://www.docker.com/products/docker-desktop/
   - Linux users can install Docker Engine instead.
2. Start Docker Desktop and wait until it says it is running.

You do **not** need to install FFmpeg, Python or Node.js. They are inside the container.

### Start

Open a terminal in the project folder and run the line for your computer:

| Computer | Command |
|---|---|
| Windows (PowerShell) | `powershell -ExecutionPolicy Bypass -File scripts\start-windows.ps1` |
| Mac | `bash scripts/start-mac.sh` |
| Linux | `bash scripts/start-linux.sh` |

The first start takes a few minutes while the app is built. Later starts are faster.

### Open the app

Go to **http://localhost:8000** in your browser.

### Stop

| Computer | Command |
|---|---|
| Windows (PowerShell) | `powershell -ExecutionPolicy Bypass -File scripts\stop-windows.ps1` |
| Mac | `bash scripts/stop-mac.sh` |
| Linux | `bash scripts/stop-linux.sh` |

Your saved key, uploads and finished videos stay in the `data/` folder after you stop.

---

## Way 2: Without Docker

### What to install

1. **uv** (installs Python for you): https://docs.astral.sh/uv/getting-started/installation/
2. **Node.js** (version 20 or newer): https://nodejs.org/
3. **FFmpeg** (does the video work):
   - Windows: `winget install Gyan.FFmpeg`
   - Mac: `brew install ffmpeg`
   - Linux (Ubuntu/Debian): `sudo apt install ffmpeg`

After installing, close and reopen your terminal, then check each one works:

```
uv --version
node --version
ffmpeg -version
```

### Start

Open a terminal in the project folder and run:

| Computer | Command |
|---|---|
| Windows (PowerShell) | `powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1` |
| Mac and Linux | `bash scripts/start-local.sh` |

The first start downloads what the app needs, so it takes a few minutes.

### Open the app

Go to **http://localhost:8000** in your browser.

### Stop

| Computer | Command |
|---|---|
| Windows (PowerShell) | `powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1` |
| Mac and Linux | `bash scripts/stop-local.sh` |

---

## First time you open the app

1. Get a Claude API key at https://console.anthropic.com/settings/keys
2. Paste it into the first page and click **Save key**.
3. The app checks the key with Anthropic (this is free), then saves it in `data/api_key.json` on your PC. You won't be asked again.

To change or remove the key later, click **Change key** at the top of the main page.

## If something goes wrong

- **"FFmpeg is needed"**: FFmpeg isn't installed, or your terminal can't find it. Install it (see above), reopen the terminal and start the app again. With Docker this can't happen.
- **"This key was not accepted"**: the key is wrong or was deleted. Copy it again from the Anthropic console.
- **"Can't connect"**: the app isn't running. Start it with the start script.
- **Port 8000 is busy**: another program is using it. Stop that program, or stop an old copy of this app with the stop script.

## For developers

- `backend/`: Python FastAPI app (uv project). Run the tests with `cd backend` then `uv run pytest`.
- `frontend/`: Next.js app, built as plain files into `frontend/out/` and served by the backend. Run the tests with `cd frontend` then `npm test`.
- `data/`: your key, uploads and outputs. It is never committed to git.
