import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import {
  AttributionControlDirective,
  ControlComponent,
  GeoJSONSourceComponent,
  LayerComponent,
  MapComponent,
  MarkerComponent,
  NavigationControlDirective,
} from '@maplibre/ngx-maplibre-gl';
import type { Map as MlMap, StyleSpecification } from 'maplibre-gl';
import { fmtKm } from '../core/format';
import { Home, Station } from '../core/models';
import { Store } from '../core/store';

export const MAP_STYLE = 'https://tiles.openfreemap.org/styles/liberty';
export const ATTRIBUTION = '© OpenStreetMap-bidragydere, OpenFreeMap';
const STATION_LABEL_ZOOM = 13;

@Component({
  selector: 'app-map-view',
  imports: [
    MapComponent,
    ControlComponent,
    MarkerComponent,
    GeoJSONSourceComponent,
    LayerComponent,
    AttributionControlDirective,
    NavigationControlDirective,
  ],
  template: `
    <mgl-map
      class="map"
      [mapStyle]="style"
      [center]="[12.49, 55.755]"
      [zoom]="11"
      [cooperativeGestures]="false"
      [attributionControl]="false"
      (mapLoad)="onLoad($event)"
      (zoomEnd)="onZoom()"
    >
      <mgl-control mglNavigation position="top-right" />
      <mgl-control mglAttribution [customAttribution]="attribution" [compact]="false" position="bottom-right" />

      @for (s of stations(); track s.type + s.name) {
        <mgl-marker [lngLat]="[s.lon, s.lat]">
          <div
            class="station"
            [class.stog]="s.type === 'stog'"
            [class.letbane]="s.type === 'letbane'"
            [attr.title]="s.name"
          >
            <span class="station-dot"></span>
            @if (zoom() >= labelZoom) {
              <span class="station-name">{{ s.name }}</span>
            }
          </div>
        </mgl-marker>
      }

      <mgl-geojson-source id="route" [data]="routeData()" />
      <mgl-layer
        id="route-line"
        type="line"
        source="route"
        [layout]="{ 'line-cap': 'butt' }"
        [paint]="{ 'line-color': '#111111', 'line-width': 2.5, 'line-dasharray': [2, 2] }"
      />

      @if (route(); as r) {
        <mgl-marker [lngLat]="r.mid">
          <div class="route-label">{{ r.label }}</div>
        </mgl-marker>
      }

      @for (p of pins(); track p.home.id) {
        <mgl-marker [lngLat]="[p.home.lon!, p.home.lat!]">
          <button
            class="pin"
            [class.sel]="p.home.id === store.selectedId()"
            (click)="store.select(p.home.id)"
            [attr.aria-label]="p.n + ': ' + (p.home.address || p.home.slug)"
          >
            {{ p.n }}
          </button>
        </mgl-marker>
      }
    </mgl-map>
  `,
})
export class MapView {
  readonly store = inject(Store);
  readonly style: string | StyleSpecification = MAP_STYLE;
  readonly attribution = ATTRIBUTION;
  readonly labelZoom = STATION_LABEL_ZOOM;
  readonly map = signal<MlMap | null>(null);
  readonly zoom = signal(11);

  readonly stations = this.store.stations;

  readonly pins = computed(() =>
    this.store
      .homes()
      .map((home, i) => ({ home, n: i + 1 }))
      .filter((p) => p.home.lat != null && p.home.lon != null && p.home.status !== 'error'),
  );

  private readonly idsKey = computed(() =>
    this.pins()
      .map((p) => p.home.id)
      .join(','),
  );

  readonly route = computed(() => {
    const h = this.store.selected();
    if (!h || h.lat == null || h.lon == null || !h.nearest_stog) return null;
    const st = this.store.stations().find((s) => s.type === 'stog' && s.name === h.nearest_stog);
    if (!st) return null;
    return {
      from: [h.lon, h.lat] as [number, number],
      to: [st.lon, st.lat] as [number, number],
      mid: [(h.lon + st.lon) / 2, (h.lat + st.lat) / 2] as [number, number],
      label: `${fmtKm(h.nearest_stog_km)} til ${st.name}`,
    };
  });

  readonly routeData = computed(() => {
    const r = this.route();
    return {
      type: 'FeatureCollection' as const,
      features: r
        ? [
            {
              type: 'Feature' as const,
              properties: {},
              geometry: { type: 'LineString' as const, coordinates: [r.from, r.to] },
            },
          ]
        : [],
    };
  });

  private fittedFor = '';

  constructor() {
    effect(() => {
      const map = this.map();
      const sel = this.store.selected();
      const key = this.idsKey();
      const route = this.route();
      const pins = this.pins();
      if (!map) return;
      untracked(() => {
        if (sel && sel.lat != null && sel.lon != null) {
          const pts: [number, number][] = [[sel.lon, sel.lat]];
          if (route) pts.push(route.to);
          this.fit(map, pts, 800, 15.5, 80);
          this.fittedFor = '';
        } else if (pins.length && this.fittedFor !== key) {
          this.fit(
            map,
            pins.map((p) => [p.home.lon!, p.home.lat!] as [number, number]),
            this.fittedFor ? 800 : 0,
            16,
            60,
          );
          this.fittedFor = key;
        }
      });
    });
  }

  private fit(map: MlMap, pts: [number, number][], duration: number, maxZoom: number, padding: number): void {
    const lons = pts.map((p) => p[0]);
    const lats = pts.map((p) => p[1]);
    map.fitBounds(
      [
        [Math.min(...lons), Math.min(...lats)],
        [Math.max(...lons), Math.max(...lats)],
      ],
      { padding, maxZoom, duration },
    );
  }

  onLoad(map: MlMap): void {
    this.map.set(map);
    this.zoom.set(map.getZoom());
  }

  onZoom(): void {
    const m = this.map();
    if (m) this.zoom.set(m.getZoom());
  }
}

export type { Home, Station };
