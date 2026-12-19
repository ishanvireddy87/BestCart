# BestCart web

React + TypeScript, built with Vite. In development it proxies the API on 127.0.0.1:8000.

    npm install
    npm run dev        # http://localhost:5173 (start the API first)
    npm test
    npm run build

The API types are generated, never hand-written. After an API change, from the repository root:

    python -c "from bestcart.api.contract import write_openapi; write_openapi()"
    cd web && npm run types
