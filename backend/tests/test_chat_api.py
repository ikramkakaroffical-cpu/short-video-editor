"""The chat: POST /api/chat turns words into checked settings (with a pretend
Claude), plus the error messages, the instructions sent to Claude, and one live
test with the real model."""

import logging
import os

import pytest
from dotenv import load_dotenv

from app.chat import AiEdit, AiMusic, AiText, ChatError, ask_claude
from app.config import PROJECT_ROOT
from app.key_store import KeyStore
from conftest import make_test_app, needs_ffmpeg, upload

load_dotenv(PROJECT_ROOT / ".env")

KEY = "sk-ant-test-key-1234567890"


def edit(**settings) -> AiEdit:
    """Claude's answer: nothing changes unless given."""
    answer = dict(
        reply="Done!", clip_order=None, pieces=None, transition=None, texts=None, music=None,
        remove_music=False, caption_style=None, quality=None, action="none",
    )
    answer.update(settings)
    return AiEdit(**answer)


class FakeClaude:
    """A pretend Claude: returns a fixed answer and remembers what it was asked."""

    def __init__(self, answer: AiEdit | None = None, error: ChatError | None = None):
        self.answer = answer or edit()
        self.error = error
        self.calls = []

    def __call__(self, key, system, history):
        self.calls.append({"key": key, "system": system, "history": history})
        if self.error:
            raise self.error
        return self.answer


def chat_app(tmp_path, claude: FakeClaude, with_key: bool = True):
    store = KeyStore(tmp_path / "api_key.json")
    if with_key:
        store.save(KEY)
    return make_test_app(tmp_path, key_store=store, planner=claude)


def say(client, text: str, history=(), current=None):
    body = {"messages": [*history, {"role": "user", "content": text}]}
    if current is not None:
        body["current"] = current
    return client.post("/api/chat", json=body)


# ----- Basic answers -----


def test_a_question_gets_a_reply_and_changes_nothing(tmp_path):
    claude = FakeClaude(edit(reply="I can join clips, add text, captions and music."))
    with chat_app(tmp_path, claude) as client:
        response = say(client, "What can you do?")
    assert response.status_code == 200
    assert response.json() == {
        "reply": "I can join clips, add text, captions and music.",
        "edit": None, "action": "none", "note": None,
    }


def test_needs_a_saved_key(tmp_path):
    with chat_app(tmp_path, FakeClaude(), with_key=False) as client:
        response = say(client, "Hello")
    assert response.status_code == 400
    assert "add your Claude API key" in response.json()["detail"]


@pytest.mark.parametrize("body", [
    {"messages": []},
    {"messages": [{"role": "user", "content": "   "}]},
    {"messages": [{"role": "assistant", "content": "Hi"}]},
])
def test_refuses_an_empty_message(tmp_path, body):
    with chat_app(tmp_path, FakeClaude()) as client:
        response = client.post("/api/chat", json=body)
    assert response.status_code == 400
    assert response.json()["detail"] == "Please type a message."


def test_refuses_a_very_long_message(tmp_path):
    with chat_app(tmp_path, FakeClaude()) as client:
        response = say(client, "x" * 2001)
    assert response.status_code == 400
    assert "under 2000 characters" in response.json()["detail"]


def test_a_claude_problem_is_shown_in_plain_words(tmp_path):
    claude = FakeClaude(error=ChatError("Claude is busy right now. Please wait a minute and try again.", 429))
    with chat_app(tmp_path, claude) as client:
        response = say(client, "Make it fade")
    assert response.status_code == 429
    assert response.json()["detail"].startswith("Claude is busy")


def test_cannot_reach_anthropic_gives_an_internet_message():
    with pytest.raises(ChatError) as error:
        ask_claude(KEY, "system", [], base_url="http://127.0.0.1:9")
    assert error.value.status_code == 502
    assert "internet connection" in str(error.value)


# ----- What Claude is told -----


@needs_ffmpeg
def test_claude_gets_the_files_settings_and_conversation(tmp_path, media):
    claude = FakeClaude()
    with chat_app(tmp_path, claude) as client:
        clip = upload(client, media["video"], "beach.mp4")
        song = upload(client, media["music"], "song.wav")
        history = [
            {"role": "user", "content": "Add a title"},
            {"role": "assistant", "content": "What should it say?"},
        ]
        current = {
            "transition": "dissolve",
            "texts": [{"text": "Summer", "style": "bold", "start": 0, "end": None}],
            "music": {"id": song, "volume": "quiet"},
            "caption_style": "highlight",
            "captions_ready": True,
        }
        say(client, "Summer trip", history, current)
    call = claude.calls[0]
    assert call["key"] == KEY
    assert [t.content for t in call["history"]] == ["Add a title", "What should it say?", "Summer trip"]
    system = call["system"]
    assert f"id {clip}: video, 2.0 s" in system and '"beach.mp4"' in system
    assert f"id {song}: music" in system
    assert "transition: dissolve" in system
    assert '"Summer" (bold, from 0 s to the end)' in system
    assert f"music: {song} at quiet" in system
    assert "caption style: highlight" in system
    assert "found and checked" in system
    assert "video length with these settings: 2.0 s" in system
    assert "How you talk" in system and "Never mention ids" in system


def test_history_sent_to_claude_is_short_and_starts_with_the_user(tmp_path):
    claude = FakeClaude()
    history = []
    for i in range(15):
        history += [{"role": "user", "content": f"u{i}"}, {"role": "assistant", "content": f"a{i}"}]
    with chat_app(tmp_path, claude) as client:
        say(client, "last", history)
    sent = claude.calls[0]["history"]
    assert len(sent) <= 20
    assert sent[0].role == "user"
    assert sent[-1].content == "last"


def test_file_names_cannot_break_the_instructions(tmp_path):
    from app.chat import clean_name
    assert clean_name("bad\nname\x00.mp4") == "badname.mp4"
    assert len(clean_name("a" * 200)) == 60


# ----- Settings are checked -----


def app_with(tmp_path, media, answer_for, files=("video", "picture")):
    """Upload files, then answer with answer_for(ids). Returns the reply body and the ids."""
    store = KeyStore(tmp_path / "api_key.json")
    store.save(KEY)
    claude = FakeClaude()
    with make_test_app(tmp_path, key_store=store, planner=claude) as client:
        ids = [upload(client, media[f]) for f in files]
        claude.answer = answer_for(ids)
        return say(client, "please").json(), ids


@needs_ffmpeg
def test_returns_checked_settings_and_make_video(tmp_path, media):
    body, (first, second, song) = app_with(
        tmp_path, media,
        lambda ids: edit(
            reply="Dissolve, a title and quiet music. Making it now.",
            clip_order=[ids[1], ids[0]],
            transition="dissolve",
            texts=[AiText(text="  Summer   trip ", style="highlight", start=0, end=None)],
            music=AiMusic(id=ids[2], volume="quiet"),
            action="make_video",
        ),
        files=("video", "picture", "music"),
    )
    assert body["action"] == "make_video"
    assert body["note"] is None
    e = body["edit"]
    assert e["clip_order"] == [second, first]
    assert e["transition"] == "dissolve"
    # Tidied like typed text, and "until the end" filled in (3 s + 2 s - 0.5 s overlap).
    assert e["texts"] == [{"text": "Summer trip", "style": "highlight", "start": 0.0, "end": 4.5}]
    assert e["music"] == {"id": song, "volume": "quiet"}


@needs_ffmpeg
def test_a_clip_left_out_by_claude_is_added_back(tmp_path, media):
    body, (a, b, c) = app_with(
        tmp_path, media,
        lambda ids: edit(clip_order=[ids[2], ids[2], "unknown12345"], action="make_video"),
        files=("video", "picture", "tall_silent"),
    )
    # The repeated and unknown ids are dropped; the missing clips come after, in order.
    assert body["edit"]["clip_order"] == [c, a, b]
    assert body["action"] == "make_video"


@needs_ffmpeg
def test_music_is_never_put_in_the_clip_order(tmp_path, media):
    body, (clip, song) = app_with(
        tmp_path, media, lambda ids: edit(clip_order=[ids[1], ids[0]]), files=("video", "music"),
    )
    assert body["edit"]["clip_order"] == [clip]


@needs_ffmpeg
def test_text_too_long_is_explained_and_nothing_changes(tmp_path, media):
    body, _ = app_with(
        tmp_path, media,
        lambda ids: edit(texts=[AiText(text="x" * 81, style="bold", start=0, end=None)], action="make_video"),
    )
    assert body["edit"] is None
    assert body["action"] == "none"
    assert body["note"] == "Hmm, I couldn't do that one: Each text can be up to 80 characters."
    assert body["reply"] == "Done!"


@needs_ffmpeg
def test_text_after_the_end_is_explained(tmp_path, media):
    body, _ = app_with(
        tmp_path, media,
        lambda ids: edit(texts=[AiText(text="Late", style="bold", start=60, end=None)]),
    )
    assert body["note"].startswith('Hmm, I couldn\'t do that one: "Late" starts after the video ends.')


@needs_ffmpeg
def test_music_must_be_an_uploaded_music_file(tmp_path, media):
    body, _ = app_with(
        tmp_path, media, lambda ids: edit(music=AiMusic(id=ids[0], volume="loud")),
    )
    assert body["edit"] is None
    assert "music file was not found" in body["note"]


@needs_ffmpeg
def test_an_empty_text_list_removes_all_text(tmp_path, media):
    body, _ = app_with(tmp_path, media, lambda ids: edit(texts=[], remove_music=True))
    assert body["edit"]["texts"] == []
    assert body["edit"]["remove_music"] is True


@needs_ffmpeg
def test_find_captions_is_passed_on(tmp_path, media):
    body, _ = app_with(
        tmp_path, media, lambda ids: edit(caption_style="bold", action="find_captions"),
    )
    assert body["action"] == "find_captions"
    assert body["edit"]["caption_style"] == "bold"


def test_no_clips_means_nothing_is_started(tmp_path):
    claude = FakeClaude(edit(action="make_video"))
    with chat_app(tmp_path, claude) as client:
        body = say(client, "make my video").json()
    assert body["action"] == "none"
    assert body["note"] == "First add a clip or picture on the right, then I can make your video."


class BusyMaker:
    """A video maker that is always busy."""

    def is_running(self):
        return True

    def remove_partial_files(self):
        pass


def busy_chat(tmp_path, media, answer: AiEdit):
    """Upload a clip, then chat while a video is being made."""
    store = KeyStore(tmp_path / "api_key.json")
    store.save(KEY)
    claude = FakeClaude(answer)
    with make_test_app(tmp_path, key_store=store, planner=claude) as client:
        upload(client, media["video"])
    with make_test_app(tmp_path, key_store=store, planner=claude, video_maker=BusyMaker()) as client:
        return say(client, "make it").json()


@needs_ffmpeg
def test_nothing_changes_while_a_video_is_being_made(tmp_path, media):
    body = busy_chat(tmp_path, media, edit(transition="dissolve", action="make_video"))
    assert body["action"] == "none"
    assert body["edit"] is None  # the screen keeps matching the video being made
    assert body["note"].startswith("I haven't changed anything yet.")
    assert "still being made" in body["note"]


@needs_ffmpeg
def test_a_question_while_busy_gets_a_plain_answer(tmp_path, media):
    body = busy_chat(tmp_path, media, edit(reply="Fade is softer."))
    assert body == {"reply": "Fade is softer.", "edit": None, "action": "none", "note": None}


@needs_ffmpeg
def test_texts_kept_must_still_fit_a_new_transition(tmp_path, media):
    """Two 2 s clips: 3.5 s with a fade, 4 s with a straight cut. A text from
    3.6 s fits only the cut, so changing to a fade is explained, not applied."""
    store = KeyStore(tmp_path / "api_key.json")
    store.save(KEY)
    claude = FakeClaude(edit(transition="fade", action="make_video"))
    current = {
        "transition": "none",
        "texts": [{"text": "Late", "style": "bold", "start": 3.6, "end": None}],
    }
    with make_test_app(tmp_path, key_store=store, planner=claude) as client:
        upload(client, media["video"])
        upload(client, media["video"])
        body = say(client, "use a fade", current=current).json()
    assert body["edit"] is None
    assert body["action"] == "none"
    assert body["note"].startswith("Hmm, I couldn't do that one: \"Late\" starts after the video ends.")


@needs_ffmpeg
def test_the_chat_does_not_open_the_clips_to_work_out_the_length(tmp_path, media, monkeypatch):
    with chat_app(tmp_path, FakeClaude(edit(transition="none"))) as client:
        upload(client, media["video"])
        import app.main
        monkeypatch.setattr(app.main, "has_audio", lambda path: pytest.fail("opened a clip"))
        assert say(client, "straight cuts please").status_code == 200


def test_the_key_is_never_logged_or_sent_back(tmp_path, caplog):
    claude = FakeClaude(error=ChatError("Claude could not answer right now. Please try again in a minute.", 502))
    with caplog.at_level(logging.DEBUG), chat_app(tmp_path, claude) as client:
        response = say(client, "hi")
    assert KEY not in response.text
    assert KEY not in caplog.text


# ----- The real Claude (needs CLAUDE_API_KEY in .env) -----


@pytest.mark.live
@needs_ffmpeg
@pytest.mark.skipif(not os.environ.get("CLAUDE_API_KEY"), reason="no CLAUDE_API_KEY in .env")
def test_live_claude_turns_words_into_settings(tmp_path, media):
    store = KeyStore(tmp_path / "api_key.json")
    store.save(os.environ["CLAUDE_API_KEY"])
    with make_test_app(tmp_path, key_store=store) as client:
        first = upload(client, media["video"], "beach.mp4")
        second = upload(client, media["picture"], "sunset.png")
        response = say(
            client,
            "Put the sunset picture first, use a dissolve between them, "
            "add the title 'Summer trip' at the top, and make the video.",
        )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply"]
    assert body["action"] == "make_video"
    e = body["edit"]
    assert e["clip_order"] == [second, first]
    assert e["transition"] == "dissolve"
    assert any("summer trip" in t["text"].lower() for t in e["texts"])
