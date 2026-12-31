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
    subparsers.add_parser("stepfun-login", help="Sign in to StepFun Studio and save the local session")
    subparsers.add_parser("youtube-auth", help="Authorize the free YouTube Data API upload scope")

    automate = subparsers.add_parser("automate", help="Generate and optionally publish a documentary")
    automate.add_argument("topic")
    automate.add_argument("--minutes", type=int, default=10)
    automate.add_argument("--privacy", choices=["public", "unlisted", "private"], default="public")
    automate.add_argument("--no-publish", action="store_true")
    args = parser.parse_args()

    if args.command == "serve":
        import uvicorn

        uvicorn.run("app.main:app", host=args.host, port=args.port)
    elif args.command == "init-db":
        init_db()
        print("Database initialized.")
    elif args.command == "stepfun-login":
        from .services.automation.stepfun_studio import login_to_stepfun_studio

        login_to_stepfun_studio()
        print("StepFun Studio session saved.")
    elif args.command == "youtube-auth":
        from .services.youtube import authorize_youtube

        print(json.dumps(authorize_youtube(), indent=2))
    elif args.command == "automate":
        from datetime import UTC, datetime

        from .database import SessionLocal
        from .models import AutomationJob
        from .services.automation.pipeline import run_automation

        db = SessionLocal()
        try:
            init_db()
            job = AutomationJob(
                topic=args.topic,
                target_minutes=args.minutes,
                language="English",
                privacy_status=args.privacy,
                auto_publish=not args.no_publish,
                status="running",
                current_step="Starting automatic pipeline",
            )
            db.add(job)
            db.commit()
            db.refresh(job)
            run_automation(db, job)
            print(json.dumps({"job_id": job.id, "status": job.status, "youtube_url": job.youtube_url}, indent=2))
        except Exception as exc:
            db.rollback()
            job = db.get(AutomationJob, locals().get("job").id) if "job" in locals() else None
            if job:
                job.status = "failed"
                job.error = str(exc)
                job.finished_at = datetime.now(UTC)
                db.commit()
            raise
        finally:
            db.close()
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
