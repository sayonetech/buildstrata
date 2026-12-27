import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { backendIsUp } from '@/lib/api';
import { apiUrl } from '@/lib/config';

type Status = 'checking' | 'up' | 'down';

const LABELS: Record<Status, string> = {
  checking: 'Checking the backend…',
  up: 'The backend is up',
  down: 'The backend cannot be reached',
};

export default function HomeScreen() {
  const [status, setStatus] = useState<Status>('checking');

  useEffect(() => {
    let active = true;
    backendIsUp().then((up) => {
      if (active) setStatus(up ? 'up' : 'down');
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <View style={styles.container}>
      <Text accessibilityRole="header" style={styles.title}>
        Home
      </Text>
      <Text>{LABELS[status]}</Text>
      <Text style={styles.hint}>{apiUrl()}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 8, padding: 24 },
  title: { fontSize: 24, fontWeight: '600' },
  hint: { color: '#666' },
});
