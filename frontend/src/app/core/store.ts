import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { catchError, firstValueFrom, throwError } from 'rxjs';
import { Comparison, Home, Station } from './models';

const API = '/api';
const FAST_MS = 2000;
const SLOW_MS = 15000;

export const isAiPending = (h: Home): boolean =>
  h.status === 'active' && !h.ai_summary && Date.now() - Date.parse(h.updated_at + 'Z') < 90_000;
export const isBusy = (h: Home): boolean => h.status === 'pending' || isAiPending(h);

export function errorText(err: unknown, fallback = 'Noget gik galt. Prøv igen.'): string {
  if (err instanceof HttpErrorResponse) {
    const d = err.error?.detail;
    if (typeof d === 'string') return d;
    if (err.status === 0) return 'Ingen forbindelse til serveren.';
  }
  return fallback;
}

@Injectable({ providedIn: 'root' })
export class Store {
  private http = inject(HttpClient);

  /** null = ukendt endnu */
  readonly authed = signal<boolean | null>(null);
  /** true når serveren ikke kræver adgangskode */
  readonly open = signal(false);
  readonly homes = signal<Home[]>([]);
  readonly comparison = signal<Comparison | null>(null);
  readonly stations = signal<Station[]>([]);
  readonly selectedId = signal<number | null>(null);

  readonly selected = computed(() => this.homes().find((h) => h.id === this.selectedId()) ?? null);
  readonly activeHomes = computed(() => this.homes().filter((h) => h.status === 'active'));
  readonly anyBusy = computed(() => this.homes().some(isBusy));

  private timer: ReturnType<typeof setTimeout> | null = null;
  private watchComparisonUntil = 0;
  private lastSignature = '';

  async checkSession(): Promise<void> {
    try {
      const s = await firstValueFrom(this.http.get<{ open?: boolean }>(`${API}/session`));
      this.open.set(!!s?.open);
      this.authed.set(true);
      await this.start();
    } catch {
      this.authed.set(false);
    }
  }

  async login(password: string): Promise<void> {
    await firstValueFrom(this.http.post(`${API}/login`, { password }));
    this.authed.set(true);
    await this.start();
  }

  async logout(): Promise<void> {
    this.stop();
    await firstValueFrom(this.http.post(`${API}/logout`, {})).catch(() => undefined);
    this.homes.set([]);
    this.comparison.set(null);
    this.selectedId.set(null);
    this.authed.set(false);
  }

  private async start(): Promise<void> {
    this.stop();
    const stations = firstValueFrom(this.http.get<Station[]>(`${API}/stations`)).then((s) => this.stations.set(s));
    await Promise.all([this.loadHomes(), this.loadComparison(), stations.catch(() => undefined)]);
    this.schedule();
  }

  stop(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  private schedule(): void {
    this.stop();
    if (this.authed() !== true) return;
    this.timer = setTimeout(
      async () => {
        if (!document.hidden || this.anyBusy()) {
          await this.loadHomes().catch(() => undefined);
          if (this.anyBusy() || Date.now() < this.watchComparisonUntil) {
            await this.loadComparison().catch(() => undefined);
          }
        }
        this.schedule();
      },
      this.anyBusy() ? FAST_MS : SLOW_MS,
    );
  }

  async loadHomes(): Promise<void> {
    const homes = await firstValueFrom(this.http.get<Home[]>(`${API}/homes`));
    this.homes.set(homes);
    const sig = homes.map((h) => `${h.id}:${h.status}:${h.ai_summary ? 1 : 0}`).join('|');
    if (sig !== this.lastSignature) {
      if (this.lastSignature) this.watchComparisonUntil = Date.now() + 90_000;
      this.lastSignature = sig;
    }
    if (this.selectedId() != null && !homes.some((h) => h.id === this.selectedId())) this.selectedId.set(null);
  }

  async loadComparison(): Promise<void> {
    this.comparison.set(await firstValueFrom(this.http.get<Comparison>(`${API}/comparison`)));
  }

  async addHome(url: string): Promise<Home> {
    const home = await firstValueFrom(this.http.post<Home>(`${API}/homes`, { url }));
    this.homes.update((l) => [home, ...l]);
    this.watchComparisonUntil = Date.now() + 90_000;
    this.schedule();
    this.process(home.id);
    return home;
  }

  async patch(id: number, body: Partial<Pick<Home, 'rating_a' | 'rating_b' | 'note'>>): Promise<void> {
    this.homes.update((l) => l.map((h) => (h.id === id ? { ...h, ...body } : h)));
    const updated = await firstValueFrom(this.http.patch<Home>(`${API}/homes/${id}`, body));
    this.homes.update((l) => l.map((h) => (h.id === id ? updated : h)));
  }

  async refresh(id: number): Promise<void> {
    const updated = await firstValueFrom(this.http.post<Home>(`${API}/homes/${id}/refresh`, {}));
    this.homes.update((l) => l.map((h) => (h.id === id ? updated : h)));
    this.schedule();
    this.process(id);
  }

  /** Fallback når Boligsiden blokerer automatisk hentning: brugeren indsætter sidens tekst. */
  async fromText(id: number, text: string): Promise<void> {
    this.homes.update((l) => l.map((h) => (h.id === id ? { ...h, status: 'pending', status_message: null } : h)));
    this.schedule();
    try {
      const updated = await firstValueFrom(this.http.post<Home>(`${API}/homes/${id}/text`, { text }));
      this.homes.update((l) => l.map((h) => (h.id === id ? updated : h)));
      await this.loadComparison().catch(() => undefined);
    } finally {
      await this.loadHomes().catch(() => undefined);
    }
  }

  /**
   * Serveren kan ikke køre baggrundsjobs (serverless), så frontenden starter hentning + Claude
   * med et langt kald. Polling viser imens status; fejl her opfanges af polling/timeout på serveren.
   */
  private process(id: number): void {
    firstValueFrom(this.http.post<Home>(`${API}/homes/${id}/process`, {}))
      .then((h) => {
        this.homes.update((l) => l.map((x) => (x.id === id ? h : x)));
        return this.loadComparison();
      })
      .catch(() => undefined);
  }

  async remove(id: number): Promise<void> {
    await firstValueFrom(this.http.delete(`${API}/homes/${id}`));
    this.homes.update((l) => l.filter((h) => h.id !== id));
    if (this.selectedId() === id) this.selectedId.set(null);
    this.watchComparisonUntil = Date.now() + 90_000;
    this.schedule();
    firstValueFrom(this.http.post<Comparison>(`${API}/comparison/run`, {}))
      .then((c) => this.comparison.set(c))
      .catch(() => undefined);
  }

  select(id: number | null): void {
    this.selectedId.set(id === this.selectedId() ? null : id);
  }
}

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const store = inject(Store);
  return next(req).pipe(
    catchError((e: unknown) => {
      if (e instanceof HttpErrorResponse && e.status === 401 && !req.url.endsWith('/login')) {
        store.stop();
        store.authed.set(false);
      }
      return throwError(() => e);
    }),
  );
};
