"""
An MCP server for a small hotel's front desk.

It offers three kinds of things, which is everything an MCP server can offer:
  tools      things that can be done      (book a wake-up call, order room service)
  resources  data that can be read        (the room service menu)
  prompts    reusable message templates   (a welcome note for a guest)

Any MCP host can connect to it. This file knows nothing about which app is calling.

Run it on its own:   python hotel_server.py      (it waits for a client on stdin/stdout)
"""
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

mcp = MCPServer("Hotel front desk")

MENU = {"club sandwich": 14, "jollof rice": 16, "pot of tea": 5}
BOOKINGS = []     # what the tools have done so far (in memory, for the demo)


@mcp.tool()
def book_wake_up_call(room: int, time: str) -> str:
    """Book a wake-up call for a room. Time is 24-hour, like 06:30."""
    BOOKINGS.append(("wake-up", room, time))
    return f"Wake-up call booked for room {room} at {time}."


@mcp.tool()
def order_room_service(room: int, item: str) -> str:
    """Order one item from the room service menu to a room."""
    if item not in MENU:
        raise ToolError(f"'{item}' is not on the menu. Read hotel://menu to see what is.")
    BOOKINGS.append(("room-service", room, item))
    return f"{item} is on its way to room {room}. ${MENU[item]} added to the bill."


@mcp.resource("hotel://menu")
def menu() -> str:
    """The room service menu with prices."""
    return "\n".join(f"{item}: ${price}" for item, price in MENU.items())


@mcp.prompt()
def welcome_note(guest_name: str) -> str:
    """A short welcome note for a guest who has just checked in."""
    return (f"Write a two-sentence welcome note for {guest_name}, who has just checked in. "
            "Mention that room service is available until midnight.")


if __name__ == "__main__":
    mcp.run()          # stdio transport by default
