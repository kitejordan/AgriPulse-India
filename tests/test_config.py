import pytest

from agripulse.config import ConfigError, Settings, load_dotenv


def test_defaults():
    s = Settings.from_env({})
    assert s.api_key == ""
    assert s.page_size == 1000
    assert s.endpoint.endswith("9ef84268-d588-465a-a308-a864a43d0070")
    assert not s.force_demo


def test_reads_environment():
    s = Settings.from_env(
        {
            "DATA_GOV_API_KEY": " k ",
            "AGRIPULSE_PAGE_SIZE": "250",
            "AGRIPULSE_FORCE_DEMO": "Yes",
            "AGRIPULSE_RESOURCE_ID": "abc",
        }
    )
    assert (s.api_key, s.page_size, s.force_demo) == ("k", 250, True)
    assert s.endpoint.endswith("/abc")


def test_relative_data_dir_is_anchored_to_the_project():
    s = Settings.from_env({"AGRIPULSE_DATA_DIR": "somewhere/else"})
    assert s.data_dir.is_absolute()
    assert s.data_dir.parts[-2:] == ("somewhere", "else")


@pytest.mark.parametrize("bad", ["0", "-5", "many"])
def test_bad_page_size_is_rejected(bad):
    with pytest.raises(ConfigError):
        Settings.from_env({"AGRIPULSE_PAGE_SIZE": bad})


def test_key_is_not_in_repr():
    assert "topsecret" not in repr(Settings(api_key="topsecret"))


def test_require_api_key():
    with pytest.raises(ConfigError):
        Settings().require_api_key()
    assert Settings(api_key="x").require_api_key() == "x"


def test_dotenv_loads_but_never_overrides(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nAP_TEST_A=1\nAP_TEST_B='two'\nAP_TEST_C=from_file\n", encoding="utf-8")
    monkeypatch.delenv("AP_TEST_A", raising=False)
    monkeypatch.delenv("AP_TEST_B", raising=False)
    monkeypatch.setenv("AP_TEST_C", "from_env")
    load_dotenv(env_file)
    import os

    assert (os.environ["AP_TEST_A"], os.environ["AP_TEST_B"], os.environ["AP_TEST_C"]) == (
        "1",
        "two",
        "from_env",
    )
    monkeypatch.delenv("AP_TEST_A")
    monkeypatch.delenv("AP_TEST_B")
