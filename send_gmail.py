# send_gmail.py
import os
import base64
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# ---- 設定 ----
SCOPES = ['https://www.googleapis.com/auth/gmail.send']  # 送信専用スコープ
CREDENTIALS_FILE = 'credentials.json'  # Google Cloud からダウンロードしたファイル
TOKEN_FILE = 'token.json'              # アクセストークン保存用

# 送信先・件名・本文（必要に応じて引数で渡しても良い）
TO = 'kintarorio@gmail.com'
SUBJECT = ' — Gmail API'
BODY_PLAIN = '\nRegards,\nYour Python Script'

def get_gmail_service():
    creds = None
    # 以前のトークンがあればロード
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    # 認証がないか期限切れならブラウザでログイン
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        # トークンを保存
        with open(TOKEN_FILE, 'w', encoding='utf-8') as tokenf:
            tokenf.write(creds.to_json())
    service = build('gmail', 'v1', credentials=creds)
    return service

def create_message(to, subject, body_text):
    msg = MIMEMultipart()
    msg['to'] = to
    msg['subject'] = subject
    # プレーンテキストのみ。HTML なら MIMEText(body, 'html') を追加して multipart にする
    msg.attach(MIMEText(body_text, 'plain'))
    raw_bytes = base64.urlsafe_b64encode(msg.as_bytes())
    raw_str = raw_bytes.decode('utf-8')
    return {'raw': raw_str}

def send_message(service, user_id, message_body):
    try:
        sent = service.users().messages().send(userId=user_id, body=message_body).execute()
        return sent
    except HttpError as error:
        print(f'An error occurred: {error}')
        print(f'Error details: {error.content}')
        raise

def main():
    print(f'To: {TO}')
    print(f'Subject: {SUBJECT}')
    print(f'Body preview: {BODY_PLAIN[:50]}...')
    print('\nSending email...')
    
    service = get_gmail_service()
    msg_body = create_message(TO, SUBJECT, BODY_PLAIN)
    result = send_message(service, 'me', msg_body)  # 'me' は認証ユーザーを指す
    print('SUCCESS: Email sent!')
    print('Sent message ID:', result.get('id'))

if __name__ == '__main__':
    main()

