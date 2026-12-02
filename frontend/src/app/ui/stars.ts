import { Component, input, output } from '@angular/core';

@Component({
  selector: 'app-stars',
  template: `
    <div class="stars" role="radiogroup" [attr.aria-label]="label()">
      @for (n of [1, 2, 3, 4, 5]; track n) {
        <button
          type="button"
          role="radio"
          class="star"
          [class.on]="n <= (value() ?? 0)"
          [attr.aria-checked]="n === value()"
          [attr.aria-label]="n + ' ud af 5'"
          (click)="changed.emit(n === value() ? null : n)"
        >
          ★
        </button>
      }
    </div>
  `,
})
export class Stars {
  readonly value = input<number | null>(null);
  readonly label = input('Vurdering');
  readonly changed = output<number | null>();
}
