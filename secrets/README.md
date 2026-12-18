# Firebase service account (local only)

Place your downloaded Admin SDK JSON here as:

`firebase-service-account.json`

This file is **gitignored**. It is used by the Python API for:

- Incoming call FCM push
- Verifying Google Sign-In ID tokens (`POST /api/auth/verify-google`)

It does **not** replace `android/app/google-services.json` for the Flutter app.