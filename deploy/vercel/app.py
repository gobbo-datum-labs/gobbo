# SPDX-License-Identifier: Apache-2.0
# Copyright Gobbo Datum Labs.

"""The Gobbo STAMP server for AI assistants, as Gobbo Datum Labs hosts it.

Public address: https://gobbo-stamp-mcp.vercel.app/mcp (read-only, no sign-in).

All of the server is in ``gobbo.mcp_server``. This file only hands it to the
host. ``requirements.txt`` names the SDK version served.
"""

from gobbo.mcp_server import create_http_app

# Vercel puts the caller's address in x-real-ip.
app = create_http_app(requests_per_minute=120, address_header="x-real-ip")
