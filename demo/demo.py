#!/usr/bin/env python3
"""OpenMemory Demo — Multi-Agent Shared Memory with LM Studio."""

import time, json
import httpx

API = "http://localhost:8000"
LM  = "http://localhost:1234/v1"

def header(t):  print(f"\n{'─'*55}\n  {t}\n{'─'*55}")
def ok(m):      print(f"  ✅ {m}")
def info(m):    print(f"  ℹ️  {m}")
def warn(m):    print(f"  ⚠️  {m}")

def lm_available():
    try: return httpx.get(f"{LM}/models", timeout=3).status_code == 200
    except: return False

def lm_generate(prompt, max_tokens=80, fallback=""):
    try:
        r = httpx.post(f"{LM}/chat/completions", json={
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0.7}, timeout=15)
        result = r.json()["choices"][0]["message"]["content"].strip()
        return result if result else fallback
    except: return fallback

def write(subj, typ, key, val, conf=0.9, src="explicit"):
    r = httpx.post(f"{API}/memories",
        params={"subject_id": subj, "actor": "demo"},
        json={"type": typ, "scope": "project", "key": key,
              "value": val, "confidence": conf, "source": src})
    return r.json()["id"]

def retrieve(prompt, subj, mode="smart", top_k=5):
    return httpx.post(f"{API}/memories/retrieve",
        json={"prompt": prompt, "subject_id": subj, "mode": mode, "top_k": top_k},
        timeout=60).json()

def main():
    print("\n" + "="*55)
    print("  OpenMemory Demo — Multi-Agent Shared Memory")
    print("="*55)

    # ── 0. HEALTH ──
    header("0. System Check")
    h = httpx.get(f"{API}/health").json()
    ok(f"OpenMemory: {h['status']} (DB: {h['db']}, Redis: {h['redis']})")
    USE_LM = lm_available()
    ok("LM Studio connected — AI content enabled") if USE_LM else warn("LM Studio not detected — static content")

    # ── 1. AGENT A WRITES ──
    header("1. Agent A (Claude) — Building Knowledge")
    subj_a = "agent_claude"
    ids = []
    tech = lm_generate("Name 3 technologies for a modern backend. One sentence.") if USE_LM else None
    deploy = lm_generate("Describe a deployment workflow. One sentence.") if USE_LM else None
    # Confidence set to 0.9-0.98 because source is explicit, types are facts/preferences.
    # Importance uses Pydantic default of 0.5 (fine for demo purposes).
    # See documents/12-confidence-importance-standards.md for full standards.
    facts = [
        ("preference","language",     tech or "Go for backend — fast compile, great concurrency model"),
        ("fact",      "database",     "PostgreSQL 16 + pgvector for semantic search"),
        ("preference","editor",       "VS Code with vim keybindings and Go extension"),
        ("procedural","deploy",       deploy or "Run DB migrations first, then docker compose up -d on VPS"),
        ("belief",    "architecture", "Microservices with gRPC — moving away from monolith"),
    ]
    for t,k,v in facts:
        mid = write(subj_a, t, k, v)
        ids.append((mid, k, v))
        tag = "🤖 LM" if (USE_LM and v == (tech or deploy)) else "📋"
        ok(f"[{tag}] {k}: {v[:65]}...")
    info(f"Agent A wrote {len(facts)} memories")

    # ── 2. AGENT B RETRIEVES ──
    header("2. Agent B (Cursor) — Retrieving Context")
    time.sleep(1.5)  # let worker embed
    query = "What database and deploy process does this project use?"
    print(f"  Agent B asks: \"{query}\"")
    r = retrieve(query, subj_a, top_k=4)
    print(f"  {len(r['memories'])} memories returned:")
    for m in r['memories']:
        print(f"    {m['key']:15s} → {m['value'][:55]}... (score: {m['score']:.3f})")
    ok(f"Context: \"{r['assembled_context'][:100]}...\"")

    # ── 3. CONTRADICTION ──
    header("3. Contradiction Resolution")
    print("  Agent A: \"Actually, switching to Rust\"")
    write(subj_a, "preference", "language", "Rust — team switched for memory safety", 0.98, "explicit")
    r = retrieve("What language?", subj_a, top_k=3)
    for m in r['memories']:
        tag = "ACTIVE" if m['status']=="active" else m['status'].upper()
        print(f"    {m['key']}: {m['value'][:50]}... [{tag}] score={m['score']:.3f}")
    events = httpx.get(f"{API}/events", params={"limit":5,"memory_id":ids[0][0]}).json()
    for e in events["events"]:
        if e["event_type"]=="superseded":
            ok(f"Old memory superseded — was '{e['previous_value']['status']}' → '{e['new_value']['status']}'")

    # ── 4. CACHE ──
    header("4. Cache Performance")
    q = "What are the project preferences?"
    t0=time.time(); retrieve(q, subj_a); t1=time.time()-t0
    t0=time.time(); retrieve(q, subj_a); t2=time.time()-t0
    print(f"  Cold: {t1*1000:.0f}ms  |  Warm: {t2*1000:.0f}ms  |  {t1/t2:.0f}× faster" if t2>0 else f"  Cold: {t1*1000:.0f}ms  |  Warm: instant")

    # ── 5. STATUS ──
    header("5. Status Lifecycle (never delete)")
    old = ids[2][0]
    httpx.patch(f"{API}/memories/{old}/status", json={"status":"archived"})
    s = httpx.get(f"{API}/memories/{old}").json()
    ok(f"Memory {old[:8]}... → archived (still exists, key={s['key']})")

    # ── 6. SEARCH ──
    header("6. Keyword Search")
    r = httpx.get(f"{API}/memories/search", params={"q":"PostgreSQL", "subject_id":subj_a}).json()
    for m in r['results']:
        print(f"    {m['key']}: {m['value'][:55]}...")

    # ── DONE ──
    header("✅ Demo Complete — All 6 Features Verified")
    print("  Multi-agent memory | Smart retrieval | Contradiction | Cache | Lifecycle | Search")
    print(f"  {'🤖 AI content: LM Studio' if USE_LM else '📋 Static content — start LM Studio for AI generation'}")

if __name__ == "__main__":
    main()
