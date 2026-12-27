// Adapted from the Angular CLI 22.3.2 (ng new) templates, Copyright (c) 2010-2026 Google LLC (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
import { provideHttpClient, withFetch } from '@angular/common/http';
import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideRouter } from '@angular/router';
import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(routes),
    provideHttpClient(withFetch()),
  ],
};
