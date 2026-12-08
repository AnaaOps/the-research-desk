"""Run the app and expose it on a public ngrok URL.  Usage: python run_public.py"""
import uvicorn

from app.config import settings

PORT = 8000

if __name__ == "__main__":
    try:
        from pyngrok import ngrok
    except ImportError:
        raise SystemExit("Install it first:  pip install pyngrok")
    if not settings.ngrok_authtoken:
        raise SystemExit("Add NGROK_AUTHTOKEN to backend/.env (from https://dashboard.ngrok.com).")
    ngrok.set_auth_token(settings.ngrok_authtoken)
    url = ngrok.connect(PORT, "http").public_url
    print("=" * 60)
    print("PUBLIC URL:", url)
    print("Anyone with this link can use the app and your API quota.")
    print("=" * 60)
    uvicorn.run("app.main:app", host="127.0.0.1", port=PORT)
