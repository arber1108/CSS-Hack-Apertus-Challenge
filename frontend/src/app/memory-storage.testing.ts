/** In-memory `Storage` for tests (CSS-66): one per test, so saved chats never leak between tests. */
export class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  quota = Infinity;
  get length(): number {
    return this.data.size;
  }
  clear(): void {
    this.data.clear();
  }
  getItem(key: string): string | null {
    return this.data.get(key) ?? null;
  }
  key(i: number): string | null {
    return [...this.data.keys()][i] ?? null;
  }
  removeItem(key: string): void {
    this.data.delete(key);
  }
  setItem(key: string, value: string): void {
    const size = [...this.data].reduce((n, [k, v]) => n + (k === key ? 0 : v.length), 0) + value.length;
    if (size > this.quota) throw new DOMException('quota', 'QuotaExceededError');
    this.data.set(key, value);
  }
}
