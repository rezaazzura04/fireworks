"""P3.2a geographic foundation (Indonesia territorial classification), INDEPENDENT of the application.

Guarantees (each one is pinned by tests/test_geo_independence.py):
 * nothing in this package imports `app` (FastAPI, the database layer, the scheduler, ingest, config), `sqlite3`, `httpx`, `dotenv`;
 * nothing here opens a database, reads `.env`, touches the network, or writes anywhere except where a caller names an explicit output path;
 * nothing here is called by the application: the application's behaviour (ingest, KPIs, API, frontend) is unchanged by its presence;
 * no boundary dataset is bundled: layers are supplied by the caller (synthetic geometries in the tests).
Runtime dependencies: the standard library and shapely/numpy (already pinned for the application)."""
