// Profile tab: your name, edit interests, location permission status, sign out.
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, Linking, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';

import { api, API_URL, ApiError, parseInterests } from '../../lib/api';
import { getPermission, PermissionState, requestPermission } from '../../lib/location';
import { enablePush, PushResult, pushResultMessage } from '../../lib/push';
import { RecoveryCard } from '../../lib/RecoveryCard';
import { useSession } from '../../lib/session';
import { colors, space } from '../../lib/theme';
import { Button, Card, Chip, ErrorText, Field, Muted } from '../../lib/ui';

export default function ProfileScreen() {
  const { token, me, refreshMe, signOut } = useSession();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [permission, setPermission] = useState<PermissionState | null>(null);
  const [pushResult, setPushResult] = useState<PushResult | null>(null);
  const [pushMessage, setPushMessage] = useState<string | null>(null);
  const [pushBusy, setPushBusy] = useState(false);

  // Re-check permission every time this tab is opened (user may have changed Settings).
  useFocusEffect(
    useCallback(() => {
      getPermission().then(setPermission).catch(() => setPermission(null));
    }, []),
  );

  async function saveInterests() {
    if (!token) return;
    setError(null);
    setBusy(true);
    try {
      await api.setInterests(token, parseInterests(draft));
      await refreshMe();
      setEditing(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not save.');
    } finally {
      setBusy(false);
    }
  }

  async function turnOnPush() {
    if (!token) return;
    setPushBusy(true);
    const result = await enablePush(token, true);
    setPushResult(result);
    setPushMessage(pushResultMessage(result));
    setPushBusy(false);
  }

  async function askPermission() {
    const ok = await requestPermission();
    setPermission(ok ? 'granted' : 'denied');
    if (!ok && Platform.OS !== 'web') {
      Alert.alert('Location is off', 'You can allow it in your phone Settings.', [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Open Settings', onPress: () => Linking.openSettings() },
      ]);
    }
  }

  const [confirming, setConfirming] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  async function leave() {
    setLeaving(true);
    setLogoutError(null);
    try {
      await signOut();
    } catch {
      setLogoutError('Sign-out could not be confirmed. Check your connection and try again.');
    } finally {
      setLeaving(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Card>
        <Text style={styles.name}>{me?.display_name ?? '…'}</Text>
        <Muted>Your interests</Muted>
        {!editing ? (
          <>
            <View style={styles.chips}>
              {(me?.interests ?? []).map((i) => (
                <Chip key={i} text={i} />
              ))}
              {me && me.interests.length === 0 && <Muted>None yet</Muted>}
            </View>
            <Button
              title="Edit interests"
              kind="secondary"
              onPress={() => {
                setDraft((me?.interests ?? []).join(', '));
                setEditing(true);
              }}
            />
          </>
        ) : (
          <>
            <Field label="Interests (comma separated)" value={draft} onChangeText={setDraft} autoCapitalize="none" />
            <ErrorText message={error} />
            <Button title="Save" onPress={saveInterests} loading={busy} />
            <Button title="Cancel" kind="secondary" onPress={() => setEditing(false)} />
          </>
        )}
      </Card>

      <Card>
        <Text style={styles.cardTitle}>Location permission</Text>
        <Muted>
          {permission === 'granted'
            ? 'Allowed while the app is open.'
            : permission === 'denied'
              ? 'Not allowed. The Feed cannot find nearby places.'
              : 'Not decided yet.'}
        </Muted>
        {permission !== 'granted' && <Button title="Allow location" kind="secondary" onPress={askPermission} />}
      </Card>

      <Card>
        <Text style={styles.cardTitle}>Analyse my account</Text>
        <Muted>Estimate your occupation and interests from your own posts (nothing stored).</Muted>
        <Button title="Open self-analysis" kind="secondary" onPress={() => router.push('/analyze')} />
      </Card>

      <Card>
        <Text style={styles.cardTitle}>Notifications</Text>
        <Muted>{pushMessage ?? 'Get told when someone wants to connect or accepts your request.'}</Muted>
        {pushResult !== 'enabled' && (
          <Button title="Turn on notifications" kind="secondary" onPress={turnOnPush} loading={pushBusy} />
        )}
      </Card>

      <Card>
        <Text style={styles.cardTitle}>About</Text>
        <Muted>Server: {API_URL}</Muted>
      </Card>

      {token && <RecoveryCard token={token} />}
      {confirming ? (
        <Card>
          <Text style={styles.cardTitle}>Sign out of this account?</Text>
          <Muted>
            This stops sharing and notifications. You can only return with a valid recovery code
            you saved before signing out.
          </Muted>
          <ErrorText message={logoutError} />
          <Button title="Confirm sign out" kind="danger" loading={leaving} onPress={leave} />
          <Button title="Stay signed in" kind="secondary" disabled={leaving}
            onPress={() => { setConfirming(false); setLogoutError(null); }} />
        </Card>
      ) : (
        <Button title="Sign out" kind="danger" onPress={() => setConfirming(true)} />
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { padding: space.lg, gap: space.lg },
  name: { fontSize: 20, fontWeight: '700', color: colors.text },
  cardTitle: { fontSize: 16, fontWeight: '600', color: colors.text },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
});
