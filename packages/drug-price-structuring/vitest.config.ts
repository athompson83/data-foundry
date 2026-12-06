import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    name: 'drug-price-structuring',
    environment: 'node',
    include: ['test/**/*.test.ts'],
  },
});
