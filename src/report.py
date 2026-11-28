"""Hand a publishing result to later workflow steps (used by the Telegram notice)."""
import os


def report(**values):
    path = os.getenv("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        for key, value in values.items():
            f.write(f"{key}={' '.join(str(value).split())[:300]}\n")


def run(main):
    """Run a publisher and record why it failed, then fail as before."""
    try:
        return main()
    except SystemExit as e:
        if e.code:
            report(error=e.code)
        raise
    except Exception as e:
        report(error=type(e).__name__)
        raise
