import logging
import os
import sys

from excel_service import BASE_DATA_DIR
from loan_reminder_service import get_loan_reminders


def main():
    if os.name != "nt":
        raise RuntimeError("Windows desktop loan reminders are supported only on Windows.")

    os.makedirs(BASE_DATA_DIR, exist_ok=True)
    logger = logging.getLogger(__name__)
    handler = logging.FileHandler(
        os.path.join(BASE_DATA_DIR, "loan_reminder_worker.log"),
        encoding="utf-8",
    )
    handler.setLevel(logging.ERROR)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.ERROR)

    try:
        from winotify import Notification

        result = get_loan_reminders(lead_days=7)
        for reminder in result["reminders"]:
            days = reminder["days_until_due"]
            if days < 0:
                due_text = f"Overdue by {abs(days)} day(s)"
            elif days == 0:
                due_text = "Due today"
            else:
                due_text = f"Due in {days} day(s)"
            message = (
                f"{reminder['loan_type']} - {reminder['lender']}\n"
                f"{due_text} ({reminder['due_date']})"
            )
            Notification(
                app_id="Personal Finance Tracker",
                title=f"Loan payment reminder: {reminder['record_no']}",
                msg=message,
                duration="long",
            ).show()
    except Exception:
        logger.exception("Could not send scheduled loan reminders.")
        raise
    finally:
        logger.removeHandler(handler)
        handler.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Loan reminder worker failed: {error}", file=sys.stderr)
        raise
