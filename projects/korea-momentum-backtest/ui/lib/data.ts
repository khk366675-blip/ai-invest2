import fs from "node:fs";
import type { CsvRow } from "@/lib/csv";
import { parseCsv } from "@/lib/csv";
import { dataFiles, projectRoot, resolveProjectPath } from "@/lib/paths";

export function readText(relativePath: string): string | null {
  try {
    return fs.readFileSync(resolveProjectPath(relativePath), "utf-8");
  } catch {
    return null;
  }
}

export function readJson<T>(relativePath: string): T | null {
  const text = readText(relativePath);
  if (!text) return null;
  try {
    return JSON.parse(text) as T;
  } catch {
    return null;
  }
}

export function readCsv(relativePath: string): CsvRow[] {
  const text = readText(relativePath);
  return text ? parseCsv(text) : [];
}

export function fileExists(relativePath: string): boolean {
  return fs.existsSync(resolveProjectPath(relativePath));
}

export function fileStatus() {
  return Object.entries(dataFiles).map(([key, rel]) => ({
    key,
    path: rel,
    exists: fileExists(rel),
  }));
}

export { dataFiles, projectRoot };
