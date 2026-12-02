import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Store, errorText } from '../core/store';

@Component({
  selector: 'app-login',
  imports: [FormsModule],
  template: `
    <main class="login">
      <form (ngSubmit)="submit()" class="login-card">
        <h1>Boligjagt</h1>
        <p class="muted">Indtast jeres fælles adgangskode.</p>
        <label for="pw">Adgangskode</label>
        <input id="pw" name="pw" type="password" autocomplete="current-password" [(ngModel)]="password" required />
        @if (error()) {
          <p class="error" role="alert">{{ error() }}</p>
        }
        <button class="btn primary" type="submit" [disabled]="busy()">Log ind</button>
      </form>
    </main>
  `,
})
export class Login {
  private store = inject(Store);
  password = '';
  readonly error = signal('');
  readonly busy = signal(false);

  async submit(): Promise<void> {
    this.busy.set(true);
    this.error.set('');
    try {
      await this.store.login(this.password);
    } catch (e) {
      this.error.set(errorText(e, 'Kunne ikke logge ind.'));
    } finally {
      this.busy.set(false);
    }
  }
}
