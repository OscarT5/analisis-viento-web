import { defineConfig } from 'orval'

export default defineConfig({
  turbulencia: {
    input: {
      target: 'http://localhost:8000/openapi.json',
    },
    output: {
      mode: 'single',
      target: './src/api/generated.ts',
      schemas: './src/api/model',
      client: 'fetch',
      clean: true,
      prettier: true,
    },
  },
})
