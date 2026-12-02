import { Component, inject } from '@angular/core';
import { fmtKr, fmtKrM2, fmtM2 } from '../core/format';
import { Store, errorText, isAiPending } from '../core/store';

@Component({
  selector: 'app-home-list',
  template: `
    <ol class="list" aria-label="Boliger">
      @for (h of store.homes(); track h.id; let i = $index) {
        <li>
          <button class="item" [class.sel]="h.id === store.selectedId()" (click)="store.select(h.id)">
            <span class="n-badge" aria-hidden="true">{{ i + 1 }}</span>
            <span class="item-main">
              <strong>{{ h.address || h.slug }}</strong>
              @if (h.status === 'pending') {
                <span class="muted"><span class="spinner"></span> Henter…</span>
              } @else if (h.status === 'error') {
                <span class="error">{{ h.status_message || 'Kunne ikke hentes' }}</span>
              } @else {
                <span class="muted">{{ h.postal_code }} {{ h.city }} · {{ h.property_type || 'Bolig' }}</span>
                <span>{{ fmtKr(h.price) }} · {{ fmtM2(h.housing_area) }} · {{ fmtKrM2(h.price_per_m2) }}</span>
                @if (h.status !== 'active') {
                  <span class="tag">{{ h.status === 'sold' ? 'Solgt' : 'Ikke længere til salg' }}</span>
                } @else if (isAiPending(h)) {
                  <span class="muted"><span class="spinner"></span> Vurderer…</span>
                } @else if (!h.ai_summary) {
                  <span class="warn">Vurdering mangler – prøv igen</span>
                }
              }
            </span>
          </button>
        </li>
      } @empty {
        <li class="empty">Ingen boliger endnu. Indsæt et link fra Boligsiden ovenfor.</li>
      }
    </ol>
  `,
})
export class HomeList {
  readonly store = inject(Store);
  readonly fmtKr = fmtKr;
  readonly fmtM2 = fmtM2;
  readonly fmtKrM2 = fmtKrM2;
  readonly isAiPending = isAiPending;
  readonly errorText = errorText;
}
