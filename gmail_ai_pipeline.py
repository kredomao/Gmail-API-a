#!/usr/bin/env python3
"""
gmail_ai_pipeline.py

Usage examples:
  # 受信メールを取得して翻訳(ja)＋要約(ja)を表示（最新3件）
  python gmail_ai_pipeline.py summarize --max 3 --translate-to ja

  # 送信メールを翻訳(en)して送信
  python gmail_ai_pipeline.py send --to receiver@example.com --subject "件名" --body "本文" --translate-to en

Requirements:
  pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib openai
Place your Google OAuth client credentials as credentials.json in the same folder.
Set OPENAI_API_KEY environment variable.
"""

import os
import argparse
import base64
import json
import re
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from openai import OpenAI
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from slack_sdk.webhook import WebhookClient

# ---------- CONFIG ----------
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"
# We need both read access and send access
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-3.5-turbo")  # change to gpt-4 if available
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Please set OPENAI_API_KEY env var (export OPENAI_API_KEY=sk-...)")
client = OpenAI(api_key=OPENAI_API_KEY)

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")  # Optional: https://hooks.slack.com/services/YOUR/WEBHOOK/URL
# ----------------------------

# ------ Gmail auth helper ------
def get_gmail_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    # If no (valid) creds, run local server to get them
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                raise FileNotFoundError(f"{CREDENTIALS_FILE} not found. Create OAuth client in Google Cloud Console.")
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        # Save the credentials for next run
        with open(TOKEN_FILE, "w", encoding="utf-8") as tf:
            tf.write(creds.to_json())
    service = build("gmail", "v1", credentials=creds)
    return service

# ------ Email body extraction ------
def _get_text_from_parts(parts):
    """Recursively walk parts and return first reasonable text/plain, or html fallback."""
    text = ""
    for part in parts:
        mime = part.get("mimeType", "")
        body = part.get("body", {})
        data = body.get("data")
        if data and mime == "text/plain":
            try:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            except Exception:
                pass
        # nested parts
        if part.get("parts"):
            nested = _get_text_from_parts(part["parts"])
            if nested:
                return nested
        # html fallback
        if data and mime == "text/html" and not text:
            try:
                text = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            except Exception:
                pass
    return text

def extract_message_body(message):
    payload = message.get("payload", {})
    # If payload has parts
    parts = payload.get("parts")
    if parts:
        text = _get_text_from_parts(parts)
    else:
        # payload body directly
        data = payload.get("body", {}).get("data")
        text = ""
        if data:
            try:
                text = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            except Exception:
                text = ""
    # If it's HTML, do a simple strip
    if text and "<" in text and ">" in text:
        # very simple html to text
        text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
        text = re.sub(r"<[^>]+>", "", text)
    return text.strip()

# ------ OpenAI helpers ------
def ai_translate_and_summarize(text, target_lang="ja", summary_len="short"):
    """
    Return dict {translation: str, summary: str} using OpenAI.
    If the model returns non-JSON, attempts to recover the JSON block.
    """
    system = "You are a concise assistant that returns strict JSON with keys 'translation' and 'summary'."
    user = (
        f"Input text:\n'''{text}'''\n\n"
        f"Tasks:\n"
        f"1) Translate the full input into {target_lang}.\n"
        f"2) Create a {summary_len} summary of the content in {target_lang}.\n\n"
        "Return EXACTLY a JSON object like: {\"translation\":\"...\",\"summary\":\"...\"} and nothing else."
    )
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0.0,
                max_tokens=1000,
                timeout=30,
            )
            content = response.choices[0].message.content.strip()
            # find JSON block
            start = content.find("{")
            end = content.rfind("}")
            if start != -1 and end != -1 and end > start:
                json_text = content[start:end+1]
            else:
                json_text = content
            result = json.loads(json_text)
            if "translation" in result and "summary" in result:
                return {"translation": result["translation"].strip(), "summary": result["summary"].strip()}
            else:
                raise ValueError("Missing keys")
        except (json.JSONDecodeError, ValueError) as e:
            if attempt < 2:
                time.sleep(1 + attempt)
                continue
            raise RuntimeError(f"AI output parsing failed: {e}\nRaw:\n{content}")
        except Exception as e:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise

def ai_translate_only(text, target_lang="en"):
    """
    Return translated text (string) using OpenAI. Simpler prompt.
    """
    system = "You are a precise translator. Return ONLY the translation text, no commentary."
    user = f"Translate the following text into {target_lang}:\n\n'''{text}'''"
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role":"system","content":system}, {"role":"user","content":user}],
                temperature=0.0,
                max_tokens=1500,
                timeout=30,
            )
            return response.choices[0].message.content.strip()
        except Exception:
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue
            raise

# ------ Gmail send helper ------
def create_message_raw(to_addr, subject, body_text):
    msg = MIMEMultipart()
    msg["To"] = to_addr
    msg["Subject"] = subject
    # Do not set From header; Gmail will use authenticated user
    msg.attach(MIMEText(body_text, "plain"))
    raw_bytes = msg.as_bytes()
    raw_b64 = base64.urlsafe_b64encode(raw_bytes).decode("utf-8")
    return {"raw": raw_b64}

def send_message(service, raw_message):
    try:
        res = service.users().messages().send(userId="me", body=raw_message).execute()
        return res
    except HttpError as e:
        # re-raise with content
        raise RuntimeError(f"Gmail API send failed: {e.content if hasattr(e,'content') else str(e)}")

# ------ Slack helper ------
def send_email_to_slack(title, summary, translation):
    """Send summary and translation to Slack channel via webhook."""
    if not SLACK_WEBHOOK_URL:
        print("SLACK_WEBHOOK_URL not set, skipping Slack notification.")
        return
    
    try:
        webhook = WebhookClient(SLACK_WEBHOOK_URL)
        
        # Format message with Slack blocks for better formatting
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"📧 Email Summary: {title[:100]}"
                }
            },
            {
                "type": "divider"
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Summary:*\n{summary}"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Full Translation:*\n```{translation[:1000]}{'...' if len(translation) > 1000 else ''}```"
                }
            }
        ]
        
        response = webhook.send(text="Email summary from Gmail AI", blocks=blocks)
        if response.status_code == 200:
            print("\n✅ Message sent to Slack successfully!")
        else:
            print(f"\n⚠️ Slack send failed: {response.status_code}")
    except Exception as e:
        print(f"\n⚠️ Slack notification failed: {e}")

# ------ Actions for CLI ------
def summarize_inbox(service, max_results=5, translate_to="ja", summary_len="short", send_to_slack=False):
    # list messages in inbox
    resp = service.users().messages().list(userId="me", labelIds=["INBOX"], maxResults=max_results).execute()
    msgs = resp.get("messages", [])
    if not msgs:
        print("No messages found in INBOX.")
        return
    out = []
    for m in msgs:
        mid = m["id"]
        raw_msg = service.users().messages().get(userId="me", id=mid, format="full").execute()
        
        # Extract email headers
        headers = raw_msg.get("payload", {}).get("headers", [])
        subject = next((h["value"] for h in headers if h["name"] == "Subject"), "No Subject")
        
        body = extract_message_body(raw_msg) or "(no body)"
        print(f"\n--- Message ID: {mid} ---")
        print(f"Subject: {subject}")
        print("Original text (preview):", (body[:300] + "...") if len(body) > 300 else body)
        try:
            ai_res = ai_translate_and_summarize(body, target_lang=translate_to, summary_len=summary_len)
            print("\n[Summary]")
            print(ai_res["summary"])
            print("\n[Full Translation]")
            print(ai_res["translation"])
            
            # Send to Slack if enabled
            if send_to_slack:
                send_email_to_slack(subject, ai_res["summary"], ai_res["translation"])
            
            out.append({"id": mid, "subject": subject, "summary": ai_res["summary"], "translation": ai_res["translation"]})
        except Exception as e:
            print("AI processing failed:", e)
            out.append({"id": mid, "error": str(e)})
    return out

def send_translated_email(service, to, subject, body, translate_to="en"):
    try:
        translated = ai_translate_only(body, target_lang=translate_to)
    except Exception as e:
        raise RuntimeError(f"Translation failed: {e}")
    full_body = f"--- Translated to {translate_to} ---\n{translated}\n\n--- Original ---\n{body}"
    raw = create_message_raw(to, subject, full_body)
    res = send_message(service, raw)
    print("Sent message ID:", res.get("id"))
    return res

# ------ CLI entrypoint ------
def main():
    parser = argparse.ArgumentParser(description="Gmail + OpenAI pipeline: summarize inbox / send translated email")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sum = sub.add_parser("summarize", help="Summarize and translate recent inbox messages")
    p_sum.add_argument("--max", type=int, default=5, help="How many recent messages to process")
    p_sum.add_argument("--translate-to", default="ja", help="Target language code for translation (e.g. ja, en)")
    p_sum.add_argument("--summary-len", default="short", help="short|medium|long")
    p_sum.add_argument("--slack", action="store_true", help="Send results to Slack channel")

    p_send = sub.add_parser("send", help="Translate outgoing body and send")
    p_send.add_argument("--to", required=True, help="Recipient email")
    p_send.add_argument("--subject", required=True, help="Email subject")
    p_send.add_argument("--body", required=True, help="Email body (plain text)")
    p_send.add_argument("--translate-to", default="en", help="Target language for translation")

    args = parser.parse_args()
    service = get_gmail_service()

    if args.cmd == "summarize":
        summarize_inbox(service, max_results=args.max, translate_to=args.translate_to, summary_len=args.summary_len, send_to_slack=args.slack)
    elif args.cmd == "send":
        send_translated_email(service, to=args.to, subject=args.subject, body=args.body, translate_to=args.translate_to)

if __name__ == "__main__":
    main()

