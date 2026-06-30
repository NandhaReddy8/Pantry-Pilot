# 🛒 CartCurator: Intelligent Grocery & Pantry OS

CartCurator (formerly Pantry Pilot) is a production-ready household grocery intelligence and ordering operating system. Built on top of **FastAPI**, **LangGraph**, **Qdrant**, **Redis**, and **PostgreSQL**, it processes receipts using OCR/Vision LLMs, maintains a household pantry database, predicts consumption cycles, and automatically curates a live **Swiggy Instamart** cart.

---

## ✨ Features

- **⚡ Fast Groq Vision Pipeline:** Multimodal Groq Vision models process receipts in ~2–4 seconds (with local PaddleOCR fallback).
- **🧠 Semantic SKU Matching:** Connects to Qdrant vector database for sub-millisecond cached lookups and queries live Swiggy Instamart search APIs to locate matching items.
- **🛡️ Resilient Cart Curator (Self-Healing Fallbacks):**
  - **Batch Update:** Adds all high-confidence items (confidence $\ge$ 70%) to the Swiggy Instamart cart in one transaction.
  - **Quantity Cap Fallback:** Automatically intercepts and fixes `Max Per Item Quantity Limit Breached` errors by capping item quantities at 1 and retrying.
  - **Progressive (One-by-One) Fallback:** Automatically clears corrupted carts and adds items individually if some products are out of stock or unserviceable, skipping bad items instead of failing the entire cart.
- **🏠 Pantry Memory & Predictions:** Automatically logs purchase history to PostgreSQL and computes consumption cycles (e.g. Weekly vs Monthly items) to suggest refills.
- **🌐 Interactive Dashboard:** Dynamic web interface to upload bills, monitor real-time execution logs, track inventory, and view your current Swiggy Instamart cart.

---

## 📂 Repository Structure

```text
├── app/
│   ├── api/                   # Interface Layer (FastAPI Routers)
│   │   ├── endpoints/         # Endpoint modules grouped by business domains
│   │   │   ├── health.py      # System health & database connectivity
│   │   │   ├── swiggy.py      # Instamart catalog search, cart & checkout APIs
│   │   │   ├── food.py        # Swiggy Food restaurant search & ordering APIs
│   │   │   ├── dineout.py     # Dineout table reservation APIs
│   │   │   ├── receipt.py     # Receipt preprocessing & OCR APIs
│   │   │   └── orchestration.py# LangGraph end-to-end receipt pipeline API
│   │
│   ├── core/                  # Configuration & Infrastructure Layer
│   │   ├── config.py          # Central Pydantic Settings & environment validator
│   │   ├── database.py        # SQLAlchemy Postgres engine & session setup
│   │   ├── redis_client.py    # Redis caching connection factory
│   │   └── ollama_client.py   # Local Ollama client wrapper
│   │
│   ├── models/                # ORM Models (PantryItems, PurchaseHistory, Schedules)
│   │   └── models.py          
│   │
│   ├── services/              # Core Business Logic Layer
│   │   ├── swiggy_mcp.py      # Low-level Swiggy MCP JSON-RPC protocol client
│   │   ├── address_service.py # Instamart address manager
│   │   ├── cart_service.py    # Instamart cart mutation & fallback recovery
│   │   ├── order_service.py   # Instamart checkout & order tracking manager
│   │   ├── receipt_service.py # Image preprocessing & LLM receipt extraction
│   │   ├── qdrant_client_service.py # Qdrant semantic product embedding cache
│   │   ├── sku_matching_service.py  # Confidence reranker & Swiggy catalog matcher
│   │   └── workflow_orchestration.py# LangGraph DAG state-machine orchestrator
│   │
│   ├── static/                # Frontend Web Application (HTML/CSS/JS)
│   │   ├── index.html         
│   │   ├── index.css          
│   │   └── app.js             
│   │
│   └── main.py                # App entrypoint (registers routers & serves static frontend)
│
├── docker-compose.yml         # Containerized databases (Postgres, Redis, Qdrant)
├── requirements.txt           # Python library dependencies
├── test_conn.py               # Connectivity diagnostic script
├── test_mcp.py                # Swiggy MCP validation script
├── .env.example               # Environment template for developers
└── .env                       # Local environment configuration (Git ignored)
```

---

## 🛠️ Getting Started

### 1. Run Database Services
Start the PostgreSQL, Redis, and Qdrant backend containers:
```bash
docker compose up -d
```
Verify databases are reachable:
```bash
python test_conn.py
```

### 2. Configure Environment Variables
Copy the template and configure your keys:
```bash
cp .env.example .env
```
Open `.env` and configure your `GROQ_API_KEY`, `SWIGGY_ACCESS_TOKEN`, and `SWIGGY_ACCESS_TOKEN_EXPIRES_AT` values.

### 3. Install Dependencies
Set up your virtual environment and install the required packages:
```bash
python -m venv venv
venv\Scripts\activate  # On macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

### 4. Start the Application
Launch the dev server:
```bash
python -m uvicorn app.main:app --reload
```
Navigate to:
- **Web Dashboard:** [http://localhost:8000/](http://localhost:8000/)
- **Swagger Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🔄 Receipt Processing DAG Workflow (LangGraph)

```mermaid
graph TD
    A[Start: Upload File] --> B[ocr: Image Preprocessing]
    B --> C[validation: Groq Vision / LLM Parsing]
    C --> D[sku_matching: Parallel Instamart Catalog Match]
    D --> E[cart_curator: Self-Healing Cart Mutation]
    E --> F{Is Clarification Flagged?}
    F -->|Yes| G[End Early: Wait for User Clarification]
    F -->|No| H[pantry_memory: Log History & Predict Next Refill]
    H --> I[End: Cart & Inventory Ready]
```

1. **OCR & Parsing (`ocr`, `validation`):** The receipt image is uploaded, preprocessed (grayscale, thresholding), and parsed by the Vision model into structured JSON items.
2. **SKU Matching (`sku_matching`):** Parsed items are queried concurrently against the live Swiggy Instamart catalog (limited via semaphore to prevent 429 errors).
3. **Cart Curation (`cart_curator`):** Auto-adds matched products with confidence $\ge 70\%$. If Swiggy returns quantity limit breaches or unserviceable address/out-of-stock messages, it runs the self-healing fallbacks (quantity capping or one-by-one updates).
4. **Clarification Routing:** If any item requires manual selection (confidence $< 70\%$), the pipeline pauses and prompts the user on the dashboard. Otherwise, it updates the postgres pantry memory database.
