import faulthandler
import traceback


def _log_path():
    try:
        from mogreen.app import app_dir

        return app_dir() / "errors.log"
    except Exception:  # noqa: BLE001
        return None


if __name__ == "__main__":
    path = _log_path()
    crash_file = None
    try:
        if path is not None:
            crash_file = open(path, "a", encoding="utf-8")
            faulthandler.enable(crash_file, all_threads=True)  # even a hard crash leaves its trace in errors.log
    except Exception:  # noqa: BLE001
        pass
    try:
        from mogreen.main import main

        main()
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001  write why Mo Green closed, then close
        if path is not None:
            try:
                with open(path, "a", encoding="utf-8") as f:
                    f.write("--- Mo Green closed because of an error:\n" + traceback.format_exc() + "\n")
            except OSError:
                pass
        raise
