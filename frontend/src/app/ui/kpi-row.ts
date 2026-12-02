import { Component, computed, inject } from '@angular/core';
import { computeKpis } from '../core/kpi';
import { fmtDays, fmtKr, fmtKrM2, fmtM2 } from '../core/format';
import { Store } from '../core/store';

@Component({
  selector: 'app-kpi-row',
  template: `
    @if (kpis().length) {
      <section class="kpis" aria-label="Nøgletal">
        @for (k of kpis(); track k.key) {
          <button class="kpi" (click)="store.select(k.home.id)">
            <span class="kpi-label">{{ k.label }}</span>
            <span class="kpi-value">{{ show(k.key, k.value) }}</span>
            <span class="kpi-sub">{{ k.home.address || k.home.slug }}</span>
          </button>
        }
      </section>
    }
  `,
})
export class KpiRow {
  readonly store = inject(Store);
  readonly kpis = computed(() => computeKpis(this.store.homes()));

  show(key: string, v: number): string {
    return key === 'cheapest' ? fmtKr(v) : key === 'm2' ? fmtKrM2(v) : key === 'lot' ? fmtM2(v) : fmtDays(v);
  }
}
