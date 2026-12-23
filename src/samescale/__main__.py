import argparse
import os
from getpass import getpass
from pathlib import Path

import uvicorn

from .server import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="SameScale Studio")
    parser.add_argument("--port", type=int, default=48715)
    parser.add_argument("--private", action="store_true", help="Prompt for a local operator token")
    opts = parser.parse_args()
    policy = os.getenv("SAMESCALE_POLICY")
    secret = (
        getpass("本机口令 · 至少 32 位随机英数字 ")
        if opts.private
        else os.getenv("SAMESCALE_TOKEN", "")
    )
    if opts.private and not secret:
        parser.error("口令不能为空")
    home = Path(os.getenv("SAMESCALE_HOME", "~/.local/share/samescale")).expanduser()
    app = create_app(opts.port, home, secret, Path(policy) if policy else None)
    uvicorn.run(app, host="127.0.0.1", port=opts.port, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
