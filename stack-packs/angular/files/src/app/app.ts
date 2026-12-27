// Adapted from the Angular CLI 22.3.2 (ng new) templates, Copyright (c) 2010-2026 Google LLC (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
import { Component, signal } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  imports: [RouterOutlet],
  selector: 'app-root',
  templateUrl: './app.html',
})
export class App {
  protected readonly count = signal(0);

  protected increment(): void {
    this.count.update((n) => n + 1);
  }
}
