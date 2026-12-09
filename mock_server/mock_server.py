"""Mock social media server for Playwright agent testing."""

from datetime import datetime, timezone
import html
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

app = FastAPI(title="Mock Social Server", version="1.0.0")

# In-memory store for posted tweets
_posted_tweets: list[dict[str, Any]] = []


@app.get("/health")
async def health() -> dict[str, str]:
    """Healthcheck endpoint for Docker Compose."""
    return {"status": "healthy"}


@app.get("/login", response_class=HTMLResponse)
async def login_page() -> str:
    """Render the mock login page with required DOM element IDs."""
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Mock Social - Login</title>
</head>
<body>
  <h1>Mock Social Login</h1>
  <form id="login-form" action="/api/login" method="post">
    <div>
      <label for="username">Username</label>
      <input id="username" name="username" type="text" required />
    </div>
    <div>
      <label for="password">Password</label>
      <input id="password" name="password" type="password" required />
    </div>
    <button id="login-btn" type="submit">Log In</button>
  </form>
</body>
</html>"""


@app.post("/api/login")
async def api_login(
    username: str = Form(...),
    password: str = Form(...),
) -> RedirectResponse:
    """Authenticate mock user, set session cookie, and redirect to compose."""
    if not username.strip() or not password.strip():
        return RedirectResponse(url="/login?error=invalid", status_code=303)

    response = RedirectResponse(url="/compose/tweet", status_code=303)
    response.set_cookie(
        key="mock_session",
        value=f"session-{username.strip()}",
        httponly=True,
        samesite="lax",
    )
    return response


@app.get("/compose/tweet", response_class=HTMLResponse)
async def compose_tweet_page() -> str:
    """Render the tweet composition page with required DOM element IDs."""
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Mock Social - Compose Tweet</title>
</head>
<body>
  <h1>Compose Post</h1>
  <form id="tweet-form" action="/api/tweet" method="post">
    <div>
      <label for="tweet-text">Tweet Text</label>
      <textarea id="tweet-text" name="tweet_text" rows="4" cols="50" required></textarea>
    </div>
    <button id="post-btn" type="submit">Post</button>
  </form>
</body>
</html>"""


@app.post("/api/tweet", response_class=HTMLResponse)
async def api_tweet(request: Request) -> HTMLResponse:
    """Store a posted tweet from form or JSON payload and return confirmation."""
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            body = await request.json()
        except ValueError:
            return HTMLResponse(
                content="<html><body><p id='post-error'>Invalid JSON payload</p></body></html>",
                status_code=400,
            )
        if not isinstance(body, dict):
            return HTMLResponse(
                content="<html><body><p id='post-error'>JSON payload must be an object</p></body></html>",
                status_code=400,
            )
        tweet_text = str(body.get("tweet_text", "")).strip()
    else:
        form_data = await request.form()
        tweet_text = str(form_data.get("tweet_text", "")).strip()

    if not tweet_text:
        return HTMLResponse(
            content="<html><body><p id='post-error'>Empty tweet text</p></body></html>",
            status_code=400,
        )

    entry = {
        "id": len(_posted_tweets) + 1,
        "tweet_text": tweet_text,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _posted_tweets.append(entry)

    safe_text = html.escape(tweet_text)
    return HTMLResponse(
        content=(
            "<!DOCTYPE html><html><head><title>Posted</title></head><body>"
            "<div id='post-success'>Tweet posted successfully!</div>"
            f"<p id='posted-content'>{safe_text}</p>"
            "<a href='/compose/tweet'>Compose another</a>"
            "</body></html>"
        ),
        status_code=200,
    )


@app.post("/api/internal/reset")
async def reset_tweets() -> JSONResponse:
    """Clear the in-memory tweet store for test isolation."""
    _posted_tweets.clear()
    return JSONResponse(content={"status": "reset", "count": 0}, status_code=200)


@app.get("/api/tweets")
async def list_tweets() -> JSONResponse:
    """Return all stored tweets as JSON."""
    return JSONResponse(
        content={"tweets": _posted_tweets, "count": len(_posted_tweets)},
        status_code=200,
    )
