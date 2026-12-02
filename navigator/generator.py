"""One Claude call through the Agent SDK (Pro login): no tools, one turn, pinned model."""
import asyncio
import os

from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ResultMessage, query

MODEL = "claude-sonnet-5-5"  # full ID, not an alias, so baseline and experiments are comparable


async def _call(system_prompt, user_message, model):
    options = ClaudeAgentOptions(
        system_prompt=system_prompt, tools=[], max_turns=1, model=model,
        setting_sources=[],  # don't load user/project settings or CLAUDE.md into the call
    )
    text, model_reported, result = [], None, None
    async for msg in query(prompt=user_message, options=options):
        if isinstance(msg, AssistantMessage):
            model_reported = model_reported or msg.model
            text += [b.text for b in msg.content if hasattr(b, "text")]
        elif isinstance(msg, ResultMessage):
            result = msg
    return text, model_reported, result


def generate(system_prompt, user_message, model=MODEL):
    """Returns dict: raw_output, model_reported, usage, cost_usd, duration_ms, error (None on success).
    Success = result.is_error is False AND the text is non-empty; `subtype` is never used."""
    assert "ANTHROPIC_API_KEY" not in os.environ, "Unset ANTHROPIC_API_KEY first (it would switch to paid API billing)"
    try:
        text, model_reported, r = asyncio.run(_call(system_prompt, user_message, model))
    except Exception as e:  # SDK/CLI failure (auth, bad model ID, ...)
        return dict(raw_output="", model_reported=None, usage=None, cost_usd=None, duration_ms=None,
                    error=f"{type(e).__name__}: {e}")
    if r is None:
        return dict(raw_output="".join(text), model_reported=model_reported, usage=None, cost_usd=None,
                    duration_ms=None, error="no result message received")
    raw = (r.result or "".join(text)).strip()
    error = None
    if r.is_error:
        error = f"is_error=True: {raw or r.errors or r.api_error_status}"
    elif not raw:
        error = "empty response text"
    reported = list(r.model_usage) if r.model_usage else [model_reported]
    return dict(raw_output=raw, model_reported=reported, usage=r.usage, cost_usd=r.total_cost_usd,
                duration_ms=r.duration_ms, error=error)
