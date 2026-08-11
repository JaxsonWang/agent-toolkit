import { chmodSync } from 'node:fs';
chmodSync(new URL('../dist/index.js', import.meta.url), 0o755);
chmodSync(new URL('../dist/cli.js', import.meta.url), 0o755);
