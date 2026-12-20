# Voice Calls Setup (Jodiva)

The app connects to **https://jodiva.onrender.com** by default through `ApiConfig.baseUrl`.

For local development on your PC or LAN, override the URL using `JODIVA_API_BASE_URL`.

## 1. Run the API

Open Command Prompt:

```bat
cd jodiva_backend
start_server.bat
```

Make sure the server runs with `--host 0.0.0.0` so your phone can connect over Wi-Fi.

## 2. Configure the `.env` file (Required for Audio)

Copy `.env.example` to `.env` in the same directory from which Uvicorn runs.

Check `GET /health` to verify the current working directory (`cwd`).

Add the following configuration:

```env
LIVEKIT_URL=wss://your-project.livekit.cloud
LIVEKIT_API_KEY=APIxxxxx
LIVEKIT_API_SECRET=your_secret
```

### Create a LiveKit project

1. Visit https://cloud.livekit.io
2. Create a project.
3. Copy the LiveKit WebSocket URL.
4. Copy the API Key and API Secret.
5. Add all three values to your `.env` file.

Restart the backend after saving `.env`.

Verify that the health endpoint returns:

```json
{
  "livekit_configured": true
}
```

## 3. Phone Connectivity

### Option A: Connect using Wi-Fi (Local Development)

Find your PC's Wi-Fi IP address:

```bat
ipconfig
```

Example:

```text
192.168.1.78
```

Update `lib/core/config/api_config.dart` or run Flutter using:

```bash
flutter run --dart-define=JODIVA_API_BASE_URL=http://192.168.1.78:8000
```

Open the following URL in your phone's browser:

```text
http://192.168.1.78:8000/health
```

Replace the IP address with your actual PC LAN IP.

### Troubleshooting

| Problem | Solution |
|---|---|
| Phone browser times out | Run `fix_wifi_for_phone.bat` as Administrator if the Wi-Fi network is configured as Public and firewall rules block access. |
| Connection refused on PC | Start `start_server.bat` and keep the terminal running. |
| Phone connected to 4G or guest Wi-Fi | Connect the phone and PC to the same Wi-Fi network. |
| Windows Firewall blocks LAN | Create an inbound firewall rule allowing TCP port 8000. |
| Wi-Fi still blocks LAN | Try USB using `scripts/run_app_usb_backend.bat`. |

**Important:** If Flutter logs show `fetchIncoming offline`, the phone cannot reach the backend. Fix backend connectivity before troubleshooting LiveKit.

### Option B: Connect using Render (Production)

The production API is:

```text
https://jodiva.onrender.com
```

For production builds, use the default `ApiConfig.baseUrl`.

Verify the API:

```text
https://jodiva.onrender.com/health
```

Ensure the Render environment variables contain the required LiveKit credentials. Do not rely on your local `.env` file being available on Render.

## 4. Two-User Voice Call Testing

To test voice calls:

1. Open Jodiva on two different devices.
2. Log in with two different user accounts.
3. The caller and callee must both be authenticated.
4. Ensure the chat `userId` matches the callee's Firestore document ID.

Demo chat IDs currently look like:

```text
chat_user_vishnu
```

Replace demo IDs in:

```text
lib/core/data/chat_profiles_data.dart
```

with actual Firestore user document IDs, or log in using accounts matching the demo IDs.

### Incoming Call Notifications

- When the app is open, incoming calls use polling every 2 seconds.
- For background incoming-call notifications, configure `FIREBASE_SERVICE_ACCOUNT` in the backend `.env` file.
- Configure the corresponding Firebase service account securely on Render for production.

## 5. Final Verification Checklist

- [ ] Backend starts without Python errors.
- [ ] `/health` endpoint responds successfully.
- [ ] `livekit_configured` returns `true`.
- [ ] Both devices can connect to the backend.
- [ ] Both users are logged in.
- [ ] Caller and callee Firestore IDs match.
- [ ] LiveKit credentials are configured.
- [ ] Background notification credentials are configured if required.
- [ ] Two-user voice calling works successfully.

**Security:** Never commit `.env`, LiveKit API secrets, or Firebase service account JSON files to GitHub. Use Render Environment Variables for production secrets.