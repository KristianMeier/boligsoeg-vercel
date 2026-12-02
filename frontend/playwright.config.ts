import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  use: {
    baseURL: 'http://localhost:4300',
    trace: 'off',
    launchOptions: {
      args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
      ...(process.env['CHROMIUM_PATH'] ? { executablePath: process.env['CHROMIUM_PATH'] } : {}),
    },
  },
  // Serverer den byggede app (kør `npm run build` først). API'et mockes i testen.
  webServer: {
    command: 'python3 -m http.server 4300 -d dist/boligjagt/browser',
    url: 'http://localhost:4300',
    reuseExistingServer: true,
  },
});
