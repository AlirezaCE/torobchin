import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    ignores: [
      "node_modules/**",
      ".next/**",
      "out/**",
      "build/**",
      "next-env.d.ts",
      // Django backend: its virtualenv ships third-party JS (admin static files)
      "backend/**",
      "backups/**",
      "coverage/**",
      "test-results/**",
      "playwright-report/**",
      "e2e/test-results/**",
    ],
  },
];

export default eslintConfig;
