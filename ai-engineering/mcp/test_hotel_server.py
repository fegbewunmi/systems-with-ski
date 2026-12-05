"""Tests that talk to the server through a real MCP client, in memory.
python -m unittest test_hotel_server"""
import unittest

from mcp import Client

import hotel_server
from two_apps import text_of


class HotelServerTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        hotel_server.BOOKINGS.clear()

    async def test_lists_two_tools_with_schemas(self):
        async with Client(hotel_server.mcp) as client:
            tools = (await client.list_tools()).tools
        self.assertEqual([t.name for t in tools], ["book_wake_up_call", "order_room_service"])
        self.assertEqual(tools[0].input_schema["required"], ["room", "time"])

    async def test_calling_a_tool_does_the_work(self):
        async with Client(hotel_server.mcp) as client:
            result = await client.call_tool("book_wake_up_call", {"room": 12, "time": "06:30"})
        self.assertFalse(result.is_error)
        self.assertIn("room 12 at 06:30", text_of(result))
        self.assertEqual(hotel_server.BOOKINGS, [("wake-up", 12, "06:30")])

    async def test_a_bad_order_comes_back_as_a_readable_error(self):
        async with Client(hotel_server.mcp) as client:
            result = await client.call_tool("order_room_service", {"room": 12, "item": "lobster"})
        self.assertTrue(result.is_error)
        self.assertIn("not on the menu", text_of(result))
        self.assertEqual(hotel_server.BOOKINGS, [])

    async def test_the_menu_is_a_resource(self):
        async with Client(hotel_server.mcp) as client:
            listed = (await client.list_resources()).resources
            menu = await client.read_resource("hotel://menu")
        self.assertEqual([str(r.uri) for r in listed], ["hotel://menu"])
        self.assertIn("jollof rice: $16", menu.contents[0].text)

    async def test_the_welcome_note_is_a_prompt(self):
        async with Client(hotel_server.mcp) as client:
            listed = (await client.list_prompts()).prompts
            prompt = await client.get_prompt("welcome_note", {"guest_name": "Jay"})
        self.assertEqual([p.name for p in listed], ["welcome_note"])
        self.assertIn("Jay", prompt.messages[0].content.text)

    async def test_two_clients_can_use_the_same_server(self):
        async with Client(hotel_server.mcp) as one, Client(hotel_server.mcp) as two:
            await one.call_tool("book_wake_up_call", {"room": 1, "time": "07:00"})
            await two.call_tool("order_room_service", {"room": 2, "item": "pot of tea"})
        self.assertEqual(len(hotel_server.BOOKINGS), 2)

    async def test_speaks_the_current_protocol_version(self):
        async with Client(hotel_server.mcp) as client:
            self.assertEqual(client.protocol_version, "2026-07-28")


if __name__ == "__main__":
    unittest.main()
