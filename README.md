# Gmail API + AI メール機能

このプロジェクトは、Gmail APIを使用したメール送信およびOpenAIを活用したAI翻訳・要約機能を提供します。

## ファイル構成

- `send_gmail.py` - 基本的なGmail送信機能
- `gmail_ai_pipeline.py` - AI翻訳・要約機能付きメール送信

## セットアップ

1. Python 3.7以降がインストールされていることを確認してください。

2. `credentials.json`ファイルを作成します：

   - [Google Cloud Console](https://console.cloud.google.com/)でプロジェクトを作成
   - Gmail APIを有効化
   - 「認証情報」→「認証情報を作成」→「OAuth クライアント ID」
   - アプリの種類は「デスクトップアプリ」を選択
   - ダウンロードした`credentials.json`をプロジェクトのルートディレクトリに配置

3. 必要なパッケージをインストール：
```bash
pip install -r requirements.txt
```

## OpenAI APIキーの設定

`gmail_ai_pipeline.py`を使用する場合は、OpenAI APIキーが必要です：

```bash
# Windows PowerShell
$env:OPENAI_API_KEY="sk-xxxx"

# Linux/Mac
export OPENAI_API_KEY="sk-xxxx"
```

APIキーは[OpenAIのウェブサイト](https://platform.openai.com/api-keys)で取得できます。

### Slack Webhook URL（オプション）

Slackに通知を送信する場合は、以下の環境変数を設定してください：

```bash
# Windows PowerShell
$env:SLACK_WEBHOOK_URL="https://hooks.slack.com/services/YOUR/WEBHOOK/URL"

# Linux/Mac
export SLACK_WEBHOOK_URL="https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
```

Slack Webhook URLの取得方法：
1. [Slack API](https://api.slack.com/apps)でアプリを作成
2. 「Incoming Webhooks」を有効化
3. 「Add New Webhook to Workspace」からチャンネルを選択
4. Webhook URLをコピー

## 使用方法

### 1. 基本的なメール送信（`send_gmail.py`）

`send_gmail.py`内の以下の変数を編集してください：

- `TO`: 送信先メールアドレス
- `SUBJECT`: メール件名
- `BODY_PLAIN`: メール本文

**実行：**
```bash
python send_gmail.py
```

### 2. AI翻訳・要約機能（`gmail_ai_pipeline.py`）

#### 受信メールを翻訳・要約する

```bash
# 最新3件を日本語に翻訳・要約
python gmail_ai_pipeline.py summarize --max 3 --translate-to ja

# 最新5件を英語に翻訳・要約
python gmail_ai_pipeline.py summarize --max 5 --translate-to en
```

#### AI翻訳してメールを送信する

```bash
# 日本語本文を英語に翻訳して送信
python gmail_ai_pipeline.py send --to "receiver@example.com" --subject "会議" --body "来週の会議について" --translate-to en

# 英語本文を日本語に翻訳して送信
python gmail_ai_pipeline.py send --to "receiver@example.com" --subject "Meeting" --body "About next week's meeting" --translate-to ja
```

初回実行時は、ブラウザが開いてGoogleアカウントでの認証が必要です。認証後、`token.json`が自動生成されます。

## トラブルシューティング

### OAuth 2.0 認証エラー
- Google Cloud Consoleで以下を確認：
  - Gmail APIが有効になっていること
  - OAuth 2.0認証情報が正しく設定されていること
  - リダイレクトURIが `http://localhost` に設定されていること

### "アプリは確認されていません"画面
- テスト用のアプリの場合は、「詳細設定」→「test-application（任意の名前）に移動」をクリックしてください。

## 参考資料

- [Gmail API Python クイックスタート](https://developers.google.com/workspace/gmail/api/quickstart/python)
- [Gmail API メール送信ガイド](https://developers.google.com/workspace/gmail/api/guides/sending)

