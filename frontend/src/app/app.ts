import { Component, OnInit, inject } from '@angular/core';
import { Store } from './core/store';
import { Login } from './ui/login';
import { Overview } from './ui/overview';

@Component({
  selector: 'app-root',
  imports: [Login, Overview],
  template: `
    @switch (store.authed()) {
      @case (true) {
        <app-overview />
      }
      @case (false) {
        <app-login />
      }
      @default {
        <p class="muted center">Indlæser…</p>
      }
    }
  `,
})
export class App implements OnInit {
  readonly store = inject(Store);

  ngOnInit(): void {
    void this.store.checkSession();
  }
}
