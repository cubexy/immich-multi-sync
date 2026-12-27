import argparse
import logging
import os
from contextlib import suppress

import uvicorn

from immich_multi_sync import config
from immich_multi_sync.auth import reset_login
from immich_multi_sync.db import init_db
from immich_multi_sync.main import create_app
from immich_multi_sync.routes.events import close_streams

# Docker networks and proxies at home
TRUSTED_PROXIES = "127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"


class WebServer(uvicorn.Server):
    async def shutdown(self, sockets=None) -> None:
        close_streams(self.config.app)
        await super().shutdown(sockets)


def main() -> None:
    parser = argparse.ArgumentParser(prog="immich_multi_sync")
    parser.add_argument("command", nargs="?", choices=["serve", "reset-login"], default="serve")
    if parser.parse_args().command == "reset-login":
        init_db()
        reset_login()
        print("The login was removed. Open the web page to set it up again")
        return

    logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    settings = uvicorn.Config(
        create_app(),
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 8080)),
        log_level=config.LOG_LEVEL.lower(),
        server_header=False,
        forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", TRUSTED_PROXIES),
        timeout_graceful_shutdown=3,
    )
    with suppress(KeyboardInterrupt):
        WebServer(settings).run()


if __name__ == "__main__":
    main()
