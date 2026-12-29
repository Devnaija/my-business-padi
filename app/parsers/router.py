from app.config import Settings
from app.models import IntentType, ParsedMessage
from app.parsers.command_parser import parse_command
from app.parsers.llm_parser import parse_with_llm


async def parse_message(text: str, settings: Settings) -> ParsedMessage:
    """
    Parse incoming text using deterministic commands first,
    falling back to Gemini natural-language parsing if configured.
    """
    cmd_result = parse_command(text)
    if cmd_result.intent != IntentType.UNKNOWN:
        return cmd_result

    llm_result = await parse_with_llm(text, settings)
    if llm_result is not None:
        return llm_result

    return ParsedMessage(intent=IntentType.UNKNOWN, source="command")
