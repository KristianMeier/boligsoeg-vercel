import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { fmtKr, fmtKrM2, fmtM2 } from '../core/format';
import { Store, errorText, isAiPending } from '../core/store';
import { Stars } from './stars';

@Component({
  selector: 'app-detail',
  imports: [FormsModule, Stars],
  template: `
    @if (home(); as h) {
      <article class="detail">
        <header>
          <button class="btn" (click)="store.selectedId.set(null)">← Alle boliger</button>
          <h2>{{ h.address || h.slug }}</h2>
          <p class="muted">{{ h.postal_code }} {{ h.city }} · {{ h.property_type || 'Bolig' }}</p>
          <p class="big">
            {{ fmtKr(h.price) }}
            <span class="muted">· {{ fmtM2(h.housing_area) }} · {{ fmtKrM2(h.price_per_m2) }}</span>
          </p>
          @if (h.status === 'sold' || h.status === 'removed') {
            <p class="tag">{{ h.status === 'sold' ? 'Solgt' : 'Ikke længere til salg' }}</p>
          }
          @if (h.status_message) {
            <p class="warn">{{ h.status_message }}</p>
          }
        </header>

        @if (h.status === 'pending') {
          <p class="muted"><span class="spinner"></span> Henter…</p>
        } @else if (h.status === 'error') {
          <p class="error">{{ h.status_message }}</p>
        } @else if (h.ai_summary) {
          <p class="summary">{{ h.ai_summary }}</p>
          @if (h.ai_highlights.length) {
            <h3>Plusser</h3>
            <ul class="plus">
              @for (x of h.ai_highlights; track $index) {
                <li>{{ x }}</li>
              }
            </ul>
          }
          @if (h.ai_concerns.length) {
            <h3>Bekymringer</h3>
            <ul class="minus">
              @for (x of h.ai_concerns; track $index) {
                <li>{{ x }}</li>
              }
            </ul>
          }
          @if (h.ai_questions_for_viewing.length) {
            <h3>Spørgsmål til fremvisning</h3>
            <ul>
              @for (x of h.ai_questions_for_viewing; track $index) {
                <li>{{ x }}</li>
              }
            </ul>
          }
        } @else if (isAiPending(h)) {
          <p class="muted"><span class="spinner"></span> Vurderer…</p>
        } @else {
          <p class="warn">Vurdering mangler – prøv igen.</p>
        }

        <div class="rate">
          <div>
            <span>Vurdering A</span
            ><app-stars label="Vurdering A" [value]="h.rating_a" (changed)="rate('rating_a', $event)" />
          </div>
          <div>
            <span>Vurdering B</span
            ><app-stars label="Vurdering B" [value]="h.rating_b" (changed)="rate('rating_b', $event)" />
          </div>
        </div>

        <label for="note">Noter</label>
        <textarea
          id="note"
          rows="4"
          [ngModel]="note()"
          (ngModelChange)="onNote($event)"
          (blur)="flush()"
          placeholder="Jeres noter om boligen…"
        ></textarea>
        @if (error()) {
          <p class="error" role="alert">{{ error() }}</p>
        }

        @if (h.status !== 'pending') {
          <details class="paste" [open]="h.status === 'error'">
            <summary>Indsæt sidens tekst manuelt</summary>
            <p class="muted">
              Boligsiden blokerer ofte automatisk hentning. Åbn boligen på Boligsiden, tryk Ctrl+A og Ctrl+C, og indsæt
              teksten her.
            </p>
            <textarea
              rows="5"
              aria-label="Tekst fra Boligsiden"
              [ngModel]="pasted()"
              (ngModelChange)="pasted.set($event)"
              placeholder="Indsæt hele siden her…"
            ></textarea>
            <button class="btn" [disabled]="pasted().trim().length < 50" (click)="usePasted(h.id)">Brug teksten</button>
          </details>
        }

        <div class="actions">
          <a class="btn" [href]="h.url" target="_blank" rel="noopener">Åbn på Boligsiden</a>
          <button class="btn" (click)="refresh(h.id)">{{ h.ai_summary ? 'Opdatér data' : 'Prøv igen' }}</button>
          <button class="btn danger" (click)="remove(h.id)">Fjern</button>
        </div>
      </article>
    }
  `,
})
export class Detail {
  readonly store = inject(Store);
  readonly home = this.store.selected;
  readonly note = signal('');
  readonly error = signal('');
  readonly pasted = signal('');
  readonly fmtKr = fmtKr;
  readonly fmtM2 = fmtM2;
  readonly fmtKrM2 = fmtKrM2;
  readonly isAiPending = isAiPending;
  private dirty = false;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private currentId = computed(() => this.home()?.id ?? null);

  constructor() {
    // Hent noten fra serveren når en anden bolig vælges, eller når den ikke er under redigering.
    effect(() => {
      const h = this.home();
      untracked(() => {
        if (!this.dirty) this.note.set(h?.note ?? '');
      });
    });
    effect(() => {
      this.currentId();
      untracked(() => this.flush());
    });
  }

  onNote(v: string): void {
    this.note.set(v);
    this.dirty = true;
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => this.flush(), 700);
  }

  async flush(): Promise<void> {
    if (this.timer) clearTimeout(this.timer);
    const h = this.home();
    if (!this.dirty || !h) return;
    this.dirty = false;
    await this.safe(() => this.store.patch(h.id, { note: this.note() || null }));
  }

  rate(field: 'rating_a' | 'rating_b', v: number | null): Promise<void> {
    const h = this.home();
    return h ? this.safe(() => this.store.patch(h.id, { [field]: v })) : Promise.resolve();
  }

  refresh = (id: number) => this.safe(() => this.store.refresh(id));

  usePasted = (id: number) =>
    this.safe(async () => {
      const text = this.pasted();
      this.pasted.set('');
      await this.store.fromText(id, text);
    });

  remove(id: number): Promise<void> {
    return confirm('Fjern denne bolig fra listen?') ? this.safe(() => this.store.remove(id)) : Promise.resolve();
  }

  private async safe(fn: () => Promise<void>): Promise<void> {
    this.error.set('');
    try {
      await fn();
    } catch (e) {
      this.error.set(errorText(e));
    }
  }
}
