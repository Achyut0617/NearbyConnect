import { useFocusEffect } from 'expo-router';
import { useCallback, useRef, useState } from 'react';
import { AppState, Text } from 'react-native';

import { api, ApiError } from './api';
import { colors } from './theme';
import { Button, Card, ErrorText, Muted } from './ui';

type Action = 'create' | 'revoke';
type Backup = Awaited<ReturnType<typeof api.issueRecoveryCode>>;

export function RecoveryCard({ token }: { token: string }) {
  const [action, setAction] = useState<Action | null>(null);
  const [backup, setBackup] = useState<Backup | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const [error, setError] = useState<string | null>(null);

  const view = useRef(0);
  useFocusEffect(useCallback(() => {
    const subscription = AppState.addEventListener('change', (state) => {
      if (state !== 'active') {
        view.current++;
        setBackup(null);
      }
    });
    return () => {
      view.current++;
      subscription.remove();
      setBackup(null);
      setAction(null);
    };
  }, []));

  async function confirm() {
    if (!action || busy) return;
    const currentView = view.current;
    setBusy(true);
    setError(null);
    setNote('');
    try {
      if (action === 'create') {
        const issued = await api.issueRecoveryCode(token);
        if (currentView === view.current) setBackup(issued);
        else setNote('A code was created while you were away. Generate a new one to see it.');
      } else {
        await api.revokeRecoveryCode(token);
        setNote('Recovery code revoked.');
      }
      setAction(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <Text style={{ fontSize: 16, fontWeight: '600', color: colors.text }}>Account recovery</Text>
      <Muted>Save a one-use code before signing out. It expires in 30 days. Keep it private.</Muted>
      {backup ? (
        <>
          <Text selectable style={{ color: colors.text }}>{backup.code}</Text>
          <Muted>Expires {new Date(backup.expires_at).toLocaleString()}. Copy it before leaving this screen.</Muted>
          <Button title="Hide code" kind="secondary" onPress={() => setBackup(null)} />
        </>
      ) : action ? (
        <>
          <Muted>{action === 'create'
            ? 'Creating a new code cancels any previous one.'
            : 'Your saved code will stop working. You will stay signed in.'}</Muted>
          <Button title={action === 'create' ? 'Generate code' : 'Confirm revocation'}
            kind={action === 'create' ? 'primary' : 'danger'} loading={busy} onPress={confirm} />
          <Button title="Cancel" disabled={busy} kind="secondary"
            onPress={() => { setAction(null); setError(null); }} />
        </>
      ) : (
        <>
          {note ? <Muted>{note}</Muted> : null}
          <Button title="Create recovery code" kind="secondary" onPress={() => setAction('create')} />
          <Button title="Revoke saved code" kind="secondary" onPress={() => setAction('revoke')} />
        </>
      )}
      <ErrorText message={error} />
    </Card>
  );
}
