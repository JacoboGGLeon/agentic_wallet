"""Configure storage, inspect a read-only handle or launch the local monitor."""
import argparse
import json
from zoneinfo import ZoneInfoNotFoundError

from botocore.exceptions import BotoCoreError, ClientError


def main():
    parser = argparse.ArgumentParser(prog="agentic-wallet", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    config = commands.add_parser("configure", help="Save one storage destination and timezone")
    destination = config.add_mutually_exclusive_group(required=True)
    destination.add_argument("--s3", help="Authorized s3://bucket/prefix/ without credentials")
    destination.add_argument("--path", help="Local storage directory")
    config.add_argument("--timezone", default="America/Mexico_City", help="IANA timezone, e.g. UTC")
    commands.add_parser("doctor", help="Print read-only status as JSON. S3 may query AWS identity.")
    monitor = commands.add_parser("monitor", help="Serve the read-only dashboard on loopback")
    monitor.add_argument("--port", type=int, default=8767, help="Local port from 1024 to 65535")
    monitor.add_argument("--base-url", help="Jupyter base path or HTTPS URL without credentials")
    args = parser.parse_args()
    # Exceptions may contain user input, credential provider details or signed URLs.
    try:
        if args.command == "configure":
            from . import configure
            destination = {"s3": args.s3} if args.s3 is not None else {"path": args.path}
            print(configure(**destination, timezone=args.timezone))
            return
        from . import open
        wallet = open()
    except (BotoCoreError, ClientError):
        parser.exit(1, "agentic-wallet: check the AWS session and storage permissions.\n")
    except (ValueError, OSError, ZoneInfoNotFoundError):
        parser.exit(1, "agentic-wallet: check the storage destination and timezone with configure.\n")

    if args.command == "doctor":
        print(json.dumps(wallet.status().to_dict(), ensure_ascii=False, indent=2))
        return
    try:
        handle = wallet.monitor(port=args.port, base_url=args.base_url)
    except (ValueError, OSError, RuntimeError):
        parser.exit(1, "agentic-wallet: check the monitor extra, port and Jupyter base URL.\n")
    try:
        handle.show()
        handle._process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        handle.stop()


if __name__ == "__main__":
    main()
