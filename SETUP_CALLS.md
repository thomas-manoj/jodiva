# Voice calls setup (Jodiva)

Your phone talks to **jodiva_backend** on your PC (`ApiConfig.baseUrl`, default `http://192.168.1.78:8000`).

## 1. Run the API

```bat
cd jodiva_backend
start_server.bat
```

Use `--host 0.0.0.0` so the phone on Wi‑Fi can connect.

## 2. Create `.env` (required for audio)

Copy `.env.example` to `.env` in the **same folder uvicorn runs from** (check `GET /health` → `cwd`).

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=APIxxxxx
LIVEKIT_API_SECRET=your_secret
```

Create a free project at [LiveKit Cloud](https://cloud.livekit.io), then paste URL + API key + secret.

Restart the server after saving `.env`. `/health` must show `"livekit_configured": true`.

## 3. Phone reachability

On the phone browser open: `http://<PC_LAN_IP>:8000/health`

If it times out: same Wi‑Fi, correct IP (`ipconfig`), Windows Firewall inbound rule for TCP **8000**.

## 4. Two-user test

- **Caller** and **callee** must each be logged in on a device.
- The chat **userId** must match the callee’s Firestore document id (demo chats use ids like `chat_user_vishnu` — change them in `lib/core/data/chat_profiles_data.dart` to real user ids, or log in as accounts that match those ids).

Incoming ring while the app is open uses polling every 2s; background ring needs `FIREBASE_SERVICE_ACCOUNT` in `.env`.