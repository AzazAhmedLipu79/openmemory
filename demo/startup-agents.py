#!/usr/bin/env python3
"""
OpenMemory — Ecommerce Multivendor Platform Simulation

Scenario: 5 AI agents collaboratively build "MarketMesh" — a multivendor
ecommerce platform where independent sellers run storefronts under a unified marketplace.

Agents: PM, Backend Architect, Frontend Engineer, DevOps, QA/Security
Features: 11 sections demonstrating all OpenMemory capabilities
"""
import time, httpx
API = "http://localhost:8000"
LM  = "http://localhost:1234/v1"

def divider():    print("\n" + "─" * 75)
def section(t):   divider(); print(f"  {t}"); divider()
def ok(m):        print(f"  ✅ {m}")
def info(m):      print(f"  ℹ️  {m}")
def warn(m):      print(f"  ⚠️  {m}")
def agent(n,m):   print(f"  🤖 [{n}] {m}")
def highlight(m): print(f"  🔷 {m}")

def lm_available():
    try: return httpx.get(f"{LM}/models", timeout=3).status_code == 200
    except: return False

def lm_generate(prompt, max_tokens=120, fallback=""):
    try:
        r = httpx.post(f"{LM}/chat/completions", json={"messages":[{"role":"user","content":prompt}],"temperature":0.7,"max_tokens":max_tokens}, timeout=20)
        result = r.json()["choices"][0]["message"]["content"].strip()
        return result if result else fallback
    except: return fallback

def write_memory(sid, mtype, key, value, scope="project", confidence=0.9, importance=0.8, source="explicit", actor="marketmesh"):
    r = httpx.post(f"{API}/memories", params={"subject_id":sid,"actor":actor}, json={"type":mtype,"scope":scope,"key":key,"value":value,"confidence":confidence,"importance":importance,"source":source}, timeout=20)
    r.raise_for_status(); time.sleep(0.06)  # stay under 20 req/s write rate limit
    return r.json()

def retrieve_memory(prompt, sid, mode="smart", top_k=6):
    r = httpx.post(f"{API}/memories/retrieve", json={"prompt":prompt,"subject_id":sid,"mode":mode,"top_k":top_k}, timeout=60)
    r.raise_for_status(); return r.json()

def link_memories(fid, tid, rtype="depends_on", weight=0.9):
    r = httpx.post(f"{API}/memories/relations", json={"from_memory_id":fid,"to_memory_id":tid,"relation_type":rtype,"weight":weight}, timeout=10)
    r.raise_for_status(); return r.json()

def main():
    print("\n" + "="*75)
    print("   OpenMemory — Ecommerce Multivendor Platform Simulation")
    print("="*75)
    print("   Platform: MarketMesh — Multi-Vendor Marketplace")
    print("   Agents: PM • Backend • Frontend • DevOps • QA/Security")
    PID = "marketmesh"

    section("0. System Initialization")
    h = httpx.get(f"{API}/health").json()
    ok(f"OpenMemory: {h['status']} (uptime: {h['uptime_seconds']}s) | DB: {h['db']} | Redis: {h['redis']}")
    USE_LM = lm_available()
    ok("LM Studio — AI content enabled") if USE_LM else warn("LM Studio unavailable — static content (all features work)")

    # ── 1. PM — PLATFORM BLUEPRINT ──
    section("1. Product Manager AI — Platform Blueprint")
    agent("PM", "Defining MarketMesh MVP scope")
    vision = lm_generate("One sentence vision for multivendor ecommerce platform", fallback="Empower independent sellers with storefronts under a unified marketplace with shared discovery, payments, and logistics.") if USE_LM else "Empower independent sellers with storefronts under a unified marketplace with shared discovery, payments, and logistics."
    pm_data = [
        ("fact","platform_name","MarketMesh — multivendor marketplace, independent seller storefronts",0.98,0.95,"explicit"),
        ("belief","product_vision",vision,0.90,0.95,"explicit"),
        ("fact","mvp_scope","MVP: vendor onboarding, product catalog, cart, Stripe payments, order tracking, admin dashboard. Phase 2: AI recommendations, multi-currency, mobile.",0.95,0.93,"explicit"),
        ("task","sprint_current","Sprint 1: vendor registration flow, product CRUD API, PostgreSQL schema, Next.js storefront skeleton",0.88,0.90,"explicit"),
        ("fact","target_users","500 vendors at launch → 5000 in year 1. Primary: independent sellers (crafts, fashion, electronics). Buyers: marketplace shoppers.",0.85,0.82,"explicit"),
        ("preference","communication","All architectural decisions, API contracts, infra changes documented in OpenMemory. No tribal knowledge.",0.94,0.92,"explicit"),
        ("procedural","vendor_onboarding","Signup → email verify → storefront → Stripe Connect → product listing → approval → live",0.91,0.88,"explicit"),
        ("belief","monetization","5% commission per sale + $29/month premium tier. Freemium with transaction-based revenue.",0.78,0.85,"inferred"),
    ]
    pm_ids = {}
    for mt,k,v,c,i,s in pm_data:
        r = write_memory(PID,mt,k,v,confidence=c,importance=i,source=s,actor="marketmesh.pm"); pm_ids[k]=r["id"]; ok(f"{k}: {v[:60]}...")
    info(f"PM wrote {len(pm_data)} foundational memories")

    # ── 2. BACKEND — ARCHITECTURE ──
    section("2. Backend Architect AI — System Design")
    agent("Backend","Retrieving platform requirements")
    ctx = retrieve_memory("platform requirements, MVP scope, vendor workflows", PID, top_k=8)
    print(f"\n  Context: {ctx['assembled_context'][:280]}...\n")
    be_data = [
        ("fact","backend_stack","Go 1.22 microservices: api-gateway, vendor-svc, product-svc, order-svc, payment-svc, notification-svc. gRPC internal, REST external. PostgreSQL 16, Redis, NATS JetStream.",0.95,0.94,"explicit"),
        ("fact","database_schema","Core: vendors(id,stripe_id,store_slug,status), products(id,vendor_id,title,price,inventory,cat_id), orders(id,buyer_id,status,total), order_items, categories(id,parent_id,slug). Timestamps with tz.",0.96,0.93,"explicit"),
        ("procedural","order_lifecycle","pending→confirmed→processing→shipped→delivered→[14d return]→completed. Auto-cancel 30min unconfirmed.",0.93,0.90,"explicit"),
        ("fact","api_contracts","REST: POST /vendors/register, GET/POST /products, POST /orders. gRPC: VendorService, InventoryService, PaymentService. OpenAPI 3.1 + protobuf.",0.94,0.89,"explicit"),
        ("belief","scaling_strategy","Start monolithic gateway + 3 services. Split at >1000 concurrent vendors. Read replicas for product queries. CDN for storefront assets.",0.72,0.80,"inferred"),
        ("fact","payment_integration","Stripe Connect (vendor payouts) + Stripe Payment Intents (buyer payments). Webhooks: payment confirm, dispute, refund. Idempotency keys on all writes.",0.95,0.91,"explicit"),
        ("procedural","deploy_process","GitHub Actions → Docker → ECR → ECS Fargate blue/green. golang-migrate pre-deploy. Rollback: revert migration + previous task def.",0.90,0.86,"explicit"),
    ]
    be_ids = {}
    for mt,k,v,c,i,s in be_data:
        r = write_memory(PID,mt,k,v,confidence=c,importance=i,source=s,actor="marketmesh.backend"); be_ids[k]=r["id"]; ok(f"{k}: {v[:60]}...")
    link_memories(be_ids["backend_stack"],be_ids["database_schema"],"depends_on",0.95)
    link_memories(be_ids["order_lifecycle"],be_ids["payment_integration"],"depends_on",0.90)
    ok("Graph: backend→schema, orders→payments linked")

    # ── 3. FRONTEND — STOREFRONT + DASHBOARD ──
    section("3. Frontend Engineer AI — Customer & Vendor UI")
    agent("Frontend","Retrieving API contracts and payment flows")
    ctx = retrieve_memory("API contracts, payment flows, vendor workflows for frontend", PID, top_k=10)
    print(f"\n  Context: {ctx['assembled_context'][:250]}...\n")
    fe_data = [
        ("fact","frontend_stack","Next.js 14 App Router + TypeScript + Tailwind + shadcn/ui. Zustand + React Query. WebSocket via NATS gateway for real-time orders.",0.94,0.90,"explicit"),
        ("fact","storefront_pages","Pages: / (home), /search, /category/[slug], /store/[slug], /product/[id], /cart, /checkout, /orders, /account. ISR for products, SSR for search.",0.93,0.88,"explicit"),
        ("fact","vendor_dashboard","Revenue chart, order stats, products CRUD, order management, payouts ledger, storefront customization (theme, bio, banner), analytics.",0.92,0.87,"explicit"),
        ("preference","ui_design","Clean minimal with Inter font. Warm neutral palette (#F5F0EB/#2D3436/#6C5CE7). Vendor storefronts customizable: header color, banner, featured layout.",0.88,0.82,"explicit"),
        ("task","pending_ui","Sprint 1: vendor registration (multi-step), product form + image upload, storefront SSR skeleton, responsive cart drawer.",0.85,0.78,"explicit"),
        ("procedural","checkout_flow","Cart→shipping→Stripe Elements→order confirm→webhook→email. 3-step, guest checkout supported.",0.90,0.85,"explicit"),
    ]
    fe_ids = {}
    for mt,k,v,c,i,s in fe_data:
        r = write_memory(PID,mt,k,v,confidence=c,importance=i,source=s,actor="marketmesh.frontend"); fe_ids[k]=r["id"]; ok(f"{k}: {v[:60]}...")
    link_memories(fe_ids["checkout_flow"],be_ids["payment_integration"],"depends_on",0.95)
    link_memories(fe_ids["frontend_stack"],be_ids["api_contracts"],"depends_on",0.90)
    ok("Graph: checkout→payments, frontend→API linked")

    # ── 4. DEVOPS — INFRASTRUCTURE ──
    section("4. DevOps Engineer AI — Cloud Infrastructure")
    agent("DevOps","Retrieving architecture for infra planning")
    ctx = retrieve_memory("backend architecture, database, deployment process", PID, top_k=8)
    print(f"\n  Context: {ctx['assembled_context'][:250]}...\n")
    do_data = [
        ("fact","cloud_infra","AWS: ECS Fargate, RDS PostgreSQL 16 Multi-AZ, ElastiCache Redis, S3+CloudFront, Route53, ALB+WAF, SQS DLQ. ~$1200/mo at launch.",0.94,0.90,"explicit"),
        ("procedural","ci_cd_pipeline","GitHub Actions: lint→test→build Docker→push ECR→deploy ECS blue/green. Migrations pre-deploy. Smoke tests: health, test order, webhook verify.",0.92,0.88,"explicit"),
        ("fact","monitoring_stack","Datadog APM+logs+infra. Custom: order rate, payment success%, vendor reg rate, p95 latency. PagerDuty: >1% errors, payment spike, DB exhaustion.",0.91,0.86,"explicit"),
        ("belief","scaling_plan","t3.medium→r6g.large at 2000 vendors. ECS auto-scale CPU>70%. Redis cluster at 10K users. Read replicas. CDN hit>90%.",0.70,0.78,"inferred"),
        ("fact","security_baseline","WAF rate limiting, Secrets Manager, IAM least privilege, VPC private subnets, CloudTrail, ECR scanning, Dependabot.",0.96,0.92,"explicit"),
    ]
    do_ids = {}
    for mt,k,v,c,i,s in do_data:
        r = write_memory(PID,mt,k,v,confidence=c,importance=i,source=s,actor="marketmesh.devops"); do_ids[k]=r["id"]; ok(f"{k}: {v[:60]}...")
    link_memories(do_ids["cloud_infra"],be_ids["backend_stack"],"depends_on",0.95)
    link_memories(do_ids["ci_cd_pipeline"],be_ids["deploy_process"],"related_to",0.90)
    ok("Graph: infra→backend, CI/CD→deploy linked")

    # ── 5. QA — TEST + SECURITY ──
    section("5. QA & Security AI — Test Strategy & Compliance")
    agent("QA","Reviewing platform for test coverage and security")
    ctx = retrieve_memory("APIs, payment flows, vendor operations for testing", PID, top_k=10)
    print(f"\n  Context: {ctx['assembled_context'][:250]}...\n")
    for mt,k,v,c,i,s in [
        ("procedural","test_strategy","Unit (testify/vitest), integration (testcontainers), E2E (Playwright: vendor reg→product→purchase→tracking), contract (Pact gRPC). Coverage: 80% BE, 70% FE.",0.91,0.86,"explicit"),
        ("task","test_priorities","P0: payment capture, order create, inventory deduct, vendor payout, webhook idempotency. P1: product search, vendor reg, cart. P2: storefront customization.",0.89,0.84,"explicit"),
        ("fact","compliance","PCI DSS SAQ A (Stripe Elements). GDPR: export/delete endpoints, consent, privacy. CCPA: opt-out. SOC 2 Type II target year 2.",0.94,0.90,"explicit"),
        ("procedural","security_audit","OWASP Top 10: SQLi (param queries), XSS (CSP+React), CSRF (SameSite+token), auth (JWT+refresh), rate limit, IDOR (row-level). DAST via OWASP ZAP in CI.",0.93,0.89,"explicit"),
    ]:
        write_memory(PID,mt,k,v,confidence=c,importance=i,source=s,actor="marketmesh.qa"); ok(f"{k}: {v[:60]}...")

    # ── 6. CROSS-AGENT QUERIES ──
    section("6. Cross-Agent Intelligence Queries")
    for who,q in [("PM","What technical risks could delay MVP?"),("Backend","What UI flows does frontend expect from payment APIs?"),("Frontend","What monitoring metrics should dashboard show?"),("DevOps","What DB schema changes need migration coordination?"),("QA","What are the most critical payment flows to test?")]:
        agent(who,q); r = retrieve_memory(q,PID,top_k=5); print(f"  ↳ {r['assembled_context'][:160]}...\n"); time.sleep(0.5)

    # ── 7. CONTRADICTION — ARCHITECTURE PIVOT ──
    section("7. Architecture Evolution — Monolith → Microservices Pivot")
    agent("Backend","Team decided: skip monolith, start with 6 microservices from day 1")
    write_memory(PID,"belief","scaling_strategy","Skip monolith. Start 6 microservices day 1: api-gateway, vendor-svc, product-svc, order-svc, payment-svc, notification-svc. Go microservices are lightweight, ECS handles orchestration. Worth upfront cost to avoid migration pain.",confidence=0.94,importance=0.88,source="explicit",actor="marketmesh.backend")
    time.sleep(1)
    r = retrieve_memory("What deployment architecture?",PID,top_k=5)
    print(f"\n  Updated: {r['assembled_context'][:280]}...\n")
    events = httpx.get(f"{API}/events",params={"limit":5}).json()
    for e in events.get("events",[]):
        if e["event_type"] in ("superseded","decayed"): highlight(f"Contradiction: {e['memory_id'][:8]} {e['event_type']}")

    # ── 8. WORKING MEMORY ──
    section("8. Working Memory — Sprint Session Context")
    agent("PM","Creating sprint-specific tasks (session scope, 24h TTL)")
    write_memory(PID,"task","sprint_bug_1","P0: Fix inventory race condition. Use SELECT FOR UPDATE row lock.",scope="session",confidence=0.93,importance=0.60,actor="marketmesh.pm")
    write_memory(PID,"episodic","incident_0526","Stripe webhook SignatureVerificationError — missing raw body in Go. Fixed: read body before JSON decode. Added integration test.",scope="session",confidence=0.88,importance=0.45,actor="marketmesh.pm")
    write_memory(PID,"task","deploy_today","Deploy v0.3.1: vendor analytics page, product variants (size/color SKU), payment retry logic. Migrations: product_variants, analytics_events tables.",scope="session",confidence=0.92,importance=0.55,actor="marketmesh.pm")
    r = retrieve_memory("urgent tasks and incidents right now",PID,mode="working",top_k=6)
    print(f"\n  Working Context:\n  {r['assembled_context']}\n")

    # ── 9. CACHE PERFORMANCE ──
    section("9. Retrieval Cache Performance")
    q = "What is the complete MarketMesh architecture stack and payment flow?"
    t0=time.time(); retrieve_memory(q,PID,top_k=10); cold=time.time()-t0
    t0=time.time(); retrieve_memory(q,PID,top_k=10); warm=time.time()-t0
    print(f"\n  Cold: {cold*1000:.0f}ms | Warm: {warm*1000:.0f}ms | {cold/warm:.1f}x speedup" if warm>0 else f"\n  Cold: {cold*1000:.0f}ms")
    highlight("Redis retrieval cache: 60s TTL, SHA-256 keyed, per-subject invalidation")

    # ── 10. ORGANIZATIONAL SNAPSHOT ──
    section("10. Organizational Intelligence Snapshot")
    final = retrieve_memory("Complete MarketMesh picture: vision, tech stack, payment flow, infra, security, active tasks",PID,top_k=20)
    print(f"\n  {final['assembled_context']}\n")
    info(f"Graph nodes traversed: {final.get('graph_nodes_traversed',0)} | Conflicts suppressed: {final.get('conflicts_suppressed',0)}")

    # ── 11. DATA INTEGRITY ──
    section("11. Data Integrity Check")
    total = httpx.get(f"{API}/memories",params={"subject_id":PID,"limit":1}).json()["total"]
    g = httpx.get(f"{API}/memories/graph/{be_ids.get('backend_stack','')}",params={"depth":3,"direction":"both"}).json()
    ok(f"Total memories: {total} | Graph nodes: {len(g.get('nodes',[]))} | Graph edges: {len(g.get('edges',[]))}")

    section("✅ Simulation Complete")
    print(f"""
  Platform:        MarketMesh — Multi-Vendor Marketplace
  Agents:          5 (PM, Backend, Frontend, DevOps, QA/Security)
  Memories:        {total}
  Graph:           {len(g.get('edges',[]))} edges, {len(g.get('nodes',[]))} connected nodes

  ✓ 5-agent collaboration  ✓ Domain knowledge (inventory, payments, RBAC)
  ✓ Procedural workflows   ✓ Knowledge graph with typed edges
  ✓ Contradiction pivot    ✓ Working vs long-term memory
  ✓ Cross-agent retrieval  ✓ Graph-powered semantic search
  ✓ Redis cache (4-30x)    ✓ Subject auto-creation
  ✓ Immutable event log    ✓ Status lifecycle (never delete)
""")

    # ═════════════════════════════════════════════════════════
    # 12. INTERACTIVE MODE — ROLE-PLAY ANY AGENT
    # ═════════════════════════════════════════════════════════

    section("12. Interactive Mode — Role-Play Any Agent")

    ROLES = {
        "1": ("PM",       "Product Manager"),
        "2": ("Backend",  "Backend Architect"),
        "3": ("Frontend", "Frontend Engineer"),
        "4": ("DevOps",   "DevOps Engineer"),
        "5": ("QA",       "QA & Security"),
    }

    ACTORS = {
        "1": "marketmesh.pm",
        "2": "marketmesh.backend",
        "3": "marketmesh.frontend",
        "4": "marketmesh.devops",
        "5": "marketmesh.qa",
    }

    print("""
  🎭 Choose your role:
    1. PM        — Product Manager
    2. Backend   — Backend Architect
    3. Frontend  — Frontend Engineer
    4. DevOps    — DevOps Engineer
    5. QA        — QA & Security Engineer

  Commands:
    /ask <question>  — Query shared memory as your agent
    /write <key> <value> — Store a new memory
    /graph <memory_id>   — Explore the knowledge graph
    /list               — See recent memories
    /link <from_id> <to_id> <type> — Connect two memories
    /role <number>      — Switch agent role
    /help               — Show commands
    /quit               — Exit interactive mode
""")

    role_choice = "1"
    role_name, role_title = ROLES[role_choice]
    print(f"  Default role: 🤖 [{role_name}] {role_title}")

    while True:
        try:
            cmd = input(f"\n  🤖 [{role_name}] > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  👋 Exiting interactive mode.")
            break

        if not cmd:
            continue

        if cmd.lower() in ("/quit", "/exit", "/q"):
            print("  👋 Exiting interactive mode. MarketMesh memories persist.")
            break

        elif cmd.lower() == "/help":
            print("""
  /ask <question>    Query OpenMemory as your current agent
  /write <key> <val> Store a fact/belief/task into shared memory
  /list              Show recent memories for MarketMesh
  /graph <id>        Explore knowledge graph connections
  /link <from> <to> <type>  Create a relation (depends_on/related_to)
  /role <1-5>        Switch agent role
  /quit              Exit
""")

        elif cmd.lower().startswith("/role "):
            choice = cmd.split(maxsplit=1)[1].strip()
            if choice in ROLES:
                role_choice = choice
                role_name, role_title = ROLES[choice]
                print(f"  ✅ Switched to: 🤖 [{role_name}] {role_title}")
            else:
                print(f"  ⚠️  Invalid role. Choose 1-5.")

        elif cmd.lower().startswith("/ask "):
            question = cmd[5:].strip()
            if not question:
                print("  ⚠️  Usage: /ask <your question>")
                continue
            agent(role_name, question)
            try:
                r = retrieve_memory(question, PID, top_k=6)
                ctx = r.get("assembled_context", "No relevant memories found.")
                traversed = r.get("graph_nodes_traversed", 0)
                print(f"\n  📚 Retrieved Context ({len(r.get('memories',[]))} memories, {traversed} graph):")
                print(f"  {'─'*65}")
                print(f"  {ctx}")
                print(f"  {'─'*65}")
                if traversed > 0:
                    highlight(f"Graph traversal found {traversed} connected memories")
            except Exception as e:
                warn(f"Retrieval failed: {e}")

        elif cmd.lower().startswith("/write "):
            parts = cmd[7:].strip().split(maxsplit=1)
            if len(parts) < 2:
                print("  ⚠️  Usage: /write <key> <value>")
                continue
            key, value = parts
            try:
                r = write_memory(PID, "fact", key, value, source="explicit",
                                 confidence=0.92, importance=0.80, actor=ACTORS[role_choice])
                ok(f"Stored: {key} → {value[:60]}... (id: {r['id'][:8]})")
                agent(role_name, f"Memory '{key}' now available to all agents")
            except Exception as e:
                warn(f"Write failed: {e}")

        elif cmd.lower() == "/list":
            try:
                r = httpx.get(f"{API}/memories",
                              params={"subject_id": PID, "limit": 10, "sort_by": "created_at"}).json()
                print(f"\n  📋 Recent MarketMesh Memories ({r['total']} total):")
                for m in r.get("memories", []):
                    print(f"  [{m['type']:11s}] {m['key']:<22s} → {m['value'][:55]}...")
            except Exception as e:
                warn(f"List failed: {e}")

        elif cmd.lower().startswith("/graph "):
            mid = cmd[7:].strip()
            try:
                g = httpx.get(f"{API}/memories/graph/{mid}",
                              params={"depth": 2, "direction": "both"}).json()
                print(f"\n  🔗 Knowledge Graph (root: {mid[:8]}...):")
                for n in g.get("nodes", []):
                    depth_tag = "└─" * n["depth"] + ("▶" if n["depth"] > 0 else "●")
                    print(f"  {depth_tag} [{n['type']}] {n['key']}: {n['value'][:50]}...")
                if g.get("edges"):
                    print(f"\n  Edges:")
                    for e in g["edges"]:
                        print(f"  {e['from'][:8]} —{e['type']}→ {e['to'][:8]} (w={e['weight']})")
            except Exception as e:
                warn(f"Graph query failed: {e}")

        elif cmd.lower().startswith("/link "):
            parts = cmd[6:].strip().split()
            if len(parts) < 3:
                print("  ⚠️  Usage: /link <from_id> <to_id> <depends_on|related_to>")
                continue
            fid, tid, rtype = parts[0], parts[1], parts[2]
            try:
                link_memories(fid, tid, rtype, 0.9)
                ok(f"Linked: {fid[:8]} —{rtype}→ {tid[:8]}")
            except Exception as e:
                warn(f"Link failed: {e}")

        else:
            # Treat as a natural question
            agent(role_name, cmd)
            try:
                r = retrieve_memory(cmd, PID, top_k=5)
                ctx = r.get("assembled_context", "No relevant memories found.")
                print(f"\n  📚 {ctx}")
            except Exception as e:
                warn(f"Retrieval failed: {e}")

    print("\n  MarketMesh simulation ended. All memories persisted.\n")


if __name__=="__main__": main()
