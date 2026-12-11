from creator_app.platform_support import is_termux


def test_detects_android_python_platform() -> None:
    assert is_termux({}, sys_platform="android") is True


def test_detects_termux_prefix() -> None:
    assert is_termux({"PREFIX": "/data/data/com.termux/files/usr"}) is True


def test_detects_termux_version_marker() -> None:
    assert is_termux({"TERMUX_VERSION": "0.118.0"}) is True


def test_does_not_misclassify_regular_linux() -> None:
    assert is_termux({"PREFIX": "/usr"}, sys_platform="linux") is False