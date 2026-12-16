# Guru

Guru checks a student's working in maths and physics (Class 9 to 12 and JEE). It finds the first line that went wrong, says why, and then helps the student fix it without giving the answer away. Teachers see which misconceptions are common in their class.

## What it does

**For students**

- Add a photo of the problem and of the working, or type either one. The student confirms what was read before anything is marked.
- Each line is marked right, wrong, or following from an earlier mistake, and shows how it was checked.
- **After a mistake, a similar problem.** The whiteboard works a problem with other numbers up to the step that went wrong and leaves a gap. A scale or a road shows what each choice does. Then the student fixes their own line. If no sound similar problem can be made, four ordinary hints take its place.
- **After a right answer, the red pen.** The whiteboard writes the solution out again with one line quietly broken. The student finds it and says why it is wrong, typed or spoken.
- Students can send a corrected line or ask about any line, by typing or speaking in English or Hindi.
- The solution stays locked until three tries or all the help has been used.
- After finishing, students can practise the same skill on a new problem whose answer the algebra system has confirmed.
- Explanations are in English or Hindi, and students can switch at any time.

**For teachers**

- Students join a class with a code or an invite link.
- The class page counts how many answers were right, and how many of those the student could also explain.
- Mistakes are grouped into misconceptions, with counts, students affected, and the change since the previous period.
- Opening a misconception shows what students wrote and can draft a 10-minute reteach plan.
- Filter by period and subject, see progress per student, and export to CSV.

**Without an account**

- "Try it now" opens a private guest student and guest teacher to switch between, in an example class with made-up classmates.
- Five ready examples open at once and run to the end even when the language model is unavailable.

## How a line is judged

The language model never decides who is right. It translates the problem and each line of working into expressions, and [SymPy](https://www.sympy.org) does the rest:

1. SymPy solves the problem from its own equations. If that disagrees with the model's expected answer, the translation is suspect and is redone.
2. Every true solution must satisfy every correct line. The first line that breaks this is the mistake.
3. The final answer must be the exact solution set, with nothing missing or extra.
4. Later lines are compared with what would follow from the mistake, so one slip is not marked twice.
5. A line in other units, such as a lens problem in centimetres, is accepted if those units are consistent.

The whiteboard follows the same rule. A broken line is shown only if SymPy finds that line false and every other line true, and a gap only if exactly one choice is right.

If SymPy cannot check a problem, the result is labelled as the tutor's reading and not as confirmed. Text shown before the solution unlocks is also compared with SymPy's answer, and rewritten if it gives the answer away.

## Layout

```
backend/
  app/engine/    parser, solver, line checks and units; runs in a separate process with time limits
  app/gemini/    API client with key rotation, prompts, output schemas
  app/tutor/     analysis, whiteboards, background jobs, hints and tries, answer leak guard
  app/examples/  ready problems and the example class for guests
  app/routers/   HTTP API
  migrations/    database schema
  tests/
frontend/
  src/pages/     screens
  src/components/
  src/lib/       API client, maths formatting, English and Hindi text
```

The backend is FastAPI, SQLAlchemy and SymPy. The frontend is React, TypeScript, Vite and Tailwind.

## Set up

You need Python 3.12 or 3.13, [uv](https://docs.astral.sh/uv/), Node.js 22.12 or later, and at least one Gemini API key.

Create `backend/.env`:

```
GEMINI_API_KEY=first-key,second-key,third-key
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | none | One or more keys, separated by commas without spaces |
| `GEMINI_MODELS` | `gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-flash-latest` | Models to try, in order |
| `DATABASE_URL` | SQLite file in `backend/data/` | SQLAlchemy database URL |
| `ALLOWED_ORIGINS` | local Vite addresses | Other browser origins that may make changes |
| `COOKIE_SECURE` | `false` | Set to `true` when served over HTTPS |

Then start both servers and open http://localhost:5173:

```sh
cd backend && uv sync && uv run uvicorn app.main:app --port 8000
cd frontend && npm install && npm run dev
```

The database is created and migrated when the backend starts.

### API keys

Keys are read only by the backend and never reach the browser or the logs, which refer to them by number. Requests rotate through the keys. A key that is rate limited, out of quota or rejected is rested, and the next one is used. If a model is overloaded on every key, the next model takes over. If it is only slow, the next model is asked too after 6 seconds and the first answer is used.

## Tests and checks

```sh
cd backend && uv run pytest && uv run ruff check . && uv run mypy
cd frontend && npm test && npm run lint && npm run build
```

The tests use a fake Gemini, so they need no key or network.

## Production

```sh
cd frontend && npm ci && npm run build
cd ../backend && uv sync --no-dev && uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The backend serves the built frontend, so only one process is needed. Put it behind HTTPS and set `COOKIE_SECURE=true`.

## Limits

- Run one backend process. Rate limits and background jobs live in memory.
- There is no password reset, because no email provider is set up.
- Geometry proofs, diagrams and some written arguments cannot be checked by algebra. They get a labelled opinion.
- Speaking needs a microphone and HTTPS (or localhost). Recordings are sent to Gemini for transcription and are not stored.
- Guest accounts are not cleaned up automatically.
- Reading handwriting can go wrong, which is why students confirm the lines first.
