import { Component, computed, inject } from '@angular/core';
import { Store } from '../core/store';

@Component({
  selector: 'app-observations',
  template: `
    @if (items().length) {
      <section aria-labelledby="obs-h">
        <h2 id="obs-h">Observationer</h2>
        <div class="obs">
          @for (o of items(); track $index) {
            <button class="obs-card" (click)="o.home && store.select(o.home.id)">
              <span class="muted">{{ o.home?.address || 'Generelt' }}</span>
              <strong>{{ o.title }}</strong>
              <span>{{ o.body }}</span>
            </button>
          }
        </div>
      </section>
    }
  `,
})
export class Observations {
  readonly store = inject(Store);
  readonly items = computed(() => {
    const homes = this.store.homes();
    return (this.store.comparison()?.observations ?? []).map((o) => ({
      ...o,
      home: homes.find((h) => h.id === o.home_id) ?? null,
    }));
  });
}
