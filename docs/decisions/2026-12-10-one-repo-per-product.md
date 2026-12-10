# 2026-12-10: One repository per product

- Vivek decided (10 Dec, project chat): one repository for each product. This repo is Plant Ledger only.
- Sharing between products: superseded on 10 Dec 2026 by 2026-12-10-separate-databases-apis-not-shared-code.md. No shared code; the owning product serves an API (and MCP) and the others pull from it. Each product has its own database.
- The plants table uses the globe product's column names so plants link across products.
