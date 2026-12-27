// Adapted from the Angular CLI 22.3.2 (ng new) templates, Copyright (c) 2010-2026 Google LLC (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
import { TestBed } from '@angular/core/testing';
import { App } from './app';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
    }).compileComponents();
  });

  it('says where to start', async () => {
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const page = fixture.nativeElement as HTMLElement;
    expect(page.querySelector('h1')?.textContent).toBe('Get started');
  });

  it('counts clicks', async () => {
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const button = (fixture.nativeElement as HTMLElement).querySelector('button')!;
    button.click();
    await fixture.whenStable();
    expect(button.textContent).toBe('Count is 1');
  });
});
