import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hunter.board import (
    LocalTicketStore,
    add_comment,
    authenticate,
    create_ticket,
    delete_ticket,
    list_tickets,
    update_ticket,
)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        store = LocalTicketStore(str(Path(tmp) / "tickets.json"))

        with patch.dict(
            os.environ,
            {
                "BOARD_PM_KEY": "pm-secret",
                "BOARD_DEV_KEY": "dev-secret",
                "TELEGRAM_BOT_TOKEN": "tok",
                "TELEGRAM_CHAT_ID": "7340791476",
                "DEV_TELEGRAM_CHAT_ID": "5313317316",
            },
        ):
            pm = authenticate("pm-secret")
            dev = authenticate("dev-secret")
            assert pm == {"role": "pm", "name": "Svetlana"}
            assert dev == {"role": "dev", "name": "Petar"}
            assert authenticate("wrong") is None

            sent = []
            with patch("hunter.board.send", side_effect=lambda t, c, m: sent.append((c, m))):
                created = create_ticket(
                    store,
                    pm,
                    {
                        "type": "bug",
                        "title": "Unfurnished apartment slipped through",
                        "description": "This one is empty.",
                        "listing_url": "https://www.4zida.rs/test",
                        "priority": 1,
                    },
                )
                assert created["id"] == 101
                assert created["state"] == "new"
                assert len(sent) == 1 and sent[0][0] == "5313317316"
                assert "?k=dev-secret&ticket=101" in sent[0][1]

                # PM can drag/move tickets too -> pings Dev
                moved = update_ticket(store, pm, 101, {"state": "active"})
                assert moved["state"] == "active"
                assert len(sent) == 2 and sent[1][0] == "5313317316"

                # Dev updates category and moves to Resolved -> pings PM
                updated = update_ticket(store, dev, 101, {"state": "resolved", "type": "nitpick"})
                assert updated["state"] == "resolved"
                assert updated["type"] == "nitpick"
                assert len(sent) == 3 and sent[2][0] == "7340791476"
                assert "?k=pm-secret&ticket=101" in sent[2][1]

                # PM comments -> pings Dev
                commented = add_comment(store, pm, 101, {"body": "Looks good now"})
                assert len(commented["comments"]) == 1
                assert len(sent) == 4 and sent[3][0] == "5313317316"

                # PM reopens to New -> pings Dev
                reopened = update_ticket(store, pm, 101, {"state": "new"})
                assert reopened["state"] == "new"
                assert len(sent) == 5 and sent[4][0] == "5313317316"

                # Demo tickets never send Telegram pings on move/comment
                demo = create_ticket(store, dev, {"title": "Demo card", "demo": True, "state": "active"})
                update_ticket(store, dev, demo["id"], {"state": "resolved"})
                add_comment(store, dev, demo["id"], {"body": "Silent test comment"})
                assert len(sent) == 5
                delete_ticket(store, dev, demo["id"])

                # Reject unsafe URL schemes
                try:
                    create_ticket(store, pm, {"title": "Bad url", "listing_url": "javascript:alert(1)"})
                    assert False, "expected ValueError"
                except ValueError:
                    pass

                # Only Dev can delete
                try:
                    delete_ticket(store, pm, 101)
                    assert False, "expected PermissionError"
                except PermissionError:
                    pass
                delete_ticket(store, dev, 101)
                assert list_tickets(store) == []

    print("ok")


if __name__ == "__main__":
    main()
