import logging
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.handlers.message_handler import handle_incoming_text
from app.services.sheets import SheetsService
from app.services.whatsapp import (
    extract_incoming_messages,
    send_whatsapp_message,
    verify_webhook_signature,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="My Business Padi",
    description="WhatsApp Sales Tracker backed by Google Sheets & Meta Cloud API",
    version="1.0.0",
)

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
async def serve_homepage() -> FileResponse:
    """Serve the My Business Padi landing page."""
    return FileResponse(WEB_DIR / "index.html")

_sheets_service: SheetsService | None = None


def get_sheets_service(settings: Settings) -> SheetsService:
    global _sheets_service
    if _sheets_service is None:
        _sheets_service = SheetsService(settings)
    return _sheets_service


async def _process_and_reply(
    sender_number: str,
    sender_name: str,
    text: str,
    msg_type: str,
    settings: Settings,
) -> None:
    """Process an incoming WhatsApp message in the background and reply via Meta API."""
    try:
        if msg_type != "text" or not text.strip():
            reply = "Please send a text message (e.g. `sale 2 sneakers $120` or `help`)."
        else:
            sheets = get_sheets_service(settings)
            reply = await handle_incoming_text(
                text=text,
                sender_number=sender_number,
                sender_name=sender_name,
                settings=settings,
                sheets=sheets,
            )
        await send_whatsapp_message(to=sender_number, text=reply, settings=settings)
    except Exception as exc:
        logger.exception("Failed processing message from %s: %s", sender_number, exc)
        try:
            await send_whatsapp_message(
                to=sender_number,
                text="Something went wrong while accessing your sales sheet. Please try again.",
                settings=settings,
            )
        except Exception:
            pass


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok"}


@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> Response:
    """Meta WhatsApp Cloud API webhook verification endpoint."""
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        logger.info("Meta webhook verified successfully.")
        return Response(content=hub_challenge, media_type="text/plain", status_code=200)
    raise HTTPException(status_code=403, detail="Webhook verification failed")


@app.post("/webhook")
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    """Receive incoming WhatsApp messages from Meta Cloud API."""
    settings = get_settings()
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not verify_webhook_signature(raw_body, signature, settings.whatsapp_app_secret):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")

    payload = await request.json()
    incoming = extract_incoming_messages(payload)
    allowed = settings.allowed_numbers_set

    for msg in incoming:
        sender = msg["from_number"].lstrip("+")
        if allowed and sender not in allowed:
            logger.warning("Ignored message from unauthorized number: %s", sender)
            continue

        background_tasks.add_task(
            _process_and_reply,
            sender_number=msg["from_number"],
            sender_name=msg["sender_name"],
            text=msg["text"],
            msg_type=msg["msg_type"],
            settings=settings,
        )

    return {"status": "received"}
