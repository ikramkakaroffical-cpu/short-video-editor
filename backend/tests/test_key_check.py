"""Tests for the key check against Anthropic.

The 'live' tests call the real Anthropic API. Listing models is free.
The real-key test uses CLAUDE_API_KEY from the project .env and is skipped
if it is not there.
"""

import os

import pytest
from dotenv import load_dotenv

from app.config import PROJECT_ROOT
from app.key_check import KeyCheckError, check_key

load_dotenv(PROJECT_ROOT / ".env")


def test_unreachable_server_gives_connection_message():
    # Port 9 on this PC has nothing listening, so the connection fails fast.
    with pytest.raises(KeyCheckError) as error:
        check_key("sk-ant-anything", base_url="http://127.0.0.1:9")
    assert error.value.status_code == 502
    assert "internet connection" in str(error.value)


@pytest.mark.live
def test_wrong_key_is_rejected_by_anthropic():
    with pytest.raises(KeyCheckError) as error:
        check_key("sk-ant-api03-this-key-is-not-real")
    assert error.value.status_code == 400
    assert "not accepted" in str(error.value)


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("CLAUDE_API_KEY"), reason="no CLAUDE_API_KEY in .env")
def test_real_key_is_accepted_by_anthropic():
    check_key(os.environ["CLAUDE_API_KEY"])  # must not raise
