import { Component, computed, inject, signal } from '@angular/core';
import { COLUMNS, Column, SortDir, bestIds, sortHomes } from '../core/columns';
import { Store } from '../core/store';

@Component({
  selector: 'app-home-table',
  template: `
    @if (store.homes().length) {
      <section aria-labelledby="tbl-h">
        <h2 id="tbl-h">Sammenligning</h2>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                @for (c of columns; track c.key; let first = $first) {
                  <th scope="col" [class.sticky]="first" [attr.aria-sort]="ariaSort(c)">
                    <button class="th" (click)="sort(c)">
                      {{ c.label }}
                      <span aria-hidden="true">{{ arrow(c) }}</span>
                    </button>
                  </th>
                }
              </tr>
            </thead>
            <tbody>
              @for (h of rows(); track h.id) {
                <tr [class.sel]="h.id === store.selectedId()" (click)="store.select(h.id)">
                  @for (c of columns; track c.key; let first = $first) {
                    @if (first) {
                      <th scope="row" class="sticky">
                        <a [href]="h.url" target="_blank" rel="noopener" (click)="$event.stopPropagation()">{{
                          c.text(h)
                        }}</a>
                      </th>
                    } @else {
                      <td [class.num]="c.kind === 'num'" [class.best]="best().get(c.key)?.has(h.id)">
                        @if (c.kind === 'energy' && h.energy_label) {
                          <span class="badge e-{{ h.energy_label[0].toLowerCase() }}">{{ h.energy_label }}</span>
                        } @else {
                          {{ c.text(h) }}
                        }
                      </td>
                    }
                  }
                </tr>
              }
            </tbody>
          </table>
        </div>
      </section>
    }
  `,
})
export class HomeTable {
  readonly store = inject(Store);
  readonly columns = COLUMNS;
  readonly sortKey = signal<string | null>(null);
  readonly sortDir = signal<SortDir>('asc');

  readonly rows = computed(() => {
    const homes = this.store.homes().filter((h) => h.status !== 'pending' && h.status !== 'error');
    const col = COLUMNS.find((c) => c.key === this.sortKey());
    return col ? sortHomes(homes, col, this.sortDir()) : homes;
  });

  readonly best = computed(() => {
    const homes = this.store.activeHomes();
    return new Map(COLUMNS.map((c) => [c.key, bestIds(homes, c)] as const));
  });

  sort(c: Column): void {
    if (this.sortKey() === c.key) this.sortDir.update((d) => (d === 'asc' ? 'desc' : 'asc'));
    else {
      this.sortKey.set(c.key);
      this.sortDir.set('asc');
    }
  }

  arrow(c: Column): string {
    return this.sortKey() === c.key ? (this.sortDir() === 'asc' ? '▲' : '▼') : '';
  }

  ariaSort(c: Column): string {
    return this.sortKey() === c.key ? (this.sortDir() === 'asc' ? 'ascending' : 'descending') : 'none';
  }
}
