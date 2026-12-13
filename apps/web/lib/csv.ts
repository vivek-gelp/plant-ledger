// CSV downloads, so owners can forward a list to their O&M team or open it in a spreadsheet.
type Cell = string | number | null | undefined;

const cell = (v: Cell) => {
  const s = v == null ? "" : String(v);
  // Quote anything with separators or quotes, and defuse spreadsheet formulas (=, +, -, @ at the start of text).
  const safe = /^[=+@-]/.test(s) && Number.isNaN(Number(s)) ? `'${s}` : s;
  return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
};

export function csvResponse(filename: string, header: string[], rows: Cell[][]): Response {
  const body = [header, ...rows].map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
  return new Response("﻿" + body, {
    headers: { "content-type": "text/csv; charset=utf-8", "content-disposition": `attachment; filename="${filename}"` },
  });
}
