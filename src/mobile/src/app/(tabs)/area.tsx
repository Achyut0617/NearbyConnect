// Area tab (Phase 4 Stage A+B): type a place -> trusted facts + aggregate trends.
// Everything shown here is about the AREA, never individual people.
import { useState } from 'react';
import { Keyboard, ScrollView, StyleSheet, Text, View } from 'react-native';

import { api, ApiError, AreaTrendsResult } from '../../lib/api';
import { useSession } from '../../lib/session';
import { colors, space } from '../../lib/theme';
import { Button, Card, Chip, ErrorText, Field, Muted } from '../../lib/ui';

export default function AreaScreen() {
  const { token } = useSession();
  const [place, setPlace] = useState('');
  const [result, setResult] = useState<AreaTrendsResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function search() {
    if (!token || busy) return;
    const query = place.trim().replace(/\s+/g, ' ');
    if (query.length < 2) {
      setResult(null);
      setError('Enter at least two characters for the place.');
      return;
    }
    setPlace(query);
    Keyboard.dismiss();
    setError(null);
    setBusy(true);
    setResult(null);
    try {
      setResult(await api.areaTrends(token, query));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not look up that place.');
    } finally {
      setBusy(false);
    }
  }

  const trends = result?.trends;
  const skipped = Object.keys(result?.sources_skipped ?? {});
  const partial = skipped.filter((name) => trends?.sources_used.includes(name));
  const unavailable = skipped.filter((name) => !trends?.sources_used.includes(name));
  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled">
      <Field
        label="Explore an area"
        value={place}
        onChangeText={(value) => { setPlace(value); setError(null); setResult(null); }}
        editable={!busy}
        maxLength={120}
        placeholder="e.g. Loni Kalbhor, Pune"
        autoCapitalize="words"
        onSubmitEditing={search}
      />
      <Button title="Explore" onPress={search} loading={busy} />
      <ErrorText message={error} />

      {result && (
        <>
          <Card>
            <Text style={styles.h}>
              {result.facts.name ?? place}
              {result.facts.state ? ` · ${result.facts.state}` : ''}
            </Text>
            {result.facts.summary ? <Muted>{result.facts.summary}</Muted> : <Muted>No description found.</Muted>}
            <Muted>Sources: {result.facts.sources.join(', ')}</Muted>
          </Card>

          <Card>
            <Text style={styles.h}>Area keywords</Text>
            <View style={styles.chips}>
              {result.terms.keywords.slice(0, 12).map((k) => <Chip key={k} text={k} />)}
            </View>
            {result.terms.hashtags.length > 0 && (
              <View style={styles.chips}>
                {result.terms.hashtags.slice(0, 10).map((h) => <Chip key={h} text={h} />)}
              </View>
            )}
          </Card>

          <Card>
            <Text style={styles.h}>Social trends (aggregate only)</Text>
            {trends && trends.sources_used.length > 0 ? (
              <>
                <Muted>
                  {trends.total_posts} distinct posts from {trends.sources_used.join(', ')}
                  {trends.total_posts > 0 ? ` · Mood: ${trends.sentiment.mood}` : ''}
                </Muted>
                {trends.topics.length > 0 ? (
                  trends.topics.slice(0, 10).map((t) => (
                    <View key={t.term} style={styles.row}>
                      <Text style={styles.term}>{t.term}</Text>
                      <Text style={styles.count}>{t.distinct_authors} accounts</Text>
                    </View>
                  ))
                ) : (
                  <Muted>{trends.note || 'Not enough distinct accounts to show topics yet.'}</Muted>
                )}
              </>
            ) : (
              <Muted>
                No trend sources are available right now. You can still explore the place facts above.
              </Muted>
            )}
            {partial.length > 0 && <Muted>Some searches failed for {partial.join(', ')}. Counts are partial.</Muted>}
            {unavailable.length > 0 && <Muted>Unavailable sources: {unavailable.join(', ')}.</Muted>}
            {!!trends?.hashtags.length && (
              <View style={styles.chips}>
                {trends.hashtags.slice(0, 8).map((tag) => (
                  <Chip key={tag.term} text={`${tag.term} · ${tag.distinct_authors} accounts`} />
                ))}
              </View>
            )}
          </Card>

          <Muted>
            This view never lists individual accounts. A topic appears only if many
            different people posted it.
          </Muted>
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { padding: space.lg, gap: space.md },
  h: { fontSize: 17, fontWeight: '700', color: colors.text },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  row: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 2 },
  term: { color: colors.text, fontSize: 15 },
  count: { color: colors.muted, fontSize: 14 },
});
