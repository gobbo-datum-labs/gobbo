# Hosting the Gobbo STAMP server for AI

Gobbo Datum Labs runs the server for everyone at

```
https://gobbo-stamp-mcp.vercel.app/mcp
```

It is read-only and needs no sign-in. This folder is everything that is
deployed: three files.

| File | What it is |
|---|---|
| `app.py` | Hands `gobbo.mcp_server.create_http_app()` to the host |
| `requirements.txt` | The Gobbo SDK version served |
| `vercel.json` | The longest one request may take (30 seconds) |

The server keeps no session. Each request stands alone and is answered with
JSON, so it runs as one serverless function that costs nothing while nobody
is asking. It answers POST only; any other method on `/mcp` gets 405, so no
connection is held open. One address may send 120 requests a minute; more get
429 with the seconds to wait.

## Host your own copy

Any host that runs a Python ASGI app works. On Vercel: create a project with
the Python preset and deploy this folder. Elsewhere:

```sh
pip install -r requirements.txt uvicorn
uvicorn app:app --host 0.0.0.0 --port 8080
```

`GOBBO_API_URL` names the STAMP collection that `get_stamps` reads (default
`https://gobbodatumlabs.com`).

## Check a server

```sh
pip install "gobbo[mcp]"
python tools/check_hosted_server.py                      # the hosted server
python tools/check_hosted_server.py http://127.0.0.1:8080/mcp
```

It connects the way an assistant does, lists the tools, finds a Gobbo Voxel
and reads public STAMPs, and exits with an error if any step fails.
