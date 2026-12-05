import { defineConfig } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';
import path from 'node:path';

process.env.HT_E2E_PASSWORD ||= randomUUID() + 'Aa1!';
const chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const python = process.env.HT_PYTHON || (process.platform === 'win32' ? '../.venv/Scripts/python.exe' : 'python');
export default defineConfig({
  testDir: './e2e', testMatch: '**/*.e2e.ts', workers: 1, timeout: 30_000,
  outputDir: '../audit-local/e2e-output',
  reporter: [['list'], ['json', { outputFile: '../audit-local/e2e-final.json' }]],
  use: { baseURL: 'http://127.0.0.1:8765', viewport: { width: 1366, height: 900 },
         launchOptions: existsSync(chrome) ? { executablePath: chrome } : {}, screenshot: 'only-on-failure' },
  webServer: { command: `"${python}" ../scripts/start_audit_server.py`, url: 'http://127.0.0.1:8765/health',
               reuseExistingServer: false, timeout: 30_000 },
});
