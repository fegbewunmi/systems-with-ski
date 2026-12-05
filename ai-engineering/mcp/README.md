# MCP: how the Model Context Protocol works

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisite: [Tool calling](../tool-calling/)

## What you will learn

- What problem MCP solves, and why it is compared to a universal adapter.
- The three roles: host, client and server.
- The three kinds of things a server can offer: tools, resources and prompts.
- How MCP relates to tool calling.
- What MCP leaves to you, and when you don't need it.

## The idea

Jay checks into a hotel abroad and his charger doesn't fit the wall. The front desk has an
adapter for his phone and that wall, a different one for his laptop, another for the
bathroom socket. Four hundred adapters later, his phone is dead. One universal adapter would
have done it.

AI apps have the same problem. A model is only useful when the app around it can reach
things: a calendar, files, a booking system. Without a standard, every app builds its own
connection to every service.

The **Model Context Protocol (MCP)** is the standard. A service is wrapped once as an MCP
server, and any app that speaks MCP can use it.

Three roles:

- **Host**: the AI application you use (a chat app, a code editor, a kiosk). It holds the
  model and the conversation.
- **Client**: a connector inside the host. The host creates one client per server, and each
  client talks to exactly one server.
- **Server**: a program that offers something to hosts.

A server can offer three kinds of things:

| | What it is | Who usually decides to use it | In this example |
| --- | --- | --- | --- |
| **Tools** | operations that can be called | the model | `book_wake_up_call`, `order_room_service` |
| **Resources** | data that can be read | the application | `hotel://menu` |
| **Prompts** | reusable message templates | the user | `welcome_note` |

The host decides what actually reaches the model. It can offer every tool, filter them, or
look tools up only when they are needed.

## The example

`hotel_server.py` is an MCP server for a hotel front desk, about 50 lines. `two_apps.py`
plays two different hosts that connect to it: a chat app and a lobby kiosk.

```bash
pip install -r requirements.txt     # the official MCP Python SDK, version 2 or later
python3 two_apps.py                 # starts the server twice, once per app
python3 -m unittest -v              # 7 tests
```

No model and no API key are involved. Where a model would choose a tool, the choice is written
into the script, so what you see is only the MCP part.

Output from a real run:

```
=== chat app ===
  server: Hotel front desk
  protocol_version: 2026-07-28
  tools_offered_to_model: ["book_wake_up_call", "order_room_service"]
  schema_for_first_tool: {"type": "object", "properties": {"room": {"title": "Room", "type": "integer"}, "time": {"title": "Time", "type": "string"}}, "required": ["room", "time"], ...}
  tool_result: jollof rice is on its way to room 12. $16 added to the bill.
  failed_call: {"is_error": true, "message": "Error executing tool order_room_service: 'lobster' is not on the menu. Read hotel://menu to see what is."}

=== lobby kiosk ===
  server: Hotel front desk
  tools_on_server: ["book_wake_up_call", "order_room_service"]
  tools_offered_to_model: ["book_wake_up_call"]
  resource_hotel_menu: club sandwich: $14
jollof rice: $16
pot of tea: $5
  prompt_welcome_note: Write a two-sentence welcome note for Jay, who has just checked in. Mention that room service is available until midnight.
  tool_result: Wake-up call booked for room 12 at 06:30.
```

What to notice:

- **The server knows nothing about its callers.** `hotel_server.py` is the same file for both
  apps. Neither app contains any hotel code.
- **Discovery.** Each app asks the server what it has (`list_tools`) and gets back names,
  descriptions and a schema for the arguments. That schema was generated from the Python
  function's type hints.
- **The host filters.** The kiosk sees two tools on the server and offers the model one.
  Connecting a server does not mean its whole tool list lands in front of the model.
- **Resources and prompts are not tools.** The kiosk reads the menu itself and fetches the
  welcome template itself. No model asked for either.
- **Errors come back as results.** Ordering lobster returns `is_error: true` with a message a
  model could read and act on.

## MCP and tool calling

They are different layers and they work together.

- **Tool calling** is how a model asks for something to be done: it outputs a tool name and
  arguments, and the application runs it.
- **MCP** is how the application finds out which tools exist and reaches them.

The model asks. The host passes the request through its client to the server. The server does
the work and the result travels back the same way.

## Trade-offs

- **MCP standardizes the connection, and that is all.** On its own it does not decide who is
  logged in (authentication), what they are allowed to do (authorization), whether a server
  and its tools deserve trust, or whether both sides support the same features. The
  specification says hosts should get the user's consent before calling tools and should keep
  a person in the loop. Building that is the host's job.
- **A server is one more thing to run.** It is a separate program with its own failures,
  updates and security surface.
- **Reuse is the benefit, so no reuse means little benefit.** One app calling one function
  you wrote yourself is simpler as a plain function call. MCP earns its place when tools are
  shared between apps or built by someone else.
- **"Fifteen becomes five" is a picture.** Three apps times five services is fifteen pairings,
  and five servers can cover them. Real projects still have work on the app side.

## Try it

1. Add a third tool, `late_checkout(room: int)`, to the server. Run `two_apps.py` again
   without touching it. Which app offers the new tool to the model, and why?
2. Add `"order_room_service"` to the kiosk's `allowed` set and order a pot of tea from it.
3. Order something that isn't on the menu and look at the error the client receives.

## Later topics

Remote servers over HTTP, authorization, and connecting a server to a real model.

Checked against the MCP specification revision 2026-07-28 and version 2.3.0 of the Python SDK.
