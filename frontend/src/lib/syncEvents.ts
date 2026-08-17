type Listener = () => void;
const listeners = new Set<Listener>();

export function subscribeToInvalidation(fn: Listener): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function invalidateAll(): void {
  listeners.forEach((fn) => fn());
}
