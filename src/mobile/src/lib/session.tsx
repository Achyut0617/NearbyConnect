// Who is logged in, shared with every screen through React "context".
import { createContext, ReactNode, useCallback, useContext, useEffect, useRef, useState } from 'react';

import { api, ApiError, Me, onSessionRejected } from './api';
import { Text } from 'react-native';

import { clearToken, loadToken, saveToken } from './storage';

type SessionValue = {
  ready: boolean;          // false while we're still reading the saved token
  token: string | null;
  me: Me | null;
  signIn: (token: string) => Promise<void>;
  signOut: () => Promise<void>;
  refreshMe: () => Promise<void>;
};

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [me, setMe] = useState<Me | null>(null);

  const active = useRef<string | null>(null);
  const [warning, setWarning] = useState('');

  const forget = useCallback((rejected: string) => {
    if (active.current !== rejected) return;
    active.current = null;
    setToken(null);
    setMe(null);
    setWarning('');
    void clearToken().catch(() => setWarning('Could not clear the saved login on this device.'));
  }, []);

  useEffect(() => onSessionRejected(forget), [forget]);

  const loadMe = useCallback(async (t: string) => {
    try {
      const profile = await api.me(t);
      if (active.current === t) setMe(profile);
    } catch {
      // The API reports 401 to forget(). Keep the login through a network outage.
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const saved = await loadToken();
        if (!cancelled && saved && !active.current) {
          active.current = saved;
          setToken(saved);
          await loadMe(saved);
        }
      } catch {
        if (!cancelled) setWarning('Could not read the saved login. Check device storage and restart.');
      } finally {
        if (!cancelled) setReady(true);
      }
    })();
    return () => { cancelled = true; };
  }, [loadMe]);

  const signIn = useCallback(async (t: string) => {
    setWarning('');
    try {
      await saveToken(t);
    } catch {
      setWarning('Login is only in memory. Save a recovery code in Profile before closing the app.');
    }
    active.current = t;
    setToken(t);
    setMe(null);
    await loadMe(t);
  }, [loadMe]);

  const signOut = useCallback(async () => {
    if (!token) return;
    try {
      await api.signOut(token);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    }
    forget(token);
  }, [token, forget]);

  const refreshMe = useCallback(async () => {
    if (token) await loadMe(token);
  }, [token, loadMe]);

  return (
    <SessionContext.Provider value={{ ready, token, me, signIn, signOut, refreshMe }}>
      {warning ? (
        <Text accessibilityRole="alert" style={{ backgroundColor: '#fff4cf', color: '#482900', padding: 14 }}>
          {warning}
        </Text>
      ) : null}
      {children}
    </SessionContext.Provider>
  );
}

export function useSession(): SessionValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside <SessionProvider>');
  return value;
}
