import os
import subprocess
import sys

import pytest


VALID_SETTINGS = {
    "SECRET_KEY": "test-secret",
    "mongo_url": "mongodb://localhost:27017",
    "local_inference_url": "http://localhost:8080",
    "inference_api_key": "test-key",
}


def start_app(settings):
    setting_names = {name.lower() for name in (*VALID_SETTINGS, "EPMS_DUMMY_PARSING")}
    env = {name: value for name, value in os.environ.items() if name.lower() not in setting_names}
    env.update(settings)
    return subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "import dotenv; dotenv.load_dotenv = lambda *args, **kwargs: False; "
            "from epms import create_app; create_app()",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize(
    "name,value",
    [
        ("SECRET_KEY", None),
        ("SECRET_KEY", "   "),
        ("mongo_url", None),
        ("mongo_url", "mongodb://"),
        ("mongo_url", "mongodb://host:99999"),
        ("mongo_url", "mongodb://user:sensitive-value@host:bad"),
        ("mongo_url", "mongodb://bad host"),
        ("mongo_url", "mongodb://localhost/?unknownOption=x"),
        ("local_inference_url", None),
        ("local_inference_url", "ftp://localhost"),
        ("local_inference_url", "http://localhost:bad"),
        ("local_inference_url", "http://localhost/?token=sensitive-value"),
        ("inference_api_key", None),
        ("inference_api_key", "  "),
    ],
)
def test_invalid_settings_fail_on_startup(name, value):
    settings = VALID_SETTINGS.copy()
    if value is None:
        settings.pop(name)
    else:
        settings[name] = value

    result = start_app(settings)

    assert result.returncode != 0
    assert f"RuntimeError: {name}" in result.stderr
    assert "sensitive-value" not in result.stderr


@pytest.mark.parametrize("mongo_url", ["mongodb://localhost:27017", "mongodb+srv://example.invalid"])
def test_valid_settings_start_without_connecting_to_services(mongo_url):
    settings = {**VALID_SETTINGS, "mongo_url": mongo_url}
    assert start_app(settings).returncode == 0


def test_dummy_parsing_does_not_require_inference_settings():
    settings = {
        "SECRET_KEY": VALID_SETTINGS["SECRET_KEY"],
        "mongo_url": VALID_SETTINGS["mongo_url"],
        "EPMS_DUMMY_PARSING": "1",
    }
    assert start_app(settings).returncode == 0


def test_app_clients_use_each_apps_configuration(monkeypatch):
    from epms import create_app
    from epms.services import llm_client

    class FakeClient:
        def __init__(self, base_url, api_key):
            self.base_url = base_url
            self.api_key = api_key

        def close(self):
            pass

    class FirstConfig:
        SECRET_KEY = "first"
        MONGO_URL = "mongodb://localhost:27017"
        DUMMY_PARSING = True

    class SecondConfig:
        SECRET_KEY = "second"
        MONGO_URL = "mongodb://localhost:27018"
        DUMMY_PARSING = False
        LOCAL_INFERENCE_URL = "http://localhost:9000"
        INFERENCE_API_KEY = "second-key"

    monkeypatch.setattr(llm_client, "OpenAI", FakeClient)
    first = create_app(FirstConfig)
    second = create_app(SecondConfig)
    try:
        assert first.extensions["mongo_client"] is not second.extensions["mongo_client"]
        assert first.extensions["llm_client"] is None
        assert second.extensions["llm_client"].base_url == "http://localhost:9000/v1"
        assert second.extensions["llm_client"].api_key == "second-key"
    finally:
        first.extensions["mongo_client"].close()
        second.extensions["mongo_client"].close()
