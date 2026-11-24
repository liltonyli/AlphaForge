import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { loadBundle, type Bundle } from './api.js';
export interface LoadState { state: 'loading' | 'ready' | 'error'; bundle: Bundle | null; now: number }
export const DataContext = createContext<LoadState>({ state: 'ready', bundle: null, now: Date.now() });
export function useData() { return useContext(DataContext); }
export function DataProvider({ children, revision }: { children: ReactNode; revision: number }) {
  const [data, setData] = useState<LoadState>({ state: 'loading', bundle: null, now: Date.now() });
  useEffect(() => {
    const controller = new AbortController(); let active = true;
    setData({ state: 'loading', bundle: null, now: Date.now() });
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    loadBundle(controller.signal).then((bundle) => { if (active) setData({ state: 'ready', bundle, now: Date.now() }); }).catch(() => { if (active) setData({ state: 'error', bundle: null, now: Date.now() }); }).finally(() => window.clearTimeout(timeout));
    return () => { active = false; controller.abort(); window.clearTimeout(timeout); };
  }, [revision]);
  useEffect(() => { const tick = window.setInterval(() => setData((d) => ({ ...d, now: Date.now() })), 1000); return () => window.clearInterval(tick); }, []);
  return <DataContext.Provider value={data}>{children}</DataContext.Provider>;
}
