import { Component, inject } from '@angular/core';
import { Store } from '../core/store';
import { AddBar } from './add-bar';
import { Detail } from './detail';
import { HomeList } from './home-list';
import { HomeTable } from './home-table';
import { KpiRow } from './kpi-row';
import { MapView } from './map-view';
import { Observations } from './observations';

@Component({
  selector: 'app-overview',
  imports: [AddBar, KpiRow, MapView, HomeList, Detail, HomeTable, Observations],
  template: `
    <header class="topbar">
      <span class="brand">Boligjagt</span>
      @if (!store.open()) {
        <button class="btn" (click)="store.logout()">Log ud</button>
      }
    </header>
    <main class="page">
      <app-add-bar />
      @if (store.comparison()?.headline; as headline) {
        <h1 class="headline">{{ headline }}</h1>
      } @else {
        <h1 class="headline muted">{{ store.homes().length ? 'Sammenligning på vej…' : 'Find jeres næste hjem' }}</h1>
      }
      <app-kpi-row />
      <section class="split" aria-label="Kort og liste">
        <div class="map-col"><app-map-view /></div>
        <div class="side-col">
          @if (store.selected()) {
            <app-detail />
          } @else {
            <app-home-list />
          }
        </div>
      </section>
      <app-home-table />
      <app-observations />
    </main>
  `,
})
export class Overview {
  readonly store = inject(Store);
}
