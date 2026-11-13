export type ThemePreference = 'system' | 'light' | 'dark';
export const themeKey = 'alphaforge.dashboard.theme';

export function parseTheme(value: string | null): ThemePreference {
  return value === 'light' || value === 'dark' ? value : 'system';
}

export function readTheme(storage: Pick<Storage, 'getItem'>): ThemePreference {
  try { return parseTheme(storage.getItem(themeKey)); }
  catch { return 'system'; }
}

export function saveTheme(storage: Pick<Storage, 'setItem'>, value: ThemePreference): void {
  try { storage.setItem(themeKey, value); }
  catch { /* Preferences remain usable in memory when browser storage is blocked. */ }
}

export function resolveTheme(preference: ThemePreference, systemDark: boolean): 'light' | 'dark' {
  return preference === 'system' ? (systemDark ? 'dark' : 'light') : preference;
}
