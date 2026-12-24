# MCP

Assistants can inspect setup, recommend the next step, and work with the library through MCP. There is no in-app chat. The assistant talks to this server.

## HTTP (Bifrost and other remote clients)

The running server exposes Streamable HTTP at `/mcp`.

| Bifrost setting | Value |
|-----------------|-------|
| Connection type | HTTP |
| Connection URL | `http://<this-server>:8080/mcp` |
| Header auth | `Authorization: Bearer <api-key>` or `X-API-Key: <api-key>` |
| OAuth / Per-user OAuth | Leave client ID blank. Each person signs in with their OpenRecognition account. |

OAuth discovery lives at `/.well-known/oauth-authorization-server` and `/.well-known/oauth-protected-resource/mcp`. Dynamic client registration is `POST /register`. Sign-in uses PKCE.

Set **Application URL** in Settings when clients reach this server by a LAN name or HTTPS proxy. If Bifrost is on a private network, add this host to Bifrost's OAuth private network allowlist.

## Local command

Cursor, Claude Desktop, and similar apps can still run `openrecognition mcp` with `OPENRECOGNITION_API_URL` and `OPENRECOGNITION_API_KEY`. The Connections → MCP page copies that setup.
