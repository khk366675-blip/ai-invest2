export type CsvRow = Record<string, string | number | boolean | null>;

const stringColumns = new Set(["date", "month", "tic", "ticker", "name", "action", "side", "status", "check", "message", "reason", "variant", "period", "rebalance_frequency"]);

function splitCsvLine(line: string): string[] {
  const cells: string[] = [];
  let current = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];
    const next = line[i + 1];
    if (char === '"' && inQuotes && next === '"') {
      current += '"';
      i += 1;
    } else if (char === '"') {
      inQuotes = !inQuotes;
    } else if (char === "," && !inQuotes) {
      cells.push(current);
      current = "";
    } else {
      current += char;
    }
  }
  cells.push(current);
  return cells;
}

function parseCell(header: string, raw: string): string | number | boolean | null {
  const value = raw.trim();
  if (value === "") return null;
  if (stringColumns.has(header)) return value;
  if (value === "True") return true;
  if (value === "False") return false;
  if (value.endsWith("%")) {
    const num = Number(value.slice(0, -1).replaceAll(",", ""));
    return Number.isFinite(num) ? num / 100 : value;
  }
  const num = Number(value.replaceAll(",", ""));
  return Number.isFinite(num) ? num : value;
}

export function parseCsv(text: string): CsvRow[] {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter((line) => line.trim().length > 0);
  if (lines.length < 2) return [];
  const headers = splitCsvLine(lines[0]).map((h) => h.trim());
  return lines.slice(1).map((line) => {
    const cells = splitCsvLine(line);
    return headers.reduce<CsvRow>((row, header, index) => {
      row[header] = parseCell(header, cells[index] ?? "");
      return row;
    }, {});
  });
}
