import pytest

from services.api.settings import Settings


def test_local_defaults_and_isolated_demo():
    assert Settings.read({}).poll_seconds == 600
    assert Settings.read({"RESQ_POLL_SECONDS": "5"}).poll_seconds == 300
    assert Settings.read(
        {"RESQ_HOSTED": "1", "RESQ_ORIGIN": "https://testserver"}
    ).hosted
    config = Settings.read(
        {
            "RESQ_FIREBASE_PROJECT": "demo-resq",
            "RESQ_APP_CHECK": "required",
            "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099",
            "FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080",
        }
    )
    assert config.app_check


@pytest.mark.parametrize(
    "overrides",
    [
        {"RESQ_HOSTED": "yes"},
        {"RESQ_APP_CHECK": "require"},
        {"RESQ_APP_CHECK": "required"},
        {"RESQ_POLL_SECONDS": "5m"},
        {"RESQ_OFFLINE": "false"},
        {"RESQ_ENV": "production"},
        {"RESQ_ORIGIN": "https://example.org/wrong"},
        {"RESQ_ORIGIN": "http://example.org"},
        {"RESQ_ORIGIN": "https://example.org:70000"},
        {"RESQ_OIDC_CLIENT": "example"},
        {
            "RESQ_FIREBASE_PROJECT": "real-project",
            "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099",
        },
        {
            "RESQ_FIREBASE_PROJECT": "demo-resq",
            "FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080",
        },
        {
            "RESQ_HOSTED": "1",
            "RESQ_ORIGIN": "https://testserver",
            "RESQ_FIREBASE_PROJECT": "real-project",
        },
        {
            "RESQ_HOSTED": "1",
            "RESQ_ORIGIN": "https://testserver",
            "RESQ_ROUTINE_TEST_HANDLE": "example",
        },
    ],
)
def test_fail_closed(overrides):
    with pytest.raises(RuntimeError):
        Settings.read(overrides)
