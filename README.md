# Centimeter
**Live classroom polling and interactive presentations**

An instructor opens a session and shares a join code. Students join from their own browsers and vote while the instructor controls which results appear. The team piloted Centimeter with approximately 40 students across two classrooms.

## Preview

### Instructor Dashboard

![Dashboard](screenshots/dashboard.png)

### Presentation Editor

![Editor](screenshots/editor.png)

### Joining a Session

![Join](screenshots/join.png)

### Live Polling

![Poll](screenshots/poll.png)

### Real-Time Results

![Results](screenshots/results.png)

## Team and contributions
Centimeter was built as a group project. Nicole Soltsov focused on the Django backend, including session management, polling APIs and real-time communication. The Nuxt interface is included to show how the team's work fits together.

## How it works
- The [Nuxt frontend](frontend/) uses Vue, TypeScript and Pinia to manage presentations, instructor controls and student participation.
- The [Django backend](backend/) handles authentication, sessions, participants, presentations, polls and responses. Its six apps define 38 API routes.
- [Session broadcasts](backend/polls/realtime.py) send updates over Django Channels. The [WebSocket consumer](backend/polls/consumers.py) routes messages to clients in the matching session. The project also uses periodic refreshes for session state.
- [The session test](backend/polls/test_session_events.py) checks that a results update reaches two simulated clients in one session and skips a third client in a different session.

## Local setup
Use Python 3.11 or 3.12 and Node.js 22.12+ with npm. Start both terminals in the repository root. Use fictional data for demos. These settings are for local development with SQLite and one ASGI process using an in-memory channel layer.

### Terminal 1 · Django
Run the key generation command once for a new checkout. Keep the local .env private.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || python -c 'import secrets; print("DJANGO_SECRET_KEY=" + secrets.token_urlsafe(64))' > .env
python manage.py check
python manage.py migrate
python manage.py test polls
python -m uvicorn centimeter_project.asgi:application --host 127.0.0.1 --port 8000
```

### Terminal 2 · Nuxt
```bash
cd frontend
cp -n .env.example .env
npm ci
npm run dev
```

Open http://localhost:3000. Use a second browser profile for a student. Start a session, join by code, open a multiple-choice poll and submit a response. Check the results in the instructor window.

To check the frontend build, run `npm run build` from the frontend folder.
