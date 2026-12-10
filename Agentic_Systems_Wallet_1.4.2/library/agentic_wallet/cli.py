"""One-time destination configuration; never installs a hidden capture startup hook."""
import argparse
import json


def main():
    parser = argparse.ArgumentParser(prog="agentic-wallet")
    commands = parser.add_subparsers(dest="command", required=True)
    config = commands.add_parser("configure")
    config.add_argument("--s3", required=True)
    config.add_argument("--timezone", default="America/Mexico_City")
    commands.add_parser("doctor")
    monitor=commands.add_parser("monitor")
    monitor.add_argument("--port",type=int,default=8767)
    monitor.add_argument("--base-url")
    args = parser.parse_args()
    if args.command == "configure":
        from . import configure
        print(configure(s3=args.s3, timezone=args.timezone))
    elif args.command == "monitor":
        from . import open
        handle=open().monitor(port=args.port,base_url=args.base_url)
        handle.show()
        try:handle._process.wait()
        except KeyboardInterrupt:pass
        finally:handle.stop()
    else:
        from . import open
        print(json.dumps(open().status().to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
