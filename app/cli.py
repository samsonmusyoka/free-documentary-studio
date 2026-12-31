import argparse
import json

from .database import init_db
from .policy import PAID_SERVICE_MESSAGE
from .services.production.hardware import detect_hardware


def main() -> None:
    parser = argparse.ArgumentParser(description="Free Documentary Studio")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve", help="Run the local dashboard and API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    subparsers.add_parser("init-db", help="Initialize the local SQLite database")
    subparsers.add_parser("doctor", help="Show free-only policy and local tool availability")
    args = parser.parse_args()

    if args.command == "serve":
        import uvicorn

        uvicorn.run("app.main:app", host=args.host, port=args.port)
    elif args.command == "init-db":
        init_db()
        print("Database initialized.")
    else:
        print(
            json.dumps(
                {
                    "mode": "FREE_ONLY",
                    "paid_service_message": PAID_SERVICE_MESSAGE,
                    "hardware": detect_hardware().__dict__,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
