/** Keep existing storage keys while allowing restricted browser environments. */
export function readStored(key, fallback = '') {
  try { return localStorage.getItem(key) ?? fallback } catch (_) { return fallback }
}

export function writeStored(key, value) {
  try { localStorage.setItem(key, value) } catch (_) {}
}

export function readStoredJson(key, fallback, validate = () => true) {
  try {
    const value = JSON.parse(readStored(key, JSON.stringify(fallback)))
    return validate(value) ? value : fallback
  } catch (_) { return fallback }
}
