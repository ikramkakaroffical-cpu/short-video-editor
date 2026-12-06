from app.key_store import KeyStore, mask_key


def test_load_returns_none_when_nothing_saved(tmp_path):
    assert KeyStore(tmp_path / "api_key.json").load() is None


def test_save_then_load_returns_the_key(tmp_path):
    store = KeyStore(tmp_path / "api_key.json")
    store.save("sk-ant-test-1234")
    assert store.load() == "sk-ant-test-1234"


def test_save_creates_missing_data_folder(tmp_path):
    store = KeyStore(tmp_path / "data" / "api_key.json")
    store.save("sk-ant-test-1234")
    assert store.load() == "sk-ant-test-1234"


def test_save_replaces_old_key_and_leaves_no_temp_file(tmp_path):
    store = KeyStore(tmp_path / "api_key.json")
    store.save("old-key")
    store.save("new-key")
    assert store.load() == "new-key"
    assert [p.name for p in tmp_path.iterdir()] == ["api_key.json"]


def test_key_survives_a_new_store_object(tmp_path):
    """Like restarting the app: the key is read back from disk."""
    KeyStore(tmp_path / "api_key.json").save("sk-ant-test-1234")
    assert KeyStore(tmp_path / "api_key.json").load() == "sk-ant-test-1234"


def test_delete_removes_the_key(tmp_path):
    store = KeyStore(tmp_path / "api_key.json")
    store.save("sk-ant-test-1234")
    store.delete()
    assert store.load() is None


def test_delete_when_nothing_saved_does_not_fail(tmp_path):
    KeyStore(tmp_path / "api_key.json").delete()


def test_broken_file_is_treated_as_no_key(tmp_path):
    path = tmp_path / "api_key.json"
    path.write_text("not json at all")
    assert KeyStore(path).load() is None


def test_file_with_wrong_shape_is_treated_as_no_key(tmp_path):
    path = tmp_path / "api_key.json"
    path.write_text('["a list", "not an object"]')
    assert KeyStore(path).load() is None


def test_unreadable_key_path_is_treated_as_no_key(tmp_path):
    """E.g. api_key.json is locked or is a folder: report 'no key', don't crash."""
    path = tmp_path / "api_key.json"
    path.mkdir()
    assert KeyStore(path).load() is None


def test_mask_key_shows_only_last_four_characters():
    assert mask_key("sk-ant-secret-a1B2") == "…a1B2"
