# How NearbyConnect identifies an account

A display name is a label. Two people can choose the same one. The
credential is a random bearer token. The server finds the account by
comparing a hash of that token with a unique database column. There is
one active login per account. This app does not use passwords, session
cookies or JWTs.

## Follow one sign-up

1. [Onboarding](../src/mobile/src/app/onboarding.tsx) collects a display
   name and interests. [The API client](../src/mobile/src/lib/api.ts) sends
   `POST /users` with a JSON body such as
   `{"display_name":"Asha","interests":["AI","Music"]}`.
2. [The profile router](../src/backend/routers/profile.py) validates the entire
   request before saving anything. Omitting interests still gives an empty list.
   [auth.py](../src/backend/auth.py) uses `secrets.token_urlsafe(32)`. The
   [user row](../src/backend/models/user.py) stores its 64-character SHA-256
   digest. The 201 response returns the ID, display name and raw token once.
3. [SessionProvider](../src/mobile/src/lib/session.tsx) saves the token through
   [storage.ts](../src/mobile/src/lib/storage.ts). Phones use Expo SecureStore.
   The web test client uses localStorage. If storage fails during sign-in,
   the app keeps the session in memory and shows a warning.
4. On launch, the app reads that token and asks for `GET /me`. The API
   helper attaches `Authorization: Bearer <token>` when given a token.
   A network failure leaves the saved login intact. A 401 for the current
   session clears it. A late 401 for an older login is ignored.

## Follow a protected request

```mermaid
sequenceDiagram
    participant App
    participant API as FastAPI
    participant DB as Users
    App->>API: GET /me with bearer token
    alt Missing or empty bearer token
        API-->>App: 401 with Bearer challenge
    else Token present
        API->>DB: Look up SHA-256 digest
        DB-->>API: Matching user or no match
        alt Matching user
            API-->>App: 200 with name, ID and interests
        else Unknown token
            API-->>App: 401 with Bearer challenge
        end
    end
```

[FastAPI dependencies](../src/backend/auth.py) decide which endpoints
require a user. A missing header is rejected before the database lookup
on protected routes. The optional dependency on [POST /nearby](../src/backend/routers/location.py)
uses the request's interests first, then the signed-in profile, then an empty list.
Searching for [nearby people](../src/backend/routers/people.py) requires
a current login and a recent, explicitly shared location.

Authorization comes next. The [connection router](../src/backend/routers/connect.py)
takes the sender from the authenticated user. Only the recipient can
accept or decline. The sender gets 403 when trying to answer and an
unrelated user gets 404. Private responses carry `Cache-Control: no-store`.

## Leaving and returning

Save a code from **Profile → Create recovery code** before signing out.
Keep it in a password manager. Anyone holding an unused, unexpired code can
take over the account. The app shows the code once. Without a valid code or
an active session, there is no way to recover an account by its display name.

| [Session endpoint](../src/backend/routers/sessions.py) | Effect |
| --- | --- |
| `POST /me/recovery-code` | Requires login. Replaces the prior code, returns the new code and expiry, and stores a separate digest for 30 days. |
| `DELETE /me/recovery-code` | Requires login. Revokes the backup while leaving the session active. |
| `DELETE /me/session` | Invalidates the active login, removes the push destination and clears shared coordinates. An existing recovery code survives. |
| `POST /sessions/recover` | Accepts a code in the JSON body. One conditional update consumes the code, replaces the login and clears sharing and push. Save a fresh code afterwards. |

Login tokens have no automatic time limit. Sign-out needs a server response.
If the network drops after the server consumes a recovery code but before
the new token reaches the app, the code cannot be reused. Deploy the API
and migration 0002 before shipping the client. Older clients still sign
out locally. Use HTTPS and keep credentials out of URLs, logs and screenshots.

## Other credentials

- [Expo push tokens](../src/backend/routers/push_tokens.py) are notification
  destinations. The backend stores the actual value to deliver notifications.
  The user's bearer token authorizes changes to that destination.
- [Provider credentials](API_KEYS.md) stay in the backend environment.
  Reddit exchanges its app credentials for a separate access token.
  YouTube and Geoapify use provider keys. None identifies a NearbyConnect user.

## Check it locally

From `src/backend`, run
`pytest -q tests/test_profile.py tests/test_sessions.py tests/test_connect.py tests/test_migrations.py`.
Use a disposable test account for the app walkthrough. Create a code, sign
out and choose **Use a recovery code**. Check that the same interests return,
location sharing is off, and the code is accepted only once.
