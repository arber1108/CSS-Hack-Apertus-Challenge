/**
 * CSS-171: provisional transcript while the caller still speaks (`POST /api/stt/partial`).
 * Best effort only: the text is shown in the listening panel and never sent to the answer step.
 * The final recording still goes through `/api/stt` with all its checks and the «Stimmt das?» card.
 */
export type Partial = { text: string } | 'skip' | 'off';

export async function fetchPartial(
  apiBase: string,
  audio: Blob,
  filename: string,
  lang: string,
  signal: AbortSignal,
  fetchFn: typeof fetch = (...a) => fetch(...a),
): Promise<Partial> {
  const form = new FormData();
  form.append('audio', audio, filename);
  form.append('lang', lang); // the widget language as a hint, so Swiss German is not shown as French
  try {
    const res = await fetchFn(`${apiBase}/api/stt/partial`, { method: 'POST', body: form, signal });
    // 404: an older backend or STT_PARTIAL=0. Stop asking for this page.
    if (res.status === 404 || res.status === 405) return 'off';
    // 409 busy, 422 too short, 503 starting: try again later.
    if (!res.ok) return 'skip';
    const body = (await res.json()) as { text?: unknown };
    return typeof body.text === 'string' ? { text: body.text.trim() } : 'skip';
  } catch {
    return 'skip';
  }
}

/** Every this many ms at most one provisional request, the first one after MIN_MS of recording. */
export const PARTIAL_EVERY_MS = 2000;
export const PARTIAL_MIN_MS = 1000;
