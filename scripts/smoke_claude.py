import asyncio, os
from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, ResultMessage

async def main():
    # If this key is set, Claude Code may bill the API instead of using your Pro plan.
    assert "ANTHROPIC_API_KEY" not in os.environ, "Unset ANTHROPIC_API_KEY first"
    options = ClaudeAgentOptions(
        system_prompt="Answer in one short sentence.",
        tools=[],      # the generator needs no tools
        max_turns=1,
    )
    async for message in query(prompt="Say hello.", options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if hasattr(block, "text"):
                    print(block.text)
        elif isinstance(message, ResultMessage):
            print("Result:", message.subtype)

asyncio.run(main())