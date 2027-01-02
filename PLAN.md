# Plan: NearbyConnect (v1 — Location-based opportunity/people feed)

## Goal
Given a GPS point, return a ranked list of nearby places/opportunities that
match the user's stated interests, using only free/legal data sources —
no scraping of individuals, no automated social actions.

## Phase 1 — Backend core (build first, test via terminal/Postman, no app UI yet)

- [x] 1. Project skeleton
      Files: src/backend/main.py, src/backend/requirements.txt
      Do: minimal FastAPI app with a GET /health endpoint
      Check: `uvicorn main:app --reload` runs, curl localhost:8000/health returns {"status":"ok"}
      Done 2026-11-21: tested with curl, got {"status":"ok"}

- [x] 2. Location input endpoint
      Files: src/backend/routers/location.py
      Do: POST /nearby accepting {lat, lon, radius_m}; validate ranges
      Check: invalid lat/lon (e.g. lat=200) returns 422, valid input returns 200
      Done 2026-11-21: 8 pytest tests pass (src/backend/tests/test_location.py);
      curl confirmed 200 for valid input, 422 for lat=200. radius_m defaults
      to 1000, max 5000. Coordinates are not logged.

- [x] 3. Place data fetch (Overpass/OSM)
      Files: src/backend/services/osm_client.py
      Do: given lat/lon/radius, call Overpass API, return raw list of nearby
          places (name, type, coordinates)
      Check: unit test with a known lat/lon (e.g. a landmark) returns >0 places
      Done 2026-11-21: 10 offline tests pass (fake server). Live test
      (`pytest -m network`) passed on retry (46 s). Public Overpass servers
      are slow/flaky (504/502/timeouts seen), so the client tries 3 servers.

- [x] 4. Data cleaning + validation
      Files: src/backend/services/clean.py
      Do: dedupe places, drop entries missing a name, normalize place "type"
          into a small fixed category set (food, coworking, event space, etc.)
      Check: test with deliberately messy/duplicate input, confirm output is
          deduped and categorized
      Done 2026-11-21: 14 tests in tests/test_clean.py pass. Drops blank names
      and bad coords, tidies names, dedupes by OSM id or same name within 50 m,
      maps tags to 11 categories (food, cafe, coworking, education,
      event_space, culture, outdoors, fitness, shopping, office, other).

- [x] 5. User interest profile (minimal)
      Files: src/backend/models/user.py, src/backend/routers/profile.py
      Do: user can POST a list of interest tags (e.g. ["AI", "startups"])
      Check: POST then GET returns the same tags
      Done 2026-11-21: 10 tests in tests/test_profile.py pass. POST /users
      (sign-up, returns a token once), GET /me, PUT + GET /me/interests
      (PUT = replace the list). Tags trimmed/lowercased/deduped, max 20.
      Added simple token login (only a SHA-256 hash is stored) and a DB layer
      (SQLAlchemy; SQLite by default, PostgreSQL via DATABASE_URL).

- [x] 6. Relevance scoring
      Files: src/backend/services/scoring.py
      Do: simple keyword/tag overlap score between user interests and place
          category/name first (defer embeddings until this works)
      Check: unit test — a "coworking" place scores higher for a user
          interested in "startups" than a "restaurant" does
      Done 2026-11-21: 11 tests in tests/test_scoring.py pass. ~60 known
      interests map to category points; +2 if an interest is a whole word in
      the name/OSM type. Each score has human-readable reasons. rank_places()
      sorts by score, then distance.

- [x] 7. Combine into /nearby response
      Files: src/backend/routers/location.py (update)
      Do: /nearby now returns places sorted by relevance score
      Check: manual test with real coordinates, inspect the ranked output
      Done 2026-11-21: /nearby = fetch -> clean -> score -> sort. Interests
      from body, else from saved profile when logged in. 503 if Overpass is
      down. Real test near Shaniwar Wada (Pune) returned a sensible ranking
      in 54 s ("Captain Coffee" top for startups/coffee/reading/history).
      Tuning from that output: added historic=* (-> culture), schools ->
      "other", culture interests give event halls 1 pt not 2. Re-run after
      tuning got 503 (Overpass busy). Handled correctly. Server log had 0
      coordinates. Total tests: 64.
      Known issue: real requests take ~30-60 s because public Overpass is slow.

## Phase 2 — Opted-in people matching (NearbyConnect users only)

- [x] 8. User location opt-in + storage
      Do: user can share last known location (with explicit consent toggle)
      Check: location only stored when consent = true; test the false case too
      Done 2026-11-21: 11 tests in tests/test_sharing.py pass. PUT/GET/DELETE
      /me/location (routers/sharing.py). consent=false erases and ignores
      sent coords; only the last location is kept; >2 h old = stale;
      coordinates never echoed back. NOTE: users table gained columns. If an
      old dev nearbyconnect.db exists, delete it (no migrations yet).

- [x] 9. Nearby opted-in users
      Do: given a user, find other opted-in users within radius + overlapping
          interests
      Check: two test users with shared interest + close coordinates match;
          a far-away or no-overlap user does not
      Done 2026-11-21: 12 tests in tests/test_people.py pass. GET
      /me/nearby-users?radius_m= (default 2000, max 5000). You must be
      sharing (fresh) to see others (409 otherwise). Returns name, shared
      interests, distance rounded UP to 100 m, never coordinates. Sorted by
      #shared interests, then distance. Stale/non-sharing users excluded.

- [x] 10. One-tap connect request (not auto-connect)
      Do: POST /connect-request creates a pending request; recipient must
          approve
      Check: request appears as "pending" until the other user approves it
      Done 2026-11-21: 12 tests in tests/test_connect.py pass (99 total).
      POST /connect-requests, GET /connect-requests (incoming/outgoing),
      POST /connect-requests/{id}/accept|decline (recipient only),
      GET /connections. No self/duplicate requests; no re-request after a
      decline. Full 2-user flow verified on a real server; 0 coords in log.

## Phase 3 — Mobile app (after backend phases 1-2 are working and tested)

- [x] 11. React Native app skeleton + GPS permission flow
      Done 2026-11-21: Expo SDK 58 + Expo Router app in src/mobile. Onboarding
      (privacy promises -> sign-up with interests -> foreground-only GPS
      permission, "Not now" allowed). Tabs: Feed/People/Requests (placeholders),
      Profile (edit interests, permission status, sign out). Token in
      expo-secure-store (localStorage on web). Checks: tsc clean, Android +
      web bundles build, expo-doctor 20/20. Backend: CORS for web (100 tests).
      Not yet run on a real phone (needs you + Expo Go).
- [x] 12. Feed screen calling /nearby
      Done 2026-11-21: src/mobile/src/app/(tabs)/index.tsx. Permission card if
      not granted; radius chips (500 m-5 km); place cards with category,
      distance, "Why this?" reasons, Open in Maps; pull-to-refresh; reloads
      when interests change; clear 503 / offline messages; ignores stale
      responses. Checks: tsc clean, Android bundle builds. Not run on a phone yet.
- [x] 13. Connect request UI (send/approve)
      Done 2026-11-21: People tab = sharing switch (off by default, confirm
      dialog says exactly what's shown), nearby matches with Connect button,
      location refreshed on open while sharing. Requests tab = incoming
      (Accept/Decline), outgoing (waiting), connections. Checks: tsc clean,
      Android bundle builds; app's api.ts ran the full 2-user flow against
      the real backend (all calls + 409/401 errors OK). Not run on a phone yet.
- [x] 14. Push notification on new match / approved connection
      Done 2026-11-21: backend stores Expo push token (PUT/DELETE
      /me/push-token), sends via Expo Push API as a background task on
      new request (to recipient) and accept (to sender); no push on decline;
      dead tokens (DeviceNotRegistered) are forgotten; failures never break
      the request. 13 new tests (113 total). Real Expo API answered a fake
      token with the exact error shape we handle. App: Profile "Turn on
      notifications", silent refresh if already allowed, tap opens Requests,
      token removed on sign out. tsc, Android + web bundles, expo-doctor 20/20.
      DECIDED NOT TO BUILD "new match" pushes: needs background location or
      server-side presence scanning, which breaks our privacy promises.
      To test on a phone you need a development build (NOT Expo Go):
        cd src/mobile && npx expo install expo-dev-client
        npx eas-cli@latest init        (adds extra.eas.projectId to app.json)
        npx eas-cli@latest build --profile development --platform android

## Phase 4 — Place intelligence + area trends + author profiling (web scraping / NLP)
Goal: a resume-grade scraping + data-cleaning + NLP pipeline. Scope: start with
Maharashtra, then widen. Build in the order Stage A -> B -> C.

### Privacy boundary for ALL of Phase 4 (do not cross)
- NO building a list of individual social accounts tied to a place, and NO
  predicting who a specific real person is. That identifies/profiles people
  who never consented — violates CLAUDE.md hard constraint #1 and the law
  (India DPDP Act 2023), and gets accounts banned by the platforms.
- Area analytics are AGGREGATE ONLY: a topic/hashtag is shown only if used by
  >= MIN_DISTINCT_AUTHORS (start at 20) different accounts. Never list account
  names, handles, or per-account data in any output.
- The profiling MODEL (Stage C) runs ONLY on: (a) public research/benchmark
  datasets whose licence allows it, and (b) a NearbyConnect user analysing
  THEIR OWN linked account with explicit consent. Never on scraped strangers.
- Scrape only via official APIs / open sources that permit it; obey robots.txt
  and rate limits; identify with a generic User-Agent (no personal info).
- Nothing from Stage B/C scraping is stored long-term: short-lived in-memory
  cache only (ties back to the "no raw history" rule).

### Stage A — Place intelligence
- [x] 15. Place lookup from trusted sources
      Files: src/backend/services/place_intel.py
      Do: given a place name (e.g. "Loni Kalbhor, Pune"), fetch facts from
          Wikipedia + Wikidata + OSM (REST APIs). Return a clean summary:
          description, landmarks, nearby colleges/industries, known-for tags.
      Check: unit test with cached/sample API responses -> structured facts;
          a nonsense place returns "not found", not a crash.
- [x] 16. Keyword / hashtag extraction for an area
      Files: src/backend/services/keywords.py
      Do: from the Stage-15 facts, derive ranked search terms + hashtags
          (college names, landmarks, #placename, "known-for" words). Simple
          scoring first (frequency/importance), embeddings later.
      Check: test that "Loni Kalbhor" facts yield sensible terms; dedupe works.

### Stage B — Area trend analytics (AGGREGATE ONLY: Reddit + YouTube first)
- [x] 17. Platform clients (official APIs)
      Files: src/backend/services/sources/reddit.py, .../youtube.py
      Do: search public posts/videos by keyword/area via official APIs
          (API keys in .env, never committed). Return topics + counts only.
      Check: tests use recorded sample responses (offline); missing API key
          returns a clear "source unavailable", not a crash.
- [x] 18. Aggregation + k-author threshold
      Files: src/backend/services/trends.py
      Do: roll results into topic counts, co-occurring hashtags, rising/falling,
          overall sentiment. DROP any topic used by < MIN_DISTINCT_AUTHORS.
          Output carries NO account identifiers.
      Check: test that a topic from 5 accounts is dropped, one from 25 is kept;
          output contains zero handles/usernames.
- [x] 19. /area-trends endpoint + app "Area" view
      Do: GET /area-trends?place=... returns the aggregate picture; app shows it.
      Check: manual test for a Maharashtra place; inspect that it's all aggregate.
      Done 2026-11-21: Stage A+B built. services/place_intel.py, keywords.py,
      sources/{base,reddit,youtube}.py, trends.py; routers/area.py with
      /area-intel + /area-trends (login-gated). k-author threshold=20 enforced
      in trends.aggregate; tests prove single-author spam and <20-author topics
      are dropped and no author refs leak. Sources skip cleanly without keys.
      25 new tests (143 total). App "Area" tab added later (see step 24).

### Stage C — Author profiling model (occupation), consent/benchmark data ONLY
- [x] 20. Feature extraction from posts (text/hashtags/timing/topics)
      Files: src/backend/services/profiling/features.py
      Do: turn a set of posts into features (topic mix, active hours, vocab,
          hashtag categories). Input is a dataset row or a consented user's own
          posts — never a scraped stranger.
      Check: unit test on sample post sets -> feature vector.
- [x] 21. Occupation estimator v1 (explainable formula) + evaluation
      Files: src/backend/services/profiling/estimate.py
      Do: Bayes-style scoring over classes (student/teacher/researcher/
          industry/other) with per-class probabilities AND a plain "because..."
          explanation. Evaluate on a licensed public benchmark; report accuracy
          + calibration.
      Check: evaluation script prints real metrics; probabilities sum ~1.
- [x] 22. Occupation estimator v2 (trained model) + compare
      Files: src/backend/services/profiling/model.py
      Do: logistic-regression (or similar) version; compare vs v1 on the same
          benchmark. Document which wins and why.
      Check: metrics table v1 vs v2 reproducible from a script.
- [x] 23. Synthetic noisy-profile generator (for entity-resolution testing)
      Files: src/backend/services/profiling/synthetic.py
      Do: generate N fake profiles with typos/dupes/nicknames/missing fields
          AND known ground-truth labels, for measuring accuracy safely.
      Check: generator is seedable/reproducible; ground truth is recoverable.
- [x] 24. Opt-in "analyse my own account" in the app
      Do: a user links THEIR account, consents, gets their own estimated
          interests/occupation + "why". Same model, with consent. Never others.
      Check: nothing runs without an explicit consent flag; test the false case.
      Done 2026-11-21: Stage C built. services/profiling/{types,synthetic,
      features,estimate,model}.py; scripts/train_profiling.py (v1 ~0.85 vs
      v2 ~0.98 accuracy on held-out synthetic, well-calibrated);
      routers/profiling.py POST /me/analyze (consent required, nothing stored).
      scikit-learn added. Deploy: Dockerfile + docker-compose.yml; CI at
      .github/workflows/ci.yml (pytest + tsc + docker build). Docs: README.md,
      docs/API_KEYS.md, docs/PROFILING.md. 36 new tests (160 total). Docker
      build NOT verified locally (Docker Desktop was off); CI covers it.
      App UI for Phase 4 done 2026-11-21: Area tab (src/mobile/src/app/
      (tabs)/area.tsx -> /area-trends) and consent-gated self-analysis screen
      (src/mobile/src/app/analyze.tsx -> /me/analyze), opened from Profile.
      Verified against a real server; tsc clean, Android bundle builds.

## Phase 5 — Make it fast and reliable for real use
- [x] 25. Cache place lookups (short-lived, in memory)
      Files: src/backend/services/place_cache.py, routers/location.py
      Do: repeat /nearby searches from about the same spot reuse the last
          Overpass result instead of waiting 30-60 s again.
      Check: tests prove a repeat search makes no new Overpass call, entries
          expire, failures are not cached, and results stay inside the radius.
      Done 2026-11-22: point snapped to a ~110 m grid; fetch radius +100 m so
      the user's full circle is covered, then /nearby drops places beyond the
      real radius. 10-minute TTL, max 256 entries, memory only, nothing
      logged, not tied to a user. 12 new tests (172 total).
- [x] 26. Backup places provider when Overpass is down (Geoapify free tier,
      see DECISIONS.md) — same {name, type, lat, lon} shape.
      Files: services/geoapify_client.py, services/places_provider.py,
          services/place_cache.py
      Done 2026-11-25: Overpass is tried first; only if every server fails
      do we ask Geoapify (needs optional GEOAPIFY_API_KEY). Geoapify
      categories are mapped to the same OSM type keys, so scoring is
      unchanged. No key or both down -> same friendly 503 as before.
      16 new tests (188 total). Not yet tried with a real key.
- [x] 27. Database migrations (Alembic), so new columns don't need a DB reset.
      Files: alembic.ini, migrations/, db.py (migrate_database), main.py,
          tests/test_migrations.py, docs/MIGRATIONS.md, ci.yml
      Done 2026-11-25: migration 0001 = current users + connect_requests.
      Server runs `alembic upgrade head` on start; an old create_all DB is
      adopted (stamped 0001) with its data kept. CI runs `alembic check`, so
      a model change without a migration fails the build. 5 new tests
      (193 total).
- [ ] 28. Deploy the backend online so the app works away from home Wi-Fi.

## January 2027 release plan

Owner for steps 28–32 is @Achyut0617. Review the feature branch before deploying.
The table groups the 30 planned commits and one follow-up test by feature.

| Step | Issue | Commits | Acceptance check |
| --- | --- | --- | --- |
| 28 | [Deployment readiness](https://github.com/Achyut0617/NearbyConnect/issues/2) | 1–3 | Check the database separately from process health. Document the hosting steps. |
| 29 | [Account lifecycle](https://github.com/Achyut0617/NearbyConnect/issues/3) | 4–16 | Existing clients can sign up. A user with a saved recovery code can return after sign-out. The previous login stops working. |
| 30 | [Nearby places](https://github.com/Achyut0617/NearbyConnect/issues/4) | 17–20 | Simultaneous lookups share work. The feed handles an unavailable provider. |
| 31 | [People and requests](https://github.com/Achyut0617/NearbyConnect/issues/5) | 21–25 | Show recent opt-in matches. Senders can withdraw a pending request and only recipients can answer. |
| 32 | [Area insights](https://github.com/Achyut0617/NearbyConnect/issues/6) | 26–29 | Normalize queries, count repeated results once and explain partial sources. |
| Review | All five issues | 30 | Run backend tests, migration checks and the mobile typecheck. Record remaining device and hosting checks. |
| Recovery check | [Account lifecycle](https://github.com/Achyut0617/NearbyConnect/issues/3) | 31 | Recover without signing out. Verify the old phone stops sharing and receiving notifications while the new session still receives requests. |

A hosting target and a deployment window are still open decisions for step 28.

## Explicitly deferred / out of scope for now
- Scraping individual people's social profiles — not building this, ever.
- Automated follow/connect on LinkedIn/Instagram/X — ToS violation, skip.
- Paid APIs (Google Places, Eventbrite) — swap in once free version works.
- Enterprise scaling — revisit after Phase 3 works for ~1 real user (you).

## Current status on 2027-01-01

The January feature branch implements steps 29–32 and the readiness work for
step 28. The public service has not been deployed.

- [x] 28a. Add a database readiness probe, configurable port and [rollout guide](docs/DEPLOYMENT.md).
- [ ] 28b. Select hosting, stage the API with HTTPS, and verify connectivity on mobile data.
- [x] 29. Add atomic sign-up, [one-use recovery and server sign-out](docs/AUTHENTICATION.md).
- [x] 30. Share concurrent lookups, preserve cache lifetime and label older feed results after a failed refresh.
- [x] 31. Filter opt-in matches by shared interests and let senders withdraw pending requests.
- [x] 32. Normalize place searches, merge repeated posts and distinguish partial trend sources.

### Checks on the branch

| Check | Result |
| --- | --- |
| Backend on Python 3.12 | 219 passed, one live Overpass test excluded by the default settings. One Starlette dependency deprecation warning. |
| Database | SQLite and PostgreSQL 16 upgraded to 0002. Alembic reported no schema differences. |
| PostgreSQL concurrency | Two simultaneous recoveries produced one success. A competing withdrawal and acceptance produced one successful decision. |
| Mobile | TypeScript and ESLint hook checks passed. Expo exported the web and Android bundles. |
| Web walkthrough | Chromium passed sign-up, reload, logout, recovery, sharing with simulated location, matching, sending and withdrawing a request. Mock trend results exercised partial sources and hashtags. |
| Startup | The Dockerfile startup command ran on a custom port and the database readiness probe succeeded outside Docker. |
| Model | The 1,000-example synthetic training smoke test completed. Synthetic results do not measure real-world accuracy. |

### Before public rollout

Run the Docker build and Compose stack, verify SecureStore and push on a
physical development build, and check optional [live data sources](docs/API_KEYS.md)
with the provider credentials configured on the host. The first map lookup
can still be slow. The cache is shared only within one API process.
Deploy backend revision 0002 before releasing the updated client. Existing
sessions continue to work. Older apps only sign out locally.

Location is opt-in. The 20-account threshold for public topics and hashtags
still applies. Profiling stays limited to consented or synthetic inputs.

## 2027-01-02 — Backend hardening follow-up (step 33)

- [x] 33a. Harden session, input validation, and location consent.
- [x] 33b. Improve nearby place distance boundaries, ranking, cache configuration,
      and resilience to malformed provider responses.
- [x] 33c. Protect push device replacement and aggregate sentiment; make
      self-analysis suggestions follow the original post order.
- [x] 33d. Add regression tests for those cases.

Verified on Python 3.12: 256 offline tests passed (37 new cases); one optional
live Overpass test deselected. No migrations or mobile code were changed.
Live provider credentials, physical-device push delivery, and deployment
remain unverified. Step 28b still requires a hosting target.

The distance bucket improves privacy of result ordering but does not eliminate
location inference from repeated searches. Public trend sentiment is suppressed
when fewer than 20 distinct contributing accounts have positive or negative
signal; the app receives an "insufficient data" mood.
