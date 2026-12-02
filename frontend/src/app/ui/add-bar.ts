import { Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Store, errorText, isAiPending } from '../core/store';

@Component({
  selector: 'app-add-bar',
  imports: [FormsModule],
  template: `
    <form class="addbar" (ngSubmit)="add()">
      <label class="sr-only" for="url">Link til bolig på Boligsiden</label>
      <input
        id="url"
        name="url"
        type="url"
        inputmode="url"
        placeholder="Indsæt link fra Boligsiden…"
        [(ngModel)]="url"
        autocomplete="off"
      />
      <button type="button" class="btn" (click)="paste()" aria-label="Indsæt fra udklipsholder">Indsæt</button>
      <button class="btn primary" type="submit" [disabled]="sending() || !url.trim()">Tilføj bolig</button>
    </form>
    @if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    } @else if (progress()) {
      <p class="muted" role="status"><span class="spinner"></span> {{ progress() }}</p>
    }
  `,
})
export class AddBar {
  private store = inject(Store);
  url = '';
  readonly sending = signal(false);
  readonly error = signal('');

  readonly progress = computed(() => {
    const homes = this.store.homes();
    if (this.sending() || homes.some((h) => h.status === 'pending')) return 'Henter…';
    if (homes.some(isAiPending)) return 'Vurderer…';
    return '';
  });

  async paste(): Promise<void> {
    try {
      this.url = (await navigator.clipboard.readText()).trim();
    } catch {
      this.error.set('Kunne ikke læse udklipsholderen. Indsæt linket manuelt.');
    }
  }

  async add(): Promise<void> {
    this.error.set('');
    this.sending.set(true);
    try {
      const home = await this.store.addHome(this.url.trim());
      this.url = '';
      this.store.selectedId.set(home.id);
    } catch (e) {
      this.error.set(errorText(e, 'Kunne ikke tilføje boligen.'));
    } finally {
      this.sending.set(false);
    }
  }
}
