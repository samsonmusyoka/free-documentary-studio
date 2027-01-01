from backend import _configure_logging, _uvicorn_config


def test_desktop_logging_does_not_require_console(tmp_path):
    _configure_logging(tmp_path)
    assert (tmp_path / "desktop.log").is_file()


def test_uvicorn_desktop_config_disables_console_formatter():
    config = _uvicorn_config(object(), 8000)
    assert config.log_config is None
    assert config.access_log is False
