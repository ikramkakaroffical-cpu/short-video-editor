# Short Video Editor: the full guide

This guide explains everything the app can do. To install it and make your first video, start with the [README](../README.md).

## Contents

- [First time you open the app](#first-time-you-open-the-app)
- [Uploading your files](#uploading-your-files)
- [Using the chat](#using-the-chat)
- [The chat sees your clips](#the-chat-sees-your-clips)
- [Cutting clips](#cutting-clips)
- [Fill the screen and file size](#fill-the-screen-and-file-size)
- [Making a video](#making-a-video)
- [If something goes wrong](#if-something-goes-wrong)
- [Credits](#credits)
- [For developers](#for-developers)

## First time you open the app

1. Get a Claude API key at https://console.anthropic.com/settings/keys
2. Paste it into the first page and click **Save key**.
3. The app checks the key with Anthropic (this is free), then saves it in `data/api_key.json` on your PC. You won't be asked again.

To change or remove the key later, click **Change key** at the top of the main page.

## Uploading your files

The main page has two halves: **Chat** on the left and **Your files** on the right.

1. Drag clips, pictures or music from your computer anywhere onto the right half, or click **Choose files** (**+ Add files** at the top once you have some). You can pick several at once.
2. Each file shows a progress bar while it uploads, then appears in the list with a preview and a short description, for example "Video, 0:15, 24 MB". Music is listed last, under **Music**.
3. Click the **✕** next to a file to delete it.

What you can upload:

| Kind | File types | Notes |
|---|---|---|
| Video clips | MP4, MOV, WEBM, MKV | |
| Pictures | JPG, JPEG, PNG, WEBP | Each picture becomes 3 seconds of video |
| Music | MP3, WAV, M4A | Doesn't count towards the length limit |

- Each file can be up to **500 MB**.
- Your clips and pictures together can be up to **1 minute 30 seconds**. A strip above the list shows each clip by its length and how much you've used, for example "0:47 of 1:30 used".

Uploaded files are kept in `data/uploads/` and stay there when you stop and restart the app.

## Using the chat

Type what you want in normal words in the **Chat** on the left, then press **Send** (or Enter; Shift+Enter starts a new line). For example:

- "Put the sunset picture first, use a dissolve, add the title 'Summer trip' at the top, and make the video."
- "Cut the first 3 seconds of the beach clip." or "Make it 30 seconds." (see [Cutting clips](#cutting-clips))
- "Add quiet music and make it."
- "Remove all the text."
- "Add captions in the bold style."
- "What can you do?"

What happens:

1. The chat shows short waiting lines (like "Reading your message…"), then Claude's reply: friendly, short and in simple words. It says what it did and what happens next.
2. The right half changes to match: the clips move into the new order, and the **Text**, **Music**, **Transition**, **Captions** and **Pieces** tabs are filled in. You can see everything it chose and change it yourself.
3. Then it makes the video, just as if you had clicked **Make video**.

Good to know:

- **Captions:** asking for captions opens the Captions tab and starts **Find the words**. No video is made yet, so you can check and fix the words first. Then say "make it" or click **Make video**.
- **Order and cuts.** The chat can change the order and cut clips (see [Cutting clips](#cutting-clips)). It never deletes your files. It uses one transition for all the joins.
- **Follow-ups work.** The chat knows what is set right now and remembers the conversation, so "make the title shorter" or "use a fade instead" work. Refreshing the page starts a new conversation.
- If something can't be done (for example a text that is too long), the reply says so in grey underneath, and nothing is changed.
- The chat uses your Claude API key. Each message is a small request to Anthropic, which uses a little of your Claude credit (well under 1 cent). Your names for files and what the chat saw in your clips (see below) are sent as part of it; your videos and sound are not.
- While a video is being made or the words are being found, the chat changes nothing; wait until it is finished.

## The chat sees your clips

The chat knows what happens in each clip, not just its name and length. So you can ask things like:

- "What's in my clips?"
- "Which clip is the funniest?"
- "Put the clip where the dog jumps first."
- "Start with the picture of the cake."

How it works:

1. When you add a clip or picture, the app looks at it once, in the background (you can keep working). It takes small still pictures from the clip, one every half second (one for a picture; a clip longer than 50 seconds gets 100 pictures spread over it, which is the most Claude takes at once), and finds the words people say, on your PC.
2. Claude looks at those pictures and words once and writes a short timed summary, for example "0:00-0:03 beach wide shot, 0:04 dog jumps into the water (on the right), 0:06 person laughs at the camera". It also notes where the main person or thing is in the picture (left, centre or right), so the chat can keep them in view when it fills the screen (see [Fill the screen and file size](#fill-the-screen-and-file-size)). It is saved next to the upload (`data/uploads/<id>.summary.json`), so it is made only once (unless an update changes how clips are looked at) and chatting stays fast.
3. Every chat message includes these summaries and the words said, with their times.

Under each clip in **Your files** you see how it is going:

- **Waiting for the chat to look at it…**: it is in line (clips are looked at one at a time).
- **The chat is looking at it…**: the first time, this also says the speech model is downloading (about 145 MB, only once; the same model as for captions).
- **Seen: …**: one sentence about what the chat saw. Point at it to read all of it.
- A red message with **Try again**: it didn't work (for example no internet). Click **Try again**.

Good to know:

- **What leaves your PC:** the still pictures (small, about 384 pixels) and the words found on your PC go to Anthropic (Claude). **The sound itself never leaves your PC.** The chat says this under the typing box too.
- **Cost:** about 4-5 US cents for a full 1 minute 30 seconds of clips, once; a picture is about 0.1 cent. Deleting and adding the same clip again looks at it again.
- **Music** is not looked at.
- It sees a picture every half second, so it catches quick actions like a sip or a jump, but something faster than that can still be missed. The times it saw ("0:04 dog jumps") are what it uses to cut clips for you (see [Cutting clips](#cutting-clips)).
- Clips you added before this feature, or while the app was closed during looking, are looked at the next time the app starts. So are clips and pictures looked at by an older version (with fewer pictures, or before it noted where things are in the picture), once. If that fails (for example no internet), the old summary is kept and it tries again at the next start.
- **After updating the app**, reload its page in your browser. A page left open from before keeps the old buttons and can't use new features (for example, the chat's cuts would not be applied). If you forget, a blue note at the top says **"The app was updated. Please reload this page"**, with a **Reload** button.

## Cutting clips

Your video doesn't have to use whole clips. It is made of **pieces**: which clip, from when to when inside it, and how fast. Ask the chat, for example:

| You say | What happens |
|---|---|
| "Cut the first 3 seconds" / "keep 0:05 to 0:12" | Trim: one piece from 3 seconds (or from 5 to 12) |
| "Remove the part where I cough at 0:07" | Two pieces of the same clip: before and after the cough |
| "Start and end with the beach clip" | Split and reuse: pieces of one clip in different places |
| "Slow motion when the dog jumps" / "speed up the walk" | A speed per piece, from 0.25x (very slow) to 4x (fast) |
| "Make it 30 seconds" | The chat trims the pieces so the video is about 30 seconds |
| "Make a 20-second highlight of the best parts" | The chat picks the best moments from what it saw and heard |

The chat uses what it saw and heard in your clips (see [The chat sees your clips](#the-chat-sees-your-clips)), and the times of the words, so nobody is cut off mid-sentence. It changes speed only when you ask for it.

**See and fix the pieces by hand** in the **Pieces** tab (the last tab):

- Each piece shows its clip, **from** and **to** (seconds inside that clip), its **speed**, and how long it lasts in the video. Pictures always show at normal speed, for up to 3 seconds.
- **▲ ▼** change the order, **✕** removes a piece (the last one can't be removed).
- Pick a clip and click **+ Add piece** to use (part of) it again.
- **Use whole clips** goes back to every whole clip, in the file list order.
- Before anything is cut, the tab shows one whole piece per clip. While the video is cut, the order is set here, so the ▲ ▼ arrows in the file list are turned off. A clip that isn't in any piece stays in your files but isn't in the video.
- The strip above the file list shows the pieces, and the bottom bar shows the new video length.

Rules: at most 30 pieces, each at least 0.2 seconds long, times inside the clip, and the finished video at most 1 minute 30 seconds (slow motion makes a piece longer).

After a cut, captions found earlier no longer fit: find the words again (the chat can do it: "add captions"). Text times are seconds of the cut video. Music is cut to the new length.

## Fill the screen and file size

**Fit or fill.** A wide clip (filmed sideways) doesn't match the tall phone screen. Each piece can:

| Choice | What you see |
|---|---|
| **Fit (black bars)** (the usual) | The whole picture, with black bars above and below |
| **Fill (zoom in)** | Zoomed in until the screen is full, no black bars. The sides of a wide clip are cut off (the top and bottom of a very tall one) |

Nothing is ever stretched. When a piece fills the screen, choose which part stays in view: **Keep left**, **Keep centre** or **Keep right**. A clip filmed upright already fills the screen, so Fill changes little there.

Set it on each piece card in the **Pieces** tab (the second line of the card), or ask the chat:

| You say | What happens |
|---|---|
| "Fill the screen" / "no black bars" | Every piece is set to Fill, keeping the centre |
| "Keep me in the picture" / "keep the dog in view" | Fill, keeping the side where the chat saw you (or the dog) |
| "Only zoom in on the beach clip" | Fill for that clip's pieces only |

The chat knows where people and things are because the app noted it when it looked at your clips (see [The chat sees your clips](#the-chat-sees-your-clips)). If the person moves across the picture, one side can't follow them: pick the side where they are most of the time, or cut the clip into pieces and give each piece its own side.

Changing Fit or Fill counts as changing the pieces, so the strip above the files says "Cut video" even if no times changed. It doesn't change the sound, so captions you found still fit.

**File size.** Next to **Make video**, **File size** has:

| Choice | When to use it |
|---|---|
| **Best** (the usual) | The sharpest video, the biggest file |
| **Smaller** | A clearly smaller file, a little less sharp |
| **Smallest** | The smallest file (for example to send on WhatsApp or over a slow connection); less sharp, especially with lots of movement |

Every choice is still the same tall 1080 × 1920 MP4. How much smaller a file gets depends on the clip: busy clips with lots of movement shrink the most. You can also ask the chat: "make the file small for WhatsApp".

## Making a video

You can also do everything by hand. The settings for your video are in five tabs below the file list: **Text**, **Captions**, **Music**, **Transition** and **Pieces** (see [Cutting clips](#cutting-clips)). A small hint on each tab shows what is set there (for example "2" texts, or "Fade"). The bar at the very bottom shows how long your video will be, next to **Make video**.

1. **Put your clips in order.** Use the ▲ and ▼ arrows next to each clip or picture. The video follows the list from top to bottom. The order is remembered. Music has no arrows: it isn't joined, it plays underneath. (Once the video is cut into pieces, the order is set in the **Pieces** tab instead.)
2. **Pick how one clip changes into the next**, in the **Transition** tab ("Between clips" menu):

   | Style | What you see |
   |---|---|
   | No transition (straight cut) | The next clip starts straight away |
   | Fade | The picture fades from one clip to the next |
   | Dissolve | The clips melt into each other |
   | Slide left | The next clip slides in from the right |
   | Wipe left | The next clip wipes across from the right |

   Each transition takes half a second, so two 15-second clips with a fade make a video of about 29 seconds.
3. **Add text (optional).** In the **Text** tab, click **+ Add text**. For each text:
   - Type your words (up to 80 characters).
   - Pick a style:

     | Style | Look | Where |
     |---|---|---|
     | Bold | Big white words with a black outline | Middle |
     | Clean | White words on a dark bar | Bottom |
     | Highlight | Dark words on a yellow box | Top |

   - Set **from** and **to** in seconds of the finished video (after any cuts). Leave "from" empty to start at the beginning, and "to" empty to show it until the end.
   - You can add up to 10 texts. Long text wraps onto up to 3 lines, and gets a bit smaller if needed.
   - Emojis can't be shown; they appear as empty boxes.
4. **Add captions from the voice (optional).** In the **Captions** tab:
   - Pick a style (the same three as text) and click **Find the words**.
   - The app listens to the voices in your clips **on your own computer** and writes the words, a few at a time, in time with the speech. No sound is sent anywhere, and no extra key is needed. It works out the language by itself.
   - **The first time**, it downloads a speech model (about 145 MB) once, so you need internet and a few minutes. It is saved in `data/models/` and kept (with Docker too), so later it starts straight away.
   - Read the list and **fix any wrong word**. Click **Remove** (or empty the box) to leave a line out.
   - If you change your clips, their order, the pieces, or the transition after this, the captions no longer fit. The bottom bar warns that they will be left out: click **Find the words** again.
   - If it hears no speech or something goes wrong while you are on another tab, the message shows in the bottom bar and the Captions tab gets a red **!**.
5. **Add music (optional).** Upload a music file (MP3, WAV or M4A), then in the **Music** tab pick it from the menu and choose **Quiet**, **Medium** (the default) or **Loud**.
   - The music plays under your clips' own sound and is always quieter than the voices.
   - It dips automatically while someone talks, and comes back up in the pauses.
   - If the song is shorter than the video it starts again from the beginning; it fades out over the last 2 seconds.
6. **Pick a file size (optional)** next to **Make video**: Best, Smaller or Smallest (see [Fill the screen and file size](#fill-the-screen-and-file-size)), then **click "Make video"**. A progress bar shows how far it has got. Short videos usually take a few seconds.
7. When it's ready, a player opens over the page with your video. Press play to watch it.
   - Click **Save video** to download it (it goes to your browser's Downloads folder, for example `video-20261206-153012.mp4`).
   - Click **Close** (or press Esc, or click outside the video) to go back to editing. **Watch video** in the bottom bar opens it again.
   - After a page refresh your newest video is still there under **Watch video** (until you stop the app or make the next one).

What you get:

- One tall video in the Shorts shape: 1080 × 1920, ready for TikTok, Reels and YouTube Shorts.
- Clips of other shapes are fitted inside with black bars, or zoomed in to fill the screen if you choose **Fill**. Never stretched.
- Each picture is shown for 3 seconds (or less, if you cut it shorter).
- Each clip keeps its own sound, with your music (if you chose some) mixed underneath.

Every finished video is also kept in `data/outputs/`, named by date and time, for example `video-20261206-153012.mp4`.

## If something goes wrong

- **"FFmpeg is needed"**: FFmpeg isn't installed, your terminal can't find it, or it's a very small FFmpeg that can't draw text. Install it with the commands in the README, Way 2 (they install the full FFmpeg), reopen the terminal and start the app again. With Docker this can't happen.
- **"This key was not accepted"**: the key is wrong or was deleted. Copy it again from the Anthropic console.
- **"This site can't be reached"** (in the browser): the app isn't running. Start it with the start script.
- **"Adding this would make your clips … long"**: you've reached the 1:30 limit. Delete a clip, or use a shorter one.
- **"This file couldn't be read"**: the file is damaged, or isn't really the kind its name says (for example, a video renamed to `.png`).
- **"Your video is still being made"**: wait for the progress bar to finish before deleting files or making another video.
- **"The video couldn't be made"**: try again. If it keeps happening, delete clips one by one to find a damaged one.
- **"… is too long to fit on the video"**: shorten that text, or split it into two texts with different times.
- **"… starts after the video ends"** or **"… must end after it starts"**: check the text's from and to seconds.
- **"Piece 2 ("beach.mp4"): it ends at 12 s, but the clip is only 10 s long"** (and similar): a piece's from or to is outside its clip, the end is before the start, the speed is outside 0.25x-4x, or the piece is shorter than 0.2 seconds. Fix it in the **Pieces** tab.
- **"Piece 1: times must be seconds, like 2 or 3.5."**: a from or to box has something that isn't a number.
- **"These pieces would make your video … long. The limit is 1:30."**: cut some pieces, or speed them up (slow motion makes a video longer).
- **"A video can have at most 30 pieces."**: remove some pieces.
- **"The app was updated. Please reload this page to use the new version."**: the app was updated and restarted while the page was open. Click **Reload** (or press Ctrl+Shift+R).
- **Port 8000 is busy** ("already in use"): another program, or an old copy of this app, is using the app's address. Stop that program, or run this app's stop script, then start again.

- **"We couldn't hear any speech in your video"**: the clips have no talking (or it's too quiet), so no captions are added.
- **"The speech model couldn't be downloaded"**: the first time needs internet. Check your connection and click Find the words again.
- **"Finding the words didn't work"**: try again. If it keeps happening, a clip may be damaged.
- **"The app is still finding the words"**: wait for it to finish before deleting files.
- **"This video couldn't be loaded"** (in the player): the video file was deleted from `data/outputs/`. Make the video again.
- **"The music file was not found"**: the song was deleted. Pick the music again in the Music menu (or upload it again).
- **"Your Claude API key was not accepted"** (in the chat): the key was deleted or ran out of credit. Click **Change key** at the top and add a working one.
- **"Claude is busy right now"**: wait a minute and send the message again.
- **"Could not reach Claude"**: check your internet connection. The chat needs internet; the rest of the app doesn't.
- **"Sorry, I didn't quite get that"**: say it another way, more simply.
- **"Hmm, I couldn't do that one: …"**: Claude chose something the app doesn't allow (the reason follows). Nothing was changed; ask again in a different way, or change it by hand.
- **"The chat couldn't look at this clip. Please try again."** (under a clip): click **Try again**. If it keeps happening, the clip may be damaged.
- **"Could not reach Claude"** or **"Claude is busy right now"** (under a clip): check your internet or wait a minute, then click **Try again**.
- **"Please add your Claude API key first."** (under a clip): add your key with **Change key**, then click **Try again**.

## Credits

- Text on videos is drawn with the [Montserrat](https://github.com/JulietaUla/Montserrat) font (Bold), used under the SIL Open Font License. The licence is in `backend/app/fonts/OFL.txt`.
- The app's screens use the [Manrope](https://fonts.google.com/specimen/Manrope) font, used under the SIL Open Font License. The licence is in `frontend/app/fonts/OFL.txt`.

## For developers

- `backend/`: Python FastAPI app (uv project). Run the tests with `cd backend` then `uv run pytest` (add `-m "not live"` to skip the slow tests that use the internet).
- `frontend/`: Next.js app, built as plain files into `frontend/out/` and served by the backend. Run the tests with `cd frontend` then `npm test`.
- `data/`: your key, uploads, outputs and the speech model. It is never committed to git.
- `CLAUDE.md`: how the app is built and every design decision, in detail.
