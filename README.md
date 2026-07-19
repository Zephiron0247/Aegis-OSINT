# OSINT Investigative Agent — Setup & Run

## 1. Get your two free API keys (5 minutes)

**Groq (the LLM — free, no card needed)**
1. Go to https://console.groq.com/keys
2. Sign in with email or Google
3. Create an API key, copy it

**Tavily (the search tool — free, no card needed)**
1. Go to https://tavily.com and sign up
2. Grab your API key from the dashboard (starts with `tvly-`)
3. Free tier = 1,000 search credits/month — one investigation run uses roughly 5 credits (one search per sub-question), so you have huge headroom for testing.

## 2. Configure your keys

```bash
cp .env.example .env
```
Open `.env` and paste in your two real keys.

## 3. Install backend dependencies

From the project root (the folder with `requirements.txt` in it):

```bash
python -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 4. Run the backend

Still from the project root (important — NOT from inside `backend/`, otherwise the imports break):

```bash
uvicorn backend.main:app --reload --port 8000
```

You should see it come up on `http://localhost:8000`. Test it's alive:
```bash
curl http://localhost:8000/health
```

## 5. Run the frontend

The frontend is a single static HTML file — no build step needed, which saves you time today.
Just open `frontend/index.html` directly in your browser (double-click it, or right-click → Open With Browser).

If your browser blocks the API call due to file:// restrictions, instead run a tiny local server from the `frontend/` folder:
```bash
cd frontend
python -m http.server 5500
```
Then visit `http://localhost:5500`.

## 6. Test it

Type something like:
> Investigate Notion Labs for due diligence

and hit Investigate. Watch the left panel fill with the agent's reasoning trace in real time (well — right after the backend finishes; see the note in index.html about upgrading to streaming if you have spare time), and the right panel with confidence-scored, cited findings.

## Known things to double check before demo day

- **Rate limits**: Groq free tier is ~30 requests/minute. Each investigation makes several LLM calls (1 plan + 1 verify per sub-question + 1 synthesis) — roughly 6-8 calls per run. Don't spam the button back-to-back during testing or you'll get a 429 error.
- **Tavily search depth**: currently set to `"basic"` in `tools/search.py` to save credits. If results feel thin, you can bump specific calls to `"advanced"` — it costs more credits but pulls richer content.
- **Fetch tool**: `tools/fetch.py` exists but isn't wired into the main loop yet — currently the verifier works off Tavily's snippets, which is enough for a good demo. If you have spare time, wire it in for sources that end up in High-confidence claims, so quotes are pulled from full pages instead of snippets.
- **Scope discipline**: keep your test queries to companies/organizations, not private individuals — both for the ethics point and because that's the story the whole app is built around.
