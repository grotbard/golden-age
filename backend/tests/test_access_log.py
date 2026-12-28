"""What the server's own list of requests keeps, with the real server."""

import asyncio
import logging

import httpx
import uvicorn

from app.main import app


async def test_the_return_from_google_is_logged_without_its_code(client):
    lines = []

    class Keep(logging.Handler):
        def emit(self, record):
            lines.append(record.getMessage())
    server = uvicorn.Server(uvicorn.Config(app, port=0, lifespan="off"))
    keep = Keep()
    access = logging.getLogger("uvicorn.access")
    access.addHandler(keep)
    running = asyncio.create_task(server.serve())
    try:
        while not server.started:
            assert not running.done()
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as browser:
            for address in ("/api/auth/google/callback?code=SECRET&state=SECRET&hd=example.com", "/api/auth/google/%63allback?code=SECRET", "/api/health?from=test"):
                await browser.get(address)
    finally:
        server.should_exit = True
        await running
        access.removeHandler(keep)
    assert len(lines) == 3
    assert all('"GET /api/auth/google/callback HTTP/1.1" 3' in line for line in lines[:2])
    assert "SECRET" not in str(lines) and "example.com" not in str(lines)
    # Other addresses stay whole: a fault is found by them.
    assert "/api/health?from=test" in lines[2]
