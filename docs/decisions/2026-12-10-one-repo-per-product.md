# 2026-12-10: One repository per product

- Vivek decided (10 Dec, project chat): one repository for each product. This repo is Plant Ledger only.
- Shared code: the owning repo keeps it as a self-contained folder; other repos install it by git URL pinned to a tag. This repo owns shared/pv-model and shared/india-dsm-rules; the forecast comes from the forecasting product's repo.
- The plants table uses the globe product's column names so plants link across products.
