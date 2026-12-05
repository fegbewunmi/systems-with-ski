"""
Two different apps, one MCP server.

Each function below plays the part of a host: an AI application. The host
creates an MCP client, the client talks to exactly one server, and the server
is hotel_server.py, unchanged, both times.

No model is called here. Where a model would choose a tool, the choice is
written in, so the file runs without an API key and shows only the MCP part.

Run it:   python two_apps.py
"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

# How to start the server: as a separate program, talking over stdin/stdout.
SERVER = StdioServerParameters(command=sys.executable,
                               args=[str(Path(__file__).with_name("hotel_server.py"))])


def text_of(result):
    return " ".join(block.text for block in result.content if hasattr(block, "text"))


async def chat_app():
    """Host 1: a chat assistant on the hotel's website. It offers the model every tool."""
    log = {"host": "chat app"}
    async with Client(SERVER) as client:
        log["server"] = client.server_info.name
        log["protocol_version"] = client.protocol_version

        tools = (await client.list_tools()).tools                 # discovery
        log["tools_offered_to_model"] = [tool.name for tool in tools]
        log["schema_for_first_tool"] = tools[0].input_schema

        # Guest: "Can I get jollof rice sent up to room 12?"  A model would pick this call.
        result = await client.call_tool("order_room_service", {"room": 12, "item": "jollof rice"})
        log["tool_result"] = text_of(result)

        # A tool can fail in a way the model can read and recover from.
        result = await client.call_tool("order_room_service", {"room": 12, "item": "lobster"})
        log["failed_call"] = {"is_error": result.is_error, "message": text_of(result)}
    return log


async def kiosk_app():
    """Host 2: a touch-screen kiosk in the lobby. A different app, the same server.
    It decides for itself what to use: one tool only, plus the menu and the welcome prompt."""
    allowed = {"book_wake_up_call"}
    log = {"host": "lobby kiosk"}
    async with Client(SERVER) as client:
        log["server"] = client.server_info.name

        tools = (await client.list_tools()).tools
        log["tools_on_server"] = [tool.name for tool in tools]
        log["tools_offered_to_model"] = [tool.name for tool in tools if tool.name in allowed]

        # A resource is data. The app reads it and decides what to do with it (here: show it on screen).
        menu = await client.read_resource("hotel://menu")
        log["resource_hotel_menu"] = menu.contents[0].text

        # A prompt is a ready-made message template the user can pick.
        prompt = await client.get_prompt("welcome_note", {"guest_name": "Jay"})
        log["prompt_welcome_note"] = prompt.messages[0].content.text

        result = await client.call_tool("book_wake_up_call", {"room": 12, "time": "06:30"})
        log["tool_result"] = text_of(result)
    return log


async def main():
    logs = [await chat_app(), await kiosk_app()]
    for log in logs:
        print(f"\n=== {log['host']} ===")
        for key, value in log.items():
            if key != "host":
                shown = value if isinstance(value, str) else json.dumps(value)
                print(f"  {key}: {shown}")
    Path("demo_output.json").write_text(json.dumps(logs, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
