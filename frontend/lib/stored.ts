/** A small value kept in the browser: `use` it with useSyncExternalStore(v.subscribe, v.get, v.server). */
export function stored<T>(key: string, start: T, where: () => Storage) {
  let now: T | undefined;
  const listeners = new Set<() => void>();
  const get = (): T => {
    if (now !== undefined) return now;
    try {
      now = (JSON.parse(where().getItem(key) ?? "null") as T | null) ?? start;
    } catch {
      now = start;
    }
    return now;
  };
  const set = (next: T) => {
    now = next;
    try {
      where().setItem(key, JSON.stringify(next));
    } catch {
      /* storage is blocked: it holds until the page is closed */
    }
    listeners.forEach((l) => l());
  };
  const subscribe = (cb: () => void) => {
    listeners.add(cb);
    return () => void listeners.delete(cb);
  };
  return { get, set, subscribe, server: () => start };
}
