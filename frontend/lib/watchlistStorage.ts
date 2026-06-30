/**
 * Watchlist Storage Helper
 * 
 * Manages manually added stocks in LocalStorage.
 * Key: 'ai-invest-watchlist'
 */

export interface WatchlistItem {
  code: string; // 6-digit stock code, leading zeros must be preserved
  name: string; // Stock name
  created_at: string; // ISO timestamp
}

const STORAGE_KEY = 'ai-invest-watchlist';

/**
 * Normalizes stock code (trim, pad to 6 digits) and name (trim)
 */
export function normalizeWatchlistItem(code: string, name: string): { code: string; name: string } {
  return {
    code: code.trim().padStart(6, '0'),
    name: name.trim()
  };
}

/**
 * Validates stock code (must be 6 digits) and name (must be non-empty)
 */
export function validateWatchlistInput(code: string, name: string): { valid: boolean; message?: string } {
  const trimmedName = name.trim();
  const trimmedCode = code.trim();

  if (!trimmedName) {
    return { valid: false, message: '종목명을 입력하세요.' };
  }

  if (!trimmedCode) {
    return { valid: false, message: '종목코드를 입력하세요.' };
  }

  // Korean stock codes are exactly 6 digits
  const codeRegex = /^\d{6}$/;
  if (!codeRegex.test(trimmedCode)) {
    return { valid: false, message: '종목코드는 6자리 숫자여야 합니다.' };
  }

  return { valid: true };
}

/**
 * Loads watchlist from localStorage. Returns empty array if not in client context,
 * or if parsing fails.
 */
export function loadWatchlist(): WatchlistItem[] {
  if (typeof window === 'undefined') {
    return [];
  }

  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      // Validate that each item has code and name
      return parsed.filter(item => item && typeof item === 'object' && typeof item.code === 'string' && typeof item.name === 'string');
    }
    return [];
  } catch (error) {
    console.error('Failed to parse watchlist from localStorage:', error);
    return [];
  }
}

/**
 * Saves watchlist to localStorage.
 */
export function saveWatchlist(items: WatchlistItem[]): void {
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch (error) {
    console.error('Failed to save watchlist to localStorage:', error);
  }
}

/**
 * Adds an item to the watchlist. Returns true if successfully added, false if duplicate or invalid.
 */
export function addWatchlistItem(code: string, name: string): { success: boolean; message: string; list: WatchlistItem[] } {
  const validation = validateWatchlistInput(code, name);
  if (!validation.valid) {
    return { success: false, message: validation.message || '입력값이 올바르지 않습니다.', list: loadWatchlist() };
  }

  const normalized = normalizeWatchlistItem(code, name);
  const currentList = loadWatchlist();

  // Check duplicate
  const exists = currentList.some(item => item.code === normalized.code);
  if (exists) {
    return { success: false, message: '이미 관심종목에 추가된 종목입니다.', list: currentList };
  }

  const newItem: WatchlistItem = {
    code: normalized.code,
    name: normalized.name,
    created_at: new Date().toISOString()
  };

  const updatedList = [newItem, ...currentList];
  saveWatchlist(updatedList);

  return { success: true, message: '관심종목에 추가했습니다.', list: updatedList };
}

/**
 * Removes an item from the watchlist by code.
 */
export function removeWatchlistItem(code: string): WatchlistItem[] {
  const currentList = loadWatchlist();
  const normalizedCode = code.trim().padStart(6, '0');
  const updatedList = currentList.filter(item => item.code !== normalizedCode);
  saveWatchlist(updatedList);
  return updatedList;
}
